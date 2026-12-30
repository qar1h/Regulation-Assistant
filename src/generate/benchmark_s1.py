"""S1 and nothing else (`S1_VERSION`): the first of the four smoke questions, on `pipeline4`, while the thermal stop of 30 December 2026 is waiting.

    python -m src.generate.benchmark_s1 freeze | check               # offline
    python -m src.generate.benchmark_s1 run S1                       # once; refused without everything below

S1 names a range of days that the parser does not read. So the expected way is: read, sent back, written down. No index, no store, no model.

- **This gives no permission for a real model.** `run` takes away from its own process, for good: the index, the graph and the evaluation files, the
  libraries of store and models, and every network connection.
- S2, S3 and S4 are suspended and refused by name, and so is any other text.
- It starts only if the freeze holds, the approval of the review names this freeze and S1 alone, the waiting stop is the frozen one, and
  **the project owner has said in their own words, at most 30 minutes ago, that they are present, that the computer is ready, and that S1 alone may run.**
  An approval of the review is not that confirmation. Nobody else writes `presence/S1.json`.
- A question that began is never started again, also after a failure.

The question file is the one of both earlier freezes, byte for byte. They stay as they are. Whether the answer is right is left to a reader.
"""
import argparse
import hashlib
import json
import os
import pathlib
import sys
import time
from datetime import date, datetime

from src import model_gate
from src import operations as O
from src import pipeline4 as P
from src.retrieve import validity as V

S1_VERSION = "s94-s1-only-1"
ROOT = V.ROOT
FOLDER = ROOT / "data/benchmark/s9.4/smoke-s1"
EARLIER = (ROOT / "data/benchmark/s9.1/smoke", ROOT / "data/benchmark/s9.2/smoke")
OVERLAP = "The smoke questions were selected from development requirements. Their overlap with the protected evaluation set has not been assessed."
OWNER_CONFIRMS = ("physically_present", "mains_power", "ventilation_unobstructed", "unnecessary_applications_closed", "permission_for_s1_only")
PRESENCE_MINUTES = 30
LIBRARIES = ("qdrant_client", "torch", "sentence_transformers", "transformers")
CLOSED = ("data/index/", "data/graph/", "data/baseline", "data/eval/", "data/backups/", "data/notes/phase4_", "data/notes/phase5_s1_reachability", "data/notes/decisions_applied")
PARSER = ("src/retrieve/range_guard.py", "src/retrieve/query_guard.py", "src/retrieve/query_parser.py", "src/retrieve/query_dates.py", "src/retrieve/query_refs.py", "src/retrieve/contracts.py")
PARSER_READS = ("data/parsed/documents.jsonl", "data/parsed/live_documents.jsonl")
RAN = ["query_understanding", "period_resolution", "clarification", "final_answer"]
_opened, _last = [], None


class SmokeRefused(RuntimeError):
    """The question may not be started. Nothing was done with it."""


def sha_of(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def _json(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def _write(p, x, mode="w"):
    with open(p, mode, encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(x, indent=1, ensure_ascii=False, default=str) + "\n")


# ------------------------------------------------------------ the freeze

def _state(folder):
    q, cfg = _json(folder / "questions.json"), P.resolve("final")
    s = q["questions"]["S1"]
    code = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*.py") if p.relative_to(ROOT / "src").parts[0] not in ("eval", "baseline"))
    return {"implementation": {"file": "src/pipeline4.py", "version": P.PIPELINE4_VERSION, "sha256": sha_of(ROOT / "src/pipeline4.py"), "successor_of": "src/pipeline3.py"},
            "question": {"id": "S1", "text": s["question"], "text_sha256": hashlib.sha256(s["question"].encode("utf-8")).hexdigest(), "reader": s["reader"], "file_sha256": sha_of(folder / "questions.json")},
            "parser": {"entry": "range_guard.parse", "files": {f: sha_of(ROOT / f) for f in PARSER}, "reads": {f: sha_of(ROOT / f) for f in PARSER_READS}},
            "configuration": {"name": q["configuration"], "fingerprint": cfg.fingerprint, "reference_date": q["reference_date"], "trace_purpose": q["trace_purpose"], "tracing": O.tracing(), "policy_sha256": O.thermal_policy().sha256,
                              "files": {f: sha_of(ROOT / f) for f in ("config.yaml", "pipeline.yaml", "operations.yaml")}},
            "expected_path": {"route": "parser_only", "stages_that_run": RAN, "outcome": s["outcomes"][0], "code": s["code"], "endpoints": s["endpoints"], "searches": s["searches"]},
            "forbidden": {"files": list(CLOSED), "libraries": list(LIBRARIES), "network": "every connection", "questions": "every one but S1"},
            "thermal_stop": P.waiting(), "overlap_with_the_evaluation": OVERLAP, "files": {f: sha_of(ROOT / f) for f in code}}


def freeze(folder=FOLDER):
    folder = pathlib.Path(folder)
    if (folder / "freeze.json").exists():
        raise SmokeRefused("a freeze exists; a new one needs a new folder")
    if {sha_of(folder / "questions.json")} != {sha_of(e / "questions.json") for e in EARLIER}:
        raise SmokeRefused("the question file is not that of the earlier freezes")
    _write(folder / "freeze.json", {"freeze_version": S1_VERSION, "frozen_on": date.today().isoformat(), "earlier_freezes": {(e / "freeze.json").relative_to(ROOT).as_posix(): sha_of(e / "freeze.json") for e in EARLIER}, **_state(folder)}, "x")
    return _json(folder / "freeze.json")


def changed(folder=FOLDER):
    """What is no longer as it was frozen."""
    folder = pathlib.Path(folder)
    was, now = _json(folder / "freeze.json"), json.loads(json.dumps(_state(folder), default=str))
    return [k for k in now if k != "files" and was[k] != now[k]] + [f for f in sorted({*was["files"], *now["files"]}) if was["files"].get(f) != now["files"].get(f)]


# ------------------------------------------------------------ may it start?

def ready(k, folder=FOLDER):
    folder = pathlib.Path(folder)

    def need(ok, why):
        if not ok:
            raise SmokeRefused(f"{k}: {why}")
    need(k == "S1", "only S1 is authorised here; S2, S3 and S4 are suspended")
    need((folder / "freeze.json").exists(), "it is not frozen")
    fz = _json(folder / "freeze.json")
    need(P.waiting() == fz["thermal_stop"] and fz["thermal_stop"]["waiting"], "the thermal stop is not the one that was frozen")
    other = changed(folder)
    need(not other, f"changed since the freeze: {', '.join(other[:8])}")
    need((folder / "approval.json").exists(), "there is no approval of the review")
    a = _json(folder / "approval.json")
    need(a.get("freeze_sha256") == sha_of(folder / "freeze.json"), "the approval names another freeze")
    need(a.get("approved_by") and a.get("approved_on"), "the approval does not say by whom and when")
    need(a.get("questions") == ["S1"], "the approval is not for S1 alone")
    need(a.get("overlap_with_the_evaluation") == OVERLAP, "the approval does not have the sentence of the review about the overlap with the evaluation")
    need(not (folder / "results/S1.json").exists(), "it was started before, and a question is sent once")
    f = folder / "presence/S1.json"
    need(f.exists(), "the project owner has not confirmed that they are present, that the computer is ready and that S1 may run")
    o = _json(f)
    need(o.get("question") == "S1", f"the confirmation is for {o.get('question')}")
    need(o.get("confirmed_by") == "project owner", "the confirmation is not that of the project owner")
    need(str(o.get("words") or "").strip(), "the confirmation does not have the owner's words")
    missing = [c for c in OWNER_CONFIRMS if o.get(c) is not True]
    need(not missing, f"the owner has not confirmed: {', '.join(missing)}")
    minutes = (datetime.now().astimezone() - datetime.fromisoformat(o["given_at"])).total_seconds() / 60
    need(0 <= minutes <= PRESENCE_MINUTES, f"the owner confirmed {minutes:.0f} minutes ago")
    return fz


# ------------------------------------------------------------ what the process may not do

def forbid():
    """From here on, for the rest of this process. An audit hook cannot be taken away again."""
    def hook(event, args):
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            try:
                p = pathlib.Path(os.path.abspath(os.fsdecode(args[0]))).relative_to(ROOT).as_posix()
            except ValueError:
                return
            if p.lower().startswith("data/"):
                _opened.append(p)
            if p.lower().startswith(CLOSED):
                raise PermissionError(f"S1 may not open {p}")
        elif event == "import" and args and str(args[0]).split(".")[0] in LIBRARIES:
            raise PermissionError(f"S1 may not load {args[0]}")
        elif event == "socket.connect":
            raise PermissionError("S1 may not open a connection")
    sys.addaudithook(hook)


def _locked():
    try:
        model_gate.need("encoder")
        return False
    except model_gate.ModelsLocked:
        return True


def _temperatures():
    from src import thermal_sources as TS
    with TS.Zone() as z, TS.Card() as c:
        time.sleep(3)
        a, b = z.read(), c.read()
    return {"zone": None if a is None else a.celsius, "card": None if b is None else "off" if b.asleep else b.celsius}


def _stop():
    return {**P.waiting(), "modified": P.STOP_FILE.stat().st_mtime_ns}


# ------------------------------------------------------------ the checks

def verify(fz, r, facts):
    t, want, checks = r["trace"], fz["expected_path"], []
    st, ex = {s["stage"]: s for s in t["stages"]}, t["execution"]

    def check(name, ok, seen=None):
        checks.append({"check": name, "ok": bool(ok), "seen": seen})
    check("the expected outcome: the question is sent back", (r["outcome"], r["code"]) == (want["outcome"], want["code"]), [r["outcome"], r["code"]])
    p = st["period_resolution"]
    check("no day was put in the place of the range", p.get("endpoints") == want["endpoints"] and p.get("date_source") in (None, "none"), {"endpoints": p.get("endpoints"), "date_source": p.get("date_source")})
    check("nothing is said about the circulars, and every sentence is the program's", r["says_something_about_the_circulars"] is False and all(x["written_by"] == "program" for x in r["sentences"]), r["text"])
    check("the trace says parser only, and nothing loaded", ex["route"] == want["route"] and not any(ex["resources"].values()), ex)
    ran = [s["stage"] for s in t["stages"] if s["status"] == "ran"]
    check("only the stages before retrieval ran", ran == want["stages_that_run"] and not st["retrieval"].get("searches"), ran)
    check("the trace is complete, sound and saved", not r["trace_problems"] and r["trace_saved"]["saved"], r["trace_problems"] or r["trace_saved"])
    check("no index, graph or evaluation file was opened", not [f for f in facts["opened"] if f.lower().startswith(CLOSED)], facts["opened"])
    check("no store and no model library is in the process", not facts["libraries"], facts["libraries"])
    check("no encoder, reranker or generator was called, and all are locked", facts["models_locked"] and st["reranking"]["status"] == st["generation"]["status"] == "skipped" and not t["models"]["generator"]["runtime"]["requests_sent"], {s: st[s]["status"] for s in ("reranking", "generation")})
    frozen = fz["thermal_stop"]
    check("the thermal stop is unchanged", facts["stop_before"] == facts["stop_after"] and {k: facts["stop_after"].get(k) for k in frozen} == frozen, facts["stop_after"])
    limits, temps = O.thermal_policy().sensors, facts["temperatures_after"]
    check("no new safety condition", facts["runtime_before"] == facts["runtime_after"] and all(v == "off" or (v is not None and v < limits[k].stop_at) for k, v in temps.items()), {"temperatures": temps, "files": facts["runtime_after"]})
    return {"operational": "works" if all(c["ok"] for c in checks) else "does not work", "checks": checks, "answer": {"status": "to be read by a person", **fz["question"]["reader"]}}


# ------------------------------------------------------------ the one run

def _ask(spec, about):
    return P.Pipeline.load(about["configuration"], purpose=about["trace_purpose"]).ask(spec["question"], reference_date=date.fromisoformat(about["reference_date"]))


def run(k, folder=FOLDER):
    global _last
    folder = pathlib.Path(folder)
    fz, q = ready(k, folder), _json(folder / "questions.json")
    (folder / "results").mkdir(exist_ok=True)
    f = folder / "results/S1.json"
    runtime = lambda: sorted(p.name for p in P.STOP_FILE.parent.iterdir())
    facts = {"temperatures_before": _temperatures(), "stop_before": _stop(), "runtime_before": runtime()}
    about = {"s1_version": S1_VERSION, "question_id": k, "question": fz["question"]["text"], "freeze_sha256": sha_of(folder / "freeze.json"), "overlap_with_the_evaluation": OVERLAP, "owner": _json(folder / "presence/S1.json"), "started_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    _write(f, {**about, "state": "started"}, "x")                    # from here on S1 counts as asked
    try:
        forbid()
        _opened.clear()
        r = _last = _ask(q["questions"][k], q)
        facts.update(opened=sorted(set(_opened)), libraries=[m for m in LIBRARIES if m in sys.modules], models_locked=_locked(), stop_after=_stop(), runtime_after=runtime(), temperatures_after=_temperatures())
        kept = {**about, "trace": r["trace_saved"].get("file"), "outcome": r["outcome"], "code": r["code"], "text": r["text"], "execution": r["trace"]["execution"], "stage_seconds": {"whole": r["trace"]["seconds"], **{s["stage"]: s.get("seconds") for s in r["trace"]["stages"]}}, "facts": facts}
        _write(f, {**kept, "state": "judging"})
        _write(f, {**kept, "state": "finished", **verify(fz, r, facts)})
    except BaseException as e:
        _write(f, {**_json(f), "state": "failed", "error": f"{type(e).__name__}: {e}", "stop_now": _stop() if P.STOP_FILE.exists() else None})
        raise
    return _json(f)


def main():
    a = argparse.ArgumentParser(description="S1 alone, without index and model.")
    a.add_argument("what", choices=("freeze", "check", "run"))
    a.add_argument("question", nargs="?")
    a = a.parse_args()
    try:
        if a.what == "freeze":
            freeze()
            print("frozen:", sha_of(FOLDER / "freeze.json"))
        elif a.what == "check":
            print("changed since the freeze:", changed() or "nothing")
            for k in ("S1", "S2", "S3", "S4"):
                try:
                    ready(k)
                    print(f"{k}: may start")
                except SmokeRefused as e:
                    print("refused,", e)
        else:
            r = run(a.question)
            print(f"S1: {r['operational']}\n" + "\n".join(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f"   {c['seen']}") for c in r["checks"]))
            print(f"\ntemperatures {r['facts']['temperatures_before']} -> {r['facts']['temperatures_after']}, seconds {r['stage_seconds']['whole']:.2f}\n\n{r['text']}\n\nWhether this answer is right: {r['answer']['status']}")
            return r["operational"] != "works"
    except SmokeRefused as e:
        print("refused,", e)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
