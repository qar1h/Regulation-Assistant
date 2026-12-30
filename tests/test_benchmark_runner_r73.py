"""S8-B r7.3: its runner (`src/generate/benchmark_runner_r73.py`). Ollama, memory and monitoring are faked, the cases are invented: nothing is loaded.

    python -m tests.test_benchmark_runner_r73
"""
import inspect
import json
import sys
import tempfile
from pathlib import Path

from src.generate import answer_build5 as AB5
from src.generate import benchmark_generation as BG
from src.generate import benchmark_monitor as M
from src.generate import benchmark_pins_r71 as PINS71
from src.generate import benchmark_pins_r73 as PINS
from src.generate import benchmark_r7 as R7
from src.generate import benchmark_runner as BR
from src.generate import benchmark_runner_r71 as R71
from src.generate import benchmark_runner_r72 as R72
from src.generate import benchmark_runner_r73 as R73
from tests import r7_fixtures as F
from tests.test_answer_build2 import out
from tests.test_benchmark_runner import WD, Patch, live, mem, refusal
from tests.test_benchmark_runner_r71 import Mon, Watch, load, never, put, sha

R, ID = R73.R, "4B-R73-{}".format
SAID = {"P01": out(("On 20 May 2061, housing finance companies had to lodge the vendor attestation within 45 days of the end of the half-year, and a signed inventory had to accompany it.", "E1.1"), not_answered=["gateway for the signed inventory"]),
        "P02": out(not_answered=["the liquid buffer"])}


class Setup:
    """A scratch folder with two invented cases, a freeze and a pinned authorisation. Only here is anything pinned."""

    def __init__(self, d, auth=None, entry=None):
        self.d = Path(d)
        for c, name in (("P01", "TWO"), ("P02", "BUF")):
            put(self.d / f"{c}.case.json", {**F.CASES[name], "case_id": c})
            put(self.d / f"{c}.expected.json", {"case_id": c})
        self.frozen = self.d / "some_source.py"
        self.frozen.write_text("x = 1\n", encoding="utf-8")
        freeze = put(self.d / "freeze.json", {"files": {str(self.frozen): sha(self.frozen)}})
        self.base = [(R, "RUNS", self.d / "runs"), (R, "FREEZE", freeze), (R, "CASES", {"P": self.d})]
        with Patch(*self.base):
            self.auth = {**R.draft("test", ("P01", "P02")), "status": "approved", **(auth or {})}
        for r in self.auth["runs"]:
            r.update(entry or {})
        self.file = put(self.d / "authorisation.json", self.auth)
        self.pins = (PINS, "PINS", ({"id": "test", "file": self.file, "sha256": BG._sha(self.auth)},))


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:800]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)

    print("what it is")
    check("only the four fresh cases have a run id", [x for x in (ID("B09"), "4B-R72-P01", ID("B01"), ID("N01"), ID("N08"), ID("P05"), "4B-R71-P01", "4B-R7-P01", "", None) if "is not an r7.3 run" not in refusal(lambda: R.request(x))], [])
    check("nothing is approved", (PINS.PINS, ["not authorised" in refusal(lambda: R.run(ID(c))) for c in R.ORDER]), ((), [True] * 4))
    check("the command says refused", R.main(["run", "--run", ID("P01")]), 2)
    check("no case file exists yet, and the runner says so", "no case file" in refusal(lambda: R.request(ID("P01"))))
    check("contract: that of r7.1, with the two corrected parts", {k: (v, R.VERSIONS[k]) for k, v in R71.VERSIONS.items() if R.VERSIONS[k] != v}, {"claim_check": ("s8-claim-check-2", "s8-claim-check-4"), "answer_build": ("s8-answer-3", "s8-answer-5")})
    check("model, settings and allowances are those of r7.1", (R.MODEL, R.BG is R71.BG, R.BR is R71.BR), (R71.MODEL, True, True))

    print("the older runner is as it was")
    check("r7.1 keeps its versions, folders and pins", (R71.VERSIONS["answer_build"], R71.HOME.name, R71.CONFIGURATION, R71.P is PINS71, R71.RUNNER_VERSION), ("s8-answer-3", "r7.1", "R7.1", True, "s8b-runner-r71-1"))
    check("so does r7.2", ({k: R72.R.VERSIONS[k] for k in ("claim_check", "answer_build")}, R72.R.HOME.name, R72.R.CONFIGURATION, R72.R.RUNNER_VERSION, R72.P.PINS), ({"claim_check": "s8-claim-check-3", "answer_build": "s8-answer-4"}, "r7.2", "R7.2", "s8b-runner-r72-1", ()))
    check("and does not know the new ids", "is not an r7.1 run" in refusal(lambda: R71.request(ID("P01"))))
    same = [n for n in ("run", "verify", "after", "checked", "authorised", "may_follow", "request_problems", "request", "stages", "save_stages") if inspect.getsource(getattr(R, n)) != inspect.getsource(getattr(R71, n))]
    check("running, checking and recording are the r7.1 functions", same, [])

    print("requests")
    with tempfile.TemporaryDirectory() as d:
        s = Setup(d)
        with Patch(*s.base):
            q = R.request(ID("P01"))
            with Patch((R71, "CASES", {"P": s.d})):
                old = R71.request("4B-R71-P01")
        check("the same request as r7.1 makes of the same case, byte for byte", json.dumps(R.body(q)) == json.dumps(R71.body(old)))
        with Patch((R72.R, "CASES", {"P": s.d})):
            check("and as r7.2 makes of it", json.dumps(R72.R.body(R72.R.request("4B-R72-P01"))) == json.dumps(R.body(q)))
        check("the drafted approval names this revision", (s.auth["format"], [x["run_id"] for x in s.auth["runs"]], s.auth["contract"], "r71" in json.dumps(s.auth)), ("s8b-r73-authorisation-1", [ID("P01"), ID("P02")], R.VERSIONS, False))
        check("the stages are built by the corrected construction", (lambda x: (x["answer"]["answer_build"], x["checks"]["claim_check"], x["status"]["temporal_certainty"]["state"], x["status"]["status"]))(R.stages(q["evidence"], {"text": SAID["P01"], "done_reason": "stop"})),
              (AB5.BUILD5_VERSION, "s8-claim-check-4", "established", "partly_answered"))
        with Patch(*s.base):
            bad = refusal(lambda: (put(s.d / "P01.case.json", {**F.CASES["TWO"], "case_id": "P02"}), R.request(ID("P01")))[1])
        check("a file with another case is refused", "file_name_differs_from_the_case" in bad)

    print("saved responses of r7.1 through the stages")
    for c in ("B09", "N01", "N05", "B01"):
        e, a = (BR._json(R71.RUNS / f"4B-R71-{c}_{n}.json") for n in ("request", "response"))
        x = R.stages(e["evidence"], a)
        check(f"{c}: every record, the raw text kept, no added sentence without a source", (set(x), x["proposed"]["raw_text"] == a["text"], [t for t in x["provenance"]["without_a_source"] if t != R7.AB2.AB.COLLECTION]), (set(R.STAGES), True, []))

    print("run and verify: pinned here only, with a faked model")
    env = BR.environment(R.MODEL)
    calls, st = {"load": [], "chat": [], "unload": []}, {}

    def chat(messages, num_ctx, trouble=None, model=None, format=None):
        b = BG.chat_body(messages, num_ctx, model=model, format=format)
        calls["chat"].append(b)
        c = next(c for c in SAID if R.request(ID(c))["messages"] == messages)
        return {**R7.saved("N01")[1], "text": SAID[c], "prompt_eval_count": R.request(ID(c))["prompt_tokens"], "request_fields": {"body_sha256": BG._sha(b)}, "done_reason": "stop", "request_sent_at": 0.0, "ttft_s": 1.0}
    fakes = [(BR, "live_identity", lambda e: live(env)), (BR, "other_models", lambda: []), (BG, "memory", lambda: st["mem"]),
             (BG, "load", lambda n, tag=None: calls["load"].append((tag, n)) or {"wall_s": 1.0, "ollama_ps": f"qwen3 {n} x"}), (BG, "chat", chat), (BG, "unload", lambda tag=None: calls["unload"].append(tag)),
             (BG, "Watchdog", Watch), (BG, "Monitor", Mon), (BG, "ps", lambda: {}), (BG, "ollama_processes", lambda: []), (BG, "wait_unloaded", lambda: {"unloaded": True, "seconds": 0}),
             (BG, "RECOVERY_S", 0), (M, "power", lambda: {"source": st["power"]})]

    def go(then=None, script=None, before=None, **k):
        st.update({"mem": mem(16000, 20000), "power": "mains", **k})
        [v.clear() for v in calls.values()]
        WD.script = script
        with tempfile.TemporaryDirectory() as d:
            s = Setup(d)
            with Patch(*s.base, s.pins, *fakes):
                if before:
                    before(s)
                why = refusal(lambda: R.run(ID("P01")))
                files = {p.stem.split("_", 1)[1] for p in (s.d / "runs").glob("*.json")}
                more = then(s) if then else None
        WD.script = None
        return why, files, more

    def full(s):
        v = R.verify(ID("P01"))
        rec, again = load(R.RUNS / f"{ID('P01')}_run.json"), refusal(lambda: R.run(ID("P01")))
        nxt = refusal(lambda: R.run(ID("P02")))
        return v, rec, again, nxt, R.verify(ID("P02"))
    why, files, (v, rec, again, nxt, v2) = go(full)
    check("every record is written", (why, files), ("", set(R.RECORDS)))
    check("all checks after the run hold", (v[0], [k for k, x in v[1].items() if x is not True]), (True, []))
    check("the run names revision, runner, contract and authorisation", (rec["configuration"], rec["runner_version"], rec["contract"], rec["authorisation"]["id"]), ("R7.3", "s8b-runner-r73-1", R.VERSIONS, "test"))
    check("one question for each run; no second attempt; the next one may follow", (len(calls["chat"]), "exists" in again, nxt, v2[0]), (2, True, "", True))
    why, files, got = go(lambda s: (R.verify(ID("P01"))[0], refusal(lambda: R.run(ID("P02")))), script="load")
    check("a safety stop at the load asks nothing and stops the series", (len(calls["chat"]), got[0], bool(got[1])), (0, False, True))
    for name, k, word in (("on battery", {"power": "battery"}, "mains"), ("with too little commit", {"mem": mem(16000, 7499)}, "commit"), ("after a frozen file changed", {"before": lambda s: s.frozen.write_text("x = 2\n", encoding="utf-8")}, "frozen files"),
                          ("after a case was changed", {"before": lambda s: put(s.d / "P01.case.json", {**F.CASES["PAD"], "case_id": "P01"})}, "not the authorised one"), ("without a file of expected answers", {"before": lambda s: (s.d / "P01.expected.json").unlink()}, "expected answers is missing")):
        why, files, _ = go(**k)
        check(f"refused {name}, nothing loaded or written", (word in why, calls["load"], files), (True, [], set()))
    with Patch((R, "stages", never)):
        try:
            go()
            hidden = True
        except AssertionError:
            hidden = False
        check("an error in the stages is not hidden, and the model was unloaded", (hidden, R.MODEL in calls["unload"]), (False, True))
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
