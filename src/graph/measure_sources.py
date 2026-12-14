"""Coverage and precision PER SOURCE and PER ERA. Never one blended number.

Precision is measured against the only ground truth available: RBI's official
withdrawal lists. An edge "A was superseded by B" is scored correct when A
actually appears on a withdrawal list -- that is what the official record can
confirm. It cannot confirm that B is the right replacement, so this is a
precision bound on the *superseded* side, and that limit is stated rather than
hidden.

    python -m src.graph.measure_sources
"""
import json
import re
import pathlib

import pandas as pd

from ..parse.normalize import normalize_ref

DOCS = pathlib.Path("data/parsed/documents.jsonl")
EDGES = pathlib.Path("data/graph/candidate_edges.jsonl")
LISTS = ["withdrawn_dor", "withdrawn_dos", "withdrawn_rra2"]


def load_withdrawal_index():
    """doc_ids and normalised reference strings known to be withdrawn."""
    ids, refs = set(), set()
    for name in LISTS:
        p = pathlib.Path(f"data/lists/{name}.csv")
        if not p.exists():
            continue
        w = pd.read_csv(p)
        if "doc_id" in w.columns:
            ids |= {int(x) for x in w.doc_id.dropna()}
        if "circular_number" in w.columns:
            refs |= {normalize_ref(str(x)) for x in w.circular_number.dropna()}
    return ids, refs


def main():
    docs = {d["id"]: d for d in
            (json.loads(l) for l in DOCS.open(encoding="utf-8"))}
    edges = [json.loads(l) for l in EDGES.open(encoding="utf-8")]
    wd_ids, wd_refs = load_withdrawal_index()

    def ref_on_list(ref):
        """Reference-string match against the official lists.

        The lists hold 9,907 reference strings but only 3,130 doc_ids, so an
        id-only check scores a correct edge as wrong whenever the list row
        simply has no id. Both sides are normalised (whitespace stripped,
        uppercased) before comparing.
        """
        if not ref or len(ref) < 9:
            return False
        if ref in wd_refs:
            return True
        # the reference may carry a trailing "dated ..." or a leading RBI/ part
        core = re.sub(r"DATED.*$", "", ref)
        core = re.sub(r"^RBI/\d{4}-\d{2,4}/\d+", "", core).strip("/ .")
        if len(core) < 9:
            return False
        return any(core in r or r in core for r in wd_refs if len(r) >= 9)

    rows, seen = [], set()
    for e in edges:
        # One edge per (superseding, superseded) pair per source. Master
        # Circular annexes repeat the same circular in several rows.
        key = (e["source"], e.get("superseding_id"), e.get("superseded_id"),
               e.get("target_ref"), e.get("phrase"))
        if e["source"] != "prose" and key in seen:
            continue
        seen.add(key)
        src_doc = docs.get(e["superseding_id"], {})
        era = src_doc.get("era", "")
        confirmed = None
        if e.get("resolved"):
            by_id = (e.get("superseded_id") in wd_ids
                     if e.get("superseded_id") is not None else False)
            confirmed = bool(by_id or ref_on_list(e.get("target_ref")))
        rows.append({**e, "era": era, "confirmed": confirmed})
    d = pd.DataFrame(rows)
    d.to_csv("data/notes/edge_measurement.csv", index=False)

    print(f"candidate edges: {len(d)}")
    print(f"withdrawal-list index: {len(wd_ids)} doc_ids, {len(wd_refs)} references")
    print()

    print("=== COVERAGE BY SOURCE ===")
    cov = d.groupby("source").agg(
        candidates=("source", "count"),
        resolved=("resolved", "sum"),
        distinct_superseding=("superseding_id", "nunique"),
    )
    cov["resolution_rate"] = (cov.resolved / cov.candidates).map("{:.1%}".format)
    print(cov.to_string())
    print()

    print("=== AGREEMENT WITH OFFICIAL LIST, BY SOURCE ===")
    print("    (share of resolved edges whose superseded target appears on a")
    print("     withdrawal list. NOT precision: a miss can mean the list lacks")
    print("     the row, and for annex_link it usually does -- those edges come")
    print("     from id-bearing hyperlinks inside an explicit repeal annex.)")
    r = d[d.resolved == True]
    for src, g in r.groupby("source"):
        known = g[g.confirmed.notna()]
        if len(known):
            print(f"  {src:<12} {int(known.confirmed.sum()):>4}/{len(known):<4} "
                  f"= {known.confirmed.mean():6.1%}")
    print()

    print("=== COVERAGE BY SOURCE x ERA (distinct superseding docs) ===")
    piv = d[d.resolved == True].pivot_table(
        index="era", columns="source", values="superseding_id",
        aggfunc="nunique", fill_value=0)
    print(piv.to_string())
    print()

    print("=== PROSE split by SIGNAL TYPE ===")
    pr_all = d[d.source == "prose"]
    for st, g in pr_all.groupby("signal_type"):
        res = int(g.resolved.sum())
        print(f"  {st:<10} matches={len(g):>4}  resolved={res:>4}  "
              f"({res/len(g):5.1%})   phrases={sorted(g.phrase.unique())}")
    print()
    edge = pr_all[pr_all.signal_type == "edge"]
    print("=== PROSE, EDGE SIGNALS ONLY -- the honest number ===")
    print(f"  matches                : {len(edge)}")
    print(f"  resolved to a target   : {int(edge.resolved.sum())} "
          f"({edge.resolved.mean():.1%})")
    print(f"  unresolved_target      : {int((~edge.resolved).sum())}")
    ek = edge[edge.resolved == True]
    ek = ek[ek.confirmed.notna()]
    if len(ek):
        print(f"  agreement with list    : {int(ek.confirmed.sum())}/{len(ek)} "
              f"= {ek.confirmed.mean():.1%}")
    print()

    print("=== PROSE: resolved vs unresolved_target, per phrase ===")
    pr = d[d.source == "prose"]
    t = pr.groupby(["signal_type","phrase"]).agg(hits=("phrase", "count"), resolved=("resolved", "sum"))
    t["unresolved_target"] = t.hits - t.resolved
    t["resolve_rate"] = (t.resolved / t.hits).map("{:.1%}".format)
    print(t.sort_values("hits", ascending=False).to_string())
    print()
    print(f"TOTAL prose matches rejected as unresolved_target: "
          f"{int((~pr.resolved).sum())} of {len(pr)} ({(~pr.resolved).mean():.1%})")
    print()

    print("=== PROSE agreement with official list, by era (resolved only) ===")
    pe = pr[pr.resolved == True]
    pe = pe[pe.confirmed.notna()]
    if len(pe):
        t = pe.groupby("era").agg(n=("confirmed", "count"), correct=("confirmed", "sum"))
        t["agreement"] = (t.correct / t.n).map("{:.1%}".format)
        print(t.to_string())


if __name__ == "__main__":
    main()
