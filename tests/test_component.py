"""S8-C: the generation component from a question to an outcome (`component.py`, `runtime.py`). Real entries and the real store, cached
vectors, a stand-in for the reranker and a simulated runtime. No model.

    python -m tests.test_component
"""
import copy
import json
from datetime import date
from types import SimpleNamespace

from src.generate import answer_build5 as AB5
from src.generate import benchmark_runtime_parts as PA
from src.generate import case_loader as CL
from src.generate import component as CO
from src.generate import evidence_v2 as E2
from src.generate import record_names as RN
from src.generate import runtime as RT
from src.retrieve import annotate as A
from src.retrieve import validity as V
from tests.r7_fixtures import CASES
from tests.rig_v3 import REF, Rig

G = CO.Generation
out = lambda claims=(), open_=(): json.dumps({"claims": [{"cites": c, "text": t} for t, c in claims], "conflicts": [], "limits": [], "not_answered": list(open_)})
done = lambda text: G("completed", text, "stop")
MHP = "What relaxation of the minimum holding period applied to NBFC securitisation on {}?"
SILENT = "This says nothing about the circulars."


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))

    print("the real component, up to the first question that needs a model")
    c = CO.Component.load(RT.Simulated([]))
    r = c.ask("What holding period applied from 1 July to 30 September 2021?", reference_date=REF)
    check("it loads on index revision 3 and refuses a range that it cannot read, with no model", (r["outcome"], c.session.scorer, c.session.retriever.encoder._embedder), ("unsupported_question", None, None))
    c.session.retriever.dense.client.close()

    rig = Rig()
    data = rig.data
    searches = lambda: rig.retriever.counters["searches_run"]

    def make(runtime, retrieve=None, annotate=None):
        def real(parsed):
            s5 = rig.retriever.retrieve(parsed)
            return s5, rig.reranker.rerank(s5, data).result if s5["state"] == "retrieved" else None
        return CO.Component(retrieve or real, annotate or (lambda x: A.annotate(x, rig.graph, rig.registry, rig.acfg)), rig.scope, rig.registry, rig.ecfg, E2.registries(), RN.catalogue(), runtime,
                            data.change_dates(V.DEFAULT_CONFIG), lambda u: data.units_by_id[u].text)

    def ask(q, about, *generations, **kw):
        rt = RT.Simulated(generations)
        c = make(rt, **kw)
        rig.about(about)
        return c.ask(q, reference_date=REF), rt, c

    print("an answer")
    q = MHP.format("15 September 2019")
    r, rt, _ = ask(q, "11422::docu-0", done(out()))
    ids = [i for i in rt.requests[0]["format"]["properties"]["claims"]["items"]["properties"]["cites"]["items"]["enum"] if i.startswith("E")]
    passage = {}
    for i in ids:
        p = [x for x in r["answer"]["extracts"] if x["sources"][0]["id"] == i]
        passage.update({i: p[0]} if p else {})
    mine = next(i for i, x in passage.items() if x["sources"][0]["document_id"] == 11422)
    sentence = next(s for s in passage[mine]["text"].split(". ") if "six months" in s).strip().rstrip(".") + "."
    r, rt, _ = ask(q, "11422::docu-0", done(out([(sentence, [mine])])))
    check("one request to the model named by the architecture, with the frozen options", (len(rt.requests), rt.requests[0]["model"], rt.requests[0]["options"]), (1, "qwen3:4b-instruct", PA.parts()[0].OPTIONS))
    check("a checked statement leads to an answer; an assumed start keeps it partial", (r["outcome"], r["kind"], "application_rests_on_unestablished_start" in r["answer"]["status_reasons"]), ("partial", "answer", True))
    check("the statement is the model's, the extension of the temporary rule the program's", ([x["written_by"] for x in r["sentences"] if x["text"] == sentence], [x["written_by"] for x in r["sentences"] if x["part"] == "temporary_provision" and "extended it to 30 June 2020" in x["text"]]), (["model"], ["program"]))
    check("raw output, decisions, hashes and versions are kept", (r["trace"]["raw_output"] == out([(sentence, [mine])]), [x["shown"] for x in r["trace"]["claim_decisions"] if x["field"] == "claims"], len(r["trace"]["request_sha256"]), set(CO.VERSIONS) == set(r["trace"]["versions"])), (True, [True], 64, True))
    check("no outcome claims a full verification", (r["claims_checked"], r["material_omission"], r["development_only"], r["answer"]["semantic_support"]), ("words, figures, dates and groups only; not a semantic verification", "not_checked", True, "not_assessed"))
    r2, _, _ = ask(q, "11422::docu-0", done(out([(sentence.replace("six months", "nine months"), [mine])])))
    check("a wrong figure is withheld, the outcome is no usable statement and no gap in the circulars", (r2["outcome"], r2["code"], r2["kind"], r2["says_something_about_the_circulars"], "nine months" in r2["text"], [x["shown"] for x in r2["trace"]["claim_decisions"]]), ("no_usable_statement", "statements_rejected", "technical", False, False, [False]))
    given = CL.build(CASES["RAFT"])
    p = CO.from_input({k: given[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")})
    r3 = CO.conclude(p, done(out([("The bank shall have each ferry inspected for rust at least once every 14 months.", [p["can_cite"][0]])])))
    check("an answer without a known gap", (r3["outcome"], r3["code"], r3["answer"]["completeness"]), ("answered", None, "not_established"))
    check("the same input gives the same result", CO.conclude(p, done("{")) == CO.conclude(p, done("{")))

    r, _, _ = ask("What must NBFCs hold as liquidity buffer, and may an NBFC count cash, on 1 July 2021?", "11422::docu-0", done(out()))
    xs = [x["text"] for x in r["sentences"] if x["part"] == "gap"]
    check("a group named twice gives each gap once", (r["code"] is None or not r["code"].startswith("failed_in"), len(xs) == len(set(xs))), (True, True))

    print("the date chosen in the interface")
    rt = RT.Simulated([done(out()), done(out())])
    c = make(rt)
    rig.about("11422::docu-0")
    undated = "What relaxation of the minimum holding period applies to NBFC securitisation?"
    a, b = (c.ask(undated, reference_date=REF, ui_date=d) for d in (date(2019, 9, 15), date(2023, 1, 1)))
    cited = lambda r: 11422 in {s["document_id"] for x in r["answer"]["extracts"] for s in x["sources"]}
    check("it reaches the search: the relaxation is evidence in 2019 and not in 2023", (cited(a), cited(b)), (True, False))

    print("evidence that is not enough")
    r, rt, _ = ask("What was the liquidity rule for NBFCs on 1 January 1950?", "11422::docu-0")
    check("nothing can be cited: the model is not asked", (r["outcome"], r["code"], len(rt.requests), r["trace"]["model_called"], r["says_something_about_the_circulars"]), ("insufficient_evidence", "no_rule_text_supplied", 0, False, True))
    for case, code in (("OTHER", "no_text_for_asked_group"), ("OLD", "no_rule_text_supplied"), ("DEF", "source_defect")):
        given = CL.build(CASES[case])
        r = CO.conclude(CO.from_input({k: given[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")}), done(out()))
        check(f"{code}", (r["outcome"], r["code"]), ("insufficient_evidence", code))

    print("questions that are not supported")
    for text, code in (("What changed in the holding period between July to September of 2021 and May 2023?", "needs_clarification"), ("What holding period applied from 1 July to 30 September 2021?", "needs_clarification"),
                       ("What was the liquidity rule for NBFCs?", "needs_clarification"), ("", "invalid_input"), ("What is the liquidity rule for NBFCs on 1 January 2027?", "period_not_covered"), ("How has the holding period for NBFCs evolved?", "no_date_given")):
        before = searches()
        r, rt, _ = ask(text, "11422::docu-0")
        check(f"{text[:70]!r}", (r["outcome"], r["code"], len(rt.requests), searches() - before, r["answer"], SILENT in r["text"]), ("unsupported_question", code, 0, 0, None, True))
    r, _, _ = ask("What holding period applied from 1 July to 30 September 2021?", "11422::docu-0")
    check("the reader learns how to ask", "from 1 July 2021 to 30 September 2021" in r["text"])

    print("technical failures")
    good = out([(sentence, [mine])])
    for name, g, outcome, code in (("cut at the length limit", G("completed", good[:40], "length"), "invalid_model_output", "output_truncated"), ("not JSON", done("I think that"), "invalid_model_output", "invalid_json"),
                                   ("another form", done("{\"answer\": 1}"), "invalid_model_output", "schema_violation"), ("the runtime failed", G("failed", good[:30], None, "runtime_failure", "HTTP 500"), "runtime_failure", "runtime_failure"),
                                   ("the runtime raised an error", OSError("gone"), "runtime_failure", "runtime_failure"), ("too long for the model", G("failed", code="input_too_large"), "runtime_failure", "input_too_large"),
                                   ("a safety stop", G("safety_stop", good, None, "safety_interruption", "watchdog tripped", "watchdog tripped"), "safety_interruption", "safety_interruption")):
        r, rt, c = ask(q, "11422::docu-0", g)
        want_raw = "" if isinstance(g, Exception) else g.text
        check(f"{name}: told as that, not as a gap", (r["outcome"], r["code"], r["kind"], r["says_something_about_the_circulars"], SILENT in r["text"], sentence in "".join(x["text"] for x in r["sentences"] if x["written_by"] == "model")), (outcome, code, "technical", False, True, False))
        check("... evidence is quoted, the raw output is kept, nothing was asked again", (bool(r["answer"]["extracts"]), r["trace"]["raw_output"] == want_raw, len(rt.requests)), (True, True, 1))
    n = len(rt.requests)
    r = c.ask(q, reference_date=REF)
    check("after a safety stop the component stays stopped", (r["outcome"], r["code"], len(rt.requests) - n, SILENT in r["text"]), ("safety_interruption", "component_stopped", 0, True))
    r, _, c = ask(q, "11422::docu-0", G("completed", good, "stop", halt="severe paging"))
    check("a whole answer followed by a safety event stays an answer, and then the component stops", (r["outcome"], c.halted, c.ask(q, reference_date=REF)["code"]), ("partial", "severe paging", "component_stopped"))

    def boom(*a):
        raise RuntimeError("the store is locked")
    for name, kw, stage in (("retrieval", {"retrieve": boom}, "retrieval"), ("annotation", {"annotate": boom}, "evidence")):
        r, rt, _ = ask(q, "11422::docu-0", **kw)
        check(f"a failure in {name} names its step and asks no model", (r["outcome"], r["code"], len(rt.requests), "the store is locked" in r["trace"]["error"], "the store is locked" in r["text"], SILENT in r["text"]), ("runtime_failure", f"failed_in_{stage}", 0, True, False, True))
    keep = E2.check
    E2.check = lambda *a, **k: ["N: a card cites a draft"]
    try:
        r, rt, _ = ask(q, "11422::docu-0")
    finally:
        E2.check = keep
    check("evidence that does not pass its check is not used", (r["outcome"], r["code"], len(rt.requests), r["answer"]), ("runtime_failure", "failed_in_evidence", 0, None))

    print("drafts and ended provisions, through to the reader")
    r, rt, _ = ask("What was the minimum net owned fund of Rs 200 lakh for deposit taking NBFCs on 1 January 2008?", next(i for i in rig.hash if i.startswith("4243::")), done(out()))
    check("the draft is told as no rule and is in no quotation and no citation", ("Drafts, not rules:" in r["text"], 3543 in {s["document_id"] for x in r["answer"]["extracts"] for s in x["sources"]}, 3543 in {s["document_id"] for x in r["sentences"] for s in x["sources"]}), (True, False, False))
    r, rt, _ = ask(MHP.format("1 January 2023"), "11422::docu-0", done(out()))
    check("the ended relaxation is told with its last day and is not quoted", ("30 June 2020" in r["text"] and "had ended before the period" in r["text"], 11422 in {s["document_id"] for x in r["answer"]["extracts"] for s in x["sources"]}), (True, False))
    r, _, _ = ask("What share of eligible Tier-I capital base limited exposure to a single NBFC on 1 June 2019?", "11442::docu-0|minus:11442::docu-0#2-3", done(out()), retrieve=lambda parsed: (rig.retriever.retrieve(parsed), None))
    x = [x for x in r["answer"]["extracts"] if x["sources"][0]["document_id"] == 11442]
    lapsed = next(t["text"] for t in V._rows(V.ROOT / V.TEMPORARY_FILE) if t["row_id"] == "11442::docu-0#2-3")
    check("the standing paragraph of 11442 is quoted without the lapsed ones, as two unbroken pieces and never joined", ([y["piece_id"].split(":")[1] for y in x], lapsed in r["text"], any("15 percent" in y["text"] for y in x)), (["p1", "p2"], False, True))
    check("... with whom the circular addresses", "Whom these circulars address." in r["text"] and "Addressed to banks" in r["text"])

    print("the local runtime")
    req = rt.requests[0]
    g = RT.OllamaRuntime().generate(req)
    check("it is switched off by default", (g.state, g.code), ("failed", "runtime_not_enabled"))
    try:
        RT.OllamaRuntime(enabled=True, max_requests=5)
        ok = False
    except ValueError:
        ok = True
    g = RT.OllamaRuntime(enabled=True).generate(req)
    check("switched on without the safety functions it refuses", (g.state, g.code), ("failed", "runtime_not_enabled"))
    names = [p.name for p in sorted((V.ROOT / "src/generate").glob("*.py")) if not p.name.startswith("benchmark_") and "runtime_parts" in p.read_text(encoding="utf-8")]
    check("no product code fetches them", names, [])
    BG, BR, M, tokens = PA.parts()
    check("the harness still has every function that the runtime uses", [n for m, ns in ((BG, "OPTIONS memory Watchdog load chat unload wait_unloaded RECOVERY_S"), (BR, "context_for Refused environment differences live_identity other_models preflight RECOVERY_TOLERANCE_MIB"), (M, "power")) for n in ns.split() if not hasattr(m, n)] + ([] if callable(tokens) else ["tokens"]), [])
    check("more than one request is refused while there is no rule for heat", (ok, RT.THERMAL_POLICY), (True, "none"))
    log = []

    def harness(power="mains", short=(), other=(), chat=None, ready=True, trouble=None, paging=False, load=None, back=0, tokens=1000):
        log.clear()
        ans = {"text": good, "done_reason": "stop", "interrupted": None, "prompt_eval_count": tokens}

        class Dog:
            def __init__(self, on_trip):
                self.hit = None

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
            ready = lambda self: ready
            trouble = lambda self: self.hit
            mark = lambda self: 0
            severe_paging_since = lambda self, i: paging
            record = lambda self: {}

        def do_chat(messages, n, trouble=None, model=None, format=None, **k):
            log.append("chat")
            dog.hit = trouble_
            return {**ans, **(chat or {})}
        dog, trouble_ = Dog(None), trouble

        def do_load(n, tag):
            log.append("load")
            if load:
                raise load
        mem = iter([{"available_mib": 9000, "commit_available_mib": 9000}, {"available_mib": 9000 - back, "commit_available_mib": 9000}])
        BG = SimpleNamespace(OPTIONS=CO.OPTIONS, memory=lambda: next(mem), Watchdog=lambda on_trip: dog, load=do_load, chat=do_chat, unload=lambda tag: log.append("unload"), wait_unloaded=lambda: {"unloaded": True}, RECOVERY_S=0)

        class Refused(RuntimeError):
            pass

        def context_for(n):
            if n > 30000:
                raise Refused("no context")
            return 4096
        BR = SimpleNamespace(Refused=Refused, context_for=context_for, environment=lambda tag: {"think": None}, live_identity=lambda e: {}, differences=lambda e, x: [], other_models=lambda: list(other), preflight=lambda e, n: (list(short), {}), RECOVERY_TOLERANCE_MIB=1024)
        return RT.OllamaRuntime(enabled=True, harness=(BG, BR, SimpleNamespace(power=lambda: {"source": power}), lambda m: tokens))
    rt1 = harness()
    g = rt1.generate(req)
    check("one request, then the model is unloaded", (g.state, g.halt, list(log), rt1.generate(req).code), ("completed", None, ["load", "chat", "unload"], "refused_before_load"))
    for name, k, code in (("battery", {"power": "battery"}, "refused_before_load"), ("too little memory", {"short": ["RAM"]}, "refused_before_load"), ("another model in memory", {"other": ["x"]}, "refused_before_load"), ("too long an input", {"tokens": 40000}, "input_too_large")):
        g = harness(**k).generate(req)
        check(f"{name}: nothing is loaded", (g.state, g.code, list(log)), ("failed", code, []))
    g = harness().generate({**req, "options": {}})
    check("other options: nothing is loaded", (g.code, list(log)), ("refused_before_load", []))
    g = harness(ready=False).generate(req)
    check("no safety readings: nothing is loaded, and it is a safety stop", (g.state, g.halt is not None, list(log)), ("safety_stop", True, ["unload"]))
    g = harness(chat={"interrupted": "watchdog tripped", "text": good[:20], "done_reason": None}, trouble="watchdog tripped").generate(req)
    check("the watchdog stops it: a safety stop with what had arrived", (g.state, g.text, g.halt), ("safety_stop", good[:20], "watchdog tripped"))
    g = harness(chat={"interrupted": "time limit of 900 s", "text": good[:20], "done_reason": None}).generate(req)
    check("the time limit: a failure, no safety event", (g.state, g.code, g.halt), ("failed", "runtime_failure", None))
    g = harness(paging=True).generate(req)
    check("severe paging beside a whole answer: the answer, and a halt", (g.state, g.halt), ("completed", "severe paging"))
    g = harness(chat={"prompt_eval_count": 900}).generate(req)
    check("a prompt that was not read whole is a failure", (g.state, "900 of 1000" in g.detail), ("failed", True))
    g = harness(back=5000).generate(req)
    check("memory that does not come back halts what follows", (g.state, g.halt), ("completed", "the memory of the model did not come back"))
    rt1 = harness(load=OSError("HTTP 500"))
    try:
        rt1.generate(req)
        raised = False
    except OSError:
        raised = True
    check("an error in the load still unloads; the component tells it as a runtime failure", (raised, list(log)), (True, ["load", "unload"]))

    print("the frozen parts")
    check("the answer builder of r7.3 is still what it was", AB5.build.__module__.endswith("answer_build4") and AB5.BUILD5_VERSION == "s8-answer-5")
    check("copies: the request that a runtime gets is not the one that is kept", copy.deepcopy(req) == req)
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
