"""S5 hybrid retrieval: grouping, ties, fusion, forced inclusion, segments, and the S6 handoff.

Part 1 is synthetic: hand-made `SearchEntry` records in an in-memory Qdrant collection, built with
the real `build_index` code, and a fixed query vector (no model). Part 2 uses the real entries,
the real local index (read only), the bge-m3 query encoder and the excluded-evidence lookup, on
development phrasings and hand-written questions only: no gold question is read.

What is shown (synthetic):

- many identical texts at the top are one group with every eligible member, fetched past the first
  limit; a member a backend did not return is recovered; an ineligible member is never a member
- different texts with identical scores stay separate and are ordered by stable identity; a tie
  across the budget's boundary is recorded and decided the same way whatever the input order
- fewer groups than the budget; an empty eligible set
- highly similar ineligible text displaces nothing, in dense or BM25
- RRF: equal weights, k=60, a missing method adds nothing, raw scores never combined, ties
  deterministic
- forced inclusion of named documents and paragraphs, with reasons and no score; overflow kept;
  a named document that is not eligible is reported, not forced
- a question needing clarification is never searched
- periods keep every segment, gap-free; identical eligible sets are searched once; one embedding
- snapshot gap, after-snapshot, future and snapshot-bound segments
- coexisting same-title documents listed, never excluded, and left-out ones reported
- every pool member is eligible on its own segment's first and last day (`handoff.check`)
- results are identical across runs and after closing and reopening a local store
- a filter-after-ranking backend is caught (`FilterViolation`)

    ./venv/Scripts/python.exe -m tests.test_search            # synthetic and real
    ./venv/Scripts/python.exe -m tests.test_search --synthetic
"""
import copy
import dataclasses
import hashlib
import json
import pathlib
import random
import shutil
import sys
import tempfile
from datetime import date, timedelta

import numpy as np

sys.path.insert(0, ".")
from qdrant_client import QdrantClient                                      # noqa: E402

from src.index import build_index as X                                     # noqa: E402
from src.retrieve import dense as DN                                       # noqa: E402
from src.retrieve import handoff                                           # noqa: E402
from src.retrieve import search as S                                       # noqa: E402
from src.retrieve import settings as ST                                    # noqa: E402
from src.retrieve.contracts import (SNAPSHOT_DATE, CompareAnchor, Comparison, Corpus,  # noqa: E402
                                    DateGranularity, DateLimit, DateSource, EligibilityConfig,
                                    EntryVariant, EntryWindows, Intent, Interval, NamedParagraph,
                                    ParsedQuery, ParseStatus, Period, ProvisionKind, ProvisionRef,
                                    QueryPlan, SearchEntry, UnitKind, text_sha256)
from src.retrieve.eligibility import CONFIGS                               # noqa: E402
from src.retrieve.fusion import (BoundaryNotCovered, GroupingError,  # noqa: E402
                                 group_ranking, rrf)

D = date
REF = D(2026, 12, 23)
SET = ST.load()                 # the approved settings, from config.yaml
TOL = SET.fusion.group_score_tolerance


def fusion_with(**kw):
    return dataclasses.replace(SET.fusion, **kw)
DIM = 8
CFG = EligibilityConfig.DATES_AND_GRAPH


def mk(entry_id, doc, text, intervals, clause_ref=None, corpus=Corpus.WITHDRAWN):
    return SearchEntry(
        entry_id=entry_id, variant=EntryVariant.WHOLE_UNIT, shown_unit_id=entry_id,
        shown_unit_kind=UnitKind.CHUNK, chunk_id=entry_id, document_id=doc, corpus=corpus,
        text=text, text_hash=text_sha256(text), source_text_hash=text_sha256(text),
        source_segments=((0, len(text)),),
        windows=tuple(EntryWindows(config=c, intervals=tuple(Interval(a, b) for a, b in intervals))
                      for c in CONFIGS),
        clause_ref=clause_ref)


def vec(*w):
    v = np.zeros(DIM, dtype=np.float64)
    v[:len(w)] = w
    return (v / np.linalg.norm(v)).astype(np.float32)


Q = vec(1.0)


class FakeEncoder:
    def __init__(self, v=Q):
        self.v, self.calls = v, 0

    def encode(self, text):
        self.calls += 1
        return self.v

    def describe(self):
        return {"model_id": "synthetic", "fingerprint": "synthetic"}


def retriever(entries, vectors, docs=None, fusion=None, client=None, name="t", exhaustive=True):
    if client is None:
        client = QdrantClient(":memory:")
    X.create(client, DIM, name)
    X.upsert(client, entries, np.array(vectors, dtype=np.float32), CONFIGS, name)
    data = S.SearchData(entries, (), docs or {})
    vmap = {}
    for e, v in zip(entries, vectors):
        vmap.setdefault(e.text_hash, np.asarray(v, dtype=np.float64))
    r = S.Retriever(data, DN.DenseSearcher(client=client, name=name, vectors=vmap, exhaustive=exhaustive),
                    FakeEncoder(), None,
                    dataclasses.replace(SET, fusion=fusion or SET.fusion))
    return r, client


def pq(question, as_of=None, window=None, gran=None, named=(), paras=(), compare=None,
       intent=Intent.POINT_IN_TIME, source=DateSource.EXPLICIT_TEXT, limits=(), issues=(), ambiguities=(),
       provs=()):
    if as_of is not None:
        gran = DateGranularity.DAY
    plan = QueryPlan(intent=intent, date_source=source, as_of=as_of, as_of_window=window,
                     date_granularity=gran, compare=compare, named_documents=tuple(named),
                     named_paragraphs=tuple(paras), date_limits=tuple(limits), plan_issues=tuple(issues))
    return ParsedQuery(question=question, reference_date=REF, status=ParseStatus.OK,
                       intent_candidates=(intent,), plan=plan, date_limits=tuple(limits),
                       ambiguities=tuple(ambiguities), provisions=tuple(provs))


def strip(res):
    r = copy.deepcopy(res)
    r.pop("timings", None)
    r.pop("counters", None)
    for s in r.get("searches", {}).values():
        for x in s["dense"].get("fetch_log", []):
            x.pop("seconds", None)
    return r


OPEN = [(D(2010, 1, 1), None)]


def synthetic(check):
    print("grouping: identical texts, recovery, ineligible members")
    same = "NBFCs shall maintain a minimum Net Owned Fund of Rs 2 crore."
    ents = [mk(f"{i}::para-0", i, same, OPEN) for i in range(1, 61)]
    vecs = [Q] * 60
    for j in range(70):
        ents.append(mk(f"{100 + j}::para-0", 100 + j, f"Other provision number {j} on reporting.", OPEN))
        vecs.append(vec(1.0, 0.05 * (j + 1)))
    ents.append(mk("999::para-0", 999, same, [(D(2000, 1, 1), D(2005, 1, 1))]))   # same text, ineligible
    vecs.append(Q)
    old = DN.FIRST_LIMIT
    DN.FIRST_LIMIT = 8
    try:
        r, client = retriever(ents, vecs, exhaustive=False)
        res = r.retrieve(pq("What is the minimum Net Owned Fund for NBFCs?", as_of=D(2020, 1, 1)))
    finally:
        DN.FIRST_LIMIT = old
    sr = next(iter(res["searches"].values()))
    top = sr["dense"]["selected"][0]
    check("60 identical texts are one dense group holding all 60 eligible members",
          (len(top["members"]), top["text_hash"] == text_sha256(same)), (60, True))
    check("the ineligible source of the same text is not a member", "999::para-0" in top["members"], False)
    check("the budget counts groups, not entries: 50 groups selected", len(sr["dense"]["selected"]), 50)
    check("the fetch grew past the first limit until the boundary was exact",
          [x["limit"] for x in sr["dense"]["fetch_log"]], [8, 32, 128])
    check("handoff check passes", handoff.check(res, r.data), [])
    r_ex = S.Retriever(r.data, DN.DenseSearcher(client=client, name="t", vectors=r.dense.vectors),
                       FakeEncoder(), None)
    res_ex = r_ex.retrieve(pq("What is the minimum Net Owned Fund for NBFCs?", as_of=D(2020, 1, 1)))
    sx = next(iter(res_ex["searches"].values()))
    check("exhaustive mode: one call for the whole eligible set, the same 50 groups",
          ([x["limit"] for x in sx["dense"]["fetch_log"]], [g["text_hash"] for g in sx["dense"]["selected"]]),
          ([130], [g["text_hash"] for g in sr["dense"]["selected"]]))
    client.close()

    th = {e.entry_id: e.text_hash for e in ents}
    tx = {e.entry_id: e.text for e in ents}
    by_hash = {}
    for e in ents[:60]:
        by_hash.setdefault(e.text_hash, []).append(e.entry_id)
    g = group_ranking("dense", [("1::para-0", 1.0), ("2::para-0", 1.0)], by_hash, tx, th, 5, True, TOL)
    check("members a backend did not return are recovered from the eligible set",
          len(g.selected[0].recovered_members), 58)
    try:
        group_ranking("dense", [("999::para-0", 1.0)], by_hash, tx, th, 5, True, TOL)
        check("a ranked entry outside the eligible set is refused", False)
    except GroupingError:
        check("a ranked entry outside the eligible set is refused", True)
    try:
        group_ranking("dense", [("1::para-0", 1.0), ("2::para-0", 0.9)], by_hash, tx, th, 5, True, TOL)
        check("identical texts with different scores are refused", False)
    except GroupingError:
        check("identical texts with different scores are refused", True)
    bad_tx = dict(tx)
    bad_tx["2::para-0"] = "a different text under the same hash"
    try:
        group_ranking("dense", [("1::para-0", 1.0)], by_hash, bad_tx, th, 5, True, TOL)
        check("a hash shared by different texts is refused (identity check)", False)
    except GroupingError:
        check("a hash shared by different texts is refused (identity check)", True)

    print("ties: different texts, the boundary")
    tie = [mk(f"{i}::para-0", i, f"Distinct text {i} about limits.", OPEN) for i in (5, 3, 9, 1, 7)]
    tvecs = [vec(1.0, 0.5)] * 5

    def tie_run(order, budget):
        es = [tie[i] for i in order]
        r, client = retriever(es, [tvecs[i] for i in order],
                              fusion=fusion_with(dense_budget=budget, bm25_budget=budget))
        out = r.retrieve(pq("limits", as_of=D(2020, 1, 1)))
        client.close()
        return out

    a = tie_run([0, 1, 2, 3, 4], 3)
    b = tie_run([4, 2, 0, 3, 1], 3)
    sa = next(iter(a["searches"].values()))
    ids = [g["stable_key"] for g in sa["dense"]["selected"]]
    check("different texts with equal scores stay separate groups", len(sa["dense"]["selected"]), 3)
    check("...ordered by stable identity", ids, ["1::para-0", "3::para-0", "5::para-0"])
    bt = sa["dense"]["boundary_ties"]
    check("the tie across the boundary is recorded: 3 selected, 2 left out, by stable key",
          (len(bt["selected"]), len(bt["left_out"]), bt["decided_by"].startswith("stable_key")), (3, 2, True))
    check("the selection does not depend on insertion order", strip(a) == strip(b), True)
    try:
        group_ranking("dense", [("1::para-0", 0.9), ("3::para-0", 0.5)],
                      {"h1": ["1::para-0"], "h3": ["3::para-0"]}, {"1::para-0": "x", "3::para-0": "y"},
                      {"1::para-0": "h1", "3::para-0": "h3"}, 2, False, TOL)
        check("a truncated ranking that does not reach past the boundary is refused", False)
    except BoundaryNotCovered:
        check("a truncated ranking that does not reach past the boundary is refused", True)

    print("fewer groups than the budget; empty eligible set")
    few = [mk(f"{i}::para-0", i, f"Short text {i} on deposits.", OPEN) for i in range(1, 11)]
    r, client = retriever(few, [vec(1.0, 0.1 * i) for i in range(1, 11)])
    res = r.retrieve(pq("deposits", as_of=D(2020, 1, 1)))
    sr = next(iter(res["searches"].values()))
    check("10 texts: 10 dense groups, exhausted", (len(sr["dense"]["selected"]), sr["dense"]["exhausted"]),
          (10, True))
    res = r.retrieve(pq("deposits", as_of=D(2005, 1, 1)))
    sr = next(iter(res["searches"].values()))
    check("no eligible entry: empty lists, no error", (sr["eligible_entries"], sr["pool"]), (0, []))
    client.close()

    print("ineligible similar text displaces nothing (dense and BM25)")
    q = "ceiling on bank credit to NBFCs"
    disp = [mk("1::para-0", 1, "Bank finance: a general limit applies.", OPEN),
            mk("2::para-0", 2, "Ceiling on bank credit to NBFCs is 10 per cent.", [(D(2000, 1, 1), D(2015, 1, 1))])]
    r, client = retriever(disp, [vec(0.2, 1.0), Q])
    res = r.retrieve(pq(q, as_of=D(2020, 1, 1)))
    sr = next(iter(res["searches"].values()))
    members = {m for meth in ("dense", "bm25") for g in sr[meth]["selected"] for m in g["members"]}
    check("the ineligible exact match is in neither list", "2::para-0" in members, False)
    check("the eligible text is still ranked first by dense", sr["dense"]["selected"][0]["stable_key"], "1::para-0")
    check("BM25 lists only eligible entries", all(m == "1::para-0" for g in sr["bm25"]["selected"]
                                                   for m in g["members"]), True)

    print("filter-after-ranking is caught")
    bad = DN.DenseSearcher(client=client, name="t", exhaustive=False, search_fn=lambda v, d, c, limit: [
        (p.payload["entry_id"], p.score, p.vector) for p in client.query_points(
            "t", query=v.tolist(), limit=limit, with_payload=["entry_id"], with_vectors=True).points])
    try:
        bad.ranked(Q, D(2020, 1, 1), CFG, r.data.eligible(D(2020, 1, 1), CFG), r.data.hash_of, 50)
        check("a backend that ranks before filtering raises FilterViolation", False)
    except DN.FilterViolation:
        check("a backend that ranks before filtering raises FilterViolation", True)
    client.close()

    print("RRF")

    class G:
        def __init__(self, sel):
            self.selected = sel

    class RG:
        def __init__(self, h, rank, score, key):
            self.text_hash, self.rank, self.score, self.stable_key = h, rank, score, key

    dg = G([RG("a", 1, 0.9, "1"), RG("b", 2, 0.8, "2")])
    bg = G([RG("c", 1, 12.0, "3"), RG("a", 3, 4.0, "1")])
    f = rrf(dg, bg, SET.fusion)
    fa = {x.text_hash: x for x in f}
    check("RRF with k=60 and equal weights", round(fa["a"].rrf_score, 12), round(1 / 61 + 1 / 63, 12))
    check("a method that misses a group adds nothing", (fa["b"].bm25_contribution, fa["c"].dense_contribution),
          (0.0, 0.0))
    check("raw scores are kept and never combined", (fa["c"].bm25_score, fa["c"].rrf_score == 1 / 61), (12.0, True))
    check("equal fused scores: better rank, then stable key", [x.text_hash for x in f], ["a", "c", "b"])
    check("an empty list does not break fusion", [x.text_hash for x in rrf(G([]), bg, SET.fusion)], ["c", "a"])

    print("forced inclusion")
    docs = {7: {"title": "Master Direction on digital lending for regulated entities", "issue_date": "2022-09-02"}}
    fe = [mk(f"{i}::para-0", i, f"Gold loan limits and loan to value ratio, version {i}.", OPEN)
          for i in range(101, 141)]
    fv = [vec(1.0, 0.01 * i) for i in range(1, 41)]
    for j in range(7):
        fe.append(mk(f"7::clau-{j}", 7, f"Section on unrelated procedure {j}.", OPEN,
                     clause_ref=f"{j + 1}. Heading {j}"))
        fv.append(vec(0.0, 1.0))
    fe.append(mk("8::para-0", 8, "Withdrawn instruction text.", [(D(2001, 1, 1), D(2002, 1, 1))]))
    fv.append(vec(0.0, 1.0))
    r, client = retriever(fe, fv, docs, fusion=fusion_with(dense_budget=10, bm25_budget=10, fused_budget=10))
    res = r.retrieve(pq("gold loan limits", as_of=D(2020, 1, 1), named=(7, 8),
                        paras=(NamedParagraph(document_id=7, para="6"),
                               NamedParagraph(document_id=7, para="42"))))
    sr = next(iter(res["searches"].values()))
    forced = [g for g in sr["pool"] if g["origin"] == "forced"]
    fdocs = [g for g in forced if any(x["reason"] == "named_document" for x in g["forced_reasons"])]
    check("5 groups of the named document are forced into the pool", len(fdocs), 5)
    check("forced groups carry no fused score", {g["rrf_score"] for g in forced}, {None})
    check("its other 2 groups are kept as named overflow", len(sr["named_overflow"]), 2)
    para6 = [g for g in sr["pool"] if any(x.get("para") == "6" for x in g["forced_reasons"])]
    check("named paragraph 6 is in the pool with its reason", [m["entry_id"] for g in para6 for m in g["members"]],
          ["7::clau-5"])
    notes = {(n["document_id"], n.get("para")): n["status"] for n in sr["named"]}
    check("a named document not eligible is reported, never forced",
          (notes[(8, None)], any(m["document_id"] == 8 for g in sr["pool"] for m in g["members"])),
          ("named_not_eligible", False))
    check("a named paragraph that does not exist is reported, never fabricated",
          notes[(7, "42")], "named_paragraph_not_matched")
    check("fused part of the pool is the 10-group budget", sum(g["origin"] == "fused" for g in sr["pool"]), 10)
    check("handoff check passes", handoff.check(res, r.data), [])

    named_selection(check)
    provisions_and_explanations(check)

    print("clarification is never searched")
    from src.retrieve import query_parser as qp
    enc_calls = r.encoder.calls
    pc = qp.parse("What was the rule?", reference_date=REF, index=None)
    out = r.retrieve(pc)
    check("needs_clarification: no plan, no search, no embedding",
          (out["state"], out["searches"], out["endpoints"], r.encoder.calls == enc_calls),
          ("needs_clarification", {}, [], True))
    check("handoff check passes", handoff.check(out, r.data), [])
    client.close()

    print("periods, segments and reuse")
    pe = [mk("1::para-0", 1, "Rule A: limit is 10 per cent.", [(D(2015, 1, 1), D(2022, 3, 15))]),
          mk("2::para-0", 2, "Rule B: limit is 12 per cent.", [(D(2022, 3, 15), None)]),
          mk("3::para-0", 3, "Background text on limits.", [(D(2010, 1, 1), None)])]
    r, client = retriever(pe, [vec(1.0, 0.2), vec(1.0, 0.3), vec(1.0, 0.9)])
    res = r.retrieve(pq("limit", window=(D(2022, 3, 1), D(2022, 3, 31)), gran=DateGranularity.MONTH))
    segs = res["endpoints"][0]["segments"]
    check("a month with a change inside is two segments, gap-free",
          [(s["first"], s["last"]) for s in segs], [("2022-03-01", "2022-03-14"), ("2022-03-15", "2022-03-31")])
    check("...each with its own search", len({s["search_key"] for s in segs}), 2)
    pool_ids = [{m["entry_id"] for g in res["searches"][s["search_key"]]["pool"] for m in g["members"]}
                for s in segs]
    check("rule A only before the change, rule B only after",
          ("1::para-0" in pool_ids[0], "2::para-0" in pool_ids[0], "1::para-0" in pool_ids[1],
           "2::para-0" in pool_ids[1]), (True, False, False, True))
    check("handoff check passes", handoff.check(res, r.data), [])
    calls = r.encoder.calls
    cmp_ = Comparison(anchor=CompareAnchor.DATES,
                      from_period=Period(D(2019, 1, 1), D(2019, 12, 31), DateGranularity.YEAR),
                      to_period=Period(D(2020, 1, 1), D(2020, 12, 31), DateGranularity.YEAR))
    res = r.retrieve(pq("How did the limit change between 2019 and 2020?", compare=cmp_,
                        intent=Intent.WHAT_CHANGED))
    sides = {ep["role"]: ep["segments"] for ep in res["endpoints"]}
    check("two sides kept separate, each whole year",
          [(s[0]["first"], s[-1]["last"]) for s in sides.values()], [("2019-01-01", "2019-12-31"),
                                                                     ("2020-01-01", "2020-12-31")])
    check("identical eligible sets are searched once and reused",
          (len(res["searches"]), sides["compare_to"][0].get("reused_search_of") is not None), (1, True))
    check("one query embedding for the whole question", r.encoder.calls - calls, 1)
    open_cmp = Comparison(anchor=CompareAnchor.DATES, open_ended=True,
                          from_period=Period(D(2019, 1, 1), D(2019, 12, 31), DateGranularity.YEAR))
    res = r.retrieve(pq("What changed since 2019?", compare=open_cmp, intent=Intent.WHAT_CHANGED,
                        issues=("open_ended_comparison",),
                        ambiguities=(__import__("src.retrieve.contracts", fromlist=["Ambiguity"]).Ambiguity(
                            __import__("src.retrieve.contracts", fromlist=["Issue"]).Issue.OPEN_ENDED_COMPARISON,
                            "later side absent"),)))
    check("an open-ended comparison keeps the absent side absent, never filled",
          [(ep["role"], ep.get("absent", False)) for ep in res["endpoints"]],
          [("compare_from", False), ("compare_to", True)])

    print("support limits: gap, after snapshot, future, snapshot-bound")
    res = r.retrieve(pq("limit", window=(D(2026, 9, 1), D(2026, 12, 31)), gran=DateGranularity.RANGE))
    segs = res["endpoints"][0]["segments"]
    check("a period across the gap, snapshot, after-snapshot and future keeps every segment",
          [(s["first"], s["last"], s["status"]) for s in segs],
          [("2026-09-01", "2026-09-11", "snapshot_gap"), ("2026-09-12", "2026-09-12", "supported"),
           ("2026-09-13", "2026-12-23", "after_snapshot"), ("2026-12-24", "2026-12-31", "future")])
    check("unsupported segments are not searched and support nothing",
          [(s["searched"], s["applicable_rule_support"]) for s in segs[2:]], [(False, "none")] * 2)
    check("the gap segment supports no general rule (nothing named here)",
          (segs[0]["applicable_rule_support"], segs[0]["supporting_groups"],
           segs[0]["document_text_support"]["documents"]), ("none", [], {}))
    res = r.retrieve(pq("limit", as_of=D(2026, 10, 1)))
    check("an explicit date after the snapshot is unsupported, never moved",
          (res["state"], res["endpoints"][0]["segments"][0]["first"]), ("unsupported_only", "2026-10-01"))
    res = r.retrieve(pq("What is the limit today?", as_of=SNAPSHOT_DATE, intent=Intent.CURRENT,
                        source=DateSource.SNAPSHOT_BOUND, limits=(DateLimit.AFTER_SNAPSHOT,)))
    s0 = res["endpoints"][0]["segments"][0]
    check("snapshot-bound: searched at the snapshot, the requested day kept, not verified",
          (s0["first"], s0["status"], s0["requested_date"], s0["verified_for_requested_date"]),
          ("2026-09-12", "supported", "2026-12-23", False))
    check("handoff check passes", handoff.check(res, r.data), [])
    client.close()

    snapshot_gap_policy(check)

    print("coexisting same-title documents")
    title = "Master Circular Bank Finance to Non-Banking Financial Companies"
    docs = {20: {"title": title + " 2021", "issue_date": "2021-07-01"},
            21: {"title": title + " 2022", "issue_date": "2022-07-01"}}
    ee = [mk("20::para-0", 20, "Earlier edition: seventy-five.", OPEN),
          mk("21::para-0", 21, "Bank finance limit 50 per cent.", OPEN)]
    ee += [mk(f"{i}::para-0", i, f"Bank finance general text {i}.", OPEN) for i in range(30, 40)]
    r, client = retriever(ee, [vec(0.0, 1.0), vec(1.0, 0.0)] + [vec(1.0, 0.1 * i) for i in range(1, 11)],
                          docs, fusion=fusion_with(dense_budget=3, bm25_budget=3, fused_budget=3))
    res = r.retrieve(pq("bank finance limit percent", as_of=D(2023, 1, 1)))
    s0 = res["endpoints"][0]["segments"][0]
    ed = s0["coexisting_editions"]
    check("both editions eligible are listed, newest first, never excluded",
          [(d["document_id"], d["in_pool"]) for d in ed[0]["documents"]] if ed else None,
          [(21, True), (20, False)])
    check("the edition left outside the budget is a recorded limitation",
          [l["code"] for l in s0["limitations"]], ["coexisting_edition_outside_budget"])
    client.close()

    print("repeated runs and a reopened local store")
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="s5_qdrant_"))
    try:
        client = QdrantClient(path=str(tmp))
        r, _ = retriever(pe, [vec(1.0, 0.2), vec(1.0, 0.3), vec(1.0, 0.9)], client=client, name="t")
        q1 = pq("limit", window=(D(2022, 1, 1), D(2022, 12, 31)), gran=DateGranularity.YEAR)
        one, two = strip(r.retrieve(q1)), strip(r.retrieve(q1))
        client.close()
        client = QdrantClient(path=str(tmp))
        r2 = S.Retriever(S.SearchData(pe, (), {}), DN.DenseSearcher(client=client, name="t",
                                                                    vectors=r.dense.vectors), FakeEncoder())
        three = strip(r2.retrieve(q1))
        check("two runs are identical", one == two, True)
        check("a closed and reopened store gives the identical result", one == three, True)
        client.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------------------------------------
# Part 2: real data (development phrasings and hand-written questions; no gold)
# ------------------------------------------------------------------------------------------------

REAL_QUESTIONS = [
    "What is the current minimum Net Owned Fund requirement for NBFCs?",
    "What were the rules on loans against gold jewellery in August 2013?",
    "How did the cooling-off period rules differ between 2023 and 2025?",
    "What changed in November 2021 for microfinance loans?",
    "Which circular replaced the Guidelines on Digital Lending?",
    "What does paragraph 3.1(d) of RBI/2021-22/112 say now?",
    "What were the digital lending rules on 15 March 2026?",
    "What was the rule?",
    "Compare the 2019 rules with the current rules on NBFC leverage.",
]


def store_hash():
    h = hashlib.sha256()
    for p in sorted((X.QDRANT_DIR / "collection").rglob("*")) + [X.QDRANT_DIR / "meta.json"]:
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


def snapshot_gap_policy(check):
    """D17, narrowly: in the gap no general rule is supported; a named, eligible July-round
    document supports only what it itself provided; nothing named overrides eligibility."""
    print("snapshot gap: the narrow named-document exception")
    gold = "Loan to value ratio for gold loans shall not exceed {} per cent."
    ents = [mk("31::para-0", 31, gold.format(60), [(D(2015, 1, 1), D(2026, 7, 31))]),     # July round
            mk("32::para-0", 32, gold.format(75), [(D(2014, 1, 1), D(2025, 11, 28))]),    # November round
            mk("33::para-0", 33, gold.format(75) + " (Directions)", [(SNAPSHOT_DATE, None)],
               corpus=Corpus.LIVE),                                                        # live, mutable
            mk("34::para-0", 34, "Acceptance of public deposits by NBFCs.", [(D(2010, 1, 1), D(2026, 7, 31))])]
    vecs = [vec(1.0, 0.1), vec(1.0, 0.2), vec(1.0, 0.3), vec(0.2, 1.0)]
    r, client = retriever(ents, vecs)
    d = D(2026, 3, 1)

    def seg0(res):
        return res["endpoints"][0]["segments"][0]

    gen = r.retrieve(pq("What was the loan to value limit for gold loans?", as_of=d))
    s0 = seg0(gen)
    check("a general question in the gap: searched, but no rule supported and no document text offered",
          (s0["status"], s0["searched"], s0["applicable_rule_support"], s0["supporting_groups"],
           s0["document_text_support"]["documents"]), ("snapshot_gap", True, "none", [], {}))
    spec = r.retrieve(pq("What did document 31 provide on gold loans?", as_of=d, named=(31,)))
    s1 = seg0(spec)
    pool = {g["text_hash"]: g for g in spec["searches"][s1["search_key"]]["pool"]}
    dts = s1["document_text_support"]
    check("a named eligible July-round document: its own text only, never the general rule",
          (s1["applicable_rule_support"], s1["supporting_groups"], list(dts["documents"]),
           {m["entry_id"] for h in dts["documents"]["31"] for m in pool[h]["members"]}),
          ("none", [], ["31"], {"31::para-0"}))
    check("...with what it may and may not support stated",
          (dts["scope"], dts["never_supports"].startswith("the general applicable rule"),
           dts["request_scope"]), ("named_document_text_only", True, "not_determined"))
    check("...and the undetermined request scope recorded as a limitation",
          any(l["code"] == "request_scope_undetermined" for l in s1["limitations"]), True)
    mixed = r.retrieve(pq("What was the gold loan limit, as in document 31?", as_of=d, named=(31,)))
    s2 = seg0(mixed)
    check("a general question that mentions the document is handled the same: no general support",
          (s2["applicable_rule_support"], s2["supporting_groups"], s2["document_text_support"]["documents"]),
          (s1["applicable_rule_support"], [], s1["document_text_support"]["documents"]))
    for doc, label in ((33, "a named live document whose text is newer than the date"),
                       (32, "a named document withdrawn before the date")):
        res = r.retrieve(pq("What did it provide?", as_of=d, named=(doc,)))
        sx = seg0(res)
        sr = res["searches"][sx["search_key"]]
        check(f"{label}: not eligible, not forced, no document support",
              ([n["status"] for n in sr["named"] if n["document_id"] == doc],
               any(m["document_id"] == doc for g in sr["pool"] for m in g["members"]),
               sx["document_text_support"]["documents"]), (["named_not_eligible"], False, {}))
    cross = r.retrieve(pq("gold loan limit", window=(D(2026, 9, 1), SNAPSHOT_DATE), gran=DateGranularity.RANGE,
                          named=(31,)))
    segs = cross["endpoints"][0]["segments"]
    check("a period crossing the gap into the snapshot: gap, then the snapshot day",
          [(x["status"], x["applicable_rule_support"]) for x in segs],
          [("snapshot_gap", "none"), ("supported", "all")])
    snap = r.retrieve(pq("gold loan limit", as_of=SNAPSHOT_DATE))
    s3 = seg0(snap)
    sup = {m["document_id"] for g in snap["searches"][s3["search_key"]]["pool"]
           if g["text_hash"] in s3["supporting_groups"] for m in g["members"]}
    check("the snapshot date itself is supported, by the live text", (s3["status"], sup), ("supported", {33}))
    for res in (gen, spec, mixed, cross, snap):
        check("handoff check passes", handoff.check(res, r.data), [])
    bad = copy.deepcopy(spec)
    seg0(bad)["supporting_groups"] = list(dts["documents"]["31"])
    check("the handoff check refuses a gap segment that supports a general rule",
          any("supports a general rule" in x for x in handoff.check(bad, r.data)), True)
    bad = copy.deepcopy(spec)
    seg0(bad)["document_text_support"]["documents"]["34"] = list(dts["documents"]["31"])
    check("...and document support for a document the question does not name",
          any("unnamed document 34" in x for x in handoff.check(bad, r.data)), True)
    client.close()


def provisions_and_explanations(check):
    """Annex and chapter references are matched only by a heading naming them; explanatory and
    supporting evidence stay apart even when their wording is identical."""
    print("annexes and chapters: matched by their own heading, never by a paragraph label")
    ents = [mk("9::clau-1", 9, "III. Eligible lenders shall report quarterly.", OPEN, clause_ref="III. Reporting"),
            mk("9::clau-2", 9, "Annex III List of circulars repealed by these Directions.", OPEN,
               clause_ref="Annex III List of circulars repealed"),
            mk("9::clau-3", 9, "Annex IV Format of the return (withdrawn).", [(D(2001, 1, 1), D(2005, 1, 1))],
               clause_ref="Annex IV Format of the return"),
            mk("9::clau-4", 9, "Procedure for grievance redress.", OPEN, clause_ref="4. Grievances")]
    vecs = [vec(0.3, 1.0), vec(0.2, 1.0), vec(0.1, 1.0), vec(0.4, 1.0)]
    fill = [mk(f"{i}::para-0", i, f"Gold loan limits, item {i}.", OPEN) for i in range(101, 131)]
    r, client = retriever(ents + fill, vecs + [vec(1.0, 0.01 * i) for i in range(30)],
                          fusion=fusion_with(dense_budget=5, bm25_budget=5, fused_budget=5))

    def run(label, kind):
        prov = ProvisionRef(kind=kind, raw=f"{kind.value} {label}", label=label, span=(0, 5), document_id=9)
        res = r.retrieve(pq("gold loan limits", as_of=D(2020, 1, 1), named=(9,),
                            paras=(NamedParagraph(document_id=9, para=label),), provs=(prov,)))
        sr = next(iter(res["searches"].values()))
        got = sorted(m["entry_id"] for g in sr["pool"] for m in g["members"]
                     if any(x["reason"] in ("named_paragraph", "named_container") for x in g["forced_reasons"]))
        note = [n for n in sr["named"] if n.get("para") == label][0]
        return res, sr, got, note

    res, sr, got, note = run("III", ProvisionKind.ANNEX)
    check("'Annex III' forces the heading that names Annex III, not paragraph III", got, ["9::clau-2"])
    reason = [x for g in sr["pool"] for x in g["forced_reasons"] if x["reason"] == "named_container"][0]
    check("...as a container match covering the heading unit only",
          (reason["matched_by"], reason["extent"], note["status"]), ("container_heading", "heading_unit_only", "eligible"))
    check("handoff check passes", handoff.check(res, r.data), [])
    _, _, got, _ = run("III", ProvisionKind.PARAGRAPH)
    check("'paragraph III' forces paragraph III, not Annex III", got, ["9::clau-1"])
    _, _, _, note = run("V", ProvisionKind.ANNEX)
    check("an annex no heading names: location unresolved, nothing forced, absence not claimed",
          (note["status"], "not a finding that it does not exist" in note["detail"]),
          ("container_location_unresolved", True))
    _, _, got, note = run("IV", ProvisionKind.ANNEX)
    check("an annex whose heading exists but is not eligible: reported as not eligible, never forced",
          (note["status"], got), ("named_provision_not_eligible", []))

    print("explanatory and supporting evidence with identical wording")
    same = "The ceiling on bank credit to NBFCs shall be 10 per cent of capital funds."
    ents2 = [mk("40::para-0", 40, same, OPEN), mk("41::para-0", 41, same, [(D(2001, 1, 1), D(2005, 1, 1))]),
             mk("42::para-0", 42, "Unrelated deposits text.", OPEN)]
    r2, client2 = retriever(ents2, [vec(1.0), vec(1.0), vec(0.0, 1.0)])
    res2 = r2.retrieve(pq("ceiling on bank credit", as_of=D(2020, 1, 1)))
    sr2 = next(iter(res2["searches"].values()))
    grp = [g for g in sr2["pool"] if g["text"] == same][0]
    check("the identical withdrawn text is not promoted into the eligible group",
          [m["entry_id"] for m in grp["members"]], ["40::para-0"])
    check("...in either method's selected group",
          [g["members"] for m in ("dense", "bm25") for g in sr2[m]["selected"] if g["text_hash"] == grp["text_hash"]],
          [["40::para-0"], ["40::para-0"]])
    bad = copy.deepcopy(res2)
    g2 = [g for g in next(iter(bad["searches"].values()))["pool"] if g["text"] == same][0]
    g2["members"].append(dict(g2["members"][0], entry_id="41::para-0", document_id=41))
    check("the handoff check refuses an excluded identity grouped in by wording",
          any("41::para-0 is not eligible" in x for x in handoff.check(bad, r2.data)), True)
    bad = copy.deepcopy(res2)
    s0 = bad["endpoints"][0]["segments"][0]
    s0["excluded_evidence"] = {"named_paragraphs": [{"excluded_units": [
        {"unit_id": "40::para-0#2(a)", "unit_kind": "provision_span", "chunk_id": "40::para-0",
         "supports_applicable_rule": False}]}], "keyword_matches": [], "named_documents": []}
    check("...and an excluded provision span left inside pooled text",
          any("excluded span 40::para-0#2(a) is inside pooled text" in x for x in handoff.check(bad, r2.data)), True)
    bad = copy.deepcopy(res2)
    m0 = [g for g in next(iter(bad["searches"].values()))["pool"] if g["text"] == same][0]["members"][0]
    m0["pieces"] = [{"unit_id": "40::para-0", "source": [0, 40], "text": [0, 40]},
                    {"unit_id": "40::para-0", "source": [30, 60], "text": [30, 60]}]
    check("...and combined pieces whose boundaries overlap",
          any("piece boundaries" in x for x in handoff.check(bad, r2.data)), True)
    bad = copy.deepcopy(res2)
    sr_b = next(iter(bad["searches"].values()))
    sr_b["named_overflow"] = [{"text_hash": text_sha256("Annex text never held."), "document_id": 40,
                               "members": ["40::para-0"]}]
    check("...and overflow evidence that is not eligible text",
          any("has no eligible member" in x for x in handoff.check(bad, r2.data)), True)
    client.close()
    client2.close()


def named_selection(check):
    """Named documents: relevance order, five as a minimum, overflow ordered and verified."""
    print("named documents: relevance order, not source order")
    fe = [mk(f"{i}::para-0", i, f"Gold loan limits and loan to value ratio, version {i}.", OPEN)
          for i in range(101, 141)]
    fv = [vec(1.0, 0.01 * i) for i in range(1, 41)]
    for j in range(12):                 # a long document: the relevant provision is the 12th
        rel = j == 11
        fe.append(mk(f"9::clau-{j}", 9, ("Loan to value ratio for gold loans shall not exceed 75 per cent."
                                         if rel else f"Procedure for record keeping, item {j}."),
                     OPEN, clause_ref=f"{j + 1}. Heading {j}"))
        fv.append(vec(0.9, 0.5) if rel else vec(0.05 * j, 1.0))
    small = fusion_with(dense_budget=10, bm25_budget=10, fused_budget=10)
    r, _ = retriever(fe, fv, {9: {"title": "Directions on gold loans"}}, fusion=small)
    res = r.retrieve(pq("gold loan to value ratio", as_of=D(2020, 1, 1), named=(9,)))
    sr = next(iter(res["searches"].values()))
    forced = [m["entry_id"] for g in sr["pool"] if g["origin"] == "forced" for m in g["members"]]
    check("the relevant provision late in a long named document is forced in", "9::clau-11" in forced, True)
    first = [g for g in sr["pool"] if any(m["entry_id"] == "9::clau-11" for m in g["members"])][0]
    nd = [x for x in first["forced_reasons"] if x["reason"] == "named_document"][0]
    check("...as the document's first group by relevance, with its real ranks and basis",
          (nd["position_in_document"], nd["named_order"]["basis"], nd["named_order"]["dense_rank"] is not None),
          (1, "rrf_over_full_rankings", True))
    check("the forced groups are not the first five in source order",
          sorted(forced) != [f"9::clau-{j}" for j in range(5)], True)
    vals = [o["named_order"]["value"] for o in sr["named_overflow"]]
    check("overflow holds the other 7 groups, in non-increasing relevance order",
          (len(vals), vals == sorted(vals, reverse=True)), (7, True))
    forced_vals = [x["named_order"]["value"] for g in sr["pool"] for x in g["forced_reasons"]
                   if x["reason"] == "named_document"]
    check("every forced group ranks at least as high as every overflow group",
          min(forced_vals) >= max(vals), True)
    check("handoff check passes", handoff.check(res, r.data), [])

    print("named documents: five is a minimum, not a maximum")
    fe2 = [mk(f"{i}::para-0", i, f"Unrelated filler on deposits, item {i}.", OPEN) for i in range(101, 121)]
    fv2 = [vec(0.0, 1.0, 0.01 * i) for i in range(20)]
    for j in range(8):
        fe2.append(mk(f"9::clau-{j}", 9, f"Gold loan limits and loan to value ratio, clause {j}.", OPEN))
        fv2.append(vec(1.0, 0.01 * j))
    r2, _ = retriever(fe2, fv2, {9: {"title": "Directions on gold loans"}},
                      fusion=fusion_with(dense_budget=20, bm25_budget=20, fused_budget=10))
    sr2 = next(iter(r2.retrieve(pq("gold loan limits", as_of=D(2020, 1, 1), named=(9,)))["searches"].values()))
    note = [n for n in sr2["named"] if n["document_id"] == 9][0]
    in_pool = {m["entry_id"] for g in sr2["pool"] for m in g["members"] if m["entry_id"].startswith("9::")}
    check("all 8 groups that qualify through ordinary retrieval stay; none is forced or overflowed",
          (len(in_pool), note["in_fused"], note["forced"], note["overflow"]), (8, 8, 0, 0))

    print("named documents in the adaptive dense mode")
    r3, _ = retriever(fe, fv, {9: {"title": "Directions on gold loans"}}, fusion=small, exhaustive=False)
    res3 = r3.retrieve(pq("gold loan to value ratio", as_of=D(2020, 1, 1), named=(9,)))
    sr3 = next(iter(res3["searches"].values()))
    check("a truncated dense ranking is completed for the named document: same order as exhaustive",
          [o["text_hash"] for o in sr3["named_overflow"]], [o["text_hash"] for o in sr["named_overflow"]])

    print("dense scores are cosines of the cached vectors")
    ents = [mk("1::para-0", 1, "alpha text", OPEN), mk("2::para-0", 2, "alpha text", OPEN),
            mk("3::para-0", 3, "beta text", OPEN)]
    raw = [vec(1.0, 1.0) * 7.0, vec(1.0, 1.0) * 7.0, vec(0.0, 1.0) * 0.3]   # far from unit length
    rn, _ = retriever(ents, raw)
    got = dict(rn.dense.ranked(Q * 5.0, D(2020, 1, 1), CFG, {e.entry_id for e in ents},
                               rn.data.hash_of, 2)[0])
    check("non-unit stored and query vectors still give the cosine",
          (round(got["1::para-0"], 12), round(got["3::para-0"], 12)), (round(1 / np.sqrt(2), 12), 0.0))
    check("identical texts score identically, to the bit", got["1::para-0"] == got["2::para-0"], True)
    dup = DN.DenseSearcher(client=QdrantClient(":memory:"), name="t", exhaustive=False,
                           search_fn=lambda v, d, c, limit: [("1::para-0", 1.0, Q), ("1::para-0", 1.0, Q)])
    try:
        dup.ranked(Q, D(2020, 1, 1), CFG, {"1::para-0", "2::para-0", "3::para-0"},
                   {e.entry_id: e.text_hash for e in ents}, 1)
        check("an entry returned twice is refused", "no error", "FilterViolation")
    except DN.FilterViolation:
        check("an entry returned twice is refused", "FilterViolation", "FilterViolation")


def real(check):
    from src.retrieve import query_parser as qp
    before = store_hash()
    r = S.Retriever.load()
    data = r.data
    print("change dates and the parser's rule agree")
    check("SearchData.change_dates equals query_parser.load_change_dates under every configuration",
          all(data.change_dates(c) == qp.load_change_dates(c) for c in CONFIGS), True)
    print("the query encoder matches the document embeddings")
    e = data.by_id["12848::clau-11"]
    v = r.encoder.encode(e.text)
    got = r.dense.ranked(v, D(2025, 7, 1), CFG, data.eligible(D(2025, 7, 1), CFG), data.hash_of, 5)[0]
    check("an entry's own text, embedded as a query, finds that entry at rank 1 with cosine >= 0.9999",
          (data.hash_of[got[0][0]] == e.text_hash, got[0][1] >= 0.9999), (True, True))

    print("development phrasings and hand-written questions")
    rows = [json.loads(x) for x in open("data/eval/dev_phrasings.jsonl", encoding="utf-8")]
    states = {}
    for row in rows:
        ref = D.fromisoformat(row["reference_date"])
        ui = D.fromisoformat(row["ui_date"]) if row.get("ui_date") else None
        p = qp.parse(row["question"], reference_date=ref, ui_date=ui)
        res = r.retrieve(p)
        problems = handoff.check(res, data)
        if problems:
            check(f"{row['id']}: handoff", problems, [])
        states[row["id"]] = res["state"]
        if p.status is not ParseStatus.OK:
            check(f"{row['id']}: unretrievable parse is not searched", (res["searches"], res["endpoints"]), ({}, []))
    check("every development phrasing gives a sound handoff (44 rows)", len(states), 44)
    for q in REAL_QUESTIONS:
        p = qp.parse(q, reference_date=REF)
        a = r.retrieve(p)
        check(f"handoff sound: {q[:60]}", handoff.check(a, data), [])
        if q == REAL_QUESTIONS[2]:
            b = r.retrieve(p)
            check("a repeated run is identical", strip(a) == strip(b), True)
            sides = {ep["role"]: ep["segments"] for ep in a["endpoints"]}
            check("comparison sides are kept apart with their own segments", sorted(sides),
                  ["compare_from", "compare_to"])
        if q == REAL_QUESTIONS[5]:
            s0 = a["endpoints"][0]["segments"][0]
            ex = s0["excluded_evidence"]
            nd = ex["named_documents"][0]
            check("a named document not eligible now is explained, not retrieved",
                  (nd["eligible_units"], "withdrawn" in nd["excluded_by_reason"],
                   bool(nd["document"]["withdrawal_evidence"])), (0, True, True))
            check("the named paragraph's exclusion is reported with its reason",
                  ex["named_paragraphs"][0]["status"], "excluded")
        if q == REAL_QUESTIONS[4]:
            check("an undated relationship question lists candidates and chooses none",
                  (a["state"], a["document_candidates"]["chosen"], bool(a["document_candidates"]["candidates"])),
                  ("undated", None, True))
    review_real(check, r, qp)

    p = qp.parse(REAL_QUESTIONS[2], reference_date=REF)
    a = strip(r.retrieve(p))
    r.dense.client.close()
    r2 = S.Retriever(data, DN.DenseSearcher(vectors=r.dense.vectors), r.encoder, r.excluded)
    check("the real store closed and reopened gives the identical result", strip(r2.retrieve(p)) == a, True)
    r2.dense.client.close()
    check("the completed Qdrant store is byte-identical after S5 reads", store_hash() == before, True)


def review_real(check, r, qp):
    """S5 review checks on the real corpus (no gold question, answer or evidence is read)."""
    data = r.data
    print("dense: Qdrant candidate selection, exact cached-vector ranking, against the NumPy oracle")
    hashes = sorted(r.dense.vectors)
    mat = np.stack([r.dense.vectors[e.text_hash] for e in data.entries])
    runs = problems = 0
    worst = 0.0
    for q in ("loss guarantees in digital lending", "DOR.STR.REC.19/21.07.001/2025-26"):
        qv = r.encoder.encode(q)
        for cfg in CONFIGS:
            for d in (D(2004, 6, 1), D(2021, 3, 15), D(2026, 3, 1)):
                el = data.eligible(d, cfg)
                got, exhausted, log = r.dense.ranked(qv, d, cfg, el, data.hash_of, 50)
                ids = [i for i, _ in got]
                scroll = set(X.eligible_ids(r.dense.client, d, cfg)) if el else set()
                oracle = dict(X.numpy_search(data.entries, mat, qv, d, cfg, limit=len(data.entries)))
                runs += 1
                worst = max([worst] + [abs(s - oracle[i]) for i, s in got])
                order = sorted(got, key=lambda x: (-x[1], x[0]))
                ok = (exhausted and len(ids) == len(set(ids)) and set(ids) == set(el) == scroll == set(oracle)
                      and all(oracle[a[0]] >= oracle[b[0]] - 1e-12 for a, b in zip(order, order[1:])))
                problems += not ok
    check(f"{runs} runs: every eligible id returned once (= local set = Qdrant scroll), order agrees "
          "with numpy_search", problems, 0)
    check("scores agree with numpy_search to 1e-12", worst < 1e-12, True)
    check("every distinct cached text is scored, under its unit-normalised vector",
          (len(r.dense.table.order), round(float(np.abs(np.linalg.norm(r.dense.table.matrix, axis=1) - 1).max()), 12)),
          (len(hashes), 0.0))

    print("provision-level excluded evidence (12567 2C(a), 12721 I(f)(ii))")
    for q, chunk, uid in (("What did paragraph 2C(a) of RBI/2023-24/85 say on 1 June 2024?",
                           "12567::clau-4", "12567::clau-4#2C(a)"),
                          ("What did paragraph I(f)(ii) of RBI/2024-25/63 say on 1 March 2025?",
                           "12721::clau-2.2", "12721::clau-2.2#I(f)(ii)")):
        res = r.retrieve(qp.parse(q, reference_date=REF))
        seg = res["endpoints"][0]["segments"][0]
        sr = res["searches"][seg["search_key"]]
        npar = seg["excluded_evidence"]["named_paragraphs"][0]
        u = npar["excluded_units"][0]
        parent = [m for g in sr["pool"] for m in g["members"] if m["chunk_id"] == chunk]
        check(f"{uid}: excluded with its reason, offsets and date provenance; parent stays eligible",
              (npar["status"], u["unit_id"], u["decision"]["reason"], bool(u["span"]),
               u["date_provenance"]["effective_from_status"], u["parent"]["eligible"]),
              ("excluded", uid, "provision_start_unknown", True, "start_unknown", True))
        check(f"{chunk}: the eligible parent is pooled with the span cut out, never the span",
              [(m["variant"], [c["unit_id"] for c in m["cut"]]) for m in parent], [("spans_cut", [uid])])
        check(f"{uid}: S5 reports it cut from an eligible text, never forced",
              [n["status"] for n in sr["named"] if n.get("para")], ["named_provision_cut"])
        check("handoff check passes", handoff.check(res, data), [])

    print("annexes on the real corpus")
    res = r.retrieve(qp.parse("What did Annex III of DOR.STR.REC.19/21.07.001/2025-26 list on 1 July 2025?",
                              reference_date=REF))
    sr = res["searches"][res["endpoints"][0]["segments"][0]["search_key"]]
    annex = [m["entry_id"] for g in sr["pool"] for m in g["members"]
             if any(x["reason"] == "named_container" for x in g["forced_reasons"])]
    check("12848 Annex III is matched by its own heading (both parts), as heading-unit evidence",
          (sorted(annex), [n.get("extent") for n in sr["named"] if n.get("para")]),
          (["12848::clau-34.1", "12848::clau-34.2"], ["heading_unit_only"]))
    res = r.retrieve(qp.parse("What did Annex III of RBI/2021-22/112 say on 1 May 2022?", reference_date=REF))
    seg = res["endpoints"][0]["segments"][0]
    sr = res["searches"][seg["search_key"]]
    check("12179 'Annex III' (no such heading): location unresolved in S5 and in the lookup, not absent",
          ([n["status"] for n in sr["named"] if n.get("para")],
           [x["status"] for x in seg["excluded_evidence"]["named_paragraphs"]]),
          (["container_location_unresolved"], ["location_unresolved"]))
    check("...and the named document's own evidence is still retrieved",
          any(m["document_id"] == 12179 for g in sr["pool"] for m in g["members"]), True)

    print("identical wording: explanatory and supporting evidence kept apart (224 / 3618)")
    d = D(2010, 1, 1)
    e = data.by_id["224::clau-12"]
    res = r.retrieve(qp.parse(e.text[:160] + " on 1 January 2010", reference_date=REF))
    seg = res["endpoints"][0]["segments"][0]
    sr = res["searches"][seg["search_key"]]
    grp = [g for g in sr["pool"] if g["text_hash"] == e.text_hash]
    check("the eligible text is pooled with eligible members only",
          (len(grp) == 1, all(m["entry_id"] in data.eligible(d, CFG) for m in grp[0]["members"]) if grp else None),
          (True, True))
    kw = {u["unit_id"]: u for u in seg["excluded_evidence"]["keyword_matches"]}
    same = [u for uid, u in kw.items() if uid.startswith("3618::") or uid.startswith("4270::")
            or uid.startswith("6574::")]
    cited = {c for g in sr["pool"] for m in g["members"] for c in m["cited_units"]}
    check("the identical excluded units are explained apart, never cited by the pool",
          (bool(same), all(u["supports_applicable_rule"] is False for u in same),
           any(u["unit_id"] in cited for u in same)), (True, True, False))
    check("handoff check passes", handoff.check(res, data), [])

    print("snapshot gap on the real corpus")
    res = r.retrieve(qp.parse("What did RBI/2011-12/467 provide on gold loans on 1 March 2026?",
                              reference_date=REF))
    seg = res["endpoints"][0]["segments"][0]
    check("7086 named in the gap: its own text only, no general rule",
          (seg["status"], seg["applicable_rule_support"], seg["supporting_groups"],
           list(seg["document_text_support"]["documents"])), ("snapshot_gap", "none", [], ["7086"]))
    res = r.retrieve(qp.parse("What were the gold loan rules for NBFCs on 1 March 2026?", reference_date=REF))
    seg = res["endpoints"][0]["segments"][0]
    check("a general gold-loan question in the gap: nothing supports, 7086 not offered",
          (seg["applicable_rule_support"], seg["supporting_groups"], seg["document_text_support"]["documents"]),
          ("none", [], {}))
    check("handoff check passes", handoff.check(res, data), [])


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    synthetic(check)
    if "--synthetic" not in sys.argv:
        real(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
