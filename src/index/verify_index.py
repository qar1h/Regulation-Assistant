"""Full-index checks for S4: the built local Qdrant collection against `search_entries.jsonl`, the
verified embedding cache and an exact NumPy reference.

These are index correctness checks, not a retrieval evaluation. Queries are deterministic mixtures
of the collection's own vectors (no question text, and nothing from the gold questions), so no
model is loaded and nothing is tuned.

1. **One to one.** 5,013 points, one per entry; each point id is `point_id(entry_id)`; each payload
   equals `payload_for(entry)`; each vector is the entry's cached vector (to float32 precision).
2. **Persistence.** Fixed queries run, the client is closed, the database is reopened from disk:
   same count, same payloads, same results.
3. **Filter before ranking, against NumPy.** For every case (a date, a configuration and a query):
   - the filter admits exactly the entries whose windows cover the date (`SearchEntry.covers`)
   - no returned point is ineligible
   - Qdrant's top 50 equals the NumPy reference over the same eligible set. Rank by rank, the
     scores agree within `TOL`; ids may differ only where the reference scores of both ids agree
     within `TOL` (a tie), and such swaps are counted.
   Dates: the snapshot, historical dates, commencement starts ±1 day, both withdrawal rounds ±1 day,
   every graph-closure and assumed-closure end ±1 day, 12179's switch, 12567 and 12721's starts, and
   dates before any text (empty set). Every date runs under all four configurations.
4. **Targeted.** 12179's span alone and full parent; 12567 and 12721 only without their
   unknown-start items; withdrawn entries queried with their own vectors on the snapshot date.
5. **Gap.** The real collection has no entry with two periods. A temporary in-memory collection
   holds every real point plus one synthetic two-period point; a date in its gap must not admit it.

Writes `data/notes/phase5_s4_index_check.json`.

    ./venv/Scripts/python.exe -m src.index.verify_index
"""
import json
import sys
from datetime import date, timedelta

import numpy as np

from src.index import build_index as X
from src.index import build_search_entries as bse
from src.index import embed
from src.retrieve.contracts import (Corpus, EntryVariant, EntryWindows, Interval, SearchEntry,
                                    UnitKind, text_sha256)
from src.retrieve.eligibility import CONFIGS

OUT = X.ROOT / "data" / "notes" / "phase5_s4_index_check.json"
TOL = 1e-5            # float32 (Qdrant) against float64 (reference) cosine on unit vectors
LIMIT = 50
SEED = 20261222
SNAPSHOT = date(2026, 9, 12)
DAY = timedelta(days=1)


def around(d):
    return [d - DAY, d, d + DAY]


def case_dates(entries):
    """[(label, date)], deterministic."""
    dz, dg, da, ds = CONFIGS
    out = [("snapshot", SNAPSHOT)]
    out += [("historical", date(*x)) for x in ((1999, 6, 30), (2003, 3, 31), (2008, 1, 1),
                                               (2012, 7, 1), (2016, 1, 1), (2019, 3, 31),
                                               (2021, 3, 15), (2023, 6, 30), (2025, 6, 1))]
    starts = sorted({e.window(dz).intervals[0].valid_from for e in entries if e.window(dz).intervals})
    rng = np.random.default_rng(SEED)
    for i in sorted(rng.choice(len(starts), size=12, replace=False)):
        out += [("commencement", d) for d in around(starts[i])]
    for w in (date(2025, 11, 28), date(2026, 7, 31)):
        out += [("withdrawal", d) for d in around(w)]

    def ends(a, b):
        return sorted({e.window(b).intervals[-1].valid_until for e in entries
                       if e.window(b).intervals and e.window(b).intervals[-1].valid_until
                       and e.window(a).intervals != e.window(b).intervals})
    for d0 in ends(dz, dg):
        out += [("graph_closure", d) for d in around(d0)]
    for d0 in ends(dg, da):
        out += [("assumed_closure", d) for d in around(d0)]
    for d0 in ends(da, ds):
        out += [("unverified_closure", d) for d in around(d0)]
    out += [("12179", d) for d in (date(2022, 3, 31), date(2022, 4, 1), date(2022, 9, 30),
                                   date(2022, 10, 1), date(2025, 11, 27), date(2025, 11, 28))]
    out += [("12567_12721", d) for d in (date(2023, 11, 15), date(2023, 11, 16), date(2024, 8, 15),
                                         date(2024, 8, 16), date(2024, 12, 1))]
    first = min(i.valid_from for e in entries for w in e.windows for i in w.intervals)
    out += [("empty", d) for d in (date(1990, 1, 1), first - DAY)]
    seen, uniq = set(), []
    for lab, d in out:
        if (lab, d) not in seen:
            seen.add((lab, d))
            uniq.append((lab, d))
    return uniq


def compare(entries, matrix, mask, got, query):
    """Qdrant's list `got` against the exact reference over `mask`."""
    idx = np.flatnonzero(mask)
    m = matrix.astype(np.float64)
    m /= np.linalg.norm(m, axis=1, keepdims=True)
    q = np.asarray(query, np.float64)
    q /= np.linalg.norm(q)
    full = {entries[i].entry_id: float(m[i] @ q) for i in idx}
    order = sorted(full, key=lambda k: (-full[k], k))[:LIMIT]
    res = {"eligible": int(mask.sum()), "returned": len(got), "ineligible_returned": 0,
           "tie_swaps": 0, "max_score_diff": 0.0, "ok": True}
    if len(got) != len(order):
        res["ok"] = False
        return res
    for r, (eid, score) in enumerate(got):
        if eid not in full:
            res["ineligible_returned"] += 1
            res["ok"] = False
            continue
        res["max_score_diff"] = max(res["max_score_diff"], abs(score - full[order[r]]),
                                    abs(score - full[eid]))
        if eid != order[r]:
            if abs(full[eid] - full[order[r]]) <= TOL:
                res["tie_swaps"] += 1
            else:
                res["ok"] = False
    if order:
        cut = full[order[-1]] + TOL           # everything clearly above the last rank must be there
        if {k for k in order if full[k] > cut} - {e for e, _ in got}:
            res["ok"] = False
    if res["max_score_diff"] > TOL:
        res["ok"] = False
    return res


def query_for(rng, matrix, anchor=None):
    """A deterministic unit query: an anchor (or random) vector, a second vector, a little noise."""
    a = matrix[anchor] if anchor is not None else matrix[rng.integers(len(matrix))]
    b = matrix[rng.integers(len(matrix))]
    q = a.astype(np.float64) + 0.5 * b + 0.05 * rng.standard_normal(matrix.shape[1])
    return (q / np.linalg.norm(q)).astype(np.float32)


def scroll_all(client, name=X.COLLECTION):
    pts, offset = [], None
    while True:
        batch, offset = client.scroll(name, limit=1024, offset=offset, with_payload=True,
                                      with_vectors=True)
        pts += batch
        if offset is None:
            return pts


def main():
    entries = bse.load()
    config = embed.EmbeddingConfig.local()
    cache = embed.EmbeddingCache.open(embed.CACHE_DIR, config, create=False)
    _, matrix = embed.vectors_for(entries, cache)
    by_id = {e.entry_id: i for i, e in enumerate(entries)}
    report = {"entries": len(entries), "checks": {}}
    fails = []

    def check(name, ok, detail=None):
        report["checks"][name] = {"ok": bool(ok), **({"detail": detail} if detail is not None else {})}
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f": {detail}" if detail is not None else ""))
        if not ok:
            fails.append(name)

    # 1. one to one --------------------------------------------------------------------------
    print("=== one point per entry ===")
    client = X.open_local()
    pts = scroll_all(client)
    check("point count = entries", client.count(X.COLLECTION).count == len(entries) == len(pts),
          {"points": client.count(X.COLLECTION).count, "entries": len(entries)})
    pid = {p.id: p for p in pts}
    check("point ids are uuid5(entry_id), one each",
          set(pid) == {X.point_id(e.entry_id) for e in entries} and len(pid) == len(entries))
    bad_payload = [e.entry_id for e in entries if pid[X.point_id(e.entry_id)].payload != X.payload_for(e, CONFIGS)]
    check("every payload equals the entry's (identity, hashes, provenance, four configurations)",
          not bad_payload, {"mismatches": len(bad_payload)})
    vdiff = max(float(np.abs(np.asarray(pid[X.point_id(e.entry_id)].vector, np.float32) - matrix[i]).max())
                for i, e in enumerate(entries))
    check("every stored vector is the entry's cached vector", vdiff <= 1e-6, {"max_abs_diff": vdiff})
    shared = {}
    for e in entries:
        shared.setdefault(e.text_hash, []).append(e)
    groups = [g for g in shared.values() if len(g) > 1]
    check("shared texts: one vector, separate points and payloads",
          all(len({X.point_id(e.entry_id) for e in g}) == len(g)
              and all(np.array_equal(pid[X.point_id(g[0].entry_id)].vector, pid[X.point_id(e.entry_id)].vector)
                      for e in g) for g in groups),
          {"texts": len(groups), "entries": sum(len(g) for g in groups)})

    # 2. persistence -------------------------------------------------------------------------
    print("\n=== persistence ===")
    rng = np.random.default_rng(SEED + 1)
    fixed = [(query_for(rng, matrix), d, c) for d in (SNAPSHOT, date(2021, 3, 15), date(2012, 7, 1))
             for c in CONFIGS]
    before = [X.search(client, q, d, c, LIMIT) for q, d, c in fixed]
    client.close()
    client = X.open_local()
    after = [X.search(client, q, d, c, LIMIT) for q, d, c in fixed]
    pts2 = {p.id: p.payload for p in scroll_all(client)}
    check("reopened from disk: same count, payloads and results for 12 fixed queries",
          client.count(X.COLLECTION).count == len(entries) and before == after
          and pts2 == {k: p.payload for k, p in pid.items()})

    # 3. filter before ranking against NumPy -------------------------------------------------
    print("\n=== exact filtered search = NumPy, on every case date x four configurations ===")
    dates = case_dates(entries)
    rows, admitted_bad = [], []
    rng = np.random.default_rng(SEED + 2)
    for lab, d in dates:
        for c in CONFIGS:
            mask = np.array([e.covers(d, c) for e in entries], dtype=bool)
            want = {entries[i].entry_id for i in np.flatnonzero(mask)}
            if X.eligible_ids(client, d, c) != want:
                admitted_bad.append((lab, d.isoformat(), c.value))
            q = query_for(rng, matrix)
            r = compare(entries, matrix, mask, X.search(client, q, d, c, LIMIT), q)
            rows.append({"label": lab, "date": d.isoformat(), "config": c.value, **r})
    check("the filter admits exactly the covering entries, every case", not admitted_bad,
          {"cases": len(rows), "mismatches": admitted_bad[:5]})
    check("no ineligible point returned in any case", all(r["ineligible_returned"] == 0 for r in rows))
    nonempty = [r for r in rows if r["eligible"]]
    check("Qdrant = NumPy within the tolerance, ties handled",
          all(r["ok"] for r in rows),
          {"cases": len(rows), "non_empty": len(nonempty), "empty": len(rows) - len(nonempty),
           "tie_swaps": sum(r["tie_swaps"] for r in rows),
           "max_score_diff": max(r["max_score_diff"] for r in rows), "tolerance": TOL,
           "failed": [r for r in rows if not r["ok"]][:5]})
    labels = sorted({r["label"] for r in rows})
    check("every case kind ran under all four configurations",
          all({r["config"] for r in rows if r["label"] == lab} == {c.value for c in CONFIGS} for lab in labels),
          {lab: sum(1 for r in rows if r["label"] == lab) for lab in labels})
    check("empty dates return nothing", all(r["returned"] == 0 for r in rows if r["label"] == "empty")
          and any(r["label"] == "empty" for r in rows))

    # 4. targeted ----------------------------------------------------------------------------
    print("\n=== targeted variants ===")
    span, parent = "12179::clau-9#3.1(d)", "12179::clau-9"
    ok = True
    for c in CONFIGS:
        for d, want in ((date(2022, 3, 31), set()), (date(2022, 4, 1), {span}), (date(2022, 9, 30), {span}),
                        (date(2022, 10, 1), {parent}), (date(2025, 11, 27), {parent}), (date(2025, 11, 28), set())):
            ok &= X.eligible_ids(client, d, c) & {span, parent} == want
            for eid in (span, parent):          # queried with its own vector, it is found iff eligible
                hit = eid in {e for e, _ in X.search(client, matrix[by_id[eid]], d, c, 5)}
                ok &= hit == (eid in want)
    check("12179: item (d) alone 2022-04-01 to 09-30, then only the full parent, never both", ok)
    cut_ids = [e.entry_id for e in entries if e.document_id in (12567, 12721) and e.cut]
    plain = ["12567::clau-4", "12721::clau-2.2"]
    ok = not (set(plain) & set(by_id)) and len(cut_ids) == 2
    for eid in cut_ids:
        e = entries[by_id[eid]]
        start = e.window(CONFIGS[1]).intervals[0].valid_from
        for c in CONFIGS:
            for d in around(start) + [date(2024, 12, 1), date(2025, 11, 27)]:
                hit = eid in {x for x, _ in X.search(client, matrix[by_id[eid]], d, c, LIMIT)}
                ok &= hit == e.covers(d, c)
    check("12567 and 12721: searchable only without their unknown-start items, on their dates", ok,
          {"entries": cut_ids})
    withdrawn = [i for i, e in enumerate(entries) if e.corpus is Corpus.WITHDRAWN]
    pick = sorted(np.random.default_rng(SEED + 3).choice(len(withdrawn), 20, replace=False))
    twins = [withdrawn[i] for i in pick] + [i for i, e in enumerate(entries) if e.document_id == 12382][:5]
    ok = True
    for i in twins:
        for c in CONFIGS:
            res = X.search(client, matrix[i], SNAPSHOT, c, LIMIT)
            ok &= entries[i].entry_id not in {e for e, _ in res} and all(
                entries[by_id[e]].covers(SNAPSHOT, c) for e, _ in res)
    check("withdrawn entries queried with their own vectors on the snapshot: absent, all hits live", ok,
          {"queries": len(twins) * len(CONFIGS)})
    client.close()

    # 5. gap -----------------------------------------------------------------------------------
    print("\n=== two periods with an ineligible gap (temporary collection) ===")
    from qdrant_client import QdrantClient
    mem = QdrantClient(":memory:")
    X.create(mem, matrix.shape[1], "gap")
    X.upsert(mem, entries, matrix, CONFIGS, "gap")
    text = "Synthetic gap entry."
    gap = SearchEntry(
        entry_id="990001::clau-1", variant=EntryVariant.WHOLE_UNIT, shown_unit_id="990001::clau-1",
        shown_unit_kind=UnitKind.CHUNK, chunk_id="990001::clau-1", document_id=990001,
        corpus=Corpus.WITHDRAWN, text=text, text_hash=text_sha256(text), source_text_hash=text_sha256(text),
        source_segments=((0, len(text)),),
        windows=tuple(EntryWindows(config=c, intervals=(Interval(date(2015, 1, 1), date(2016, 1, 1)),
                                                        Interval(date(2018, 1, 1), date(2019, 1, 1))))
                      for c in CONFIGS))
    qv = matrix[:1]
    X.upsert(mem, [gap], qv, CONFIGS, "gap")
    ok = True
    for c in CONFIGS:
        for d, want in ((date(2014, 12, 31), False), (date(2015, 1, 1), True), (date(2015, 12, 31), True),
                        (date(2016, 1, 1), False), (date(2017, 1, 1), False), (date(2017, 12, 31), False),
                        (date(2018, 1, 1), True), (date(2018, 12, 31), True), (date(2019, 1, 1), False)):
            res = {e for e, _ in X.search(mem, qv[0], d, c, LIMIT, "gap")}
            ok &= ("990001::clau-1" in res) == want and ("990001::clau-1" in X.eligible_ids(mem, d, c, "gap")) == want
    check("with all 5,013 real points present, the gap date never admits the two-period point", ok)

    report["cases"] = rows
    report["ok"] = not fails
    OUT.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(f"\nwrote {OUT.relative_to(X.ROOT)}")
    print("PASS" if not fails else f"FAIL ({len(fails)})")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
