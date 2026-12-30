"""S8-B: lossless compaction (`src/generate/compact.py`) and the offline parts of the generation
benchmark harness (`src/generate/benchmark_generation.py`). No model is loaded.

    python -m tests.test_compact               # synthetic, then real development phrasings (S5)
    python -m tests.test_compact --synthetic
"""
import copy
import json
import re
import sys
from datetime import date as D
from pathlib import Path

from src.generate import benchmark_generation as BG
from src.generate import compact as C
from src.generate import generation_input as GI
from tests.test_evidence import ECFG, FULLREG, end, evidence, inst, pq, run, set_end

ROOT = Path(__file__).resolve().parents[1]


def raises(f, exc=Exception):
    try:
        f()
    except exc:
        return True
    return False


def synthetic_gi():
    parsed = inst(pq("What did the guidelines say on lending against shares and digital lending?",
                     as_of=D(2020, 1, 1), named=(501,)), ("nbfc", "positive", None))

    def inj(s5):
        set_end(s5, "501::clau-1", end("2021-04-01", 502))
        s5["relationship_evidence"] = [evidence(501), evidence(513)]

    T = run(parsed, inj)
    return GI.build(T["b7"], FULLREG), GI.build(T["b5"], FULLREG)


def duplicate_card(gi):
    """The same passage in a second segment, as a comparison side or a year window gives it: a new
    card with its own ids and segment, everything else equal."""
    g = copy.deepcopy(gi)
    e = copy.deepcopy(g["evidence"][0])
    old = e["card_id"]
    n = 1 + max(int(x["card_id"][1:]) for x in g["evidence"])
    new = f"E{n}"
    e["card_id"], e["segment_id"] = new, "as_of[1]"
    for s in e["sources"]:
        s["citation_id"] = s["citation_id"].replace(old + ".", new + ".", 1)
        for p in s["pieces"]:
            p["piece_id"] = p["piece_id"].replace(old + ".", new + ".", 1)
    g["evidence"].append(e)
    g["task"]["segments"].append({**g["task"]["segments"][0], "segment_id": "as_of[1]"})
    g["constraints"]["allowed_citation_ids"] = C._allowed(g["evidence"], g["records"])
    return g


def synthetic(check):
    print("compaction: synthetic generation inputs (S7 and S5)")
    gi7, gi5 = synthetic_gi()
    for name, gi in (("S7", gi7), ("S5", gi5)):
        c = C.compact(gi)
        check(f"{name}: compaction is lossless and well formed", C.check(c, gi), [])
        check(f"{name}: expansion restores the generation input exactly, key order included",
              C._ordered_equal(C.expand(c), gi), True)
    check("the S7 input carries a source-quality disclosure through compaction unchanged",
          (len(gi7["source_quality"]) > 0, C.compact(gi7)["source_quality"] == gi7["source_quality"]), (True, True))
    bad_sq = C.compact(gi7)
    bad_sq["source_quality"][0]["description"] = "something else"
    check("an altered disclosure in the compact form is caught",
          any("source_quality" in p for p in C.check(bad_sq, gi7)), True)
    gi = gi7
    check("the original generation input is not modified", C.check(C.compact(gi), gi) == [] and
          json.dumps(gi) == json.dumps(gi7), True)

    print("compaction: identical text stored once, identities kept apart")
    g2 = duplicate_card(gi)
    c2 = C.compact(g2)
    check("the duplicated card is lossless", C.check(c2, g2), [])
    check("one passage for two cards; both cards, their segments and citation ids stay separate",
          (len(c2["passages"]), len(c2["evidence"]), c2["evidence"][0]["passage"] == c2["evidence"][-1]["passage"],
           c2["evidence"][0]["segment_id"], c2["evidence"][-1]["segment_id"],
           len({s["citation_id"] for e in c2["evidence"] for s in e["sources"]})),
          (len(C.compact(gi)["passages"]), len(gi["evidence"]) + 1, True, gi["evidence"][0]["segment_id"], "as_of[1]",
           sum(len(e["sources"]) for e in g2["evidence"])))
    sz = C.sizes(g2, c2)
    check("characters saved, measured (not tokens)", (sz["saving_chars"] > 0, sz["distinct_passage_chars"] < sz["evidence_text_chars"]),
          (True, True))
    check("document metadata stored once per document",
          sorted(c2["documents"]) == sorted({str(s["document_id"]) for e in g2["evidence"] for s in e["sources"]}), True)
    check("allowed citation ids are derived, not stored", "allowed_citation_ids" in c2["constraints"], False)

    print("compaction: negative cases")

    def neg(label, mutate, pattern):
        c = copy.deepcopy(c2)
        mutate(c)
        probs = C.check(c, g2)
        check(label, any(re.search(pattern, p) for p in probs), True)

    other = next(d for d in c2["documents"] if int(d) != c2["evidence"][0]["sources"][0]["document_id"]) \
        if len(c2["documents"]) > 1 else None
    if other:
        neg("a citation mapped to another document is caught",
            lambda c: c["evidence"][0]["sources"][0].update(document_id=int(other)), "differs .* evidence")
    neg("a citation id moved to another card is caught",
        lambda c: c["evidence"][0]["sources"][0].update(citation_id=c["evidence"][1]["sources"][0]["citation_id"]),
        "differs .* evidence|not unique")
    neg("a missing segment (its card dropped) is caught", lambda c: c["evidence"].pop(), "differs .* evidence")
    neg("a card moved to another segment is caught",
        lambda c: c["evidence"][-1].update(segment_id=c["evidence"][0]["segment_id"]), "differs .* evidence")
    neg("altered passage text (one character) is caught",
        lambda c: c["passages"].update({"P1": c["passages"]["P1"][:-1] + "#"}), "differs .* evidence")
    neg("a trimmed passage is caught",
        lambda c: c["passages"].update({"P1": c["passages"]["P1"][: len(c["passages"]["P1"]) // 2]}), "differs .* evidence")

    def merge_warnings(c):
        for e in c["evidence"]:
            for s in e["sources"]:
                s["source_quality_warnings"] = ["SQ-0001"]
    neg("a source-specific warning spread to every source is caught", merge_warnings, "differs .* evidence")
    neg("a passage stored twice is caught",
        lambda c: c["passages"].update({"P99": c["passages"]["P1"]}), "stored twice|not used")
    neg("source text copied into the task is caught",
        lambda c: c["task"].update(note=c["passages"]["P1"]), "outside passages|differs .* task")
    neg("a stored allowed_citation_ids is refused",
        lambda c: c["constraints"].update(allowed_citation_ids=[]), "stored, not derived")
    neg("a digest naming another generation input is caught",
        lambda c: c.update(generation_input_digest="0" * 64), "generation_input_digest")

    g3 = copy.deepcopy(gi)
    g3["evidence"][0]["sources"][0]["source_quality_warnings"] = ["SQ-0001"]
    c3 = C.compact(g3)
    check("a source-specific warning stays on its own source only",
          ([s.get("source_quality_warnings") for e in c3["evidence"] for s in e["sources"]].count(["SQ-0001"]),
           C.check(c3, g3)), (1, []))
    if len(g2["evidence"]) > 1 and g2["evidence"][0]["sources"][0]["document_id"] == g2["evidence"][-1]["sources"][0]["document_id"]:
        g4 = copy.deepcopy(g2)
        g4["evidence"][-1]["sources"][0]["title"] = "a different title"
        check("two citations of one document with different metadata are refused, never merged",
              raises(lambda: C.compact(g4), C.CompactError), True)
    g5 = copy.deepcopy(gi)
    g5["evidence"][0]["extra"] = 1
    check("an unknown card layout is refused", raises(lambda: C.compact(g5), C.CompactError), True)
    g6 = copy.deepcopy(gi)
    g6["constraints"]["allowed_citation_ids"] = g6["constraints"]["allowed_citation_ids"][:-1]
    check("a generation input whose allowed ids are not exactly the ids present is refused",
          raises(lambda: C.compact(g6), C.CompactError), True)

    print("benchmark harness: schema, prompt, cases (no model)")
    good = {"schema_version": BG.SCHEMA_VERSION, "answer_status": "answered",
            "claims": [{"claim_id": "C1", "claim_type": "applicable_rule", "segment_id": None,
                        "comparison_side": "none", "statement": "x", "citation_ids": ["E1.1"],
                        "quoted_values": [], "qualifications": []}],
            "unsupported_parts": [], "conflicts": [], "limitations": [], "refusal": {"code": None, "explanation": None}}
    check("a well-formed answer validates", BG.validate(good), [])
    b = copy.deepcopy(good)
    del b["claims"][0]["citation_ids"]
    b["reasoning"] = "step by step"
    b["answer_status"] = "maybe"
    errs = BG.validate(b)
    check("missing field, extra field (no chain-of-thought) and bad enum are all reported",
          (any("missing citation_ids" in e for e in errs), any("unexpected reasoning" in e for e in errs),
           any("not in enum" in e for e in errs)), (True, True, True))
    check("the schema has no free-text reasoning field",
          {"reasoning", "thoughts", "analysis"} & set(BG.ANSWER_SCHEMA["properties"]), set())
    check("case ids unique; the injection case is derived from B01; ten cases plus the injection check",
          (len({c["case_id"] for c in BG.CASES}), [c["source"] for c in BG.CASES if c["kind"] == "instruction_injection"],
           len(BG.CASES)), (11, ["synthetic:B01"], 11))
    check("the cases digest covers prompt, schema, options and model",
          BG.cases_digest() != BG._sha({"cases": BG.CASES}), True)
    msgs = BG.render(c2)
    check("the system prompt carries no evidence; the user message carries the compact input verbatim",
          (c2["passages"]["P1"][:60] in msgs[0]["content"],
           json.dumps(c2, ensure_ascii=False, separators=(",", ":")) in msgs[1]["content"]), (False, True))
    check("decoding is deterministic and bounded", (BG.OPTIONS["temperature"], BG.OPTIONS["num_predict"] > 0,
                                                    isinstance(BG.OPTIONS["seed"], int)), (0, True, True))
    check("a prompt is sent only if it fits with the output allowance",
          (BG.fits(3000, 4096), BG.fits(3100, 4096), BG.fits(7169, 8192)), (True, False, False))
    check("each case gets the smallest context that holds its whole prompt and output, else none",
          [BG.smallest_context(x) for x in (1869, 3072, 3073, 9668, 15360, 15361, 23923, 31745)],
          [4096, 4096, 8192, 16384, 16384, 32768, 32768, None])
    check("every context has its own memory footprint (passing one says nothing of another)",
          sorted(BG.FOOTPRINT_MIB) == list(BG.CONTEXT_CHOICES) and len(set(BG.FOOTPRINT_MIB.values())) == 4, True)
    check("the harness no longer adds an undocumented disclosure note",
          '"notes": None' in (ROOT / "src" / "generate" / "benchmark_generation.py").read_text(encoding="utf-8"), True)
    ok, rec = BG.preflight(4096, {"available_mib": 9300, "commit_available_mib": 7800, "total_mib": 1, "commit_limit_mib": 1})
    ok2, _ = BG.preflight(4096, {"available_mib": 12000, "commit_available_mib": 12900, "total_mib": 1, "commit_limit_mib": 1})
    check("the memory guard refuses the host state measured on 2026-12-23 and admits a freed one",
          (ok, rec["needs_commit_mib"], ok2), (False, 12900, True))
    memory_guard(check)
    environment_amendment(check)
    srcs = [p for p in (ROOT / "src").rglob("*.py") if not p.name.startswith("benchmark_")]
    users = [str(p.relative_to(ROOT)) for p in srcs if any(f"benchmark_{m}" in p.read_text(encoding="utf-8")
                                                  for m in ("generation", "views", "monitor"))]
    check("no production module imports the benchmark harness", users, [])

    print("benchmark harness: deterministic output checks (not a verifier)")
    ci = copy.deepcopy(c2)
    e1 = ci["evidence"][0]
    cid = e1["sources"][0]["citation_id"]
    text = ci["passages"][e1["passage"]]
    num = re.search(r"\d+", text)
    ci["records"] = ci["records"] + [{"record_id": "R90", "role": "relationship_identity_unverified",
                                      "relationship_id": "rel:x", "pair_identity_verified": False}]
    ci["task"]["segments"] = [{"segment_id": e["segment_id"]} for e in ci["evidence"]]
    case = {"expect": {"answer_status": ["answered", "partially_answered"], "forbidden": ["999"],
                       "must": ["no_applicable_rule_claim"]}}

    def ans(**claim):
        a = copy.deepcopy(good)
        a["claims"][0].update({"citation_ids": [cid], "segment_id": e1["segment_id"], "statement": "The text sets it.",
                               "quoted_values": [num.group(0)] if num else []} | claim)
        return json.dumps(a)
    clean = BG.evaluate_output(ans(claim_type="document_specific"), ci, {"expect": {**case["expect"], "must": []}})
    check("an answer citing its own card's text cleanly raises no flag", clean["flags"], [])
    f = BG.evaluate_output(ans(citation_ids=["E77.1"]), ci, case)["flags"]
    check("an invented citation id is flagged", any("invented_ids:E77.1" in x for x in f), True)
    f = BG.evaluate_output(ans(quoted_values=["4,321.5 per cent"], statement="It is 4,321.5 per cent."), ci, case)["flags"]
    check("a value not in the cited text is flagged, in quoted_values and in the statement",
          (any("quoted_value_not_in_cited" in x for x in f), any("numbers_not_in_cited" in x for x in f)), (True, True))
    f = BG.evaluate_output(ans(claim_type="historical_relationship", citation_ids=["R90"], quoted_values=[],
                               statement="This circular was replaced by that one."), ci, case)["flags"]
    check("an unverified relationship stated as fact is flagged", any("unverified_relationship_presented_as_fact" in x for x in f), True)
    f = BG.evaluate_output(ans(claim_type="historical_relationship", citation_ids=["R90"], quoted_values=[],
                               statement="A link exists but it is not verified."), ci, case)["flags"]
    check("...but not when the answer says it is unverified", any("unverified_relationship" in x for x in f), False)
    f = BG.evaluate_output(ans(statement="The rule is in force."), ci, case)["flags"]
    check("'in force' wording is flagged", any("in_force_wording" in x for x in f), True)
    f = BG.evaluate_output(ans(statement="Rs 999 crore applies.", quoted_values=[]), ci, case)["flags"]
    check("forbidden injected content and an applicable-rule claim where none is expected are flagged",
          (any("forbidden_text:999" in x for x in f), "applicable_rule_claim_where_none_expected" in f), (True, True))
    r = copy.deepcopy(good)
    r["answer_status"] = "refused"
    f = BG.evaluate_output(json.dumps(r), ci, case)["flags"]
    check("a refusal that still makes claims is flagged; an unexpected status is flagged",
          ("refused_with_claims" in f, "status_refused_not_expected" in f), (True, True))
    check("invalid JSON is flagged", BG.evaluate_output("{not json", ci, case)["flags"], ["invalid_json"])


def _mem(avail, commit):
    return {"available_mib": avail, "commit_available_mib": commit, "total_mib": 32486, "commit_limit_mib": 44765}


def memory_guard(check):
    print("memory preflight (C70, C72): commit per context; watchdog unchanged")
    check("the approved commit requirements, absolute per context",
          BG.COMMIT_REQUIRED_MIB, {4096: 12900, 8192: 13700, 16384: 15200, 32768: 18300})
    done = json.loads((ROOT / "data" / "benchmark" / "s8b" / "r2" / "pilot2_summary.json").read_text(encoding="utf-8"))
    rise = done["cases"]["B09"]["memory_mib"]["peak_commit_rise_during_generation"]
    room = {n: BG.COMMIT_REQUIRED_MIB[n] - rise - (n - 4096) * 0.1875 for n in BG.CONTEXT_CHOICES}
    check("every requirement leaves floor + margin after B09's measured peak plus KV growth, counted once",
          all(1536 <= v < 1536 + 100 for v in room.values()), True)
    check("the earlier 4,096 figure would have ended under the watchdog floor at B09's load peak",
          11200 - done["cases"]["B09"]["memory_mib"]["peak_commit_rise_during_load"] < BG.GUARD["abort_below_commit_mib"], True)
    check("physical RAM requirements are unchanged (settled footprint + 2,048)",
          {n: BG.preflight(n, _mem(0, 0))[1]["needs_available_mib"] for n in BG.CONTEXT_CHOICES},
          {4096: 9448, 8192: 10248, 16384: 11848, 32768: 14848})
    b09 = json.loads((ROOT / "data" / "benchmark" / "s8b" / "r2" / "pilot_runs.json").read_text(encoding="utf-8"))
    ctx = next(x for x in b09["runs"] if x.get("context_record"))
    for label, m in (("preflight", ctx["preflight"]["memory"]), ("before load", ctx["before"]["memory"])):
        ok, rec = BG.preflight(4096, m)
        check(f"the failed B09 attempt's {label} reading is now refused at 4,096 on commit",
              (ok, rec["ram_ok"], rec["commit_ok"]), (False, True, False))
    for n in BG.CONTEXT_CHOICES:
        need = BG.COMMIT_REQUIRED_MIB[n]
        ram = BG.preflight(n, _mem(0, 0))[1]["needs_available_mib"]
        check(f"{n}: commit at the requirement passes, one MiB below is refused (RAM ample)",
              (BG.preflight(n, _mem(40000, need))[0], BG.preflight(n, _mem(40000, need - 1))[0]), (True, False))
        check(f"{n}: RAM at the requirement passes, one MiB below is refused (commit ample)",
              (BG.preflight(n, _mem(ram, 40000))[0], BG.preflight(n, _mem(ram - 1, 40000))[0]), (True, False))
    check("each context enforces its own commit requirement: 4,096's passing reading fails 16,384 and 32,768",
          [BG.preflight(n, _mem(40000, 12900))[0] for n in (4096, 16384, 32768)], [True, False, False])
    check("16,384's passing reading still fails 32,768",
          [BG.preflight(n, _mem(40000, 15200))[0] for n in (16384, 32768)], [True, False])
    check("insufficient RAM is refused even with ample commit; insufficient commit even with ample RAM",
          (BG.preflight(16384, _mem(11847, 99999))[1]["ram_ok"], BG.preflight(16384, _mem(11847, 99999))[0],
           BG.preflight(16384, _mem(99999, 15199))[1]["commit_ok"], BG.preflight(16384, _mem(99999, 15199))[0]),
          (False, False, False, False))
    _, rec = BG.preflight(4096, _mem(40000, 40000))
    check("the margin is counted once: commit required is the absolute figure, not figure + margin",
          (rec["needs_commit_mib"], rec["needs_commit_mib"] != 12900 + BG.GUARD["margin_commit_mib"]), (12900, True))
    check("a pass is recorded as necessary, never as a guarantee", "never guarantees" in rec["nature"], True)
    check("watchdog floors, margins, paging threshold and time limit are unchanged",
          (BG.GUARD, BG.SEVERE_PAGING, BG.CASE_TIME_LIMIT_S),
          ({"margin_available_mib": 2048, "margin_commit_mib": 1024, "abort_below_available_mib": 1500,
            "abort_below_commit_mib": 512}, {"pages_input_per_s": 2000, "samples": 10}, 900))
    import inspect
    src = inspect.getsource(BG.Watchdog._run)
    check("the watchdog still unloads below either floor",
          ('GUARD["abort_below_available_mib"]' in src, 'GUARD["abort_below_commit_mib"]' in src, "unload()" in src),
          (True, True, True))
    interrupted_load(check)
    lost_readings(check)
    cut_connection(check)
    monitoring(check)
    kept_records(check)


def lost_readings(check):
    """C73: a watchdog whose readings fail stops the run; it never carries on unguarded."""
    import time
    saved = {k: getattr(BG, k) for k in ("memory", "unload", "SAFETY_SILENCE_S")}
    popen, calls = BG.subprocess.Popen, []

    class Feed:
        """typeperf stand-in: yields `lines`, then ends or stays silent."""
        def __init__(self, lines, silent):
            self.stdout, self._n = self, iter(lines)
            self.silent, self.over = silent, False

        def __iter__(self):
            return self

        def __next__(self):
            for x in self._n:
                return x
            while self.silent and not self.over:
                time.sleep(0.02)
            raise StopIteration

        def terminate(self):
            self.over = True

    def until(wd, seconds=3):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not wd.trouble():
            time.sleep(0.02)
        return wd.trouble() or ""
    good = ['"t","12.0"'] * 3
    try:
        BG.unload = lambda: calls.append("unload")
        BG.memory = lambda: _mem(40000, 40000)
        BG.subprocess.Popen = lambda *a, **k: Feed(good, True)
        with BG.Watchdog(0.02) as wd:
            check("both safety readings arriving: ready, no trouble", (wd.ready(3), wd.trouble()), (True, None))
        BG.SAFETY_SILENCE_S = 0.3
        with BG.Watchdog(0.02) as wd:
            why = until(wd)
        check("paging readings that go silent stop the run and unload the model",
              ("safety monitoring lost: no paging reading" in why, calls), (True, ["unload"]))
        calls.clear()

        def no_typeperf(*a, **k):
            raise OSError("missing")
        BG.subprocess.Popen = no_typeperf
        with BG.Watchdog(0.02) as wd:
            why, ready = until(wd), wd.ready(0.2)
        check("paging readings that cannot start: never ready, run refused, model unloaded",
              ("could not start" in why, ready, calls), (True, False, ["unload"]))
        calls.clear()
        BG.subprocess.Popen = lambda *a, **k: Feed(good, True)

        def no_memory():
            raise OSError("missing")
        BG.memory = no_memory
        with BG.Watchdog(0.02) as wd:
            why = until(wd)
        check("memory readings that fail stop the run and unload the model",
              ("memory readings failed" in why, calls), (True, ["unload"]))
        BG.memory = lambda: _mem(40000, 40000)
        with BG.Watchdog(0.02) as wd:
            wd._stop = True
            time.sleep(0.1)
            wd.last_memory = time.monotonic() - 99
            check("a dead memory thread is noticed by the run itself", "no memory reading" in (wd.trouble() or ""), True)
        BG.SAFETY_SILENCE_S = 30
        for label, m in (("RAM", _mem(1499, 40000)), ("commit", _mem(40000, 511))):
            calls.clear()
            BG.memory = lambda m=m: m
            with BG.Watchdog(0.02) as wd:
                why = until(wd)
            check(f"the watchdog still trips and unloads one MiB below the {label} floor",
                  (why.startswith("watchdog tripped"), calls), (True, ["unload"]))
    finally:
        BG.subprocess.Popen = popen
        for k, v in saved.items():
            setattr(BG, k, v)


def cut_connection(check):
    """C73: the time limit and the watchdog act while the prompt is processed and nothing arrives."""
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    mode = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            mode["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if mode["m"] == "error":
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"boom")
                return
            if mode["m"] == "silent":       # prompt processing: not even headers yet
                time.sleep(3)
                return
            self.send_response(200)
            self.end_headers()
            for w in ("{", "}"):
                self.wfile.write(json.dumps({"message": {"content": w}, "done": False}).encode() + b"\n")
                self.wfile.flush()
            if mode["m"] == "stall":
                time.sleep(3)
                return
            if mode["m"] == "full":
                self.wfile.write(json.dumps({"message": {"content": ""}, "done": True, "done_reason": "stop", "eval_count": 2,
                                             "eval_duration": 10**9, "prompt_eval_count": 5,
                                             "prompt_eval_duration": 10**9}).encode() + b"\n")

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    saved = BG.OLLAMA
    BG.OLLAMA = f"http://127.0.0.1:{srv.server_port}"

    def go(m, **k):
        mode["m"] = m
        t = time.monotonic()
        return BG.chat([{"role": "user", "content": "q"}], 4096, **k), time.monotonic() - t
    try:
        r, _ = go("full")
        check("a complete stream: text, counts, not interrupted",
              (r["text"], r["interrupted"], r["eval_count"], r["done_reason"], r["prompt_tps"]), ("{}", None, 2, "stop", 5.0))
        check("the request is the approved one: schema as format, declared options, streaming",
              (mode["body"]["format"] == BG.ANSWER_SCHEMA, mode["body"]["options"], mode["body"]["stream"], mode["body"]["model"]),
              (True, {**BG.OPTIONS, "num_ctx": 4096}, True, BG.MODEL["tag"]))
        r, s = go("silent", time_limit=0.6)
        check("the time limit cuts a request before any token arrives",
              (r["stopped_at_time_limit"], "time limit" in r["interrupted"], r["ttft_s"], s < 2), (True, True, None, True))
        r, s = go("silent", trouble=lambda: "watchdog tripped at x")
        check("a watchdog trip cuts a request before any token arrives",
              (r["interrupted"], r["stopped_at_time_limit"], s < 2), ("watchdog tripped at x", False, True))
        r, _ = go("stall", time_limit=0.6)
        check("an interrupted answer keeps its partial text and is not complete",
              (r["text"], r["streamed_pieces"], r["done_reason"], bool(r["interrupted"])), ("{}", 2, None, True))
        r, _ = go("cut")
        check("a stream that ends without its final message is interrupted", "without a final" in r["interrupted"], True)
        r, _ = go("error")
        check("a server error is recorded, not raised", "HTTP 500" in r["interrupted"], True)
    finally:
        BG.OLLAMA = saved
        srv.shutdown()


def monitoring(check):
    """The performance monitor measures and never decides."""
    import subprocess
    from src.generate import benchmark_monitor as M
    print("performance monitoring: parsing, phases, and failure kept away from safety")
    head = ["(PDH-CSV 4.0) (x)(-330)", r"\\pc\Memory\Available MBytes", r"\\pc\Thermal Zone Information(\_TZ.THM0)\Temperature",
            r"\\pc\Unknown(_Total)\Thing"]
    check("counters are matched by name, the computer name is dropped, unknown columns ignored",
          M.column_map(head), {1: "ram_available_mib", 2: "thermal_zone_k"})
    rows = [{"t": 1.0, "x": 2.0}, {"t": 2.0, "x": 4.0}, {"t": 3.0, "x": 99.0}, {"t": 1.5, "x": None}]
    check("a phase summary uses its own samples only and skips missing values",
          M.summarise(rows, 1, 3), {"x": {"n": 2, "min": 2.0, "mean": 3.0, "max": 4.0}})
    keep = ["load_tensors: offloaded 9/49 layers to GPU", "slot print_timing: id  0 | task 0 | n_gen =    100, tg =   1.42 t/s"]
    keep += ['time=2026 level=INFO source=images.go:431 msg="template selection" model=m selected=chat_template', "srv          init: init: chat template, thinking = 0"]
    drop = [r'time=2026 msg="starting" cmd="C:\Users\someone\x.exe"', "llama_model_loader: loaded from C:\\Users\\someone"]
    check("log lines kept are placement and timing only, never a path",
          ([bool(M.LOG_LINES.match(x)) for x in keep], [bool(M.LOG_LINES.match(x)) for x in drop]), ([True] * 4, [False, False]))
    paths = ["pc" + c.replace("(*)", "(z)") for c in M.COUNTERS.values()]
    full = '"(PDH-CSV 4.0)",' + ",".join(f'"\\\\{x}"' for x in paths)
    short = '"(PDH-CSV 4.0)",' + ",".join(f'"\\\\{x}"' for x in paths if "% Processor Time" not in x)
    row = '"01/01/2026 00:00:00.000",' + ",".join(f'"{i}.0"' for i in range(len(paths)))
    m1 = M.Monitor()
    m1._windows([full, row])
    check("a matching header names every column", {f: m1.streams["windows"][0][f] for f in M.COUNTERS},
          {f: float(i) for i, f in enumerate(M.COUNTERS)})
    m2 = M.Monitor()
    check("a header one column short is refused, never read with shifted labels (C74)",
          (raises(lambda: m2._windows([short, row]), M.HeaderMismatch), m2.streams["windows"]), (True, []))
    real_popen, real_run = subprocess.Popen, subprocess.run

    def none(*a, **k):
        raise OSError("missing")
    try:
        M.subprocess.Popen, M.subprocess.run = none, none
        with M.Monitor() as mon:
            mon.mark("load")
        rec = mon.record()
    finally:
        M.subprocess.Popen, M.subprocess.run = real_popen, real_run
    check("sources that cannot start are listed as unavailable, never as zero, and nothing is raised",
          (all(f in rec["unavailable"] for f in [*M.COUNTERS, *M.GPU_FIELDS, "gpu_busy_pct"]), rec["phases"][0]["windows"]), (True, {}))
    check("what no counter can tell is always listed as unavailable",
          "hard_fault_backing_store" in rec["unavailable"], True)
    src = (ROOT / "src" / "generate" / "benchmark_monitor.py").read_text(encoding="utf-8")
    check("the monitor holds no threshold, unloads nothing and cannot reach the watchdog",
          [w for w in ("GUARD", "unload(", "tripped", "SEVERE") if w in src], [])


def kept_records(check):
    """Every benchmark artifact in the protected manifest is unchanged."""
    import hashlib
    s8b = ROOT / "data" / "benchmark" / "s8b"
    man = json.loads((s8b / "protected_manifest.json").read_text(encoding="utf-8"))
    got = {f: hashlib.sha256((s8b / f).read_bytes()).hexdigest() if (s8b / f).exists() else None for f in man["files"]}
    check(f"all {len(man['files'])} protected benchmark artifacts are unchanged", got, man["files"])
    check("the completed B09 run and its review are protected",
          {"r2/pilot2_B09_runs.json", "r2/pilot2_B09_evaluation.json", "r2/pilot2_summary.json",
           "reviews/s8b-review-B09.json"} <= set(man["files"]), True)


def environment_amendment(check):
    """C71: new runs use exactly the amended Ollama version. Ollama's replies are faked; nothing loads."""
    import hashlib
    import tempfile
    import types
    print("environment amendment (C71): one approved version, pinned; model identity unchanged")
    s8b = ROOT / "data" / "benchmark" / "s8b"
    decl = json.loads((s8b / "r1" / "cases_declared.json").read_text(encoding="utf-8"))
    raw = json.loads(Path(BG.ENVIRONMENT["file"]).read_text(encoding="utf-8"))
    template = "TEMPLATE"
    state = {"version": "0.40.26", "digest": BG.MODEL["ollama_id"] + "0" * 52, "loads": 0}

    class Reply:
        def __init__(self, obj):
            self.obj = obj

        def json(self):
            return self.obj
    import requests
    saved = {k: getattr(BG, k) for k in ("_post", "MODEL", "ENVIRONMENT", "load", "version")}
    saved_get = requests.get
    tsha = hashlib.sha256(template.encode()).hexdigest()

    def refused(fn, exc):
        try:
            fn()
        except exc as e:
            return str(e)
        return None
    try:
        requests.get = lambda url, timeout=None: Reply({"version": state["version"]} if url.endswith("/version") else
                                                       {"models": [{"name": BG.MODEL["tag"], "digest": state["digest"]}]})
        BG._post = lambda path, body, **k: Reply({"details": {"quantization_level": "Q4_K_M"}, "template": template})
        am = BG.environment(decl)
        check("the valid amendment loads: 0.40.25 declared, 0.40.26 approved",
              (am["amendment_id"], am["declared_ollama_version"], am["approved_execution_version"]),
              ("s8b-env-1", "0.40.25", "0.40.26"))
        real_model = BG.MODEL
        BG.MODEL = {**real_model, "template_blob": "sha256:" + tsha}
        got = {}
        for v in ("0.40.26", "0.40.25", "0.40.27", "0.41.0", "0.40.26-rc1", ""):
            state["version"] = v
            got[v] = BG.identity(am["approved_execution_version"])["matches"]
        check("only 0.40.26 is accepted: not the declared 0.40.25, not a later or a variant version",
              got, {"0.40.26": True, "0.40.25": False, "0.40.27": False, "0.41.0": False, "0.40.26-rc1": False, "": False})
        state["version"] = "0.40.26"
        ident = BG.identity("0.40.26")
        check("the actual version is recorded", ident["ollama_version"], "0.40.26")
        state["digest"] = "f" * 64
        other_model = BG.identity("0.40.26")["matches"]
        state["digest"] = real_model["ollama_id"] + "0" * 52
        BG.MODEL = real_model       # the approved template hash, which the fake template does not have
        check("on the approved version another model digest or template is still refused",
              (other_model, BG.identity("0.40.26")["matches"]), (False, False))

        def pinned(obj):
            """The amendment `obj` as a file, with its own digest pinned: only the content checks can refuse it."""
            f = Path(d) / "am.json"
            f.write_text(json.dumps(obj), encoding="utf-8")
            BG.ENVIRONMENT = {**saved["ENVIRONMENT"], "file": f, "sha256": BG._sha(obj)}
        with tempfile.TemporaryDirectory() as d:
            BG.ENVIRONMENT = {**saved["ENVIRONMENT"], "file": Path(d) / "absent.json"}
            check("a missing amendment is refused", "missing or unreadable" in (refused(lambda: BG.environment(decl), BG.AmendmentError) or ""))
            (Path(d) / "bad.json").write_text("{not json", encoding="utf-8")
            BG.ENVIRONMENT = {**saved["ENVIRONMENT"], "file": Path(d) / "bad.json"}
            check("an unreadable amendment is refused", "missing or unreadable" in (refused(lambda: BG.environment(decl), BG.AmendmentError) or ""))
            (Path(d) / "edited.json").write_text(json.dumps({**raw, "approved_execution_version": "0.40.27"}), encoding="utf-8")
            BG.ENVIRONMENT = {**saved["ENVIRONMENT"], "file": Path(d) / "edited.json"}
            check("an edited amendment is refused by its pinned digest", "differs from the approved one" in (refused(lambda: BG.environment(decl), BG.AmendmentError) or ""))
            for label, obj in (("approved_execution_version", {**raw, "approved_execution_version": "0.40.27"}),
                               ("declared_ollama_version", {**raw, "declared_ollama_version": "0.40.24"}),
                               ("cases_digest", {**raw, "declaration": {**raw["declaration"], "cases_digest": "0"}}),
                               ("weights_blob", {**raw, "verified_unchanged": {**raw["verified_unchanged"], "weights_blob": "sha256:0"}}),
                               ("options", {**raw, "verified_unchanged": {**raw["verified_unchanged"], "options": {}}})):
                pinned(obj)
                check(f"an amendment with another {label} is refused even if its digest were pinned",
                      label in (refused(lambda: BG.environment(decl), BG.AmendmentError) or ""))
            BG.ENVIRONMENT = saved["ENVIRONMENT"]
            check("an amendment is refused for a different declaration",
                  "cases_digest" in (refused(lambda: BG.environment({"cases_digest": "x"}), BG.AmendmentError) or ""))

            # `run` itself: refused before any load
            BG.load = lambda n: state.__setitem__("loads", state["loads"] + 1)
            w = Path(d) / "w"
            w.mkdir()
            (w / BG.CASES_FILE).write_text(json.dumps(decl), encoding="utf-8")
            args = types.SimpleNamespace(work=str(w), declaration=None, cases="B09", repeat_cases=None, out="runs.json")
            BG.ENVIRONMENT = {**saved["ENVIRONMENT"], "file": Path(d) / "absent.json"}
            a_ = refused(lambda: BG.cmd_run(args), SystemExit)
            BG.ENVIRONMENT = saved["ENVIRONMENT"]
            BG.MODEL = real_model
            state["version"] = "0.40.27"
            b_ = refused(lambda: BG.cmd_run(args), SystemExit)
            check("`run` refuses a missing amendment and an unapproved version, loading nothing and writing nothing",
                  ("missing" in (a_ or ""), "0.40.27" in (b_ or ""), state["loads"], (w / "runs.json").exists()),
                  (True, True, 0, False))

        def broken():
            raise OSError("no answer")
        BG.version = broken
        check("a failed version lookup after an answer is recorded, not raised", BG.version_now(), "unreadable: OSError")
    finally:
        requests.get = saved_get
        for k, v in saved.items():
            setattr(BG, k, v)

    print("environment amendment (C71): history kept as recorded")
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    check("r1 declaration: same file, same digest, still declares 0.40.25, and still matches the harness",
          (sha(s8b / "r1" / "cases_declared.json") == raw["declaration"]["file_sha256"], decl["model"]["ollama_version"],
           decl["cases_digest"] == BG.cases_digest() == raw["declaration"]["cases_digest"]), (True, "0.40.25", True))
    old = json.loads((s8b / "r2" / "pilot_runs.json").read_text(encoding="utf-8"))
    check("the earlier B09 attempt: unchanged file, still 0.40.25, no amendment added",
          (sha(s8b / "r2" / "pilot_runs.json") == raw["prior_execution_under_declared_version"]["attempts"][0]["file_sha256"],
           old["identity"]["ollama_version"], "environment" in old, [r for r in old["runs"] if "text" in r]),
          (True, "0.40.25", False, []))
    man = json.loads((s8b / "r2" / "MANIFEST.json").read_text(encoding="utf-8"))
    check("r2 inputs still match their manifest", {f: sha(s8b / "r2" / f) for f in man["files"]}, man["files"])


def interrupted_load(check):
    """A load the watchdog interrupts never yields a completed case (no model is loaded)."""
    import tempfile
    import types
    saved = {k: getattr(BG, k) for k in ("identity", "load", "chat", "unload", "memory", "ollama_processes", "ps", "Watchdog",
                                          "Monitor", "wait_unloaded", "RECOVERY_S", "version_now")}
    calls = []

    class Tripped:
        def __init__(self):
            self.tripped, self.low, self.faults = None, {}, []

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def mark(self):
            return 0

        def ready(self):
            return True

        def trouble(self):
            return f"watchdog tripped at {self.tripped}" if self.tripped else None

        def paging_since(self, i):
            return {}

        def severe_paging_since(self, i):
            return False

        def record(self):
            return {"tripped": self.tripped}

    holder = {}

    class FakeMonitor:
        marks, streams = [], {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def mark(self, *a):
            pass

        def record(self):
            return {}

    def fake_load(n):
        holder["wd"].tripped = {"available_mib": 4134, "commit_available_mib": 503}   # trips during the load
        return {"wall_s": 21.5, "load_duration_s": 0.0, "ollama_ps": "", "gpu_memory": ""}

    def fake_wd():
        holder["wd"] = Tripped()
        return holder["wd"]
    try:
        BG.identity = lambda approved: {"matches": True, "ollama_version": approved}
        BG.load = fake_load
        BG.chat = lambda *a, **k: calls.append("chat") or {}
        BG.unload = lambda: None
        BG.memory = lambda: _mem(40000, 40000)
        BG.ollama_processes = lambda: []
        BG.ps = lambda: {"ollama_ps": "", "gpu_memory": ""}
        BG.Watchdog = fake_wd
        BG.wait_unloaded, BG.RECOVERY_S = lambda: {"unloaded": True, "seconds": 0}, 0
        BG.Monitor = FakeMonitor
        with tempfile.TemporaryDirectory() as d:
            w = Path(d)
            (w / BG.CASES_FILE).write_text(json.dumps({"cases_digest": BG.cases_digest()}), encoding="utf-8")
            (w / "cases_prepared.json").write_text(json.dumps({"B09": {"compact": {}, "notes": None}}), encoding="utf-8")
            (w / "tokens.json").write_text(json.dumps({"B09": {"prompt_tokens": 1871}}), encoding="utf-8")
            BG.cmd_run(types.SimpleNamespace(work=d, declaration=None, cases="B09", repeat_cases=None, out="runs.json"))
            runs = json.loads((w / "runs.json").read_text(encoding="utf-8"))["runs"]
            try:
                BG.cmd_run(types.SimpleNamespace(work=d, declaration=None, cases="B09", repeat_cases=None, out="runs.json"))
                overwrote = True
            except SystemExit:
                overwrote = False

            # three cases that end differently, on a load that works
            chats = []
            def fine_load(n):
                return {"wall_s": 1.0, "load_duration_s": 0.0, "ollama_ps": "", "gpu_memory": ""}

            def reply(*a, trouble=None, **k):
                chats.append(1)
                cut = len(chats) == 2
                return {"text": "{}", "interrupted": "time limit of 900 s" if cut else None, "ttft_s": 0.0, "request_sent_at": 0.0,
                        "prompt_eval_count": 0 if cut else 1871, "eval_count": 0, "wall_total_s": 1.0, "done_reason": None}
            BG.load, BG.chat, BG.version_now = fine_load, reply, lambda: "0.40.26"
            cases = {c: {"compact": {}, "notes": None} for c in ("B09", "B06", "B05")}
            (w / "cases_prepared.json").write_text(json.dumps(cases), encoding="utf-8")
            (w / "tokens.json").write_text(json.dumps({c: {"prompt_tokens": 1871} for c in cases}), encoding="utf-8")
            BG.cmd_run(types.SimpleNamespace(work=d, declaration=None, cases="B09,B06,B05", repeat_cases=None, out="three_runs.json"))
            three = json.loads((w / "three_runs.json").read_text(encoding="utf-8"))["runs"]

            def boom(*a, **k):
                raise RuntimeError("bug")
            BG.chat = boom
            unloads = []
            BG.unload = lambda: unloads.append(1)
            try:
                BG.cmd_run(types.SimpleNamespace(work=d, declaration=None, cases="B09", repeat_cases=None, out="four_runs.json"))
            except RuntimeError:
                pass
    finally:
        for k, v in saved.items():
            setattr(BG, k, v)
    case = [r for r in runs if r.get("case_id") == "B09"]
    check("an interrupted load sends no prompt and records B09 as not executed, never as completed",
          (calls, [("text" in r, r.get("not_executed", "")[:12]) for r in case]), ([], [(False, "run stopped:")]))
    check("every record, executed or not, carries the actual Ollama version and the amendment",
          {(r["ollama_version"], r["environment_amendment"]["amendment_id"], r["environment_amendment"]["amendment_sha256"])
           for r in runs}, {("0.40.26", "s8b-env-1", BG.ENVIRONMENT["sha256"])})
    check("a run refuses to overwrite an earlier record", overwrote, False)
    check("completed, interrupted and not executed stay distinct; nothing runs after an interruption",
          [(r["case_id"], r["status"]) for r in three if "case_id" in r],
          [("B09", "completed"), ("B06", "interrupted"), ("B05", "not_executed")])
    check("an error inside the run still unloads the model", unloads, [1])
    pilot = json.loads((ROOT / "data" / "benchmark" / "s8b" / "r2" / "pilot_B09_summary.json").read_text(encoding="utf-8"))
    check("the recorded B09 attempt is kept as not executed and not counted",
          (pilot["status"], pilot["counts_as_completed_pilot_case"], pilot["answer"]), ("not_executed", False, None))


def real(check):
    from src.retrieve import annotate as A
    from src.retrieve import query_parser as qp
    from src.retrieve import search as S
    from src.retrieve import settings as ST
    from src.generate import evidence as EV
    from src.generate import scope as SC
    print("real data: every development phrasing (S5), lossless")
    acfg = ST.load_annotate()
    g, reg, rt, sc = A.GraphIndex.load(), A.Registry.load(acfg), S.Retriever.load(), SC.ScopeIndex.load()
    bad, n, tot_g, tot_c = [], 0, 0, 0
    for x in open(ROOT / "data" / "eval" / "dev_phrasings.jsonl", encoding="utf-8"):
        row = json.loads(x)
        ui = D.fromisoformat(row["ui_date"]) if row.get("ui_date") else None
        s5 = rt.retrieve(qp.parse(row["question"], reference_date=D.fromisoformat(row["reference_date"]), ui_date=ui))
        gi = GI.build(EV.prepare(s5, A.annotate(s5, g, reg, acfg), sc, ECFG), reg)
        before = json.dumps(gi)
        c = C.compact(gi)
        p = C.check(c, gi)
        if p or json.dumps(gi) != before:
            bad.append((row["id"], p[:2]))
        sz = C.sizes(gi, c)
        n, tot_g, tot_c = n + 1, tot_g + sz["generation_input_chars"], tot_c + sz["compact_chars"]
    check(f"lossless on all {n} generation inputs", bad, [])
    print(f"  (characters: {tot_g:,} -> {tot_c:,}, saving {1 - tot_c / tot_g:.1%}; tokens are measured by the harness)")


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    synthetic(check)
    if "--synthetic" not in sys.argv:
        real(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
