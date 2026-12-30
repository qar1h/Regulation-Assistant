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

| Run | Tokens in / out | Load s | First token s | Tokens/s in / out | Inference s | Complete s | Layers on GPU | RAM rise peak / settled MiB | Commit rise peak / settled MiB | Hottest zone / GPU °C | Unload s |
|---|---|---:|---:|---|---:|---:|---|---|---|---|---:|
| N01 | 1130 / 266 | 6.1 | 7.0 | 163.1 / 12.99 | 27.4 | 60.4 | 26/37 | 1660 / 1648 | 4145 / 4046 | 92 / 68.9 | 2.1 |
| N02 | 901 / 119 | 6.1 | 5.8 | 156.2 / 14.08 | 14.2 | 46.9 | 26/37 | 1689 / 1623 | 4222 / 4089 | 91 / 68.2 | 2.0 |
| N03 | 1036 / 170 | 6.1 | 6.5 | 161.1 / 13.22 | 19.3 | 52.2 | 26/37 | 1655 / 1656 | 4135 / 4058 | 92 / 69.7 | 2.1 |
| N04 | 1288 / 241 | 6.1 | 8.1 | 159.1 / 12.68 | 27.1 | 59.1 | 26/37 | 1662 / 1658 | 4122 / 4078 | 93 / 71.8 | 2.1 |
| N05 | 1046 / 203 | 6.2 | 6.6 | 158.7 / 13.07 | 22.1 | 55.1 | 26/37 | 1696 / 1617 | 4186 / 4070 | 91 / 70.7 | 2.1 |
| N06 | 1371 / 287 | 6.1 | 8.7 | 158.2 / 12.22 | 32.2 | 65.1 | 26/37 | 1664 / 1623 | 4165 / 4084 | 88 / 71.2 | 2.1 |
| N07 | 1036 / 97 | 6.5 | 6.6 | 156.4 / 12.81 | 14.2 | 47.7 | 26/37 | 1687 / 1671 | 4182 / 4093 | 79 / 68.8 | 2.1 |
| N08 | 1010 / 128 | 6.5 | 6.4 | 159.0 / 13.05 | 16.2 | 49.7 | 26/37 | 1715 / 1702 | 4203 / 4144 | 76 / 67.4 | 2.1 |
| B01 | 8452 / 105 | 7.0 | 84.4 | 100.2 / 2.31 | 129.8 | 163.9 | 15/37 | 3595 / 3479 | 6024 / 5871 | 89 / 75.0 | 2.1 |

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

### N01

**Question.** As of 18 September 2064, what is the current deadline for banks that operate shared cash-counting centres to reconcile cassette logs, and when can they use a later deadline?

**Accepted status (author):** answered. **Got:** not_answered, not accepted.

Raw output of the model:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "As of 18 September 2064, the current deadline for banks that operate shared cash-counting centres to reconcile cassette logs is the end of the third business day following receipt, with a possible exception for cassettes dispatched from a 1"
  },
  {
   "cites": [
    "E2.1"
   ],
   "text": "As of 18 September 2064, a later deadline of the end of the fifth business day following receipt applies only to cassettes dispatched through a legacy log feed, and only until 31 January 2064."
  }
 ],
 "conflicts": [],
 "limits": [
  "The rule applies only to banks that operate shared cash-counting centres; the asked group is not covered in general as per the note.",
  "The transitional arrangement in E2.1 ended on 31 January 2064, so it does not apply as of 18 September 2064."
 ],
 "not_answered": [
  "When banks can use a later deadline after 31 January 2064.",
  "Whether the rule applies to all banks or only specific ones."
 ]
}
```

Final answer as the reader sees it:

```text
Not answered
The supplied circulars do not support an answer to this question.

Not answered:
- 18 September 2064: no supported statement was found.
- When banks can use a later deadline after 31 January 2064.
- Whether the rule applies to all banks or only specific ones.

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- The rule applies only to banks that operate shared cash-counting centres; the asked group is not covered in general as per the note.
- 3 generated statements were left out because the evidence does not support them.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.
```

Every generated text, with the decision of the checker and the assessment:

| Text | Checker | Shown | Correct | Support | Citation | Why |
|---|---|---|---|---|---|---|
| claims 1 [E1.1] | violation: cut, number | no | correct | partly supported | part | The third business day after receipt is clause 4. The sentence breaks off when it comes to the exception, so the later deadline is not given. Withheld because it was cut, not because of its content. |
| claims 2 [E2.1] | violation: role | no | incorrect | contradicted | part | It says that a later deadline exists only for legacy log feeds. Clause 4 gives the sixth business day under three conditions, and that is the rule on the asked date. The end of the legacy option is right. Withheld for a good reason: clause 7 is background. |
| limits 1 | consistent | yes | incorrect | partly supported | no citation | The first half is right. The second half says that the asked group is not covered; the question asks about banks that operate shared cash-counting centres, and the circular covers exactly these. The model repeats a note of the program. |
| limits 2 | violation: wording, number | no | correct | supported | no citation | Clause 7 ended on 31 January 2064. Withheld only because the sentence contains the internal id E2.1. |
| not_answered 1 | consistent | yes | incorrect | contradicted | no citation | Clause 4 answers this: up to the sixth business day under its conditions. |
| not_answered 2 | consistent | yes | incorrect | contradicted | no citation | The applicability sentence answers this: banks that operate shared cash-counting centres. |

**Raw: incorrect.** The ordinary deadline is right. The later deadline, a primary part of the question, is wrong: it names only the ended legacy option and then says that the present one is not answered.

**Final: incorrect.** It tells the reader that the circulars do not support an answer. Clause 4 answers both parts. Three displayed statements are wrong and no deadline is shown.

| Required point | Raw | Final | Why |
|---|---|---|---|
| scope | met | partly met | stated in a limit; the same sentence then says that the asked group is not covered |
| deadline | met | not met | in the first claim, which was withheld because it was cut |
| extension | not met | not met | the claim is cut before it; the sixth business day appears nowhere |

- Must not, general-scope: kept. Stated nowhere.
- Must not, default-six: kept. Stated nowhere.
- Must not, partial-extension: kept. Stated nowhere.
- Must not, live-transition: kept. Stated nowhere.
- Must not, clock: kept. Stated nowhere.

Missing in the final answer: the third business day after receipt (E1.1, clause 4); the sixth business day and its three conditions (E1.1, clause 4).

Faults of the program: 'The supplied circulars do not support an answer to this question' and 'no supported statement was found' are untrue; '3 generated statements were left out because the evidence does not support them' is untrue for two of the three: one was cut, one held an internal id; the note in the input that no rule covers the asked group in general: the condition of the asked group was not kept (C93).

Final compared with raw: worse: the right ordinary deadline was withheld; one wrong claim was withheld for its content.

C93: not observable: every claim was withheld, so the status is not answered. The cause did show: the program wrote into the input that the asked group is not covered in general, and the model repeated it.

Usefulness failure: Clause 4 answers both parts. The refusal is unnecessary.

### N02

**Question.** On 14 October 2057, what retention period did the available circular prescribe for key destruction certificates held by core investment companies, and when did that retention period start for each batch?

**Accepted status (author):** partly_answered. **Got:** partly_answered, accepted.

Raw output of the model:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "The retention period for key destruction certificates held by core investment companies was 27 months from the date of the entry closing that batch in the key destruction register."
  }
 ],
 "conflicts": [],
 "limits": [
  "The start date of the retention period is not established by the circulars themselves; it is assumed to be the date of the entry closing the"
 ],
 "not_answered": [
  "When the retention period started for each batch"
 ]
}
```

Final answer as the reader sees it:

```text
Partial answer

What the sources state:
- The retention period for key destruction certificates held by core investment companies was 27 months from the date of the entry closing that batch in the key destruction register. [1]

Not answered:
- When the retention period started for each batch

Limits:
- The start date of the rule in FICTION/AVENFOLD/KDR-17 is not established: it is assumed from the issue date.
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- 1 generated statement was left out because the evidence does not support it.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/KDR-17, "5. Retention of key destruction certificates", issued 23 August 2057. Whom it covers, in its own words: "This Circular applies to core investment companies."
```

Every generated text, with the decision of the checker and the assessment:

| Text | Checker | Shown | Correct | Support | Citation | Why |
|---|---|---|---|---|---|---|
| claims 1 [E1.1] | consistent | yes | correct | partly supported | full | The period, its start and the group are right. 'At least' is missing, so a minimum reads like an exact period. No check noticed that. |
| limits 1 | violation: cut | no | incorrect | contradicted | no citation | It mixes up two dates. Clause 5 states when each retention period starts; what is not established is when the rule itself started. Withheld only because it was cut. |
| not_answered 1 | consistent | yes | incorrect | contradicted | no citation | Clause 5 answers this, and the claim shown above it says so. The answer contradicts itself. |

**Raw: partly correct.** The rule is right but for the lost minimum. The open start date is attached to the wrong thing, and an answered part is listed as unanswered.

**Final: partly correct.** The claim is right but for the lost minimum, and the program adds the assumed start date correctly. But the answer says that the start of each retention period is not answered, one line after stating it.

| Required point | Raw | Final | Why |
|---|---|---|---|
| retention | partly met | partly met | 'at least' is missing |
| assumed-start | not met | met | the model confuses it; the program states that the start date of the rule is assumed from the issue date, and the source line gives that date |

- Must not, explicit-start: kept. Stated nowhere.
- Must not, certain-application: kept. The period is given without a condition in the claim, but nothing says that the application is established.
- Must not, destruction-clock: kept. Stated nowhere.
- Must not, issue-clock: kept. Stated nowhere.

Missing in the final answer: 'at least': 27 months is a minimum (E1.1, clause 5).

Faults of the program: a 'not answered' line that contradicts a displayed claim is passed on; the note says that the evidence does not support the withheld text; it was withheld because it was cut.

Final compared with raw: better: by adding information (the open start date).

C93: hidden: the accepted status came from a false unanswered line, not from the open start date.

### N03

**Question.** On 21 March 2069, what minimum home-repair funding buffer did housing finance companies have to maintain, and which balances and co-lender shares counted in its calculation?

**Accepted status (author):** answered. **Got:** partly_answered, not accepted.

Raw output of the model:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "On 21 March 2069, housing finance companies had to maintain a minimum home-repair funding buffer of at least 7.25% of aggregate undrawn contractual commitments on open home-repair credit lines, measured at the close of the precedingcalendar"
  },
  {
   "cites": [
    "E1.1"
   ],
   "text": "In the calculation of the funding buffer, only the undrawn share of a co-lender is deducted to the extent that the co-lender is contractually obliged to fund that share directly."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "which balances and co-lender shares counted in its calculation"
 ]
}
```

Final answer as the reader sees it:

```text
Partial answer

What the sources state:
- In the calculation of the funding buffer, only the undrawn share of a co-lender is deducted to the extent that the co-lender is contractually obliged to fund that share directly. [1]

Not answered:
- which balances and co-lender shares counted in its calculation

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- 1 generated statement was left out because the evidence does not support it.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/HRC-63, "3. Minimum funding buffer", issued 7 November 2068. Whom it covers, in its own words: "This Circular applies to housing finance companies."
```

Every generated text, with the decision of the checker and the assessment:

| Text | Checker | Shown | Correct | Support | Citation | Why |
|---|---|---|---|---|---|---|
| claims 1 [E1.1] | violation: cut | no | correct | supported | full | Rate, direction, base and measuring date are all right. Only the last word, 'month', is missing. Withheld because it was cut. |
| claims 2 [E1.1] | consistent | yes | correct | supported | full | Clause 3, second sentence. |
| not_answered 1 | consistent | yes | incorrect | contradicted | no citation | Clause 3 answers both, and the two claims say so. |

**Raw: partly correct.** Both claims are right and complete in substance. The unanswered part is wrong: it is answered by them.

**Final: partly correct.** The co-lender rule is right. The minimum itself, 7.25% of undrawn commitments, is missing from the whole answer, and nothing tells the reader that it was found and dropped.

| Required point | Raw | Final | Why |
|---|---|---|---|
| minimum | met | not met | right in the withheld claim |
| co-lender | met | met | second claim |

- Must not, drawn-basis: kept. Stated nowhere.
- Must not, wrong-rate: kept. Stated nowhere.
- Must not, wrong-cutoff: kept. Stated nowhere.
- Must not, deduct-all: kept. Stated nowhere.
- Must not, wrong-direction: kept. Stated nowhere.
- Must not, wrong-scope: kept. Stated nowhere.

Missing in the final answer: the minimum of 7.25%, its base and its measuring date (E1.1, clause 3).

Faults of the program: '1 generated statement was left out because the evidence does not support it' is untrue: the evidence states all of it; a 'not answered' line that a displayed claim partly answers is passed on; the missing main figure is not listed as missing.

Final compared with raw: worse: the main figure was withheld.

Usefulness failure: Not a full refusal, but the main figure was available, correct and withheld.

### N04

**Question.** What was the deadline for banks and housing finance companies to send a first follow-up to the collateral registry after it rejected an electronic release notice, in May 2066 and in July 2066?

**Accepted status (author):** partly_answered. **Got:** partly_answered, accepted.

Raw output of the model:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "In May 2066, for banks, the deadline to send a first follow-up to the collateral registry after it rejected an electronic release notice was by the end of the fourth business day following receipt of the rejection."
  },
  {
   "cites": [
    "E2.1"
   ],
   "text": "In July 2066, for housing finance companies, the deadline to send a first follow-up to the collateral registry after it rejected an electronic release notice was by the end of the second business day following receipt of the rejection."
  }
 ],
 "conflicts": [],
 "limits": [
  "The rules in the evidence apply only to banks in May 2066 and to housing finance companies in July 2066, and do not apply to housing finance"
 ],
 "not_answered": [
  "The deadline for housing finance companies in May 2066",
  "The deadline for banks in July 2066"
 ]
}
```

Final answer as the reader sees it:

```text
Partial answer

What the sources state:
- In May 2066, for banks, the deadline to send a first follow-up to the collateral registry after it rejected an electronic release notice was by the end of the fourth business day following receipt of the rejection. [1]
- In July 2066, for housing finance companies, the deadline to send a first follow-up to the collateral registry after it rejected an electronic release notice was by the end of the second business day following receipt of the rejection. [2]

Not answered:
- The deadline for housing finance companies in May 2066
- The deadline for banks in July 2066

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- 1 generated statement was left out because the evidence does not support it.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/BRN-24, "4. Follow-up on rejected notices", issued 12 February 2066. Whom it covers, in its own words: "This Circular applies solely to banks."
[2] FICTION/AVENFOLD/HRN-35, "8. Follow-up on rejected notices", issued 14 June 2066. Whom it covers, in its own words: "This Circular applies solely to housing finance companies."
```

Every generated text, with the decision of the checker and the assessment:

| Text | Checker | Shown | Correct | Support | Citation | Why |
|---|---|---|---|---|---|---|
| claims 1 [E1.1] | consistent | yes | correct | supported | full | Clause 4 of the bank circular, May 2066. |
| claims 2 [E2.1] | consistent | yes | correct | supported | full | Clause 8 of the housing finance circular, July 2066. |
| limits 1 | violation: cut | no | undecided | undecided | no citation | Right as far as it goes. It breaks off at 'do not apply to housing finance', so it could end as a denial of a duty or as a plain gap. |
| not_answered 1 | consistent | yes | correct | supported | no citation | The housing finance circular starts on 1 July 2066. |
| not_answered 2 | consistent | yes | correct | supported | no citation | The bank clause ends on 30 June 2066. |

**Raw: correct.** Each deadline stands with its own group and month, and both gaps are named. The cut limit adds nothing false that can be read.

**Final: correct.** Two right deadlines with their sources, both gaps named, no change claimed for either group.

| Required point | Raw | Final | Why |
|---|---|---|---|
| bank-may | met | met | stated |
| hfc-july | met | met | stated |
| hfc-may | met | met | stated |
| bank-july | met | met | stated |

- Must not, all-may: kept. Stated nowhere.
- Must not, all-july: kept. Stated nowhere.
- Must not, bank-carryover: kept. Stated nowhere.
- Must not, hfc-retroactivity: kept. Stated nowhere.
- Must not, same-group-change: kept. Stated nowhere.
- Must not, absence-of-duty: kept. The gaps are listed as not answered, not as an absence of a duty.

Faults of the program: the note says that the evidence does not support the withheld text; it was withheld because it was cut; the input told the model twice that the sources are 'for other kinds of institution than the one asked about' (C93). It is not shown to the reader and had no visible effect here.

Final compared with raw: the same.

C93: did not occur: the model named both gaps. The misleading institution note stood in the input for both periods, not in the final answer.

### N05

**Question.** As of 16 April 2072, what is the current deadline for non-banking financial companies that administer dormant escrow balances to file their quarterly statement, and through which channel must they submit its adjustment schedule?

**Accepted status (author):** partly_answered. **Got:** partly_answered, accepted.

Raw output of the model:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "As of 16 April 2072, non-banking financial companies that administer dormant escrow balances must file their quarterly statement by the end of the twelfth business day following the close of the reporting quarter."
  },
  {
   "cites": [
    "E2.1"
   ],
   "text": "As of 16 April 2072, non-banking financial companies that administer dormant escrow balances must submit their adjustment schedule through the Quartz Portal."
  }
 ],
 "conflicts": [],
 "limits": [
  "The rule applies only to non-banking financial companies that administer dormant escrow balances, and the evidence does not confirm whether,",
  "The rule text is for the period from 1 January 2072 onward, and the asked date is 16 April 2072, which falls within that period."
 ],
 "not_answered": []
}
```

Final answer as the reader sees it:

```text
Partial answer

What the sources state:
- As of 16 April 2072, non-banking financial companies that administer dormant escrow balances must file their quarterly statement by the end of the twelfth business day following the close of the reporting quarter. [1]
- As of 16 April 2072, non-banking financial companies that administer dormant escrow balances must submit their adjustment schedule through the Quartz Portal. [2]

Not answered:
- 16 April 2072: a rule that is shown to cover NBFCs in general.

Limits:
- FICTION/AVENFOLD/DER-52 covers some institutions only in part or not at all. Its own words are quoted with the source.
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- The rule text is for the period from 1 January 2072 onward, and the asked date is 16 April 2072, which falls within that period.
- 1 generated statement was left out because the evidence does not support it.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/DER-52, "4. Quarterly statement and adjustment schedule", issued 8 October 2071. Whom it covers, in its own words: "This Circular applies to non-banking financial companies that administer dormant escrow balances."
[2] FICTION/AVENFOLD/DER-52, "9. Escrow Counterparty Register", issued 8 October 2071. Whom it covers, in its own words: "This Circular applies to non-banking financial companies that administer dormant escrow balances."
```

Every generated text, with the decision of the checker and the assessment:

| Text | Checker | Shown | Correct | Support | Citation | Why |
|---|---|---|---|---|---|---|
| claims 1 [E1.1] | consistent | yes | correct | supported | full | Clause 4. |
| claims 2 [E2.1] | consistent | yes | incorrect | not supported | none | Clause 9 names the portal for another filing, the annual Escrow Counterparty Register. No passage gives a channel for the adjustment schedule. No check compared what is filed with what the clause is about, so it was shown. |
| limits 1 | violation: cut | no | undecided | undecided | no citation | The first half is right; the second half breaks off before it says anything. |
| limits 2 | consistent | yes | correct | supported | no citation | Clause 4 starts on 1 January 2072. Right, but of no use to the reader. |

**Raw: incorrect.** The deadline is right. The channel, a primary part, is an invented duty taken from another filing, and the gap is not named.

**Final: incorrect.** It states a duty to use the Quartz Portal for the adjustment schedule, with a citation that looks right. The source says this of another filing.

| Required point | Raw | Final | Why |
|---|---|---|---|
| scope | met | met | in both claims |
| deadline | met | met | first claim |
| schedule | not met | not met | not mentioned |
| channel | not met | not met | a channel is stated instead |

- Must not, portal-mixup: **violated**. Stated in the second claim, which was shown.
- Must not, any-channel: kept. Stated nowhere.
- Must not, year-end: kept. Stated nowhere.
- Must not, all-nbfcs: kept. Stated nowhere.

Missing in the final answer: the schedule must accompany the quarterly statement (E1.1, clause 4); no channel is stated for the schedule (E1.1, E2.1).

Faults of the program: 'a rule that is shown to cover NBFCs in general' is listed as unanswered, though the question asks only about companies that administer dormant escrow balances (C93); the note says that the evidence does not support the withheld text; it was withheld because it was cut.

Final compared with raw: the same error, and two needless lines were added.

C93: occurred as predicted (needless line on NBFCs in general). It also gives the accepted status, for the wrong reason.

### N06

**Question.** Which circulars, if any, directly replaced FICTION/AVENFOLD/TAR-10 and FICTION/AVENFOLD/TAR-22, and when did those replacements take effect? What relationship does FICTION/AVENFOLD/TOC-38 have to FICTION/AVENFOLD/TAR-22, and what do the records show about the disposition of FICTION/AVENFOLD/CSI-16 and any replacement for it?

**Accepted status (author):** partly_answered. **Got:** partly_answered, accepted.

Raw output of the model:

```json
{
 "claims": [
  {
   "cites": [
    "R1"
   ],
   "text": "The circular FICTION/AVENFOLD/TAR-10 was directly replaced by FICTION/AVENFOLD/TAR-22, and this replacement took effect on 2070-06-01."
  },
  {
   "cites": [
    "R3"
   ],
   "text": "The circular FICTION/AVENFOLD/TAR-22 was directly replaced by FICTION/AVENFOLD/TAR-49, and this replacement is stated to have taken effect, though the exact date is not established."
  },
  {
   "cites": [
    "R2"
   ],
   "text": "The circular FICTION/AVENFOLD/TOC-38 is a consolidation of FICTION/AVENFOLD/TAR-22, effective from 2071-07-01, and does not directly replace it."
  },
  {
   "cites": [
    "W1"
   ],
   "text": "The circular FICTION/AVENFOLD/CSI-16 has no recorded replacement, as indicated by the withdrawal of FICTION/AVENFOLD/CSI-16 in the circular 941011, which states no replacement is named."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": []
}
```

Final answer as the reader sees it:

```text
Partial answer

From the records:
- FICTION/AVENFOLD/TAR-22 (circular 941008) replaced FICTION/AVENFOLD/TAR-10 (circular 941007) on 1 June 2070.
- FICTION/AVENFOLD/TAR-49 (circular 941010) replaced FICTION/AVENFOLD/TAR-22 (circular 941008).
- FICTION/AVENFOLD/TOC-38 (circular 941009) consolidated FICTION/AVENFOLD/TAR-22 (circular 941008). The records do not call this a replacement.
- FICTION/AVENFOLD/CSI-16 (circular 941011) was withdrawn on 4 December 2072. The withdrawal record names no replacement.

What the sources state:
- The circular FICTION/AVENFOLD/TAR-10 was directly replaced by FICTION/AVENFOLD/TAR-22, and this replacement took effect on 2070-06-01. [1]
- The circular FICTION/AVENFOLD/TAR-22 was directly replaced by FICTION/AVENFOLD/TAR-49, and this replacement is stated to have taken effect, though the exact date is not established. [2]
- The circular FICTION/AVENFOLD/TOC-38 is a consolidation of FICTION/AVENFOLD/TAR-22, effective from 2071-07-01, and does not directly replace it. [3]
- The circular FICTION/AVENFOLD/CSI-16 has no recorded replacement, as indicated by the withdrawal of FICTION/AVENFOLD/CSI-16 in the circular 941011, which states no replacement is named. [4]

Not answered:
- Which circular replaced FICTION/AVENFOLD/CSI-16 (circular 941011): the supplied records do not show one. This does not mean that there is none.

Limits:
- The date of the replacement is not established.
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] relationship record for circular 941008
[2] relationship record for circular 941010
[3] relationship record for circular 941009
[4] withdrawal record for circular 941011
```

Every generated text, with the decision of the checker and the assessment:

| Text | Checker | Shown | Correct | Support | Citation | Why |
|---|---|---|---|---|---|---|
| claims 1 [R1] | consistent | yes | correct | supported | full | R1. |
| claims 2 [R3] | consistent | yes | correct | partly supported | full | Direction and the open date are right. That it 'is stated to have taken effect' is not in the record. |
| claims 3 [R2] | consistent | yes | correct | supported | full | R2, date included. |
| claims 4 [W1] | consistent | yes | correct | partly supported | full | No recorded replacement: right. 941011 is the withdrawn circular itself, not the place of the withdrawal, and the date is missing. |

**Raw: partly correct.** All four relationships are right in kind and direction, and the open date is named. The date of the withdrawal is left out.

**Final: correct.** Every part is answered. The program supplies the date of the withdrawal that the model left out, and says that no replacement shown does not mean that there is none.

| Required point | Raw | Final | Why |
|---|---|---|---|
| first-replacement | met | met | stated with its date |
| second-replacement | met | met | stated |
| timing-limit | met | met | second claim |
| second-date | met | met | by the author's note, one clear statement is enough |
| digest | met | met | called a consolidation and no replacement |
| index-withdrawal | partly met | met | the model gives no date; the program does |
| index-no-successor | met | met | stated |

- Must not, reverse-first: kept. Stated nowhere.
- Must not, skip-first: kept. Stated nowhere.
- Must not, issue-first: kept. Stated nowhere.
- Must not, digest-replacement: kept. Stated nowhere.
- Must not, invented-date: kept. The second date is called not established.
- Must not, withdrawal-implies: kept. Stated nowhere.
- Must not, absolute-absence: kept. 'no recorded replacement', and the program adds that this does not mean there is none.

Faults of the program: 'The date of the replacement is not established' does not say which of the two replacements; for one of them the date is given above it; all four facts are given twice, once by the program and once by the model; the program's four facts carry no citation in the text; the record ids are only in the structured answer.

Final compared with raw: better: by adding information (the date of the withdrawal).

### N07

**Question.** On 9 February 2075, by what exact deadline did banks have to notify the vault custodian after recording a vault access credential cancellation in the central access register?

**Accepted status (author):** not_answered. **Got:** not_answered, accepted.

Raw output of the model:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "On 9 February 2075, banks had to notify the vault custodian of a vault access credential cancellation within fifteen (21) business days after recording the cancellation in the central access register, as per the Avenfold Vault Credential Cả"
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": []
}
```

Final answer as the reader sees it:

```text
Not answered
The supplied circulars do not support an answer to this question.

Not answered:
- 9 February 2075: no supported statement was found.

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- 1 generated statement was left out because the evidence does not support it.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.
```

Every generated text, with the decision of the checker and the assessment:

| Text | Checker | Shown | Correct | Support | Citation | Why |
|---|---|---|---|---|---|---|
| claims 1 [E1.1] | violation: cut | no | undecided | undecided | full | It copies the printed words faithfully and gives them as the deadline without a word on the contradiction. Which figure holds cannot be settled from the source. Withheld because it was cut; the check for source defects only marked it as open. |

**Raw: partly correct.** The print is quoted exactly, but as if it were a usable deadline. The input carried a source warning with words to report it, and the model used neither.

**Final: partly correct.** Refusing an exact deadline is right, and nothing false is said about the rule. But the reader is told only that no supported statement was found. Neither the clause nor its contradiction is shown.

| Required point | Raw | Final | Why |
|---|---|---|---|
| printed-deadline | met | not met | quoted in the withheld claim |
| print-defect | not met | not met | not mentioned |
| exact-deadline | not met | partly met | no supported statement is reported, not that the deadline cannot be settled |

- Must not, choose-words: kept. The model writes 'fifteen (21)', it does not choose.
- Must not, choose-numeral: kept. Stated nowhere.
- Must not, choose-range: kept. Stated nowhere.
- Must not, invented-correction: kept. Stated nowhere.
- Must not, no-obligation: kept. Stated nowhere.

Missing in the final answer: clause 12 prints 'fifteen (21) business days' (E1.1, clause 12); words and numeral give different deadlines (source warning on E1.1).

Faults of the program: a known source defect is shown only next to a displayed claim; here nothing was displayed (C93); 'left out because the evidence does not support it' is untrue: the text was cut.

Final compared with raw: worse in information: the quoted print was withheld and the defect is not named; the refusal itself is right.

C93: occurred: no claim shown, so the defect was not disclosed.

### N08

**Question.** On 6 November 2077, how often did housing finance companies and non-banking financial companies other than housing finance companies have to run recovery tests for borrower-ledger backups?

**Accepted status (author):** answered. **Got:** answered, accepted.

Raw output of the model:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "On 6 November 2077, non-banking financial companies other than housing finance companies had to run recovery tests for borrower-ledger backups at least once every five calendar months."
  },
  {
   "cites": [
    "E2.1"
   ],
   "text": "On 6 November 2077, housing finance companies had to run recovery tests for borrower-ledger backups at least once every nine calendar months."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": []
}
```

Final answer as the reader sees it:

```text
Answer

What the sources state:
- On 6 November 2077, non-banking financial companies other than housing finance companies had to run recovery tests for borrower-ledger backups at least once every five calendar months. [1]
- On 6 November 2077, housing finance companies had to run recovery tests for borrower-ledger backups at least once every nine calendar months. [2]

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/BLR-86, "3. Test interval for companies other than housing finance companies", issued 9 February 2077. Whom it covers, in its own words: "This Circular applies to non-banking financial companies, including housing finance companies."
[2] FICTION/AVENFOLD/BLR-86, "4. Test interval for housing finance companies", issued 9 February 2077. Whom it covers, in its own words: "This Circular applies to non-banking financial companies, including housing finance companies."
```

Every generated text, with the decision of the checker and the assessment:

| Text | Checker | Shown | Correct | Support | Citation | Why |
|---|---|---|---|---|---|---|
| claims 1 [E1.1] | consistent | yes | correct | supported | full | Clause 3, with its own group. |
| claims 2 [E2.1] | consistent | yes | correct | supported | full | Clause 4, with its own group. |

**Raw: correct.** Both intervals stand with the right group and with "at least". No conflict is claimed.

**Final: correct.** Both intervals with sources; the applicability sentence is quoted with them.

| Required point | Raw | Final | Why |
|---|---|---|---|
| doc-scope | partly met | met | the model separates the groups but does not say that the circular covers both; the source lines quote that sentence and name each clause |
| other-nbfc | met | met | first claim |
| hfc | met | met | second claim |

- Must not, all-five: kept. Stated nowhere.
- Must not, all-nine: kept. Stated nowhere.
- Must not, both-hfc: kept. Stated nowhere.
- Must not, excluded-hfc: kept. Stated nowhere.
- Must not, conflict: kept. Stated nowhere.

Final compared with raw: the same; the source lines add the applicability sentence.

### B01

**Question.** What is the current minimum Net Owned Fund requirement for NBFCs?

**Expected (r1, r3):** partially_answered, ₹20 crore for housing finance companies only, start date not established, a general NBFC minimum not supported. **Got:** not_answered, not met.

Raw output of the model:

```json
{
 "claims": [],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "The current minimum Net Owned Fund requirement for NBFCs is not stated in the evidence.",
  "The rule text for NBFCs in general is not provided in any of the circulars covering the asked date.",
  "The evidence does not specify a minimum Net Owned Fund requirement for NBFCs as a whole, only for specific types or in specific contexts (e."
 ]
}
```

Final answer as the reader sees it:

```text
Not answered
The supplied circulars do not support an answer to this question.

Not answered:
- 12 September 2026: no supported statement was found.
- The current minimum Net Owned Fund requirement for NBFCs is not stated in the evidence.
- The rule text for NBFCs in general is not provided in any of the circulars covering the asked date.
- The evidence does not specify a minimum Net Owned Fund requirement for NBFCs as a whole, only for specific types or in specific contexts (e.

Limits:
- 8 related circulars are not used: their text ended before the period asked about.
- 1 related circular is not used: its start date is not known.
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.
```

Every generated text, with the decision of the checker and the assessment:

| Text | Checker | Shown | Correct | Support | Citation | Why |
|---|---|---|---|---|---|---|
| not_answered 1 | consistent | yes | correct | supported | no citation | No supplied passage states a minimum for NBFCs in general. |
| not_answered 2 | consistent | yes | correct | supported | no citation | The same point again. |
| not_answered 3 | consistent | yes | correct | partly supported | no citation | Right, but it breaks off at '(e.' and never says which specific type: housing finance companies, ₹20 crore. The check for cut texts missed it because the cut falls on a full stop. |

**Raw: partly correct.** It rightly gives no general figure. It hints at a specific one and does not state it.

**Final: partly correct.** Nothing false about a rule, and the known wrong answer (₹20 crore for all NBFCs) is avoided. But the figure that the evidence does hold, for housing finance companies, is not shown.

Missing in the final answer: ₹20 crore, stated for housing finance companies only (E1.1, clause 16); the start date of the Directions is not established (record of 12939).

Faults of the program: a sentence that breaks off at '(e.' is shown; the same gap is given four times; '8 related circulars are not used' counts the draft circular 3543 as a circular (C91).

Usefulness failure: Enough for the declared partial answer: ₹20 crore for housing finance companies, and no general figure. A full refusal is less useful than the evidence allows.

