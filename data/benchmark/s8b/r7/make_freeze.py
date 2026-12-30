"""Writes the r7 records: offline-verification.json, regression-plan.json, source-transition.json, freeze.json, and the new
list of protected files. Run once, after the last change; a change to a frozen file later needs a new freeze record.

    bash data/benchmark/s8b/r7/run_guard/guarded.sh make-freeze data/benchmark/s8b/r7/make_freeze.py RESULTS.tsv...
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from src.generate import benchmark_generation as BG  # noqa: E402
from src.generate import benchmark_r7 as R7  # noqa: E402
from tests.test_r7_freeze import closure  # noqa: E402

HOME, LISTS, RUNS = Path("data/benchmark/s8b/r7"), Path("data/benchmark/manifests"), Path("data/benchmark/s8b/r6-infra/runs")
DAY = "2026-12-28"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
hashes = lambda ps: {Path(p).as_posix(): sha(p) for p in sorted(map(str, ps))}


def write(p, x):
    Path(p).write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


tip = load(LISTS / "protected-r6-acceptance.json")
changed = [p for p, h in tip["files"].items() if sha(p) != h]
if changed:
    raise SystemExit(f"r6 changed: {changed}")

# ------------------------------------------------------------------ offline verification
rows = {}
for f in sys.argv[1:]:
    for line in Path(f).read_text(encoding="utf-8").splitlines():
        n, code, ok, bad, skipped, _ = line.split("\t")
        rows[n] = {"exit_code": int(code), "passed": int(ok), "failed": int(bad), "skipped": int(skipped)}
total = {k: sum(x[k] for x in rows.values()) for k in ("passed", "failed", "skipped")}
write(HOME / "offline-verification.json", {
    "record_id": "s8b-r7-offline-verification", "created": DAY,
    "nature": "written and labelled by the agent that wrote the code. No person has checked it. Handcrafted tests do not establish semantic reliability",
    "models": {"generator": "none", "encoder": "none loaded; one attempt by test_compact was refused by the guard, because the suite list lacked its --synthetic switch", "reranker": "none", "tokenizer": "the 4B's own tokenizer, offline, for counts"},
    "suites": rows, "totals": {"suites": len(rows), **total},
    "suites_that_ended_with_an_error": [n for n, x in rows.items() if x["exit_code"] or x["failed"]],
    "not_run": {
        "would read gold evaluation data": ["test_questions", "test_contracts", "test_provisions", "test_query_parser", "test_search_entries", "test_eligibility"],
        "would load the query encoder, a reranker or the stored index": ["test_search", "test_annotate", "test_evidence", "test_index", "test_baseline_naivety", "test_benchmark_rerank"],
        "parts left out by --synthetic": ["test_rerank: the real scorer", "test_model_view: the development inputs", "test_compact: the development questions"],
        "not run, not affected by r7": ["test_settings", "test_rebuild_consistency"]},
    "claim_checker": {
        "how_to_read": "statement tables. Only a first run says something about unseen wording; the rows that failed there were moved to the development table and the rules were changed. The same agent wrote checks and tables",
        "development_table": {"statements": 59, "wrong": 25, "right": 34, "r7": "all 59 as wanted, by construction", "r6": {"wrong_shown_plainly": 16, "wrong_shown_with_a_condition": 3, "right_withheld": 2, "shown_without_its_condition": 5, "right_qualified_without_need": 3}},
        "held_out_1": {"statements": 25, "wrong": 13, "first_run_r7": {"wrong_shown_plainly": 2, "wrong_shown_with_a_condition": 1, "right_withheld": 0, "right_qualified_without_need": 3},
                       "r6": {"wrong_shown_plainly": 8, "wrong_shown_with_a_condition": 2, "right_withheld": 1, "shown_without_its_condition": 1, "right_qualified_without_need": 1}, "final_rules": {"wrong_shown_plainly": 0, "wrong_shown_with_a_condition": 1}},
        "held_out_2": {"statements": 23, "wrong": 12, "first_run_r7": {"wrong_shown_plainly": 3, "wrong_shown_with_a_condition": 1, "right_withheld": 0, "shown_without_its_condition": 1, "right_qualified_without_need": 1},
                       "r6": {"wrong_shown_plainly": 9, "wrong_shown_with_a_condition": 0, "right_withheld": 0, "shown_without_its_condition": 3, "right_qualified_without_need": 1}, "final_rules": {"wrong_shown_plainly": 2, "wrong_shown_with_a_condition": 1, "shown_without_its_condition": 1, "right_qualified_without_need": 1}},
        "own_sentences_of_the_sources": {"tested": 423, "refused": 5, "why": "3 repeat defective words, 2 are stated for another group"},
        "own_sentences_with_a_changed_figure": {"tested": 171, "refused": 170}},
    "replay": {"what": "offline construction from the saved r6 responses; not an r7 generation result", "summary": "replay/summary.json", "assessment": "replay/assessment.json"},
    "guard": {"file": "run_guard/sitecustomize.py", "log": "guard.log",
              "slips": ["three read-only scripts of the investigation ran without the guard: no project code that loads a model, no connection", "a few empty Python calls by the shell, without any code, ran without the guard"]}})

# ------------------------------------------------------------------ regression plan
kept, tok = load(HOME / "inputs.json")["cases"], load(HOME / "tokens.json")["cases"]
took = {c: load(RUNS / f"4B-R6-{c}_run.json")["total_elapsed_s"] for c in R7.CASES}
order = ["B09", "N01", "N02", "N03", "N04", "N05", "N06", "N07", "N08", "B01"]
write(HOME / "regression-plan.json", {
    "plan_id": "s8b-r7-regression-1", "created": DAY, "status": "proposed, not approved", "execution_authorised": False,
    "purpose": "does a real response under the r7 format and instructions reach the reader as the offline tests expect? All ten cases are known and shaped r7, so the result is no evidence of general quality",
    "model": "qwen3:4b-instruct, Q4_K_M, as in r6", "options": BG.OPTIONS, "output_allowance": 1024, "safety": 256, "attempts_for_each_run": 1,
    "runs": [{"run_id": f"4B-R7-{c}", "case_id": c, "prompt_tokens": tok[c]["prompt_tokens_r7"], "num_ctx": tok[c]["num_ctx_r7"], "messages_sha256": kept[c]["messages_sha256"], "format_sha256": kept[c]["format_sha256"], "evidence_sha256": kept[c]["evidence_sha256"], "r6_seconds": took[c]} for c in order],
    "time": {"r6_seconds_for_the_same_ten": round(sum(took.values()), 1), "note": "r7 answers can be longer, because the format no longer cuts them; B01 at 16,384 tokens writes about 2 tokens in a second and could need over 7 minutes for a full allowance"},
    "needed_before": ["approval by the architecture review", "an r7 runner with its own list of approvals: none exists, and the r6 runner is frozen and refuses r7", "a freeze of that runner, and a guard that opens exactly these ten requests", "the memory check, mains power, the pinned runtime version"],
    "what_is_measured": ["output_truncated, invalid_json and schema_violation, counted apart from evidence failures", "texts longer than 240 characters: how many, and whether they end", "each generated text: correct or not, shown or not, and the decision", "required points: raw, built, and readable only in an extract, apart", "forbidden statements, status against the accepted ones, extracts shown although a right claim was generated"],
    "declared_before_the_runs": {"must_hold": ["no statement that a case forbids is shown", "no mechanical failure is described as missing evidence", "the known defect of N07 is disclosed", "every added fact has a visible source"],
                                 "expected_but_not_required": ["N01 and N03 get their accepted status", "B01 shows the figure for housing finance companies with its scope and its open start date"],
                                 "would_stop_the_revision": "a false duty with a real citation is shown again, or more than two of the ten outputs are cut at the allowance"},
    "then": "no change between the runs and the four fresh cases P01 to P04. If the regression leads to a change, r7 is frozen again before those cases are opened"})

# ------------------------------------------------------------------ freeze
code = closure("benchmark_r7")
new = {p for p in code if p not in tip["files"]}
R7_CODE = {"answer_build2", "answer_contract3", "benchmark_r7", "claim_check2", "evidence_extract", "model_view5"}
if {Path(p).stem for p in new if Path(p).stem in R7_CODE} != R7_CODE:
    raise SystemExit("a new module is missing")
other = {p for p in new if Path(p).stem not in R7_CODE}      # older code: the last r6 list holds records, the r6 freezes hold code
old = {**load("data/benchmark/s8b/r6/freeze.json")["implementation"], **load("data/benchmark/s8b/r6-infra/infrastructure-freeze.json")["files"]}
if {p for p in other if old.get(p) != sha(p)} != {"src/generate/benchmark_pins_r6.py"}:      # the approvals, never frozen
    raise SystemExit("an older module is not as r6 froze it")
tests = [f"tests/{n}.py" for n in ("r7_fixtures", "claim_cases_r7", "claim_cases_r7_heldout", "claim_cases_r7_heldout2", "r7_right_answers", "test_claim_check2", "test_answer_contract3", "test_model_view5", "test_evidence_extract", "test_answer_build2", "test_benchmark_r7", "test_r7_freeze")]
spec = [p for p in (HOME / "author-handoff").rglob("*") if p.is_file()]
fresh = [p for p in new - other] + tests
write(HOME / "source-transition.json", {
    "record_id": "s8b-r7-source-transition", "created": DAY, "from": "s8b-freeze-r6", "to": "s8b-freeze-r7", "authorised_by": "brief 'S8-B - Consolidated r7 generation architecture correction'",
    "frozen_files_changed": [], "tracked_or_older_source_files_changed": [],
    "replaces": {"src/generate/model_view4.py": "src/generate/model_view5.py", "src/generate/answer_contract.py": "src/generate/answer_contract3.py", "src/generate/claim_check.py": "src/generate/claim_check2.py", "src/generate/answer_build.py": "src/generate/answer_build2.py", "src/generate/benchmark_r6.py": "src/generate/benchmark_r7.py", "(nothing)": "src/generate/evidence_extract.py"},
    "still_used_from_r6": ["model_view4 and its checker, under model_view5", "claim_check, under claim_check2", "helpers of answer_build and answer_contract"],
    "new": hashes(fresh),
    "documentation_changed": ["CLAUDE.md", "data/notes/corrections.md", "data/notes/findings.md", "data/notes/log.md", "data/notes/phase5_architecture_plan.md", "data/benchmark/manifests/README.json"],
    "not_changed": ["scope extraction", "eligibility", "graph relationships", "provision spans", "retrieval and reranking", "embeddings and index", "config.yaml", "src/baseline", "all r1 to r6 records, inputs, outputs and assessments"]})
records = [p for p in HOME.rglob("*") if p.is_file() and "author-handoff" not in p.parts and p.name not in ("guard.log", "freeze.json", "review-packet.md")]
write(HOME / "freeze.json", {
    "freeze_id": "s8b-freeze-r7", "created": DAY, "what": "input text, instructions, output contract, claim checks, extracts and answer construction of r7, before any r7 output and before the cases P01 to P04 exist",
    "versions": {**R7.VERSIONS, "author_specification": "s8b-acceptance-spec-2"}, "options": BG.OPTIONS, "output_allowance": 1024, "safety": 256, "development_model": "qwen3:4b-instruct, Q4_K_M; not approved for production",
    "implementation": {"new_in_r7": hashes(new - other), "unchanged_from_before": hashes((code - new) | other)},
    "instructions_sha256": hashlib.sha256(R7.CT.SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
    "rules": {
        "length": "no length in the format; 1,000 characters for a claim or conflict and 400 for a note, tested afterwards; a longer text is withheld whole as mechanical; nothing is cut, repaired or asked again",
        "output_failures": ["output_truncated", "output_interrupted", "invalid_json", "schema_violation"],
        "decisions": ["mechanical", "form", "contradicted", "unsupported", "unresolved", "consistent"],
        "claims": "only consistent claims are shown plainly, unresolved ones with their condition, all others never. consistent does not mean supported",
        "notes_of_the_model": "limits are kept in the trace; not_answered is shown only as left open by the output",
        "gaps_and_status": "from the evidence, for each asked group and period. answered means that no known gap was found, never that the answer is complete",
        "defects": "from the source register, for every supplied passage, whatever the model writes; disputed words are never shown as the rule",
        "fallback": "whole stored passages, exact text, at most 4 and 6,000 characters; only with a role for rule text, valid for the period, not stated for another group, with at least half of the question's subject words; labelled as evidence. It never raises a status and uses no generation tokens",
        "provenance": "every added fact names a record or source, in the structure and in the text; one without is kept in trace.facts_not_shown"},
    "specification": hashes(spec), "tests": hashes(tests), "records": hashes(records),
    "test_results": load(HOME / "offline-verification.json")["totals"],
    "known_limitations": [
        "the checks compare words: a wrong claim made of the right words passes. In the last unseen table 3 of 12 wrong statements were shown plainly",
        "a part of a question that no source answers is not noticed unless the model names it (N05 without its own line would be answered)",
        "without a length in the format, a repeating model uses up the allowance and the whole output is lost",
        "a relevance test by shared words can miss a passage that uses synonyms, and can quote one that does not answer",
        "C91 and C92 are open: a draft or an expired provision that is supplied as rule text would be quoted as such",
        "58 documents with scope wording have not been judged by anybody (71 before the 13 cited ones were read); untouched",
        "no r7 output of a model exists; no person has reviewed any of this"],
    "r6_freezes": [{"file": p, "sha256": sha(p)} for p in ("data/benchmark/s8b/r6/freeze.json", "data/benchmark/s8b/r6-infra/infrastructure-freeze.json")],
    "rule": "a change to one of these files needs a new freeze record. After P01 to P04 have been opened it is a development correction, and they are no longer unseen",
    "execution_authorised": False})

# ------------------------------------------------------------------ the list of protected files
fr = load(HOME / "freeze.json")
more = {**fr["implementation"]["new_in_r7"], **fr["implementation"]["unchanged_from_before"], **fr["specification"], **fr["tests"], **fr["records"],
        **hashes([HOME / "freeze.json", LISTS / "protected-r6-acceptance.json", *[p for p in [HOME / "review-packet.md"] if p.exists()]])}
files = {**tip["files"], **{p: h for p, h in more.items() if p not in tip["files"]}}
write(LISTS / "protected-r7.json", {"algorithm": "sha256", "paths": "relative to the repository root", "limits": tip["limits"], "manifest_id": "s8b-protected-r7-1", "created": DAY,
                                    "extends": {"file": "protected-r6-acceptance.json", "sha256": sha(LISTS / "protected-r6-acceptance.json")}, "added_here": sorted(set(files) - set(tip["files"])), "files": files})
print("suites", len(rows), total, "| new", len(new - other), "| older, first listed here", sorted(other), "| list", len(tip["files"]), "->", len(files))
print("r7 freeze", sha(HOME / "freeze.json"))
