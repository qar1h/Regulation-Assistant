"""Writes performance.json for the four runs. No model. Usage: guarded.sh LABEL make_performance.py. The measuring function is that of the r7.1 reports, read from its file."""
import json
from pathlib import Path
from statistics import median

B = Path("data/benchmark/s8b")
A, R = B / "r7.3/acceptance", B / "r7.3/runs"
L = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
g = {"L": L}
exec("def perf" + (B / "r7.1/make_report.py").read_text(encoding="utf-8").split("def perf", 1)[1].split("\n\n\n")[0], g)
runs = {i: g["perf"](R / f"4B-R73-{i}_run.json", R / f"4B-R73-{i}_monitor.json") for i in ("P01", "P02", "P03", "P04")}
for i, p in runs.items():
    r = L(R / f"4B-R73-{i}_run.json")
    p["started_at"], p["model_ram_and_commit_used_mib"] = r["started_at"], {k: p["free_before_mib"][k] - p["lowest_free_mib"][k] for k in ("ram", "commit")}
s = {k: {"median": round(median(p[k] for p in runs.values()), 2), "lowest": min(p[k] for p in runs.values()), "highest": max(p[k] for p in runs.values())} for k in ("prompt_tokens", "output_tokens", "load_s", "first_token_s", "prompt_tokens_per_s", "output_tokens_per_s", "inference_s", "complete_s", "hottest_zone_c", "hottest_gpu_c")}
x = {"record_id": "s8b-r73-performance-1", "runs": {("P03 version 2" if i == "P03" else i): p for i, p in runs.items()}, "four_runs": s, "environment_before_each_run": {i: L(A / f"environment/4B-R73-{i}.json")["measured"] for i in runs},
     "refused_reading": "environment/4B-R73-P01-refused-1.json", "series": {"first_start": L(R / "4B-R73-P01_run.json")["started_at"], "last_check": L(R / "4B-R73-P04_verified.json")["checked"]},
     "note": "Other questions and other output lengths than in earlier experiments: no controlled comparison is possible."}
(A / "performance.json").write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(runs, indent=0)[:9000]); print(json.dumps(s))
