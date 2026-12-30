"""The checks between two runs of approval B. Reads saved files only; loads no model; decides nothing about the quality of an answer.

    python data/benchmark/s8b/r6-infra/approval-b/after_run.py RUN [NEXT]      exit 0: the next run may start. 1: stop everything
"""
import hashlib, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from src.generate import benchmark_generation as BG, benchmark_runner as BR, benchmark_runner_r6 as R

NAMES = ("request", "response", "parsed", "proposed", "checks", "answer", "added", "run", "monitor")


def check(rid, folder, auth, entry, bytes_sha=None):
    c = {"nine records": all((folder / f"{rid}_{n}.json").exists() for n in NAMES)}
    if not c["nine records"]:
        return c
    f = {n: BR._json(folder / f"{rid}_{n}.json") for n in NAMES}
    rq, rs, rn = f["request"], f["response"], f["run"]
    q = R.request(rid)
    c["all name this run"] = all(f[n].get("run_id", rid) == rid for n in f) and rn["case_id"] == entry["case_id"]
    c["authorisation"] = rn["authorisation"] == {"id": auth["authorisation_id"], "sha256": BG._sha(auth)}
    c["request is the authorised one"] = (BG._sha(rq["body"]["messages"]) == entry["messages_sha256"] == rn["messages_sha256"] and BG._sha(rq["body"]["format"]) == entry["format_sha256"]
                                          and BG._sha(rq["evidence"]["generation_input"]) == entry["generation_input_sha256"] and rq["case_file_sha256"] == entry["case_file_sha256"] and rq["evidence"] == q["evidence"])
    c["request bytes"] = bytes_sha is None or hashlib.sha256(json.dumps(rq["body"]).encode()).hexdigest() == bytes_sha
    c["sent is saved"] = rn["request_is_the_saved_one"] is True and BG._sha(rq["body"]) == rq["body_sha256"] == rn["request_body_sha256"] == rs["request_fields"]["body_sha256"]
    c["settings"] = (rq["body"]["model"], rq["body"]["options"], "think" in rq["body"], rn["num_ctx"]) == (entry["model"], {**BG.OPTIONS, "num_ctx": entry["num_ctx"]}, False, entry["num_ctx"]) and f" {entry['num_ctx']} " in rn["load"]["ollama_ps"]
    c["model and runtime"] = BR.differences(BR.environment(entry["model"]), rn["identity"]) == []
    c["prompt tokens declared, counted, processed"] = entry["prompt_tokens"] == rn["counted_prompt_tokens"] == rs["prompt_eval_count"] and rn["prompt_count_difference"] == 0 and rn["truncation_suspected"] is False
    c["run record holds the response"] = {k: v for k, v in rn["answer"].items() if k != "after_answer"} == rs
    c["stages name the response"] = all(f[n]["response_sha256"] == BG._sha(rs) for n in R.STAGES)
    again = json.loads(json.dumps(R.stages(rq["evidence"], rs), default=str))
    c["stages come out the same again"] = all({k: v for k, v in f[n].items() if k not in ("run_id", "stage", "stages_version", "response_sha256")} == again[n] for n in R.STAGES)
    c["raw text kept"] = f["proposed"]["raw_text"] == rs["text"]
    c["completed, no safety stop"] = rn["status"] == "completed" and rn["safety_stop"] is None and rn["watchdog"]["tripped"] is None and rn["watchdog"]["safety_monitoring_lost"] is None
    c["unloaded, memory back"] = rn["unload"]["unloaded"] is True and rn["memory_recovery"]["recovered"] is True
    c["mains power throughout"] = len(f["monitor"]["streams"]["power"]) > 0 and all(x["on_mains"] == 1 for x in f["monitor"]["streams"]["power"]) and rn["power"]["before"]["source"] == rn["power"]["after"]["source"] == "mains"
    c["every phase monitored"] = [m[0].split(":")[-1] for m in f["monitor"]["marks"]] in (["load", "loaded", "prompt", "generation", "after_response", "unload", "recovery"], ["load", "loaded", "prompt", "after_response", "unload", "recovery"])
    return c


def main(rid, nxt=None):
    out = Path(__file__).parent / "after-run" / f"{rid}.json"
    c, auth = {}, None
    try:
        a = BR.authorised(rid)
        auth = next(BR.pinned(s) for s in R.P.PINS if s["id"] == a["authorisation"]["id"])
        entry = next(r for r in auth["runs"] if r["run_id"] == rid)
        c = check(rid, R.RUNS, auth, entry, auth["also_bound"]["request_bytes_sha256"][rid])
        if nxt:
            e = BR.authorised(nxt)
            BR.may_follow(e)
            c["next: authorised, has not run"] = not (R.RUNS / f"{nxt}_run.json").exists() and e["after"] == rid
    except Exception as e:
        c["no error in the check"] = False
        c["error"] = f"{type(e).__name__}: {e}"
    ok = bool(c) and all(v is True for v in c.values())
    out.parent.mkdir(exist_ok=True)
    with open(out, "x", encoding="utf-8", newline="\n") as f:
        json.dump({"run_id": rid, "checked": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "next": nxt, "may_go_on": ok, "checks": c}, f, ensure_ascii=False, indent=1)
    print(rid, "checks passed" if ok else f"STOP {[k for k, v in c.items() if v is not True]} {c.get('error', '')}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
