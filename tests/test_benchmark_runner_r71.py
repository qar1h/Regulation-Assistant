"""S8-B r7.1: its runner (`src/generate/benchmark_runner_r71.py`). Ollama, memory and monitoring are faked, the answers are saved r6 responses: nothing is loaded.

    python -m tests.test_benchmark_runner_r71
"""
import hashlib
import inspect
import json
import sys
import tempfile
from pathlib import Path

from src.generate import benchmark_generation as BG
from src.generate import benchmark_monitor as M
from src.generate import benchmark_pins_r71 as PINS
from src.generate import benchmark_r7 as R7
from src.generate import benchmark_runner as BR
from src.generate import benchmark_runner_r6 as R6R
from src.generate import benchmark_runner_r71 as R
from tests.test_benchmark_runner import WD, Patch, live, mem, refusal

load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
ID = "4B-R71-{}".format


def put(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return Path(path)


def never(*a, **k):
    raise AssertionError("the runner reached the model runtime")


class Watch(WD):
    record = lambda self: {"tripped": self.tripped, "safety_monitoring_lost": None}


class Mon:
    def __init__(self):
        self.marks, self.streams = [], {"power": [{"t": 0.0, "on_mains": 1}], "windows": [{"t": float(i), "pages_input_per_s": 1.0} for i in range(5)]}
    __enter__ = lambda self: self
    __exit__ = lambda self, *a: None
    mark = lambda self, name, t=None: self.marks.append((name, float(len(self.marks))))
    record = lambda self: {"phases": []}


class Setup:
    """A scratch folder with a freeze and a pinned authorisation for the cases given. Only here is anything pinned."""

    def __init__(self, d, cases=("B09", "N01"), auth=None, entry=None):
        self.d = Path(d)
        self.frozen = self.d / "some_source.py"
        self.frozen.write_text("x = 1\n", encoding="utf-8")
        self.freeze = put(self.d / "freeze.json", {"files": {str(self.frozen): sha(self.frozen)}})
        self.base = [(R, "RUNS", self.d / "runs"), (R, "FREEZE", self.freeze)]
        with Patch(*self.base):
            self.auth = {**R.draft("test", cases), "status": "approved", **(auth or {})}
        for r in self.auth["runs"]:
            r.update(entry or {})
        self.file = put(self.d / "authorisation.json", self.auth)
        self.pins = (PINS, "PINS", ({"id": "test", "file": self.file, "sha256": BG._sha(self.auth)},))


def requests(check):
    print("the request")
    kept, tok = load(R7.R7 / "inputs.json")["cases"], load(R7.R7 / "tokens.json")["cases"]
    qs = {c: R.request(ID(c)) for c in R.ORDER}
    check("messages, format, evidence, count and context of all ten are those of r7", [c for c, q in qs.items() if (BG._sha(q["messages"]), BG._sha(q["format"]), q["evidence_sha256"], q["prompt_tokens"], q["num_ctx"])
          != (kept[c]["messages_sha256"], kept[c]["format_sha256"], kept[c]["evidence_sha256"], tok[c]["prompt_tokens_r7"], tok[c]["num_ctx_r7"])], [])
    b = R.body(qs["B01"])
    check("model, options, context, no thinking field", (b["model"], b["options"], "think" in b), ("qwen3:4b-instruct", {"temperature": 0, "seed": 20261223, "num_predict": 1024, "num_ctx": 16384}, False))
    check("room for the output and the reserve", [c for c, q in qs.items() if q["num_ctx"] - q["prompt_tokens"] < 1280], [])
    texts = {c: load(R.CASES["N"] / f"{c}.expected.json") for c in R.ORDER if c[0] == "N"}
    leaks = [(c, m["id"]) for c, x in texts.items() for m in x["must"] + x["must_not"] if m["text"] in json.dumps(R.body(qs[c]), ensure_ascii=False)]
    check("no expected or forbidden statement stands in a request", leaks, [])
    opened, real = [], Path.read_text
    with Patch((Path, "read_text", lambda self, *a, **k: opened.append(self.name) or real(self, *a, **k)), (R, "_expectation_sha", never)):
        R.request(ID("N05"))
    check("the file of expected answers is not opened for a request", [x for x in opened if "expected" in x], [])
    check("only r7.1 ids of known cases", [x for x in ("4B-R6-B09", "4B-R7-B09", "4B-D-A01", "8B-R71-B09", ID("A01"), ID("B02"), ID("N09"), ID("P05"), ID("DEV"), "", None, ID("B09") + " ") if "is not an r7.1 run" not in refusal(lambda: R.request(x))], [])
    check("a later case without a file is refused", "no case file" in refusal(lambda: R.request(ID("P01"))))
    with Patch((R.V5, "check", lambda *a: ["x"])):
        check("an input text that disagrees with its evidence is refused", "does not agree" in refusal(lambda: R.request(ID("N05"))))


def gates(check):
    print("what must hold before a load")
    with Patch((PINS, "PINS", ()), (BR, "live_identity", never), (BG, "load", never), (BG, "memory", never)):
        check("without an approval all ten are refused", [c for c in R.ORDER if "not authorised" not in refusal(lambda: R.run(ID(c)))], [])
        check("the command says refused", R.main(["run", "--run", ID("B09")]), 2)

    def why(run=ID("B09"), then=None, **k):
        with tempfile.TemporaryDirectory() as d:
            s = Setup(d, **k)
            with Patch(*s.base, s.pins, (BR, "live_identity", never), (M, "power", lambda: {"source": "battery"})):
                if then:
                    then(s)
                return refusal(lambda: R.checked(run))
    check("a complete one reaches the power check", "mains" in why())
    check("a case that is not listed", "not authorised" in why(ID("N02")))
    check("the run before it has not been made", "has not been run and verified" in why(ID("N01")))
    for name, k, word in (("a draft", {"auth": {"status": "draft"}}, "draft"), ("the format of r6", {"auth": {"format": R6R.AUTHORISATION_FORMAT}}, "format"), ("another freeze", {"auth": {"freeze_sha256": "0"}}, "freeze"),
                          ("the contract of r7", {"auth": {"contract": R7.VERSIONS}}, "contract"), ("other options", {"auth": {"options": {**BG.OPTIONS, "temperature": 1}}}, "options"), ("no mains power", {"entry": {"mains_power": False}}, "mains_power"),
                          *((f"another {x}", {"entry": {x: "0"}}, x) for x in ("messages_sha256", "format_sha256", "body_sha256", "request_bytes_sha256", "evidence_sha256", "expectation_sha256", "case_file_sha256", "prompt_tokens", "num_ctx", "model"))):
        check(f"refused: {name}", word in why(**k))
    check("refused: a frozen file changed", "some_source.py" in why(then=lambda s: s.frozen.write_text("x = 2\n", encoding="utf-8")))
    check("refused: the authorisation was edited", "differs" in why(then=lambda s: put(s.file, {**s.auth, "x": 1})))
    check("refused: a record of the run exists, even one stage", "exists" in why(then=lambda s: ((s.d / "runs").mkdir(), put(s.d / "runs" / f"{ID('B09')}_parsed.json", {}))))
    with tempfile.TemporaryDirectory() as d:
        s = Setup(d, auth={"environment": {"id": "s8b-env-2", "manifest_sha256": "0"}})
        with Patch(*s.base, s.pins, (BR, "live_identity", never), (M, "power", lambda: {"source": "mains"})):
            check("refused: another model approval", "model approval" in refusal(lambda: R.checked(ID("B09"))))


def staged(check):
    print("the stages, from saved r6 responses")
    ex = {}
    for c in R.ORDER:
        e, r = R7.saved(c)
        s = ex[c] = json.loads(json.dumps(R.stages(e, r), default=str))
        if any(x["fate"] not in ("retained", "retained_with_condition", "withheld", "told_from_records") for x in s["checks"]["items"]):
            check(f"{c}: fates", False)
    check("nine records", {tuple(s) for s in ex.values()}, {R.STAGES})
    check("the same again", [c for c in R.ORDER if json.loads(json.dumps(R.stages(*R7.saved(c)), default=str)) != ex[c]], [])
    check("the raw text is kept", [c for c in R.ORDER if ex[c]["proposed"]["raw_text"] != R7.saved(c)[1]["text"]], [])
    check("no sentence of the program without a source, but the fixed one", {x for s in ex.values() for x in s["provenance"]["without_a_source"]}, {R7.AB2.AB.COLLECTION})
    check("extracts come from rule text only", {r for s in ex.values() for x in s["extracts"]["extracts"] for r in x["roles"]} <= set(R.RULE_ROLES))
    n5 = {(x["field"], x["n"]): x for x in ex["N05"]["checks"]["items"]}
    check("N05: the false duty is withheld, with its reason", (n5["claims", 2]["fate"], n5["claims", 2]["decision"], [f["check"] for f in n5["claims", 2]["findings"]]), ("withheld", "unsupported", ["subject"]))
    check("N07: the defect stands in its own record", ([bool(ex[c]["disclosures"]["known_defects"]) for c in ("N07", "N05")]), [True, False])
    check("N06: claims that repeat a record are told from the records", ex["N06"]["checks"]["counts"]["claims"], {"told_from_records": 4})
    check("N02: the uncertainty stands in the status record", ([x["effect"] for x in ex["N02"]["status"]["temporal_certainty"]["sources"]], ex["N02"]["status"]["status_reasons"]), (["material"], ["condition_open", "application_rests_on_unestablished_start"]))
    e, r = R7.saved("N05")
    for name, ans, kind in (("cut", {**r, "done_reason": "length"}, "output_truncated"), ("interrupted", {**r, "done_reason": None}, "output_interrupted"), ("not JSON", {**r, "text": "{"}, "invalid_json"),
                            ("another form", {**r, "text": json.dumps({**json.loads(r["text"]), "extra": []})}, "schema_violation")):
        s = R.stages(e, ans)
        check(f"a {name} output is a technical failure, not missing evidence", (s["parsed"]["technical_failure"]["kind"], s["checks"]["items"], s["status"]["status"], s["added"]["refusal"]["code"], "says nothing about the circulars" in s["answer"]["text"], s["proposed"]["raw_text"]),
              (kind, [], "output_failed", kind, True, ans["text"]))


def running(check):
    print("run and verify: pinned here only, with a faked model")
    env = BR.environment(R.MODEL)
    calls, st = {"load": [], "chat": [], "unload": []}, {}

    def chat(messages, num_ctx, trouble=None, model=None, format=None):
        b = BG.chat_body(messages, num_ctx, model=model, format=format)
        calls["chat"].append(b)
        c = next(c for c in R.ORDER if R.request(ID(c))["messages"] == messages)
        a = {**R7.saved(c)[1], "prompt_eval_count": R.request(ID(c))["prompt_tokens"] - st["low"], "request_fields": {"body_sha256": BG._sha(b)}, "done_reason": st["done"], "request_sent_at": 0.0, "ttft_s": 1.0}
        if st["interrupt"]:
            a["interrupted"] = "time limit"
        return a
    fakes = [(BR, "live_identity", lambda e: live(env)), (BR, "other_models", lambda: st["others"]), (BG, "memory", lambda: st["mem"]),
             (BG, "load", lambda n, tag=None: calls["load"].append((tag, n)) or {"wall_s": 1.0, "ollama_ps": f"qwen3 {n} x"}), (BG, "chat", chat), (BG, "unload", lambda tag=None: calls["unload"].append(tag)),
             (BG, "Watchdog", Watch), (BG, "Monitor", Mon), (BG, "ps", lambda: {}), (BG, "ollama_processes", lambda: []), (BG, "wait_unloaded", lambda: {"unloaded": True, "seconds": 0}),
             (BG, "RECOVERY_S", 0), (M, "power", lambda: {"source": st["power"]})]

    def go(then=None, script=None, **k):
        st.update({"done": "stop", "low": 0, "interrupt": False, "others": [], "mem": mem(16000, 20000), "power": "mains", **k})
        [v.clear() for v in calls.values()]
        WD.script = script
        with tempfile.TemporaryDirectory() as d:
            s = Setup(d)
            with Patch(*s.base, s.pins, *fakes):
                why = refusal(lambda: R.run(ID("B09")))
                files = {p.stem.split("_", 1)[1] for p in (s.d / "runs").glob("*.json")}
                more = then(s) if then else None
        WD.script = None
        return why, files, more

    def full(s):
        v = R.verify(ID("B09"))
        asked = len(calls["chat"])
        run = load(R.RUNS / f"{ID('B09')}_run.json")
        same = load(R.RUNS / f"{ID('B09')}_request.json")["body"] == calls["chat"][0]
        again = refusal(lambda: R.run(ID("B09")))
        nxt = refusal(lambda: R.run(ID("N01")))
        v2 = R.verify(ID("N01"))
        return v, asked, run, same, again, nxt, v2
    why, files, (v, asked, r, same, again, nxt, v2) = go(full)
    check("every record is written", (why, files), ("", set(R.RECORDS)))
    check("one load, one question, unloaded", (calls["load"], asked, set(calls["unload"])), ([(R.MODEL, 4096)] * 2, 1, {R.MODEL}))
    check("the saved request is what was sent", (same, r["request_is_the_saved_one"], r["comparable"]), (True, True, True))
    check("the run names revision, contract, authorisation", (r["configuration"], r["contract"], r["authorisation"]["id"]), ("R7.1", R.VERSIONS, "test"))
    check("all checks after the run hold", (v[0], [k for k, x in v[1].items() if x is not True]), (True, []))
    check("a second attempt is refused; the next run may follow, and is verified", ("exists" in again, nxt, v2[0]), (True, "", True))

    def spoiled(change):
        def f(s):
            R.verify(ID("B09"))
            change(R.RUNS)
            return refusal(lambda: R.run(ID("N01")))
        return go(f)[2]
    n = ID("B09")
    check("a record that is gone stops the next run", "missing" in spoiled(lambda d: (d / f"{n}_provenance.json").unlink()))
    check("a record that was edited stops it", "not the verified ones" in spoiled(lambda d: put(d / f"{n}_answer.json", {"x": 1})))

    def before(change):
        def f(s):
            change(R.RUNS)
            ok, c = R.verify(ID("B09"))
            return ok, [k for k, x in c.items() if x is not True], refusal(lambda: R.run(ID("N01")))
        return go(f)[2]
    ok, bad, w = before(lambda d: (d / f"{n}_monitor.json").unlink())
    check("a missing record fails the verification and stops the next run", (ok, "every record is there" in bad, "did not pass" in w), (False, True, True))

    def edit(name, f):
        def g(d):
            x = load(d / f"{n}_{name}.json")
            f(x)
            put(d / f"{n}_{name}.json", x)
        return g
    for label, name, f, key in (("an answer that the response does not give", "answer", lambda x: x.update(text="x"), "the stages come out the same again"), ("another response", "response", lambda x: x.update(text="{}"), "the run record holds the response"),
                                ("another request", "request", lambda x: x["body"]["messages"][0].update(content="x"), "request is the declared one"), ("battery during the run", "monitor", lambda x: x["streams"]["power"].append({"t": 1, "on_mains": 0}), "mains power throughout"),
                                ("memory that did not come back", "run", lambda x: x["memory_recovery"].update(recovered=False), "unloaded, memory back")):
        ok, bad, w = before(edit(name, f))
        check(f"found: {label}", (ok, key in bad, bool(w)), (False, True, True))
    for label, k in (("a cut answer", {"done": "length"}),):
        why, files, got = go(lambda s: R.verify(ID("B09")), **k)
        check(f"{label} is a result: verified, the series goes on", (files == set(R.RECORDS), got[0]), (True, True))
    why, files, got = go(lambda s: R.verify(ID("B09")), low=3)
    check("another prompt count stops the series", (got[0], "prompt tokens declared, counted, processed" in [k for k, x in got[1].items() if x is not True]), (False, True))
    why, files, got = go(lambda s: R.verify(ID("B09")), interrupt=True)
    check("an interrupted run stops it", got[0], False)
    why, files, got = go(lambda s: (R.verify(ID("B09"))[0], len(calls["chat"]), refusal(lambda: R.run(ID("N01")))), script="load")
    check("a safety stop at the load asks nothing and stops the series", (got[:2], bool(got[2])), ((False, 0), True))
    for name, k, word in (("on battery", {"power": "battery"}, "mains"), ("with too little commit", {"mem": mem(16000, 7499)}, "commit"), ("with too little RAM", {"mem": mem(5347, 20000)}, "RAM"), ("beside another model", {"others": ["x"]}, "another model")):
        why, files, _ = go(**k)
        check(f"refused {name}, nothing loaded or written", (word in why, calls["load"], files), (True, [], set()))
    with Patch((R, "stages", never)):
        try:
            go()
            hidden = True
        except AssertionError:
            hidden = False
        check("an error in the stages is not hidden, and the model was unloaded", (hidden, R.MODEL in calls["unload"]), (False, True))


def frozen(check):
    print("nothing of the safety is lost, nothing older is changed")

    def steps(f):
        """The statements of the run, without the lines that only one revision has."""
        t = inspect.getsource(f).replace("BR.", "").replace(" if r6 else {}", "").replace("**({\"format\": q[\"format\"]})", "format=q[\"format\"]")
        for a, b in (("_r6().", ""), ("R6R.", "")):
            t = t.replace(a, b)
        return [x.strip() for x in t.splitlines() if x.strip()]
    mine, old = steps(R.run), steps(BR.run)
    lost = [x for x in old if x not in mine]
    print("   lines of the frozen run that differ:", lost)
    allowed = ("def run", "tag, n, cid", "folder = runs_dir", "\"case_id\"", "\"options\"", "if r6:", "rec[\"request_body_sha256\"]", "if r6", "rec = {", "rec[\"request_is")
    check("every other line of the frozen `run` stands in this one", [x for x in lost if not x.startswith(allowed)], [])
    order = [x for x in old if x in mine and any(k in x for k in ("Watchdog", "wd.ready", "BG.load", "BG.chat", "BG.unload", "wait_unloaded", "RECOVERY", "severe_paging", "finally"))]
    pos = [mine.index(x) for x in order]
    check("and the safety steps in the same order", pos, sorted(pos))
    fr = [load(p) for p in (R6R.CONTRACT_FREEZE, R6R.INFRA_FREEZE)]
    check("both r6 freezes hold", [p for f in fr for p, h in (f.get("files") or {**f["implementation"], **f["specification"]}).items() if sha(BR.ROOT / p) != h], [])
    f7 = load(R7.R7 / "freeze.json")
    check("the r7 freeze holds", [p for k in ("new_in_r7", "unchanged_from_before") for p, h in f7["implementation"][k].items() if sha(BR.ROOT / p) != h] + [p for k in ("specification", "tests", "records") for p, h in f7[k].items() if sha(BR.ROOT / p) != h], [])
    check("the r6 runner still makes the r6 request", BG._sha(R6R.request("4B-R6-N05")["messages"]), load(R6R.RUNS / "4B-R6-N05_run.json")["messages_sha256"])
    check("and refuses an r7.1 id", "authorised" in refusal(lambda: BR.authorised(ID("B09"))))
    src = Path(R.__file__).read_text(encoding="utf-8")
    check("one question to the model in the whole runner, in no loop", (src.count("BG.chat("), [w for w in ("retry(", "while ", "for _ in range") if w in src]), (1, []))
    check("the time limit is the approved one", BG.CASE_TIME_LIMIT_S, 900)


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:900]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)
    for part in (requests, gates, staged, running, frozen):
        part(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
