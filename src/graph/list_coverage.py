"""How complete is RBI's official withdrawal list, by era and by department?

The list is treated by most of the literature -- and by this project until now
-- as ground truth. It is not. It is one of four imperfect sources, and its
coverage of older NBFC circulars is systematically poor.

    python -m src.graph.list_coverage
"""
import json
import pathlib
import re

import pandas as pd

from ..parse.normalize import normalize_ref

LISTS = ["withdrawn_dor", "withdrawn_dos", "withdrawn_rra2"]
EDGES = pathlib.Path("data/graph/candidate_edges.jsonl")
DOCS = pathlib.Path("data/parsed/documents.jsonl")

# Departmental prefix at the head of a reference: DNBS, DBOD, DOR, DPSS, RPCD...
PREFIX = re.compile(r"^([A-Z]{2,6})")


def dept_prefix(ref):
    if not ref:
        return "(none)"
    r = normalize_ref(str(ref))
    r = re.sub(r"^RBI/\d{4}-\d{2,4}/\d+", "", r).strip("/ .")
    r = re.sub(r"^NOTIFICATIONNO\.?", "", r)
    m = PREFIX.match(r)
    return m.group(1) if m else "(other)"


def load_lists():
    frames = []
    for name in LISTS:
        p = pathlib.Path(f"data/lists/{name}.csv")
        if not p.exists():
            continue
        x = pd.read_csv(p)
        x["list"] = name
        frames.append(x)
    w = pd.concat(frames, ignore_index=True)
    w["prefix"] = w.circular_number.map(dept_prefix)
    w["year"] = pd.to_numeric(w.date_iso.astype(str).str[:4], errors="coerce")
    w["norm"] = w.circular_number.map(lambda x: normalize_ref(str(x)))
    return w


def main():
    w = load_lists()
    ids = {int(x) for x in w.doc_id.dropna()}
    refs = set(w.norm.dropna())

    print(f"withdrawal-list rows: {len(w)}")
    print(f"  with a resolvable doc_id  : {len(ids)} ({len(ids)/len(w):.1%})")
    print(f"  distinct reference strings: {len(refs)}")
    print()

    print("=== list rows by 5-year band: where does the record thin out? ===")
    by_year = w.groupby(w.year // 5 * 5).agg(
        rows=("circular_number", "count"),
        with_doc_id=("doc_id", lambda s: s.notna().sum()))
    by_year["id_rate"] = (by_year.with_doc_id / by_year.rows).map("{:.0%}".format)
    print(by_year.to_string())
    print()

    print("=== list rows by department prefix (top 15) ===")
    print(w.prefix.value_counts().head(15).to_string())
    print()

    edges = [json.loads(l) for l in EDGES.open(encoding="utf-8")]
    docs = {d["id"]: d for d in (json.loads(l) for l in DOCS.open(encoding="utf-8"))}
    ann = [e for e in edges if e["source"] == "annex_link"]

    rows = []
    for e in ann:
        ref = e.get("target_ref") or ""
        core = re.sub(r"DATED.*$", "", ref)
        core = re.sub(r"^RBI/\d{4}-\d{2,4}/\d+", "", core).strip("/ .")
        on_list = (e.get("superseded_id") in ids) or (ref in refs) or (
            len(core) >= 9 and any(core in r or r in core for r in refs if len(r) >= 9))
        rows.append({
            "superseded_id": e["superseded_id"],
            "prefix": dept_prefix(core or ref),
            "era": docs.get(e["superseding_id"], {}).get("era", ""),
            "on_list": bool(on_list),
        })
    a = pd.DataFrame(rows).drop_duplicates(subset=["superseded_id"])
    print(f"=== distinct annex-linked repealed circulars: {len(a)} ===")
    print(f"  present on a withdrawal list: {int(a.on_list.sum())} ({a.on_list.mean():.1%})")
    print(f"  ABSENT                      : {int((~a.on_list).sum())} ({1 - a.on_list.mean():.1%})")
    print()

    print("=== annex targets, BY DEPARTMENT PREFIX ===")
    t = a.groupby("prefix").agg(n=("on_list", "count"), on_list=("on_list", "sum"))
    t["absent"] = t.n - t.on_list
    t["coverage"] = (t.on_list / t.n).map("{:.0%}".format)
    t["list_rows_for_prefix"] = t.index.map(lambda p: int((w.prefix == p).sum()))
    print(t.sort_values("n", ascending=False).head(12).to_string())
    print()

    print("=== annex targets, BY ERA of the superseding document ===")
    t2 = a.groupby("era").agg(n=("on_list", "count"), on_list=("on_list", "sum"))
    t2["absent"] = t2.n - t2.on_list
    t2["coverage"] = (t2.on_list / t2.n).map("{:.0%}".format)
    print(t2.to_string())

    a.to_csv("data/notes/list_coverage.csv", index=False)
    print("\nwrote data/notes/list_coverage.csv")


if __name__ == "__main__":
    main()
