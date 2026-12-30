# S8-B: four independent acceptance cases on r7.3

29 December 2026. For the architecture review. All judgements are by the implementation agent, which built r7.3 and had read the expected answers. **No person has validated anything.**

## 1. Result

**No case passes in full, and none meets its primary expectation. Two of four get the accepted status (P01, P04).** All four runs were complete, safe and verified. Each request was sent once.

<<OUTCOMES>>

- **No forbidden statement reached a final answer.** One was written, in P04 (a false replacement), and the check stopped it. That is a single case, so it says little about how well the check rejects wrong claims.
- **Of 18 required points the final answers meet 8**, 5 through the model and 3 through the program. 5 are partly met, 2 stand only in a quotation, 3 are missing. The raw output meets 7.
- **The commonest model fault is a left-out condition**: in 4 of 8 claims (P01, P02, twice in P03). The check noticed none of them.
- **P03 is the weakest result.** The model found both calculation bases and the earlier lead time, and the reader sees none of them as an answer.
- **P01 is a close call.** Its claim names the companies as the question does. Read mildly, P01 passes in full. I judged strictly, because the author lists the restriction to applications received through a broker as a primary point.

These four cases are three unchanged independent ones and one that was revised after an application-compatibility failure. They test generation, checking and answer construction from prepared evidence. They say nothing about retrieval, eligibility, scope extraction, end-to-end accuracy or production reliability, and four cases are no accuracy estimate. They are not combined with any earlier result.

## 2. What the cases were meant to show

- **P01, present rule.** Company group, exception and assumed start are handled well. The assumed start comes from the program.
- **P02, three filings.** Kept apart: the deadline and the contents given are those of the restoration report. It leaves out that the interruption must be unplanned, and to whom the report goes. The answer covers every part asked and is still called partial, for two separate reasons: the program doubts that the bank is covered, and it repeats the model's wrong line that the deadline is open.
- **P03 version 2, two bases.** The model gives both bases, leaves out the treatment of same-day cash in both periods, and does not say that the later lead time cannot be known. It wrote "July 2063 to September 2063" and "April 2064 to June 2064" where single months were asked, so all four claims were withheld.
- **P04, uncertain link.** The model states the replacement as a fact. The final answer keeps the withdrawal and the uncertain link apart, but does not say that the record gives 037A as the reference.

**On the wider periods in P03.** They are the periods of the original P03, so I looked for a leak and found none. The request that was sent has the declared hash and contains neither "September" nor "June" in any form. The original was never sent to a model, and the model was loaded afresh. Why the model widened the months is not known. The two later claims also go beyond what the evidence was prepared for, so withholding is defensible; the cost is that right rules are lost with a wrong label.

## 3. The four cases

<<CASES>>

## 4. Known and new defects seen (none corrected)

| | Seen in | What happened |
|---|---|---|
| C108 | not seen | |
| C109 | not triggered by version 2 | the refusal of the original P03 stays the finding |
| C110 | P02 | as foreseen: "whether the supplied rule text covers banks as asked is not settled" |
| C111, new | P04 | a reference without a slash is read as a figure: "37 is not in the cited evidence". The claim was wrong anyway; a right claim naming the references would meet the same objection |
| C112, new | P03 | the fallback quotes a clause only if it shares enough words with the *whole* question. Each clause answers one half of a two-part question, so the two clauses with the amounts were left out |
| C113, new | P02 | "when was the filing due" stays listed as open although a shown claim gives the deadline. The r7.2 correction of C104 does not catch this wording; the exact cause was not investigated |

Earlier handwritten diagnostics (28 December) had foreseen the status of P02 and the incomplete first point of P04. They are not results and are not counted here.

## 5. Case validation

- **P01, P02, P04:** identities and requests are those validated on 28 December.
- **P03 version 2:** the internal case id is still P03. It differs from the original in the question's period wording, two period end dates and the date phrases of four expected points, and in nothing else. The frozen loader reads whole July 2063 and whole April 2064; both lie inside the use of their orders. All evidence is in the input, and the evidence object is the same as with the original's passages. Changing, removing or corrupting the expected file does not change the request.
- My conclusions for version 2 agree with its expected answer. They were **not blind**: I had read the first version's expected answers before, and the comparison of the files showed the new lines.
- **The original P03** followed specification 4 and failed application validation, because the frozen question reader cannot read a comparison of ranges of several months. No model was loaded then. Both versions and the stop report are preserved (`compatibility-record.json`).

## 6. Execution declaration

Authorisation `s8b-r73-acceptance`, file sha256 `<<AUTH>>`, approval digest `<<PIN>>`. Freeze `s8b-freeze-r7.3`, sha256 `d4cadebc7902004cbb6f378032a6014f8a7f777192e0d00477676cf0e2317b47`.
Model `qwen3:4b-instruct`, Q4_K_M, Ollama 0.40.26, temperature 0, seed 20261223, 1,024 output tokens, 256 tokens of safety. Prompt `s8b-prompt-6`, schema `s8b-answer-schema-3`.

<<DECLARATION>>

Hashes are shortened here; `authorisation.json` has them in full.

- **Input folder.** The runner reads one folder, so `execution-input/` holds byte-identical copies of the eight approved files. `launch.py` points the runner's setting `CASES` to it, as the runner's own tests do. No frozen file was changed. `launch.py` was written for this run; it refuses any other set of files and is bound in the authorisation.
- **Guard `s8b-run-guard-4`.** The r7.1 guard with a new table. In a rehearsal without a model all 272 forbidden attempts were refused, among them the original P03 question, the r6 and r7.1 requests, changed requests and a second attempt.

## 7. Performance and safety

<<PERF>>

<<SAFETY>>

- No safety stop, mains power throughout, no thermal slowdown flag of the graphics card, page file use unchanged. The model was unloaded after every run and memory came back.
- **Heat is worth watching.** The hottest zone reached 93 °C in P01 and P02. In P04 the processor clock was below its nominal value while writing. The runner records temperatures and does not stop for them.
- P01 had two and P04 one reading above the paging threshold; ten stop a run.
- Questions and output lengths differ from the earlier experiments, so no speed comparison is made.

**The first start was refused.** At 01:15 the environment check found a browser using 15% of the processor and 5.2 GB of memory. Nothing was loaded or sent. After the final clearance and a quiet reading the series ran from 05:27 to 05:34. The refused reading is kept.

## 8. Integrity

- The freeze, the five earlier freezes and all 17 protected lists hold, before and after the runs. The one known difference is the STOP file of B09, moved with approval. The original and revised case files are unchanged.
- All 19 checks after each run passed. They include the request sent, the prompt count, the settings, unloading and memory.
- `tests.test_r73_freeze` now shows **2 failures of 34, both expected**, and the frozen test is unchanged. One says that no fresh case, approval or run exists; that described the time before the cases were written. The other expects the approval file `benchmark_pins_r73.py` to be empty; that file is outside the freeze on purpose. The checks of the implementation itself pass. `tests.test_benchmark_runner_r73` has a similar line ("nothing is approved") and would fail for the same reason; it was not run again.
- Nothing is staged or committed. No encoder, reranker, other model or gold data was used.

## 9. Recommendation on closing S8-B

**I recommend closing S8-B with r7.3 as the selected development architecture, with the limits below on record.** The reason is not that the cases passed: none did. The stage has answered its question. A 4B model on this machine writes usable but often incomplete statements, and the program around it kept wrong ones out of these four answers. Another round on generation is not recommended because of these cases.

**Selected:** r7.3 with `qwen3:4b-instruct` Q4_K_M, temperature 0, 1,024 output tokens, context by the existing rule. It is a development choice, not a production approval.

**Shown so far**
- Every citation and every added sentence can be traced to a source or record.
- Withdrawals, assumed starts and uncertain links are told by the program, whatever the model writes.
- A false replacement was stopped here.
- The runs are safe on this machine and fully recorded. Whether a second run gives the same text was not tested.
- The r7.2 rule for open parts was at work once, in P02, and was only half right. The r7.3 number correction had nothing to act on.

**Must be settled before the parts are joined (S9)**

| | Why it blocks |
|---|---|
| C109, comparison of ranges | the reader returns three single days instead of an error. The benchmark loader noticed; a live system has no such check and could answer for the wrong dates. At least it must refuse |
| C91 and C92 | a draft used as a rule, and a relaxation without its end, reach generation as good evidence. No later step can notice. Already approved as a separate task |

**To finalise in S8-C**
- the production path itself: so far there is only a benchmark harness
- the fallback: when claims are withheld, show the clauses that answer the question (C112). This is the safety net for the weakest results
- the wording of partial answers, so that a complete answer is not presented as doubtful (C110, C113)
- what a user sees after an unreadable output or a safety stop

**To document and measure in Phase 6, no blocker**
- left-out conditions, which the check cannot see: the most important remaining risk, because the answer looks complete
- needless "partly answered" (C108, C110, C113) and references read as figures (C111; RBI references usually contain a slash, so the effect there may be small)
- "consistent" means that no check found anything, never that a claim is right
- omissions and widened periods by the 4B model

**Hardware.** About a third of the model runs on the processor. A run took 52 to 83 seconds with loading. Long contexts are much slower (1.5 tokens per second at 16,384 in an earlier run). Free memory must be watched: a browser alone made the machine unsuitable.

**A person still has to check** the four assessments here (P01 first), the earlier assessments, the scope audit and the evaluation questions. Until then no accuracy figure should be published.

## 10. Deviations

- The start script `launch.py` and the series script are new. Neither changes frozen code.
- The evidence-first conclusions for P03 version 2 were not blind (section 5).
- The rehearsal took longer than ten minutes and finished in the background.
- Three extra environment readings were taken (`precheck-1` to `-3`), one of them after the refusal to find its cause.

## 11. Files

In `data/benchmark/s8b/r7.3/`: `runs/` (56 records) and, in `acceptance/`, `authorisation.json`, `execution-input/`, `launch.py`, `series.sh`, `series.log`, `run_guard/`, `guard-validation.json`, `environment.ps1`, `environment/`, `case-validation-v2.json`, `evidence-first-P03-v2.md`, `compatibility-record.json`, `assessments/`, `assessment.json`, `performance.json`, `freeze-check-before.txt`, `freeze-check-after.txt`, the scripts that made them, and this packet. The files of 28 December are unchanged.
Changed elsewhere: `src/generate/benchmark_pins_r73.py` (the approval entry), `data/notes/corrections.md` (C111 to C113), `findings.md` (F57), `log.md`, `CLAUDE.md`, and the new list `data/benchmark/manifests/protected-r7.3-acceptance.json`.

**Not done:** S8-B is not closed. Nothing was corrected, and S8-C, S9 and Phase 6 are not started.
