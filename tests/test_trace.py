"""The local trace (S9): what it records, what it leaves out, and what its checker refuses. Invented traces, a temporary folder. No model.

    python -m tests.test_trace
"""
import copy
import json
import os
import pathlib
import tempfile

from src import trace as T


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1200] + f"\n     want {want!r}"[:900]))

    print("stages")
    t = T.Trace("What was the rule on 1 July 2021?", {"name": "final"})
    check("each trace has its own id", t.data["trace_id"] != T.Trace("q", {}).data["trace_id"])
    check("all twelve stages are listed from the start, as not reached", ([s["stage"] for s in t.data["stages"]], {s["status"] for s in t.data["stages"]}), (list(T.STAGES), {"not_reached"}))
    with t.stage("query_understanding") as s:
        s["found"] = 1
    check("a stage that ran has its time", (t.of("query_understanding")["status"], t.of("query_understanding")["found"], t.of("query_understanding")["seconds"] >= 0), ("ran", 1, True))
    t.note("period_resolution", within="query_understanding", days=1)
    check("a stage that runs inside another says so and claims no time of its own", [t.of("period_resolution")[k] for k in ("status", "seconds", "timed_within")], ["ran", None, "query_understanding"])
    t.skip("reranking", "the configuration has no reranker")
    check("a skipped stage has its reason", (t.of("reranking")["status"], t.of("reranking")["reason"]), ("skipped", "the configuration has no reranker"))
    try:
        with t.stage("retrieval"):
            raise OSError(f"cannot open {pathlib.Path.home()}\\x")
    except OSError:
        pass
    check("a stage that fails is recorded as failed, with its error", (t.of("retrieval")["status"], t.of("retrieval")["error"].startswith("OSError")), ("failed", True))
    try:
        t.note("nonsense", within="retrieval")
        ok = False
    except KeyError:
        ok = True
    check("an unknown stage is refused", ok)

    print("what is left out")
    home, user = str(pathlib.Path.home()), pathlib.Path.home().name
    os.environ["S9_TEST_API_KEY"] = "abc-very-secret-123"
    try:
        x = T.scrub({"error": f"{home}\\models\\x and {home.replace(chr(92), '/')}/y", "deep": [f"user {user}", "key abc-very-secret-123"], str(T.ROOT / "data"): 1})
    finally:
        del os.environ["S9_TEST_API_KEY"]
    text = json.dumps(x)
    check("the home folder, the account name and a secret of the environment", [w in text for w in (home, home.replace("\\", "/"), home.replace("\\", "\\\\"), user, "abc-very-secret")], [False] * 5)
    check("the rest stays", ("models" in text, "/y" in text), (True, True))
    t2 = T.Trace(f"My name is {user}. What was the rule?", {})
    check("the question is kept as it was asked", user in t2.finish({"outcome": None})["question"])

    print("saving")
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        p = t2.save(d)
        got = json.loads(p.read_text(encoding="utf-8"))
        check("one file, named by the id", (p.name, got["trace_id"]), (t2.data["trace_id"] + ".json", t2.data["trace_id"]))
        t2.data["state"] = "running"
        t2.save(d)
        check("saving again replaces it and leaves nothing else", ([x.name for x in d.iterdir()], json.loads(p.read_text(encoding="utf-8"))["state"]), ([p.name], "running"))
    src = pathlib.Path(T.__file__).read_text(encoding="utf-8")
    check("the module knows no network", [w for w in ("requests", "urllib", "http", "socket", "langfuse", "httpx") if f"import {w}" in src.lower() or f"from {w}" in src.lower()], [])

    print("the checker")
    ran = {"status": "ran", "seconds": 0.1}

    def whole(**kw):
        x = T.Trace("q", {"name": "final", "stops_after": "answer"})
        for s in T.STAGES:
            x.of(s).update(ran)
        x.of("retrieval")["searches"] = {"k": {"pool": [{"text_hash": "h1", "entry_ids": ["1::a"]}]}}
        x.of("eligibility")["segments"] = [{"segment_id": "as_of[0]", "search_key": "k"}]
        x.of("reranking")["segments"] = [{"segment_id": "as_of[0]", "search_key": "k", "lists": {"ordinary_evidence": [{"text_hash": "h1"}]}}]
        x.of("evidence_preparation")["cards"] = [{"card_id": "E1", "segment_id": "as_of[0]", "text_hash": "h1", "band": "ordinary", "citations": [{"citation_id": "E1.1", "document_id": 1, "entry_id": "1::a"}]}]
        x.of("evidence_preparation")["can_cite"] = ["E1.1"]
        x.of("sufficiency_and_skipping").update(skipped=None)
        x.of("generation").update(model_called=True, state="completed", raw_output="{}")
        x.of("claim_checking")["decisions"] = [{"field": "claims", "shown": True, "text": "A.", "cites": ["E1.1"]}]
        x.of("final_answer")["written"] = {"model": [{"text": "A.", "sources": ["E1.1"]}], "program": [], "source": []}
        r = {"outcome": "partial", "kind": "answer", "says_something_about_the_circulars": True, "stopped_after": None}
        d = x.finish({**r, **kw.pop("result", {})})
        for path, v in kw.items():
            stage, key = path.split("__")
            next(s for s in d["stages"] if s["stage"] == stage)[key] = v
        return d
    check("a whole trace passes", T.check(whole()), [])
    for name, d in (("a stage that ran after one that failed", whole(retrieval__status="failed")),
                    ("a stage that is missing", (lambda d: {**d, "stages": d["stages"][1:]})(whole())),
                    ("an unknown status", whole(retrieval__status="maybe")),
                    ("a citation of something that was not supplied", whole(final_answer__written={"model": [{"text": "A.", "sources": ["E9.1"]}], "program": [], "source": []})),
                    ("evidence that no search found", whole(evidence_preparation__cards=[{"card_id": "E1", "segment_id": "as_of[0]", "text_hash": "h2", "band": "ordinary", "citations": [{"citation_id": "E1.1", "document_id": 1, "entry_id": "1::a"}]}])),
                    ("evidence of a period that was not asked", whole(evidence_preparation__cards=[{"card_id": "E1", "segment_id": "compare_to[0]", "text_hash": "h1", "band": "ordinary", "citations": [{"citation_id": "E1.1", "document_id": 1, "entry_id": "1::a"}]}])),
                    ("a reranked text that was not in the pool", whole(reranking__segments=[{"segment_id": "as_of[0]", "search_key": "k", "lists": {"ordinary_evidence": [{"text_hash": "h7"}]}}])),
                    ("a sentence given to the model that it did not write", whole(final_answer__written={"model": [{"text": "B.", "sources": ["E1.1"]}], "program": [], "source": []})),
                    ("a technical failure told as a finding", whole(result={"outcome": "runtime_failure", "kind": "technical", "says_something_about_the_circulars": True})),
                    ("a technical failure under the name of missing evidence", whole(result={"outcome": "insufficient_evidence", "kind": "evidence"}, generation__state="failed")),
                    ("a model called for a skipped question", whole(sufficiency_and_skipping__skipped={"code": "nothing_citable"})),
                    ("a failed stage with an ordinary answer", whole(final_answer__status="failed"))):
        check(f"refused: {name}", bool(T.check(d)))
    check("checking changes nothing", (lambda d: (T.check(d), d == copy.deepcopy(d))[1])(whole()))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
