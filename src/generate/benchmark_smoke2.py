"""The supervised smoke test (`SMOKE_VERSION`): the four frozen questions of `benchmark_smoke.py` under the thermal policy that the review of 30 December
2026 set, one at a time, with the project owner beside the computer.

    python -m src.generate.benchmark_smoke2 freeze | check                    # offline
    data/benchmark/s9.2/smoke/environment.ps1 S1                              # reads the idle computer
    python -m src.generate.benchmark_smoke2 run S1                            # real models; refused without everything below
    python -m src.generate.benchmark_smoke2 after S1                          # is everything given back?

The questions, the points for a reader and the earlier checks are unchanged. Beyond the conditions of `benchmark_smoke.ready`, a question starts only if:

- the approval has the sentence of the review about the overlap with the evaluation, word for word;
- **the project owner has said for this question that they are present and that the computer is ready.** `presence/S<n>.json` holds their words, at most
  30 minutes old. Nobody else can fill it in: an approval of the review is no statement about who sits at the computer;
- no thermal stop is waiting, and the check after the question before found everything given back.

`run` reads the index, lets the computer cool down from that, and waits for a cool minute under the guard before it reads the question. It writes the record first and judges afterwards, so a stopped question leaves its record too.
**No question is started twice, and none starts by itself.** Whether an answer is right is not decided here.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
from datetime import date, datetime

from src import model_gate, thermal
from src import pipeline2 as P
from src.generate import benchmark_smoke as _OLD
from src.retrieve import validity as V

SMOKE_VERSION = "s92-smoke-2"
ROOT = V.ROOT
FOLDER = ROOT / "data/benchmark/s9.2/smoke"
STOP_FILE = thermal.STOP_FILE
OVERLAP = "The smoke questions were selected from development requirements. Their overlap with the protected evaluation set has not been assessed."
OWNER_CONFIRMS = ("physically_present", "mains_power", "ventilation_unobstructed", "unnecessary_applications_closed")
PRESENCE_MINUTES = 30
NOT_RETURNED_MIB = 2000                 # programs of the desktop move by some hundred MiB; the smallest model here takes more than this
UNRESOLVED = "unresolved_applicability_evidence"
_B = V._second(_OLD, SMOKE_VERSION=SMOKE_VERSION, FOLDER=FOLDER)
SmokeRefused, sha_of, _json, _write = _B.SmokeRefused, _B.sha_of, _B._json, _B._write


def questions(folder=None):
    return _B.questions(folder or FOLDER)


def freeze(folder=None):
    return _B.freeze(folder or FOLDER)


def changed(folder=None):
    return _B.changed(folder or FOLDER)


# ------------------------------------------------------------ against the earlier freeze

WHY = {"src/__init__.py": "installs the lock on real models", "src/model_gate.py": "real models only under the running guard; closes the older ways to them", "src/thermal2.py": "temperatures by stage; a graphics card in use must answer",
       "src/pipeline2.py": "takes the lock, the guard and the evidence roles into the one way to real models; a cool minute before the question",
       "src/generate/evidence_v4.py": "evidence roles: a passage whose time is not settled is no support for an applicable rule", "src/generate/model_view8.py": "the same role in the text for the model",
       "src/generate/answer_build8.py": "the same role in the quoted passages and the answer", "src/generate/component3.py": "puts the three together",
       "src/generate/benchmark_smoke2.py": "this runner: the owner's presence, the record of a question, the check after it", "environment.ps1": "the graphics card may have 65 degrees at the start, before 75"}


def differences(folder=None):
    """This freeze against the one of 29 December, which stays as it is."""
    old, new = _json(_OLD.FOLDER / "freeze.json"), _json(pathlib.Path(folder or FOLDER) / "freeze.json")
    files = {f: {"what": "new" if f not in old["files"] else "gone" if f not in new["files"] else "changed", "earlier": old["files"].get(f), "now": new["files"].get(f), "why": WHY.get(f)}
             for f in sorted({*old["files"], *new["files"]}) if old["files"].get(f) != new["files"].get(f)}
    ids = {k: {"earlier": old["identities"].get(k), "now": new["identities"].get(k)} for k in sorted({*old["identities"], *new["identities"]}) if old["identities"].get(k) != new["identities"].get(k)}
    same = lambda k: old[k] == new[k]
    return {"earlier_freeze": {"file": _OLD.FOLDER.relative_to(ROOT).as_posix() + "/freeze.json", "sha256": sha_of(_OLD.FOLDER / "freeze.json"), "frozen_on": old["frozen_on"]},
            "questions_unchanged": old["files"]["questions.json"] == new["files"]["questions.json"], "models_unchanged": same("models"), "computer_unchanged": same("computer"), "tracing_unchanged": same("tracing"),
            "thermal_policy": {"earlier": old["policy_sha256"], "now": new["policy_sha256"], "why": "the limits of the review of 30 December 2026"}, "identities": ids, "files": files}


# ------------------------------------------------------------ may it start?

def ready(k, looked_at=None, folder=None):
    folder = pathlib.Path(folder or FOLDER)

    def need(ok, why):
        if not ok:
            raise SmokeRefused(f"{k}: {why}")
    need(not STOP_FILE.exists(), "a thermal stop is waiting for a decision of the review")
    a = folder / "approval.json"
    need(not a.exists() or _json(a).get("overlap_with_the_evaluation") == OVERLAP, "the approval does not have the sentence of the review about the overlap with the evaluation")
    spec, q = _B.ready(k, looked_at, folder), questions(folder)
    i = q["order"].index(k)
    if i:
        f = folder / "after" / f"{q['order'][i - 1]}.json"
        need(f.exists() and _json(f)["recovered"] is True, f"the check after {q['order'][i - 1]} is missing, or not everything was given back (after)")
    f = folder / "presence" / f"{k}.json"
    need(f.exists(), "the project owner has not confirmed that they are present and that the computer is ready")
    o = _json(f)
    need(o.get("question") == k and o.get("confirmed_by") == "project owner", f"the confirmation of the owner is for {o.get('question')}")
    need(str(o.get("words") or "").strip(), "the confirmation does not have the owner's words")
    missing = [c for c in OWNER_CONFIRMS if o.get(c) is not True]
    need(not missing, f"the owner has not confirmed: {', '.join(missing)}")
    minutes = (datetime.now().astimezone() - datetime.fromisoformat(o["given_at"])).total_seconds() / 60
    need(0 <= minutes <= PRESENCE_MINUTES, f"the owner confirmed {minutes:.0f} minutes ago")
    return spec


# ------------------------------------------------------------ the record and the checks

def record(r, facts):
    """What the review wants to see of each question, taken from the trace. Every part is there, also when the question was stopped before it."""
    t = r["trace"]
    st = {s["stage"]: s for s in t["stages"]}
    ran = {e["event"] for e in facts["events"]}
    heat, g = t.get("thermal") or {}, st["generation"]
    rec, searches = g.get("record") or {}, st["retrieval"].get("searches") or {}
    ranking = st["reranking"].get("ranking") or {}
    given = {(x["search_key"], i["text_hash"]) for x in st["reranking"].get("segments") or [] for items in x["lists"].values() for i in items}
    texts = lambda key, pool: [{"rerank_position": rk.get("rerank_position"), "score": rk.get("score"), "document_ids": h["document_ids"], "entry_ids": h["entry_ids"], "dense_rank": h["dense_rank"], "bm25_rank": h["bm25_rank"], "given_to_the_model": (key, h["text_hash"]) in given}
                               for h in pool for rk in [next((x for x in ranking.get(key, []) if x["text_hash"] == h["text_hash"]), {})]]
    by_place = lambda x: (x["rerank_position"] is None, x["rerank_position"] or 0)
    highest = {n: s.get("highest") for n, s in (heat.get("sensors") or {}).items()}
    return {
        "execution": {"trace_id": t["trace_id"], "process": os.getpid(), "python": sys.version.split()[0], "components": t.get("components"), "models": t.get("models"), "guard": heat.get("guard_version"), "model_gate": model_gate.GATE_VERSION, "thermal_policy": heat.get("policy_id")},
        "configuration": t.get("configuration"),
        "models_invoked": {"encoder": facts["query_vector"] is not None, "reranker": "load_reranker" in ran, "generator": bool(g.get("model_called") or (g.get("runtime") or {}).get("requests_sent"))},
        "eligibility": st["eligibility"].get("segments") or [],
        "retrieved_and_reranked": [{"search_key": key, "search_date": x["search_date"], "eligible_entries": x["eligible_entries"], "texts": sorted(texts(key, x["pool"]), key=by_place)} for key, x in searches.items()],
        "evidence": [{**{k: c.get(k) for k in ("card_id", "segment_id", "role", "supports_applicable_rule", "applicable_rule_support")}, "citations": c["citations"]} for c in st["evidence_preparation"].get("cards") or []],
        "generator_left_out": st["sufficiency_and_skipping"].get("skipped"),
        "raw_output": g.get("raw_output"), "generation": {k: g.get(k) for k in ("state", "code", "detail", "done_reason", "halt", "request_sha256")}, "claim_decisions": st["claim_checking"].get("decisions"),
        "answer_text": r["text"], "outcome": {"outcome": r["outcome"], "code": r["code"], "kind": r.get("kind")}, "sentences": r["sentences"],
        "stage_seconds": {"whole": t["seconds"], **{s["stage"]: s.get("seconds") for s in t["stages"]}}, "waited_until_cool": {"before_the_question": heat.get("before_the_question"), "before_a_model": heat.get("waits")},
        "memory": {**facts["memory"], "generator": {k: rec.get(k) for k in ("num_ctx", "prompt_tokens", "load", "watchdog", "preflight", "memory_not_returned_mib")}},
        "temperatures": {"highest": highest, "by_stage": heat.get("by_stage") or [], "stop": heat.get("stop"), "sensors": heat.get("sensors"), "history": heat.get("history")},
        "slowed_down_by_heat": sorted({x for s in heat.get("by_stage") or [] for x in s["throttled"]}),
        "cancellation": heat.get("cancellation"), "unloading": {"retrieval_models": [e["event"] for e in facts["events"]], "generator": rec.get("unload")}}


def _roles_sent(request):
    """{citation: role} as they stand in the text for the model. The texts of the circulars, between <<<P and P>>>, are not read."""
    out, role, inside = {}, None, None
    for x in request["messages"][-1]["content"].split("\n"):
        if inside:
            inside = None if x == inside else inside
        elif m := re.fullmatch(r"<<<(P\d+) (\S+)", x):
            inside = f"{m[1]} {m[2]}>>>"
        elif x.startswith("passage "):
            role = x.split(" | ")[1]
        elif role and (m := re.match(r"(E\d+\.\d+) document ", x)):
            out[m[1]] = role
    return out


def verify(k, q, r, facts):
    checks = []

    def check(name, ok, seen=None):
        checks.append({"check": name, "ok": bool(ok), "seen": seen})
    t, spec = r["trace"], q["questions"][k]
    st, heat = {s["stage"]: s for s in t["stages"]}, t.get("thermal") or {}
    if r.get("kind") == "technical":                              # stopped or failed: most of the other checks have nothing to look at
        check("the question was worked on to its end", False, [r["outcome"], r["code"], (heat.get("stop") or {}).get("text")])
        check("the trace is complete and sound", not r["trace_problems"], r["trace_problems"])
        base = {"operational": "does not work", "answer": {"status": "no answer to judge", **{x: spec["reader"][x] for x in ("right", "wrong", "source")}}}
    else:
        try:
            base = _B.verify(k, q, r, facts)
            checks += base["checks"]
        except Exception as e:                                  # a record that cannot be checked is a finding, and must not lose the answer
            check("the record can be checked", False, f"{type(e).__name__}: {e}")
            base = {"operational": "does not work", "answer": {"status": "to be read by a person", **{x: spec["reader"][x] for x in ("right", "wrong", "source")}}}
        called = [s for s, on in (("encoder", facts["query_vector"]), ("reranker", facts["events"]), ("generator", st["generation"].get("model_called"))) if on]
        stages = {s["stage"]: s for s in heat.get("by_stage") or []}
        told = lambda s: s in stages and all(x["highest"] is not None or x["asleep"] for x in stages[s]["sensors"].values()) and (s != "generator" or all(x["highest"] is not None for x in stages[s]["sensors"].values()))
        check("temperatures were written down for every stage with a model", all(map(told, called)), [s for s in called if not told(s)])
        check("the computer was cool for a minute before the question", heat.get("before_the_question"), heat.get("before_the_question"))
        slowed = sorted({x for s in stages.values() for x in s["throttled"]})
        check("the hardware did not slow down because of heat", not slowed, slowed)
        cards = st["evidence_preparation"].get("cards") or []
        open_ = {(o["segment_id"], o["document_id"]) for o in spec["open_validity"]}
        mine = [c for c in cards if any((c["segment_id"], x["document_id"]) in open_ for x in c["citations"])]
        ids, request = [x["citation_id"] for c in mine for x in c["citations"]], st["generation"].get("request")
        sent = _roles_sent(request) if request else {}
        check("evidence with an unsettled time is nowhere given as the rule", all(c["role"] == UNRESOLVED and not c["supports_applicable_rule"] for c in mine) and all(sent.get(i) in (None, "background_only") for i in ids)
              and (not request or not open_ or all(i in sent for i in ids)), {"roles": [c["role"] for c in mine], "sent_as": {i: sent.get(i) for i in ids}})
    check("the models are locked again", not facts["gate_open_after"])
    return {**base, "checks": checks, "operational": "works" if all(c["ok"] for c in checks) and base["operational"] == "works" else "does not work"}


# ------------------------------------------------------------ one question with the real models

class _Memory(threading.Thread):
    """The least free memory in each stage, and the most that this process held. Reads two counters of Windows four times a second."""

    def __init__(self, module, guard):
        super().__init__(daemon=True)
        self.module, self.guard, self.by_stage, self.start_value, self._end = module, guard, {}, module.memory(), threading.Event()

    def run(self):
        while not self._end.wait(.25):
            m = self.module.memory()
            s = self.by_stage.setdefault(self.guard._stage or "outside a model", dict(m))
            for k in ("available_mib", "commit_available_mib"):
                s[k] = min(s[k], m[k])

    def stop(self):
        self._end.set()
        self.join(2)
        return {"at_the_start": self.start_value, "lowest_free_by_stage": self.by_stage, "at_the_end": self.module.memory()}


def _load(q):
    from src.generate.benchmark_runtime_parts import parts
    harness = parts()
    p = P.Pipeline.load(q["configuration"], harness=harness, purpose=q["trace_purpose"])
    return p, _Memory(harness[0], p.guard)


def cool_down(policy, sensors, pause=1.0):
    """Waits after the index was read, which heats the processor without any model, until no sensor is above its start value. It decides nothing: the guard
    begins afterwards with its own full minute and the same limits, and it is the guard that refuses or stops."""
    t, seen, now = time.monotonic(), {}, {}
    for s in sensors:
        s.open()
    try:
        while True:
            for s in sensors:
                x = s.read()
                now[s.name] = "off" if x is not None and x.asleep else None if x is None else x.celsius
                if isinstance(now[s.name], (int, float)):
                    seen[s.name] = max(now[s.name], seen.get(s.name, 0))
            cool = all(v == "off" or (v is not None and v <= policy.sensors[n].start_at_most) for n, v in now.items())
            if cool or time.monotonic() - t > policy.start_wait_s:
                return {"cool": cool, "seconds": round(time.monotonic() - t, 1), "highest": seen, "last": now}
            time.sleep(pause)
    finally:
        for s in sensors:
            s.close()


def _cool(p):
    from src import thermal_sources as TS
    return cool_down(p.guard.policy, [TS.Zone(), TS.Card()])


def close_evaluation_files():
    """From here on this process cannot open an evaluation file, a report made from them, or a backup. An audit hook cannot be taken away again."""
    def hook(event, args):
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            try:
                p = pathlib.Path(os.path.abspath(os.fsdecode(args[0]))).relative_to(ROOT).as_posix().lower()
            except ValueError:
                return
            if p.startswith(("data/eval/", "data/backups/", "data/notes/phase4_", "data/notes/phase5_s1_reachability", "data/notes/decisions_applied")):
                raise PermissionError(f"the smoke test may not open {p}")
    sys.addaudithook(hook)


def run(k, looked_at=None, folder=None):
    folder = pathlib.Path(folder or FOLDER)
    spec, q = ready(k, looked_at, folder), questions(folder)
    (folder / "results").mkdir(exist_ok=True)
    f = folder / "results" / f"{k}.json"
    about = {"smoke_version": SMOKE_VERSION, "question_id": k, "question": spec["question"], "freeze_sha256": sha_of(folder / "freeze.json"), "overlap_with_the_evaluation": OVERLAP, "owner": _json(folder / "presence" / f"{k}.json"),
             "started_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    _write(f, {**about, "state": "started"}, "x")                    # from here on this question counts as sent
    p = None
    try:
        p, memory = _load(q)
        p.start_cool = True
        about["after_reading_the_index"] = _cool(p)
        if memory:
            memory.start()
        r = p.ask(spec["question"], reference_date=date.fromisoformat(q["reference_date"]))
        facts = {**_B._facts(p), "memory": memory.stop() if memory else {}, "gate_open_after": model_gate._open is not None}
        _write(f, {**about, "state": "judging", "trace": r["trace_saved"].get("file"), "record": record(r, facts)})
        v = verify(k, q, r, facts)
    except BaseException as e:
        kept = _json(f)
        _write(f, {**kept, "state": "failed", "error": f"{type(e).__name__}: {e}", "thermal": p.guard.record() if p is not None and p.guard else None})
        raise
    _write(f, {**_json(f), "state": "finished", **v})
    return _json(f)


# ------------------------------------------------------------ after a question

def recovered(now, before):
    """What is not as it was before the question. Empty: everything was given back."""
    lost = {k: before[a] - now["memory"][b] for k, a, b in (("RAM", "free_ram_mib", "available_mib"), ("commit", "free_commit_mib", "commit_available_mib"))}
    return [*(["a model is still loaded: " + ", ".join(now["loaded"])] if now["loaded"] else []), *([f"not returned: {lost} MiB"] if max(lost.values()) > NOT_RETURNED_MIB else []), *(["a thermal stop is waiting"] if now["stop_file"] else []),
            *(["a sensor gives no temperature"] if None in now["temperatures"].values() else []), *([f"a smoke test is still running: {now['python']}"] if now["python"] else [])]


def after(k, folder=None):
    """Reads what the question left behind. Loads nothing, ends nothing."""
    import requests
    from src import thermal_sources as TS
    from src.generate import benchmark_generation as BG
    folder = pathlib.Path(folder or FOLDER)
    if _json(folder / "results" / f"{k}.json")["state"] == "started":
        raise SmokeRefused(f"{k}: it has not ended")
    with TS.Zone() as z, TS.Card() as c:
        time.sleep(3)
        a, b = z.read(), c.read()
    temps = {"zone": a.celsius, "card": None if b is None else "off" if b.asleep else b.celsius}
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -match 'benchmark_smoke2 run' }).ProcessId"], capture_output=True, text=True, timeout=60).stdout.split()
    now = {"loaded": [m["name"] for m in requests.get(BG.OLLAMA + "/api/ps", timeout=10).json().get("models") or []], "memory": BG.memory(), "temperatures": temps, "stop_file": STOP_FILE.exists(), "python": out}
    open_ = recovered(now, json.loads((folder / "environment" / f"{k}.json").read_text(encoding="utf-8-sig"))["measured"])
    (folder / "after").mkdir(exist_ok=True)
    x = {"question_id": k, "read": datetime.now().astimezone().isoformat(timespec="seconds"), "recovered": not open_, "open": open_, **now}
    _write(folder / "after" / f"{k}.json", x)
    return x


def main():
    a = argparse.ArgumentParser(description="The supervised smoke test. One question for each process.")
    a.add_argument("what", choices=("freeze", "check", "run", "after"))
    a.add_argument("question", nargs="?")
    a.add_argument("--looked-at")
    a = a.parse_args()
    try:
        if a.what == "freeze":
            freeze()
            _write(FOLDER / "differences.json", differences())
            print("frozen:", sha_of(FOLDER / "freeze.json"))
        elif a.what == "check":
            print("changed since the freeze:", changed() or "nothing")
            for k in questions()["order"]:
                try:
                    ready(k)
                    print(f"{k}: may start")
                except SmokeRefused as e:
                    print(f"refused, {e}")
        elif a.what == "after":
            x = after(a.question)
            print(json.dumps(x, indent=1))
            return not x["recovered"]
        else:
            close_evaluation_files()
            r = run(a.question, a.looked_at)
            x = r["record"]
            print(f"{r['question_id']}: {r['operational']}\n" + "\n".join(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f"   {c['seen']}") for c in r["checks"]))
            print(f"\nhighest temperatures {x['temperatures']['highest']}, seconds {x['stage_seconds']['whole']}, models {x['models_invoked']}\n\n{x['answer_text']}\n\nWhether this answer is right: {r['answer']['status']}")
            return r["operational"] != "works"
    except SmokeRefused as e:
        print("refused,", e)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
