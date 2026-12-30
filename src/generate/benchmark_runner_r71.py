"""S8-B: the runner for revision r7.1. A benchmark harness, NOT production. The frozen r6 runner is not changed and not used to start a run.

    python -m src.generate.benchmark_runner_r71 draft                 # the declaration of the ten runs; allows nothing
    python -m src.generate.benchmark_runner_r71 gate   --run ID       # every check before a load; loads nothing
    python -m src.generate.benchmark_runner_r71 run    --run ID       # one authorised run, once
    python -m src.generate.benchmark_runner_r71 verify --run ID       # the checks after it, from the saved files; loads nothing

Run ids: `4B-R71-B09`, `-B01`, `-N01` to `-N08` (known regression cases), and `-P01` to `-P04` (later, from `CASES["P"]`).

**What is reused.** The load, the streaming, the watchdogs, the monitor, the unload and the memory rules are functions of
`benchmark_generation` and `benchmark_monitor`; the model approval, the runtime identity, the memory check and the search for
other models are those of `benchmark_runner`. `run` follows `benchmark_runner.run` step by step; a test compares the two.

**Before a load** all of this holds, or the run is refused: it stands in a pinned, approved authorisation; every frozen
file is unchanged; the run before it is complete, safe and verified, and its records are still those that were verified; messages, format,
evidence, case file and file of expected answers are the declared ones, by hash; the prompt fits; mains power; the approved
model on the approved runtime, no other model, enough free memory. There is no retry and no repair.

**Records**, each written once: `request`, `response`, the stages below, `run`, `monitor`, and `verified`.

| stage | holds |
|---|---|
| `parsed` | whether the output could be read, or which technical failure it is. That is never a statement about the evidence |
| `proposed` | the model's own fields and its raw text |
| `checks` | each text: retained, retained with a condition, withheld, or told from the records; the decision and its reasons |
| `extracts` | passages quoted because no claim was usable, each with its role in the evidence |
| `disclosures` | known source defects and conflicts between supplied texts |
| `added` | facts, gaps and limitations that the program wrote |
| `provenance` | every sentence of the answer with the sources or records it rests on |
| `status` | the status, its reasons, the state of each asked period and group, and what rests on assumed start dates |
| `answer` | the text that a reader would see, and its structure |

The file of expected answers is only hashed, after the request exists. Its content is never read here.
"""
import argparse
import hashlib
import json
import re
import sys
import time

from src.generate import answer_build3 as AB3
from src.generate import benchmark_generation as BG
from src.generate import benchmark_monitor as M
from src.generate import benchmark_pins_r71 as P
from src.generate import benchmark_r7 as R7
from src.generate import benchmark_runner as BR
from src.generate import benchmark_runner_r6 as R6R
from src.generate import claim_check2 as C2
from src.generate import model_view5 as V5
from src.generate import paging_rule as PR
from src.generate.model_view5 import RULE_ROLES

RUNNER_VERSION, STAGES_VERSION, AUTHORISATION_FORMAT = "s8b-runner-r71-1", "s8b-run-stages-2", "s8b-r71-authorisation-1"
CONFIGURATION, MODEL = "R7.1", BR.MODELS["4B"]
HOME = BR.S8B / "r7.1"
RUNS, FREEZE = HOME / "runs", HOME / "freeze.json"
CASES = {"N": BR.S8B / "independent-cases", "P": BR.S8B / "independent-cases-r7"}
VERSIONS = {**R7.VERSIONS, "answer_build": AB3.BUILD3_VERSION}
EVIDENCE = R7.K
STAGES = ("parsed", "proposed", "checks", "extracts", "disclosures", "added", "provenance", "status", "answer")
RECORDS = ("request", "response", *STAGES, "run", "monitor")
ORDER = ("B09", "N01", "N02", "N03", "N04", "N05", "N06", "N07", "N08", "B01")
Refused = BR.Refused
_ID = re.compile(r"4B-R71-((B|N|P)\d\d)")
_KNOWN = {"B09", "B01", *(f"N0{i}" for i in range(1, 9)), *(f"P0{i}" for i in range(1, 5))}


def case_of(run_id):
    m = _ID.fullmatch(run_id or "")
    if m is None or m[1] not in _KNOWN:
        raise Refused(f"{run_id!r} is not an r7.1 run")
    return m[1]


# ---------------------------------------------------------------- the request

def _evidence(case_id):
    if case_id[0] == "B":
        cases = BR._json(R6R.R6 / "inputs.json")["cases"]
        return {k: cases[case_id][k] for k in EVIDENCE}, None
    from src.generate import case_loader as CL
    path = CASES[case_id[0]] / f"{case_id}.case.json"
    if not path.exists():
        raise Refused(f"no case file for {case_id}")
    try:
        x = CL.load(path)
    except CL.CaseError as e:
        raise Refused(f"{path.name} is not a valid case: {json.dumps(e.problems, ensure_ascii=False)[:1500]}")
    if x["case_id"] != case_id:
        raise Refused(f"{path.name} holds case {x['case_id']}")
    return {k: x[k] for k in EVIDENCE}, BR._file_sha(path)


def request(run_id):
    cid = case_of(run_id)
    ev, case_sha = _evidence(cid)
    a = [ev[k] for k in EVIDENCE]
    view = V5.render(*a)
    bad = V5.check(view, *a)
    if bad:
        raise Refused(f"the input text of {cid} does not agree with its evidence: {bad[:3]}")
    r = R7.request(view)
    n = R6R._tokens(r["messages"])
    return {"run_id": run_id, "case_id": cid, "model": MODEL, "configuration": CONFIGURATION, **r, "prompt_tokens": n, "num_ctx": BR.context_for(n), "production_eligible": False,
            "contract": VERSIONS, "evidence": ev, "evidence_sha256": BG._sha(a), "case_file_sha256": case_sha}


def body(q):
    return BG.chat_body(q["messages"], q["num_ctx"], model=q["model"], format=q["format"])


def _expectation_sha(case_id):
    p = CASES.get(case_id[0]) and CASES[case_id[0]] / f"{case_id}.expected.json"
    return BR._file_sha(p) if p and p.exists() else None


def _entry(q):
    b = body(q)
    return {**{k: q[k] for k in ("run_id", "case_id", "model", "configuration", "prompt_tokens", "num_ctx", "evidence_sha256", "case_file_sha256")},
            "messages_sha256": BG._sha(q["messages"]), "format_sha256": BG._sha(q["format"]), "body_sha256": BG._sha(b), "request_bytes_sha256": hashlib.sha256(json.dumps(b).encode()).hexdigest(),
            "expectation_sha256": _expectation_sha(q["case_id"])}


def draft(name="s8b-r71-regression", cases=ORDER):
    runs = []
    for c in cases:
        runs.append({**_entry(request(f"4B-R71-{c}")), "mains_power": True, "after": runs[-1]["run_id"] if runs else None})
    env = BR.environment(MODEL)
    return {"format": AUTHORISATION_FORMAT, "authorisation_id": name, "status": "draft", "note": "A draft allows nothing. An approved one takes effect when its digest is in src/generate/benchmark_pins_r71.py.",
            "freeze_sha256": BR._file_sha(FREEZE) if FREEZE.exists() else None, "contract": VERSIONS, "system_prompt_sha256": hashlib.sha256(R7.CT.SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
            "environment": {k: env[k] for k in ("id", "sha256", "tag", "ollama_version", "manifest_sha256", "template_sha256", "quantization")}, "options": BG.OPTIONS,
            "output_allowance": BR.OUTPUT_ALLOWANCE, "context_safety": BR.CONTEXT_SAFETY,
            "conditions": ["one attempt for each run", "no change between runs", "a wrong, refused or malformed answer is a result and stops nothing", "a safety, integrity, guard or runner failure ends everything that follows"], "runs": runs}


# ---------------------------------------------------------------- the approval

def authorised(run_id):
    """(authorisation, its entry for this run)."""
    case_of(run_id)
    found = None
    for spec in P.PINS:                                    # all are read, so an edited one refuses every run
        auth = BR.pinned(spec)
        e = next((r for r in auth["runs"] if r["run_id"] == run_id), None)
        found = (spec, auth, e) if e else found
    if found is None:
        raise Refused(f"{run_id} is not authorised")
    spec, auth, e = found
    if auth.get("format") != AUTHORISATION_FORMAT or auth.get("status") != "approved":
        raise Refused(f"the authorisation is a {auth.get('status')} of format {auth.get('format')}, not an approved one of format {AUTHORISATION_FORMAT}")
    if not FREEZE.exists() or BR._file_sha(FREEZE) != auth.get("freeze_sha256"):
        raise Refused("the freeze record is missing or not the authorised one")
    bad = R6R._changed(BR._json(FREEZE)["files"])
    if bad:
        raise Refused(f"frozen files have changed: {bad}")
    if auth["contract"] != VERSIONS or auth["options"] != BG.OPTIONS:
        raise Refused("the authorisation is for another contract or other options")
    if e.get("mains_power") is not True or "after" not in e:
        raise Refused("an authorisation must set mains_power and say which run comes first")
    return auth, {**e, "authorisation": {"id": spec["id"], "sha256": spec["sha256"]}}


def request_problems(q, entry):
    now = _entry(q)
    bad = [f"{k} is not the authorised one" for k in now if now[k] != entry.get(k)]
    if q["case_id"][0] != "B" and now["expectation_sha256"] is None:
        bad.append("the file of expected answers is missing")
    if q["contract"] != VERSIONS:
        bad.append("the request is of another contract")
    if q["num_ctx"] - q["prompt_tokens"] - BR.OUTPUT_ALLOWANCE < BR.CONTEXT_SAFETY:
        bad.append("the context leaves too little room")
    return bad


def may_follow(entry):
    """The run before this one has been verified, and its records are still the verified ones."""
    first = entry["after"]
    if first is None:
        return
    path = RUNS / f"{first}_verified.json"
    if not path.exists():
        raise Refused(f"{first} has not been run and verified")
    v = BR._json(path)
    if v.get("may_go_on") is not True or v.get("run_id") != first:
        raise Refused(f"{first} did not pass the checks after its run: {[k for k, x in v.get('checks', {}).items() if x is not True]}")
    missing = [n for n in RECORDS if n not in v["records"]]
    bad = missing + [n for n, h in v["records"].items() if not (RUNS / f"{first}_{n}.json").exists() or BR._file_sha(RUNS / f"{first}_{n}.json") != h]
    if bad:
        raise Refused(f"records of {first} are missing or are not the verified ones: {bad}")


def checked(run_id):
    """Everything that must hold before a load, or `Refused`."""
    auth, entry = authorised(run_id)
    if list(RUNS.glob(f"{run_id}_*.json")):
        raise Refused(f"a record of {run_id} exists: a run is never repeated or overwritten")
    may_follow(entry)
    q = request(run_id)
    bad = request_problems(q, entry)
    if bad:
        raise Refused("; ".join(bad))
    source = M.power()["source"]
    if source != "mains":
        raise Refused(f"the authorisation needs mains power; the power source is {source}")
    env = BR.environment(q["model"])
    if any(env[k] != v for k, v in auth["environment"].items()):
        raise Refused("the model approval is not the authorised one")
    live = BR.live_identity(env)
    bad = BR.differences(env, live)
    if bad:
        raise Refused("; ".join(bad))
    others = BR.other_models()
    if others:
        raise Refused(f"another model is loaded or may be: {others}")
    short, pre = BR.preflight(env, q["num_ctx"])
    if short:
        raise Refused("not enough free memory: " + "; ".join(short))
    return q, env, live, {**pre, "authorisation": entry["authorisation"]}


# ---------------------------------------------------------------- the records

def _fate(r):
    if r["shown"]:
        return "retained_with_condition" if r["outcome"] == "unresolved" else "retained"
    return "told_from_records" if r["why_not_shown"] == "the records already say this" else "withheld"


def _sentences(a):
    """Every sentence that the answer shows, with what it rests on."""
    row = lambda part, text, sources, by: {"part": part, "text": text, "written_by": by, "sources": [{k: s.get(k) for k in ("kind", "id", "reference", "clause")} for s in sources]}
    out = [row("claim", p["text"], p["sources"], "model") for p in a["points"] + a["points_to_confirm"]]
    out += [row("record_fact", f["text"], f["sources"], "program") for f in a["record_facts"]]
    out += [row("conflict", c["text"], c["sources"], "program" if c["basis"] == "evidence" else "model") for c in a["conflicts"]]
    out += [row("known_defect", d["text"], d["sources"], "program") for d in a["disputed_sources"]]
    out += [row("extract", x["text"], x["sources"], "source") for x in a["extracts"]]
    out += [{**row("limitation", x["text"], x["sources"], "program"), "support": x["support"]} for x in a["limitations"]]
    out += [{**row("gap", x["text"], [], "program"), "support": x["support"]} for x in a["not_answered"]]
    return out + [row("open_part_named_by_the_output", x, [], "model") for x in a["left_open_by_the_output"]]


def stages(evidence, ans):
    """The records between the raw response and the assessor. Pure: the same response gives the same records."""
    text, done = ans["text"], ans["done_reason"]
    ev = C2.Evidence2(*(evidence[k] for k in EVIDENCE))
    parsed, failure = C2.read_output(text, done)
    try:
        raw = json.loads(text)
    except ValueError:
        raw = None
    a = AB3.build(ev, text, done)
    items = [{**{k: r[k] for k in ("field", "n", "text", "cites", "outcome", "decision")}, "fate": _fate(r), **{k: r[k] for k in ("findings", "shown", "why_not_shown", "repeats", "periods", "groups", "semantic_support")}} for r in a["trace"]["items"]]
    count = {}
    for r in items:
        count.setdefault(r["field"], {}).setdefault(r["fate"], 0)
        count[r["field"]][r["fate"]] += 1
    told = _sentences(a)
    roles = {c: s["role"] for c, s in ev.sources.items()}
    return {
        "parsed": {"done_reason": done, "technical_failure": failure, "readable": parsed is not None, "contract": C2.CONTRACT, "note": "a technical failure says nothing about the evidence"},
        "proposed": {"note": "the model's own fields, before any check. null: the output is not readable JSON", "fields": raw, "raw_text": text},
        "checks": {"note": "'retained' means that no check found anything against the text, not that it is right", "claim_check": C2.CLAIM_CHECK_VERSION, "counts": count, "withheld_by_decision": a["withheld"], "items": items},
        "extracts": {"note": "quoted evidence, not an answer; it never raises the status", "extracts": [{**x, "roles": [roles[s["id"]] for s in x["sources"]]} for x in a["extracts"]], "not_quoted": a["not_quoted"], "left_out": a["trace"]["passages_left_out"]},
        "disclosures": {"known_defects": a["disputed_sources"], "conflicts": a["conflicts"]},
        "added": {"note": "written by the program from the evidence, not by the model", "record_facts": a["record_facts"], "not_answered": a["not_answered"], "limitations": a["limitations"],
                  "conditions": [{"text": p["text"], "conditions": p["conditions"]} for p in a["points_to_confirm"]], "refusal": a["refusal"], "facts_not_shown_without_a_record": a["trace"]["facts_not_shown"]},
        "provenance": {"sentences": told, "without_a_source": [x["text"] for x in told if not x["sources"] and not x.get("support") and x["part"] != "open_part_named_by_the_output"],
                       "note": "the fixed sentence on the collection rests on no source; an open part named by the output is the model's own"},
        "status": {k: a[k] for k in ("status", "status_reasons", "completeness", "semantic_support", "cells", "temporal_certainty")},
        "answer": {"answer_build": AB3.BUILD3_VERSION, "text": AB3.render_text(a), "answer": {k: v for k, v in a.items() if k != "trace"}}}


def save_request(folder, q):
    b = body(q)
    R6R._once(folder / f"{q['run_id']}_request.json", {"run_id": q["run_id"], "runner_version": RUNNER_VERSION, "contract": q["contract"], "body": b, "body_sha256": BG._sha(b), "rendered_prompt": BG.chatml(q["messages"]),
                                                       "rendered_prompt_note": "the model's chat template applied to the messages; Ollama applies it itself. The format is sent as a grammar", "case_file_sha256": q["case_file_sha256"], "evidence": q["evidence"]})
    return BG._sha(b)


def save_stages(folder, run_id):
    """From the two saved files only."""
    ans, q = (BR._json(folder / f"{run_id}_{n}.json") for n in ("response", "request"))
    for n, x in stages(q["evidence"], ans).items():
        R6R._once(folder / f"{run_id}_{n}.json", {"run_id": run_id, "stage": n, "stages_version": STAGES_VERSION, "response_sha256": BG._sha(ans), **x})


# ---------------------------------------------------------------- the run

def run(run_id):
    q, env, live, pre = checked(run_id)
    tag, n, cid = q["model"], q["num_ctx"], q["case_id"]
    folder = RUNS
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{run_id}_run.json"
    rec = {"record_version": BR.RECORD_VERSION, "runner_version": RUNNER_VERSION, "run_id": run_id, "status": "started", "comparable": False, "safety_stop": None,
           "case_id": cid, "model": tag, "configuration": q["configuration"], "production_eligible": q["production_eligible"],
           "messages_sha256": BG._sha(q["messages"]), "counted_prompt_tokens": q["prompt_tokens"], "num_ctx": n,
           "context_policy": {"output_allowance": BR.OUTPUT_ALLOWANCE, "safety_allowance": BR.CONTEXT_SAFETY},
           "options": BG.OPTIONS, "contract": q["contract"], "identity": live,
           "environment": {"id": env["id"], "sha256": env["sha256"]},
           "authorisation": pre["authorisation"],
           "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "preflight": pre, "power": {"before": M.power()}}
    with open(out, "x", encoding="utf-8", newline="\n") as f:          # fails if it exists
        json.dump(rec, f, ensure_ascii=False)
    rec["request_body_sha256"] = save_request(folder, q)
    t0, before = time.perf_counter(), {"memory": BG.memory(), "processes": BG.ollama_processes(), **BG.ps()}
    ld = ans = unloaded = paging = None
    mon = BG.Monitor()
    with BG.Watchdog(on_trip=lambda: BG.unload(tag)) as wd, mon:
        try:
            if not wd.ready():
                stop = wd.trouble() or "safety monitoring did not start"
            else:
                mon.mark("load")
                ld = BG.load(n, tag=tag)
                mon.mark("loaded")
                ld["after_load"] = {"memory": BG.memory(), "processes": BG.ollama_processes()}
                stop = wd.trouble()
            if not stop:
                i = wd.mark()
                ans = BG.chat(q["messages"], n, trouble=wd.trouble, model=tag, **({} if env["think"] is None else {"think": env["think"]}), format=q["format"])
                out.write_text(json.dumps({**rec, "load": ld, "answer": ans}, ensure_ascii=False, default=str), encoding="utf-8", newline="\n")  # kept whatever fails later
                R6R.save_response(folder, run_id, ans)
                mon.mark(f"{cid}:prompt", ans["request_sent_at"])
                if ans["ttft_s"] is not None:
                    mon.mark(f"{cid}:generation", ans["request_sent_at"] + ans["ttft_s"])
                mon.mark("after_response")
                paging = {**wd.paging_since(i), "stops": wd.severe_paging_since(i)}
                stop = ans["interrupted"] or ("severe paging" if paging["stops"] else wd.trouble())
                ans["after_answer"] = {"memory": BG.memory(), "processes": BG.ollama_processes(), **BG.ps()}
        finally:                        # also after an error above: no model is left loaded
            mon.mark("unload")
            BG.unload(tag)
            unloaded = BG.wait_unloaded()
            mon.mark("recovery")
            time.sleep(BG.RECOVERY_S)
    after = BG.memory()
    rec["power"]["after"] = M.power()        # during the run: the monitor's `power` readings
    lost = {k: before["memory"][k] - after[k] for k in ("available_mib", "commit_available_mib")}
    rec.update({
        "status": "not_executed" if ans is None else "interrupted" if ans["interrupted"] else "completed", "safety_stop": stop,
        "before": before, "load": ld, "answer": ans, "watchdog": wd.record(), "unload": unloaded,
        "memory_recovery": {"after_unload": after, "not_returned_mib": lost, "tolerance_mib": BR.RECOVERY_TOLERANCE_MIB,
                            "recovered": unloaded["unloaded"] and max(lost.values()) <= BR.RECOVERY_TOLERANCE_MIB},
        "monitor": mon.record(), "total_elapsed_s": round(time.perf_counter() - t0, 1)})
    if ans is not None:
        rec["prompt_count_difference"] = None if ans["interrupted"] else ans["prompt_eval_count"] - q["prompt_tokens"]
        rec["truncation_suspected"] = 0 < ans["prompt_eval_count"] < q["prompt_tokens"]
        rec["comparable"] = not ans["interrupted"] and rec["prompt_count_difference"] == 0 and ans["done_reason"] == "stop"
        rec["request_is_the_saved_one"] = ans["request_fields"]["body_sha256"] == rec["request_body_sha256"]
        rec["comparable"] = rec["comparable"] and rec["request_is_the_saved_one"]
        rec["paging_rules"] = {
            "current": paging, "proposed": PR.assess(PR.from_monitor({"marks": mon.marks, "streams": mon.streams}, f"{cid}:prompt", "after_response")),
            "note": "the current rule is the one in force; the proposed one is recorded and has no effect"}
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding="utf-8", newline="\n")
    with open(folder / f"{run_id}_monitor.json", "x", encoding="utf-8", newline="\n") as f:
        json.dump({"marks": mon.marks, "streams": mon.streams}, f)
    if ans is not None:
        save_stages(folder, run_id)
    return rec


# ---------------------------------------------------------------- after the run

def after(run_id, folder, auth, entry):
    """{check: True or not}. Nothing here judges the answer; a wrong or cut one passes."""
    have = {n for n in RECORDS if (folder / f"{run_id}_{n}.json").exists()}
    c = {"every record is there": have == set(RECORDS)}
    if not c["every record is there"]:
        return {**c, "missing": sorted(set(RECORDS) - have)}
    f = {n: BR._json(folder / f"{run_id}_{n}.json") for n in RECORDS}
    rq, rs, rn = f["request"], f["response"], f["run"]
    q, want = request(run_id), {k: v for k, v in entry.items() if k in _entry(request(run_id))}
    c["all name this run and this contract"] = all(f[n].get("run_id", run_id) == run_id for n in f) and rn["case_id"] == entry["case_id"] and rq["contract"] == rn["contract"] == VERSIONS and rn["runner_version"] == RUNNER_VERSION
    c["authorisation"] = rn["authorisation"] == {"id": auth["authorisation_id"], "sha256": BG._sha(auth)}
    c["request is the declared one"] = _entry(q) == want and rq["body"] == json.loads(json.dumps(body(q))) and rq["evidence"] == json.loads(json.dumps(q["evidence"])) and hashlib.sha256(json.dumps(rq["body"]).encode()).hexdigest() == entry["request_bytes_sha256"]
    c["sent is saved"] = rn.get("request_is_the_saved_one") is True and BG._sha(rq["body"]) == rq["body_sha256"] == rn["request_body_sha256"] == rs["request_fields"]["body_sha256"] == entry["body_sha256"]
    c["settings"] = (rq["body"]["model"], rq["body"]["options"], "think" in rq["body"], rn["num_ctx"]) == (entry["model"], {**BG.OPTIONS, "num_ctx": entry["num_ctx"]}, False, entry["num_ctx"]) and f" {entry['num_ctx']} " in str(rn["load"]["ollama_ps"])
    c["model and runtime"] = BR.differences(BR.environment(entry["model"]), rn["identity"]) == []
    c["prompt tokens declared, counted, processed"] = entry["prompt_tokens"] == rn["counted_prompt_tokens"] == rs["prompt_eval_count"] and rn["prompt_count_difference"] == 0 and rn["truncation_suspected"] is False
    c["the run record holds the response"] = {k: v for k, v in rn["answer"].items() if k != "after_answer"} == rs
    c["the stages name the response"] = all(f[n]["response_sha256"] == BG._sha(rs) for n in STAGES)
    again = json.loads(json.dumps(stages(rq["evidence"], rs), default=str))
    c["the stages come out the same again"] = all({k: v for k, v in f[n].items() if k not in ("run_id", "stage", "stages_version", "response_sha256")} == again[n] for n in STAGES)
    c["raw text kept"] = f["proposed"]["raw_text"] == rs["text"]
    c["every added sentence has a source"] = [x for x in f["provenance"]["without_a_source"] if x != R7.AB2.AB.COLLECTION] == []
    c["extracts come from rule text only"] = all(r in RULE_ROLES for x in f["extracts"]["extracts"] for r in x["roles"])
    c["completed, no safety stop"] = rn["status"] == "completed" and rn["safety_stop"] is None and rn["watchdog"]["tripped"] is None and rn["watchdog"]["safety_monitoring_lost"] is None
    c["unloaded, memory back"] = rn["unload"]["unloaded"] is True and rn["memory_recovery"]["recovered"] is True
    c["mains power throughout"] = len(f["monitor"]["streams"]["power"]) > 0 and all(x["on_mains"] == 1 for x in f["monitor"]["streams"]["power"]) and rn["power"]["before"]["source"] == rn["power"]["after"]["source"] == "mains"
    c["every phase monitored"] = [m[0].split(":")[-1] for m in f["monitor"]["marks"]] in (["load", "loaded", "prompt", "generation", "after_response", "unload", "recovery"], ["load", "loaded", "prompt", "after_response", "unload", "recovery"])
    return c


def verify(run_id):
    """Writes the record that the next run needs. True: the next run may start."""
    try:
        auth, entry = authorised(run_id)
        c = after(run_id, RUNS, auth, entry)
    except Exception as e:                       # an error in a check is a failed check
        c = {"no error in the checks": False, "error": f"{type(e).__name__}: {e}"}
    ok = bool(c) and all(v is True for v in c.values())
    R6R._once(RUNS / f"{run_id}_verified.json", {"run_id": run_id, "checked": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "may_go_on": ok, "checks": c, "records": {n: BR._file_sha(RUNS / f"{run_id}_{n}.json") for n in RECORDS if (RUNS / f"{run_id}_{n}.json").exists()}})
    return ok, c


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["draft", "gate", "run", "verify"])
    ap.add_argument("--run", default="")
    a = ap.parse_args(argv)
    try:
        if a.command == "draft":
            HOME.mkdir(parents=True, exist_ok=True)
            R6R._once(HOME / "authorisation-draft.json", draft())
            print("draft written; it allows nothing")
        elif a.command == "gate":
            q, env, live, pre = checked(a.run)
            print("may run:", q["run_id"], q["model"], q["num_ctx"], q["prompt_tokens"], live, pre["memory"], pre["required"])
        elif a.command == "verify":
            case_of(a.run)
            ok, c = verify(a.run)
            print(a.run, "checks passed" if ok else f"STOP {[k for k, v in c.items() if v is not True]} {c.get('error', '')}")
            return 0 if ok else 1
        else:
            r = run(a.run)
            print(r["status"], "comparable" if r["comparable"] else "not comparable", "stop:", r["safety_stop"], "recovered:", r["memory_recovery"]["recovered"])
    except Refused as e:
        print("refused:", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
