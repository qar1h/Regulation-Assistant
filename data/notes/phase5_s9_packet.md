# S9: final temporal corrections and the integrated pipeline

29 December 2026. For the architecture review. Built, tested and judged by the implementation agent. **No person has validated anything here.** The encoder ran once, on the three approved texts. No reranker and no generator ran.

## 1. Recommendation

**The offline part of S9 is complete and ready for review. Phase 5 is not ready to be closed.** The whole pipeline has never run with its real models. I recommend approving the smoke test, or first the thermal investigation, and closing Phase 5 after that.

Decisions needed:

1. **May the smoke test run?** Four questions, three of them with the models (section 13). There is no stopping rule for heat, so the approval must accept that or wait for decision 2.
2. **May the thermal investigation start?** It needs outside pages of the makers, perhaps a reading tool, and a person present (section 14).
3. **Is it right that 4845 has no end at all?** It stays findable after 2009, always with its condition. The alternative is to hide it after a date with the reason "end not established". I recommend the first: hiding it would act on a date that no source gives.
4. **May traces keep the question as it was asked?** The brief asks for it. The older plan (§8) wanted a hash only. The files are local and not in Git.

## 2. The accepted register

| Accepted by the review | Number |
|---|---:|
| Core documents | 117 |
| Candidates: agreements, disagreements | 62, 14 |
| Original proposed rows reviewed | 17 of 17 |
| Earlier documents without a record, completed | 27 of 27 |

Two agents did this, not a person. Their records and their 14 disagreements are kept as written. The reconciled inventory (41 + 76 = 117), the hashing of backups and the limits of blindness are in `temporal_review/acceptance-record.md`.

**Revision 2, `data/parsed/temporary_validity_v2.jsonl`, 35 rows:**

| Kind | Rows | Effect |
|---|---:|---|
| End confirmed and enforced | 11 | the text, or the exact sentences, are not shown after the last day |
| Qualified | 22 in 16 documents | the passage stays, and its condition is told |
| Recorded only | 2 | a source note without effect |

The builder checks each row against the saved page, the exact characters and the accepted proposal. It refuses an end that goes beyond that proposal. The five RBI pages saved by the reviewer support dates only: hash, address, title and date were checked. They are not searchable and not in the baseline.

## 3. What changed for each case

| Case | Now |
|---|---|
| 417, higher tolerance | not shown from 1 April 2002. The usual limit stays |
| 12952 and 12977, item (i) | new use not shown from 1 April 2026. Items (ii) to (iv) stay. Item (iii) is told as concerning years that are over |
| 4845 and 5073 | no cutoff for the whole passage. Three actions, each with its day: 30 September 2009, 31 December 2009, 31 March 2010 |
| 8195 and 9012, capital add-back | yearly steps, no invented day. The ban on write-back is separate and has no condition |
| Five Directions that name the Trade Relief measures | 31 December 2025 and 30 June 2026 for different measures. No common end |

## 4. Validity that is not established

It is kept apart from a confirmed end at every step, and no step was redesigned:

- **Search:** the passage stays eligible. Nothing is hidden on an unsupported date.
- **Evidence:** the condition stands beside the passage, with the state of each action on the day asked.
- **Statement check:** a statement from such a passage is "unresolved". It is shown only with the condition, and the answer is `partial`. If a passage is limited in part, a statement clearly from the other part has no condition. A doubtful one has it.
- **Answer:** the program tells the days and who states them. A quotation from it is marked.

## 5. The three embeddings

One run, 29 December 2026, 18:26. Record: `data/index/v4/embedding-run/record.json`.

| | 417 | 12952 | 12977 |
|---|---|---|---|
| Tokens | 158 | 629 | 790 |
| Text (SHA-256) | `28cab6da…` | `cc41cd53…` | `aad16c34…` |
| Vector (SHA-256) | `b9f6dd20…` | `868d3b22…` | `b52a16e5…` |

One load, three texts, 7.5 seconds, the same settings and versions as before. A guard of its own refused all six forbidden attempts of its probe. The vectors were read back and are identical. The 42 earlier cache files are unchanged. **The approval is used up.**

## 6. Index revision 4

| | Revision 3 | Revision 4 |
|---|---:|---:|
| Units | 9,484 | 9,487 |
| Search entries | 4,997 | **4,998** |
| Eligible on 12 September 2026 | 1,001 | 1,001 |

The result is the expected number. Three texts came in and two whole texts went out: our copies of 12952 and 12977 start on 12 September 2026, after the end of the permission, so the whole texts were never eligible. From 1 October 2009 to 27 November 2025 one more entry is eligible, 4845.

| Checked | Result |
|---|---|
| Day before, day of and day after each new boundary | the store admits exactly the eligible entries, in all four settings |
| Dense and word search | the same text for each entry |
| Old vectors as a way around | asked with the forbidden text's own vector: not returned |
| Excluded texts | keep reason, day and source |
| Earlier indexes and the naive baseline | unchanged |

## 7. The two approved behaviours of S8-C

- **`no_usable_statement`** is one of eight outcomes. Quoted passages stay. They never raise a status.
- **The model is skipped** only when a check of the evidence shows that nothing admissible is there, or when the question cannot be searched. The answer and the trace name the reason: `clarification_required`, `period_not_covered`, `no_date_given`, `nothing_citable` or `no_admissible_evidence`.
- The rule reads no score. A relationship or withdrawal record is evidence, so such a question is asked. Low similarity, incomplete evidence, one answerable part, open scope or validity, conflicts and defects are never a reason. Tests hold this.
- Every skipped question carries `counts_in_the_denominators: true`. The behaviour of the S8-B benchmarks is unchanged.

## 8. The entry point

```python
from src.pipeline import Pipeline
p = Pipeline.load("final", runtime)
r = p.ask("What ... on 1 July 2021?", reference_date=date(2026, 9, 12), ui_date=None)
```

`src/pipeline.py` calls the existing modules in one order: question, dates, clarification, **eligibility before search**, search, reranking, annotation, evidence, sufficiency, generation, statement check, answer. It runs the checker of each result and stops if one finds a problem.

- It ends as early as it can. A question that is not understood loads no model.
- A failure stops the question and names its stage. No stage is replaced by a simpler one.
- After a safety event the pipeline stays stopped.
- It adds evidence only if a caller asks for it, within the approved limits.

It replaces `Component.ask` of S8-C, which stays frozen and serves index 3. The parts of S9 are second instances of frozen modules, not copies.

## 9. Configurations

`pipeline.yaml`, read with a strict schema. **There is no default.** An unknown name, a wrong value, a missing file or an unavailable row is refused, and nothing is used in its place.

| Name | Row of the plan | Label | Ends at |
|---|---|---|---|
| `date_filter`, `graph_closure`, `reranked`, `question_dates` | 2 to 5 | headline | evidence |
| `final` | 6 | headline | answer |
| `given_date`, `without_registry` | 5, 6 | diagnostic | evidence, answer |
| `assumed_dates` | 6 | labelled assumption | answer |
| `unverified_closures` | 6 | sensitivity | answer |
| `vanilla`, `without_time` | 1, 1b | not available here | |

Row 1 is the naive baseline and runs alone. Row 1b needs an index with the texts that were never valid; that index does not exist. The labels cannot be mixed: an assumed date can never be a headline. Every result carries its configuration, with a fingerprint, and the hashes of 12 files. The protocol of Phase 6 is not touched.

## 10. Traces

One JSON file for each question in `data/traces/`, on this computer only. The module has no network code.

- All twelve stages are always listed: `ran`, `skipped` with the reason, `failed` with the error, or `not_reached`.
- Kept: question, dates and where they came from, configuration, reasons for exclusion with counts, candidates with scores, order after reranking, evidence, conditions, skip reason, request, raw output, each statement with its decision, what model, program and source wrote, times.
- A stage that runs inside another has no time of its own and says so. Eligibility runs inside the search.
- Folder paths, the account name and secret environment values are removed. Question and raw output stay as they were.
- `check` compares periods, candidates, evidence, citations, statements and outcome. It cannot tell whether an answer is right.

Seven example traces, made with stand-ins: `data/benchmark/s9/traces/`.

| Trace | Outcome | Stages not run |
|---|---|---|
| One day in 2019 | `partial`, with one accepted statement | none |
| The current rule | `insufficient_evidence` (scope not settled) | none |
| Comparison, 4845 on the later side | `insufficient_evidence` (scope not settled) | none |
| Which circular replaced another | `answered`, from the relationship record | reranking |
| A range that was not read | `unsupported_question` | eight, from eligibility on |
| 1 January 1950 | `insufficient_evidence` | reranking, generation |
| Safety stop, invented | `safety_interruption` | none |

The outcomes follow from prepared outputs. In the second and third the prepared output is empty.

## 11. Offline results

Encoder, reranker and generator were replaced. **This is no validation with real models.**

- `test_pipeline`: 66 checks over all cases named in the brief, among them every kind of failure.
- 630 invented questions under six configurations: no technical failure and no contradictory trace (F64). Nobody judged the answers.

## 12. Test selection

`tests/offline/README.md`. Each suite ran alone, under the guard.

| Group | Suites | Checks |
|---|---:|---|
| **Selection: all passed** | **65** | **2,964** passed, 0 failed. `test_pilot_40` passes as a whole and is not counted |
| of these, the seven new suites | 7 | 240 |
| Need evaluation files; not run to the end | 13 | they stop at the first such file. No empty file was put in its place |
| Conditions are past | 2 | 41 passed, 4 failed as expected. The assertions were not edited |
| Need a real model | 2 | `test_baseline_naivety`: its 50 isolation checks pass, then it needs the encoder. `test_benchmark_rerank`: not started |
| Unexpected failures | 0 | the one found on the way was my change of `config.yaml` (section 16) |

- 65 + 13 + 2 + 2 = 82, all suites of the project. One of the 13, `test_questions`, was not started.
- Six suites of the selection run without their part with real models.
- Two checks of `test_benchmark_views` say "all files unchanged" and silently pass over the 13 evaluation files. `verify_protected.py` counts them openly instead.

## 13. Smoke test

`data/notes/s9/smoke-test-plan.md`. Not run. Four development questions: a refusal, a past day, the current rule, a comparison. One request per process. Whether a question resembles an evaluation question was not checked, because that needs the evaluation file.

## 14. Heat

`data/notes/s9/thermal-plan.md`. Not run. What the saved records already show:

- The "hottest sensor" is the only one that Windows offers here, `\_TZ.THM0`.
- It is not the graphics card, which stayed at 65 and 72 °C. It is probably the processor. That is not proven.
- The highest reading was 94 °C, in two earlier runs. 21 of 47 usable files reach 90 °C.
- With only the offline tests running it read 86 °C.

No limit is proposed. Long runs of Phase 6 stay blocked.

## 15. Files

| | |
|---|---|
| New code | `src/pipeline.py`, `pipeline_config.py`, `trace.py`; `src/generate/component2.py`, `evidence_v3.py`, `status_layer2.py`, `model_view7.py`, `claim_check5.py`, `answer_build7.py`; `src/retrieve/search_v4.py`; `src/index/build_index_v4.py`; `src/parse/build_temporary_validity_v2.py`, `build_validity_sources.py` |
| New data | `pipeline.yaml`, `data/parsed/temporary_validity_v2.jsonl`, `validity_sources.jsonl`, `data/index/v4/`, `data/benchmark/s9/` |
| New tests | seven suites, `tests/rig_v4.py`, `tests/offline/` |
| Changed | `CLAUDE.md`, `.gitignore`, `corrections.md`, `findings.md`, `log.md`, the plan |

**Protected files:** 1,399 files in 22 lists and 6 freeze records were compared with their hashes: **0 differences**. 13 evaluation files are listed there and were not opened, so they are not verified here. One old file, `STOP`, was moved earlier with approval. Report: `data/benchmark/s9/offline/protected-files.json`. New list: `data/benchmark/manifests/protected-s9-1.json`.

## 16. Deviations and limits

- **I changed `config.yaml`, which is frozen (C121).** The old suites found it. The file is back byte for byte, and no result was made with the changed one. The check of protected files now reads the freeze records too.
- **Guard.** Before the S9 guard existed, three small Python calls ran without it. One printed the start of the reconciliation file. No evaluation file was opened. The rules document `evaluator_requirements.md` was searched for its headings.
- `src/eval/run_eval.py`, named in the old plan for S9, is not built. It belongs to the protocol of Phase 6.
- On a day without any eligible text the question is no longer embedded. No result changes.
- A comparison over decades is split at every change of the collection. That can take minutes.
- The statement check compares words, figures, dates and groups. It is no semantic verifier. Omitted conditions can pass: C108, C110, C111 and C113 stay open, as decided.
- The register covers the 117 documents that were read. Others can hold temporary wordings that no scan found.
- r7.3 with `qwen3:4b-instruct` stays the development architecture. **Its strict result stays 0 of 4.** No model is approved for production.

Nothing is staged or committed. The smoke test, the thermal investigation and Phase 6 are not started.
