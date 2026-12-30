"""Writes the r7.1 records before any generation: architecture-decisions.json, offline-verification.json, source-transition.json, freeze.json, authorisation.json.

    bash data/benchmark/s8b/r7/run_guard/guarded.sh make-freeze data/benchmark/s8b/r7.1/make_freeze.py RESULTS.tsv
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from src.generate import benchmark_generation as BG  # noqa: E402
from src.generate import benchmark_runner as BR  # noqa: E402
from src.generate import benchmark_runner_r71 as R  # noqa: E402
from tests.test_r7_freeze import closure  # noqa: E402

S8B, HOME, DAY = Path("data/benchmark/s8b"), Path("data/benchmark/s8b/r7.1"), "2026-12-28"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
hashes = lambda ps: {Path(p).as_posix(): sha(p) for p in sorted({Path(p).as_posix() for p in ps})}


def write(name, x):
    (HOME / name).write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


write("architecture-decisions.json", {
    "record_id": "s8b-r71-architecture-decisions-1", "recorded": DAY, "source": "brief 'S8-B - r7.1 status correction, runner implementation and regression execution' of the architecture review",
    "decisions": {
        "r7_offline_review": "accepted",
        "assumed_start_dates": "rejected: that every assumed start date makes an answer partial. How complete an answer is and how certain its dates are, are different properties. Corrected as r7.1; the r7 freeze is preserved",
        "runner": "a separate r7-compatible runner is approved; the frozen r6 runner is not changed",
        "execution": "one execution each of B09, N01 to N08 and B01, in this order, without a further approval if all gates pass",
        "C91_C92": "not to be fixed yet",
        "next_independent_check": "four fresh cases, written separately after the review of this regression"},
    "findings_recorded": {
        "offline_replay_of_r6_responses": {"required_points_met": {"r6": "18 of 28", "r7": "23 of 28"}, "only_in_quoted_evidence": "4 more; they are kept apart from interpreted answers"},
        "last_unseen_claim_table": {"wrong_claims_shown_plainly": {"r6": "9 of 12", "r7": "3 of 12"}},
        "the_checker": "an incomplete safeguard, not a semantic verifier", "offline_replay": "does not establish how r7 generates", "human_validation": "none"},
    "historical_assessments_changed": []})

rows = {}
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    n, code, ok, bad, skipped, _ = line.split("\t")
    rows[n] = {"exit_code": int(code), "passed": int(ok), "failed": int(bad), "skipped": int(skipped)}
total = {k: sum(x[k] for x in rows.values()) for k in ("passed", "failed", "skipped")}
if total["failed"] or any(x["exit_code"] for x in rows.values()):
    raise SystemExit("a suite failed")
write("offline-verification.json", {
    "record_id": "s8b-r71-offline-verification", "created": DAY, "models": "none loaded; the 4B's tokenizer offline, for counts", "guard": "verified before the tests: 8 of 8 forbidden attempts refused",
    "suites": rows, "totals": {"suites": len(rows), **total},
    "deselected": {"why": "r7.1 changes no shared infrastructure: only new files stand beside the frozen ones", "model_free_suites_not_run_again": 27, "suites_that_need_gold_data_a_model_or_the_index": 12, "not_affected": ["test_settings", "test_rebuild_consistency"],
                   "last_full_model_free_run": "r7/offline-verification.json: 39 suites, 1,698 passed"}})

code = closure("benchmark_runner_r71") - {"src/generate/benchmark_pins_r71.py", "src/generate/benchmark_pins_r6.py"}
r7 = load(S8B / "r7/freeze.json")
old = {**load(S8B / "r6/freeze.json")["implementation"], **load(S8B / "r6-infra/infrastructure-freeze.json")["files"], **r7["implementation"]["new_in_r7"]}
new = {p for p in code if old.get(p) != sha(p)}
if new != {"src/generate/answer_build3.py", "src/generate/benchmark_runner_r71.py"}:
    raise SystemExit(f"unexpected new or changed code: {new}")
tests = ["tests/test_answer_build3.py", "tests/test_benchmark_runner_r71.py"]
write("source-transition.json", {
    "record_id": "s8b-r71-source-transition", "created": DAY, "from": "s8b-freeze-r7", "to": "s8b-freeze-r7.1", "frozen_files_changed": [],
    "contract_change": {"answer_build": ["s8-answer-2", R.VERSIONS["answer_build"]]}, "requests": "messages, format, evidence, token counts and contexts are those of r7, unchanged",
    "new": hashes([*new, "src/generate/benchmark_pins_r71.py", *tests]), "not_changed": ["scope extraction", "eligibility", "graph", "retrieval", "embeddings and index", "config.yaml", "the model, its approval and its settings", "r6 and r7"]})
records = [HOME / n for n in ("architecture-decisions.json", "offline-verification.json", "source-transition.json", "make_freeze.py", "sequence.sh")]
write("freeze.json", {
    "freeze_id": "s8b-freeze-r7.1", "created": DAY, "what": "the r7 contract with the corrected treatment of start dates, and its runner, before any r7.1 output exists",
    "versions": {**R.VERSIONS, "runner": R.RUNNER_VERSION, "stages": R.STAGES_VERSION, "authorisation_format": R.AUTHORISATION_FORMAT, "author_specification": "s8b-acceptance-spec-3"},
    "options": BG.OPTIONS, "output_allowance": BR.OUTPUT_ALLOWANCE, "context_safety": BR.CONTEXT_SAFETY,
    "files": hashes([*code, *tests, *(p for p in (HOME / "author-handoff").rglob("*") if p.is_file()), *records]), "new_code": sorted(new),
    "not_frozen": {"src/generate/benchmark_pins_r71.py": "the approvals"},
    "earlier_freezes": hashes([S8B / "r6/freeze.json", S8B / "r6-infra/infrastructure-freeze.json", S8B / "r7/freeze.json"]),
    "rule": "a change to one of these files needs a new freeze record", "execution_authorised": False})

d = R.draft()
g = {}
exec(compile("VERSION" + (HOME / "run_guard/sitecustomize.py").read_text(encoding="utf-8").split("\nVERSION", 1)[1].split("\nRUN = ")[0], "guard table", "exec"), g)
if {k: (v[0], v[2]) for k, v in g["RUNS"].items()} != {r["run_id"]: (r["num_ctx"], r["request_bytes_sha256"]) for r in d["runs"]} or list(g["RUNS"]) != [r["run_id"] for r in d["runs"]]:
    raise SystemExit("the guard does not hold the declared requests")
write("authorisation.json", {**d, "status": "approved", "approved_by": "the architecture review, in the brief named in architecture-decisions.json, section 6", "note": "One execution each of the ten runs, in this order, and nothing else. In force when its digest is in src/generate/benchmark_pins_r71.py.",
                            "also_bound": {"run_guard": g["VERSION"], "run_guard_sha256": sha(HOME / "run_guard/sitecustomize.py"), "offline_guard_sha256": sha(HOME / "run_guard/offline_guard.py"), "request_bytes_sha256": {r["run_id"]: r["request_bytes_sha256"] for r in d["runs"]}},
                            "not_authorised": ["a second attempt of any run", "any r6 or r7 request again", "every other case or model", "any repair of an output"]})
print("suites", len(rows), total, "| frozen files", len(load(HOME / "freeze.json")["files"]))
print("freeze", sha(HOME / "freeze.json"))
print("authorisation digest", BG._sha(load(HOME / "authorisation.json")))
