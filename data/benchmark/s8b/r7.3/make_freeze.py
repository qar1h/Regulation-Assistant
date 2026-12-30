"""Writes offline-verification.json, source-transition.json and freeze.json of r7.3. Starts nothing, approves nothing.

    bash data/benchmark/s8b/r7/run_guard/guarded.sh make-freeze data/benchmark/s8b/r7.3/make_freeze.py SUITES.tsv
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from src.generate import benchmark_generation as BG  # noqa: E402
from src.generate import benchmark_runner as BR  # noqa: E402
from src.generate import benchmark_runner_r72 as R72  # noqa: E402
from src.generate import benchmark_runner_r73 as R73  # noqa: E402
from tests.test_r7_freeze import closure  # noqa: E402

R, S8B, HOME, DAY = R73.R, Path("data/benchmark/s8b"), Path("data/benchmark/s8b/r7.3"), "2026-12-28"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
hashes = lambda ps: {Path(p).as_posix(): sha(p) for p in sorted({Path(p).as_posix() for p in ps})}


def write(name, x):
    (HOME / name).write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


rows = {}
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    n, code, ok, bad, skipped, _ = line.split("\t")
    rows[n] = {"exit_code": int(code), "passed": int(ok), "failed": int(bad), "skipped": int(skipped)}
total = {k: sum(x[k] for x in rows.values()) for k in ("passed", "failed", "skipped")}
if total["failed"] or any(x["exit_code"] for x in rows.values()):
    raise SystemExit("a suite failed")
write("offline-verification.json", {
    "record_id": "s8b-r73-offline-verification", "created": DAY, "models": "none loaded; the 4B's tokenizer offline, for counts", "suites": rows, "totals": {"suites": len(rows), **total},
    "after_the_freeze": "tests.test_r73_freeze; its result is in the review packet",
    "deselected": {"model_free_suites_not_run_again": 37, "why": "r7.3 adds files beside the frozen ones and changes no shared module", "suites_that_need_gold_data_a_model_or_the_index": 12},
    "side_effects": "side-effects.json: 262 rows of the claim tables, the r7.2 suites on the r7.3 modules, and the figures read in 9,479 parsed chunks",
    "number_probe": {"first_run": "27 rows; wrong claims accepted: r7.2 13, r7.3 2; right claims rejected: r7.2 5, r7.3 0", "after_one_correction": "wrong claims accepted: r7.3 1 ('fifty thousand rupees')", "limit": "written and labelled by the author of the code"}})

NEW = {f"src/generate/{n}.py" for n in ("claim_check4", "answer_build5", "benchmark_runner_r73")}
PINS = {f"src/generate/benchmark_pins_{n}.py" for n in ("r6", "r71", "r73")}
code = closure("benchmark_runner_r73") - PINS
old = load(S8B / "r7.2/freeze.json")
changed = {p for p in code if old["files"].get(p) != sha(p)}
if changed != NEW:
    raise SystemExit(f"unexpected new or changed code: {changed ^ NEW}")
tests = [f"tests/{n}.py" for n in ("test_claim_check4", "test_benchmark_runner_r73", "test_r73_freeze", "number_probe")]
write("source-transition.json", {
    "record_id": "s8b-r73-source-transition", "created": DAY, "from": {"freeze_id": old["freeze_id"], "sha256": sha(S8B / "r7.2/freeze.json")}, "to": "s8b-freeze-r7.3", "frozen_files_changed": [],
    "contract_change": {k: [R72.R.VERSIONS[k], v] for k, v in R.VERSIONS.items() if R72.R.VERSIONS[k] != v},
    "replaced_names": {"claim_check": ["_WORDS", "_WNUM", "numbers"], "claim_check2": ["_ORD", "_ORDINAL", "_SPREAD", "quantities", "check_item (one finding more: number_not_read)", "CLAIM_CHECK_VERSION"],
                       "answer_build2": ["_conditions (the sentence for that finding)"], "open_parts": ["_left_out (an expression that is not read and that the claims lack)"],
                       "answer_build, evidence_extract, answer_build2, answer_build3, answer_build4, open_parts": ["the modules they ask"],
                       "benchmark_runner_r71": ["names, folders and approvals of the revision", "case_of", "draft", "C2 and AB3 (the two corrected modules)"]},
    "how": "second instances of the frozen modules, made by claim_check3.revised; the frozen instances serve r7.1 and r7.2 in the same process",
    "requests": "messages, format, evidence and options are those that r7.1 and r7.2 make of the same case", "new": hashes([*NEW, "src/generate/benchmark_pins_r73.py", *tests]),
    "not_changed": ["the policy for open parts, start dates and the status", "prompt and output format", "input text", "scope extraction", "temporal eligibility", "graph and relation labels", "provision overlays", "retrieval, embeddings and index", "config.yaml", "the model, its approval and its settings", "r6, r7, r7.1 and r7.2"]})
write("freeze.json", {
    "freeze_id": "s8b-freeze-r7.3", "created": DAY, "what": "the r7.2 contract with C106 corrected, before any output of r7.2 or r7.3 exists",
    "versions": {**R.VERSIONS, "open_parts": R73.AB5.OP.OPEN_PARTS_VERSION, "runner": R.RUNNER_VERSION, "stages": R.STAGES_VERSION, "authorisation_format": R.AUTHORISATION_FORMAT, "author_specification": "s8b-acceptance-spec-4"},
    "model": R.MODEL, "options": BG.OPTIONS, "output_allowance": BR.OUTPUT_ALLOWANCE, "context_safety": BR.CONTEXT_SAFETY,
    "files": hashes([*code, *tests, *(p for d in ("author-handoff", "replay") for p in (HOME / d).rglob("*") if p.is_file()),
                     *(HOME / n for n in ("decisions.json", "implementation-plan.md", "offline-verification.json", "source-transition.json", "make_freeze.py", "replay.py", "side_effects.py", "side-effects.json", "number-probe-first-run.txt"))]),
    "new_code": sorted(NEW), "not_frozen": {"src/generate/benchmark_pins_r73.py": "the approvals; empty"},
    "earlier_freezes": hashes([S8B / "r6/freeze.json", S8B / "r6-infra/infrastructure-freeze.json", S8B / "r7/freeze.json", S8B / "r7.1/freeze.json", S8B / "r7.2/freeze.json"]),
    "stop_file": {"record": "data/benchmark/s8b/r7.2/stop-file-relocation.json", "sha256": sha(S8B / "r7.2/stop-file-relocation.json")},
    "rule": "a change to one of these files needs a new freeze record", "execution_authorised": False})
print("suites", len(rows), total, "| files", len(load(HOME / "freeze.json")["files"]), "| freeze", sha(HOME / "freeze.json"))
