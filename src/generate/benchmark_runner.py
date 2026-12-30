"""S8-B: model-aware runner for the declared comparison. A benchmark harness, NOT production.

    python -m src.generate.benchmark_runner prepare            # r4 inputs and token counts; loads nothing
    python -m src.generate.benchmark_runner gate --run ID      # every check before a load; loads nothing
    python -m src.generate.benchmark_runner run  --run ID      # one authorised run
    python -m src.generate.benchmark_runner assess --run ID    # deterministic checks of a finished answer

A run id is `<model>-<configuration>-<case>`, e.g. `4B-C-B09`.

| configuration | what the model reads |
|---|---|
| A | the original r2 request (`s8b-prompt-1`) |
| B | r3's compact view without scope labels (`s8b-prompt-2`): a control, only inside an authorised run |
| C | r4's corrected compact view (`s8-model-view-2`, `s8b-prompt-3`) |
| D | r5's view with the scope, relationship and concise-answer corrections (`benchmark_r5.py`); also the acceptance cases |
| R6 | the frozen r6 contract (`benchmark_runner_r6.py`): its own ids, approvals, output format and records |

The 8B (`8B-D-A01` to `8B-D-A10`) gets the 4B's messages unchanged. Only its template differs, and `think: false` is sent.

**Nothing loads unless all of this holds.** The run is named in the pinned authorisation; its record does
not exist; the run it must follow is complete, was not stopped, and has a written review; the messages are
the authorised ones, by hash; the context holds prompt + 1,024 output + 256 safety; the model has a
pinned approval and is exactly that model on exactly that runtime; no other model is loaded; RAM and commit
meet the model's own approved minimum.

**One attempt.** The record is created before the load, so an interrupted or crashed run cannot be repeated
under its id. Safety is the harness's own: the same watchdog, floors, paging stop, time limit and unload
(`benchmark_generation`), told which model to unload. The proposed paging rule is only recorded.

**What a run may follow.** Stage A's entries need a complete, reviewed answer first. An entry with
`after_rule: safety_only` needs only that the earlier run ended safely with the declared prompt: a wrong or cut
answer is a failed result and stops nothing. An entry may add two conditions on the earlier run: no thinking text
(`think: false`), and memory peaks within the assumed ones (`assumed_peak_rise_mib`).

The original harness still runs the original 14B benchmark, unchanged.
"""
import argparse
import copy
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

from src.generate import benchmark_generation as BG
from src.generate import benchmark_monitor as M
from src.generate import benchmark_views as BV
from src.generate import paging_rule as PR

ROOT = Path(__file__).resolve().parents[2]
S8B = ROOT / "data" / "benchmark" / "s8b"
R2, R3, R4 = S8B / "r2", S8B / "r3", S8B / "r4"
RUNS, RUNS_D, REVIEWS = R4 / "runs", S8B / "r5" / "runs", S8B / "reviews"
TOKENS_8B = S8B / "r5" / "tokens-8b.json"
RECORD_VERSION = "s8b-run-record-1"

PROMPT_VERSION = "s8b-prompt-3"          # provisional
_ADDED = (" stated_by names the clause and quotes the source's own applicability sentence, with every condition in it. "
          "A record_document row names a document that only records mention. A title identifies a document; it never shows "
          "whom a rule applies to, whether it applied on a date, or what replaced what.")
SYSTEM_PROMPT = BV.SYSTEM_PROMPT.replace(BV.PROMPT_VERSION, PROMPT_VERSION).replace(BV.LAYOUT, BV.LAYOUT + _ADDED)

OUTPUT_ALLOWANCE, CONTEXT_SAFETY = BG.OPTIONS["num_predict"], 256
RECOVERY_TOLERANCE_MIB = 1024
OTHER_PROCESS_MIB = 1000                 # a Python process this large may hold a retrieval model
MODELS = {"14B": "qwen2.5:14b-instruct", "4B": "qwen3:4b-instruct", "8B": "qwen3:8b"}
# Both render plain ChatML. For the 4B, Ollama 0.40.26 prefers the template inside the weights file over the
# registry's, because it lists more capabilities (C76); `prepare` renders that template and compares.
FAMILY = {"qwen2.5:14b-instruct": "qwen2.5", "qwen3:4b-instruct": "qwen2.5"}
# Each approval is pinned by the digest of its canonical JSON: an edited file is refused.
ENVIRONMENTS = {
    "qwen2.5:14b-instruct": {"id": "s8b-env-1", "file": BG.ENVIRONMENT["file"], "sha256": BG.ENVIRONMENT["sha256"]},
    "qwen3:4b-instruct": {"id": "s8b-env-2", "file": S8B / "environment" / "s8b-env-2.json", "sha256": "fca13561bd3c8988cec0f208eddaf18ced1cb1252697741e40ba4e47bbcff642"},
    "qwen3:8b": {"id": "s8b-env-3", "file": S8B / "environment" / "s8b-env-3.json", "sha256": "06f0542c809b6d0cedc1a4af4a25a3a71121d95840fa18edfe551db6d90c1ee9"},
}
AUTHORISATION = {"id": "s8b-stage-a", "file": R4 / "authorisation-stage-a.json", "sha256": "b2817af85655b421f4084901e114ac92ff1518fd013f0ec97837b0704be35170"}
# Later authorisations, newest last. For a run that one of them names, it replaces Stage A's entry; Stage A's file and
# conditions stay as they are. `r4/authorisation-b01.json` is deliberately not listed: its input lacks an applicability
# statement (C78), and 4B-D-B01 takes its place.
LATER = ({"id": "s8b-r5-b09-b01", "file": S8B / "r5" / "authorisation-b09-b01.json", "sha256": "cc41b323bd524f491e618586c9d7ce888914b20e766ef86f0e6e4ee1d65957c2"},
         {"id": "s8b-r5-acceptance", "file": S8B / "r5" / "authorisation-acceptance.json", "sha256": "dcebf497d467a4b789d6a276c6fd5efe662960f2e49f8b163851c315521ac4db"},
         {"id": "s8b-8b-acceptance", "file": S8B / "r5" / "authorisation-acceptance-8b.json", "sha256": "d72bb90724a974b0ac3eca50ca746f560b4e895751ca69de466bcafc759042c6"})


class Refused(RuntimeError):
    """The run may not start. Nothing was loaded and nothing was written."""


def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _r6():
    from src.generate import benchmark_runner_r6 as R6R
    return R6R


def runs_dir(run_id):
    if _r6().is_r6(run_id):
        return _r6().RUNS
    return RUNS_D if re.match(r"\w+-D-", run_id) else RUNS


def pinned(spec):
    try:
        obj = _json(spec["file"])
    except (OSError, ValueError) as e:
        raise Refused(f"{spec['id']} is missing or unreadable: {type(e).__name__}")
    if BG._sha(obj) != spec["sha256"]:
        raise Refused(f"{spec['id']} differs from the approved one")
    return obj


# ---------------------------------------------------------------- what may run, and on what

def environment(tag):
    """The approved identity, runtime and minimum free memory of one model."""
    if tag not in ENVIRONMENTS:
        raise Refused(f"{tag} has no approval")
    spec = ENVIRONMENTS[tag]
    obj = pinned(spec)
    if tag == BG.MODEL["tag"]:
        try:
            BG.environment(_json(S8B / "r1" / "cases_declared.json"))
        except BG.AmendmentError as e:
            raise Refused(str(e))
        m, version = BG.MODEL, obj["approved_execution_version"]
        limits = {n: {"ram_mib": BG.FOOTPRINT_MIB[n] + BG.GUARD["margin_available_mib"], "commit_mib": BG.COMMIT_REQUIRED_MIB[n]}
                  for n in BG.CONTEXT_CHOICES}
        nature = BG.COMMIT_BASIS["nature"]
    else:
        m, version, r = obj["identity"], obj["ollama_version"], obj["requirements"]
        limits = {int(n): {"ram_mib": x["ram_required_mib"], "commit_mib": x["commit_required_mib"]} for n, x in r["per_context"].items()}
        nature = r["nature"]
    return {"id": spec["id"], "sha256": spec["sha256"], "tag": tag, "ollama_version": version,
            # /api/tags reports the registry manifest's digest. The 14B's approval pins only its short id: its
            # `manifest_sha256` is the hash of Ollama's own copy of the manifest, another number (C77).
            "manifest_sha256": m["ollama_id"] if tag == BG.MODEL["tag"] else m["manifest_sha256"],
            "template_sha256": m.get("template_in_use_sha256") or m["template_blob"].split(":")[1], "quantization": m["quantization"], "limits": limits, "limits_nature": nature,
            "think": obj.get("think_field"), "template_source": m.get("template_source")}


def live_identity(env):
    import requests
    tags = requests.get(BG.OLLAMA + "/api/tags", timeout=10).json()["models"]
    me = next((m for m in tags if m["name"] == env["tag"]), None)
    show = BG._post("/api/show", {"model": env["tag"]}, timeout=60).json() if me else None
    return {"ollama_version": BG.version(), "manifest_sha256": me["digest"] if me else None,
            "template_sha256": hashlib.sha256(show["template"].encode("utf-8")).hexdigest() if show else None,
            "template_source": show.get("template_source") if show else None,
            "quantization": show["details"]["quantization_level"] if show else None}


def differences(env, live):
    same = lambda k: (live.get(k) or "").startswith(env[k]) if k == "manifest_sha256" else live.get(k) == env[k]
    keys = ["ollama_version", "manifest_sha256", "template_sha256", "quantization"] + (["template_source"] if env["template_source"] else [])
    return [f"{k}: {live.get(k)!r}, approved {env[k]!r}" for k in keys if not same(k)]


def other_models():
    """Models that Ollama holds, and Python processes large enough to hold a retrieval model."""
    import requests
    out = [f"ollama: {m['name']}" for m in requests.get(BG.OLLAMA + "/api/ps", timeout=10).json().get("models") or []]
    return out + [f"{p['name']} pid {p['pid']}: {p['private_mib']} MiB" for p in M.processes()
                  if p["name"].lower().startswith("python") and p["pid"] != os.getpid() and p["private_mib"] >= OTHER_PROCESS_MIB]


def preflight(env, num_ctx):
    m, need = BG.memory(), env["limits"][num_ctx]
    short = [f"{name}: {have} MiB free, {want} needed" for name, have, want in (
        ("RAM", m["available_mib"], need["ram_mib"]), ("commit", m["commit_available_mib"], need["commit_mib"])) if have < want]
    return short, {"num_ctx": num_ctx, "memory": m, "required": need, "nature": env["limits_nature"], "guard": BG.GUARD}


def authorised(run_id):
    if _r6().is_r6(run_id):
        return _r6().authorised(run_id)
    found = None
    for spec in (AUTHORISATION, *LATER):         # all are read, so an edited one refuses every run
        entry = next((r for r in pinned(spec)["runs"] if r["run_id"] == run_id), None)
        if entry is not None:
            found = {**entry, "authorisation": {"id": spec["id"], "sha256": spec["sha256"]}}
    if found is None:
        raise Refused(f"{run_id or 'no run'} is not authorised")
    return found


def may_follow(entry):
    """The run that must come first: complete, usable, not stopped, memory back, and reviewed."""
    first = entry["after"]
    if first is None:
        return
    path = runs_dir(first) / f"{first}_run.json"
    if not path.exists():
        raise Refused(f"{first} has not been run")
    r = _json(path)
    if entry.get("after_rule") == "safety_only":
        if r["status"] != "completed" or r["safety_stop"] or not r["memory_recovery"]["recovered"] or r["prompt_count_difference"] != 0 or r["truncation_suspected"]:
            raise Refused(f"{first} did not end safely with its declared prompt: status {r['status']}, safety stop {r['safety_stop']!r}, "
                          f"memory recovery {r['memory_recovery']}, prompt count difference {r.get('prompt_count_difference')}")
        if entry.get("think") is False and (r["answer"]["thinking_text"] or "<think>" in r["answer"]["text"]):
            raise Refused(f"{first} holds thinking text although thinking was turned off")
        for k, most in (entry.get("assumed_peak_rise_mib") or {}).items():
            rise = r["before"]["memory"][k] - r["watchdog"]["lowest"][k]
            if rise > most:
                raise Refused(f"{first} used more memory than assumed: {k} fell by {rise} MiB, {most} assumed")
        return
    if r["status"] != "completed" or not r["comparable"] or r["safety_stop"] or not r["memory_recovery"]["recovered"]:
        raise Refused(f"{first}: status {r['status']}, comparable {r.get('comparable')}, safety stop {r.get('safety_stop')!r}, "
                      f"memory recovery {r.get('memory_recovery')}")
    try:
        rv = _json(REVIEWS / f"s8b-review-{first}.json")
    except (OSError, ValueError):
        raise Refused(f"{first} has no written review")
    if rv.get("run_sha256") != _file_sha(path) or rv.get("safe_to_continue") is not True:
        raise Refused(f"the review of {first} is of another record or does not say that it is safe to continue")


# ---------------------------------------------------------------- the request

def context_for(prompt_tokens):
    """The smallest approved context holding the whole prompt, the full output and the safety allowance."""
    need = prompt_tokens + OUTPUT_ALLOWANCE + CONTEXT_SAFETY
    n = next((n for n in BG.CONTEXT_CHOICES if n >= need), None)
    if n is None:
        raise Refused(f"no approved context holds {need} tokens; the prompt is never cut")
    return n


def messages(configuration, case_id):
    if configuration == "A":
        p = _json(R2 / "cases_prepared.json")[case_id]
        return BG.render(p["compact"], p["notes"]), False
    view = _json((R3 if configuration == "B" else R4) / "inputs.json")["cases"][case_id][configuration]
    ms = BV.messages(view, experiment=True)          # also refuses chat-control tokens
    if configuration == "C":
        ms = [{"role": "system", "content": SYSTEM_PROMPT}, ms[1]]
    return ms, view["production_eligible"]


def chat_8b(ms):
    """What Ollama 0.40.26 builds for qwen3:8b with `think: false`, from the registry template `template_source` names.
    `tests.test_benchmark_8b` reads the template file itself and compares."""
    system, user = ms
    return (f"<|im_start|>system\n\n{system['content']}<|im_end|>\n<|im_start|>user\n{user['content']} /no_think<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n")


def request(run_id):
    if _r6().is_r6(run_id):
        return _r6().request(run_id)
    m = re.fullmatch(r"8B-D-(A\d\d)", run_id)
    if m:                                        # the 4B's request, for another model
        from src.generate import benchmark_r5 as R5
        rows = _json(TOKENS_8B)["cases"]
        if m[1] not in rows:
            raise Refused(f"{run_id!r} is not a run id")
        n = rows[m[1]]["prompt_tokens"]
        return {**R5.request(f"4B-D-{m[1]}"), "run_id": run_id, "model": MODELS["8B"], "prompt_tokens": n, "num_ctx": context_for(n), "think": False}
    if runs_dir(run_id) is RUNS_D:
        from src.generate import benchmark_r5 as R5
        return R5.request(run_id)
    m = re.fullmatch(r"(14B|4B)-([ABC])-(B\d\d)", run_id)
    if m is None:
        raise Refused(f"{run_id!r} is not a run id")
    tag, conf, cid = MODELS[m[1]], m[2], m[3]
    ms, eligible = messages(conf, cid)
    n = _json(R4 / "tokens.json")["cases"][cid][conf]["prompt_tokens"][tag]
    return {"run_id": run_id, "case_id": cid, "model": tag, "configuration": conf, "messages": ms, "production_eligible": eligible,
            "prompt_tokens": n, "num_ctx": context_for(n)}


def request_problems(q, entry):
    bad = [f"{k}: {q[k]!r}, authorised {entry[k]!r}" for k in ("run_id", "case_id", "model", "configuration", "prompt_tokens", "num_ctx")
           if q[k] != entry[k]]
    if BG._sha(q["messages"]) != entry["messages_sha256"]:
        bad.append("the messages are not the authorised ones")
    if q.get("think") is not entry.get("think"):
        bad.append(f"think: {q.get('think')!r}, authorised {entry.get('think')!r}")
    if q["configuration"] == "R6":
        bad += _r6().request_problems(q, entry)
    room = q["num_ctx"] - q["prompt_tokens"] - OUTPUT_ALLOWANCE
    if room < CONTEXT_SAFETY:
        bad.append(f"context {q['num_ctx']} leaves {room} tokens after prompt and output; the safety allowance is {CONTEXT_SAFETY}")
    return bad


def checked(run_id):
    """Everything that must hold before a load, or `Refused`."""
    entry = authorised(run_id)
    if (runs_dir(run_id) / f"{run_id}_run.json").exists():
        raise Refused(f"a record of {run_id} exists: a run is never repeated or overwritten")
    may_follow(entry)
    q = request(run_id)
    bad = request_problems(q, entry)
    if bad:
        raise Refused("; ".join(bad))
    source = M.power()["source"]
    if entry.get("mains_power") and source != "mains":
        raise Refused(f"the authorisation needs mains power; the power source is {source}")
    env = environment(q["model"])
    live = live_identity(env)
    bad = differences(env, live)
    if bad:
        raise Refused("; ".join(bad))
    others = other_models()
    if others:
        raise Refused(f"another model is loaded or may be: {others}")
    short, pre = preflight(env, q["num_ctx"])
    if short:
        raise Refused("not enough free memory: " + "; ".join(short))
    return q, env, live, {**pre, "authorisation": entry["authorisation"]}


# ---------------------------------------------------------------- the run

def run(run_id):
    q, env, live, pre = checked(run_id)
    tag, n, cid, r6 = q["model"], q["num_ctx"], q["case_id"], q["configuration"] == "R6"
    folder = runs_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{run_id}_run.json"
    rec = {"record_version": RECORD_VERSION, "run_id": run_id, "status": "started", "comparable": False, "safety_stop": None,
           "case_id": cid, "model": tag, "configuration": q["configuration"], "production_eligible": q["production_eligible"],
           "messages_sha256": BG._sha(q["messages"]), "counted_prompt_tokens": q["prompt_tokens"], "num_ctx": n,
           "context_policy": {"output_allowance": OUTPUT_ALLOWANCE, "safety_allowance": CONTEXT_SAFETY},
           "options": BG.OPTIONS, "answer_schema_version": q["contract"]["answer_schema"] if r6 else BG.SCHEMA_VERSION, "identity": live,
           "environment": {"id": env["id"], "sha256": env["sha256"]},
           "authorisation": pre["authorisation"],
           "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "preflight": pre, "power": {"before": M.power()}}
    with open(out, "x", encoding="utf-8", newline="\n") as f:          # fails if it exists
        json.dump(rec, f, ensure_ascii=False)
    if r6:
        rec["request_body_sha256"] = _r6().save_request(folder, q)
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
                ans = BG.chat(q["messages"], n, trouble=wd.trouble, model=tag, **({} if env["think"] is None else {"think": env["think"]}), **({"format": q["format"]} if r6 else {}))
                out.write_text(json.dumps({**rec, "load": ld, "answer": ans}, ensure_ascii=False, default=str), encoding="utf-8", newline="\n")  # kept whatever fails later
                if r6:
                    _r6().save_response(folder, run_id, ans)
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
        "memory_recovery": {"after_unload": after, "not_returned_mib": lost, "tolerance_mib": RECOVERY_TOLERANCE_MIB,
                            "recovered": unloaded["unloaded"] and max(lost.values()) <= RECOVERY_TOLERANCE_MIB},
        "monitor": mon.record(), "total_elapsed_s": round(time.perf_counter() - t0, 1)})
    if ans is not None:
        rec["prompt_count_difference"] = None if ans["interrupted"] else ans["prompt_eval_count"] - q["prompt_tokens"]
        rec["truncation_suspected"] = 0 < ans["prompt_eval_count"] < q["prompt_tokens"]
        rec["comparable"] = not ans["interrupted"] and rec["prompt_count_difference"] == 0 and ans["done_reason"] == "stop"
        if r6:                          # the saved request is what was sent, or the run proves nothing
            rec["request_is_the_saved_one"] = ans["request_fields"]["body_sha256"] == rec["request_body_sha256"]
            rec["comparable"] = rec["comparable"] and rec["request_is_the_saved_one"]
        rec["paging_rules"] = {
            "current": paging, "proposed": PR.assess(PR.from_monitor({"marks": mon.marks, "streams": mon.streams}, f"{cid}:prompt", "after_response")),
            "note": "the current rule is the one in force; the proposed one is recorded and has no effect"}
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding="utf-8", newline="\n")
    with open(folder / f"{run_id}_monitor.json", "x", encoding="utf-8", newline="\n") as f:
        json.dump({"marks": mon.marks, "streams": mon.streams}, f)
    if r6 and ans is not None:
        _r6().save_stages(folder, run_id)
    return rec


# ---------------------------------------------------------------- deterministic checks (not a verifier)

def assess(text, case_id):
    """The original checks, plus the deterministic criteria of the r3 declaration. It certifies nothing:
    citation support, institution, completeness and unsupported claims are read by the assessor."""
    p = copy.deepcopy(_json(R2 / "cases_prepared.json")[case_id])
    names = _json(R4 / "inputs.json")["cases"][case_id]["record_names"]["names"]
    return checks(text, next(c for c in BG.CASES if c["case_id"] == case_id), p["compact"], p["generation_input"], names)


def checks(text, case, compact, gi, names):
    for r in compact["records"]:                 # the names the model could see with each record
        ids = {r.get("document_id"), *(v for k, v in r.items() if k in ("superseding", "superseded")), *(r.get("identities") or {}).values()}
        r["names"] = [names[str(d)] for d in ids if str(d) in names]
    out = BG.evaluate_output(text, compact, case)
    if not out["json_valid"] or out["schema_errors"]:
        return out
    ans, flags = json.loads(text), out["flags"]
    cards, cits, _ = BG._index(compact)
    compares = gi["task"]["compare"] is not None
    if ans["answer_status"] != "refused" and any(v is not None for v in ans["refusal"].values()):
        flags.append("refusal_filled_although_not_refused")
    if ans["answer_status"] == "partially_answered" and not ans["unsupported_parts"]:
        flags.append("partial_answer_lists_no_unsupported_part")
    if ans["answer_status"] == "answered" and ans["unsupported_parts"]:
        flags.append("answered_with_unsupported_parts")
    for c in ans["claims"]:
        if (c["comparison_side"] != "none") is not compares:
            flags.append(f"{c['claim_id']}:comparison_side_{c['comparison_side']}")
        segs = {(cits.get(x) or cards.get(x))["segment_id"] for x in c["citation_ids"] if x in cits or x in cards}
        if segs and segs != {c["segment_id"]}:
            flags.append(f"{c['claim_id']}:segment_differs_from_cited_card")
    return out


# ---------------------------------------------------------------- commands

def embedded_template_is_chatml(source, ms):
    from jinja2.sandbox import ImmutableSandboxedEnvironment
    t = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.loopcontrols"]).from_string(source)
    return all(t.render(messages=ms, tools=None, add_generation_prompt=True, enable_thinking=x) == BG.chatml(ms) for x in (True, False))


def tokenizer_identity(tag, weights, tc, ms):
    """Is our local tokenizer the one inside the weights file, and is its chat template plain ChatML?"""
    from src.generate import benchmark_gguf as GG
    md = GG.metadata(weights)
    t, mg = md["tokenizer.ggml.tokens"], md["tokenizer.ggml.merges"]
    local = tc.tok.get_vocab()
    state = json.loads(tc.tok.backend_tokenizer.to_str())["model"]["merges"]
    same_ids = all(i < len(t) and t[i] == w for w, i in local.items())
    extra = [w for i, w in enumerate(t) if i >= len(local)]
    return {"model": tag, "weights_file_tokenizer": {"model": md["tokenizer.ggml.model"], "pre": md.get("tokenizer.ggml.pre"), "tokens": len(t),
                                                    "merges": len(mg), "tokens_sha256": BG._sha(t), "merges_sha256": BG._sha(mg),
                                                    "adds_start_token": bool(md.get("tokenizer.ggml.add_bos_token", False))},
            "local_tokenizer": BG.TOKENIZER["name"], "same_token_ids": same_ids,
            "tokens_only_in_weights_file": {"count": len(extra), "all_padding": all(re.fullmatch(r"\[PAD\d+\]", w) for w in extra), "first": extra[:3]},
            "same_merges": [" ".join(x) if isinstance(x, list) else x for x in state] == mg,
            "embedded_chat_template": {"sha256": hashlib.sha256(md["tokenizer.chat_template"].encode("utf-8")).hexdigest(),
                                       "renders_our_request_as_plain_chatml": embedded_template_is_chatml(md["tokenizer.chat_template"], ms)},
            "architecture": {k: v for k, v in md.items() if not k.startswith("tokenizer.") and isinstance(v, (int, float, str)) and len(str(v)) < 200}}


def cmd_prepare(a):
    from src.generate import model_view as V, model_view_check as VC, record_names as RN
    prep, r3, cat, cases, toks = _json(R2 / "cases_prepared.json"), _json(R3 / "inputs.json"), RN.catalogue(), {}, {}
    for cid, p in prep.items():
        gi, L = p["generation_input"], r3["cases"][cid]["scope_labels"]
        N = RN.names(gi, cat)
        view = V.render2(gi, L, N)
        bad = VC.check(view, gi, L, N)
        if bad:
            raise SystemExit(f"{cid}: {bad[:3]}")
        cases[cid] = {"record_names": N, "C": view}
    BV._write(R4 / "inputs.json", {
        "inputs_version": "s8b-inputs-r4", "revises": {"file": "../r3/inputs.json", "sha256": _file_sha(R3 / "inputs.json"), "configuration": "C only"},
        "view_version": V.VIEW2_VERSION, "prompt_version": PROMPT_VERSION, "system_prompt": SYSTEM_PROMPT, "user_template": BG.USER_TEMPLATE,
        "scope_labels": "those of r3, unchanged", "cases": cases}, once=True)
    tc = BG.TokenCounter()
    blobs = Path.home() / ".ollama" / "models" / "blobs"
    weights = {BG.MODEL["tag"]: BG.MODEL["weights_blob"], MODELS["4B"]: _json(S8B / "environment" / "proposal-qwen3-4b-instruct.json")["identity"]["weights_blob"]}
    ident = {t: tokenizer_identity(t, blobs / b.replace(":", "-"), tc, messages("C", "B01")[0]) for t, b in weights.items()}
    for cid in prep:
        toks[cid] = {}
        for conf in "ABC":
            ms = messages(conf, cid)[0]
            n = {t: tc.count(BV.chat_text(ms, f)) for t, f in FAMILY.items()}
            toks[cid][conf] = {"prompt_tokens": n, "num_ctx": {t: context_for(x) for t, x in n.items()}}
        print(cid, {c: (x["prompt_tokens"][MODELS["4B"]], x["num_ctx"][MODELS["4B"]]) for c, x in toks[cid].items()})
    BV._write(R4 / "tokens.json", {
        "nature": "measured prompt sizes with each model's own chat template; the schema is enforced while decoding and adds no prompt tokens (0 in both 14B runs)",
        "context_policy": {"output_allowance": OUTPUT_ALLOWANCE, "safety_allowance": CONTEXT_SAFETY, "contexts": list(BG.CONTEXT_CHOICES)},
        "tokenizers": ident, "cases": toks}, once=True)
    print({t: {k: v for k, v in x.items() if k != "architecture"} for t, x in ident.items()})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["prepare", "gate", "run", "assess"])
    ap.add_argument("--run", default="")
    a = ap.parse_args(argv)
    if a.command == "prepare":
        return cmd_prepare(a)
    try:
        if a.command == "assess" and _r6().is_r6(a.run):
            raise Refused("an r6 answer is assessed by reading its sources, on the assessment form; there is no automatic assessment")
        if a.command == "assess":
            folder = runs_dir(a.run)
            out = folder / f"{a.run}_checks.json"
            r = _json(folder / f"{a.run}_run.json")
            if r["status"] != "completed":
                raise Refused(f"{a.run} is {r['status']}: only a completed answer is assessed")
            if folder is RUNS_D:
                from src.generate import benchmark_r5 as R5
                res = R5.assess(r["answer"]["text"], r["case_id"], r["answer"]["done_reason"])
            else:
                res = assess(r["answer"]["text"], r["case_id"])
            with open(out, "x", encoding="utf-8", newline="\n") as f:
                json.dump({"run_id": a.run, "run_sha256": _file_sha(folder / f"{a.run}_run.json"), "nature": "deterministic checks, not a verifier", **res}, f, indent=1, ensure_ascii=False)
            print(json.dumps(res, ensure_ascii=False, indent=1))
            return 0
        if a.command == "gate":
            q, env, live, pre = checked(a.run)
            print("may run:", q["run_id"], q["model"], q["num_ctx"], q["prompt_tokens"], live, pre["memory"], pre["required"])
            return 0
        r = run(a.run)
        print(r["status"], "comparable" if r["comparable"] else "not comparable", "stop:", r["safety_stop"], "recovered:", r["memory_recovery"]["recovered"])
    except Refused as e:
        print("refused:", e)
        return 2
    return 0


if __name__ == "__main__":
    from src.generate.benchmark_runner import main as _main          # the imported module, so that one `Refused` exists
    sys.exit(_main())
