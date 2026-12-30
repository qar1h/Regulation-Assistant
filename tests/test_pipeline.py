"""The whole pipeline (S9), offline: question in, checked answer and trace out. Real entries and the real store of index 4; cached vectors stand
in for the question encoder, a stand-in for the reranker, a simulated runtime for the language model. It shows that the parts fit together.
It shows nothing about how well the real models find, rank or answer.

    python -m tests.test_pipeline
"""
import json
import pathlib
import tempfile
from collections import Counter
from datetime import date

from src import pipeline as P
from src import pipeline_config as PC
from src import trace as T
from src.generate import component2 as C2
from src.generate import evidence_v3 as E3
from src.generate import record_names as RN
from src.generate import runtime as RT
from src.retrieve import settings as ST
from src.retrieve import validity as V
from src.retrieve import rerank as RR
from src.retrieve.measure_annotate import _Scorer
from tests.rig_v4 import REF, Rig

G = C2.Generation
out = lambda claims=(), open_=(): json.dumps({"claims": [{"cites": c, "text": t} for t, c in claims], "conflicts": [], "limits": [], "not_answered": list(open_)})
done = lambda text: G("completed", text, "stop")
MHP = "What relaxation of the minimum holding period applied to NBFC securitisation {}?"
SPV = "What liquidity support could non-banking financial companies get from the special purpose vehicle on {}?"


class Reranks(_Scorer):
    """Puts the text that the question is about first, as a good reranker would. The other scores mean nothing."""
    about = None

    def score(self, q, p):
        return 9.0 if p == self.about else super().score(q, p)


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1700] + f"\n     want {want!r}"[:900]))
    print("the real pipeline, up to the first question that needs a model")
    with tempfile.TemporaryDirectory() as d:
        p = P.Pipeline.load("final", RT.Simulated([]), trace_folder=pathlib.Path(d))
        r = p.ask("What holding period applied from 1 July to 30 September 2021?", reference_date=REF)
        check("it loads on index revision 4, refuses a range that it cannot read, and has loaded no model", (r["outcome"], p.session.scorer, p.parts.retriever.encoder._embedder, T.check(r["trace"])), ("unsupported_question", None, None, []))
        r = p.ask("What was the liquidity rule for NBFCs on 1 January 1950?", reference_date=REF)
        check("a day without any text: also no model", (r["outcome"], p.session.scorer, p.parts.retriever.encoder._embedder), ("insufficient_evidence", None, None))
        check("the artifacts are identified by their contents", (len(p.parts.artifacts), p.parts.artifacts["store_points"], all(len(v) == 64 for k, v in p.parts.artifacts.items() if k != "store_points")), (13, 4998, True))
        p.parts.retriever.dense.client.close()

    rig = Rig()
    calls, seen, folder = Counter(), [], pathlib.Path(tempfile.mkdtemp())
    encode = rig.encoder.encode_query

    def counted(text):
        calls["encoder"] += 1
        return encode(text)
    rig.encoder.encode_query = counted
    scorer = Reranks(rig.rcfg.max_length)
    rig.reranker = RR.Reranker(scorer, rig.rcfg)

    def rerank(s5):
        calls["reranker"] += 1
        return rig.reranker.rerank(s5, rig.data).result, []

    def make(name="final", runtime=None, **kw):
        cfg = PC.resolve(name)
        parts = P.Parts(data=rig.data, retriever=rig.retriever, graph=rig.graph, registry=rig.registry, annotate_config=rig.acfg, evidence_config=rig.ecfg, scope=rig.scope,
                        known=E3.registries(), qualified=E3.qualified(), names=RN.catalogue(), artifacts={"index": "search-index-4"})
        return P.Pipeline(cfg, P.configured(parts, cfg), runtime or RT.Simulated([]), kw.pop("rerank", rerank), trace_folder=folder, **kw)

    def ask(q, about, *generations, name="final", pipeline=None, **kw):
        calls.clear()
        rt = RT.Simulated(generations)
        p = pipeline or make(name, rt)
        rig.about(about)
        scorer.about = rig.data.text_of[about]
        r = p.ask(q, reference_date=REF, **kw)
        calls["generator"] = len(rt.requests)
        found = T.check(r["trace"])
        if found:
            print("     trace:", found[:4])
        seen.append((q, r, found))
        return r
    st = lambda r, s: next(x for x in r["trace"]["stages"] if x["stage"] == s)
    status = lambda r: {x["stage"]: x["status"] for x in r["trace"]["stages"]}
    used = lambda: (calls["encoder"], calls["reranker"], calls["generator"])
    docs = lambda r, seg=None: {c["document_id"] for x in st(r, "evidence_preparation").get("cards", []) if seg in (None, x["segment_id"].split("[")[0]) for c in x["citations"]}

    def cite(r, doc, words):
        for x in r["answer"]["extracts"]:
            if x["sources"][0]["document_id"] == doc:
                for s in x["text"].split(". "):
                    if words in s:
                        return s.strip().rstrip(".") + ".", x["sources"][0]["id"]

    print("a question about one day")
    q = MHP.format("on 15 September 2019")
    r = ask(q, "11422::docu-0", done(out()))
    sentence, cid = cite(r, 11422, "six months")
    check("without a statement the passages are quoted, as the source's words", (r["outcome"], r["code"], bool(st(r, "final_answer")["written"]["source"]), st(r, "final_answer")["written"]["model"]), ("insufficient_evidence", "scope_unsettled", True, []))
    r = ask(q, "11422::docu-0", done(out([(sentence, [cid])])))
    check("each stage ran, in order, each model once", (list(status(r).values()), used()), (["ran"] * 12, (1, 1, 1)))
    check("the outcome", (r["outcome"], r["configuration"], r["run_kind"], r["stopped_after"], r["skipped"]), ("partial", "final", "headline", None, None))
    w = st(r, "final_answer")["written"]
    check("the trace keeps the writers apart", ([x["text"] for x in w["model"]], bool(w["program"]), sentence in [x["text"] for x in w["program"] + w["source"]]), ([sentence], True, False))
    e = st(r, "eligibility")["segments"][0]
    check("eligibility: what was shown, what was left out and why", (e["segment_id"], e["eligible_entries"] > 3000, e["excluded_units"]["text_newer_than_date"] > 1000, "not_operative_draft" in e["excluded_units"]), ("as_of[0]", True, True, True))
    s = st(r, "retrieval")["searches"][e["search_key"]]
    check("candidates with both ranks and scores", {"text_hash", "entry_ids", "document_ids", "dense_rank", "dense_score", "bm25_rank", "bm25_score", "rrf_score", "fused_rank", "forced_reasons"} <= set(s["pool"][0]))
    check("the reranker's order and scores", len(st(r, "reranking")["ranking"][e["search_key"]]) == len(s["pool"]) and "score" in st(r, "reranking")["ranking"][e["search_key"]][0])
    check("raw output, request, hash, model and settings", (st(r, "generation")["raw_output"] == out([(sentence, [cid])]), st(r, "generation")["model"], st(r, "generation")["options"], bool(st(r, "generation")["request"]["messages"])), (True, C2.MODEL, C2.OPTIONS, True))
    check("where the date came from", (st(r, "period_resolution")["date_source"], st(r, "period_resolution")["endpoints"], len(st(r, "period_resolution")["precedence"]) >= 3), ("explicit_text", [["as_of", "2019-09-15", "2019-09-15"]], True))
    check("no expansion was made on its own, and what could be asked for is listed", (st(r, "evidence_preparation")["expansion_requests"], bool(st(r, "evidence_preparation")["expansion_opportunities"])), ([], True))
    check("identities: configuration, components, artifacts, models", ({"fingerprint", "run_kind"} <= set(r["trace"]["configuration"]), set(C2.VERSIONS) <= set(r["trace"]["components"]), r["trace"]["artifacts"], set(r["trace"]["models"])), (True, True, {"index": "search-index-4"}, {"embedding", "reranker", "generator"}))
    check("the trace is on disk", json.loads((folder / (r["trace_id"] + ".json")).read_text(encoding="utf-8"))["result"]["outcome"], "partial")
    ten = st(r, "generation")
    a, b = ask(q, "11422::docu-0", done(out([(sentence, [cid])]))), ask(q, "11422::docu-0", done(out([(sentence, [cid])])))
    check("the same question gives the same request and answer", (st(a, "generation")["request_sha256"] == st(b, "generation")["request_sha256"] == ten["request_sha256"], a["text"] == b["text"]), (True, True))

    differ = []
    for name in ("final", "date_filter", "assumed_dates", "unverified_closures"):
        p = make(name)
        for day in ("1997-01-01", "2002-03-31", "2002-04-01", "2008-01-24", "2009-10-01", "2015-06-30", "2020-07-01", "2025-11-28", "2026-07-31", "2026-09-12"):
            n = Counter()
            for u in rig.data.units:
                x = V.ENGINE.decide(rig.retriever.excluded.facts[u.unit_id], date.fromisoformat(day), p.config.eligibility)
                if not x.eligible:
                    n[x.reason.value] += 1
            if dict(n) != p._excluded(day):
                differ.append((name, day, {k: (n[k], p._excluded(day).get(k)) for k in set(n) | set(p._excluded(day)) if n[k] != p._excluded(day).get(k)}))
    check("the counted reasons are those of the eligibility engine, on 10 days under 4 settings", differ, [])

    print("the rule of today, and other days")
    r = ask("What is the current liquidity coverage ratio requirement for NBFCs?", "12957::clau-1" if "12957::clau-1" in rig.hash else next(i for i in rig.hash if i.startswith("12957::")), done(out()))
    live = {e.document_id for e in rig.data.entries if e.corpus.value == "live"}
    check("today: only live texts are supplied", (st(r, "period_resolution")["date_source"], bool(docs(r)), docs(r) <= live), ("default_snapshot", True, True))
    r = ask(MHP.format("on 1 January 2023"), "11422::docu-0", done(out()))
    check("a relaxation that had ended is not evidence, and its end is told", (11422 in docs(r), "30 June 2020" in r["text"]), (False, True))
    r = ask(MHP.format("in 2021"), "11422::docu-0", done(out()))
    check("a year is split where the texts change, and never made one day", (len(st(r, "eligibility")["segments"]) > 1, st(r, "period_resolution")["endpoints"], r["kind"] != "technical" or r["outcome"] == "no_usable_statement"), (True, [["as_of", "2021-01-01", "2021-12-31"]], True))
    r = ask("What relaxation of the minimum holding period applied to NBFC securitisation?".replace("applied", "applies"), "11422::docu-0", done(out()), ui_date=date(2019, 9, 15))
    check("the date of the interface is used and named", (st(r, "period_resolution")["date_source"], 11422 in docs(r)), ("ui", True))

    print("a comparison")
    r = ask("How did the liquidity support of the special purpose vehicle for NBFCs differ between 1 March 2009 and 1 June 2012?", "4845::docu-0", done(out()))
    segs = {x["segment_id"].split("[")[0] for x in st(r, "evidence_preparation")["cards"]}
    check("both sides have their own evidence", (segs, 4845 in docs(r, "compare_from")), ({"compare_from", "compare_to"}, True))
    check("the open validity of the later side is told with its days", "31 March 2010" in r["text"] and "not established" in r["text"])

    print("a circular that is limited in time and whose end is not settled")
    r = ask(SPV.format("1 November 2009"), "4845::docu-0", done(out()))
    x = [t for t in st(r, "evidence_preparation")["time_limits"] if t["row_id"] == "4845::docu-0"]
    check("it is evidence, and the trace has its state", (4845 in docs(r), [t["state"] for t in x]), (True, ["validity_unresolved"]))
    a = cite(r, 4845, "SPV")
    r = ask(SPV.format("1 November 2009"), "4845::docu-0", done(out([(a[0], [a[1]])])))
    check("a statement from it carries the condition and is no plain answer", (r["outcome"], any(f["check"] == "temporary_validity" for d in st(r, "claim_checking")["decisions"] for f in d["findings"])), ("partial", True))

    print("which circular replaced another")
    r = ask("Which circular replaced RBI/2022-23/111?", "11422::docu-0", done(out()))
    check("no search, no reranker, but the model is asked: the relationship record is evidence", (used(), st(r, "sufficiency_and_skipping")["skipped"], status(r)["reranking"], bool(st(r, "annotation")["relationships"])), ((0, 0, 1), None, "skipped", True))
    check("the document named in the question was found", st(r, "query_understanding")["references"][0]["document_ids"], [12382])
    r = ask("What does RBI/2022-23/111 say about cooling-off periods on 1 January 2023?", "12382::docu-0" if "12382::docu-0" in rig.hash else next(i for i in rig.hash if i.startswith("12382::")), done(out()))
    check("a circular named by its reference is in the evidence", 12382 in docs(r))
    r = ask("What does RBI/2022-23/111 say about lending apps on 1 January 2026?", "11422::docu-0", done(out()))
    check("the time between the two withdrawals and the collection: told as a gap", (st(r, "eligibility")["segments"][0]["status"], r["outcome"] in ("insufficient_evidence", "partial", "no_usable_statement")), ("snapshot_gap", True))

    print("drafts and defects")
    r = ask("What was the minimum net owned fund of Rs 200 lakh for deposit taking NBFCs on 1 January 2008?", next(i for i in rig.hash if i.startswith("4243::")), done(out()))
    check("a draft is told and never supplied as a rule", (3543 in docs(r), "Drafts, not rules:" in r["text"]), (False, True))
    r = ask("What does paragraph 23 of RBI/2014-15/567 provide on 1 July 2016?".replace("RBI/2014-15/567", rig.data.documents[9773]["rbi_ref"]), next(i for i in rig.hash if i.startswith("9773::")), done(out()))
    check("a known defect of a source is told", (9773 in docs(r), bool(st(r, "annotation")["source_quality_warnings"]), bool(r["answer"]["disputed_sources"])), (True, True, True))

    print("early ends")
    for q, about, outcome, why, last, models in (
            ("What was the liquidity rule for NBFCs?", "11422::docu-0", "unsupported_question", "clarification_required", "clarification", (0, 0, 0)),
            ("What holding period applied from 1 July to 30 September 2021?", "11422::docu-0", "unsupported_question", "clarification_required", "clarification", (0, 0, 0)),
            ("What was the rule on 31 February 2021?", "11422::docu-0", "unsupported_question", "clarification_required", "clarification", (0, 0, 0)),
            ("   ", "11422::docu-0", "unsupported_question", "clarification_required", "clarification", (0, 0, 0)),
            ("What is the liquidity rule for NBFCs on 1 January 2027?", "11422::docu-0", "unsupported_question", "period_not_covered", "retrieval", (0, 0, 0)),
            ("How has the holding period for NBFCs evolved?", "11422::docu-0", "unsupported_question", "no_date_given", "retrieval", (0, 0, 0)),
            ("What was the liquidity rule for NBFCs on 1 January 1950?", "11422::docu-0", "insufficient_evidence", "no_admissible_evidence", "sufficiency_and_skipping", (0, 0, 0))):
        r = ask(q, about)
        s = status(r)
        after = [s[x] for x in T.STAGES[T.STAGES.index(last) + 1:] if x not in ("claim_checking", "final_answer")]
        check(f"{q!r}: ends at {last}, and no later model is used", (r["outcome"], r["skipped"]["code"], r["skipped"]["counts_in_the_denominators"], used(), set(after) <= {"skipped"}, s["final_answer"]), (outcome, why, True, models, True, "ran"))

    print("a partly answered question and an empty one")
    r = ask(MHP.format("on 15 September 2019"), "11422::docu-0", done(out([(sentence.replace("six months", "nine months"), [cid])])))
    check("no usable statement: no finding about the circulars, quotations stay", (r["outcome"], r["says_something_about_the_circulars"], bool(r["answer"]["extracts"]), "nine months" in r["text"], [d["shown"] for d in st(r, "claim_checking")["decisions"]]), ("no_usable_statement", False, True, False, [False]))

    print("technical failures")
    good = out([(sentence, [cid])])
    for name, g, outcome in (("cut at the length limit", G("completed", good[:40], "length"), "invalid_model_output"), ("no JSON", done("I think"), "invalid_model_output"), ("the runtime failed", G("failed", code="runtime_failure", detail="HTTP 500"), "runtime_failure"),
                             ("the runtime raised", OSError("gone"), "runtime_failure"), ("a safety stop", G("safety_stop", good, None, "safety_interruption", "watchdog tripped", "watchdog tripped"), "safety_interruption")):
        rt = RT.Simulated([g])
        p = make("final", rt)
        r = ask(MHP.format("on 15 September 2019"), "11422::docu-0", pipeline=p)
        check(f"{name}: told as that, never as missing evidence, and asked once", (r["outcome"], r["kind"], r["says_something_about_the_circulars"], len(rt.requests), r["skipped"]), (outcome, "technical", False, 1, None))
    n = calls["encoder"]
    r = ask(MHP.format("on 15 September 2019"), "11422::docu-0", pipeline=p)
    check("after a safety stop nothing runs, and the trace says why", (r["outcome"], r["code"], calls["encoder"], set(status(r).values()), len(rt.requests)), ("safety_interruption", "component_stopped", 0, {"skipped", "ran"}, 1))

    def boom(*a, **k):
        raise RuntimeError(f"locked: {pathlib.Path.home()}")
    p = make("final", rerank=boom)
    r = ask(MHP.format("on 15 September 2019"), "11422::docu-0", pipeline=p)
    check("a failed reranker is no reason to go on without it", (r["outcome"], r["code"], status(r)["reranking"], status(r)["annotation"], used()[2], str(pathlib.Path.home()) in json.dumps(r["trace"])), ("runtime_failure", "failed_in_reranking", "failed", "not_reached", 0, False))
    keep = rig.retriever.dense
    rig.retriever.dense = type("X", (), {"ranked": boom})()
    r = ask(MHP.format("on 15 September 2019"), "11422::docu-0")
    rig.retriever.dense = keep
    check("a failed search is no search without the dense part", (r["outcome"], r["code"], calls["reranker"], status(r)["retrieval"]), ("runtime_failure", "failed_in_retrieval", 0, "failed"))

    print("the configurations")
    q = MHP.format("on 15 September 2019")
    r2, r3, r4 = (ask(q, "11422::docu-0", name=n) for n in ("date_filter", "graph_closure", "reranked"))
    check("rows 2 to 4 search at the snapshot, whatever the question says", [(st(x, "period_resolution")["date_source"], docs(x) <= live, x["outcome"], x["stopped_after"]) for x in (r2, r3, r4)], [("default_snapshot", True, None, "evidence_preparation")] * 3)
    check("only row 4 uses the reranker", [status(x)["reranking"] for x in (r2, r3, r4)], ["skipped", "skipped", "ran"])
    check("a comparison is searched at the snapshot there too, and is not refused", ask("What changed between July to September 2021 and May 2023?", "11422::docu-0", name="graph_closure")["stopped_after"], "evidence_preparation")
    r5 = ask(q, "11422::docu-0", name="question_dates")
    check("row 5 reads the date and stops at the evidence", (11422 in docs(r5), r5["stopped_after"], status(r5)["generation"], calls["generator"], bool(r5["evidence_bundle"]["cards"])), (True, "evidence_preparation", "skipped", 0, True))
    r = ask("What relaxation applied then?", "11422::docu-0", name="given_date", given_date=date(2019, 9, 15))
    check("the diagnostic row takes the date from the caller and says so", (r["run_kind"], r["headline"], st(r, "period_resolution")["given_by_the_caller"], 11422 in docs(r)), ("diagnostic", False, ["2019-09-15"], True))
    r = ask("What changed?", "4845::docu-0", name="given_date", given_date=(date(2009, 3, 1), date(2012, 6, 1)))
    check("... or two dates", [x[0] for x in st(r, "period_resolution")["endpoints"]], ["compare_from", "compare_to"])
    r = ask("What does paragraph 23 of {} provide on 1 July 2016?".format(rig.data.documents[9773]["rbi_ref"]), next(i for i in rig.hash if i.startswith("9773::")), done(out()), name="without_registry")
    check("without the register no defect is told, and the result is diagnostic", (r["run_kind"], r["answer"]["disputed_sources"], st(r, "annotation")["registry"]["enabled"]), ("diagnostic", [], False))
    for n, kind in (("assumed_dates", "labelled_assumption"), ("unverified_closures", "sensitivity")):
        r = ask(q, "11422::docu-0", done(out()), name=n)
        check(f"{n}: another label, another eligibility, and no headline", (r["run_kind"], r["headline"], st(r, "retrieval")["settings"]["eligibility"] == PC.resolve(n).eligibility.value), (kind, False, True))

    def refused(f, kind=PC.ConfigurationError):
        try:
            f()
            return False
        except kind:
            return True
    p5, pg = make("question_dates"), make("given_date")
    check("an argument that a configuration does not use is refused, not ignored", [refused(lambda: p5.ask(q, reference_date=REF, given_date=REF)), refused(lambda: pg.ask(q, reference_date=REF)), refused(lambda: make("graph_closure").ask(q, reference_date=REF, ui_date=REF)), refused(lambda: p5.ask(q, reference_date=None))], [True] * 4)
    check("parts of another eligibility are refused", refused(lambda: P.Pipeline(PC.resolve("date_filter"), P.Parts(**{**vars(make("final").parts)}), RT.Simulated([]), rerank)))
    check("a pipeline without the reranker that its configuration names is refused", refused(lambda: P.Pipeline(PC.resolve("final"), make("final").parts, RT.Simulated([]), None)))
    check("loading by a wrong or unavailable name is refused", [refused(lambda: P.Pipeline.load("finale", RT.Simulated([]))), refused(lambda: P.Pipeline.load("vanilla", RT.Simulated([])), PC.ConfigurationUnavailable)], [True, True])

    print("evidence that a caller asks for")
    q = MHP.format("on 15 September 2019")
    r = ask(q, "11422::docu-0", done(out()))
    o = st(r, "evidence_preparation")["expansion_opportunities"][0]
    h = [x["text_hash"] for x in o["pool_remainder"]][:2]
    r = ask(q, "11422::docu-0", done(out()), expansion=[{"segment_id": o["segment_id"], "text_hashes": h, "reason": "test"}])
    check("it is added under its own name and recorded with its reason", ([x["reason"] for x in st(r, "evidence_preparation")["expansion_requests"]], sorted(c["text_hash"] for c in st(r, "evidence_preparation")["cards"] if c["band"] == "requested_expansion") == sorted(h)), (["test"], True))
    r = ask(q, "11422::docu-0", expansion=[{"segment_id": o["segment_id"], "text_hashes": [x["text_hash"] for x in o["pool_remainder"]][:9], "reason": "test"}])
    check("more than is allowed is refused before the model", (r["outcome"], r["code"], used()[2]), ("runtime_failure", "failed_in_evidence_preparation", 0))

    print("the traces")
    check("every trace agrees with itself", [(q, f) for q, r, f in seen if f or r["trace_problems"]], [])
    check("each question has its own trace, and all are saved", (len({r["trace_id"] for _, r, _ in seen}) == len(seen), {r["trace_id"] for _, r, _ in seen} <= {p.stem for p in folder.iterdir()}), (True, True))
    p = make("final", RT.Simulated([done(out())]))
    p.trace_folder = folder / "a-file"
    (folder / "a-file").write_text("x")
    r = ask(MHP.format("on 15 September 2019"), "11422::docu-0", pipeline=p)
    check("a trace that cannot be saved is told and does not cost the answer", (r["outcome"], bool(r["answer"]["extracts"]), r["trace_saved"]["saved"]), ("insufficient_evidence", True, False))
    check("the settings in use are the approved ones", make("final").parts.retriever.config.fingerprint, ST.load().fingerprint)
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
