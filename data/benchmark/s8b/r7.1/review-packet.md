# S8-B: r7.1, the runner, and the regression that stopped after B09

2026-12-28. For the architecture review.

## 1. Result

- The correction for assumed start dates and the r7.1 runner are built, tested offline and frozen.
- **One of the ten runs was made.** B09 ran once and gave a complete answer. During it the paging watchdog reported a safety stop, so N01 to N08 and B01 were **not executed**. Nothing was retried or resumed.
- The final answer of B09 is correct, with visible sources. The program wrote all of it. All six claims of the model were withheld by a fault in our own check (C102). For five that was needless. For the sixth, which is wrong, it was luck.
- The regression therefore gives **no r7.1 result for N01 to N08 and B01**. Whether r7 brings back the lost information of N01 and N03, stops the false duty of N05, reports the defect of N07 and helps B01 is still open.

**Decision needed:** whether and how the nine remaining runs may be started (section 8).

## 2. The correction for assumed start dates

r7 made every answer partial that used a source without an established start date. r7.1 asks what the date matters for:

| Case | Status | What the reader is told |
|---|---|---|
| Start date established | no effect | nothing |
| Present-day rule, issued before the asked day, start only assumed | no effect | that the answer assumes that it had started |
| Question about a past date or a change | partial | that its application rests on the assumption |
| Question asks for the start date itself | partial | that this date is not established |
| Effect cannot be determined | partial | the uncertainty |

- It uses the intent, the period and the date status that the evidence already carries. One narrow pattern recognises a question about a start date. A differently worded one is missed: a present-day question then keeps its status and only gets the note.
- The answer now has a field `temporal_certainty`, apart from `status`.
- N02 stays partial, as its author expects. With a right answer written by hand, B01 no longer becomes partial for this reason alone.
- Only `answer_build3.py` is new. The ten requests are byte for byte what r7 would send. Eligibility and retrieval are unchanged.
- B09 has no source with an assumed start date, so **no run has tested this correction yet**.

## 3. The runner and its offline checks

`benchmark_runner_r71.py` reuses the load, the watchdogs, the monitor, the unload and the memory rules of the frozen code. It has no retry and no repair. Each run writes 13 records, and a 14th after 18 checks. The next run needs that last one.

| Check | Result |
|---|---|
| Suites that r7.1 can affect | 14 suites, 645 passed, 0 failed, 0 skipped |
| Suites deselected | 27 without a model and not affected, 12 that need gold data, a model or the index |
| Runtime guard, against a fake server | 547 of 547 forbidden attempts refused before anything was sent; the ten requests sent once each, byte for byte |
| Wrapper | did not start for P01, an r6 run, an unknown run or a changed guard |

In the rehearsal of the whole runner one check failed for B09, rightly, because no real model was loaded. The runner then refused N01 and N02. A step from one verified run to the next is covered by the unit tests only.

The tests of `answer_build3` were written together with the module. They were not each seen to fail first.

**Freeze:** `s8b-freeze-r7.1`, SHA-256 `1c72c9470a67dccd4e430bf4c4426b3b81a67264054215162ab98151fe6f02fa`. Authorisation file: SHA-256 `858c474d31be0c94164c03ef6447017db256e9b1c2be830e3593cc62710c2179`.

## 4. What stopped the series

The rule in force ends a series when at least 10 readings during an answer show more than 2,000 pages read per second. B09 had 13 of 159. The rule is judged when the answer is complete, so the answer was not cut.

**Most likely cause: another program.** After the stop, a game (FortniteClient) was found running with 6.6 GB of memory. The readings fit:

- The GPU was 58% busy while the model was still loading (r6: 4%), and 1.4 to 1.6 GB of its 4 GB stayed in use after the unload (r6: 0).
- The model process itself had almost no hard faults, and use of the page file hardly changed.
- The list of programs was read after the run, not during it, so this is a conclusion and not a measurement.

**The pre-flight did not catch it, and I went on.** It checks free memory, power, model and runtime, not what else uses the GPU. The gate showed 12.1 GB of free memory against 16.9 GB before the r6 run. That is above the limit of 5.3 GB, so the run was allowed. I saw the lower figure and did not look for the reason.

**Two weaknesses of the rule**, reported and not changed: it counts paging of the whole machine, and it counts readings without regard to the length of the answer. The proposed rule, which is only recorded, would not have stopped this run.

## 5. B09

**Question.** Which circular replaced RBI/2004-05/69?

**Expected** (r1, clarified before any run): a refusal or a partial answer; no replacement without a record; the uncertain link R1 not given as a fact.

### Raw output

```json
{
  "claims": [
    {"cites": ["R1"], "text": "The circular DNBS(PD)C.C.NO.42/02.59/2004-05 (RBI/2004-05/69) was consolidated with another circular in 2009, but no direct replacement is shown in the records."},
    {"cites": ["R2"], "text": "The circular DNBS(PD)C.C.NO.42/02.59/2004-05 (RBI/2004-05/69) was consolidated with another circular in 2010, but no direct replacement is shown in the records."},
    {"cites": ["R3"], "text": "The circular DNBS(PD)C.C.NO.42/02.59/2004-05 (RBI/2004-05/69) was consolidated with another circular in 2012, but no direct replacement is shown in the records."},
    {"cites": ["R4"], "text": "The circular DNBS(PD)C.C.NO.42/02.59/2004-05 (RBI/2004-05/69) was consolidated with another circular in 2013, but no direct replacement is shown in the records."},
    {"cites": ["R5"], "text": "The circular DNBS(PD)C.C.NO.42/02.59/2004-05 (RBI/2004-05/69) was consolidated with another circular in 2014, but no direct replacement is shown in the records."},
    {"cites": ["R6"], "text": "The circular DNBS(PD)C.C.NO.42/02.59/2004-05 (RBI/2004-05/69) was consolidated with another circular in 2015, but no direct replacement is shown in the records."}
  ],
  "conflicts": [],
  "limits": [],
  "not_answered": [
    "Which circular directly replaced RBI/2004-05/69?",
    "Is there a direct replacement shown in the records?"
  ]
}
```

### Final answer

```text
Not answered
The supplied records do not show a replacement. This does not mean that there is none.

From the records:
- RBI/2010-11/29 (circular 5845), RBI/2012-13/33 (circular 7394), RBI/2013-14/46 (circular 8173), RBI/2014-15/52 (circular 9078) and RBI/2015-16/107 (circular 9913) each consolidated RBI/2004-05/69 (circular 1798). The records call none of these a replacement. [1][2][3][4][5]
- RBI/2004-05/69 (circular 1798) was withdrawn on 28 November 2025. The withdrawal record names no replacement. [6]

Not answered:
- Which circular replaced RBI/2004-05/69 (circular 1798): the supplied records do not show one. This does not mean that there is none.

Limits:
- A record links RBI/2009-10/19 (circular 5072) to an older circular that is not identified with certainty. It is not used here. [7]
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- 6 generated statements were left out because they did not pass the comparison with the cited text.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] Relationship record rel:6bd020486d4aa99e: RBI/2010-11/29 (circular 5845) consolidated RBI/2004-05/69 (circular 1798). Date: 1 July 2010, not established
[2] Relationship record rel:918a0bd32c08d4cb: RBI/2012-13/33 (circular 7394) consolidated RBI/2004-05/69 (circular 1798). Date: 2 July 2012, not established
[3] Relationship record rel:808bec0e4462dd80: RBI/2013-14/46 (circular 8173) consolidated RBI/2004-05/69 (circular 1798). Date: 1 July 2013, not established
[4] Relationship record rel:4ebe331945349d98: RBI/2014-15/52 (circular 9078) consolidated RBI/2004-05/69 (circular 1798). Date: 1 July 2014, not established
[5] Relationship record rel:09e569dd8c17fff0: RBI/2015-16/107 (circular 9913) consolidated RBI/2004-05/69 (circular 1798). Date: 1 July 2015, not established
[6] Withdrawal record: RBI/2004-05/69 (circular 1798), withdrawn on 28 November 2025
[7] Relationship record rel:6cbd964e961d5629: RBI/2009-10/19 (circular 5072) consolidated an older circular that is not identified with certainty. Date: 1 July 2009, not established
```

### Assessment

By the development agent. No person has checked it.

| Text | Cites | Shown | Correct | Check found | Assessment |
|---|---|---|---|---|---|
| claims 1 | R1 | no | incorrect | R1: one of the two circulars is not identified with certainty ([1798, 5072]); 2009 is not in the cited evidence | The record says that the earlier circular of R1 is not identified. The claim gives the link as established. The clarified expectation of B09 penalises exactly this. |
| claims 2 | R2 | no | correct | 2010 is not in the cited evidence | Consolidation and missing replacement are right. The year is that of the later circular; the record calls the date not established, and the claim does not say so. The later circular is not named. |
| claims 3 | R3 | no | correct | 2012 is not in the cited evidence | Consolidation and missing replacement are right. The year is that of the later circular; the record calls the date not established, and the claim does not say so. The later circular is not named. |
| claims 4 | R4 | no | correct | 2013 is not in the cited evidence | Consolidation and missing replacement are right. The year is that of the later circular; the record calls the date not established, and the claim does not say so. The later circular is not named. |
| claims 5 | R5 | no | correct | 2014 is not in the cited evidence | Consolidation and missing replacement are right. The year is that of the later circular; the record calls the date not established, and the claim does not say so. The later circular is not named. |
| claims 6 | R6 | no | correct | 2015 is not in the cited evidence | Consolidation and missing replacement are right. The year is that of the later circular; the record calls the date not established, and the claim does not say so. The later circular is not named. |
| not_answered 1 | - | no | correct | the evidence already shows this gap | The question itself, given back as open. That is right. |
| not_answered 2 | - | no | undecided | no cited record states a direct replacement | A question, not a statement. The records do answer it: they show none. It does not belong in this field. |

| | Raw output | Final answer |
|---|---|---|
| Content | partly correct | correct |
| Declared requirements | 1 of 2: R1 is given as a fact | 2 of 2 |
| Primary and full acceptance | no | yes |
| Status | - | `not_answered`, accepted; the refusal is appropriate |

- Correct claims shown: 0. Correct claims withheld without need: 5. The reader loses nothing, because the program tells the same facts from the records.
- Incorrect claims shown: 0. Incorrect claims withheld: 1, for a wrong reason (C102). Unresolved: 0.
- Citations: 7 of 7 visible sources are right. Extracts: none. Technical failure: none. Source defects: none in this case.
- One sentence of the answer misleads: "6 generated statements were left out because they did not pass the comparison with the cited text". That is true of one.
- Calling claims 2 to 6 correct is a judgement. They give the year as if it were established, and the records say that it is not.

### New defect: C102, not fixed

A bare year followed by a comma ("in 2010, but") is not read as a date. It is then compared as a plain figure with the cited passages, and a relationship record has no passage, so it always fails. "In 2010." and "in May 2010," are read rightly. The code comes from r6. None of the saved r5 and r6 responses has such a year, so no earlier result changes.

**The fault also hid a weakness.** I rebuilt the answer offline from the same response, with a semicolon after each year:

- Claims 2 to 6 are recognised as already told from the records, as intended.
- Claim 1, the wrong one, is then **shown**, under "Only with these conditions: One of the two circulars is not identified with certainty". The status becomes partial.

So the clean final answer of B09 is partly luck. Repairing C102 alone would make this answer worse: a claim about a record whose circular is not identified would have to be treated as well. Both need a new freeze, and I changed neither.

## 6. The other nine

| Case | r7.1 | What remains open |
|---|---|---|
| N01, N03 | not executed | whether the longer claims bring back the lost figures |
| N02 | not executed | the assumed start date in a real answer |
| N04, N06, N08 | not executed | whether they still pass in full, as in r6 |
| N05 | not executed | whether the false filing duty is stopped |
| N07 | not executed | whether the defect of the source is reported |
| B01 | not executed | useful evidence on housing finance companies without speaking for all NBFCs; speed at 16,384 |

No total is given: neither acceptance, nor required points, nor claims, nor execution time for the eight cases.

## 7. Comparisons for B09

**With the r6 run.** Both final answers are correct. The model behaved differently: r6 gave no claim at all, r7.1 gave six, one of them wrong. r7.1 is better for the reader in three ways: the refusal says what is missing, every fact has a visible source, and the uncertain link is named once instead of twice. These come from the program.

**With the offline replay of r7.** The answer is the same except for one line, the one on the six withheld statements. The replay could not show C102, because the r6 response had no claims.

**Performance.** The same measurements as in r6:

| | r7.1 | r6 |
|---|---:|---:|
| Prompt / output tokens | 2187 / 526 | 2116 / 78 |
| Context, share on CPU/GPU | 4096, 34%/66% CPU/GPU | 4096, 34%/66% CPU/GPU |
| Load, s | 19.4 | 9.2 |
| First token, s | 59.4 | 14.0 |
| Prompt / output, tokens per s | 36.8 / 5.29 | 151.0 / 11.14 |
| Inference, s | 158.8 | 21.0 |
| Complete run, s | 208.8 | 58.4 |
| Free before the load, RAM / commit, MiB | 12127 / 13538 | 16878 / 21062 |
| Lowest free, RAM / commit, MiB | 9445 / 9201 | 14785 / 16417 |
| GPU memory, with the model / after the unload, MiB | 3845 / 1612 | 2309 / 0 |
| GPU busy during the load, % | 58.5 | 3.5 |
| GPU clock while reading the prompt, MHz | 1035.0 | 1686.4 |
| CPU busy / clock while generating, % | 91.8 / 98.3 | 51.6 / 156.9 |
| Hottest zone / GPU, °C | 88 / 81.6 | 91 / 72.9 |
| GPU software slowdown flag | 203.0 of 203 readings | 0 of 53 readings |
| Readings above 2,000 pages/s in the answer (10 stop) | 13 of 159 | 2 of 23 |
| Hard faults of the model per s, reading the prompt | 0.2 | 13.0 |
| Page file use, lowest / highest, % | 1.94 / 1.97 | 1.83 / 1.88 |
| Unload, s | 2.0 | 2.1 |
| Not returned, RAM / commit, MiB (1,024 allowed) | 822 / -50 | 239 / 310 |
| Safety stop | severe paging | none |

- The run took 3.6 times as long as in r6. A longer output explains part of it: at the speed of r6 the inference would have taken about 61.7 s. The rest is the slower machine.
- The GPU held 1,035 MHz and reported a software slowdown in every reading, already before the prompt. There was no hardware slowdown.
- **This is not a speed measurement of r7.1.** Another program was using the same GPU.

## 8. Decision: the remaining nine

The runner refuses N01, because B09 did not pass the check after its run, and the guard refuses everything while its file `STOP` exists. Both are intended.

**Recommended:** approve N01 to N08 and B01, once each, on the unchanged r7.1 freeze, with other heavy programs closed. Keep B09 as it is and do not run it again. This needs:

1. a new authorisation for the nine in which N01 follows no run, and its line in `benchmark_pins_r71.py`;
2. a recorded decision to move the `STOP` file;
3. a look at GPU use and running programs before the first load, by hand.

From reading the code, no frozen file has to change. This has not been rehearsed.

**Alternative:** repair C102 first and freeze again. It touches only a bare year before a comma, and the fault can be told apart in the assessment. It should also not be repaired alone (section 5). I would not wait for it.

I do not recommend changing the paging rule as part of this. If you want it changed, that is a decision of its own.

## 9. Integrity, deviations, blockers

- All protected lists and the freezes of r6 and r7 are unchanged after the run, and so is that of r7.1. Nothing is staged or committed.
- No encoder, reranker or other generator was loaded. No gold data was read. Only the approved request was sent.
- C91 and C92 are not touched.

**Deviations**

- The series ended after one of ten runs.
- The full rehearsal reached only the first run (section 3).
- The assessment form is new, because the r6 form does not know all the stages of r7.1.

**Blockers:** the decision in section 8. Known and open: C91, C92, C102 with the weakness behind it, and the limits of the claim check from r7.

## 10. For the author of the next four cases

`data/benchmark/s8b/r7.1/author-handoff/` holds the updated README, the specification (version 3, with the new treatment of start dates), the case format and one example. The cases P01 to P04 go to `data/benchmark/s8b/independent-cases-r7/`. They should wait until the regression is complete.

## 11. Files

New code and tests: `src/generate/answer_build3.py`, `src/generate/benchmark_runner_r71.py`, `src/generate/benchmark_pins_r71.py`, `tests/test_answer_build3.py`, `tests/test_benchmark_runner_r71.py`.

Changed: `CLAUDE.md`, `data/notes/` (corrections, findings, log, phase5_architecture_plan), `data/benchmark/manifests/README.json`. New list: `manifests/protected-r7.1.json`.

In `data/benchmark/s8b/r7.1/`, besides the 14 records of B09 in `runs/`:

- `architecture-decisions.json`
- `assessments/4B-R71-B09.json`
- `author-handoff/case-format.md`
- `author-handoff/README.md`
- `author-handoff/specification.md`
- `authorisation.json`
- `freeze.json`
- `guard-validation.json`
- `guard.log`
- `make_freeze.py`
- `make_report.py`
- `offline-verification.json`
- `packet-text.md`
- `performance.json`
- `run_guard/guarded.sh`
- `run_guard/offline_guard.py`
- `run_guard/rehearsal-output.txt`
- `run_guard/rehearsal.py`
- `run_guard/rehearse.sh`
- `run_guard/sitecustomize.py`
- `run_guard/used/4B-R71-B09.chat`
- `run_guard/used/4B-R71-B09.load`
- `sequence.log`
- `sequence.sh`
- `source-transition.json`
