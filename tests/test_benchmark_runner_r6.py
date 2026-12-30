"""S8-B: the runner for the frozen r6 contract. Ollama, memory and monitoring are faked: nothing is loaded.

    python -m tests.test_benchmark_runner_r6
"""
import copy
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from src.generate import answer_contract as CT
from src.generate import benchmark_generation as BG
from src.generate import benchmark_monitor as M
from src.generate import benchmark_runner as BR
from src.generate import benchmark_runner_r6 as R
from src.generate import benchmark_pins_r6 as PINS
from tests import loader_fixtures as F
from tests.test_benchmark_runner import FOUR, WD, Mon, Patch, live, mem, refusal

load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def put(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return path


def never(*a, **k):
    raise AssertionError("the runner reached the model runtime")


def output(claims=(), limits=(), missing=(), conflicts=()):
    return json.dumps({"claims": [{"cites": c, "text": t} for c, t in claims], "conflicts": [{"cites": c, "text": t} for c, t in conflicts], "limits": list(limits), "not_answered": list(missing)})


def answer(text, done="stop", **k):
    return {"text": text, "thinking_text": "", "interrupted": None, "ttft_s": 1.0, "request_sent_at": 0.0, "eval_count": 3, "wall_total_s": 2.0, "done_reason": done,
            "stopped_at_time_limit": False, "reached_output_limit": done == "length", "streamed_pieces": 1, "final_chunk": {"done": True}, **k}


def refusals(check):
    print("without an approval nothing runs")
    print("   pinned at present:", [p["id"] for p in PINS.PINS] or "nothing")
    with Patch((PINS, "PINS", ()), (BR, "live_identity", never), (BG, "load", never), (BG, "chat", never), (BG, "memory", never)):
        ids = [f"4B-R6-B{i:02}" for i in range(1, 12)] + [f"4B-R6-A{i:02}" for i in range(1, 11)] + [f"4B-R6-N{i:02}" for i in range(1, 9)]
        check("every r6 run is refused before anything touches the runtime", [x for x in ids if "not authorised" not in refusal(lambda: BR.run(x))], [])
        check("no other form of id is an r6 run", [x for x in ("8B-R6-B09", "14B-R6-B09", "4B-R6-X01", "4B-R6-", "4B-E-A01", "4B-R6-B09 ") if not refusal(lambda: BR.run(x))], [])
        check("a run writes only to the r6 folder", (BR.runs_dir("4B-R6-B09"), BR.runs_dir("4B-D-B09")), (R.RUNS, BR.RUNS_D))
        check("the command says refused", BR.main(["run", "--run", "4B-R6-B09"]), 2)
        check("the old deterministic assessment is not for r6", BR.main(["assess", "--run", "4B-R6-B09"]), 2)


def requests(check):
    print("the request is the frozen one")
    frozen = {**load(R.R6 / "inputs.json")["cases"], **load(R.R6 / "acceptance_inputs.json")["cases"]}
    tok = load(R.R6 / "tokens.json")["cases"]
    bad = []
    for cid, c in frozen.items():
        q = R.request(f"4B-R6-{cid}")
        if (BG._sha(q["messages"]), BG._sha(q["format"]), q["prompt_tokens"], q["num_ctx"]) != (c["messages_sha256"], c["format_sha256"], tok[cid]["prompt_tokens"], tok[cid]["num_ctx"]):
            bad.append(cid)
    check("messages, format, count and context of all 21 stored inputs", (len(frozen), bad), (21, []))
    check("model, contract and options", (q["model"], q["contract"]["answer_schema"], q["contract"]["prompt"], q["options"], q["production_eligible"]), (FOUR, "s8b-answer-schema-2", "s8b-prompt-5", {"temperature": 0, "seed": 20261223, "num_predict": 1024}, False))
    check("the 14B original keeps its own fixed format", BG.chat_body([], 4096)["format"], BG.ANSWER_SCHEMA)
    b = BG.chat_body(q["messages"], q["num_ctx"], model=FOUR, format=q["format"])
    check("the body sent: this format, the approved options, the context", (b["format"] == q["format"], b["options"], b["model"], b["stream"], "think" in b), (True, {**BG.OPTIONS, "num_ctx": q["num_ctx"]}, FOUR, True, False))
    with tempfile.TemporaryDirectory() as d, Patch((R, "CASES", Path(d))):
        check("an independent case that is not there is refused", "no case file" in refusal(lambda: R.request("4B-R6-N01")))
        c = put(Path(d) / "N01.case.json", {**F.case(), "case_id": "N01"})
        q = R.request("4B-R6-N01")
        check("a loaded case gives the same kind of request", (q["case_id"], q["messages"][0]["content"] == CT.SYSTEM_PROMPT, q["case_file_sha256"], q["num_ctx"]), ("N01", True, sha(c), 4096))
        check("its evidence stays with it for the checks after the run", set(q["evidence"]), {"generation_input", "scope_labels", "relation_labels", "record_names", "view"})
        put(c, {**F.case(), "case_id": "N02"})
        check("a file that holds another case is refused", "N02" in refusal(lambda: R.request("4B-R6-N01")))
        put(c, {**F.case(), "case_id": "N01", "surprise": 1})
        check("an invalid case is refused with the loader's reasons", "surprise" in refusal(lambda: R.request("4B-R6-N01")))


class Setup:
    """A scratch folder with one case, a pinned authorisation and a freeze record. Only here is anything pinned."""

    def __init__(self, d, ids=("N01",), change=None, entry=None, auth=None):
        self.d = Path(d)
        for i in ids:
            put(self.d / f"{i}.case.json", {**F.case(), "case_id": i})
            put(self.d / f"{i}.expected.json", {**F.expectation(), "case_id": i})
        put(self.d / "blocked.json", {"blocked": {}})
        self.frozen = self.d / "some_source.py"
        self.frozen.write_text("x = 1\n", encoding="utf-8")
        self.freeze = put(self.d / "freeze.json", {"freeze_id": "test", "files": {str(self.frozen): sha(self.frozen)}})
        self.base = [(R, "CASES", self.d), (R, "RUNS", self.d / "runs"), (R, "BLOCKED", self.d / "blocked.json"), (R, "INFRA_FREEZE", self.freeze)]
        with Patch(*self.base):
            self.auth = {**R.draft([f"4B-R6-{i}" for i in ids], "test"), "status": "approved", **(auth or {})}
        for r in self.auth["runs"]:
            r.update(entry or {})
        self.file = put(self.d / "authorisation.json", self.auth)
        self.pins = (PINS, "PINS", ({"id": "test", "file": self.file, "sha256": BG._sha(self.auth)},))


def gates(check):
    print("what a pinned authorisation must hold")

    def why(run="4B-R6-N01", then=None, **k):
        with tempfile.TemporaryDirectory() as d:
            s = Setup(d, **k)
            if then:
                then(s)
            with Patch(*s.base, s.pins, (BR, "live_identity", never), (M, "power", lambda: {"source": "battery", "battery_pct": 5})):
                return refusal(lambda: BR.checked(run))
    check("a complete one reaches the power check", "mains" in why())
    check("a draft is not an authorisation", "draft" in why(auth={"status": "draft"}))
    check("another run is not covered", "not authorised" in why("4B-R6-N02"))
    for name, k, word in (("without mains power as a condition", {"entry": {"mains_power": False}}, "mains_power"), ("for other messages", {"entry": {"messages_sha256": "0"}}, "messages"),
                          ("for another output format", {"entry": {"format_sha256": "0"}}, "format"), ("for another context", {"entry": {"num_ctx": 8192}}, "num_ctx"),
                          ("for another case file", {"entry": {"case_file_sha256": "0"}}, "case_file"), ("for other evidence", {"entry": {"generation_input_sha256": "0"}}, "generation_input"),
                          ("with a model's thinking on", {"entry": {"think": True}}, "think"), ("for another contract", {"auth": {"contract_freeze_sha256": "0"}}, "contract"),
                          ("for another infrastructure", {"auth": {"infrastructure_freeze_sha256": "0"}}, "infrastructure"), ("of another kind", {"auth": {"format": "x"}}, "format")):
        w = why(**k)
        check(f"refused {name}", word in w and "mains;" not in w)
    check("refused when a frozen source file changed", "some_source.py" in why(then=lambda s: s.frozen.write_text("x = 2\n", encoding="utf-8")))
    check("refused when the case file changed after approval", "case_file" in why(then=lambda s: put(s.d / "N01.case.json", {**F.case(q=F.question(text="What cash float applied to all NBFCs on 5 June 2042?")), "case_id": "N01"})))
    check("refused when the expected answer changed after approval", "expectation" in why(then=lambda s: put(s.d / "N01.expected.json", {"x": 1})))
    check("refused when the authorisation was edited", "differs" in why(then=lambda s: put(s.file, {**s.auth, "x": 1})))
    check("refused when the case is blocked by the scope review", "blocked" in why(then=lambda s: put(s.d / "blocked.json", {"blocked": {"N01": "test"}})))
    check("refused when there is no record of blocked cases", "blocked" in why(then=lambda s: (s.d / "blocked.json").unlink()))
    with tempfile.TemporaryDirectory() as d, Patch(*Setup(d).base):
        x = R.draft(["4B-R6-N01"], "t")
        check("a draft says that it allows nothing", (x["status"], "allows nothing" in x["note"]), ("draft", True))
        check("the expected answer is named only by its hash", ("Expected" in json.dumps(x), x["runs"][0]["expectation_sha256"]), (False, sha(Path(d) / "N01.expected.json")))


def stages(check):
    print("the stages after an answer")
    with tempfile.TemporaryDirectory() as d, Patch(*Setup(d).base):
        q = R.request("4B-R6-N01")
    ev, e = q["evidence"], q["evidence"]["view"]["can_cite"][0]
    text = output([([e], "NBFCs must keep a cash float of 3.5 per cent of kiosk loans."), ([e], "NBFCs must keep a cash float of 9 per cent of kiosk loans."),
                   ([e], "Kiosk branches need written permission from their regional supervisor."), ([e], "NBFCs must keep a cash float of 3.5 per cent of kiosk loans.")], ["The limit of 77 per cent is unknown."])
    s = R.stages(ev, answer(text))
    check("five separate records", set(s), {"parsed", "proposed", "checks", "answer", "added"})
    check("the output was complete and fits the contract", (s["parsed"]["fits_contract"], s["parsed"]["truncated"], s["parsed"]["problems"]), (True, False, []))
    check("the model's own texts are kept word for word", s["proposed"]["fields"], json.loads(text))
    items = s["checks"]["items"]
    fate = {(i["field"], i["n"]): i["fate"] for i in items}
    print("  ", {k: (v, [f["check"] for f in i["findings"]]) for (k, v), i in zip(fate.items(), items)})
    check("each claim has one of the four results", (fate[("claims", 1)], fate[("claims", 2)], fate[("claims", 3)]), ("retained", "rejected", "conditionally_retained"))
    check("a repeat is marked and not shown twice", ([i["repeats"] for i in items][3], items[3]["shown"]), (1, False))
    check("a rejected claim names its reason", any(f["check"] == "number" for f in items[1]["findings"]))
    check("the final answer has the reader's text too", ("3.5 per cent" in s["answer"]["text"], "9 per cent" in s["answer"]["text"], "trace" in s["answer"]["answer"]), (True, False, False))
    check("what the code added is apart from the model's notes", (any(x["code"] == "collection" for x in s["added"]["limitations"]), [x for x in s["added"]["limitations"] if x["code"] == "note_of_the_model"], set(s["added"])),
          (True, [], {"note", "record_facts", "limitations", "conditions", "not_answered", "period_support", "refusal"}))
    check("no record calls a claim verified or correct", [w for w in ("verified as", '"verified"', '"correct"', "is correct") if w in json.dumps({k: s[k] for k in ("parsed", "checks", "added")})], [])
    check("and it says what the checks do not show", "not that it is right" in s["checks"]["note"])
    cut = R.stages(ev, answer(text, "length"))
    check("a cut output: no claim is used", (cut["parsed"]["truncated"], cut["parsed"]["fits_contract"], cut["checks"]["items"], cut["answer"]["answer"]["points"], cut["answer"]["answer"]["status"]), (True, False, [], [], "output_failed"))
    check("  its text and any readable fields stay for the assessor", (cut["proposed"]["raw_text"], R.stages(ev, answer(text[:40], "length"))["proposed"]["fields"]), (text, None))
    broken = R.stages(ev, answer("{"))
    check("a malformed output", (broken["parsed"]["truncated"], broken["parsed"]["malformed"], broken["proposed"]["raw_text"]), (False, True, "{"))
    part = R.stages(ev, answer(json.dumps({**json.loads(text), "extra": []})))
    check("readable but outside the contract: the fields are kept, nothing is checked", (part["proposed"]["fields"]["extra"], part["checks"]["items"], part["parsed"]["fits_contract"]), ([], [], False))


def running(check):
    print("run: pinned here only, with a faked model")
    e4 = BR.environment(FOUR)
    calls, state = {"load": [], "chat": [], "unload": []}, {"done": "stop", "text": None, "low": 0, "mem": mem(16000, 20000), "power": "mains"}

    def chat(messages, num_ctx, trouble=None, model=None, format=None):
        body = BG.chat_body(messages, num_ctx, model=model, format=format)
        calls["chat"].append(body)
        q = R.request("4B-R6-N01")
        return answer(state["text"] or output([(q["evidence"]["view"]["can_cite"][:1], "NBFCs must keep a cash float of 3.5 per cent of kiosk loans.")]), state["done"], prompt_eval_count=q["prompt_tokens"] - state["low"],
                      request_fields={"body_sha256": BG._sha(body)})
    fakes = [(BR, "live_identity", lambda env: live(e4)), (BR, "other_models", lambda: []), (BG, "memory", lambda: state["mem"]),
             (BG, "load", lambda n, tag=None: calls["load"].append((tag, n)) or {"wall_s": 1.0}), (BG, "chat", chat), (BG, "unload", lambda tag=None: calls["unload"].append(tag)),
             (BG, "Watchdog", WD), (BG, "Monitor", Mon), (BG, "ps", lambda: {}), (BG, "ollama_processes", lambda: []), (BG, "wait_unloaded", lambda: {"unloaded": True, "seconds": 0}),
             (BG, "RECOVERY_S", 0), (M, "power", lambda: {"source": state["power"], "battery_pct": 80}), (Mon, "marks", [("N01:prompt", 0.0), ("after_response", 5.0)])]
    WD.script = None

    def go(then=None, script=None, **k):
        state.update({"done": "stop", "text": None, "low": 0, "mem": mem(16000, 20000), "power": "mains", **k})
        [v.clear() for v in calls.values()]
        WD.script = script
        with tempfile.TemporaryDirectory() as d:
            s = Setup(d)
            with Patch(*s.base, s.pins, *fakes):
                why = refusal(lambda: BR.run("4B-R6-N01"))
                files = {p.name.replace("4B-R6-N01_", ""): load(p) for p in (s.d / "runs").glob("*.json")} if (s.d / "runs").exists() else {}
                more = then(s, files) if then else None
        WD.script = None
        return why, files, more
    names = {"run.json", "monitor.json", "request.json", "response.json", "parsed.json", "proposed.json", "checks.json", "answer.json", "added.json"}

    def after(s, files):
        again = refusal(lambda: BR.run("4B-R6-N01"))
        for n in ("parsed", "proposed", "checks", "answer", "added"):
            (s.d / "runs" / f"4B-R6-N01_{n}.json").unlink()
        R.main(["stages", "--run", "4B-R6-N01"])
        same = all(load(s.d / "runs" / f"4B-R6-N01_{n}.json") == files[f"{n}.json"] for n in ("parsed", "proposed", "checks", "answer", "added"))
        return again, same, R.main(["stages", "--run", "4B-R6-N01"])
    why, f, more = go(after)
    r = f["run.json"]
    check("eight kinds of record and the monitor file", (why, set(f)), ("", names))
    check("the 4B is loaded, asked once and unloaded", (calls["load"], len(calls["chat"]), set(calls["unload"])), ([(FOUR, 4096)], 1, {FOUR}))
    check("the saved request is exactly what was sent", (f["request.json"]["body"] == calls["chat"][0], f["request.json"]["rendered_prompt"] == BG.chatml(calls["chat"][0]["messages"]), r["request_is_the_saved_one"]), (True, True, True))
    check("the raw response is kept whole", (f["response.json"]["text"], "final_chunk" in f["response.json"]), (r["answer"]["text"], True))
    check("status, contract, authorisation and freeze are named", (r["status"], r["comparable"], r["configuration"], r["answer_schema_version"], r["authorisation"]["id"], r["num_ctx"]), ("completed", True, "R6", "s8b-answer-schema-2", "test", 4096))
    check("performance and safety are in the run record", [k for k in ("watchdog", "power", "memory_recovery", "monitor", "paging_rules", "preflight", "load", "unload") if k not in r], [])
    check("each stage names the run it belongs to", {f[f"{n}.json"]["response_sha256"] for n in ("parsed", "proposed", "checks", "answer", "added")}, {BG._sha(f["response.json"])})
    check("a second run is refused; stages can be made again from the saved response, never over a file", ("exists" in more[0], more[1], more[2]), (True, True, 2))
    why, f, _ = go(done="length")
    check("a cut answer is completed, not comparable, and gives no answer", (f["run.json"]["status"], f["run.json"]["comparable"], f["answer.json"]["answer"]["status"]), ("completed", False, "output_failed"))
    why, f, _ = go(low=3)
    check("a prompt count that differs is not comparable", (f["run.json"]["comparable"], f["run.json"]["truncation_suspected"]), (False, True))
    why, f, _ = go(script="load")
    check("a safety stop at the load asks nothing and makes no stages", (f["run.json"]["status"], len(calls["chat"]), set(f) & {"response.json", "answer.json"}), ("not_executed", 0, set()))
    for name, k, word in (("on battery", {"power": "battery"}, "mains"), ("with too little commit", {"mem": mem(16000, 7499)}, "commit"), ("with too little RAM", {"mem": mem(5347, 20000)}, "RAM")):
        why, f, _ = go(**k)
        check(f"refused {name}, nothing loaded or written", (word in why, calls["load"], f), (True, [], {}))
    with Patch((R, "stages", never)):
        try:
            go()
            check("an error in the stages is not hidden", False)
        except AssertionError:
            check("an error in the stages is not hidden, and the model was unloaded", FOUR in calls["unload"])


def wire(check):
    print("the real request function, against a small local server that is no model")
    import http.server
    import threading
    got = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            for x in ({"message": {"content": '{"claims": ['}}, {"message": {"content": "]}"}}, {"message": {"content": ""}, "done": True, "done_reason": "stop", "prompt_eval_count": 7, "eval_count": 2}):
                self.wfile.write(json.dumps(x).encode("utf-8") + b"\n")

        def log_message(self, *a):
            pass
    q = R.request("4B-R6-A01")
    s = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as d, Patch((BG, "OLLAMA", f"http://127.0.0.1:{s.server_port}")):
        saved = R.save_request(Path(d), q)
        a = BG.chat(q["messages"], q["num_ctx"], model=q["model"], format=q["format"])
        body = load(Path(d) / "4B-R6-A01_request.json")["body"]
    s.shutdown()
    check("what arrives is the saved request, byte for byte in content", (got == [body], a["request_fields"]["body_sha256"] == saved), (True, True))
    check("the whole response and Ollama's last message are kept", (a["text"], a["done_reason"], a["final_chunk"]["prompt_eval_count"]), ('{"claims": []}', "stop", 7))


def unchanged(check):
    print("what must not change")
    fr = load(R.R6 / "freeze.json")
    check("the frozen contract", [p for p, h in {**fr["implementation"], **fr["specification"]}.items() if sha(BR.ROOT / p) != h], [])
    print("   r6 runs made so far:", len(list(R.RUNS.glob("*_run.json"))) if R.RUNS.exists() else 0)
    env = BR.environment(FOUR)
    check("the 4B, its runtime and its memory needs are the approved ones", (env["id"], env["ollama_version"], env["quantization"], {n: (x["ram_mib"], x["commit_mib"]) for n, x in env["limits"].items()}),
          ("s8b-env-2", "0.40.26", "Q4_K_M", {4096: (5348, 7500), 8192: (5948, 8100), 16384: (7148, 9300), 32768: (9448, 11600)}))
    check("time limit, output and safety allowance", (BG.CASE_TIME_LIMIT_S, BR.OUTPUT_ALLOWANCE, BR.CONTEXT_SAFETY), (900, 1024, 256))


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:900]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)
    for part in (refusals, requests, gates, stages, running, wire, unchanged):
        part(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
