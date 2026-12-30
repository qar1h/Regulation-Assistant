"""S4 dense index: the eligibility filter reaches Qdrant before ranking, and agrees with NumPy.

Uses Qdrant's local in-memory mode (`QdrantClient(":memory:")`), the real search entries and their
windows, and synthetic unit vectors: no model and no embedding cache is needed, and nothing is
written. The full index is not built here.

What is shown:

- the nested filter admits exactly the entries whose own windows cover the date, on every interval
  boundary and the days either side, under all four configurations
- a flat filter over the same arrays would wrongly admit an entry in the gap between two periods
- exact filtered search equals an independent NumPy reference (mask, then exact cosine), allowing
  only for ties
- an ineligible entry with the query's own vector cannot displace an eligible one
- historical and snapshot dates select the right text variant of 12179, 12567 and 12721
- a date with no eligible entry returns nothing

    ./venv/Scripts/python.exe -m tests.test_index
"""
import random
import sys
from datetime import date, timedelta

import numpy as np

sys.path.insert(0, ".")
from qdrant_client import QdrantClient, models                             # noqa: E402

from src.index import build_index as X                                     # noqa: E402
from src.index import build_search_entries as B                            # noqa: E402
from src.retrieve.contracts import (Corpus, EligibilityConfig, EntryVariant,  # noqa: E402
                                    EntryWindows, Interval, SearchEntry, UnitKind, text_sha256)
from src.retrieve.eligibility import CONFIGS                               # noqa: E402

D = date
CFG = EligibilityConfig
DIM = 32
TIE = 1e-5          # float32 dot products of unit vectors: Qdrant computes in float32


def unit_rows(n, seed, dim=DIM):
    v = np.random.default_rng(seed).standard_normal((n, dim))
    return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)


def same_ranking(got, want, tol=TIE):
    """Equal ids in order, except that entries whose scores tie within tol may swap; scores agree."""
    if len(got) != len(want):
        return False
    for (gi, gs), (wi, ws) in zip(got, want):
        if abs(gs - ws) > tol:
            return False
    gs = {i for i, _ in got}
    ws = {i for i, _ in want}
    if gs == ws:
        return True
    # A difference is allowed only among entries tied at the cut-off score.
    cut = want[-1][1]
    return {i for i, s in got if s > cut + tol} == {i for i, s in want if s > cut + tol}


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    entries = B.load()
    mat = unit_rows(len(entries), 7)
    client = QdrantClient(":memory:")
    X.create(client, DIM, "t")
    X.upsert(client, entries, mat, CONFIGS, "t")
    check("one point per entry, ids from entry ids", (client.count("t").count, len({X.point_id(e.entry_id)
                                                                                     for e in entries})),
          (len(entries), len(entries)))
    p = client.retrieve("t", [X.point_id("12179::clau-9")], with_payload=True)[0].payload
    check("payload: identity and per-configuration periods as day numbers, no text",
          (p["entry_id"], p["periods__dates_and_graph"], "text" in p),
          ("12179::clau-9", [{"from": D(2022, 10, 1).toordinal(), "until": D(2025, 11, 28).toordinal()}], False))
    live = next(e for e in entries if e.corpus is Corpus.LIVE)
    check("an open end is stored as 9999-12-31, never null",
          client.retrieve("t", [X.point_id(live.entry_id)], with_payload=True)[0].payload["periods__dates_only"],
          [{"from": D(2026, 9, 12).toordinal(), "until": X.OPEN_UNTIL}])

    print("\n=== the filter admits exactly the eligible entries ===")
    bounds = sorted({x for e in entries for w in e.windows for i in w.intervals
                     for x in (i.valid_from, i.valid_until) if x})
    dates = sorted({b + timedelta(days=k) for b in bounds for k in (-1, 0, 1)} |
                   {D(1990, 1, 1), D(2026, 9, 12), D(2026, 12, 22)})
    rnd = random.Random(20261222)
    sample = sorted(rnd.sample(dates, min(60, len(dates)))) + [D(2022, 3, 31), D(2022, 4, 1), D(2022, 9, 30),
                                                                D(2022, 10, 1), D(2025, 11, 27), D(2025, 11, 28)]
    bad = []
    for cfg in CONFIGS:
        for d in sample:
            want = {e.entry_id for e in entries if e.covers(d, cfg)}
            got = X.eligible_ids(client, d, cfg, "t")
            if got != want:
                bad.append((cfg.value, d, len(got ^ want)))
    check(f"Qdrant's filter = SearchEntry.covers() on {len(sample)} dates (boundaries ±1 day, sampled) "
          "x 4 configurations", bad, [])

    print("\n=== multiple periods: one period must hold both bounds ===")
    gap = SearchEntry(entry_id="990001::clau-1", variant=EntryVariant.WHOLE_UNIT,
                      shown_unit_id="990001::clau-1", shown_unit_kind=UnitKind.CHUNK,
                      chunk_id="990001::clau-1", document_id=990001, corpus=Corpus.WITHDRAWN, text="x",
                      text_hash=text_sha256("x"), source_text_hash=text_sha256("x"),
                      source_segments=((0, 1),),
                      windows=tuple(EntryWindows(config=c, intervals=(
                          Interval(D(2020, 1, 1), D(2021, 1, 1)), Interval(D(2023, 1, 1), D(2024, 1, 1))))
                          for c in CONFIGS))
    c2 = QdrantClient(":memory:")
    X.create(c2, DIM, "g")
    X.upsert(c2, [gap], unit_rows(1, 1), CONFIGS, "g")
    check("nested filter: in the first period, in the gap, in the second, after",
          [bool(X.eligible_ids(c2, d, CFG.DATES_ONLY, "g")) for d in
           (D(2020, 6, 1), D(2021, 1, 1), D(2022, 6, 1), D(2023, 6, 1), D(2024, 1, 1))],
          [True, False, False, True, False])
    flat = models.Filter(must=[
        models.FieldCondition(key="periods__dates_only[].from", range=models.Range(lte=D(2022, 6, 1).toordinal())),
        models.FieldCondition(key="periods__dates_only[].until", range=models.Range(gt=D(2022, 6, 1).toordinal()))])
    hit = c2.scroll("g", scroll_filter=flat, limit=10)[0]
    check("negative control: a flat filter over the same arrays admits the entry inside the gap "
          "(start of one period, end of another)", len(hit), 1)

    print("\n=== exact filtered search = NumPy reference ===")
    queries = unit_rows(50, 11)
    bad, ties = [], 0
    for k in range(50):
        cfg = CONFIGS[k % 4]
        d = rnd.choice(dates)
        got = X.search(client, queries[k], d, cfg, limit=20, name="t")
        want = X.numpy_search(entries, mat, queries[k], d, cfg, limit=20)
        if not same_ranking(got, want):
            bad.append((k, cfg.value, d))
        if [i for i, _ in got] != [i for i, _ in want]:
            ties += 1
        allowed = {e.entry_id for e in entries if e.covers(d, cfg)}
        if {i for i, _ in got} - allowed:
            bad.append(("ineligible returned", k))
    check(f"50 (query, date, configuration) pairs: same top 20 and scores within {TIE} "
          f"({ties} differ only by tied order)", bad, [])

    print("\n=== an ineligible twin cannot displace eligible text ===")
    by_id = {e.entry_id: i for i, e in enumerate(entries)}
    twin = by_id["12382::clau-8"] if "12382::clau-8" in by_id else next(
        i for i, e in enumerate(entries) if e.document_id == 12382)
    q = mat[twin]
    d = D(2026, 9, 12)
    res = X.search(client, q, d, CFG.DATES_AND_GRAPH, limit=5, name="t")
    check("querying with a withdrawn entry's own vector on the snapshot date: it is absent, the top hit is live",
          (entries[twin].entry_id in {i for i, _ in res}, entries[by_id[res[0][0]]].corpus is Corpus.LIVE),
          (False, True))
    d_hist = next(i.valid_from for w in entries[twin].windows for i in w.intervals)
    res = X.search(client, q, d_hist, CFG.DATES_AND_GRAPH, limit=1, name="t")
    check("on a date it is eligible, the same query ranks it first with score 1",
          (res[0][0], round(res[0][1], 4)), (entries[twin].entry_id, 1.0))

    print("\n=== the right text variant for the date ===")

    def chunk_hits(d, cfg, cid):
        return sorted(i for i in X.eligible_ids(client, d, cfg, "t") if i.split("|")[0].split("#")[0] == cid)
    for cfg in CONFIGS:
        check(f"[{cfg.value}] 12179::clau-9 on 2022-03-31, 04-01, 09-30, 10-01, 2025-11-28",
              [chunk_hits(d, cfg, "12179::clau-9") for d in
               (D(2022, 3, 31), D(2022, 4, 1), D(2022, 9, 30), D(2022, 10, 1), D(2025, 11, 28))],
              [[], ["12179::clau-9#3.1(d)"], ["12179::clau-9#3.1(d)"], ["12179::clau-9"], []])
        check(f"[{cfg.value}] 12567 and 12721 are only ever searched without their unknown-start items",
              (chunk_hits(D(2024, 1, 1), cfg, "12567::clau-4"), chunk_hits(D(2024, 12, 1), cfg, "12721::clau-2.2")),
              (["12567::clau-4|minus:12567::clau-4#2C(a)"], ["12721::clau-2.2|minus:12721::clau-2.2#I(f)(ii)"]))
    snap = X.eligible_ids(client, D(2026, 9, 12), CFG.DATES_AND_GRAPH, "t")
    check("the snapshot date admits exactly the 1,001 live entries", (len(snap), {entries[by_id[i]].corpus for i in snap}),
          (1001, {Corpus.LIVE}))

    print("\n=== no eligible entry, no candidate ===")
    check("1990-01-01: the filter admits nothing and search returns nothing",
          (X.eligible_ids(client, D(1990, 1, 1), CFG.DATES_ONLY, "t"),
           X.search(client, queries[0], D(1990, 1, 1), CFG.DATES_ONLY, name="t"),
           X.numpy_search(entries, mat, queries[0], D(1990, 1, 1), CFG.DATES_ONLY)), (set(), [], []))

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    for f_ in failures:
        print("  -", f_)
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
