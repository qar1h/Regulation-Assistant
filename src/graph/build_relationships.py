"""Consolidate candidate edges into relationship records.

The withdrawal list is NOT ground truth. It is one of four imperfect sources
with a documented coverage gap (see `data/notes/findings.md`). Where sources
disagree, both are recorded and the record is flagged -- never silently
resolved in favour of one.

`source_disagreement` values:

    ""                          all available sources agree
    absent_from_official_list   an annex/banner names this circular as repealed,
                                but no withdrawal list contains it. Usually a
                                gap in the official record, not a bad edge.
    conflicting_replacement     two sources name DIFFERENT superseding documents
                                for the same superseded circular
    replacement_unknown         the list says withdrawn, but no source names
                                what replaced it

    python -m src.graph.build_relationships
"""
import json
import pathlib
import re
from collections import defaultdict

import pandas as pd

from ..parse.normalize import normalize_ref

EDGES = pathlib.Path("data/graph/candidate_edges.jsonl")
DOCS = pathlib.Path("data/parsed/documents.jsonl")
OUT = pathlib.Path("data/graph/relationships.jsonl")
LISTS = ["withdrawn_dor", "withdrawn_dos", "withdrawn_rra2"]

SOURCE_RANK = {"annex_link": 1, "banner_link": 2, "prose": 3, "list": 4}


def load_lists():
    frames = []
    for name in LISTS:
        p = pathlib.Path(f"data/lists/{name}.csv")
        if p.exists():
            frames.append(pd.read_csv(p))
    w = pd.concat(frames, ignore_index=True)
    ids = {int(x) for x in w.doc_id.dropna()}
    refs = {normalize_ref(str(x)) for x in w.circular_number.dropna()}
    return ids, refs


def on_official_list(superseded_id, target_ref, ids, refs):
    if superseded_id is not None and superseded_id in ids:
        return True
    if not target_ref:
        return False
    if target_ref in refs:
        return True
    core = re.sub(r"DATED.*$", "", target_ref)
    core = re.sub(r"^RBI/\d{4}-\d{2,4}/\d+", "", core).strip("/ .")
    if len(core) < 9:
        return False
    return any(core in r or r in core for r in refs if len(r) >= 9)


def main():
    edges = [json.loads(l) for l in EDGES.open(encoding="utf-8")]
    docs = {d["id"]: d for d in (json.loads(l) for l in DOCS.open(encoding="utf-8"))}
    ids, refs = load_lists()

    # One relationship per (superseded, superseding) PAIR.
    #
    # Collapsing by the superseded side and calling every extra superseding
    # document a conflict was wrong: successive annual Master Circulars each
    # re-consolidate the same older circular, and a base Direction is amended
    # many times over its life. Both are normal history, not disagreement.
    # Recorded as `n_superseding_candidates` -- information, not a warning.
    by_pair = defaultdict(list)
    per_target = defaultdict(set)
    for e in edges:
        if not e.get("resolved"):
            continue
        target = e.get("superseded_id") or ("ref:" + (e.get("target_ref") or ""))
        by_pair[(target, e["superseding_id"])].append(e)
        per_target[target].add(e["superseding_id"])

    out = []
    for (target, superseding), group in by_pair.items():
        group = sorted(group, key=lambda e: SOURCE_RANK.get(e["source"], 9))
        best = group[0]
        sources = sorted({e["source"] for e in group})

        listed = on_official_list(best.get("superseded_id"),
                                  best.get("target_ref"), ids, refs)

        # A genuine conflict needs two id-bearing sources naming DIFFERENT
        # replacements for the same circular -- those are the only two sources
        # precise enough to actually contradict each other.
        id_sources = {e["source"]: e["superseding_id"] for e in edges
                      if e.get("resolved")
                      and e["source"] in ("annex_link", "banner_link")
                      and (e.get("superseded_id") or
                           ("ref:" + (e.get("target_ref") or ""))) == target}
        disagreement = ""
        if len(set(id_sources.values())) > 1 and len(id_sources) > 1:
            disagreement = "conflicting_replacement"
        elif not listed:
            disagreement = "absent_from_official_list"
        supersedings = per_target[target]

        sup = docs.get(best["superseding_id"], {})
        out.append({
            "superseded_id": best.get("superseded_id"),
            "superseded_ref": best.get("target_ref"),
            "superseding_id": best["superseding_id"],
            "superseding_ref": sup.get("rbi_ref") or sup.get("dept_ref"),
            "effective_from": sup.get("issue_date"),
            "era": sup.get("era", ""),
            "primary_source": best["source"],
            "all_sources": sources,
            "signal_type": best.get("signal_type"),
            "phrase": best.get("phrase"),
            "on_official_list": listed,
            "source_disagreement": disagreement,
            "n_superseding_candidates": len(supersedings),
            "superseding_candidates": sorted(x for x in supersedings if isinstance(x,int)),
            "evidence": best.get("evidence", "")[:240],
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    d = pd.DataFrame(out)
    print(f"wrote {OUT} ({len(d)} relationships)")
    print()
    print("=== primary source ===")
    print(d.primary_source.value_counts().to_string())
    print()
    print("=== source_disagreement ===")
    print(d.source_disagreement.replace("", "(none)").value_counts().to_string())
    print()
    print("=== documents superseded more than once (normal history) ===")
    print(d.n_superseding_candidates.value_counts().sort_index().head(8).to_string())
    print()
    print("=== disagreement by primary source ===")
    print(pd.crosstab(d.primary_source,
                      d.source_disagreement.replace("", "(agree)")).to_string())
    if (d.source_disagreement == "conflicting_replacement").any():
        print()
        print("=== conflicting replacements (both kept, none discarded) ===")
        c = d[d.source_disagreement == "conflicting_replacement"]
        print(c[["superseded_id", "superseding_candidates", "all_sources"]]
              .head(10).to_string(index=False))
    return d


if __name__ == "__main__":
    main()
