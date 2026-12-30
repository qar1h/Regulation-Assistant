# Project checkpoint: development paused

31 December 2026. Development is paused at the project owner's request, for a broader discussion of the project. **This is not the end of Phase 5.** Nothing was implemented, loaded or run for this record.

## 1. Where each phase stands

| Phase | State |
|---|---|
| 0 to 4 | Completed, with the validation limits in section 2 |
| 5 | **Open.** The research architecture is implemented and was accepted offline. The whole path has never run with real models |
| 6 | Not started. No scorer, no runner, no result. `results/ablation_table.md` is empty |
| 7 | Not started |

**The aim of bringing staleness from about 40% to under 5% has not been shown.** Neither figure has been measured.

## 2. What is known, and what is not

| Point | State |
|---|---|
| S1 (a question the parser sends back) | Ran once; 11 of 11 operational checks passed. One frozen reader point is unmet as written. Human validation is pending. It loads no index and no model |
| S2 to S4 | Suspended |
| Real models from start to end | Never run. The accepted pipeline has not read the real index either |
| Strict acceptance of generated answers | **0 of 4** fresh cases pass in full (r7.3, `qwen3:4b-instruct`) |
| Local thermal stop of 30 December 2026, 12:18 | Active. `data/runtime/THERMAL_STOP.json` is not in Git and must not be removed without a decision of the review |
| Evaluation set | Machine-checked. No question is marked as reviewed by a person |
| Overlap of the smoke questions with the evaluation set | Not assessed |

## 3. Decisions

| Point | State |
|---|---|
| Moving the real-model runs to a Linux machine | Architecture approved in principle ([`s9.5/migration-decisions.md`](s9.5/migration-decisions.md)) |
| Six headline configurations | Approved: rows 1 to 5 and row 6. This settles decision 1 of [`phase5_evaluation_design.md`](phase5_evaluation_design.md), section 11, which was written before the approval |
| Decisions 2 to 11 of that section | **Open** |
| Renting a machine, and the two amounts of money | **Not authorised** |
| Sending evaluation data to another machine | **Not authorised** |
| C108, C110, C111, C113 | Deferred |

## 4. Where to resume

1. The review and the owner decide points 2 to 11 in section 11 of the evaluation design.
2. Then step 1 of its section 10: the Linux layer, built and tested with stand-ins. No rental is needed for steps 1 to 6.
3. Renting, transfer, the parity check and S2 to S4 follow only after the owner approves the money and the transfer.

S1 is never run again. The active guarded entry is `src/pipeline4.py`.

## 5. What this checkpoint leaves out of Git

The repository on GitHub is **public**. These files stay on the owner's computer, unchanged. **Do not use `git add -A` or `git add .` here: it would publish them.**

| Files | Why |
|---|---|
| `data/eval/`: `questions.jsonl`, `questions_inferred.jsonl`, `dataset_notes.json`, `draft_question_audit.jsonl` and the nine files in `specs/` | Evaluation questions and expected answers. No approval for publishing them was found in the records |
| `data/notes/`: `phase4_investigation.md`, `phase4_trap_11_20_review.md`, `phase4_trap_21_30_review.md`, `phase5_s1_reachability.md` and `.jsonl`; `tests/test_questions.py` | Made from the evaluation set, or hold its reviewed labels |
| `PROJECT_HANDOFF.md` | Personal details |
| 17 files `data/benchmark/s8b/r7.1/environment/*.json` and `r7.3/acceptance/environment/*.json` | List the programs that were running on the owner's computer |
| 22 run scripts and test outputs in `data/benchmark/` and `data/index/v3` and `v4/embedding-run/` | Hold absolute paths of the owner's computer. They are frozen, so they were not edited |

Ignored as before: `data/raw/`, `data/backups/`, the Qdrant stores, `data/traces/`, `data/runtime/`, `venv/` and `__pycache__/`.

**Consequences in a fresh copy:** suites that read the evaluation files or the withheld records cannot run, and a check of the frozen lists reports the withheld files as missing.

## 6. Line ends and frozen hashes

- Files new in this checkpoint are stored byte for byte.
- Files that were in Git before keep its earlier rule: Windows line ends are stored as LF. For those files the frozen hash holds for the working copy on the owner's computer, not for the copy in Git.
- To copy the project with exact bytes, clone with `core.autocrlf=false`. The decision that Git is not the way of transfer to the rented machine still stands.
- The two differences of C131 (`src/pipeline2.py`, `tests/test_pipeline2.py` against `protected-s9.2-1.json`) are expected. No list was rewritten.
