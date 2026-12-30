"""The smoke test with real models (`src/generate/benchmark_smoke.py`), offline: its frozen questions against the real entries of index 4, every
reason for which it refuses to start, and its checks on sound and on spoiled records. Stand-ins for all three models; no model runs.

    python -m tests.test_smoke
"""
import copy
import json
import pathlib
import tempfile
from types import SimpleNamespace

from src import operations as O
from src import pipeline2 as P
from src import pipeline_config as PC
from src.generate import benchmark_smoke as BS
from src.generate import component2 as C2
from src.generate import evidence_v3 as E3
from src.generate import record_names as RN
from src.generate import runtime as RT
from src.retrieve import rerank as RR
from tests.rig_v4 import REF, Rig
from tests.test_pipeline import Reranks, done, out

ABOUT = {"S1": "11422::docu-0", "S2": "11422::docu-0", "S3": "12957::clau-6", "S4": "4845::docu-0"}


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

    print("the frozen questions, answered by the real pipeline with stand-ins for the models")
    rig = Rig()
    scorer = Reranks(rig.rcfg.max_length)
    cfg = PC.resolve(Q["configuration"])
    parts = P.configured(P.Parts(data=rig.data, retriever=rig.retriever, graph=rig.graph, registry=rig.registry, annotate_config=rig.acfg, evidence_config=rig.ecfg, scope=rig.scope, known=E3.registries(), qualified=E3.qualified(),
                                 names=RN.catalogue(), artifacts={"index": "search-index-4"}), cfg)
    corpus = {e.document_id: e.corpus for e in rig.data.entries}
    texts = {e.entry_id: rig.data.text_of[e.entry_id] for e in rig.data.entries}
    check("four questions, in a fixed order, on the reference date of the project", (Q["order"], sorted(Q["questions"]), Q["reference_date"]), (["S1", "S2", "S3", "S4"],) * 2 + (str(REF),))
    good, facts = {}, {}
    for k in Q["order"]:
        spec = Q["questions"][k]
        about = ABOUT[k] if ABOUT[k] in rig.data.text_of else next(e.entry_id for e in rig.data.entries if e.chunk_id == ABOUT[k])
        rig.about(about)
        scorer.about = rig.data.text_of[about]
        ev = [{"event": "release_query_model"}, {"event": "load_reranker"}]

        def rerank(s5, ev=ev):
            r = RR.Reranker(scorer, rig.rcfg).rerank(s5, rig.data).result
            for x in r["searches"].values():                        # different numbers, as a real model gives them
                assert x["ranking"]
            return r, ev
        text = out([("For loans of original maturity above 5 years the holding period is relaxed.", ["E1.1"])]) if k == "S2" else out()
        p = P.Pipeline(cfg, parts, RT.Simulated([done(text)]), rerank, rule=O.trace_rule("development"), trace_folder=tmp / "traces")
        r = p.ask(spec["question"], reference_date=REF)
        good[k] = r
        early = spec["path"] == "ends_early"
        facts[k] = {"events": [] if early else [*ev, {"event": "release_reranker"}], "query_vector": None if early else {"dimension": 1024, "norm": 1.0, "seconds": 1.2}, "corpus": corpus, "texts": texts}
        t = r["trace"]
        # What a stand-in cannot give: written in as a real run would leave it. `verify` must find nothing else to complain about.
        if not early:
            st = {s["stage"]: s for s in t["stages"]}
            st["reranking"]["scorer"] = {"model_id": st["reranking"]["settings"]["model"], "revision": st["reranking"]["settings"]["revision"]}
            for x in st["reranking"]["ranking"].values():
                for i, g in enumerate(x):
                    g["score"] = {**g["score"], "score": 5 - i / 7} if isinstance(g["score"], dict) else 5 - i / 7
            st["generation"]["runtime"] = {"runtime": "ollama", "requests_sent": 1}
            st["generation"]["record"] = {"num_ctx": 8192, "prompt_tokens": 5000, "unload": {"unloaded": True, "seconds": 1}, "memory_not_returned_mib": {"available_mib": 10, "commit_available_mib": 10}, "watchdog": {"lowest": {"available_mib": 9000}},
                                              "answer": {"prompt_eval_count": 5000, "done_reason": "stop"}}
        t["thermal"] = {"policy_id": "thermal-policy-1", "policy_status": "approved", "stop": None, "cancellation": None, "read_errors": {}, "waits": [] if early else [{"stage": s, "seconds": 60} for s in ("encoder", "reranker", "generator")],
                        "sensors": {s: {"readings": 200, "asleep": 0, "unusable": 0, "lowest": 50, "highest": 80, "last": 60} for s in ("zone", "card")}}
        t["result"]["text"] = r["text"]
        v = BS.verify(k, Q, r, facts[k])
        check(f"{k}: the expected path, days, counts and evidence are those of the pipeline", [x for x in v["checks"] if not x["ok"]], [])
        check(f"{k}: it works; whether the answer is right is left to a person", (v["operational"], v["answer"]["status"], v["answer"]["right"] == spec["reader"]["right"]), ("works", "to be read by a person", True))

    print("a spoiled record is found")

    def spoiled(k, change, want, f=None):
        r, fa = copy.deepcopy({x: good[k][x] for x in ("trace", "trace_problems", "trace_saved", "text", "outcome", "code", "sentences", "evidence_validity")}), {**facts[k], **(f or {})}
        change(r, {s["stage"]: s for s in r["trace"]["stages"]})
        v = BS.verify(k, Q, r, fa)
        return check(f"{k}: {want}", (v["operational"], want in [x["check"] for x in v["checks"] if not x["ok"]]), ("does not work", True))
    first = lambda st: next(iter(st["reranking"]["ranking"].values()))
    live = next(d for d, c in corpus.items() if c == "live")
    dead = next(d for d, c in corpus.items() if c != "live")
    assert live and dead
    spoiled("S1", lambda r, st: None, "no model was loaded", {"events": [{"event": "load_reranker"}]})
    spoiled("S1", lambda r, st: None, "no model was loaded", {"query_vector": {"dimension": 1024, "norm": 1.0, "seconds": 1}})
    spoiled("S1", lambda r, st: r.update(outcome="insufficient_evidence"), "the outcome is an expected one")
    spoiled("S2", lambda r, st: r.update(outcome="runtime_failure"), "the outcome is an expected one")
    spoiled("S2", lambda r, st: r.update(trace_problems=["x"]), "the trace is complete and sound")
    spoiled("S2", lambda r, st: r.update(trace_saved={"saved": False}), "the trace is complete and sound")
    spoiled("S2", lambda r, st: next(iter(st["retrieval"]["searches"].values())).update(eligible_entries=1), "the days and the number of eligible entries")
    spoiled("S2", lambda r, st: None, "the real encoder made the vector", {"query_vector": None})
    spoiled("S2", lambda r, st: None, "the real encoder made the vector", {"query_vector": {"dimension": 1024, "norm": .4, "seconds": 1}})
    spoiled("S2", lambda r, st: st["reranking"]["scorer"].update(model_id="fixed"), "the real reranker scored every candidate")
    spoiled("S2", lambda r, st: [g.update(score=1.0) for g in first(st)], "the real reranker scored every candidate")
    spoiled("S2", lambda r, st: st["generation"]["runtime"].update(runtime="simulated"), "the generator was asked once and finished")
    spoiled("S2", lambda r, st: st["generation"].update(done_reason="length"), "the generator was asked once and finished")
    spoiled("S2", lambda r, st: st["generation"]["record"]["unload"].update(unloaded=False), "every model was unloaded and its memory came back")
    spoiled("S2", lambda r, st: st["generation"]["record"].update(memory_not_returned_mib={"available_mib": 9000}), "every model was unloaded and its memory came back")
    spoiled("S2", lambda r, st: None, "one model at a time, in the planned order", {"events": [{"event": "load_reranker"}, {"event": "release_query_model"}, {"event": "release_reranker"}]})
    spoiled("S2", lambda r, st: None, "one model at a time, in the planned order", {"events": [{"event": "release_query_model"}, {"event": "load_reranker"}]})
    spoiled("S2", lambda r, st: r["trace"]["thermal"].update(waits=[]), "heat was watched from start to end")
    spoiled("S2", lambda r, st: r["trace"]["thermal"]["sensors"]["zone"].update(readings=0), "heat was watched from start to end")
    spoiled("S2", lambda r, st: r["trace"]["thermal"].update(stop={"kind": "sustained"}), "heat was watched from start to end")
    spoiled("S2", lambda r, st: r["trace"].pop("thermal"), "heat was watched from start to end")
    spoiled("S2", lambda r, st: [h.update(document_ids=[1]) for x in st["retrieval"]["searches"].values() for h in x["pool"]], "the expected document was found")
    spoiled("S2", lambda r, st: r.update(text=r["text"].replace("30 June 2020", "some day")), "what the program must say is said")
    spoiled("S2", lambda r, st: r["sentences"].append({"written_by": "model", "part": "x", "text": "A rule.", "sources": [{"id": "E99.1"}], "support": []}), "every citation leads to its evidence")
    spoiled("S4", lambda r, st: [s.update(text=s["text"].replace("three months", "nine months")) for s in r["sentences"] if s["written_by"] == "source"], "every quotation is in its source, word for word")
    spoiled("S3", lambda r, st: [c.update(document_id=dead) for x in st["evidence_preparation"]["cards"][:1] for c in x["citations"]], "live texts only")
    spoiled("S4", lambda r, st: [x.update(applicable_rule_support="established") for x in st["evidence_preparation"]["cards"]], "evidence with an open time is marked")

    print("it does not start without everything that an approval needs")
    F = tmp / "smoke"
    F.mkdir()
    for n in ("questions.json", "environment.ps1"):
        (F / n).write_bytes((BS.FOLDER / n).read_bytes())
    refused("no freeze", lambda: BS.ready("S1", folder=F), "not frozen")
    fr = BS.freeze(folder=F)
    check("the freeze names the questions, the code, the settings, the models and the policy", sorted(fr), sorted(["freeze_version", "frozen_on", "files", "identities", "policy_sha256", "computer", "tracing", "models"]))
    check("... and holds against the files", BS.changed(F), [])
    check("... with the pipeline and the guard in it", [x for x in ("src/pipeline2.py", "src/thermal.py", "src/generate/runtime.py", "config.yaml", "pipeline.yaml", "src/retrieve/rerank.py", "src/generate/benchmark_smoke.py") if x not in fr["files"]], [])
    check("no evaluation file is in it", [x for x in fr["files"] if "eval" in x], [])
    refused("a second freeze over the first", lambda: BS.freeze(folder=F), "exists")
    refused("frozen, and no approval", lambda: BS.ready("S1", folder=F), "no approval")
    approval = {"approved_by": "x", "approved_on": "2026-12-30", "freeze_sha256": BS.sha_of(F / "freeze.json"), "questions": ["S1", "S2"], "overlap_with_the_evaluation": "checked: none"}
    put = lambda **kw: (F / "approval.json").write_text(json.dumps({**approval, **kw}), encoding="utf-8")
    put(freeze_sha256="0" * 64)
    refused("an approval of another freeze", lambda: BS.ready("S1", folder=F), "another freeze")
    put(overlap_with_the_evaluation="")
    refused("an approval that does not tell about the overlap", lambda: BS.ready("S1", folder=F), "overlap")
    put()
    refused("the thermal policy is only proposed", lambda: BS.ready("S1", folder=F), "thermal", "proposed")
    real, BS._policy_active = BS._policy_active, lambda: True
    refused("no reading of the idle computer", lambda: BS.ready("S1", folder=F), "environment.ps1")
    env = F / "environment"
    env.mkdir()
    from datetime import datetime, timedelta
    reading = lambda k, quiet=True, ago=1: (env / f"{k}.json").write_text(json.dumps({"run_id": k, "quiet": quiet, "read": (datetime.now().astimezone() - timedelta(minutes=ago)).isoformat(timespec="seconds"), "over_the_limit": [] if quiet else ["x"]}), encoding="utf-8")
    reading("S1", quiet=False)
    refused("the computer was not quiet", lambda: BS.ready("S1", folder=F), "not quiet")
    reading("S1", ago=30)
    refused("an old reading", lambda: BS.ready("S1", folder=F), "old")
    reading("S1")
    check("S1 may start", BS.ready("S1", folder=F)["question"], Q["questions"]["S1"]["question"])
    print("one started question, from the first file to the last (prepared results in the place of the pipeline)")
    seen = {}

    class Canned:
        def __init__(self, k, error=None):
            self.k, self.error = k, error
            enc = SimpleNamespace(_vectors={}, encode_seconds=[])
            self.parts, self.session = SimpleNamespace(data=rig.data, retriever=SimpleNamespace(encoder=enc)), SimpleNamespace(events=facts[k]["events"])

        def ask(self, question, *, reference_date):
            seen.update(question=question, day=str(reference_date), state=json.loads((F / "results" / f"{self.k}.json").read_text(encoding="utf-8"))["state"])
            if self.error:
                raise self.error
            return good[self.k]
    real_load = BS._load
    BS._load = lambda q: Canned("S1")
    x = BS.run("S1", folder=F)
    check("the question is noted as started before anything is loaded", seen, {"question": Q["questions"]["S1"]["question"], "day": "2026-09-12", "state": "started"})
    check("the result keeps the two judgements apart", (x["state"], x["operational"], x["outcome"], x["answer"]["status"], x["freeze_sha256"]), ("finished", "works", "unsupported_question", "to be read by a person", BS.sha_of(F / "freeze.json")))
    refused("... and it cannot be started again", lambda: BS.run("S1", folder=F), "once")
    for error in (RuntimeError("the store is locked"), KeyboardInterrupt()):
        (F / "results/S1.json").unlink()
        BS._load = lambda q: Canned("S1", error)
        try:
            BS.run("S1", folder=F)
            check("the error is passed on", "it was swallowed")
        except BaseException as e:
            check(f"{type(error).__name__}: passed on and written down", (e is error, json.loads((F / "results/S1.json").read_text(encoding="utf-8"))["state"]), (True, "failed"))
        refused("... and it counts as sent", lambda: BS.run("S1", folder=F), "once")
    (F / "results/S1.json").unlink()
    (F / "results").rmdir()
    BS._load = real_load

    for k in ("S2", "S3"):
        reading(k)
    refused("S2 before S1 was run", lambda: BS.ready("S2", folder=F, looked_at="S1"), "S1")
    res = F / "results"
    res.mkdir()
    (res / "S1.json").write_text(json.dumps({"state": "finished", "operational": "works"}), encoding="utf-8")
    refused("nobody looked at S1", lambda: BS.ready("S2", folder=F), "looked")
    check("S2 may start after it", BS.ready("S2", folder=F, looked_at="S1")["kind"], "historical, one day")
    refused("a question is never sent twice", lambda: BS.ready("S1", folder=F), "once")
    refused("S3 is not in the approval", lambda: BS.ready("S3", folder=F, looked_at="S2"), "not approved")
    (res / "S1.json").write_text(json.dumps({"state": "started"}), encoding="utf-8")
    refused("S1 began and did not end", lambda: BS.ready("S2", folder=F, looked_at="S1"), "S1")
    (res / "S1.json").write_text(json.dumps({"state": "finished", "operational": "does not work"}), encoding="utf-8")
    refused("S1 did not work: the test is over", lambda: BS.ready("S2", folder=F, looked_at="S1"), "S1")
    refused("an unknown question", lambda: BS.ready("S9", folder=F), "S9")
    (res / "S1.json").unlink()
    (F / "questions.json").write_text((F / "questions.json").read_text(encoding="utf-8").replace("2021?", "2022?"), encoding="utf-8", newline="\n")
    refused("a question was changed after the freeze", lambda: BS.ready("S1", folder=F), "changed", "questions.json")
    BS._policy_active = real

    print("as it stands today")
    refused("the real folder: nothing may start", lambda: BS.ready("S1"), "approval")
    check("the real freeze holds", BS.changed(), [])
    print("PASS" if not bad else f"{bad} FAILED")
    return bad


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
