"""S7 reranking: the contract, the over-length fallback, score reuse, overflow access, the checker,
and a small real-model integration check.

Part 1 is synthetic: real S5 results from hand-made `SearchEntry` records (the `test_search`
fixtures: in-memory Qdrant, fixed query vector), reranked with a fake scorer whose logits are
fixed by markers in the text. No model is loaded. Part 2 loads the approved reranker from the
local cache, compares it with the benchmark harness on identical inputs, reranks a synthetic S5
result with it twice, and checks the real tokenizer's over-length path. No gold question,
answer or evidence is read anywhere.

    ./venv/Scripts/python.exe -m tests.test_rerank              # synthetic and real model
    ./venv/Scripts/python.exe -m tests.test_rerank --synthetic
"""
import copy
import dataclasses
import json
import math
import sys
from datetime import date

sys.path.insert(0, ".")
from src.retrieve import rerank as RR                                      # noqa: E402
from src.retrieve import rerank_check                                      # noqa: E402
from src.retrieve import settings as ST                                    # noqa: E402
from src.retrieve.contracts import (SNAPSHOT_DATE, CompareAnchor, Comparison, Corpus,  # noqa: E402
                                    CutSpan, DateGranularity, DateLimit, EntryVariant, EntryWindows,
                                    ExclusionReason, Intent, Interval, NamedParagraph, Period,
                                    SearchEntry, UnitKind, text_sha256)
from src.retrieve.eligibility import CONFIGS                               # noqa: E402
from tests.test_search import OPEN, REF, fusion_with, mk, pq, retriever, vec  # noqa: E402

D = date
CFG = ST.load_rerank()
Q = "What are the gold loan limits?"


class FakeScorer:
    """Logits from markers in the passage (first matching key wins), else `default(p)`. Token
    length: 4 special tokens plus whitespace words of question and passage."""

    def __init__(self, logits=None, default=None, max_length=CFG.max_length, fingerprint="fake-1",
                 fail=None):
        self.logits = dict(logits or {})
        self.default = default or (lambda p: float(len(p) % 17) / 4)
        self.max_length, self.fingerprint, self.fail = max_length, fingerprint, fail
        self.calls, self.length_calls, self.released = [], [], False

    def pair_length(self, q, p):
        self.length_calls.append(p)
        if self.fail == "length":
            return 0
        return 4 + len(q.split()) + len(p.split())

    def score(self, q, p):
        self.calls.append((q, p))
        if self.fail == "nan":
            return float("nan")
        if self.fail == "int":
            return 3
        if self.fail == "raise":
            raise RuntimeError("model exploded")
        for k, v in self.logits.items():
            if k in p:
                return float(v)
        return float(self.default(p))

    def describe(self):
        return {"model_id": "fake", "fingerprint": self.fingerprint}


def mkc(chunk, doc, parts, intervals, clause_ref=None):
    """A provisions_combined entry: `parts` in source order, touching."""
    text = "".join(parts)
    segs, pos = [], 0
    for p in parts:
        segs.append((pos, pos + len(p)))
        pos += len(p)
    provs = tuple(f"{chunk}#{chr(97 + i)}" for i in range(len(parts)))
    return SearchEntry(
        entry_id=f"{chunk}|provisions:{','.join(provs)}", variant=EntryVariant.PROVISIONS_COMBINED,
        shown_unit_id=provs[0], shown_unit_kind=UnitKind.PROVISION_SPAN, chunk_id=chunk,
        document_id=doc, corpus=Corpus.WITHDRAWN, text=text, text_hash=text_sha256(text),
        source_text_hash=text_sha256(text + " parent"), source_segments=tuple(segs),
        windows=tuple(EntryWindows(config=c, intervals=tuple(Interval(a, b) for a, b in intervals))
                      for c in CONFIGS),
        clause_ref=clause_ref, included_provisions=provs)


def words(tag, n):
    return " ".join([tag] + [f"w{i}" for i in range(n - 1)]) + " "


def rerank(r, parsed, scorer, cfg=CFG):
    s5 = r.retrieve(parsed)
    before = RR.digest(s5)
    run = RR.Reranker(scorer, cfg).rerank(s5, r.data)
    return s5, run, rerank_check.check(run.result, s5, r.data), before


def strip(res):
    out = copy.deepcopy({k: v for k, v in res.items() if k != "retrieval"})
    out.pop("timings", None)
    out.pop("s5_digest", None)          # S5 records its own timings, so its digest differs per run
    out["score_reuse"].pop("scoring_seconds", None)
    for s in out["searches"].values():
        s.pop("seconds", None)
    return out


def docs_of(items):
    return [it["card"]["members"][0]["document_id"] for it in items]


def raises(fn, exc=RR.RerankError):
    try:
        fn()
    except exc:
        return True
    except Exception as e:      # noqa: BLE001
        return f"{type(e).__name__}: {e}"
    return False


def synthetic(check):
    print("configuration")
    check("budgets 5 and 8, CPU float32, batch 1, limit 2048, no truncation, from config.yaml",
          (CFG.ordinary_budget, CFG.extended_budget, CFG.device, CFG.dtype, CFG.batch_size,
           CFG.max_length, CFG.truncation, CFG.source),
          (5, 8, "cpu", "float32", 1, 2048, False, "config.yaml:retrieve.rerank"))
    check("RerankConfig has no default values",
          [f.name for f in dataclasses.fields(type(CFG)) if f.default is not dataclasses.MISSING
           or f.default_factory is not dataclasses.MISSING], [])
    check("a scorer whose limit differs from the configuration is refused",
          raises(lambda: RR.Reranker(FakeScorer(max_length=512), CFG)), True)

    # ------------------------------------------------------------------------------------------
    print("single date: exact inputs, order, ordinary 1-5 and extended 6-8")
    ents = [mk(f"{i}::para-0", i, f"[G{i}] Rule {i} on gold loan limits.", OPEN) for i in range(1, 13)]
    r, client = retriever(ents, [vec(1.0, 0.1 * i) for i in range(1, 13)])
    logits = {f"[G{i}]": float((i * 7) % 13) for i in range(1, 13)}
    sc = FakeScorer(logits)
    s5, run, probs, before = rerank(r, pq(Q, as_of=D(2020, 1, 1)), sc)
    res = run.result
    seg = res["segments"][0]
    check("the checker passes", probs, [])
    check("ordinary evidence is reranked positions 1-5", docs_of(seg["ordinary_evidence"]), [11, 9, 7, 5, 3])
    check("extended evidence is positions 6-8", docs_of(seg["extended_evidence"]), [1, 12, 10])
    check("...banded and positioned", [(x["band"], x["budget_position"]) for x in seg["extended_evidence"]],
          [("extended", 6), ("extended", 7), ("extended", 8)])
    pool = s5["searches"][seg["search_key"]]["pool"]
    check("the scorer saw the exact question, every time", {q for q, _ in sc.calls}, {Q})
    check("...and exactly the pool's SearchEntry texts, each once",
          sorted(p for _, p in sc.calls), sorted(g["text"] for g in pool))
    check("...with no title, clause label, date or status prepended",
          all(p == r.data.text_of[g["members"][0]["entry_id"]] for (_, p), g in
              zip(sorted(sc.calls, key=lambda x: x[1]), sorted(pool, key=lambda g: g["text"]))), True)
    check("the S5 result is unchanged and carried as is",
          (RR.digest(s5) == before, res["retrieval"] is s5, res["s5_digest"]), (True, True, before))
    check("S5 ranks and scores are copied, not changed",
          all(rr["fused_rank"] == pool[rr["pool_index"]]["fused_rank"]
              and rr["rrf_score"] == pool[rr["pool_index"]]["rrf_score"]
              for rr in res["searches"][seg["search_key"]]["ranking"]), True)
    check("raw logits, no threshold: every pool group ranked", len(res["searches"][seg["search_key"]]["ranking"]), 12)
    check("the configuration fingerprint is recorded", res["rerank_config"]["fingerprint"], CFG.fingerprint)
    check("the result is JSON (no NaN)", isinstance(json.dumps(res, allow_nan=False), str), True)
    check("every item supports the applicable rule in a supported segment",
          {x["supports_applicable_rule"] for x in seg["ordinary_evidence"] + seg["extended_evidence"]}, {True})
    _, run2, _, _ = rerank(r, pq(Q, as_of=D(2020, 1, 1)), FakeScorer(logits))
    check("two runs give the identical result", strip(run2.result) == strip(res), True)
    eq = FakeScorer(default=lambda p: 1.0)
    _, run3, probs3, _ = rerank(r, pq(Q, as_of=D(2020, 1, 1)), eq)
    rk = run3.result["searches"][seg["search_key"]]["ranking"]
    check("equal scores: S5 pool order decides, deterministically",
          ([x["pool_index"] for x in rk], probs3), (list(range(12)), []))
    client.close()

    # ------------------------------------------------------------------------------------------
    print("mandatory evidence: a requested paragraph at position 7, another outside the top 8")
    fill = [mk(f"{100 + j}::para-0", 100 + j, f"[F{j}] Gold loan filler {j}.", OPEN) for j in range(10)]
    doc = [mk(f"50::clau-{j}", 50, f"[P{j}] Gold loan paragraph {j}.", OPEN, clause_ref=f"{j}. Heading {j}")
           for j in range(1, 11)]
    lg = {f"[F{j}]": 100.0 - j for j in range(10)}
    lg.update({f"[P{j}]": -float(j) for j in range(1, 11)})
    lg["[P3]"], lg["[P9]"] = 94.5, -50.0
    r, client = retriever(fill + doc, [vec(1.0, 0.1)] * 20)
    parsed = pq(Q, as_of=D(2020, 1, 1), named=(50,),
                paras=(NamedParagraph(document_id=50, para="3"), NamedParagraph(document_id=50, para="9")))
    s5, run, probs, _ = rerank(r, parsed, FakeScorer(lg))
    seg = run.result["segments"][0]
    check("the checker passes", probs, [])
    p3 = [x for x in seg["extended_evidence"] if "[P3]" in x["card"]["text"]]
    check("paragraph 3 at position 7 sits in extended evidence, marked mandatory",
          [(x["rerank_position"], x["mandatory"], [m["reason"] for m in x["mandatory_reasons"]]) for x in p3],
          [(7, True, ["named_paragraph"])])
    p9 = [x for x in seg["mandatory_evidence"] if "[P9]" in x["card"]["text"]]
    nrank = len(run.result["searches"][seg["search_key"]]["ranking"])
    check("paragraph 9, ranked last, survives in mandatory evidence outside the budget",
          [(x["rerank_position"], x["band"], x["budget_position"], x["mandatory"]) for x in p9],
          [(nrank, "mandatory", None, True)])
    check("no group is listed twice",
          (len({x["text_hash"] for k in rerank_check.LISTS for x in seg[k]}),
           sum(len(seg[k]) for k in rerank_check.LISTS)), (9, 9))
    check("the named document's other groups stay available",
          len(seg["named_document_remaining"].get("50", [])) > 0, True)

    print("a named document with no group in the top 8 keeps its best group")
    fill = [mk(f"{200 + j}::para-0", 200 + j, f"[H{j}] Gold loan filler {j}.", OPEN) for j in range(10)]
    doc = [mk(f"60::clau-{j}", 60, f"[N{j}] Unrelated text {j}.", OPEN) for j in range(3)]
    lg = {f"[H{j}]": 50.0 - j for j in range(10)}
    lg.update({"[N0]": -10.0, "[N1]": -5.0, "[N2]": -20.0})
    r2, client2 = retriever(fill + doc, [vec(1.0, 0.1)] * 10 + [vec(0.0, 1.0)] * 3)
    s5b, runb, probsb, _ = rerank(r2, pq(Q, as_of=D(2020, 1, 1), named=(60,)), FakeScorer(lg))
    segb = runb.result["segments"][0]
    check("the checker passes", probsb, [])
    check("its best reranked group is kept as named_document_best",
          [("[N1]" in x["card"]["text"], x["mandatory_reasons"][0]["reason"]) for x in segb["mandatory_evidence"]],
          [(True, "named_document_best")])
    check("...and its other groups are listed as remaining, in reranked order",
          [s for s in segb["named_document_remaining"]["60"]],
          [text_sha256("[N0] Unrelated text 0."), text_sha256("[N2] Unrelated text 2.")])

    print("overflow: requested on demand, scored the same way, kept apart")
    fill = [mk(f"{300 + j}::para-0", 300 + j, f"[K{j}] Gold loan filler {j}.", OPEN) for j in range(6)]
    doc = [mk(f"70::clau-{j}", 70, f"[M{j}] Document seventy text {j}.", OPEN) for j in range(9)]
    r3, client3 = retriever(fill + doc, [vec(1.0, 0.1)] * 6 + [vec(0.0, 1.0)] * 9,
                            fusion=fusion_with(dense_budget=8, bm25_budget=8, fused_budget=3))
    sc3 = FakeScorer()
    s5c, runc, probsc, _ = rerank(r3, pq(Q, as_of=D(2020, 1, 1), named=(70,)), sc3)
    srch = s5c["searches"][runc.result["segments"][0]["search_key"]]
    no = [o["text_hash"] for o in srch["named_overflow"]]
    fo = [o["text_hash"] for o in srch["fused_overflow"]]
    calls = len(sc3.calls)
    check("the pool was reranked without scoring any overflow",
          (probsc, calls, len(no) > 0, len(fo) > 0), ([], len(srch["pool"]), True, True))
    req = runc.request_overflow("as_of", 0, no[:2] + fo[:1], "evidence check asked for more")
    check("requested overflow: scored, separate, eligible, with the request reason",
          (sorted(g["overflow_source"] for g in req["groups"]), req["reason"], len(sc3.calls) - calls,
           [g["request_position"] for g in req["groups"]]),
          (["fused_overflow", "named_overflow", "named_overflow"], "evidence check asked for more", 3, [1, 2, 3]))
    check("the checker passes with the request", rerank_check.check(runc.result, s5c, r3.data), [])
    pooled = [x["text_hash"] for k in ("ordinary_evidence", "extended_evidence", "mandatory_evidence")
              for x in runc.result["segments"][0][k]]
    check("requested groups never enter ordinary, extended or mandatory evidence",
          set(no[:2] + fo[:1]) & set(pooled), set())
    runc.request_overflow("as_of", 0, no[:1], "again")
    check("the same group again is a cache hit, not a second evaluation",
          (len(sc3.calls) - calls, runc.result["score_reuse"]["cache_hits"] >= 1), (3, True))
    check("a pool group cannot be requested as overflow",
          raises(lambda: runc.request_overflow("as_of", 0, [srch["pool"][0]["text_hash"]], "x")), True)
    check("an unknown group cannot be requested", raises(lambda: runc.request_overflow(
        "as_of", 0, [text_sha256("never held")], "x")), True)
    check("a request needs a reason", raises(lambda: runc.request_overflow("as_of", 0, no[:1], " ")), True)
    check("a segment that does not exist is refused", raises(lambda: runc.request_overflow("as_of", 3, no[:1], "x")), True)
    rel = FakeScorer()
    rel.released = True
    runc.table.scorer = rel
    check("a released scorer cannot extend the scores", raises(lambda: runc.request_overflow("as_of", 0, no[:1], "x")), True)
    check("...nor can a scorer with another fingerprint", raises(lambda: runc.request_overflow(
        "as_of", 0, no[:1], "x", scorer=FakeScorer(fingerprint="other"))), True)
    runc.request_overflow("as_of", 0, no[2:3], "after reload", scorer=sc3)
    check("...but the same scorer, reloaded, can", rerank_check.check(runc.result, s5c, r3.data), [])
    good_c = copy.deepcopy(runc.result)
    for client_ in (client, client2, client3):
        client_.close()

    # ------------------------------------------------------------------------------------------
    print("periods: score reuse across segments without merging their members")
    T = "[T] Shared text on gold loan limits."
    ents = [mk("1::para-0", 1, T, [(D(2020, 1, 1), D(2020, 1, 15))]),
            mk("2::para-0", 2, T, [(D(2020, 1, 10), None)]),
            mk("3::para-0", 3, "[U] Other gold text.", [(D(2010, 1, 1), None)])]
    r, client = retriever(ents, [vec(1.0, 0.2), vec(1.0, 0.2), vec(1.0, 0.5)])
    sc = FakeScorer({"[T]": 3.0, "[U]": 1.0})
    s5m, runm, probsm, _ = rerank(r, pq(Q, window=(D(2020, 1, 1), D(2020, 1, 31)), gran=DateGranularity.MONTH), sc)
    segs = runm.result["segments"]
    check("the checker passes", probsm, [])
    check("three segments, three searches", ([(s["first"], s["last"]) for s in segs], len(runm.result["searches"])),
          ([("2020-01-01", "2020-01-09"), ("2020-01-10", "2020-01-14"), ("2020-01-15", "2020-01-31")], 3))
    tmem = [[m["entry_id"] for m in s["ordinary_evidence"][0]["card"]["members"]] for s in segs]
    check("the shared text keeps each segment's own eligible members", tmem,
          [["1::para-0"], ["1::para-0", "2::para-0"], ["2::para-0"]])
    sr = runm.result["score_reuse"]
    check("each distinct text scored once: 2 evaluations, 4 cache hits, 6 occurrences",
          (sr["model_evaluations"], sr["cache_hits"], sr["candidate_occurrences"], len(sc.calls)), (2, 4, 6, 2))
    check("one key, one value in every segment",
          len({s["ordinary_evidence"][0]["score"]["logit"] for s in segs}), 1)
    bad = copy.deepcopy(runm.result)
    bad["segments"][2]["ordinary_evidence"][0]["card"] = copy.deepcopy(segs[0]["ordinary_evidence"][0]["card"])
    check("checker: another segment's members under a reused score are caught",
          any("card differs" in x for x in rerank_check.check(bad, s5m, r.data)), True)
    bad = copy.deepcopy(runm.result)
    bad["searches"][segs[2]["search_key"]]["ranking"][0]["score"]["logit"] = 9.0
    check("checker: one key with two values is caught",
          any("different values" in x or "order" in x or "differs from the search" in x
              for x in rerank_check.check(bad, s5m, r.data)), True)

    print("comparisons: historical, and present-oriented bounded at the snapshot")
    pe = [mk("1::para-0", 1, "[A] Rule A: limit is 10 per cent.", [(D(2015, 1, 1), D(2022, 3, 15))]),
          mk("2::para-0", 2, "[B] Rule B: limit is 12 per cent.", [(D(2022, 3, 15), None)]),
          mk("3::para-0", 3, "[C] Background text on limits.", [(D(2010, 1, 1), None)])]
    r4, client4 = retriever(pe, [vec(1.0, 0.2), vec(1.0, 0.3), vec(1.0, 0.9)])
    cmp_ = Comparison(anchor=CompareAnchor.DATES,
                      from_period=Period(D(2021, 1, 1), D(2021, 12, 31), DateGranularity.YEAR),
                      to_period=Period(D(2023, 1, 1), D(2023, 12, 31), DateGranularity.YEAR))
    sc = FakeScorer({"[A]": 2.0, "[B]": 2.5, "[C]": 1.0})
    s5x, runx, probsx, _ = rerank(r4, pq("How did the limit change between 2021 and 2023?", compare=cmp_,
                                         intent=Intent.WHAT_CHANGED), sc)
    segs = runx.result["segments"]
    check("the checker passes", probsx, [])
    check("both sides kept apart, each with its own evidence",
          [(s["endpoint_role"], docs_of(s["ordinary_evidence"])) for s in segs],
          [("compare_from", [1, 3]), ("compare_to", [2, 3])])
    check("the background text shared by both sides is scored once", len(sc.calls), 3)
    cb = Comparison(anchor=CompareAnchor.DATES,
                    from_period=Period(D(2021, 1, 1), D(2021, 12, 31), DateGranularity.YEAR),
                    to_date=SNAPSHOT_DATE, to_snapshot_bound=True, to_requested_date=REF)
    s5y, runy, probsy, _ = rerank(r4, pq("How has the limit changed since 2021 until today?", compare=cb,
                                         intent=Intent.WHAT_CHANGED, limits=(DateLimit.AFTER_SNAPSHOT,)),
                                  FakeScorer())
    to = [s for s in runy.result["segments"] if s["endpoint_role"] == "compare_to"]
    check("present-oriented side: searched at the snapshot, the requested day kept, not verified",
          [(s["first"], s["requested_date"], s["verified_for_requested_date"], s["evidence_role"]) for s in to],
          [(SNAPSHOT_DATE.isoformat(), REF.isoformat(), False, "applicable_rule")])
    check("the checker passes", probsy, [])
    bad = copy.deepcopy(runy.result)
    for s in bad["segments"]:
        s.pop("requested_date", None)
    check("checker: a lost snapshot-bound requested date is caught",
          any("requested date was lost" in x for x in rerank_check.check(bad, s5y, r4.data)), True)

    print("support limits: unsupported, clarification, before the corpus")
    sc = FakeScorer()
    s5u, runu, probsu, _ = rerank(r4, pq(Q, as_of=D(2026, 10, 1)), sc)
    check("after the snapshot: unsupported_only, nothing scored, no evidence",
          (runu.result["state"], runu.result["searches"], len(sc.calls),
           [s["evidence_role"] for s in runu.result["segments"]], probsu),
          ("unsupported_only", {}, 0, ["none"], []))
    from src.retrieve import query_parser as qp
    s5q, runq, probsq, _ = rerank(r4, qp.parse("What was the rule?", reference_date=REF, index=None), sc)
    check("needs clarification: nothing scored", (runq.result["state"], runq.result["searches"],
                                                   len(sc.calls), probsq), ("needs_clarification", {}, 0, []))
    bad = copy.deepcopy(runq.result)
    bad["searches"] = copy.deepcopy(runx.result["searches"])
    check("checker: an unretrievable request with a ranking is caught",
          any("was scored" in x for x in rerank_check.check(bad, s5q, r4.data)), True)
    s5o, runo, probso, _ = rerank(r4, pq(Q, as_of=D(1990, 1, 1)), sc)
    check("before the corpus: an empty pool, nothing scored, nothing listed",
          ([s["status"] for s in runo.result["segments"]], len(sc.calls),
           sum(len(s[k]) for s in runo.result["segments"] for k in rerank_check.LISTS), probso),
          (["before_corpus"], 0, 0, []))
    client4.close()
    client.close()

    # ------------------------------------------------------------------------------------------
    print("snapshot gap: named-document text and context, never applicable-rule evidence")
    gold = "Loan to value ratio for gold loans shall not exceed {} per cent."
    ents = [mk("31::para-0", 31, gold.format(60), [(D(2015, 1, 1), D(2026, 7, 31))]),
            mk("32::para-0", 32, gold.format(75), [(D(2014, 1, 1), D(2025, 11, 28))]),
            mk("33::para-0", 33, gold.format(75) + " (Directions)", [(SNAPSHOT_DATE, None)], corpus=Corpus.LIVE),
            mk("34::para-0", 34, "Acceptance of public deposits by NBFCs.", [(D(2010, 1, 1), D(2026, 7, 31))])]
    r, client = retriever(ents, [vec(1.0, 0.1), vec(1.0, 0.2), vec(1.0, 0.3), vec(0.2, 1.0)])
    s5g, rung, probsg, _ = rerank(r, pq("What did document 31 provide on gold loans?", as_of=D(2026, 3, 1),
                                        named=(31,)), FakeScorer())
    sg = rung.result["segments"][0]
    check("the checker passes", probsg, [])
    check("a named document in the gap: no ordinary or extended evidence",
          (sg["status"], sg["evidence_role"], sg["ordinary_evidence"], sg["extended_evidence"]),
          ("snapshot_gap", "named_document_text_only", [], []))
    check("...its own text as document-text evidence, not supporting the general rule",
          [(docs_of([x]), x["supports_applicable_rule"], x["document_text_support"], x["evidence_role"])
           for x in sg["document_text_evidence"]], [([31], False, [31], "named_document_text_only")])
    check("...other groups as context, not supporting",
          {(x["supports_applicable_rule"], x["evidence_role"]) for x in sg["context_evidence"]},
          {(False, "not_supporting")})
    s5h, runh, probsh, _ = rerank(r, pq("What was the gold loan limit?", as_of=D(2026, 3, 1)), FakeScorer())
    sh = runh.result["segments"][0]
    check("a general question in the gap: context only, nothing supporting",
          (sh["evidence_role"], sh["document_text_evidence"], sh["ordinary_evidence"],
           {x["supports_applicable_rule"] for x in sh["context_evidence"]}, probsh),
          ("not_supporting", [], [], {False}, []))
    bad = copy.deepcopy(rung.result)
    bad["segments"][0]["ordinary_evidence"] = bad["segments"][0]["document_text_evidence"]
    bad["segments"][0]["document_text_evidence"] = []
    check("checker: gap document text promoted to ordinary evidence is caught",
          any("applicable-rule evidence" in x for x in rerank_check.check(bad, s5g, r.data)), True)
    bad = copy.deepcopy(runh.result)
    bad["segments"][0]["context_evidence"][0]["supports_applicable_rule"] = True
    check("checker: a gap group presented as supporting is caught",
          any("presented as supporting" in x for x in rerank_check.check(bad, s5h, r.data)), True)
    bad = copy.deepcopy(runh.result)
    bad["segments"][0]["context_evidence"][0]["evidence_role"] = "applicable_rule"
    check("checker: a changed evidence role is caught",
          any("evidence role" in x for x in rerank_check.check(bad, s5h, r.data)), True)

    print("snapshot gap: unnecessary scoring is skipped (C61), evidence and restrictions kept")
    scg = FakeScorer()
    s5g2, rung2, probsg2, _ = rerank(r, pq("What did document 31 provide on gold loans?", as_of=D(2026, 3, 1),
                                           named=(31,)), scg)
    sg2 = rung2.result["segments"][0]
    pool_g = s5g2["searches"][sg2["search_key"]]["pool"]
    doc31 = [g["text"] for g in pool_g if any(m["document_id"] == 31 for m in g["members"])]
    check("the checker passes", probsg2, [])
    check("named gap question: only the named document's own text is scored",
          sorted(p for _, p in scg.calls), sorted(doc31))
    rk_g = rung2.result["searches"][sg2["search_key"]]["ranking"]
    check("...every pool group is still in the ranking, the others not_scored with a reason",
          (len(rk_g), sorted({(x["score"]["status"], x["score"].get("reason")) for x in rk_g
                              if x["score"]["status"] != "scored"})),
          (len(pool_g), [("not_scored", RR.NOT_SCORED_REASON)]))
    check("...no fabricated number on a not-scored group",
          {x["score"]["logit"] for x in rk_g if x["score"]["status"] == "not_scored"}, {None})
    check("...context kept, in S5 pool order, not supporting",
          ([x["rerank_position"] for x in sg2["context_evidence"]] ==
           sorted(x["rerank_position"] for x in sg2["context_evidence"]),
           {(x["supports_applicable_rule"], x["evidence_role"]) for x in sg2["context_evidence"]},
           len(sg2["context_evidence"]) == min(8, len(pool_g) - len(doc31))),
          (True, {(False, "not_supporting")}, True))
    check("...document-text evidence keeps its separate role, never ordinary",
          (sg2["ordinary_evidence"], sg2["extended_evidence"],
           [(x["evidence_role"], x["supports_applicable_rule"]) for x in sg2["document_text_evidence"]]),
          ([], [], [("named_document_text_only", False)]))
    check("...the search records its scoring scope and the limitation is stated",
          (rung2.result["searches"][sg2["search_key"]]["scoring_scope"],
           "snapshot_gap_context_not_scored" in [x["code"] for x in rung2.result["limitations"]]),
          ("snapshot_gap_named_document_evidence_only", True))
    check("...excluded evidence is carried, never scored",
          (sg2["excluded_evidence"] if "excluded_evidence" in sg2 else None,
           set(p for _, p in scg.calls) <= {g["text"] for g in pool_g}), (None, True))
    sch = FakeScorer()
    s5h2, runh2, probsh2, _ = rerank(r, pq("What was the gold loan limit?", as_of=D(2026, 3, 1)), sch)
    sh2 = runh2.result["segments"][0]
    check("general gap question: nothing is scored at all, context still listed",
          (len(sch.calls), len(sh2["context_evidence"]) > 0, sh2["ordinary_evidence"], probsh2), (0, True, [], []))
    check("a supported segment still scores every pool group",
          RR.scoring_scope(s5m, s5m["endpoints"][0]["segments"][0]["search_key"]), None)
    bad = copy.deepcopy(runh2.result)
    x0 = bad["searches"][sh2["search_key"]]["ranking"][0]
    x0["score"] = {"status": "scored", "basis": "full_passage", "logit": 1.0,
                   "key": RR.score_key(sch.fingerprint, s5h2["question"], pool_g[x0["pool_index"]]["text"], "full"),
                   "tokens": 5}
    check("checker: gap context that was scored anyway is caught",
          any("gap context that supports nothing was scored" in x for x in rerank_check.check(bad, s5h2, r.data)), True)
    bad = copy.deepcopy(rung2.result)
    for x in bad["searches"][sg2["search_key"]]["ranking"]:
        if x["score"]["status"] == "scored":
            x["score"] = {"status": "not_scored", "basis": None, "logit": None, "reason": RR.NOT_SCORED_REASON}
    check("checker: named-document gap evidence left unscored is caught",
          any("named-document gap evidence was not scored" in x for x in rerank_check.check(bad, s5g2, r.data)), True)
    bad = copy.deepcopy(runh2.result)
    bad["searches"][sh2["search_key"]]["ranking"][0]["score"]["logit"] = 0.0
    check("checker: a not-scored group with a fabricated number is caught",
          any("not-scored group carries a number" in x for x in rerank_check.check(bad, s5h2, r.data)), True)
    bad = copy.deepcopy(runh2.result)
    bad["segments"][0]["ordinary_evidence"] = bad["segments"][0]["context_evidence"][:1]
    bad["segments"][0]["context_evidence"] = bad["segments"][0]["context_evidence"][1:]
    check("checker: not-scored context promoted to ordinary evidence is caught",
          any("applicable-rule evidence" in x for x in rerank_check.check(bad, s5h2, r.data)), True)
    # C64: the gap scoring basis is document identity alone (scoring_scope on hand-made pools; no
    # valid handoff can hold a forced group of an unnamed document, so this is checked directly).
    gap = {"named_documents": [31], "endpoints": [{"role": "as_of", "segments": [
        {"status": "snapshot_gap", "search_key": "k", "document_text_support": {"documents": {}}}]}],
        "searches": {"k": {"pool": [
            {"text_hash": "a", "forced_reasons": [{"reason": "named_paragraph", "document_id": 77, "para": "3"}],
             "members": [{"document_id": 77, "corpus": "withdrawn"}]},
            {"text_hash": "b", "forced_reasons": [{"reason": "named_container", "document_id": 31, "para": "III"}],
             "members": [{"document_id": 31, "corpus": "withdrawn"}]},
            {"text_hash": "c", "forced_reasons": [], "members": [{"document_id": 31, "corpus": "live"}]},
            {"text_hash": "d", "forced_reasons": [], "members": [{"document_id": 40, "corpus": "withdrawn"}]},
            {"text_hash": "e", "forced_reasons": [], "members": [{"document_id": 40, "corpus": "withdrawn"},
                                                              {"document_id": 31, "corpus": "withdrawn"}]}]}}}
    check("C64: a mandatory reason of an unnamed document never justifies a gap score; a reference "
          "candidate is scored only as the named document's own withdrawn text; live text never",
          sorted(RR.scoring_scope(gap, "k")), ["b", "e"])
    gap2 = copy.deepcopy(gap)
    gap2["searches"]["k"]["pool"][1]["forced_reasons"] = []
    check("C64: the same named withdrawn text is scored with or without a retention reason",
          sorted(RR.scoring_scope(gap2, "k")), ["b", "e"])
    client.close()

    # ------------------------------------------------------------------------------------------
    print("requested references: confirmed provisions against ambiguous candidates (C62)")
    from src.retrieve.contracts import ProvisionKind, ProvisionRef
    fillr = [mk(f"{500 + j}::para-0", 500 + j, f"[R{j}] Gold loan filler {j}.", OPEN) for j in range(10)]
    d95 = [mk("95::clau-6", 95, "[A6] Six alpha on deposits.", OPEN, clause_ref="6. Alpha"),
           mk("95::clau-20", 95, "[B6] Six beta on returns.", OPEN, clause_ref="(6) Beta"),
           mk("95::clau-7.1", 95, "[C7a] Seven, first part.", OPEN, clause_ref="7. Gamma"),
           mk("95::clau-7.2", 95, "[C7b] Seven, second part.", OPEN, clause_ref="7. Gamma"),
           mk("95::clau-30", 95, "[D3] Annex III heading text.", OPEN, clause_ref="Annex III List of circulars"),
           mk("95::clau-40", 95, "[E1] Chapter I first.", OPEN, clause_ref="Chapter I Preliminary"),
           mk("95::clau-41", 95, "[E2] Chapter I again.", OPEN, clause_ref="Chapter I General")]
    lgr = {f"[R{j}]": 100.0 - j for j in range(10)}
    lgr.update({"[A6]": -1.0, "[B6]": -2.0, "[C7a]": -3.0, "[C7b]": -4.0, "[D3]": -5.0, "[E1]": -6.0,
                "[E2]": -7.0})
    rr_, clientr = retriever(fillr + d95, [vec(1.0, 0.1)] * 10 + [vec(0.0, 1.0)] * 7)
    provs = (ProvisionRef(kind=ProvisionKind.PARAGRAPH, raw="paragraph 6", label="6", span=(0, 1), document_id=95),
             ProvisionRef(kind=ProvisionKind.PARAGRAPH, raw="paragraph 7", label="7", span=(2, 3), document_id=95),
             ProvisionRef(kind=ProvisionKind.ANNEX, raw="Annex III", label="III", span=(4, 5), document_id=95),
             ProvisionRef(kind=ProvisionKind.CHAPTER, raw="Chapter I", label="I", span=(6, 7), document_id=95))
    parsed = pq(Q, as_of=D(2020, 1, 1), named=(95,), provs=provs,
                paras=tuple(NamedParagraph(document_id=95, para=p) for p in ("6", "7", "III", "I")))
    s5r, runr, probsr, _ = rerank(rr_, parsed, FakeScorer(lgr))
    segr = runr.result["segments"][0]
    check("the checker passes", probsr, [])
    st_ = {(x["para"], x["status"]) for x in segr["requested_references"]}
    check("paragraph 7 (one heading, two parts) confirmed; paragraph 6 on two headings ambiguous; "
          "Annex III heading-only; Chapter I on two headings ambiguous", st_,
          {("7", "confirmed"), ("6", "ambiguous"), ("III", "heading_only"), ("I", "ambiguous")})
    m_ = {x["card"]["text"][:5]: x for x in segr["mandatory_evidence"]}
    check("every candidate survives outside the budget, none dropped or chosen",
          sorted(m_), sorted(["[A6] ", "[B6] ", "[C7a]", "[C7b]", "[D3] ", "[E1] ", "[E2] "]))
    check("confirmed paragraph groups: mandatory and resolved",
          {(m_[k]["retention"], m_[k]["resolves_requested_reference"], m_[k]["mandatory"]) for k in ("[C7a]", "[C7b]")},
          {("confirmed_provision", True, True)})
    check("ambiguous and heading-only candidates: retained, never presented as resolved",
          {(m_[k]["retention"], m_[k]["resolves_requested_reference"])
           for k in ("[A6] ", "[B6] ", "[D3] ", "[E1] ", "[E2] ")}, {("reference_candidate", False)})
    check("...their provenance kept: the S5 forced reasons and each matched place",
          ({"reason", "document_id", "para", "kinds", "matched_by"} <= set(m_["[A6] "]["mandatory_reasons"][0]),
           len([p for rr2 in runr.result["searches"][segr["search_key"]][
              "reference_resolution"] if rr2["para"] == "6" for p in rr2["places"]])),
          (True, 2))
    check("candidates of every request are listed in the segment", all(
        c["listed_in"] == "mandatory_evidence" for x in segr["requested_references"] for c in x["candidates"]), True)
    bad = copy.deepcopy(runr.result)
    for x in bad["segments"][0]["mandatory_evidence"]:
        if x["card"]["text"].startswith("[A6]"):
            x["resolves_requested_reference"] = True
    check("checker: an ambiguous candidate presented as resolved is caught",
          any("presented as resolved" in x for x in rerank_check.check(bad, s5r, rr_.data)), True)
    bad = copy.deepcopy(runr.result)
    for x in bad["segments"][0]["mandatory_evidence"]:
        if x["card"]["text"].startswith("[B6]"):
            x["retention"] = "confirmed_provision"
    check("checker: a candidate's retention upgraded to confirmed is caught",
          any("retention" in x for x in rerank_check.check(bad, s5r, rr_.data)), True)
    bad = copy.deepcopy(runr.result)
    for rr2 in bad["searches"][segr["search_key"]]["reference_resolution"]:
        if rr2["para"] == "6":
            rr2["status"] = "confirmed"
    check("checker: an ambiguous resolution relabelled confirmed is caught",
          any("reference resolution is not" in x for x in rerank_check.check(bad, s5r, rr_.data)), True)
    bad = copy.deepcopy(runr.result)
    bad["segments"][0]["mandatory_evidence"] = [x for x in bad["segments"][0]["mandatory_evidence"]
                                                if not x["card"]["text"].startswith("[E2]")]
    check("checker: one ambiguous candidate dropped (one chosen) is caught",
          any("did not survive" in x or "was lost" in x for x in rerank_check.check(bad, s5r, rr_.data)), True)
    clientr.close()
    client = None

    # ------------------------------------------------------------------------------------------
    print("masked provisions: excluded text never reaches the scorer")
    parent = "1. Rule on gold loans applies. (b) EXCLUDED_SECRET provision on gold loans. Tail of the gold rule."
    a, b = parent.index("(b)"), parent.index("Tail")
    cut_text = parent[:a] + parent[b:]
    cut = SearchEntry(
        entry_id="5::clau-1|minus:5::clau-1#1(b)", variant=EntryVariant.SPANS_CUT, shown_unit_id="5::clau-1",
        shown_unit_kind=UnitKind.CHUNK, chunk_id="5::clau-1", document_id=5, corpus=Corpus.WITHDRAWN,
        text=cut_text, text_hash=text_sha256(cut_text), source_text_hash=text_sha256(parent),
        source_segments=((0, a), (b, len(parent))),
        windows=tuple(EntryWindows(config=c, intervals=(Interval(D(2010, 1, 1), D(2021, 6, 1)),)) for c in CONFIGS),
        cut=(CutSpan(unit_id="5::clau-1#1(b)", provision="1(b)", span=(a, b),
                     reasons=(ExclusionReason.PROVISION_NOT_YET,)),), clause_ref="1. Rule")
    whole = mk("5::clau-1", 5, parent, [(D(2021, 6, 1), None)], clause_ref="1. Rule")
    other = mk("6::para-0", 6, "Gold loans: general text.", OPEN)
    r, client = retriever([cut, whole, other], [vec(1.0, 0.1), vec(1.0, 0.1), vec(1.0, 0.5)])
    sc = FakeScorer()
    s5k, runk, probsk, _ = rerank(r, pq(Q, as_of=D(2020, 1, 1), named=(5,),
                                        paras=(NamedParagraph(document_id=5, para="1(b)"),)), sc)
    check("the checker passes", probsk, [])
    check("the cut text is scored; the excluded provision's words never are",
          (cut_text in [p for _, p in sc.calls], any("EXCLUDED_SECRET" in p for _, p in sc.calls)), (True, False))
    check("...nor are they in token counting", any("EXCLUDED_SECRET" in p for p in sc.length_calls), False)
    grp = [x for k in rerank_check.LISTS for x in runk.result["segments"][0][k] if x["card"]["text"] == cut_text]
    check("the cut entry keeps its two pieces and its cut record",
          [(len(x["card"]["members"][0]["pieces"]), x["card"]["members"][0]["cut"][0]["unit_id"]) for x in grp],
          [(2, "5::clau-1#1(b)")])
    bad = copy.deepcopy(runk.result)
    for k in rerank_check.LISTS:
        for x in bad["segments"][0][k]:
            if x["card"]["text"] == cut_text:
                x["card"]["text"] = parent
    check("checker: the parent text restored into a card is caught",
          any("card differs" in x for x in rerank_check.check(bad, s5k, r.data)), True)
    bad = copy.deepcopy(runk.result)
    rk = bad["searches"][bad["segments"][0]["search_key"]]["ranking"]
    rk[0]["score"]["key"] = RR.score_key(sc.fingerprint, Q, parent, "full")
    check("checker: a score of a passage other than the exact text is caught",
          any("not that of the exact question and text" in x for x in rerank_check.check(bad, s5k, r.data)), True)
    sc2 = FakeScorer()
    rerank(r, pq(Q, as_of=D(2022, 1, 1)), sc2)
    check("once the provision is in force, the whole text (with it) is what is scored",
          parent in [p for _, p in sc2.calls], True)
    client.close()

    # ------------------------------------------------------------------------------------------
    print("over-length fallback (synthetic limit of 40 tokens)")
    cfg40 = dataclasses.replace(CFG, max_length=40)
    q = "gold loan limits"           # 3 words: a pair is 7 + passage words
    shorts = [mk(f"{400 + j}::para-0", 400 + j, f"[S{j}] gold loan short {j}.", OPEN) for j in range(6)]
    c1 = mkc("80::clau-1", 80, [words("[C1a]", 20), words("[C1b]", 20)], OPEN)
    c2 = mkc("81::clau-1", 81, [words("[C2a]", 10), words("[C2b]", 40)], OPEN)
    c3 = mkc("82::clau-1", 82, [words("[C3a]", 40), words("[C3b]", 40)], OPEN)
    long1 = mk("83::clau-6", 83, words("[L1]", 50), OPEN, clause_ref="6. Long paragraph")
    ents = shorts + [c1, c2, c3, long1]
    r, client = retriever(ents, [vec(1.0, 0.1)] * len(ents))
    lg = {f"[S{j}]": 10.0 - j for j in range(6)}
    lg.update({"[C1a]": 2.0, "[C1b]": 3.0, "[C2a]": 1.5, "[C2b]": 99.0, "[C3a]": 50.0, "[L1]": 60.0})
    sc = FakeScorer(lg, max_length=40)
    s5l, runl, probsl, _ = rerank(r, pq(q, as_of=D(2020, 1, 1), named=(83,),
                                        paras=(NamedParagraph(document_id=83, para="6"),)), sc, cfg40)
    rk = {x["text_hash"]: x for x in runl.result["searches"][runl.result["segments"][0]["search_key"]]["ranking"]}
    sl = runl.result["segments"][0]
    check("the checker passes", probsl, [])
    s1 = rk[c1.text_hash]["score"]
    check("combined entry over the limit: each piece scored on its own boundaries, best piece ranks it",
          (s1["status"], s1["logit"], [p["text"] for p in s1["pieces"]], s1["not_equivalent_to_full_passage"]),
          ("scored_by_piece", 3.0, [list(x) for x in (c1.source_segments)], True))
    check("...the scorer saw each piece's exact text, never the whole",
          (c1.text[:c1.source_segments[0][1]] in [p for _, p in sc.calls], c1.text in [p for _, p in sc.calls]),
          (True, False))
    s2 = rk[c2.text_hash]["score"]
    check("a piece over the limit is flagged, the other piece scores the group",
          (s2["status"], s2["logit"], s2["unscored_pieces"], [p["status"] for p in s2["pieces"]],
           s2["pieces"][1].get("reason")), ("scored_by_piece", 1.5, 1, ["scored", "unscored"], "piece_over_length"))
    s3 = rk[c3.text_hash]["score"]
    check("no piece within the limit: unscored, no number", (s3["status"], s3["logit"], s3["reason"]),
          ("unscored", None, "no_piece_within_limit"))
    s4 = rk[long1.text_hash]["score"]
    check("a continuous over-length passage: unscored, kept whole", (s4["status"], s4["logit"], s4["reason"]),
          ("unscored", None, "continuous_over_length"))
    order = runl.result["searches"][sl["search_key"]]["ranking"]
    check("unscored groups come after every scored group, in S5 pool order",
          ([x["score"]["status"] for x in order][-2:], sorted(x["pool_index"] for x in order[-2:]) ==
           [x["pool_index"] for x in order[-2:]]), (["unscored", "unscored"], True))
    lm = [x for x in sl["mandatory_evidence"] if x["text_hash"] == long1.text_hash]
    check("the requested paragraph survives though it could not be scored",
          [(x["mandatory"], x["score"]["status"], x["card"]["text"] == long1.text) for x in lm],
          [(True, "unscored", True)])
    check("the limitation is recorded", "over_length_fallback_used" in [x["code"] for x in runl.result["limitations"]], True)
    bad = copy.deepcopy(runl.result)
    bad["searches"][sl["search_key"]]["ranking"][[x["text_hash"] for x in order].index(c2.text_hash)]["score"]["logit"] = 99.0
    check("checker: a piece-scored group whose score is not its best piece is caught",
          any("best piece" in x for x in rerank_check.check(bad, s5l, r.data)), True)
    bad = copy.deepcopy(runl.result)
    i3 = [x["text_hash"] for x in order].index(c3.text_hash)
    bad["searches"][sl["search_key"]]["ranking"][i3]["score"]["reason"] = None
    check("checker: an unscored group without a reason is caught",
          any("without an actual reason" in x for x in rerank_check.check(bad, s5l, r.data)), True)
    bad = copy.deepcopy(runl.result)
    bad["searches"][sl["search_key"]]["ranking"][i3]["score"]["logit"] = 0.5
    check("checker: an unscored group with a fabricated number is caught",
          any("carries a number" in x for x in rerank_check.check(bad, s5l, r.data)), True)
    bad = copy.deepcopy(runl.result)
    bad["searches"][sl["search_key"]]["ranking"][[x["text_hash"] for x in order].index(c1.text_hash)][
        "score"]["not_equivalent_to_full_passage"] = False
    check("checker: a piece score presented as a full-passage score is caught",
          any("presented as a full-passage" in x for x in rerank_check.check(bad, s5l, r.data)), True)
    client.close()

    # ------------------------------------------------------------------------------------------
    print("model-scoring failures are explicit")
    ents = [mk(f"{i}::para-0", i, f"[G{i}] Rule {i}.", OPEN) for i in range(1, 4)]
    r, client = retriever(ents, [vec(1.0, 0.1 * i) for i in range(1, 4)])
    for fail in ("nan", "int", "raise", "length"):
        check(f"a scorer that {'returns NaN' if fail == 'nan' else 'returns an int' if fail == 'int' else 'raises' if fail == 'raise' else 'gives length 0'} is refused",
              raises(lambda: rerank(r, pq(Q, as_of=D(2020, 1, 1)), FakeScorer(fail=fail))), True)
    s5f = r.retrieve(pq(Q, as_of=D(2020, 1, 1)))
    badf = copy.deepcopy(s5f)
    next(iter(badf["searches"].values()))["pool"][0]["members"][0]["entry_id"] = "999::para-0"
    check("an S5 result that fails its handoff check is refused",
          raises(lambda: RR.Reranker(FakeScorer(), CFG).rerank(badf, r.data)), True)
    import torch
    from src.retrieve import rerank_model as RM
    for t, label in ((torch.tensor([[float("nan")]]), "a NaN logit"), (torch.zeros(2, 1), "two logits"),
                     (torch.zeros(1, 2), "two labels"), (torch.zeros(1, 1, dtype=torch.float64), "float64"),
                     ([[0.0]], "a list")):
        check(f"model output check refuses {label}", raises(lambda: RM.check_output(t), RM.ModelOutputError), True)
    check("model output check accepts one finite float32 logit", RM.check_output(torch.tensor([[1.25]])), 1.25)
    client.close()

    # ------------------------------------------------------------------------------------------
    print("checker: deliberate violations")
    ents = [mk(f"{i}::para-0", i, f"[G{i}] Rule {i} on gold loan limits.", OPEN) for i in range(1, 13)]
    ents += [mk(f"90::clau-{j}", 90, f"[Z{j}] Ninety {j}.", OPEN, clause_ref=f"{j}. H") for j in range(1, 4)]
    r, client = retriever(ents, [vec(1.0, 0.1 * i) for i in range(1, 13)] + [vec(0.0, 1.0)] * 3)
    lg = {f"[G{i}]": float((i * 7) % 13) for i in range(1, 13)}
    lg.update({"[Z1]": -5.0, "[Z2]": -6.0, "[Z3]": 9.5})
    s5v, runv, probsv, _ = rerank(r, pq(Q, as_of=D(2020, 1, 1), named=(90,),
                                        paras=(NamedParagraph(document_id=90, para="1"),)), FakeScorer(lg))
    check("the clean result passes", probsv, [])
    good = runv.result
    key = good["segments"][0]["search_key"]

    def broken(label, mutate, needle, s5_=None):
        bad = copy.deepcopy(good)
        mutate(bad)
        got = rerank_check.check(bad, s5_ or s5v, r.data)
        check(f"caught: {label}", any(needle in x for x in got), True)

    s5changed = copy.deepcopy(s5v)
    s5changed["question"] = "another question"
    broken("the S5 result changed", lambda b: None, "differs from the one reranked", s5changed)
    broken("a pool group dropped from the ranking", lambda b: b["searches"][key]["ranking"].pop(), "not exactly the pool")
    broken("two groups swapped", lambda b: b["searches"][key]["ranking"].insert(0, b["searches"][key]["ranking"].pop(1)),
           "documented order")
    broken("positions not 1..n", lambda b: b["searches"][key]["ranking"][0].update(rerank_position=5), "1..n")

    def mut_rank_s5(b):
        b["searches"][key]["ranking"][0]["fused_rank"] = 99
    broken("an S5 rank changed", mut_rank_s5, "S5 ranks, scores or reasons changed")
    broken("a NaN score", lambda b: b["searches"][key]["ranking"][0]["score"].update(logit=float("nan")), "finite")
    broken("an item card text changed",
           lambda b: b["segments"][0]["ordinary_evidence"][0]["card"].update(text="changed text"), "card differs")
    broken("a member removed from an item",
           lambda b: b["segments"][0]["ordinary_evidence"][0]["card"]["members"].pop(), "card differs")
    broken("source-quality fields removed",
           lambda b: b["segments"][0]["ordinary_evidence"][0]["card"].pop("source_quality"), "card differs")
    broken("an ordinary item from outside the pool",
           lambda b: b["segments"][0]["ordinary_evidence"][0].update(text_hash=text_sha256("x")), "not a group of this")
    broken("ordinary evidence not positions 1-5",
           lambda b: b["segments"][0]["ordinary_evidence"].pop(0), "ordinary evidence is not")
    broken("a group listed twice",
           lambda b: b["segments"][0]["mandatory_evidence"].append(b["segments"][0]["ordinary_evidence"][0]),
           "listed twice")
    mand = good["segments"][0]["mandatory_evidence"]
    check("(the fixture has a requested paragraph outside the top 8)",
          [x["mandatory_reasons"][0]["reason"] for x in mand], ["named_paragraph"])
    broken("mandatory evidence dropped", lambda b: b["segments"][0]["mandatory_evidence"].clear(), "did not survive")
    broken("the mandatory marker removed",
           lambda b: b["segments"][0]["mandatory_evidence"][0].update(mandatory=False), "mandatory")
    broken("a support flag changed",
           lambda b: b["segments"][0]["ordinary_evidence"][0].update(supports_applicable_rule=False), "support is not S5's")
    broken("the configuration fingerprint changed",
           lambda b: b["rerank_config"].update(ordinary_budget=6), "configuration fingerprint")
    broken("an unknown score status", lambda b: b["searches"][key]["ranking"][0]["score"].update(status="guessed"),
           "unknown score status")
    broken("segments that do not mirror S5", lambda b: b["segments"][0].update(first="2019-01-01"), "mirror")

    def mut_ov(b):
        b["overflow_requests"] = copy.deepcopy(good_c["overflow_requests"])
    broken("an overflow request belonging to no segment", mut_ov, "belongs to no segment")
    gc_ = copy.deepcopy(good_c)
    ov = gc_["overflow_requests"][0]["groups"][0]
    ov["text_hash"] = gc_["segments"][0]["ordinary_evidence"][0]["text_hash"]
    check("caught: a pool group passed off as requested overflow",
          any("not this search's overflow" in x for x in rerank_check.check(gc_, s5c, r3.data)), True)
    gc_ = copy.deepcopy(good_c)
    gc_["overflow_requests"][0]["groups"][0]["card"]["members"].pop()
    check("caught: requested overflow without all its eligible members",
          any("members are not its eligible ones" in x for x in rerank_check.check(gc_, s5c, r3.data)), True)
    gc_ = copy.deepcopy(good_c)
    gc_["overflow_requests"][0]["groups"][0]["mandatory"] = True
    check("caught: requested overflow marked mandatory",
          any("marked mandatory" in x for x in rerank_check.check(gc_, s5c, r3.data)), True)
    client.close()


def real(check):
    print("\nreal model (local cache, pinned revision, full hashes)")
    import gc
    from src.retrieve import benchmark_rerank as BR
    from src.retrieve import rerank_model as RM
    check("config.yaml pins the model, revision and hashes the benchmark measured",
          (CFG.model, CFG.revision, CFG.weights_sha256, CFG.tokenizer_sha256),
          (BR.MODEL_ID, BR.REVISION, BR.WEIGHTS_SHA256, BR.TOKENIZER_SHA256))
    pairs = [("What is the loan to value limit for gold loans?",
              "The loan to value ratio for loans against gold jewellery shall not exceed 75 per cent."),
             ("What is the loan to value limit for gold loans?",
              "NBFCs accepting public deposits shall maintain liquid assets."),
             ("Which HFCs must report quarterly?", "Every housing finance company shall report quarterly.")]
    h = BR.Scorer(max_length=2048, path=BR.local_reranker(check_weights=False))
    want, _, _ = h.score(pairs, batch_size=1)
    del h
    gc.collect()
    ce = RM.CrossEncoder(CFG)
    d = ce.describe()
    check("weights and tokenizer verified in full against config.yaml",
          (d["verification"]["weights_sha256_verified"], d["verification"]["tokenizer_sha256_verified"]),
          (CFG.weights_sha256, CFG.tokenizer_sha256))
    check("float32, CPU, 8 threads, eval mode, one label, position limit 8192",
          (d["dtype"], d["device"], d["threads"], ce.model.training, d["num_labels"], d["position_limit"]),
          ("torch.float32", "cpu", 8, False, 1, 8192))
    got = [ce.score(q, p) for q, p in pairs]
    check("production scores equal the benchmark harness's on identical inputs (bit for bit)", got, want)
    check("repeat: identical", [ce.score(q, p) for q, p in pairs], got)
    check("a relevant passage outscores an unrelated one", got[0] > got[1], True)
    long_p = " ".join(["The Reserve Bank directs that every lender shall keep records."] * 260)
    n = ce.pair_length(pairs[0][0], long_p)
    check("a pair over 2048 tokens is measured, not truncated", n > 2048, True)
    check("...and scoring it raises InputTooLong", raises(lambda: ce.score(pairs[0][0], long_p), RM.InputTooLong), True)

    ents = [mk("1::para-0", 1, pairs[0][1], OPEN), mk("2::para-0", 2, pairs[1][1], OPEN),
            mk("3::para-0", 3, long_p, OPEN, clause_ref="6. Records"),
            mkc("4::clau-1", 4, ["Gold loans: the ceiling on loan to value is 75 per cent. ", long_p], OPEN)]
    r, client = retriever(ents, [vec(1.0, 0.1), vec(1.0, 0.2), vec(1.0, 0.3), vec(1.0, 0.4)])
    parsed = pq(pairs[0][0], as_of=D(2020, 1, 1), named=(3,), paras=(NamedParagraph(document_id=3, para="6"),))
    s5, run1, p1, _ = rerank(r, parsed, ce)
    _, run2, p2, _ = rerank(r, parsed, ce)
    rk = run1.result["searches"][run1.result["segments"][0]["search_key"]]["ranking"]
    check("real model on a synthetic S5 result: the checker passes, twice", (p1, p2), ([], []))
    check("...and the two runs are identical", strip(run1.result) == strip(run2.result), True)
    check("...the over-length paragraph is unscored but mandatory; the combined entry scored by piece",
          sorted((x["members"][0], x["score"]["status"], x["mandatory"]) for x in rk),
          [("1::para-0", "scored", False), ("2::para-0", "scored", False),
           ("3::para-0", "unscored", True), ("4::clau-1|provisions:4::clau-1#a,4::clau-1#b", "scored_by_piece", False)])
    check("...the result records the scorer and configuration fingerprints",
          (run1.result["scorer_fingerprint"] == ce.fingerprint, run1.result["rerank_config"]["fingerprint"]),
          (True, CFG.fingerprint))
    client.close()
    ce.release()
    check("after release, scoring is refused", raises(lambda: ce.score(*pairs[0]), RuntimeError), True)
    ce2 = RM.CrossEncoder(CFG, _verified={"path": ce.path, "record": ce.verification})
    check("a reload in the same session re-checks the snapshot without re-hashing the weights",
          (ce2.verification["weights_verified_earlier_in_session"], ce2.fingerprint == ce.fingerprint,
           [ce2.score(q, p) for q, p in pairs] == got), (True, True, True))
    ce2.release()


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
