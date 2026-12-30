"""Write data/notes/temporal_review_inventory.json: the 76 documents with temporary wordings that nobody has read (C92). An inventory
for `data/notes/temporal_review_plan.md`, **not the review**: nothing here says whether a wording is a temporary rule.

Order of reading: `wave` 1 the live texts, because they answer questions about today; 2 texts with a word such as "temporary" or
"special dispensation"; 3 the rest. In a family of circulars with one title (yearly Master Circulars), the newest is read first.

    python -m src.parse.plan_temporary_review            # write
    python -m src.parse.plan_temporary_review --check    # compare
"""
import json
import re
import sys

from src.parse import measure_temporal_status as M

OUT = M.ROOT / "data/notes/temporal_review_inventory.json"
SAYS_TEMPORARY = re.compile(r"temporar|interim|one[- ]time|special\s+dispensation|sunset|sun-set|cease\s+to", re.I)


def build():
    todo = json.loads(M.OUT.read_text(encoding="utf-8"))["temporary_validity"]["wide_scan"]["not_read"]
    docs = {d["id"]: (f, d) for f in ("documents.jsonl", "live_documents.jsonl") for d in M.rows(f)}
    chunks = {}
    for f in ("chunks.jsonl", "live_chunks.jsonl"):
        for c in M.rows(f):
            chunks.setdefault(c["document_id"], []).append(c)
    family = lambda d: re.sub(r"[\W\d_]+", " ", d["title"].lower()).replace("master circular", "").strip()
    out = []
    for i in todo:
        f, d = docs[i]
        hits = [{"chunk_id": c["chunk_id"], "wording": " ".join(m[0].split()), "says_temporary": bool(SAYS_TEMPORARY.search(m[0]))} for c in chunks[i] for m in M.WIDE.finditer(c["text"])]
        live = f.startswith("live")
        out.append({"document_id": i, "title": d["title"], "issue_date": d["issue_date"], "live": live, "mutable": d["mutable"], "characters": d["char_count"], "family": family(d),
                    "wave": 1 if live else 2 if any(h["says_temporary"] for h in hits) else 3, "hits": hits})
    out.sort(key=lambda x: (x["wave"], x["family"], -(int((x["issue_date"] or "0000").replace("-", "")[:8].ljust(8, "0")))))
    n = lambda w: [x for x in out if x["wave"] == w]
    return {"what": "documents that the wide scan chose and that nobody has read for a temporary provision; an inventory, not a review", "documents": len(out), "passages_with_a_hit": len({h["chunk_id"] for x in out for h in x["hits"]}),
            "hits": sum(len(x["hits"]) for x in out), "characters": sum(x["characters"] for x in out), "families": len({x["family"] for x in out}),
            "waves": {str(w): {"documents": len(n(w)), "hits": sum(len(x["hits"]) for x in n(w)), "characters": sum(x["characters"] for x in n(w))} for w in (1, 2, 3)}, "inventory": out}


def main():
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("current" if same else "differs")
        return not same
    OUT.write_text(text, encoding="utf-8", newline="\n")
    x = json.loads(text)
    print({k: x[k] for k in x if k != "inventory"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
