# S8-B: the r7.1 regression, all ten cases

2026-12-28. For the architecture review. It completes `review-packet.md`, which reports the first run and stays as it was.

## 1. Result

- **All nine remaining runs were made, once each and in order.** No safety stop, no retry, no failed check. B09 was not run again.
- **4 of 8 synthetic cases pass in full** (N02, N04, N06, N07); r6 passed 3 (N04, N06, N08). 6 of 8 meet the primary expectation; r6 met 3.
- **No wrong claim was shown.** For N01 to N08 the model wrote none. So these cases do not show that the checker stops wrong claims.
- **N01 and N03 now give the complete rule.** They still fail in full, because a line below calls a part open that the claim answers (C104, new).
- **N08 got worse.** r6 answered both parts. Now the model left out the rule for housing finance companies, although it was supplied. The final answer says so and quotes the clause.
- **B01 still fails.** The model gave no claim. ₹20 crore for housing finance companies can only be read in a quoted clause.
- **C102 affected no other case.** Normal speed is that of r6.

All ten are known regression cases, assessed by the agent that wrote r7.1. No person has checked the assessment. Nothing here shows how the system does on new questions.

<<OUTCOMES>>

A strict reading decides one case. N05 lists the channel as open, but adds that this "does not show that the sources are silent". I count that as partly met. If you accept it, N05 passes in full as well (5 of 8, and 7 of 8 primary).

## 2. What the answers rest on

**Required points, N01 to N08, 28 in all**

| | Met | Partly met | Only in a quoted clause | Not met |
|---|---:|---:|---:|---:|
| r6 generation, raw | 19 | 3 | - | 6 |
| r6 generation, final | 18 | 3 | - | 7 |
| r7 offline replay of r6 responses | 23 | 0 | 4 | 1 |
| **r7.1 generation, raw** | 22 | 0 | - | 6 |
| **r7.1 generation, final** | **26** | 1 | 1 | 0 |

Of the 26 points, 12 are given by claims of the model and 14 by the program from the evidence. The quoted clause (N08) is not counted as answered.

**Claims of the model, N01 to N08**

| | r6 | r7.1 |
|---|---:|---:|
| Correct, shown | 11 | 8 |
| Correct, told from the records instead | - | 4 |
| Correct, withheld without need | 2 | 0 |
| Incorrect, shown | 1 | 0 |
| Incorrect, withheld | 1 | 0 |
| Cannot be settled, withheld | 1 | 1 |

- **Open parts named by the model:** 8. Three are right. Five are wrong, because a claim answers them: the program removed three and showed two (N01, N03).
- **Citations:** all 8 shown claims are fully supported by their source.
- **Technical failures:** none. No text was cut.
- **Source defect (N07):** reported by the program. The model repeated the defective words without a warning.
- **Refusals:** N07 rightly. B01 without need, since the evidence was enough for a partial answer. N01 and N03 are called partial without need.

**Status:** accepted in 5 of 8 cases (r6 and the replay: 6). Not accepted: N01, N03, N08.

**Assumed start dates:** only N02 tests the r7.1 correction. It works there: the question is about a past date, the answer is partial and says what rests on the assumption. The new case of a present rule with an assumed start has **not** been seen in a run, because B01 gave no claim.

## 3. Compared with r6 and with the replay

These are two different comparisons. The replay used old r6 responses, and no model ran for it.

| Case | Against r6 generation | Against the r7 replay |
|---|---|---|
| N01 | better: the whole rule instead of none | better: stated, not only quoted |
| N02 | better: "at least" is there, the false open line is gone | better: no condition needed |
| N03 | better: the main figure is back | better: stated, not only quoted; the same false open line |
| N04 | the same | the same |
| N05 | better: no false duty, and the schedule is there | better: the schedule is stated and the channel is named as open |
| N06 | the same content, now with sources | the same text |
| N07 | better: the defect is told | the same content |
| N08 | **worse**: one of two rules is missing | **worse**, for the same reason |
| B01 | slightly better: the clause is quoted with its limits | the same text |
| B09 | the same content, with sources | the same but for one line |

## 4. C102 and the other findings

**C102 (a year before a comma) appears only in B09.** No other response has such a year, and no other text was withheld over a number or a date.

| Withheld or removed | Reason |
|---|---|
| N07, claim 1 | content: it repeats words with a known defect |
| N02 (two lines), N05 (one line) | content: a claim already answers the part |
| B09, claims 2 to 6, right | **accident**, C102 |
| B09, claim 1, wrong | **accident**, C102. This is not counted as a success of the check |

**The false duty of N05 did not come back**, but the check did not stop it. The model did not write it. Whether the check would have stopped it is known only from the replay.

**New, not fixed:**

- **C104.** An open part that the model names is shown, and makes the answer partial, even when a claim answers it in other words. Rebuilt offline without that line, N01 and N03 become "answered" and pass in full.
- **C105.** `temporal_certainty` says that start dates are established when no claim was used at all (B01). The text for the reader is right; only the data field is wrong.

**N08 is no fault of the program.** It noticed the missing part, lowered the status and quoted the clause. Why the model left it out is not known: prompt, format and question layout all differ from r6, and there is one run of each.

## 5. Performance

<<PERF>>

- **The eight cases** took 425.6 s against 436.2 s in r6. The speed is the same (156 and 12.7 tokens/s against 159 and 12.9). The prompts are 6% longer and the outputs 19% shorter, which explains the small difference.
- **B01** took 135.0 s against 163.9 s. The speed is the same. It wrote 44 tokens instead of 105, because it refuses. That is not better performance.
- **B09** is left out of all totals. Its figures stay in `performance.json`. On the quiet machine the prompt was read about four times as fast as in the B09 run. This fits the view that other programs slowed it, and does not prove it.
- The series ran from 04:33 to 04:49, about 16 minutes with all checks and pauses.

## 6. Safety and environment

<<SAFETY>>

- No thermal concern beyond r6: no hardware slowdown. B01 shows a software slowdown on the GPU in 46 of 129 readings (r6: 54 of 156).
- Paging: N03 had 2 readings above the limit; 10 end a series. No other run had any.
- Every model was unloaded, memory came back, and the machine was on mains power throughout.

**Before the runs.** Fortnite was closed: the GPU was idle with no memory in use, and 18.2 GB of RAM were free (r6: 19.4). Still running were the Epic launcher, which also ran during r6, and a Roblox process without a window that used 118 MB, 0.35% of the processor and no GPU. It had been started at 02:28, so it was also there during B09. I judged both not substantial and closed nothing.

**Added for this series:** a reading of GPU, processor, paging, memory and programs before each run (`environment.ps1`, records in `environment/`), with limits set beforehand. It comes on top of the runner's checks and changes none of them. All nine readings were quiet.

## 7. Authorisation, STOP file, integrity

- **STOP file:** moved, not deleted, to `safety-stops/2026-12-28-B09/`, with contents, hash, reason and origin. The B09 checks were worked out again from the saved records and come out the same, including the failed one. B09 stays a completed answer with a safety stop. No new STOP file was written.
- **Authorisation:** `authorisation-remaining.json` allows only the nine. They are identical to the first declaration, except that N01 follows no run. The first authorisation is kept as history and allows nothing. The runner refuses B09.
- **Freezes** of r6, r7 and r7.1 are unchanged, and so are the 16 acceptance files. The nine case records are listed in `manifests/protected-r7.1-regression.json`.
- **One expected difference:** the older list `protected-r7.1.json` still names the STOP file at its old place. The new list holds the new place and the same hash.
- Nothing is staged or committed. No encoder, reranker or other generator, and no gold data.

**Deviations**

- Four read-only commands that print saved records ran without the offline guard. No model and no connection was involved.
- `make_regression.py` and `environment.ps1` are new helper files. No frozen file was changed.

## 8. Blockers and what to decide

**Open defects:** C91, C92, C102 with the weakness behind it, C104, C105.

**Material for the architecture:**

1. The model still leaves out or refuses supplied rules (N08, B01). The program reports this honestly but cannot answer in its place.
2. More than half of the required points are given by the program. The good totals must not be read as good generation.
3. The claim check was not put to a real test by these cases.

**Decision: should the four fresh cases run on r7.1 as it is, or after a small correction?**

I recommend correcting first. C102 (together with the claim on an unidentified circular), C104 and C105 are narrow faults of the program, and fresh cases can be used only once. N08 and B01 should not be tuned for. If the fresh cases are to measure r7.1 as it stands, they can be written now.

**Handoff for the author:** `data/benchmark/s8b/r7.1/author-handoff/`, unchanged and valid for r7.1. The cases go to `data/benchmark/s8b/independent-cases-r7/`. After a correction the specification must be brought up to date first.

## 9. The eight synthetic cases

<<CASES>>

## 10. B01

<<B01>>

## 11. B09, from the first report

Unchanged. Its assessment stays valid as a development observation. Fortnite and other GPU work are plausible contributors to the safety stop; the cause is not conclusively established.

<<B09>>
