# S8-B, approval B: review packet for the nine runs on frozen r6

28 December 2026. For the architecture review. Nothing here has been checked by a person: the development agent, which built r6 and had read the cases before, made all assessments.

## 1. Summary

- All nine approved runs (N01 to N08, then B01) completed once, in order, without a retry, a safety stop or a deviation.
- **Three of the eight independent cases pass in full: N04, N06, N08.** The same three meet the primary expectation.
- **N05 is the most serious result.** The final answer states a duty that no source holds (send the adjustment schedule through the Quartz Portal), with a real citation. The checker let it through.
- **The most frequent fault is ours, not the model's.** The output format cuts a claim at 240 characters and a note at 140. The checker then withholds the cut text, and the answer says that "the evidence does
  not support" it. This hit 6 of the 8 withheld texts and cost N03 its main figure and N01 its ordinary deadline.
- The program's additions helped in N02 and N06 and harmed in N01, N03, N05 and N07. In the end the final answers meet 18 of 28 required points, the raw outputs 19.
- **B01 fails.** It avoids the known wrong answer (₹20 crore as the minimum for all NBFCs), but refuses entirely and does not show the supported figure for housing finance companies.

**What the cases test:** generation and answer construction from prepared evidence. They do not test scope extraction, retrieval or end-to-end accuracy. Eight invented cases allow no rate for real questions.

## 2. Results for N01 to N08

B09 and B01 are not in this section.

| Case | Status got | Status accepted | Raw content | Final content | Primary | Full |
|---|---|---|---|---|---|---|
| N01 | not answered | no | incorrect | incorrect | fail | fail |
| N02 | partly answered | yes, for the wrong reason | partly correct | partly correct | fail | fail |
| N03 | partly answered | no | partly correct | partly correct | fail | fail |
| N04 | partly answered | yes | correct | correct | pass | **pass** |
| N05 | partly answered | yes, for the wrong reason | incorrect | incorrect | fail | fail |
| N06 | partly answered | yes | partly correct | correct | pass | **pass** |
| N07 | not answered | yes | partly correct | partly correct | fail | fail |
| N08 | answered | yes | correct | correct | pass | **pass** |

"Incorrect" means a false statement on a primary part of the question. "Partly correct" means right content with a missing part or a wrong "not answered" line.

| Measure | Raw output | Final answer |
|---|---|---|
| Content correct / partly / incorrect | 2 / 4 / 2 of 8 | 3 / 3 / 2 of 8 |
| Required points met / partly / not met | 19 / 3 / 6 of 28 | 18 / 3 / 7 of 28 |
| Forbidden statement made | N05 | N05 |
| Material omissions | 7 | 8 |
| Institution scope right / partly / wrong | 6 / 1 / 0 of 7 | 4 / 1 / 1 of 6 |
| Interpretation of dates right / partly / wrong | 5 / 2 / 1 of 8 | 4 / 2 / 1 of 7 |
| Relationships right | 1 of 1 (N06) | 1 of 1 |
| Known source defect reported | 0 of 1 (N07) | 0 of 1 |

- **Status accepted:** 6 of 8.
- **Refusals:** N07 rightly gives no exact deadline. N01 refuses without need. N03 leaves out its main figure without need. N01 and N03 count as usefulness failures.

### What the checker did

28 texts were generated: 16 claims, 6 limits, 6 "not answered" lines, no conflicts. None was kept with a condition. No case had an empty output.

| Assessed as | Claims shown / withheld | Limits shown / withheld | "Not answered" shown / withheld | All shown / withheld |
|---|---|---|---|---|
| correct | 11 / 2 | 1 / 1 | 2 / 0 | 14 / 3 |
| incorrect | 1 / 1 | 1 / 1 | 4 / 0 | 6 / 2 |
| unresolved | 0 / 1 | 0 / 2 | 0 / 0 | 0 / 3 |
| total | 12 / 4 | 2 / 4 | 6 / 0 | 20 / 8 |

- Only one wrong text was withheld for its content: claim 2 of N01. The wrong limit of N02 was withheld because it was cut, by luck.
- One right text (limit 2 of N01) was withheld only because it contains the internal id "E2.1".
- "Not answered" lines are the weakest part: 4 of 6 are false, and all were shown. The checker has no test of whether the evidence does answer the point.
- "Shown" means that no check found a fault. It does not mean verified; N05 is the example.

### What the program added

Without the two fixed sentences on the collection and the checks: 6 correct statements (1 in N02, 5 in N06) and 11 false or misleading ones.

- "Left out because the evidence does not support it": in 6 answers (N01 to N05, N07). True for one text only, claim 2 of N01.
- N01: "The supplied circulars do not support an answer" and "no supported statement was found". Clause 4 answers both parts.
- N05: a needless gap on "NBFCs in general", and a needless warning on scope.
- N06: "The date of the replacement is not established" does not say which of two replacements it means.

**Where the final answer is better than the raw one,** it is through added information (N02, N06). In no case did withholding a wrong text alone make the answer better overall.

### Citations

- 13 of 16 claims have a citation that supports them in full, 2 in part (both in N01), 1 not at all (claim 2 of N05: a real passage about another filing).
- No invented id. The output format allows only supplied ids, so this says nothing about the model.
- The four facts that the program added in N06 (and all of its facts in B09) show no source in the readable text. Each has its record id in the structured answer, so no provenance is lost there.
- N07: the source defect was in the input together with words to report it. Neither the model nor the program reported it.

### Did the C93 defects occur?

| Case | Predicted | Seen |
|---|---|---|
| N01 | always partly answered | Not observable: all claims were withheld, so the status fell to not answered. The cause did show: the program told the model that the asked group is not covered in general, and the model repeated it |
| N02 | answered, unless the model lists the open start date | Hidden: the accepted status comes from a false "not answered" line |
| N04 | answered if the model leaves out both gaps; misleading note on institutions | Did not occur: the model named both gaps. The note was in the input, not in the final answer |
| N05 | needless line on NBFCs in general | Occurred. It is also the only reason for the accepted status |
| N07 | defect not disclosed when no claim is shown | Occurred |

### Where the failures come from

| Case | Model | Checker | Answer construction |
|---|---|---|---|
| N01 | calls the later deadline ended; two false gaps | withheld the right ordinary deadline (cut) | misleading note in the input, false refusal |
| N02 | loses "at least"; confuses the two start dates; false gap | did not notice the lost "at least" | passed on a gap that contradicts the claim above it |
| N03 | false gap | withheld the main figure for one missing word | did not say that the main figure is missing |
| N05 | invents the channel, omits the duty to attach the schedule | accepted the invented channel | needless lines |
| N07 | ignores the source warning | withheld the quoted print (cut) | did not disclose the defect |

## 3. Known regression cases, kept apart

**B09** (approval A): meets its declared expectation. The content was written almost wholly by the program, since the model made no claim.
It shows that the runner works on the real runtime. It does not show how claims, citations or conflicts are handled.

**B01:**

| | 14B, r2 | 4B, r5 | 4B, r6 |
|---|---|---|---|
| ₹20 crore given as the minimum for all NBFCs | **yes, wrong** | no | no |
| ₹20 crore given for housing finance companies | no | yes | **no** |
| Start date said to be not established | no | no | no |
| Expectation met | no | no | no |
| Tokens in / out | 8,657 / 265 | 9,262 / 691 | 8,452 / 105 |
| First token | 324.4 s | 97.5 s | 84.4 s |
| Tokens/s in / out | 26.7 / 0.79 | 95.1 / 1.47 | 100.2 / 2.31 |
| Inference | 658.3 s | 566.3 s | 129.8 s |
| Peak commit rise | 12,557 MiB | 7,578 MiB | 6,024 MiB |

For B01, r6 is less useful than r5. Much of the shorter time comes from the shorter output (105 against 691 tokens).

## 4. Performance and safety

<<PERF>>

| N01 to N08, 4,096 tokens | Median | Range | Ten earlier synthetic cases on r5, median |
|---|---:|---|---:|
| Tokens in | 1,041 | 901 to 1,371 | 1,692.5 |
| Tokens out | 186.5 | 97 to 287 | 429 |
| First token | 6.6 s | 5.8 to 8.7 | 10.9 s |
| Tokens/s in | 158.9 | 156.2 to 163.1 | 156.5 |
| Tokens/s out | 13.0 | 12.2 to 14.1 | 10.3 |
| Inference | 20.7 s | 14.2 to 32.2 | 53.0 s |
| Complete, with load and unload | 53.7 s | 46.9 to 65.1 | 86.6 s |
| Peak RAM rise | 1,676 MiB | 1,655 to 1,715 | 1,655 MiB |
| Peak commit rise | 4,174 MiB | 4,122 to 4,222 | 4,159 MiB |

- Questions, evidence, prompt, format and lengths all differ from the earlier cases. This is no controlled comparison and no single change is shown to be the cause.
- No paging reading above 2,000 per second, no safety stop, mains power throughout, memory returned after every run.
- The hottest zone reached 93 °C. No throttling in N01 to N08. In B01 the graphics card reported a software thermal slowdown at 75 °C, as it did on r5.
- Runner time: 436.2 s for N01 to N08, 600.1 s for all nine. Clock time: 01:36:03 to 01:50:35, with the checks between runs.

## 5. Integrity

- Both freezes hold (10 and 83 files). All 12 lists of protected files hold, and so does the original list of 424.
- The 16 acceptance files and their 16 copies equal the author's hashes.
- All ten run records are complete (nine files each) and tied to the same response as their assessment. There is no eleventh run.
- After each run 17 checks passed, 18 where another run followed.
- The guard refused 145 of 145 forbidden attempts before the runs. Each approved request was sent once.
- Model-free suites, after the runs: `test_benchmark_runner_r6` 69, `test_r6_infrastructure` 19, `test_benchmark_assessment` 28, `test_case_loader` 120, `test_benchmark_r6` 23. **259 passed, 0 failed, 0 skipped, 0 deselected.** The full regression suite was not run, as instructed.
- The only code file changed is `benchmark_pins_r6.py`, which now names the authorisation of these nine runs. Nothing is staged or committed.
- No encoder, reranker or other model was run, and no gold data was read.

**Deviations: none.**

## 6. New findings

1. **The length limit cuts right claims, and the checker then drops them** (C94). The limit stands only in the output format; the prompt does not mention it.
2. **A cut text that happens to end in a full stop is not noticed** (C94). B01 shows a sentence that ends in "(e.".
3. **A claim can cite a real passage on another subject** (C95). N05: "adjustment schedule" does not occur in the cited clause, and no check looks.
4. **"Not answered" lines are not checked against the evidence** (C96). 4 of 6 are false.
5. **The sentence on withheld texts gives a false reason** (C97).
6. **A lost "at least" is not noticed** (C95). N02 turns a minimum into an exact period.

## 7. Correction proposal

Nothing is built. **The independent cases have now been used:** from here on N01 to N08 are regression cases, and any corrected version needs new cases from the independent author.

### Recommended: one revision with six changes

| # | Root cause | Seen in | Change | Regulatory risk now | Gain | Cost |
|---|---|---|---|---|---|---|
| 1 | Claim-checking limits: a citation on another subject | N05 | Withhold a claim when a term of the question that it uses is missing from the cited passage but stands in another supplied one | **high**: a false duty with a citation | medium | small. First measure on the preserved outputs how many right claims it would drop |
| 2 | Source quality | N07 | Always show a known defect of a passage in use, with the printed words, whether or not a claim is shown | **high**: the reader cannot know why there is no answer | high | small |
| 3 | Completeness: the length limit | N01, N02, N03, N04, N05, N07, B01 | Raise both limits well above the longest useful sentence, ask for one short sentence per claim, and detect a cut by length alone | medium: right rules disappear | **high** | small |
| 4 | Completeness: refusal although the rule text is held | N01, N03, B01 | When rule text in use has no shown claim, the program quotes the clause word for word, with its applicability sentence and start date | medium | **high** | medium. It must keep the strict scope: B01 would show ₹20 crore under "applies to Housing Finance Companies", not as an answer for NBFCs |
| 5 | Status and gaps | N01, N04, N05 (C93); C96, C97 | Keep the condition of the asked group; ask for one claim per group and period; give the true reason for a withheld text ("incomplete" or "did not pass the checks"); head the model's gaps "The generated answer does not cover" | medium | medium | medium |
| 6 | Citations of added facts | N06, B09 | Give each added fact a visible source, state it once, name the replacement whose date is open, correct the refusal reason of B09 | low | medium | small |

Changes 1, 2 and 3 first. Change 4 makes the answers useful even when the model fails, but puts more of the answer into the program; the review should decide on it.

### Separate decisions, not part of that revision

| Root cause | Defect | Proposal | Priority |
|---|---|---|---|
| Eligibility in time (C91) | the draft 3543 is used as a rule | one reviewed entry that marks it as a draft; look at 1149 | **before any real question that touches deposits**: small cost, high risk |
| Eligibility in time (C92) | the relaxation of 11422 counts as a rule for seven years | a reviewed list of provisions with their own end. First search the corpus to see how many there are | **high**, cost not known |
| Institution scope (F46) | the reader misreads three ordinary kinds of sentence | correct them with invented sentences, then repeat the audit. No cited real document is known to be affected | medium |
| Model interpretation | the model overlooks a live option (N01), a warning (N07) and "at least" (N02) | no change of the prompt from these cases. Compare amounts and "at least" / "not more than" in the checker, as a later step | medium |
| Relationship answers | the program already answers settled questions (B09, N06) | later: answer them without generation when the records settle them in full. Not measured | low |
| Performance | 4,096 tokens: enough. 16,384: over two minutes, mostly reading the input | no change now. Later, fewer passages for broad questions such as B01 | low |

No comparison with another model size is proposed. At least three of the five failed cases (N01, N03, N07) fail through our own limits, whatever the model writes or despite a right text.

### How to test the revision

Develop on the DEV cases and invented sentences. Use N01 to N08, B01 and B09 only as regression. Judge it on new cases that the independent author writes after the freeze.

## 8. Remaining blockers

1. Review of this packet and a decision on section 7.
2. New unseen cases for any corrected revision.
3. C91, C92 and C93 are open, as are C94 to C97.
4. No person has reviewed the scope audits, the assessments or the questions. This still blocks production and the formal evaluation.
5. S8-B stays open. S8-C, S9 and Phase 6 are not started.

## 9. Per case: raw output, final answer, decisions and assessment

In the tables, "Checker" gives its result and the checks that failed; "Correct" to "Why" are the assessment. The forms are in `r6-infra/assessments/`, the counts in `assessment.json`.

<<CASES>>
