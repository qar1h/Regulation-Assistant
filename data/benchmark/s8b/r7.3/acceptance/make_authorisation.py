"""Writes the guard table and authorisation.json for P01, P02, P03 version 2 and P04. No model. Usage: guarded.sh LABEL make_authorisation.py"""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import launch as LA

R, B, G = LA.ready(), HERE.parents[1], HERE / "run_guard"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
IDS = [f"4B-R73-P0{i}" for i in range(1, 5)]
a = R.draft("s8b-r73-acceptance")
raw = {i: json.dumps(R.body(R.request(i))).encode() for i in IDS}
ctx = {r["run_id"]: r["num_ctx"] for r in a["runs"]}

g = (B / "r7.1/run_guard/sitecustomize.py").read_text(encoding="utf-8")
head, rest = g.split("RUNS = {\n", 1)
rest = rest.split('")}\n', 1)[1]
table = ",\n".join(f'    "{i}": ({ctx[i]}, {len(raw[i])}, "{hashlib.sha256(raw[i]).hexdigest()}")' for i in IDS)
g = head + "RUNS = {\n" + table + "}\n" + rest
for old, new in (("Execution guard `s8b-run-guard-3` for the ten regression runs of r7.1.", "Execution guard `s8b-run-guard-4` for P01, P02, P03 version 2 and P04 on r7.3."), ("It is guard 2 of the r6 runs with another table", "It is guard 3 of the r7.1 runs with another table"), ("No r6 request is in the table.", "No earlier request is in the table."), ('VERSION, MODEL = "s8b-run-guard-3"', 'VERSION, MODEL = "s8b-run-guard-4"')):
    assert g.count(old) == 1, old
    g = g.replace(old, new)
(G / "sitecustomize.py").write_text(g, encoding="utf-8", newline="\n")

for r in a["runs"]:
    r["case_version"] = "P03 version 2" if r["case_id"] == "P03" else f"{r['case_id']}, unchanged"
a.update({
    "status": "approved", "note": "One execution each of P01, P02, P03 version 2 and P04, in this order. In force when its digest is in src/generate/benchmark_pins_r73.py.",
    "approved_by": "the architecture review, brief 'S8-B - Final r7.3 independent acceptance execution', section 6",
    "input": {"folder": "data/benchmark/s8b/r7.3/acceptance/execution-input", "files": {p.name: sha(p) for p in sorted(LA.FOLDER.iterdir())}, "P03": "version 2, from independent-cases-r7.3-revisions/P03-v2; the original P03 could not be loaded and is not authorised",
              "how": "acceptance/launch.py sets the runner's setting CASES to this folder; no frozen file is changed"},
    "also_bound": {"run_guard": "s8b-run-guard-4", "run_guard_sha256": sha(G / "sitecustomize.py"), "offline_guard_sha256": sha(G / "offline_guard.py"), "launch_sha256": sha(HERE / "launch.py"), "request_bytes_sha256": {i: hashlib.sha256(raw[i]).hexdigest() for i in IDS}},
    "not_authorised": ["the original P03", "a second attempt of any run", "any r6 or r7.1 request again", "every other case or model", "any repair of an output"]})
with open(HERE / "authorisation.json", "x", encoding="utf-8", newline="\n") as f:
    f.write(json.dumps(a, ensure_ascii=False, indent=1) + "\n")
from src.generate import benchmark_generation as BG
print("digest for the approval entry:", BG._sha(json.loads((HERE / "authorisation.json").read_text(encoding="utf-8"))))
print(json.dumps([{k: r[k] for k in ("run_id", "case_version", "prompt_tokens", "num_ctx", "request_bytes_sha256")} for r in a["runs"]], indent=1))
