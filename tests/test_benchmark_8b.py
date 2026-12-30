"""S8-B: the 8B in the runner. Ollama, memory and monitoring are faked: nothing is loaded.

    python -m tests.test_benchmark_8b
"""
import hashlib
import http.server
import json
import re
import sys
import tempfile
import threading
from pathlib import Path

from src.generate import benchmark_generation as BG
from src.generate import benchmark_monitor as M
from src.generate import benchmark_r5 as R5
from src.generate import benchmark_runner as BR
from tests.test_benchmark_runner import WD, Mon, Patch, live, load, mem, refusal

ROOT = Path(__file__).resolve().parents[1]
S8B = ROOT / "data" / "benchmark" / "s8b"
EIGHT, FOUR = "qwen3:8b", "qwen3:4b-instruct"
TEN = [f"8B-D-A{i:02}" for i in range(1, 11)]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ---------------------------------------------------------------- a second reading of the template
# A small interpreter for the part of Go's text/template that the 8B's template uses, run on the template file
# itself. It shares nothing with `benchmark_runner.chat_8b`, which writes the same text out by hand.

def go_render(src, data):
    toks, pos = [], 0
    for m in re.finditer(r"\{\{(- )?(.*?)( -)?\}\}", src, re.S):
        toks.append(["text", src[pos:m.start()], bool(m[1])])
        toks.append(["act", m[2].strip(), bool(m[3])])
        pos = m.end()
    toks.append(["text", src[pos:], False])
    for i, t in enumerate(toks):
        if t[0] == "text":
            t[1] = t[1].rstrip() if t[2] else t[1]
            t[1] = t[1].lstrip() if i and toks[i - 1][2] else t[1]

    def parse(i, until):
        out = []
        while i < len(toks):
            kind, x = toks[i][0], toks[i][1]
            i += 1
            if kind == "text":
                out.append(("text", x))
            elif x.split(" ")[0] in until:
                return out, x, i
            elif x.startswith("if ") or x.startswith("range "):
                node, cond = [], x
                while True:
                    body, end, i = parse(i, ("else", "end"))
                    node.append((cond, body))
                    if end == "end":
                        break
                    cond = end[5:] or "if true"
                out.append(("range" if x.startswith("range") else "if", node))
            else:
                out.append(("do", x))
        return out, None, i

    def ev(e, dot, v):
        t = re.findall(r'"[^"]*"|\(|\)|[^\s()]+', e)

        def atom():
            x = t.pop(0)
            if x == "(":
                r = call()
                t.pop(0)
                return r
            if x[0] == '"':
                return x[1:-1]
            if x == "true":
                return True
            if re.fullmatch(r"-?\d+", x):
                return int(x)
            root, _, path = (v["$"], "", x[2:]) if x.startswith("$.") else (v[x.split(".")[0]], "", ".".join(x.split(".")[1:])) if x[0] == "$" else (dot, "", x[1:])
            for k in filter(None, path.split(".")):
                root = root.get(k)
            return root

        def call():
            f = t[0]
            if f not in ("and", "or", "not", "eq", "ne", "gt", "slice", "len"):
                return atom()
            t.pop(0)
            a = []
            while t and t[0] != ")":
                a.append(atom())
            return {"and": lambda: next((x for x in a if not x), a[-1]), "or": lambda: next((x for x in a if x), a[-1]), "not": lambda: not a[0],
                    "eq": lambda: a[0] == a[1], "ne": lambda: a[0] != a[1], "gt": lambda: a[0] > a[1], "slice": lambda: a[0][a[1]:], "len": lambda: len(a[0])}[f]()
        return call()

    def run(nodes, dot, v):
        out = ""
        for kind, x in nodes:
            if kind == "text":
                out += x
            elif kind == "do":
                m = re.fullmatch(r"(\$\w+) :?= (.*)", x)
                if m:
                    v[m[1]] = ev(m[2], dot, v)
                else:
                    out += str(ev(x, dot, v))
            elif kind == "if":
                out += next((run(b, dot, v) for c, b in x if ev(c[3:], dot, v)), "")
            else:
                m = re.fullmatch(r"range (?:(\$\w+), (\$\w+) := )?(.*)", x[0][0])
                for i, item in enumerate(ev(m[3], dot, v) or []):
                    if m[1]:
                        v[m[1]], v[m[2]] = i, item
                    out += run(x[0][1], item, v)
        return out
    return run(parse(0, ())[0], data, {"$": data})


def template(check):
    print("the prompt that the 8B really gets")
    env = load(S8B / "environment" / "s8b-env-3.json")
    f = Path.home() / ".ollama" / "models" / "blobs" / env["identity"]["template_blob"].replace(":", "-")
    if not f.exists():
        return check("the 8B's template file is present", False)
    src = f.read_bytes().decode("utf-8")
    check("the template file is the approved one", hashlib.sha256(src.encode("utf-8")).hexdigest(), env["identity"]["template_in_use_sha256"])
    ms = BR.request("8B-D-A01")["messages"]
    data = lambda think: {"System": ms[0]["content"], "Tools": [], "Think": bool(think), "IsThinkSet": think is not None,
                          "Messages": [{"Role": m["role"], "Content": m["content"]} for m in ms]}
    out = go_render(src, data(False))
    check("a second reading of the template gives the text we count", out == BR.chat_8b(ms))
    check("thinking off: the marker, then an empty think block", out.endswith(" /no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"))
    check("thinking on would be another prompt", go_render(src, data(True)).endswith(" /think<|im_end|>\n<|im_start|>assistant\n"))
    tc = BG.TokenCounter()
    rows = load(S8B / "r5" / "tokens-8b.json")["cases"]
    check("the stored counts are fresh", [c for c in rows if rows[c]["prompt_tokens"] != tc.count(BR.chat_8b(BR.request(f"8B-D-{c}")["messages"]))], [])
    check("every case fits 4,096 with the full output and safety allowance", [c for c, r in rows.items() if r["prompt_tokens"] + 1280 > 4096 or r["num_ctx"] != 4096], [])


def environment(check):
    print("the 8B's own approval")
    e = BR.environment(EIGHT)
    raw = load(S8B / "environment" / "s8b-env-3.json")
    check("exact model, runtime and template source", (e["manifest_sha256"][:12], e["ollama_version"], e["quantization"], e["template_source"]), ("500a1f067a9f", "0.40.26", "Q4_K_M", "go_template"))
    check("thinking is turned off by the request", e["think"], False)
    check("its own minimum, for 4,096 only", {n: (x["ram_mib"], x["commit_mib"]) for n, x in e["limits"].items()}, {4096: (7948, 10100)})
    d = raw["requirements"]["derivation"]
    check("the minimum adds up", (sum(d["commit_mib"].values()) <= 10100, sum(d["ram_mib"].values()) <= 7948, d["commit_mib"]["margin"], d["commit_mib"]["floor"], d["ram_mib"]["margin"]),
          (True, True, BG.GUARD["margin_commit_mib"], BG.GUARD["abort_below_commit_mib"], BG.GUARD["margin_available_mib"]))
    good = live(e, template_source="go_template")
    check("the approved state is accepted", BR.differences(e, good), [])
    check("the other template source, or none reported, is refused", [bool(BR.differences(e, {**good, "template_source": x})) for x in ("gguf_chat_template", None)], [True, True])
    f = BR.environment(FOUR)
    check("the 4B's approval is as before: no think field, no template source", (f["think"], f["template_source"], BR.differences(f, live(f))), (None, None, []))


def requests(check):
    print("the same request, another model")
    diff = []
    for rid in TEN:
        a, b = BR.request(rid), BR.request("4B" + rid[2:])
        if a["messages"] != b["messages"] or {k for k in b if a.get(k) != b[k]} - {"run_id", "model", "prompt_tokens"} or a["model"] != EIGHT:
            diff.append(rid)
    check("messages, case, configuration and context are the 4B's", diff, [])
    check("nothing but the ten cases exists for the 8B", [x for x in ("8B-D-B01", "8B-D-B09", "8B-C-B01", "8B-A-B01", "8B-D-A11") if not refusal(lambda: BR.request(x))], [])

    print("think in the request body")
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"message": {"content": "{}"}, "done": True, "done_reason": "stop"}).encode() + b"\n")

        def log_message(self, *a):
            pass
    s = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    with Patch((BG, "OLLAMA", f"http://127.0.0.1:{s.server_port}")):
        r8 = BG.chat([{"role": "user", "content": "x"}], 4096, model=EIGHT, think=False)
        BG.chat([{"role": "user", "content": "x"}], 4096, model=FOUR)
    s.shutdown()
    check("sent as false for the 8B, absent for the others", (seen[0].get("think"), "think" in seen[1]), (False, False))
    check("nothing else differs", {k for k in seen[0] if seen[0][k] != seen[1].get(k)}, {"model", "think"})
    check("the answer record says what was sent", {k: r8["request_fields"][k] for k in ("think", "stream", "format_sha256")}, {"think": False, "stream": True, "format_sha256": BG._sha(BG.ANSWER_SCHEMA)})


def authorisation(check):
    print("the pinned authorisation")
    spec = next(x for x in BR.LATER if x["id"] == "s8b-8b-acceptance")
    a, env = load(spec["file"]), BR.ENVIRONMENTS[EIGHT]
    old = load(S8B / "r5" / "authorisation-acceptance.json")
    check("the ten cases, in declared order, one after the other",
          ([r["run_id"] for r in a["runs"]], [r["after"] for r in a["runs"]]), (TEN, [None, *TEN[:-1]]))
    check("same messages, options, schema, inputs and declarations as the 4B's",
          ([r["messages_sha256"] for r in a["runs"]], *(a[k] for k in ("options", "allowances", "answer_schema_sha256", "inputs", "declaration", "acceptance_declaration", "prompt_version"))),
          ([r["messages_sha256"] for r in old["runs"]], *(old[k] for k in ("options", "allowances", "answer_schema_sha256", "inputs", "declaration", "acceptance_declaration", "prompt_version"))))
    check("it names the 8B's approval", (a["environment"]["id"], a["environment"]["sha256"]), (env["id"], env["sha256"]))
    check("mains power, thinking off and a memory assumption for every run", {(r["mains_power"], r["think"], json.dumps(r["assumed_peak_rise_mib"], sort_keys=True)) for r in a["runs"]},
          {(True, False, '{"available_mib": 5900, "commit_available_mib": 8564}')})
    check("the runner would send exactly these requests", [r["run_id"] for r in a["runs"] if BR.request_problems(BR.request(r["run_id"]), r)], [])
    check("a request with another think setting is refused", bool(BR.request_problems({**BR.request(TEN[0]), "think": None}, a["runs"][0])))
    check("no other 8B, 4B or 14B run is opened", [x for x in ("8B-D-B01", "8B-D-B09", "8B-C-B01", "14B-D-A01") if "not authorised" not in refusal(lambda: BR.authorised(x))], [])


def running(check):
    print("run: what stops the next case")
    e, q = BR.environment(EIGHT), BR.request(TEN[0])
    calls = []
    state = {"think_text": "", "low": {"available_mib": 12000, "commit_available_mib": 13000}, "text": "{}"}

    def chat(messages, num_ctx, trouble=None, model=None, think=None):
        calls.append((model, num_ctx, think))
        return {"text": state["text"], "thinking_text": state["think_text"], "interrupted": None, "ttft_s": 1.0, "request_sent_at": 0.0, "prompt_eval_count": BR.request(state["rid"])["prompt_tokens"],
                "eval_count": 3, "wall_total_s": 2.0, "done_reason": "stop", "stopped_at_time_limit": False}

    class W(WD):
        record = lambda self: {"tripped": None, "lowest": dict(state["low"])}
    WD.script = None
    with tempfile.TemporaryDirectory() as d, Patch(
            (BR, "RUNS_D", Path(d)), (BR, "live_identity", lambda env: live(e, template_source="go_template")), (BR, "other_models", lambda: []),
            (BG, "memory", lambda: mem(16000, 20000)), (BG, "load", lambda n, tag=None: {"wall_s": 1.0}), (BG, "chat", chat), (BG, "unload", lambda tag=None: None),
            (BG, "Watchdog", W), (BG, "Monitor", Mon), (BG, "ps", lambda: {}), (BG, "ollama_processes", lambda: []),
            (BG, "wait_unloaded", lambda: {"unloaded": True, "seconds": 0}), (BG, "RECOVERY_S", 0), (M, "power", lambda: {"source": "mains", "battery_pct": 80}),
            (Mon, "marks", [(f"A{i:02}:prompt", 0.0) for i in range(1, 11)] + [("after_response", 5.0)])):
        def go(rid, **k):
            state.update({"think_text": "", "low": {"available_mib": 12000, "commit_available_mib": 13000}, "text": "{}", "rid": rid, **k})
            return refusal(lambda: BR.run(rid))
        clean = lambda: [p.unlink() for p in Path(d).glob("*.json")]
        check("the second case needs the first", "has not been run" in go(TEN[1]))
        with Patch((BG, "memory", lambda: mem(16000, 10099))):
            check("one MiB too little commit is refused", "commit" in go(TEN[0]))
        with Patch((BG, "memory", lambda: mem(7947, 20000))):
            check("one MiB too little RAM is refused", "RAM" in go(TEN[0]))
        go(TEN[0])
        check("the 8B is asked with thinking off", calls, [(EIGHT, 4096, False)])
        check("then the second case may run", go(TEN[1]), "")
        check("a case never runs twice", "exists" in go(TEN[0]))
        for name, k, word in (("thinking text", {"think_text": "Let me see"}, "thinking"), ("a think tag inside the answer", {"text": "<think>x</think>{}"}, "thinking"),
                              ("more commit than assumed", {"low": {"available_mib": 12000, "commit_available_mib": 20000 - 8565}}, "assumed"),
                              ("more RAM than assumed", {"low": {"available_mib": 16000 - 5901, "commit_available_mib": 13000}}, "assumed")):
            clean()
            go(TEN[0], **k)
            check(f"{name} stops the next case", word in go(TEN[1]))
        clean()
        go(TEN[0], text="not json")
        check("a wrong or invalid answer does not", go(TEN[1]), "")


def records(check):
    print("records of the comparison")
    m = ROOT / "data" / "benchmark" / "manifests"
    old, new = load(m / "protected-acceptance.json")["files"], load(m / "protected-8b.json")["files"]
    check(f"the new list keeps all {len(old)} and its {len(new)} files are unchanged", ({p: new.get(p) for p in old} == old, [p for p, h in new.items() if sha(ROOT / p) != h]), (True, []))
    rv, pair = load(S8B / "reviews" / "s8b-review-acceptance-8b.json"), load(S8B / "reviews" / "s8b-comparison-4b-8b.json")
    runs = {x: S8B / "r5" / "runs" / f"{x}_run.json" for x in TEN}
    check("no case can be repeated, and each assessment belongs to its run", [x for x in TEN if "exists" not in refusal(lambda: BR.checked(x)) or rv["cases"][x[-3:]]["run_sha256"] != sha(runs[x])], [])
    check("every run: thinking off, no thinking text, exact prompt, no safety stop",
          [x for x, r in ((x, load(f)) for x, f in runs.items()) if r["answer"]["request_fields"]["think"] is not False or r["answer"]["thinking_text"] or r["prompt_count_difference"] or r["safety_stop"]], [])
    check("the paired comparison uses the 4B's assessment as it was", (pair["sources"]["4B"], pair["aggregate"]["4B"]["primary_expectation_passes"]),
          (old["data/benchmark/s8b/reviews/s8b-review-acceptance-r5.json"], ["A02", "A04", "A05", "A08"]))


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:600]))
        if not ok:
            failures.append(name)
    for part in (environment, requests, template, authorisation, running, records):
        part(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
