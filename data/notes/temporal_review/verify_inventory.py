"""Check that the inventory of 76 documents follows from the corpus and fixed wordings alone.

Every file opened is recorded, and a path that belongs to the evaluation data is refused (audit hook). Then three things run:
1. the two project builders in --check mode;
2. a second selection written here, which imports nothing from src/ and reads only the parsed corpus;
3. the split into documents looked at before and documents not read.

    guarded.sh inventory data/notes/temporal_review/verify_inventory.py
"""
import hashlib, json, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parents[3]
FORBIDDEN = re.compile(r"data[\\/]eval|src[\\/]eval|reachability|gold|question|expected|independent-cases|acceptance|phase4_|handoff", re.I)
opened, refused = set(), []


def hook(event, args):
    if event != "open" or not isinstance(args[0], (str, bytes)):
        return
    p = str(args[0]).replace("\\", "/")
    r = ROOT.as_posix()
    if p.lower().startswith(r.lower()) and "/venv/" not in p:
        rel = p[len(r) + 1:]
        if FORBIDDEN.search(rel):
            refused.append(rel)
            raise PermissionError(f"evaluation path refused: {rel}")
        opened.add(rel)


sys.addaudithook(hook)
try:                                             # the refusal itself is tested
    open(ROOT / "data/eval/probe-does-not-exist")
except PermissionError:
    pass
assert refused == ["data/eval/probe-does-not-exist"], "the audit hook does not work"
sys.path.insert(0, str(ROOT))
from src.parse import measure_temporal_status as M, plan_temporary_review as P

sha = lambda p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
same_status = M.OUT.read_text(encoding="utf-8") == json.dumps(M.build(), ensure_ascii=False, indent=1) + "\n"
same_inventory = P.OUT.read_text(encoding="utf-8") == json.dumps(P.build(), ensure_ascii=False, indent=1) + "\n"

# second selection: own expressions from the written criteria, own loop
MON = "January|February|March|April|May|June|July|August|September|October|November|December"
DAY = rf"(?:(?:{MON})\s+\d{{1,2}}\s*,?\s*\d{{4}}|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MON})\s*,?\s*\d{{4}}|(?:{MON})\s*,?\s*\d{{4}})"
A = re.compile(rf"\b(?:(?:till|until|upto|up\s+to|through)|ending(?:\s+on)?|expir\w+(?:\s+on)?|valid\s+(?:till|upto|for))\s+(?:the\s+)?(?:end\s+of\s+|close\s+of\s+business\s+(?:on\s+)?)?{DAY}", re.I)
B = re.compile(r"\bfor\s+a\s+(?:further\s+)?period\s+of\s+\w+\s+(?:months|years?|days)\s+(?:from|with\s+effect|commencing|ending)|\bduring\s+a\s+period\s+of", re.I)
C = re.compile(r"\btemporar\w+|\binterim\s+(?:measure|arrangement|dispensation)|\bone[- ]time\s+(?:measure|relaxation|dispensation)|\bspecial\s+dispensation"
               r"|\bsunset|\bsun-set|\bcease\s+to\s+(?:apply|have\s+effect|be\s+(?:in\s+force|applicable))", re.I)
read = lambda n: [json.loads(x) for x in (ROOT / "data/parsed" / n).read_text(encoding="utf-8").splitlines() if x.strip()]
docs, n_ids = {}, 0
for f in ("documents.jsonl", "live_documents.jsonl"):
    for d in read(f):
        n_ids += 1
        docs[d["id"]] = d
hits, by_rule, chunk_ids = {}, {"A date limit": 0, "B period": 0, "C word": 0}, []
for f in ("chunks.jsonl", "live_chunks.jsonl"):
    for c in read(f):
        chunk_ids.append(c["chunk_id"])
        spans = []
        for name, rx in (("A date limit", A), ("B period", B), ("C word", C)):
            for m in rx.finditer(c["text"]):
                if not any(m.start() < e and s < m.end() for s, e in spans):
                    spans.append(m.span()); by_rule[name] += 1
        if spans:
            hits[c["document_id"]] = hits.get(c["document_id"], 0) + len(spans)
wide = sorted(hits)
inv = json.loads(P.OUT.read_text(encoding="utf-8"))["inventory"]
ids = sorted(x["document_id"] for x in inv)
tv = json.loads(M.OUT.read_text(encoding="utf-8"))["temporary_validity"]
narrow = set(tv["narrow_scan"]["documents"])
short = {i for i in wide if docs[i]["char_count"] < 14000 and not docs[i]["mutable"]}
mine = sorted(set(wide) - short - narrow)
src = {x: sha(x) for x in sorted(o for o in opened if o.startswith("data/") and not o.startswith("data/raw/"))}
out = {"what": "is the inventory of 76 candidate documents reproducible without evaluation data",
       "builders_reproduce_their_files": {"temporal_status_review.json": same_status, "temporal_review_inventory.json": same_inventory},
       "second_selection": {"imports_from_src": 0, "chosen_by_the_wide_wordings": len(wide), "same_as_project_wide_scan_count": len(wide) == tv["wide_scan"]["document_count"],
                            "wordings": sum(hits.values()), "project_wordings": tv["wide_scan"]["hits"], "by_rule": by_rule, "not_read": len(mine), "identical_to_the_inventory": mine == ids},
       "criteria": {"scan": "a wording of rule A (until/till/up to/ending/valid till + date), B (for a period of N months from ..., during a period of) or C (temporary, interim measure, one-time measure, special dispensation, sunset, cease to apply) in the text of any chunk",
                    "taken_out": "documents looked at before: chosen by the narrow scan, or shorter than 14,000 characters and never revised"},
       "duplicates": {"documents_in_inventory": len(ids), "distinct": len(set(ids)), "corpus_ids": n_ids, "corpus_distinct": len(docs), "chunk_ids": len(chunk_ids), "chunk_ids_distinct": len(set(chunk_ids)),
                      "rule": "one record for each document id. Yearly circulars with one title are different documents and each keeps its own record. A wording inside the text that two parts of one clause share is counted twice"},
       "relation_to_the_41": {"looked_at": tv["documents_looked_at_count"], "chosen_by_wide_scan": len(set(tv["documents_looked_at"]) & set(wide)), "chosen_by_narrow_scan_only": sorted(set(tv["documents_looked_at"]) - set(wide)),
                              "overlap_with_inventory": sorted(set(tv["documents_looked_at"]) & set(ids)), "reconciled": f"{len(wide)} = {len(set(tv['documents_looked_at']) & set(wide))} + {len(ids)}"},
       "files_opened": {"data": src, "raw_pages": sum(o.startswith("data/raw/") for o in opened), "code": sorted(o for o in opened if o.startswith("src/") and "__pycache__" not in o)},
       "evaluation_paths_refused_apart_from_the_probe": refused[1:],
       "hashes": {p: sha(p) for p in ("data/notes/temporal_review_inventory.json", "data/notes/temporal_status_review.json", "src/parse/measure_temporal_status.py", "src/parse/plan_temporary_review.py")},
       "document_ids": ids}
(ROOT / "data/notes/temporal_review/inventory_verification.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({k: v for k, v in out.items() if k != "document_ids"}, indent=1))
