"""Does each withdrawn document's supersession chain reach a LIVE document?

This is the question that gates the evaluation set. A "what is the rule now?"
question is only answerable for a topic whose chain terminates in something
currently in force. Where a chain dead-ends in another withdrawn document, the
honest answer is a refusal, and the staleness metric has nothing to contrast
against.

    python -m src.graph.coverage
"""
import json
import pathlib
import re
from collections import defaultdict, Counter

import pandas as pd

DOCS = pathlib.Path("data/parsed/documents.jsonl")
LIVE = pathlib.Path("data/parsed/live_documents.jsonl")
RELS = pathlib.Path("data/graph/relationships.jsonl")
OUT = pathlib.Path("data/notes/coverage.csv")

TOPICS = [
    ("digital lending", r"digital lending|default loss guarantee|\bDLG\b|lending platform"),
    ("deposits", r"public deposit|acceptance of deposit|deposit taking"),
    ("prudential norms / IRAC", r"prudential norm|income recognition|asset classification|provisioning"),
    ("credit facilities / exposure", r"credit facilit|bank finance|exposure|lending to"),
    ("KYC / AML", r"know your customer|\bKYC\b|anti money laundering|\bAML\b"),
    ("fraud / returns / reporting", r"fraud|return|reporting|submission of"),
    ("capital / NOF / CRAR", r"capital adequacy|net owned fund|\bNOF\b|\bCRAR\b|capital regulation"),
    ("securitisation / ARC", r"securitis|asset reconstruction|\bARC\b|transfer of loan"),
    ("housing finance", r"housing finance|\bHFC\b"),
    ("microfinance / priority sector", r"microfinance|micro finance|priority sector|\bMFI\b"),
    ("governance / outsourcing", r"corporate governance|outsourcing|recovery agent|fair practices"),
    ("NBFC framework / registration", r"scale based|registration|certificate of registration|core investment"),
]


def topic_of(title):
    t = title or ""
    for name, pat in TOPICS:
        if re.search(pat, t, re.I):
            return name
    return "(other)"


def load_inputs():
    docs = {r["id"]: r for r in (json.loads(l) for l in DOCS.open(encoding="utf-8"))}
    live = {r["id"]: r for r in (json.loads(l) for l in LIVE.open(encoding="utf-8"))}
    rels = [json.loads(l) for l in RELS.open(encoding="utf-8")]
    return docs, live, rels


def build_table(docs, live, rels):
    """The coverage table, computed and not written. Also used by
    tests/test_rebuild_consistency.py to catch a stale coverage.csv (C33)."""
    live_ids = set(live)
    fwd, replaced = defaultdict(set), set()
    for r in rels:
        a, b = r.get("superseded_id"), r.get("superseding_id")
        if a is not None and b is not None and a != b:
            fwd[int(a)].add(int(b))
            if r["closes_superseded"]:
                replaced.add(int(a))

    def walk(start, limit=40):
        """Follow forward edges. Returns (terminals, reached_live, depth)."""
        seen, frontier, depth = {start}, {start}, 0
        terminals, reached_live = set(), set()
        while frontier and depth < limit:
            nxt = set()
            for n in frontier:
                outs = fwd.get(n, set()) - seen
                if not outs and n != start:
                    terminals.add(n)
                for m in outs:
                    if m in live_ids:
                        reached_live.add(m)
                    nxt.add(m)
            seen |= nxt
            if not nxt:
                break
            frontier = nxt
            depth += 1
        if not fwd.get(start):
            terminals.add(start)
        return terminals, reached_live, depth

    rows = []
    for i, rec in docs.items():
        if rec["is_pdf_shell"]:
            continue
        terminals, reached_live, depth = walk(i)
        has_edge = bool(fwd.get(i))
        rows.append({
            "doc_id": i,
            "era": rec["era"] or "(no date)",
            "issue_date": rec["issue_date"],
            "title": (rec["title"] or "")[:90],
            "topic": topic_of(rec["title"]),
            "has_outgoing_edge": has_edge,
            "directly_replaced": i in replaced,      # not merely listed or amended
            "reaches_live": bool(reached_live),
            "live_terminus": sorted(reached_live),
            "chain_depth": depth,
            "n_terminals": len(terminals),
        })
    return pd.DataFrame(rows)


def main():
    docs, live, rels = load_inputs()
    live_ids = set(live)
    d = build_table(docs, live, rels)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    d.to_csv(OUT, index=False)

    n = len(d)
    reach = int(d.reaches_live.sum())
    noedge = int((~d.has_outgoing_edge).sum())
    deadend = int((d.has_outgoing_edge & ~d.reaches_live).sum())
    print(f"withdrawn documents traced: {n} (PDF shells excluded)")
    print(f"  reach a LIVE document          : {reach:>4}  ({reach/n:.1%})")
    print(f"  dead-end in a withdrawn doc    : {deadend:>4}  ({deadend/n:.1%})")
    print(f"  no outgoing edge at all        : {noedge:>4}  ({noedge/n:.1%})")
    print(f"  directly replaced (whole)      : {int(d.directly_replaced.sum()):>4}")
    print(f"  ---------------------------------------")
    print(f"  NO live terminus (total)       : {n-reach:>4}  ({(n-reach)/n:.1%})")
    print()

    print("=== coverage by topic ===")
    t = d.groupby("topic").agg(n=("doc_id", "count"), reaches_live=("reaches_live", "sum"))
    t["uncovered"] = t.n - t.reaches_live
    t["covered_%"] = (t.reaches_live / t.n * 100).round(0).astype(int)
    print(t.sort_values("n", ascending=False).to_string())
    print()

    print("=== coverage by era ===")
    e = d.groupby("era").agg(n=("doc_id", "count"), reaches_live=("reaches_live", "sum"))
    e["covered_%"] = (e.reaches_live / e.n * 100).round(0).astype(int)
    print(e.to_string())
    print()

    print("=== which live documents are reached at all? ===")
    hit = Counter()
    for v in d.live_terminus:
        for x in v:
            hit[x] += 1
    if not hit:
        print("  NONE. No chain in the 281 terminates in any of the 13 live documents.")
    for k, v in hit.most_common():
        print(f"  {k}: reached by {v} withdrawn documents — {live[k]['title'][:70]}")
    print(f"\n  live documents never reached: "
          f"{sorted(live_ids - set(hit))}")
    return d


if __name__ == "__main__":
    main()
