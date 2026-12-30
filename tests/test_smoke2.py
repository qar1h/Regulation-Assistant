"""The supervised smoke test (`src/generate/benchmark_smoke2.py`), offline: the same four questions against the real entries of index 4, what the review of
30 December 2026 added (the owner's presence, the record of each question, the check after it, evidence whose time is not settled), and every
reason for which it refuses to start. Stand-ins for all three models; no model runs. What it takes over unchanged is tested in `tests/test_smoke.py`.

    python -m tests.test_smoke2
"""
import copy
import dataclasses
import json
import pathlib
import tempfile
from datetime import datetime, timedelta
from types import SimpleNamespace

from src import operations as O
from src import pipeline2 as P
from src import pipeline_config as PC
from src.generate import benchmark_smoke as OLD
from src.generate import benchmark_smoke2 as BS
from src.generate import evidence_v4 as E4
from src.generate import record_names as RN
from src.generate import runtime as RT
from src.retrieve import rerank as RR
from src.thermal import Reading
from tests.rig_v5 import REF, Rig
from tests.test_pipeline import Reranks, done, out

ABOUT = {"S1": "11422::docu-0", "S2": "11422::docu-0", "S3": "12957::clau-6", "S4": "4845::docu-0"}
now = lambda ago=0: (datetime.now().astimezone() - timedelta(minutes=ago)).isoformat(timespec="seconds")


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))

    def refused(name, f, *words):
        try:
            f()
            check(name, "it was let through")
        except BS.SmokeRefused as e:
            check(name, [w for w in words if w not in str(e)], [])
    tmp = pathlib.Path(tempfile.mkdtemp())
    Q = BS.questions()

    print("what was accepted is unchanged")
    check("the questions and the points for a reader are the same file, byte for byte", (BS.FOLDER / "questions.json").read_bytes() == (OLD.FOLDER / "questions.json").read_bytes())
    a, b = ((x / "environment.ps1").read_text(encoding="utf-8").splitlines() for x in (OLD.FOLDER, BS.FOLDER))
    check("the check of the idle computer differs in the limit for the graphics card only", [(x.replace("gpu_c = 75", "gpu_c = 65") == y) for x, y in zip(a, b) if x != y and not x.startswith("#")] + [len(a) == len(b)], [True, True])

    print("the four questions, answered by the guarded pipeline with stand-ins for the models")
    rig = Rig()
    scorer = Reranks(rig.rcfg.max_length)
    cfg = PC.resolve(Q["configuration"])
    parts = P.configured(P.Parts(data=rig.data, retriever=rig.retriever, graph=rig.graph, registry=rig.registry, annotate_config=rig.acfg, evidence_config=rig.ecfg, scope=rig.scope, known=E4.registries(), qualified=E4.qualified(),
                                 names=RN.catalogue(), artifacts={"index": "search-index-4"}), cfg)
    corpus = {e.document_id: e.corpus for e in rig.data.entries}
    texts = {e.entry_id: rig.data.text_of[e.entry_id] for e in rig.data.entries}
    good, facts = {}, {}
    for k in Q["order"]:
        spec, early = Q["questions"][k], Q["questions"][k]["path"] == "ends_early"
        about = ABOUT[k] if ABOUT[k] in rig.data.text_of else next(e.entry_id for e in rig.data.entries if e.chunk_id == ABOUT[k])
        rig.about(about)
        scorer.about = rig.data.text_of[about]
        ev = [{"event": "release_query_model"}, {"event": "load_reranker"}]
        text = out([("For loans of original maturity above 5 years the holding period is relaxed.", ["E1.1"])]) if k == "S2" else out()
        p = P.Pipeline(cfg, parts, RT.Simulated([done(text)]), lambda s5: (RR.Reranker(scorer, rig.rcfg).rerank(s5, rig.data).result, ev), rule=O.trace_rule("development"), trace_folder=tmp / "traces")
        r = good[k] = p.ask(spec["question"], reference_date=REF)
        facts[k] = {"events": [] if early else [*ev, {"event": "release_reranker"}], "query_vector": None if early else {"dimension": 1024, "norm": 1.0, "seconds": 1.2}, "corpus": corpus, "texts": texts,
                    "memory": {"by_stage": {}}, "gate_open_after": False}
        t = r["trace"]
        if not early:                   # what a stand-in cannot give, as a real run would leave it
            st = {s["stage"]: s for s in t["stages"]}
            st["reranking"]["scorer"] = {"model_id": st["reranking"]["settings"]["model"], "revision": st["reranking"]["settings"]["revision"]}
            for x in st["reranking"]["ranking"].values():
                for i, g in enumerate(x):
                    g["score"] = {**g["score"], "score": 5 - i / 7} if isinstance(g["score"], dict) else 5 - i / 7
            st["generation"]["runtime"] = {"runtime": "ollama", "requests_sent": 1}
            st["generation"]["record"] = {"num_ctx": 8192, "unload": {"unloaded": True, "seconds": 1}, "memory_not_returned_mib": {"available_mib": 10}, "watchdog": {"lowest": {"available_mib": 9000}}}
        names = ("zone", "card")
        stages = ["waiting to start: question", "outside a model"] + ([] if early else ["encoder", "reranker", "generator"])
        t["thermal"] = {"policy_id": "thermal-policy-2", "policy_status": "approved", "stop": None, "cancellation": None, "read_errors": {}, "waits": [] if early else [{"stage": s, "seconds": 60} for s in ("encoder", "reranker", "generator")],
                        "before_the_question": {"stage": "question", "seconds": 60}, "sensors": {s: {"readings": 200, "asleep": 0, "unusable": 0, "lowest": 50, "highest": 80, "last": 60} for s in names},
                        "by_stage": [{"stage": s, "seconds": 9.0, "throttled": [], "sensors": {n: {"lowest": 50, "highest": 70 + i, "last": 60, "asleep": False, "seconds_at_the_sustained_level": 0.0} for n in names}} for i, s in enumerate(stages)],
                        "history": {"columns": ["seconds", "stage", *names], "rows": [[0, stages[0], 50, 50]]}}
        t["result"]["text"] = r["text"]
        v = BS.verify(k, Q, r, facts[k])
        check(f"{k}: the expected path, days, counts and evidence are those of the pipeline", [x for x in v["checks"] if not x["ok"]], [])
        check(f"{k}: it works; whether the answer is right is left open", (v["operational"], v["answer"]["status"], v["answer"]["right"] == spec["reader"]["right"]), ("works", "to be read by a person", True))

    print("the record of a question")
    want = ("execution", "configuration", "models_invoked", "eligibility", "retrieved_and_reranked", "evidence", "generator_left_out", "raw_output", "answer_text", "outcome", "stage_seconds", "memory", "temperatures", "slowed_down_by_heat", "cancellation", "unloading")
    for k in Q["order"]:
        x = BS.record(good[k], facts[k])
        check(f"{k}: has every part that the review asked for", [w for w in want if w not in x], [])
    x1, x2, x4 = (BS.record(good[k], facts[k]) for k in ("S1", "S2", "S4"))
    check("S1: no model, and that is said", (x1["models_invoked"], x1["raw_output"], x1["outcome"]["outcome"]), ({"encoder": False, "reranker": False, "generator": False}, None, "unsupported_question"))
    check("S2: all three models, the raw output, temperatures for each of them", (x2["models_invoked"], "holding period is relaxed" in x2["raw_output"], [s["stage"] for s in x2["temperatures"]["by_stage"]][-3:], x2["temperatures"]["highest"]), ({"encoder": True, "reranker": True, "generator": True}, True, ["encoder", "reranker", "generator"], {"zone": 80, "card": 80}))
    check("S2: eligible entries, and the place of a text in search and in the ranking", (x2["eligibility"][0]["eligible_entries"], sorted(x2["retrieved_and_reranked"][0]["texts"][0])), (3607, sorted(["rerank_position", "score", "document_ids", "entry_ids", "dense_rank", "bm25_rank", "given_to_the_model"])))
    check("S4: 4845 on the second day is evidence with an unsettled time", {(c["segment_id"], c["role"], c["applicable_rule_support"]) for c in x4["evidence"] if 4845 in [y["document_id"] for y in c["citations"]]},
          {("compare_from[0]", "applicable_rule_evidence", "established"), ("compare_to[0]", "unresolved_applicability_evidence", "not_established")})

    print("a spoiled record is found")

    def spoiled(k, change, want, f=None):
        r, fa = copy.deepcopy({x: good[k][x] for x in ("trace", "trace_problems", "trace_saved", "text", "outcome", "code", "sentences", "evidence_validity", "kind")}), {**facts[k], **(f or {})}
        change(r, {s["stage"]: s for s in r["trace"]["stages"]})
        v = BS.verify(k, Q, r, fa)
        check(f"{k}: {want}", (v["operational"], want in [x["check"] for x in v["checks"] if not x["ok"]]), ("does not work", True))
    roles, stages = "evidence with an unsettled time is nowhere given as the rule", "temperatures were written down for every stage with a model"
    spoiled("S4", lambda r, st: [c.update(role="applicable_rule_evidence", supports_applicable_rule=True) for c in st["evidence_preparation"]["cards"] if c["role"] == E4.UNRESOLVED], roles)
    spoiled("S4", lambda r, st: st["generation"]["request"]["messages"][-1].update(content=st["generation"]["request"]["messages"][-1]["content"].replace("background_only", "rule_text")), roles)
    spoiled("S2", lambda r, st: r["trace"]["thermal"]["by_stage"].pop(), stages)
    spoiled("S2", lambda r, st: r["trace"]["thermal"]["by_stage"][-1]["sensors"]["card"].update(highest=None), stages)
    spoiled("S1", lambda r, st: r["trace"]["thermal"].update(before_the_question=None), "the computer was cool for a minute before the question")
    spoiled("S2", lambda r, st: r["trace"]["thermal"]["by_stage"][2].update(throttled=["hw_thermal_slowdown"]), "the hardware did not slow down because of heat")
    spoiled("S2", lambda r, st: None, "the models are locked again", {"gate_open_after": True})
    spoiled("S2", lambda r, st: st["generation"].update(done_reason="length"), "the generator was asked once and finished")
    r = copy.deepcopy({x: good["S2"][x] for x in ("trace", "trace_problems", "trace_saved", "text", "outcome", "code", "sentences", "evidence_validity", "kind")})
    st = {s["stage"]: s for s in r["trace"]["stages"]}
    r.update(outcome="safety_interruption", kind="technical")
    st["reranking"].clear()
    st["reranking"].update(stage="reranking", status="failed", seconds=3.0, error="ThermalStop: 91 C")
    for s in list(st)[6:-1]:
        st[s].clear()
        st[s].update(stage=s, status="not_reached", seconds=None)
    r["trace"]["thermal"].update(stop={"kind": "emergency", "text": "zone 91 C", "stage": "reranker"}, cancellation="confirmed")
    v, x = BS.verify("S2", Q, r, facts["S2"]), BS.record(r, facts["S2"])
    check("a question that was stopped for heat: its record is whole, and it counts as not working", (v["operational"], x["cancellation"], x["models_invoked"]["generator"], x["temperatures"]["stop"]["kind"], x["raw_output"]), ("does not work", "confirmed", False, "emergency", None))

    print("it does not start without everything")
    F = tmp / "smoke"
    F.mkdir()
    for n in ("questions.json", "environment.ps1"):
        (F / n).write_bytes((BS.FOLDER / n).read_bytes())
    stop = tmp / "THERMAL_STOP.json"
    keep = BS.STOP_FILE
    BS.STOP_FILE = stop
    fr = BS.freeze(F)
    check("the freeze holds against the files, and has the guarded path in it", (BS.changed(F), [x for x in ("src/__init__.py", "src/pipeline2.py", "src/thermal2.py", "src/model_gate.py", "src/generate/component3.py", "src/generate/evidence_v4.py", "src/generate/benchmark_smoke2.py") if x not in fr["files"]]), ([], []))
    check("no evaluation file is in it", [x for x in fr["files"] if "eval" in x], [])
    refused("a second freeze over the first", lambda: BS.freeze(F), "exists")
    d = BS.differences(F)
    check("the differences to the earlier freeze are named", (d["earlier_freeze"]["sha256"], d["thermal_policy"]["earlier"][:8], d["thermal_policy"]["now"][:8], d["files"]["src/pipeline2.py"]["what"], d["files"]["src/thermal2.py"]["what"], [f for f, x in d["files"].items() if not x["why"]]),
          ("8b2806460733fd59579615806e175fad68695e9ce97c18267c65aa66b46a4067", "fe15b1bd", "97f19157", "changed", "new", []))
    check("... and what did not change", (d["questions_unchanged"], d["models_unchanged"], d["computer_unchanged"], d["tracing_unchanged"], [f for f in d["files"] if f.startswith(("config.yaml", "pipeline.yaml", "data/index"))]), (True, True, True, True, []))
    approval = {"approved_by": "x", "approved_on": "2026-12-30", "freeze_sha256": BS.sha_of(F / "freeze.json"), "questions": ["S1", "S2"], "overlap_with_the_evaluation": BS.OVERLAP}
    put = lambda **kw: (F / "approval.json").write_text(json.dumps({**approval, **kw}), encoding="utf-8")
    env, pres, res, after = (F / x for x in ("environment", "presence", "results", "after"))
    for x in (env, pres, res, after):
        x.mkdir()
    reading = lambda k, quiet=True, ago=1: (env / f"{k}.json").write_text(json.dumps({"run_id": k, "quiet": quiet, "read": now(ago), "over_the_limit": [] if quiet else ["x"], "measured": {"free_ram_mib": 20000, "free_commit_mib": 20000}}), encoding="utf-8")
    owner = {"question": "S1", "confirmed_by": "project owner", "words": "I am here, start S1", "given_at": now(1), **{c: True for c in BS.OWNER_CONFIRMS}}
    here = lambda k="S1", **kw: (pres / f"{k}.json").write_text(json.dumps({**owner, "question": k, **kw}), encoding="utf-8")
    go = lambda k="S1", **kw: BS.ready(k, folder=F, **kw)
    refused("no approval", go, "no approval")
    put(overlap_with_the_evaluation="checked: none")
    refused("an approval that claims more about the overlap than is known", go, "overlap")
    check("the sentence of the review, word for word", BS.OVERLAP, "The smoke questions were selected from development requirements. Their overlap with the protected evaluation set has not been assessed.")
    put()
    reading("S1", quiet=False)
    refused("the computer was not quiet", go, "not quiet")
    reading("S1")
    refused("the owner has not said that they are present: the approval of the review does not replace it", go, "owner")
    here(words=" ")
    refused("... without their words", go, "words")
    here(ventilation_unobstructed=False)
    refused("... with one point open", go, "ventilation_unobstructed")
    here(given_at=now(45))
    refused("... from long ago", go, "minutes")
    here("S1", question="S2")
    refused("... for another question", go, "S2")
    here()
    stop.write_text("{}", encoding="utf-8")
    refused("a thermal stop that nobody cleared", go, "thermal stop")
    stop.unlink()
    check("S1 may start", go()["question"], Q["questions"]["S1"]["question"])

    print("one question from the first file to the last (prepared results in the place of the pipeline)")
    seen = {}

    class Canned:
        start_cool = False

        def __init__(self, r, error=None):
            self.r, self.error = r, error
            self.parts, self.session = SimpleNamespace(data=rig.data, retriever=SimpleNamespace(encoder=SimpleNamespace(_vectors={}, encode_seconds=[]))), SimpleNamespace(events=[])
            self.guard = SimpleNamespace(record=lambda: {"by_stage": ["kept"]})

        def ask(self, question, *, reference_date):
            seen.update(question=question, state=json.loads((res / "S1.json").read_text(encoding="utf-8"))["state"], cool=self.start_cool)
            if self.error:
                raise self.error
            return self.r
    real_load = BS._load
    BS._load, real_cool, BS._cool = lambda q: (Canned(good["S1"]), None), BS._cool, lambda p: {"cool": True, "highest": {"zone": 88}}
    x = BS.run("S1", folder=F)
    check("the heat from reading the index is in the result", x["after_reading_the_index"]["highest"], {"zone": 88})
    check("noted as started before anything is loaded, and asked with a cool start", seen, {"question": Q["questions"]["S1"]["question"], "state": "started", "cool": True})
    check("the result has the record and keeps the two judgements apart", (x["state"], x["operational"], x["record"]["outcome"]["outcome"], x["answer"]["status"], x["overlap_with_the_evaluation"], x["owner"]["words"]), ("finished", "works", "unsupported_question", "to be read by a person", BS.OVERLAP, "I am here, start S1"))
    refused("... and it cannot be started again", lambda: BS.run("S1", folder=F), "once")
    (res / "S1.json").unlink()
    BS._load = lambda q: (Canned(None, KeyboardInterrupt()), None)
    try:
        BS.run("S1", folder=F)
        check("an interruption is passed on", "it was swallowed")
    except KeyboardInterrupt:
        y = json.loads((res / "S1.json").read_text(encoding="utf-8"))
        check("an interruption by hand: passed on, written down, with the temperatures so far", (y["state"], y["thermal"]), ("failed", {"by_stage": ["kept"]}))
    refused("... and it counts as sent", lambda: BS.run("S1", folder=F), "once")
    BS._load, BS._cool = real_load, real_cool

    print("cooling down after the index was read")
    policy = O.thermal_policy()

    class Fake:
        simulated = True

        def __init__(self, name, values):
            self.name, self.values, self.open_ = name, list(values), False
            self.open, self.close = lambda: setattr(self, "open_", True), lambda: setattr(self, "open_", False)

        def read(self):
            v = self.values.pop(0) if len(self.values) > 1 else self.values[0]
            return None if v is None else Reading(self.name, 0, None if v == "off" else v, asleep=v == "off")
    z, c = Fake("zone", [93, 88, 71, 70]), Fake("card", ["off"])
    x = BS.cool_down(policy, [z, c], pause=0)
    check("it waits down to the start value of the policy, and tells the highest value", (x["cool"], x["highest"], x["last"], z.open_), (True, {"zone": 93}, {"zone": 70, "card": "off"}, False))
    short = dataclasses.replace(policy, status="proposed", approval=None, start_wait_s=.05)
    check("no reading, or still warm: it says so after the time of the policy", [BS.cool_down(short, [Fake("zone", v), Fake("card", ["off"])], pause=.01)["cool"] for v in ([None], [71], [70])], [False, False, True])

    print("after a question")
    (res / "S1.json").write_text(json.dumps({"state": "finished", "operational": "works"}), encoding="utf-8")
    facts_after = dict(loaded=[], memory={"available_mib": 19900, "commit_available_mib": 19800}, temperatures={"zone": 60.0, "card": "off"}, stop_file=False, python=[])
    judge = lambda **kw: BS.recovered({**facts_after, **kw}, {"free_ram_mib": 20000, "free_commit_mib": 20000})
    check("all given back", judge(), [])
    check("what is not is named", [len(judge(**kw)) for kw in ({"loaded": ["qwen3:4b-instruct"]}, {"memory": {"available_mib": 12000, "commit_available_mib": 19800}}, {"stop_file": True}, {"temperatures": {"zone": None, "card": "off"}}, {"python": [77]})], [1] * 5)
    reading("S2")
    here("S2")
    refused("S2 before the check after S1", lambda: go("S2", looked_at="S1"), "after")
    (after / "S1.json").write_text(json.dumps({"recovered": False, "open": ["x"]}), encoding="utf-8")
    refused("... or when something was not given back", lambda: go("S2", looked_at="S1"), "after")
    (after / "S1.json").write_text(json.dumps({"recovered": True, "open": []}), encoding="utf-8")
    refused("nobody looked at S1", lambda: go("S2"), "looked")
    (pres / "S2.json").unlink()
    refused("the presence for S1 is not one for S2", lambda: go("S2", looked_at="S1"), "owner")
    here("S2")
    check("S2 may start", go("S2", looked_at="S1")["kind"], "historical, one day")
    refused("S3 is not in the approval", lambda: go("S3", looked_at="S2"), "not approved")
    (res / "S1.json").write_text(json.dumps({"state": "finished", "operational": "does not work"}), encoding="utf-8")
    refused("S1 did not work: the test is over", lambda: go("S2", looked_at="S1"), "S1")
    BS.STOP_FILE = keep

    print("evaluation files")
    f = BS.ROOT / "data/eval/dev_phrasings.jsonl"            # development wordings: not protected, and the offline guard lets them through. So a refusal is the runner's own
    open(f, encoding="utf-8").close()
    BS.close_evaluation_files()
    try:
        open(f, encoding="utf-8").close()
        check("nothing in their folder can be opened by a run", "opened")
    except PermissionError as e:
        check("nothing in their folder can be opened by a run", "smoke test may not open" in str(e))

    print("as it stands today")
    refused("the real folder: no question starts without the owner", lambda: BS.ready("S1"), "S1")
    check("the earlier freeze is as it was", BS.sha_of(OLD.FOLDER / "freeze.json"), "8b2806460733fd59579615806e175fad68695e9ce97c18267c65aa66b46a4067")
    if (BS.FOLDER / "freeze.json").exists():
        check("the successor freeze holds", BS.changed(), [])
        check("its record of differences is the one that the files give", json.loads((BS.FOLDER / "differences.json").read_text(encoding="utf-8")), json.loads(json.dumps(BS.differences())))
        check("the approval names this freeze", json.loads((BS.FOLDER / "approval.json").read_text(encoding="utf-8"))["freeze_sha256"], BS.sha_of(BS.FOLDER / "freeze.json"))
    print("PASS" if not bad else f"{bad} FAILED")
    return bad


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
