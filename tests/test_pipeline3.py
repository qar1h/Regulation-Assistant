"""The guarded pipeline (`src/pipeline3.py`, `src/generate/runtime_guarded.py`), offline: real entries and the real store of index 4, stand-ins for
all three models, invented temperatures, an invented Ollama. It shows that stopping, privacy and the marks on evidence work. No model runs.

    python -m tests.test_pipeline3
"""
import dataclasses
import json
import pathlib
import random
import tempfile
import time
from datetime import date
from types import SimpleNamespace

from src import operations as O
from src import pipeline as P1
from src import pipeline3 as P
from src import pipeline_config as PC
from src import thermal as H
from src import thermal2 as H2
from src import trace2 as T
from src.generate import component4 as C2
from src.generate.benchmark_smoke2 import cool_down
from src.generate import evidence_v5 as E3
from src.generate import record_names as RN
from src.generate import runtime as RT
from src.generate import runtime_guarded as RG
from src.retrieve import rerank as RR
from tests.rig_v6 import REF, Rig
from tests.test_pipeline import MHP, SPV, Reranks, done, out
from tests.test_thermal import Fake

G = C2.Generation
NAME = "Zyxwina Quellmark"


class Ollama:
    """The harness functions that the runtime uses, with an invented model in the place of the real one."""

    def __init__(self, during=lambda: None, text=out(), unloads=True, whole=False):
        self.during, self.text, self.unloads, self.whole, self.log = during, text, unloads, whole, []
        me = self

        class Watchdog:
            def __init__(self, period=0.25, on_trip=None):
                self.on_trip = on_trip

            def __enter__(self):
                me.log.append("watch")
                return self

            def __exit__(self, *a):
                me.log.append("end of watch")

            trouble = lambda self: None
            ready = lambda self, timeout=30: True
            mark = lambda self: 0
            severe_paging_since = lambda self, i: False
            record = lambda self: {"lowest": {}}

        def chat(messages, n, trouble, model, format, **k):
            self.log.append("chat")
            self.during()
            t, why = time.monotonic(), None
            while not self.whole and why is None and time.monotonic() - t < 1:
                why = trouble()
                time.sleep(.01)
            return {"text": self.text, "interrupted": why, "prompt_eval_count": 7, "done_reason": None if why else "stop"}
        self.BG = SimpleNamespace(OPTIONS=C2.OPTIONS, RECOVERY_S=0, Watchdog=Watchdog, chat=chat, memory=lambda: {"available_mib": 1, "commit_available_mib": 1}, load=lambda n, tag=None: self.log.append("load"),
                                  unload=lambda tag=None: self.log.append("unload"), wait_unloaded=lambda timeout=60: {"unloaded": self.unloads, "seconds": 0})
        self.BR = SimpleNamespace(Refused=type("Refused", (Exception,), {}), RECOVERY_TOLERANCE_MIB=500, context_for=lambda n: 4096, environment=lambda tag: {"think": None}, live_identity=lambda e: {}, differences=lambda a, b: [], other_models=lambda: [],
                                  preflight=lambda e, n: ([],))
        self.harness = (self.BG, self.BR, SimpleNamespace(power=lambda: {"source": "mains"}), lambda messages: 7)


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))
    rig = Rig()
    scorer = Reranks(rig.rcfg.max_length)
    tmp = pathlib.Path(tempfile.mkdtemp())
    policy = O.thermal_policy()
    fast = dataclasses.replace(policy, status="proposed", approval=None, sensors={"zone": dataclasses.replace(policy.sensors["zone"], sustained=((85, .3),), silence_s=.5)}, start_watch_s=.05, start_wait_s=.3, first_reading_s=.5, release_s=.1, cancel_s={"generator": 5, "in_process": 5})
    ticks, reasons = iter(range(10 ** 9)), {}
    parts = P.Parts(data=rig.data, retriever=rig.retriever, graph=rig.graph, registry=rig.registry, annotate_config=rig.acfg, evidence_config=rig.ecfg, scope=rig.scope, known=E3.registries(), qualified=E3.qualified(), names=RN.catalogue(),
                    artifacts={"index": "search-index-4"})

    def guard(v, stop=None):
        return H2.Guard(fast, [Fake("zone", lambda: v[0] + next(ticks) % 2 / 10)], stop_file=stop or tmp / f"STOP-{next(ticks)}.json", period=.005, on_hang=lambda: print("FAIL the process would have been ended"))

    def make(runtime=None, name="final", rule=None, g=None, score=scorer, folder=None):
        cfg = PC.resolve(name)
        plain = lambda s5: (RR.Reranker(score, rig.rcfg).rerank(s5, rig.data).result, [])
        rr = plain if g is None else lambda s5: P.guarded_rerank(g, lambda: score, rig.rcfg, s5, rig.data)
        return P.Pipeline(cfg, P.configured(parts, cfg), runtime or RT.Simulated([done(out())]), rr if cfg.reranker else None, rule=rule or O.trace_rule(), guard=g, trace_folder=folder or tmp / "t")

    def ask(p, q, about="11422::docu-0", **kw):
        rig.about(about)
        scorer.about = rig.data.text_of[about]
        key = p.config.eligibility
        p._reasons = reasons.get(key)            # the same table for every pipeline with the same setting: it takes seconds to build
        r = p.ask(q, reference_date=REF, **kw)
        reasons[key] = p._reasons
        return r
    st = lambda r, s: next(x for x in r["trace"]["stages"] if x["stage"] == s)

    print("the same answers as the accepted pipeline, where no passage with an open time is among the evidence")
    for q, about in ((MHP.format("on 15 September 2019"), "11422::docu-0"), (SPV.format("1 March 2009"), "4845::docu-0"), ("What holding period applied from 1 July to 30 September 2021?", "11422::docu-0")):
        cfg = PC.resolve("final")
        old = P1.Pipeline(cfg, P1.configured(P1.Parts(**vars(parts)), cfg), RT.Simulated([done(out())]), lambda s5: (RR.Reranker(scorer, rig.rcfg).rerank(s5, rig.data).result, []), trace_folder=None)
        a, b = ask(old, q, about), ask(make(), q, about)
        check(q[:60], (a["text"], a["outcome"], a["code"], b["trace_problems"]), (b["text"], b["outcome"], b["code"], []))

    print("a user's question: its words are in no trace")
    asked = [f"{NAME} asks: " + MHP.format("on 15 September 2019"), f"What relaxation does RBI/2018-19/82 give to {NAME} on 15 September 2019?", f"Does {NAME} hold from 1 July to 30 September 2021?", f"What did {NAME} have to do on 1 January 1950?",
             f"How did the support for {NAME} differ between 1 March 2009 and 1 June 2012?", f"What must {NAME} do before it outsources today?", f"What was the rule for {NAME}?", f"Which circular replaced RBI/2022-23/111 for {NAME}?"]
    rnd, words = random.Random(5), "NBFCs banks relaxation minimum holding period liquidity support securitisation lending service providers capital deposits rating today yesterday 2019 2012 2023 between on and before after since".split()
    asked += [f"{NAME} " + " ".join(rnd.choices(words, k=rnd.randint(4, 12))) + "?" for _ in range(60)]
    leaks, wrong, n, saved = [], [], 0, tmp / "interactive"
    for q in asked:
        cite = lambda req: req["format"]["properties"]["claims"]["items"]["properties"]["cites"]["items"]["enum"][:1]

        class Echo:                             # a model that repeats the question
            describe = lambda self: {"runtime": "simulated"}
            generate = lambda self, req: done(out([(f"For {NAME} it is so: {q}", cite(req))]))
        r = ask(make(Echo(), folder=saved), q)
        n += 1
        x = json.dumps(r["trace"], ensure_ascii=False).lower()
        leaks += [q for w in ("zyxwina", "quellmark", q.lower()) if w in x]
        wrong += r["trace_problems"]
    files = " ".join(p.read_text(encoding="utf-8") for p in saved.iterdir()).lower()
    check(f"{n} questions with a name in them: not in the record, not in the file", (leaks, "zyxwina" in files, "quellmark" in files, len(list(saved.iterdir()))), ([], False, False, n))
    check("these records are sound for the checker", wrong, [])
    r = ask(make(), asked[0])
    check("enough is left to look for a fault", (r["trace"]["question"], len(r["trace"]["question_sha256"]), st(r, "query_understanding")["intent"], st(r, "period_resolution")["endpoints"], bool(st(r, "retrieval")["searches"]), len(st(r, "generation")["request_sha256"])),
          (None, 64, "point_in_time", [["as_of", "2019-09-15", "2019-09-15"]], True, 64))
    r = ask(make(rule=O.trace_rule("development")), asked[0])
    check("development keeps it, with the hash, and says which rule it was", (r["trace"]["question"], len(r["trace"]["question_sha256"]), r["trace"]["privacy"]["purpose"], NAME in st(r, "generation")["request"]["messages"][-1]["content"]), (asked[0], 64, "development", True))
    p = P.Pipeline(PC.resolve("final"), P.configured(parts, PC.resolve("final")), RT.Simulated([]), lambda s5: None)
    check("a pipeline that is told nothing takes the closed rule and its folder", (p.rule.purpose, p.trace_folder), ("interactive", O.trace_rule().folder))

    print("circular 4845: findable, and never counted as a settled rule after its settled time")
    for d, want in (("1 March 2009", "established"), ("31 March 2009", "established"), ("1 April 2009", "partly_established"), ("31 March 2010", "partly_established"), ("1 April 2010", "not_established"), ("1 June 2012", "not_established")):
        r = ask(make(name="question_dates"), SPV.format(d), "4845::docu-0")
        c = next(c for c in st(r, "evidence_preparation")["cards"] if any(x["document_id"] == 4845 for x in c["citations"]))
        check(d, (c["applicable_rule_support"], c["role"], c["supports_applicable_rule"], [m["row_id"] for m in r["evidence_validity"].values() if m["row_id"].startswith("4845")] != []),
              (want, *{"established": ("applicable_rule_evidence", True, False), "partly_established": ("applicable_rule_evidence", True, True), "not_established": ("unresolved_applicability_evidence", False, True)}[want]))
    r = ask(make(rule=O.trace_rule("development")), SPV.format("1 June 2012"), "4845::docu-0")
    cards = {x["citation_id"]: c for c in st(r, "evidence_preparation")["cards"] for x in c["citations"] if x["document_id"] == 4845}
    sent = st(r, "generation")["request"]["messages"][-1]["content"]
    lines = sent.split("\n")
    k = next(i for i, x in enumerate(lines) if x.startswith("<<<P") and "liquidity constraints" in " ".join(lines[i:i + 3]) and "RBI/2008-09/388" in " ".join(lines[i:i + 3]))
    row = next(x for x in lines if x.startswith("passage " + lines[k][3:].split()[0].rstrip(">") + " "))
    check("the same in the request, the evidence and the answer of one trace", ({c["role"] for c in cards.values()}, row.split(" | ")[1], any(set(cards) & {s["id"] for s in x["sources"]} and "not established" in x["text"] for x in r["sentences"] if x["written_by"] == "program")),
          ({"unresolved_applicability_evidence"}, "background_only", True))
    r = ask(make(name="question_dates"), SPV.format("1 June 2012"), "4845::docu-0")
    c = next(c for c in st(r, "evidence_preparation")["cards"] if any(x["document_id"] == 4845 for x in c["citations"]))
    check("also in a configuration that ends at the evidence", (r["outcome"], c["applicable_rule_support"]), (None, "not_established"))

    print("heat while the reranker works")
    v = [60]

    class Heats(Reranks):
        calls = 0

        def score(self, q, p):
            Heats.calls += 1
            if Heats.calls == 3:
                v[0] = 96
            time.sleep(.01)
            return super().score(q, p)
    hot, rt = Heats(rig.rcfg.max_length), RT.Simulated([done(out())])
    hot.about = None
    g = guard(v)
    p = make(rt, g=g, score=hot)
    r = ask(p, MHP.format("on 15 September 2019"))
    check("a safety interruption, not missing evidence", (r["outcome"], r["kind"], r["says_something_about_the_circulars"], "96" in r["text"]), ("safety_interruption", "technical", False, True))
    check("the reranker ended between two texts, and the language model was not asked", (3 <= Heats.calls < 25, len(rt.requests), st(r, "reranking")["status"], st(r, "generation")["status"]), (True, 0, "failed", "not_reached"))
    check("the trace is sound and has the temperatures and the reason", (r["trace_problems"], r["trace"]["thermal"]["stop"]["kind"], r["trace"]["thermal"]["sensors"]["zone"]["highest"] >= 96, g.stop_file.exists()), ([], "emergency", True, True))
    v[0] = 50
    r = ask(p, MHP.format("on 15 September 2019"))
    check("the next question is not worked on, also when it is cool again", (r["outcome"], len(rt.requests), st(r, "retrieval")["status"], r["trace_problems"]), ("safety_interruption", 0, "skipped", []))
    r = ask(make(rt, g=guard([50], g.stop_file)), MHP.format("on 15 September 2019"))
    check("nor by a new pipeline, while the file is there", (r["outcome"], len(rt.requests), "cleared" in r["text"]), ("safety_interruption", 0, True))

    print("too warm before the start")
    g = guard([80])
    r = ask(make(g=g), MHP.format("on 15 September 2019"))
    check("refused as a technical matter, without a stop file, and the next question may be asked", (r["outcome"], r["kind"], g.stop_file.exists(), r["trace_problems"]), ("runtime_failure", "technical", False, []))
    g = guard([60])
    g.sources[0].open = lambda: (_ for _ in ()).throw(OSError("no such counter"))
    r = ask(make(g=g), MHP.format("on 15 September 2019"))
    check("a sensor that cannot be opened: refused, nothing searched", (r["outcome"], st(r, "retrieval")["status"], r["trace_problems"]), ("runtime_failure", "not_reached", []))

    print("the language model under the guard, with an invented Ollama")
    q = MHP.format("on 15 September 2019")
    o, g = Ollama(whole=True), guard([60])
    r = ask(make(RG.GuardedRuntime(o.harness, g), g=g), q)
    check("cool: one request, loaded and unloaded once", (r["outcome"], o.log, st(r, "generation")["record"]["watchdog"]["thermal"]["stop"], g.stop_file.exists()), ("insufficient_evidence", ["watch", "load", "chat", "unload", "end of watch"], None, False))
    v = [60]
    o, g = Ollama(during=lambda: v.__setitem__(0, 97)), guard(v)
    r = ask(make(RG.GuardedRuntime(o.harness, g), g=g), q)
    rec = json.loads(g.stop_file.read_text(encoding="utf-8"))
    check("hot: cancelled, unloaded, a safety interruption", (r["outcome"], "unload" in o.log, rec["cancellation"], rec["stage"], r["trace_problems"]), ("safety_interruption", True, "confirmed", "generator", []))
    v = [60]
    o, g = Ollama(during=lambda: v.__setitem__(0, 97), unloads=False), guard(v)
    r = ask(make(RG.GuardedRuntime(o.harness, g), g=g), q)
    rec = json.loads(g.stop_file.read_text(encoding="utf-8"))
    check("the model does not go away: tried again, told, and a person must end it", (r["outcome"], o.log.count("unload") >= 3, rec["cancellation"], "closing Ollama" in rec["what_now"]), ("safety_interruption", True, "failed", True))
    v = [60]
    o, g = Ollama(during=lambda: v.__setitem__(0, 80), whole=True), guard(v)
    r = ask(make(RG.GuardedRuntime(o.harness, g), g=g), q)
    check("warm but within the limits: the answer stays", (r["outcome"], g.stop_file.exists()), ("insufficient_evidence", False))
    g = guard([80])
    o = Ollama()
    with g:
        x = RG.GuardedRuntime(o.harness, g).generate({"model": "m", "messages": [], "options": C2.OPTIONS, "format": {}})
    check("too warm before the load: refused, nothing loaded", (x.state, x.code, o.log), ("failed", "refused_before_load", []))
    rt = RG.GuardedRuntime(Ollama(whole=True).harness, guard([60]))
    with rt.guard:
        req = {"model": "m", "messages": [], "options": C2.OPTIONS, "format": {}}
        check("still one request only", [rt.generate(req).state, rt.generate(req).code], ["completed", "refused_before_load"])
    check("it names its policy", (rt.describe()["thermal_policy"], rt.describe()["max_requests"]), (policy.policy_id, 1))

    print("the real parts")
    rig.retriever.dense.client.close()              # the store takes a file lock

    def load(*a, **k):
        try:
            return P.Pipeline.load(*a, **k)
        except P.ConfigurationError as e:
            return str(e)
    keep = P._thermal, P._computer
    check("while the policy is only proposed nothing is loaded", policy.active or "not approved" in load("final"))
    P._thermal = lambda: dataclasses.replace(policy, status="approved", approval={"by": "a test", "date": "2026-12-29", "policy_sha256": policy.sha256})
    try:
        P._computer = lambda: {**O.computer(), "bios": "another"}
        check("another firmware: nothing is loaded, and the difference is named", "bios" in load("final"))
        P._computer = keep[1]
        p = load("final", folder=tmp / "real")
        p.guard.stop_file = tmp / "STOP-real.json"          # the sensors are real and this test makes heat: its stop is no stop of the application
        told = cool_down(policy, [P.TS.Zone(), P.TS.Card()])   # reading the index heats the processor to 90 degrees and more, and the limits are the real ones
        print("     after reading the index:", told)
        r = p.ask("What holding period applied from 1 July to 30 September 2021?", reference_date=REF)
        check("with an approval, on this computer: the question is refused and no model is loaded", (r["outcome"], r["trace"]["thermal"]["stop"], p.session.scorer, p.parts.retriever.encoder._embedder, r["trace_problems"]), ("unsupported_question", None, None, None, []))
        with p.guard:
            time.sleep(3)
            told = p.guard.record()
        check("its guard reads both real sensors", [told["sensors"][s]["readings"] > 0 for s in ("zone", "card")] + [told["stop"]], [True, True, None])
        check("the local model is off unless it is handed over", (p.runtime.describe()["enabled"], p.rule.purpose), (False, "interactive"))
        check("each model has the guard around it", (p.parts.retriever.encoder.encode.__name__, p.rerank.__name__), ("guarded_encode", "rerank"))
        p.parts.retriever.dense.client.close()
    finally:
        P._thermal, P._computer = keep
    check("the accepted pipeline is not touched", (P1.PIPELINE_VERSION, P1.T.TRACE_VERSION), ("s9-pipeline-1", "s9-trace-1"))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
