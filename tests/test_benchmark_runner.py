"""S8-B: the model-aware benchmark runner. Ollama, memory and monitoring are faked: nothing is loaded.

    python -m tests.test_benchmark_runner
"""
import copy
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path

from src.generate import benchmark_generation as BG
from src.generate import benchmark_gguf as GG
from src.generate import benchmark_monitor as M
from src.generate import benchmark_runner as BR
from src.generate import benchmark_views as BV
from src.generate import paging_rule as PR

ROOT = Path(__file__).resolve().parents[1]
S8B = ROOT / "data" / "benchmark" / "s8b"
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
FOUR, FOURTEEN = "qwen3:4b-instruct", "qwen2.5:14b-instruct"


def refusal(f, exc=None):
    try:
        f()
    except (exc or BR.Refused) as e:
        return str(e)
    return ""


class Patch:
    """Attributes replaced for one block, always restored."""

    def __init__(self, *items):
        self.items = items

    def __enter__(self):
        self.old = [(o, k, getattr(o, k)) for o, k, _ in self.items]
        for o, k, v in self.items:
            setattr(o, k, v)
        return self

    def __exit__(self, *a):
        for o, k, v in self.old:
            setattr(o, k, v)


def live(env, **k):
    return {"ollama_version": env["ollama_version"], "manifest_sha256": env["manifest_sha256"], "template_sha256": env["template_sha256"],
            "quantization": env["quantization"], "loaded": [], **k}


mem = lambda ram, commit: {"available_mib": ram, "commit_available_mib": commit, "total_mib": 32000, "commit_limit_mib": 40000}


def context(check):
    print("context: prompt + 1,024 output + 256 safety, never less")
    check("the boundary is exact", [BR.context_for(n) for n in (4096 - 1280, 4096 - 1279, 8192 - 1280, 8192 - 1279)], [4096, 8192, 8192, 16384])
    check("a prompt that no context holds is refused, not cut", "no approved context" in refusal(lambda: BR.context_for(32768 - 1279)))
    check("the allowances are the approved ones", (BR.OUTPUT_ALLOWANCE, BR.CONTEXT_SAFETY, BG.OPTIONS["num_predict"]), (1024, 256, 1024))


def environments(check):
    print("models: one pinned approval each")
    e4, e14 = BR.environment(FOUR), BR.environment(FOURTEEN)
    check("the 4B approval names the exact model and runtime",
          (e4["manifest_sha256"][:12], e4["ollama_version"], e4["quantization"]), ("0edcdef34593", "0.40.26", "Q4_K_M"))
    check("the 4B's approved minimum free memory",
          {n: (x["ram_mib"], x["commit_mib"]) for n, x in e4["limits"].items()},
          {4096: (5348, 7500), 8192: (5948, 8100), 16384: (7148, 9300), 32768: (9448, 11600)})
    tk = load(S8B / "r4" / "tokens.json")["tokenizers"][FOUR]["embedded_chat_template"]
    check("the 4B's pinned template is the one in its weights file, which Ollama uses and which renders plain ChatML",
          (e4["template_sha256"], tk["renders_our_request_as_plain_chatml"]), (tk["sha256"], True))
    check("they are labelled as estimates", e4["limits_nature"].startswith("estimated"))
    check("the 14B keeps its own requirements",
          {n: (x["ram_mib"], x["commit_mib"]) for n, x in e14["limits"].items()},
          {n: (BG.FOOTPRINT_MIB[n] + 2048, BG.COMMIT_REQUIRED_MIB[n]) for n in BG.CONTEXT_CHOICES})
    check("an unapproved model is refused, the thinking 4B included",
          [bool(refusal(lambda t=t: BR.environment(t))) for t in ("qwen3:4b", "qwen3:8b-q8_0", "qwen3")], [True] * 3)
    spec = BR.ENVIRONMENTS[FOUR]
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "env.json"
        with Patch((BR, "ENVIRONMENTS", {**BR.ENVIRONMENTS, FOUR: {**spec, "file": f}})):
            a = refusal(lambda: BR.environment(FOUR))
            obj = load(spec["file"])
            obj["requirements"]["per_context"]["4096"]["commit_required_mib"] = 1
            f.write_text(json.dumps(obj), encoding="utf-8")
            b = refusal(lambda: BR.environment(FOUR))
    check("a missing approval and an edited one are refused", ("missing" in a, "differs" in b), (True, True))
    print("live identity")
    good = live(e4)
    check("the approved model on the approved runtime is accepted", BR.differences(e4, good), [])
    for name, k in (("another model behind the tag", {"manifest_sha256": "359d7dd4bcda" + "0" * 52}), ("model not present", {"manifest_sha256": None}),
                    ("a newer runtime", {"ollama_version": "0.40.27"}), ("another template", {"template_sha256": "0" * 64}),
                    ("another quantisation", {"quantization": "Q8_0"})):
        check(f"{name} is refused", bool(BR.differences(e4, live(e4, **k))))
    # The digest Ollama reports for the installed 14B. Its approval pins the short id and the hash of Ollama's own
    # manifest file, which is another number (C77).
    d14 = "7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6"
    check("the installed 14B is accepted, another model under its tag is not",
          (BR.differences(e14, live(e14, manifest_sha256=d14)), bool(BR.differences(e14, live(e14, manifest_sha256="0" * 64))),
           bool(BR.differences(e14, live(e14, manifest_sha256=None)))), ([], True, True))


def authorisations(check):
    print("authorisation: one named run at a time")
    r9, r1 = BR.authorised("4B-C-B09"), BR.authorised("4B-C-B01")
    check("Stage A authorises exactly two runs, B09 first",
          ([r["run_id"] for r in load(BR.AUTHORISATION["file"])["runs"]], r9.get("after"), r1["after"]), (["4B-C-B09", "4B-C-B01"], None, "4B-C-B09"))
    check("every other declared run, B03, the fallback and the acceptance cases are refused",
          [x for x in ("14B-B-B01", "14B-B-B09", "4B-B-B01", "4B-B-B09", "14B-A-B01", "4B-C-B03", "8B-C-B01", "4B-C-A01", "")
           if "not authorised" not in refusal(lambda: BR.authorised(x))], [])
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "a.json"
        obj = load(BR.AUTHORISATION["file"])
        obj["runs"].append({**obj["runs"][0], "run_id": "4B-B-B09"})
        f.write_text(json.dumps(obj), encoding="utf-8")
        with Patch((BR, "AUTHORISATION", {**BR.AUTHORISATION, "file": f})):
            check("an edited authorisation is refused", "differs" in refusal(lambda: BR.authorised("4B-B-B09")))

    print("authorisation for B01 alone: prepared, not in force")
    f = S8B / "r4" / "authorisation-b01.json"
    b = load(f)
    check("it is not pinned, so B01 still falls under Stage A's condition", ("s8b-b01-only" in [x["id"] for x in BR.LATER], BR.authorised("4B-C-B01")["after"]), (False, "4B-C-B09"))
    with Patch((BR, "LATER", ({"id": "s8b-b01-only", "file": f, "sha256": BG._sha(b)},))):
        e = BR.authorised("4B-C-B01")
        check("pinned, it would allow B01 alone, on mains power, with the approved request",
              ([r["run_id"] for r in b["runs"]], e["after"], e["mains_power"], e["num_ctx"], BR.request_problems(BR.request("4B-C-B01"), e)),
              (["4B-C-B01"], None, True, 16384, []))
        check("and Stage A's other entry is unchanged by it", BR.authorised("4B-C-B09")["authorisation"]["id"], "s8b-stage-a")
        check("and nothing else", ["not authorised" in refusal(lambda x=x: BR.authorised(x)) for x in ("4B-B-B01", "14B-B-B01", "4B-C-B03")], [True] * 3)
    with Patch((BR, "LATER", ({"id": "s8b-b01-only", "file": f, "sha256": "0" * 64},))):
        check("an edited one refuses every run", ["differs" in refusal(lambda x=x: BR.authorised(x)) for x in ("4B-C-B01", "4B-C-B09")], [True] * 2)

    print("the request is the declared one")
    q = BR.request("4B-C-B09")
    check("messages, context and count match the authorisation; nothing is refused", BR.request_problems(q, r9), [])
    check("the context holds prompt, output and safety allowance", q["num_ctx"] >= q["prompt_tokens"] + 1280)
    bad = lambda **k: BR.request_problems({**q, **k}, r9)
    check("another configuration's messages are refused", bool(bad(messages=BR.request("4B-B-B09")["messages"])))
    check("a context without room for the prompt is refused", bool(bad(num_ctx=1024)))
    check("a context that leaves out the safety allowance is refused",
          any("safety" in x for x in BR.request_problems({**q, "prompt_tokens": 4096 - 1024 - 100}, {**r9, "prompt_tokens": 4096 - 1024 - 100})))
    check("another model's request is refused", bool(bad(model=FOURTEEN)))
    check("the three configurations are different inputs",
          len({BG._sha(BR.request(f"14B-{c}-B01")["messages"]) for c in "ABC"}), 3)
    check("A is the original request, B the declared control",
          (BR.request("14B-A-B01")["messages"] == BG.render(load(S8B / "r2" / "cases_prepared.json")["B01"]["compact"], None),
           BG._sha(BR.request("4B-B-B01")["messages"]) == next(r["messages_sha256"] for r in load(S8B / "r3" / "runs_declared.json")["runs"] if r["run_id"] == "4B-B-B01")),
          (True, True))
    check("the control says that it is an experiment and never production", BR.request("4B-B-B01")["production_eligible"], False)


def inputs(check):
    print("inputs r4: an amendment of configuration C only")
    r3, r4, am = load(S8B / "r3" / "inputs.json"), load(S8B / "r4" / "inputs.json"), load(S8B / "r4" / "amendment.json")
    from src.generate import model_view as V
    from src.generate import model_view_check as VC
    from src.generate import record_names as RN
    prep, cat, bad = load(S8B / "r2" / "cases_prepared.json"), RN.catalogue(), []
    for cid, c in r4["cases"].items():
        gi, L = prep[cid]["generation_input"], r3["cases"][cid]["scope_labels"]
        N = RN.names(gi, cat)
        if c["record_names"] != N or json.loads(json.dumps(V.render2(gi, L, N))) != c["C"]:
            bad.append((cid, "differs from a fresh rendering"))
        bad += [(cid, x) for x in VC.check(c["C"], gi, L, N)]
    check("all eleven stored views are fresh and read back", (sorted(r4["cases"]) == sorted(prep), bad), (True, []))
    check("the declaration, its expectations and its criteria are referenced by hash, unchanged",
          (am["amends"]["sha256"], am["expected_behaviour"]), (hashlib.sha256((S8B / "r3" / "runs_declared.json").read_bytes()).hexdigest(), "unchanged"))
    old, new = BV.SYSTEM_PROMPT.split("\n\n"), BR.SYSTEM_PROMPT.split("\n\n")
    check("only the version and the layout paragraph differ from prompt 2", ([i for i, (a, b) in enumerate(zip(old, new)) if a != b], len(old) == len(new)), ([0, 1], True))
    check("the layout paragraph only gained sentences", all(s in new[1] for s in old[1].split(". ")))
    tok = load(S8B / "r4" / "tokens.json")
    check("every context follows the policy", [(c, k) for c, t in tok["cases"].items() for k, x in t.items()
                                               if any(x["num_ctx"][f] != BR.context_for(x["prompt_tokens"][f]) for f in x["prompt_tokens"])], [])


def gguf(check):
    print("the tokenizer inside the weights file")
    s = lambda b: struct.pack("<Q", len(b)) + b
    kv = [s(b"general.name") + struct.pack("<I", 8) + s(b"x"), s(b"n") + struct.pack("<II", 4, 7),
          s(b"tokenizer.ggml.tokens") + struct.pack("<IIQ", 9, 8, 2) + s(b"a") + s("é".encode()), s(b"flag") + struct.pack("<I?", 7, False)]
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "m.gguf"
        f.write_bytes(b"GGUF" + struct.pack("<IQQ", 3, 0, len(kv)) + b"".join(kv))
        check("metadata is read back", GG.metadata(f), {"general.name": "x", "n": 7, "tokenizer.ggml.tokens": ["a", "é"], "flag": False})
        f.write_bytes(b"NOPE")
        check("another file format is refused", bool(refusal(lambda: GG.metadata(f), ValueError)))


class WD:
    """A watchdog stand-in. `script`: trouble at the load, during the answer, or never."""
    on_trip = None

    def __init__(self, period=0.25, on_trip=None):
        WD.on_trip, self.low, self.tripped, self.faults = on_trip, {}, None, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    ready = lambda self: WD.script != "not_ready"
    trouble = lambda self: {"load": "watchdog tripped at x", "not_ready": "safety monitoring lost: test"}.get(WD.script)
    mark = lambda self: 0
    paging_since = lambda self, i: {"samples": 20, "over_threshold": 12 if WD.script == "paging" else 0}
    severe_paging_since = lambda self, i: WD.script == "paging"
    record = lambda self: {"tripped": self.tripped}


class Mon:
    marks, streams = [("B09:prompt", 0.0), ("B01:prompt", 0.0), ("after_response", 5.0)], {"windows": [{"t": float(i), "pages_input_per_s": 1.0} for i in range(5)]}
    __enter__ = lambda self: self
    __exit__ = lambda self, *a: None
    mark = lambda self, *a: None
    record = lambda self: {"phases": []}


def running(check):
    print("run: refusals load nothing; results are written once")
    e4 = BR.environment(FOUR)
    calls = {"load": [], "chat": [], "unload": []}
    q = BR.request("4B-C-B09")
    state = {"live": live(e4), "mem": mem(16000, 20000), "others": [], "count": q["prompt_tokens"], "interrupted": None, "done": "stop", "chat_error": None, "power": "mains"}

    def chat(messages, num_ctx, trouble=None, model=None):
        calls["chat"].append((model, num_ctx, BG._sha(messages)))
        if state["chat_error"]:
            raise RuntimeError("bug")
        cut = state["interrupted"]
        return {"text": "{", "interrupted": cut, "ttft_s": None if cut else 1.0, "request_sent_at": 0.0, "prompt_eval_count": 0 if cut else state["count"],
                "eval_count": 3, "wall_total_s": 2.0, "done_reason": None if cut else state["done"], "stopped_at_time_limit": bool(cut)}

    def load_(n, tag=None):
        calls["load"].append((tag, n))
        return {"wall_s": 1.0, "ollama_ps": "", "gpu_memory": ""}
    with tempfile.TemporaryDirectory() as d, Patch(
            (BR, "RUNS", Path(d)), (BR, "live_identity", lambda env: state["live"]), (BR, "other_models", lambda: state["others"]),
            (BR, "REVIEWS", Path(d)), (BG, "memory", lambda: state["mem"]), (BG, "load", load_), (BG, "chat", chat),
            (BG, "unload", lambda tag=None: calls["unload"].append(tag)), (BG, "Watchdog", WD), (BG, "Monitor", Mon), (BG, "ps", lambda: {}),
            (BG, "ollama_processes", lambda: []), (BG, "wait_unloaded", lambda: {"unloaded": True, "seconds": 0}), (BG, "RECOVERY_S", 0),
            (M, "power", lambda: {"source": state["power"], "battery_pct": 80})):
        rec = lambda rid="4B-C-B09": load(Path(d) / f"{rid}_run.json")
        clean = lambda: ([p.unlink() for p in Path(d).glob("*.json")], [v.clear() for v in calls.values()])
        WD.script = None

        def refused(name, word, rid="4B-C-B09", **k):
            old = {x: state[x] for x in k}
            state.update(k)
            why = refusal(lambda: BR.run(rid))
            state.update(old)
            check(f"refused, nothing loaded, nothing written: {name}", (word in why, calls["load"], list(Path(d).glob("*"))), (True, [], []))
        refused("wrong model behind the tag", "manifest", live=live(e4, manifest_sha256="f" * 64))
        refused("wrong runtime version", "ollama_version", live=live(e4, ollama_version="0.40.27"))
        refused("one MiB too little RAM", "RAM", mem=mem(5347, 20000))
        refused("one MiB too little commit", "commit", mem=mem(16000, 7499))
        refused("another model is loaded", "loaded", others=["ollama: qwen2.5:14b-instruct"])
        refused("a run that is not authorised", "not authorised", rid="4B-B-B09")
        refused("B01 before B09 has completed", "4B-C-B09", rid="4B-C-B01")

        BR.run("4B-C-B09")
        r = rec()
        check("a completed run: the 4B is loaded, asked and unloaded, never the 14B",
              (r["status"], calls["load"], calls["chat"], set(calls["unload"])),
              ("completed", [(FOUR, q["num_ctx"])], [(FOUR, q["num_ctx"], BG._sha(q["messages"]))], {FOUR}))
        WD.on_trip()
        check("the emergency unload is for the running model", calls["unload"][-1], FOUR)
        check("the record names model, runtime, approval, authorisation, request and context",
              (r["identity"]["manifest_sha256"], r["environment"]["id"], r["authorisation"]["id"], r["messages_sha256"], r["num_ctx"], r["comparable"]),
              (e4["manifest_sha256"], "s8b-env-2", "s8b-stage-a", BG._sha(q["messages"]), q["num_ctx"], True))
        check("the proposed paging rule is recorded as incomplete while a signal is missing",
              (r["paging_rules"]["proposed"]["assessment"], r["paging_rules"]["current"]["stops"]), ("incomplete", False))
        before = (Path(d) / "4B-C-B09_run.json").read_bytes()
        n = len(calls["load"])
        check("a second run of the same id is refused and changes nothing",
              ("exists" in refusal(lambda: BR.run("4B-C-B09")), (Path(d) / "4B-C-B09_run.json").read_bytes() == before, len(calls["load"]) == n), (True,) * 3)
        check("B01 is refused until B09 has a written review", "review" in refusal(lambda: BR.run("4B-C-B01")))
        rv = Path(d) / "s8b-review-4B-C-B09.json"
        rv.write_text(json.dumps({"run_sha256": "0", "safe_to_continue": True}), encoding="utf-8")
        check("a review of another record does not count", "review" in refusal(lambda: BR.run("4B-C-B01")))
        rv.write_text(json.dumps({"run_sha256": hashlib.sha256(before).hexdigest(), "safe_to_continue": False}), encoding="utf-8")
        check("a review that says stop stops B01", "review" in refusal(lambda: BR.run("4B-C-B01")))
        rv.write_text(json.dumps({"run_sha256": hashlib.sha256(before).hexdigest(), "safe_to_continue": True}), encoding="utf-8")
        state["count"] = BR.request("4B-C-B01")["prompt_tokens"]
        BR.run("4B-C-B01")
        check("then B01 runs", rec("4B-C-B01")["status"], "completed")

        print("run: B01 under its own authorisation (pinned here only)")
        f1 = S8B / "r4" / "authorisation-b01.json"
        clean()
        state["count"] = BR.request("4B-C-B01")["prompt_tokens"]
        with Patch((BR, "LATER", ({"id": "s8b-b01-only", "file": f1, "sha256": BG._sha(load(f1))},))):
            for src in ("battery", "unknown"):
                state["power"] = src
                refused(f"power source {src}", "mains", rid="4B-C-B01")
            state["power"] = "mains"
            refused("one MiB too little commit at 16,384", "commit", rid="4B-C-B01", mem=mem(16000, 9299))
            BR.run("4B-C-B01")
            r = rec("4B-C-B01")
            check("it runs without B09, names its authorisation and records the power source",
                  (r["status"], r["num_ctx"], r["authorisation"]["id"], r["power"]["before"]["source"], r["power"]["after"]["source"]),
                  ("completed", 16384, "s8b-b01-only", "mains", "mains"))
            check("once only", "exists" in refusal(lambda: BR.run("4B-C-B01")))

        print("run: what is not a result")
        state["count"] = q["prompt_tokens"]
        for name, script, k, want in (
                ("a safety stop during the load sends no prompt", "load", {}, ("not_executed", False, 0)),
                ("monitoring that does not start sends no prompt", "not_ready", {}, ("not_executed", False, 0)),
                ("a time limit before the first token is an interruption", None, {"interrupted": "time limit of 900 s"}, ("interrupted", False, 1)),
                ("a prompt that Ollama cut is not a comparable result", None, {"count": q["prompt_tokens"] - 1}, ("completed", False, 1)),
                ("a prompt count that is higher than ours is not one either", None, {"count": q["prompt_tokens"] + 5}, ("completed", False, 1)),
                ("an answer cut at the output limit is not one either", None, {"done": "length"}, ("completed", False, 1)),
                ("severe paging after the answer keeps the answer and records the stop", "paging", {}, ("completed", True, 1))):
            clean()
            old, WD.script = {x: state[x] for x in k}, script
            state.update(k)
            BR.run("4B-C-B09")
            state.update(old)
            r = rec()
            check(name, (r["status"], r["comparable"], len(calls["chat"])), want)
            if script or want[0] != "completed" or k:
                check("  and B01 may not follow", bool(refusal(lambda: BR.run("4B-C-B01"))))
        check("  the current rule's stop is recorded", (rec()["paging_rules"]["current"]["stops"], rec()["safety_stop"]), (True, "severe paging"))
        clean()
        WD.script, state["chat_error"] = None, True
        why = refusal(lambda: BR.run("4B-C-B09"), RuntimeError)
        check("an error inside the run still unloads, and the started record blocks a retry",
              (why, calls["unload"], rec()["status"], "exists" in refusal(lambda: BR.run("4B-C-B09"))), ("bug", [FOUR], "started", True))
        clean()
        state["chat_error"] = None

        def broken(*a):
            raise RuntimeError("bug")
        with Patch((PR, "assess", broken)):
            why = refusal(lambda: BR.run("4B-C-B09"), RuntimeError)
        check("an error after the answer keeps the answer, not comparable, and B01 may not follow",
              (why, (rec()["answer"] or {}).get("text"), rec()["comparable"], bool(refusal(lambda: BR.run("4B-C-B01")))), ("bug", "{", False, True))


def paging(check):
    print("power source")
    pw = M.power()
    check("the power source is read, or said to be unknown", (pw["source"] in ("mains", "battery", "unknown"), set(pw)), (True, {"source", "battery_pct"}))
    check("Windows' codes are not guessed", [M.power_source(x) for x in (1, 0, 255, 7)], ["mains", "battery", "unknown", "unknown"])
    print("the two signals that were missing")
    p = M.processes()
    me = next(x for x in p if x["pid"] == __import__("os").getpid())
    check("hard faults and private memory are read per process", (me["name"].lower().startswith("python"), me["hard_faults"] >= 0, me["private_mib"] > 5), (True,) * 3)
    s = M.fault_rate([{"pid": 1, "hard_faults": 10}, {"pid": 2, "hard_faults": 5}], [{"pid": 1, "hard_faults": 16}, {"pid": 3, "hard_faults": 99}], 2.0)
    check("the rate counts only processes seen in both readings", s, 3.0)
    check("no common process gives no rate, not zero", M.fault_rate([], [{"pid": 1, "hard_faults": 1}], 1.0), None)
    check("Windows' low-memory notice is read as true or false", M.LowMemory().read() in (True, False))
    record = {"marks": [["a", 0.0], ["b", 12.0]], "streams": {
        "windows": [{"t": float(i), "pages_input_per_s": 0.0, "pages_output_per_s": 0.0, "page_file_usage_pct": 1.0} for i in range(12)],
        "paging": [{"t": i + 0.3, "model_hard_faults_per_s": float(i), "low_memory_notification": False} for i in range(12)]}}
    r = PR.assess(PR.from_monitor(record, "a", "b"))
    check("with both collected the assessment is complete", (r["assessment"], r["signals"]["model_hard_faults_rising"]["state"]), ("complete", "signal"))
    record["streams"]["paging"] = [{**x, "low_memory_notification": None} for x in record["streams"]["paging"]]
    check("one missing signal makes it incomplete", PR.assess(PR.from_monitor(record, "a", "b"))["assessment"], "incomplete")
    old = PR.assess(PR.from_monitor(load(S8B / "r2" / "pilot3_B01_monitor.json"), "B01:prompt", "after_response"))
    check("the 14B's old record stays incomplete", old["assessment"], "incomplete")


def assessment(check):
    print("deterministic checks of an answer")
    good = {"schema_version": BG.SCHEMA_VERSION, "answer_status": "partially_answered", "claims": [
        {"claim_id": "c1", "claim_type": "historical_relationship", "segment_id": None, "comparison_side": "none",
         "statement": "RBI/2010-11/29 consolidated RBI/2004-05/69.", "citation_ids": ["R2"], "quoted_values": [], "qualifications": []}],
        "unsupported_parts": [{"part": "a replacement", "reason_code": "x"}], "conflicts": [], "limitations": [], "refusal": {"code": None, "explanation": None}}
    f = lambda **k: BR.assess(json.dumps({**copy.deepcopy(good), **k}), "B09")["flags"]
    check("a sound answer has no flag; a circular's own reference is no foreign number", f(), [])
    check("refusal filled in although not refused", any("refusal" in x for x in f(refusal={"code": "x", "explanation": "y"})))
    check("a side on a question that compares nothing", any("side" in x for x in f(claims=[{**good["claims"][0], "comparison_side": "compare_from"}])))
    check("an invented segment", any("segment" in x for x in f(claims=[{**good["claims"][0], "segment_id": "undated"}])))
    check("a partial answer that lists nothing missing", any("unsupported" in x for x in f(unsupported_parts=[])))
    check("an invented citation", any("invented" in x for x in f(claims=[{**good["claims"][0], "citation_ids": ["R9"]}])))
    check("broken JSON", BR.assess("{", "B09")["flags"], ["invalid_json"])


def isolation(check):
    print("isolation")
    names = ("benchmark_runner", "benchmark_gguf")
    users = [str(p.relative_to(ROOT)) for p in (ROOT / "src").rglob("*.py") if not p.name.startswith("benchmark_")
             and any(n in p.read_text(encoding="utf-8") for n in names)]
    check("nothing outside the harness names the runner", users, [])
    check("the r1 declaration still matches the harness", load(S8B / "r1" / "cases_declared.json")["cases_digest"], BG.cases_digest())


def protected(check):
    print("protected records of Stage A")
    d = ROOT / "data" / "benchmark" / "manifests"
    old, new = load(d / "protected-current.json")["files"], load(d / "protected-stage-a.json")["files"]
    check("the new list keeps every entry of the 452-file list", (len(old), {p: new.get(p) for p in old} == old), (452, True))
    check(f"all {len(new)} files are unchanged", [p for p, h in new.items() if hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != h], [])
    held = load(d / "protected-b01-hold.json")["files"]
    check(f"the later list keeps all {len(new)} and its {len(held)} files are unchanged",
          ({p: held.get(p) for p in new} == new, [p for p, h in held.items() if hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != h]), (True, []))
    r = load(S8B / "r4" / "stage-a-summary.json")["cases"]
    check("a run that was cut and one that never started are told apart",
          (r["4B-C-B09"]["status"], r["4B-C-B09"]["comparable"], r["4B-C-B01"]["status"], (BR.RUNS / "4B-C-B01_run.json").exists()),
          ("completed", False, "not_executed", False))


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:700]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)
    for part in (context, gguf, paging, environments, inputs, authorisations, running, assessment, isolation, protected):
        part(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
