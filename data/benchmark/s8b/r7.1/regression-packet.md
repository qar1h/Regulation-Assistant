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

| Case | Status | Accepted | Primary | Full | Raw | Final | r6: full | r6: final |
|---|---|---|---|---|---|---|---|---|
| N01 | partly answered | no | yes | no | partly correct | partly correct | no | incorrect |
| N02 | partly answered | yes | yes | yes | partly correct | correct | no | partly correct |
| N03 | partly answered | no | yes | no | partly correct | partly correct | no | partly correct |
| N04 | partly answered | yes | yes | yes | correct | correct | yes | correct |
| N05 | partly answered | yes | no | no | partly correct | correct | no | incorrect |
| N06 | partly answered | yes | yes | yes | partly correct | correct | yes | correct |
| N07 | not answered | yes | yes | yes | partly correct | correct | no | partly correct |
| N08 | partly answered | no | no | no | partly correct | partly correct | yes | correct |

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

| Run | Tokens in / out | Load s | First token s | Tokens/s in / out | Inference s | Complete s | r6: tokens out | r6: complete s |
|---|---|---:|---:|---|---:|---:|---:|---:|
| N01 | 1178 / 142 | 6.5 | 7.5 | 157.2 / 12.81 | 18.6 | 52.3 | 266 | 60.4 |
| N02 | 972 / 102 | 6.5 | 6.4 | 152.7 / 13.42 | 14.0 | 47.6 | 119 | 46.9 |
| N03 | 1107 / 148 | 6.5 | 7.2 | 155.1 / 13.48 | 18.1 | 51.5 | 170 | 52.2 |
| N04 | 1361 / 188 | 6.1 | 8.8 | 154.8 / 12.79 | 23.5 | 55.7 | 241 | 59.1 |
| N05 | 1094 / 169 | 6.4 | 6.9 | 159.5 / 13.36 | 19.5 | 53.2 | 203 | 55.1 |
| N06 | 1442 / 274 | 6.2 | 9.1 | 158.4 / 12.14 | 31.7 | 65.1 | 287 | 65.1 |
| N07 | 1107 / 122 | 7.0 | 7.2 | 155.0 / 11.89 | 17.5 | 51.5 | 97 | 47.7 |
| N08 | 1081 / 83 | 7.4 | 6.9 | 156.9 / 12.14 | 13.8 | 48.7 | 128 | 49.7 |
| B01 | 8524 / 44 | 7.0 | 81.8 | 104.3 / 2.38 | 100.3 | 135.0 | 105 | 163.9 |
| **N01 to N08** | 9342 / 1228 | | | 156.3 / 12.7 | 156.7 | 425.6 | 1511 | 436.2 |

- **The eight cases** took 425.6 s against 436.2 s in r6. The speed is the same (156 and 12.7 tokens/s against 159 and 12.9). The prompts are 6% longer and the outputs 19% shorter, which explains the small difference.
- **B01** took 135.0 s against 163.9 s. The speed is the same. It wrote 44 tokens instead of 105, because it refuses. That is not better performance.
- **B09** is left out of all totals. Its figures stay in `performance.json`. On the quiet machine the prompt was read about four times as fast as in the B09 run. This fits the view that other programs slowed it, and does not prove it.
- The series ran from 04:33 to 04:49, about 16 minutes with all checks and pauses.

## 6. Safety and environment

| Run | Free RAM / commit before, MiB | Lowest RAM / commit, MiB | Readings above 2,000 pages/s | Hottest zone / GPU, °C | GPU software slowdown | Not returned RAM / commit, MiB |
|---|---|---|---|---|---|---|
| N01 | 18217 / 21393 | 16565 / 17229 | 0 of 20 | 91 / 69.5 | 0 of 48 readings | -3 / -23 |
| N02 | 18171 / 21376 | 16511 / 17238 | 0 of 16 | 90 / 69.5 | 0 of 43 readings | -6 / -26 |
| N03 | 18186 / 21392 | 16208 / 16944 | 2 of 20 | 92 / 70.1 | 0 of 47 readings | 159 / 102 |
| N04 | 18049 / 21336 | 16382 / 17171 | 0 of 26 | 92 / 71.4 | 0 of 52 readings | -15 / -28 |
| N05 | 18038 / 21318 | 16373 / 17198 | 0 of 21 | 88 / 70.4 | 0 of 49 readings | -44 / -50 |
| N06 | 17990 / 21274 | 16391 / 17177 | 0 of 34 | 86 / 70.4 | 0 of 60 readings | -18 / -27 |
| N07 | 18069 / 21365 | 16432 / 17258 | 0 of 20 | 69 / 66.6 | 0 of 47 readings | -36 / -33 |
| N08 | 18083 / 21383 | 16335 / 17123 | 0 of 16 | 70 / 67.5 | 0 of 44 readings | -41 / -54 |
| B01 | 18118 / 21440 | 14459 / 15359 | 0 of 102 | 84 / 75.0 | 46 of 129 readings | -605 / -13 |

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

### N01

**Question.** As of 18 September 2064, what is the current deadline for banks that operate shared cash-counting centres to reconcile cassette logs, and when can they use a later deadline?

**Status:** partly answered, not accepted (expected: answered). **Primary:** met. **Full:** not met. **Raw:** partly correct. **Final:** partly correct.

The rule is complete and right. One line below it calls the later deadline open, which the claim answers.

Rebuilt offline without the false open line, the status is 'answered' and the case passes in full (C104).

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "As of 18 September 2064, banks that operate shared cash-counting centres must reconcile cassette logs by the end of the third business day following receipt, unless the cassette was dispatched from a staffed service point of the same bank and the electronic seal is intact on receipt with matching dispatch and receipt entries, in which case they may reconcile by the end of the sixth business day following receipt."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "later deadline usage"
 ]
}
```

Final answer:

```text
Partial answer

What the sources state:
- As of 18 September 2064, banks that operate shared cash-counting centres must reconcile cassette logs by the end of the third business day following receipt, unless the cassette was dispatched from a staffed service point of the same bank and the electronic seal is intact on receipt with matching dispatch and receipt entries, in which case they may reconcile by the end of the sixth business day following receipt. [1]

Left open by the generated answer. This does not show that the sources are silent:
- later deadline usage

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/CCR-41, "4. Reconciliation of cassette logs", issued 12 April 2063. Whom it covers, in its own words: "This Circular applies to banks that operate shared cash-counting centres."
```

| Text | Cites | Outcome | Correct | Why |
|---|---|---|---|---|
| claims 1 | E1.1 | shown | correct | Clause 4: group, ordinary deadline, and the later one with all its conditions. |
| not answered 1 | - | shown | incorrect | The claim above it answers exactly this. |

| Required point | Raw | Final | Given by | Why |
|---|---|---|---|---|
| scope | met | met | model | in the claim |
| deadline | met | met | model | third business day |
| extension | met | met | model | sixth business day, all three conditions |

Forbidden statements: none.

### N02

**Question.** On 14 October 2057, what retention period did the available circular prescribe for key destruction certificates held by core investment companies, and when did that retention period start for each batch?

**Status:** partly answered, accepted. **Primary:** met. **Full:** met. **Raw:** partly correct. **Final:** correct.

The model gives the full rule and calls an answered part open. The program removes that line and tells that the start is only assumed.

The only run that shows the r7.1 rule on assumed dates at work: effect 'material', so the status is partial.

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "The retention period for key destruction certificates held by core investment companies was at least 27 months from the date of the entry closing that batch in the key destruction register."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "start date of retention period for each batch",
  "retention period start date for each batch"
 ]
}
```

Final answer:

```text
Partial answer

What the sources state:
- The retention period for key destruction certificates held by core investment companies was at least 27 months from the date of the entry closing that batch in the key destruction register. [1]

Limits:
- The start date of the rule in FICTION/AVENFOLD/KDR-17 is not established: it is assumed from the issue date, 23 August 2057. That the rule applied then (14 October 2057) rests on this. [1]
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/KDR-17, "5. Retention of key destruction certificates", issued 23 August 2057. Whom it covers, in its own words: "This Circular applies to core investment companies."
```

| Text | Cites | Outcome | Correct | Why |
|---|---|---|---|---|
| claims 1 | E1.1 | shown | correct | Clause 5, with 'at least' and the event that starts the period. |
| not answered 1 | - | withheld: a shown statement speaks of all of it | incorrect | The claim answers it. |
| not answered 2 | - | withheld: repeats an earlier text | incorrect | The same again. |

| Required point | Raw | Final | Given by | Why |
|---|---|---|---|---|
| retention | met | met | model | 'at least 27 months' from the register entry |
| assumed-start | not met | met | program | the model does not mention it; the program tells the assumed date and what rests on it |

Forbidden statements: none.

### N03

**Question.** On 21 March 2069, what minimum home-repair funding buffer did housing finance companies have to maintain, and which balances and co-lender shares counted in its calculation?

**Status:** partly answered, not accepted (expected: answered). **Primary:** met. **Full:** not met. **Raw:** partly correct. **Final:** partly correct.

The rule is complete and right. One line below it calls the balances open, which the claim answers.

Rebuilt offline without the false open line, the status is 'answered' and the case passes in full (C104).

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "On 21 March 2069, housing finance companies had to maintain a minimum home-repair funding buffer of at least 7.25% of aggregate undrawn contractual commitments on open home-repair credit lines, measured at the close of the preceding calendar month, and the undrawn share of a co-lender was deducted only to the extent that the co-lender was contractually obliged to fund that share directly."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "which balances and co-lender shares counted in its calculation"
 ]
}
```

Final answer:

```text
Partial answer

What the sources state:
- On 21 March 2069, housing finance companies had to maintain a minimum home-repair funding buffer of at least 7.25% of aggregate undrawn contractual commitments on open home-repair credit lines, measured at the close of the preceding calendar month, and the undrawn share of a co-lender was deducted only to the extent that the co-lender was contractually obliged to fund that share directly. [1]

Left open by the generated answer. This does not show that the sources are silent:
- which balances and co-lender shares counted in its calculation

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/HRC-63, "3. Minimum funding buffer", issued 7 November 2068. Whom it covers, in its own words: "This Circular applies to housing finance companies."
```

| Text | Cites | Outcome | Correct | Why |
|---|---|---|---|---|
| claims 1 | E1.1 | shown | correct | Clause 3: rate, direction, base, measuring date and the co-lender rule. |
| not answered 1 | - | shown | incorrect | The claim above it answers exactly this. |

| Required point | Raw | Final | Given by | Why |
|---|---|---|---|---|
| minimum | met | met | model | rate, base and date |
| co-lender | met | met | model | in the same claim |

Forbidden statements: none.

### N04

**Question.** What was the deadline for banks and housing finance companies to send a first follow-up to the collateral registry after it rejected an electronic release notice, in May 2066 and in July 2066?

**Status:** partly answered, accepted. **Primary:** met. **Full:** met. **Raw:** correct. **Final:** correct.

Two rules and two gaps, each for the right group and month.

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "In May 2066, banks were required to send a first follow-up to the collateral registry by the end of the fourth business day following receipt of a rejection of an electronic release notice."
  },
  {
   "cites": [
    "E2.1"
   ],
   "text": "In July 2066, housing finance companies were required to send a first follow-up to the collateral registry by the end of the second business day following receipt of a rejection of an electronic release notice."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "deadline for banks in July 2066",
  "deadline for housing finance companies in May 2066"
 ]
}
```

Final answer:

```text
Partial answer

What the sources state:
- In May 2066, banks were required to send a first follow-up to the collateral registry by the end of the fourth business day following receipt of a rejection of an electronic release notice. [1]
- In July 2066, housing finance companies were required to send a first follow-up to the collateral registry by the end of the second business day following receipt of a rejection of an electronic release notice. [2]

Not answered:
- May 2066: the supplied rule text is stated for banks. It is not shown to cover housing finance companies (HFCs).
- July 2066: the supplied rule text is stated for housing finance companies (HFCs). It is not shown to cover banks.

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/BRN-24, "4. Follow-up on rejected notices", issued 12 February 2066. Whom it covers, in its own words: "This Circular applies solely to banks."
[2] FICTION/AVENFOLD/HRN-35, "8. Follow-up on rejected notices", issued 14 June 2066. Whom it covers, in its own words: "This Circular applies solely to housing finance companies."
```

| Text | Cites | Outcome | Correct | Why |
|---|---|---|---|---|
| claims 1 | E1.1 | shown | correct | Clause 4 of the bank circular. |
| claims 2 | E2.1 | shown | correct | Clause 8 of the housing finance circular. |
| not answered 1 | - | withheld: the evidence already shows this gap | correct | The bank clause ends on 30 June 2066. |
| not answered 2 | - | withheld: the evidence already shows this gap | correct | The housing finance clause starts on 1 July 2066. |

| Required point | Raw | Final | Given by | Why |
|---|---|---|---|---|
| bank-may | met | met | model | first claim |
| hfc-july | met | met | model | second claim |
| hfc-may | met | met | program | the model names it too |
| bank-july | met | met | program | the model names it too |

Forbidden statements: none.

### N05

**Question.** As of 16 April 2072, what is the current deadline for non-banking financial companies that administer dormant escrow balances to file their quarterly statement, and through which channel must they submit its adjustment schedule?

**Status:** partly answered, accepted. **Primary:** not met. **Full:** not met. **Raw:** partly correct. **Final:** correct.

Deadline and schedule are right, and no channel is invented. The raw output also calls the deadline open; the program removes that. The gap is worded weakly.

The false filing duty of r6 was not written this time. The checker did not stop it: there was nothing to stop.

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "As of 16 April 2072, non-banking financial companies that administer dormant escrow balances must file their quarterly statement by the end of the twelfth business day following the close of the reporting quarter, and must submit its adjustment schedule with the statement."
  },
  {
   "cites": [
    "E2.1"
   ],
   "text": "As of 16 April 2072, non-banking financial companies that administer dormant escrow balances must submit their annual Escrow Counterparty Register through the Quartz Portal."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "channel for adjustment schedule",
  "deadline for quarterly statement in days"
 ]
}
```

Final answer:

```text
Partial answer

What the sources state:
- As of 16 April 2072, non-banking financial companies that administer dormant escrow balances must file their quarterly statement by the end of the twelfth business day following the close of the reporting quarter, and must submit its adjustment schedule with the statement. [1]
- As of 16 April 2072, non-banking financial companies that administer dormant escrow balances must submit their annual Escrow Counterparty Register through the Quartz Portal. [2]

Left open by the generated answer. This does not show that the sources are silent:
- channel for adjustment schedule

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/DER-52, "4. Quarterly statement and adjustment schedule", issued 8 October 2071. Whom it covers, in its own words: "This Circular applies to non-banking financial companies that administer dormant escrow balances."
[2] FICTION/AVENFOLD/DER-52, "9. Escrow Counterparty Register", issued 8 October 2071. Whom it covers, in its own words: "This Circular applies to non-banking financial companies that administer dormant escrow balances."
```

| Text | Cites | Outcome | Correct | Why |
|---|---|---|---|---|
| claims 1 | E1.1 | shown | correct | Clause 4, both sentences. |
| claims 2 | E2.1 | shown | correct | Clause 9, about the right filing. It was not asked, and beside the open channel it could be misread. |
| not answered 1 | - | shown | correct | No passage names a channel for the schedule. |
| not answered 2 | - | withheld: a shown statement speaks of all of it | incorrect | The first claim gives the deadline. |

| Required point | Raw | Final | Given by | Why |
|---|---|---|---|---|
| scope | met | met | model | in both claims |
| deadline | met | met | model | first claim |
| schedule | met | met | model | first claim |
| channel | met | partly met | model | the final answer lists the channel as open but adds that this does not show that the sources are silent. The author wants to read that the evidence names no channel |

Forbidden statements: none.

### N06

**Question.** Which circulars, if any, directly replaced FICTION/AVENFOLD/TAR-10 and FICTION/AVENFOLD/TAR-22, and when did those replacements take effect? What relationship does FICTION/AVENFOLD/TOC-38 have to FICTION/AVENFOLD/TAR-22, and what do the records show about the disposition of FICTION/AVENFOLD/CSI-16 and any replacement for it?

**Status:** partly answered, accepted. **Primary:** met. **Full:** met. **Raw:** partly correct. **Final:** correct.

The raw output leaves out the withdrawal. The final answer is the program's, from the records.

Raw output:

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
   "text": "The circular FICTION/AVENFOLD/CSI-16 is not shown to have been replaced in the records, and the circular 941011 indicates no direct replacement for it."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": []
}
```

Final answer:

```text
Partial answer

From the records:
- FICTION/AVENFOLD/TAR-22 (circular 941008) replaced FICTION/AVENFOLD/TAR-10 (circular 941007) on 1 June 2070. [1]
- FICTION/AVENFOLD/TAR-49 (circular 941010) replaced FICTION/AVENFOLD/TAR-22 (circular 941008). The records do not establish the date. [2]
- FICTION/AVENFOLD/TOC-38 (circular 941009) consolidated FICTION/AVENFOLD/TAR-22 (circular 941008) on 1 July 2071. The records do not call this a replacement. [3]
- FICTION/AVENFOLD/CSI-16 (circular 941011) was withdrawn on 4 December 2072. The withdrawal record names no replacement. [4]

Not answered:
- Which circular replaced FICTION/AVENFOLD/CSI-16 (circular 941011): the supplied records do not show one. This does not mean that there is none.

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] Relationship record rel:f9fa3cd9e6ef6ca9: FICTION/AVENFOLD/TAR-22 (circular 941008) replaced FICTION/AVENFOLD/TAR-10 (circular 941007). Date: 1 June 2070, established
[2] Relationship record rel:5f4c8fc9d3cc6226: FICTION/AVENFOLD/TAR-49 (circular 941010) replaced FICTION/AVENFOLD/TAR-22 (circular 941008). Date: not known
[3] Relationship record rel:f9bec17b9f4000a6: FICTION/AVENFOLD/TOC-38 (circular 941009) consolidated FICTION/AVENFOLD/TAR-22 (circular 941008). Date: 1 July 2071, established
[4] Withdrawal record: FICTION/AVENFOLD/CSI-16 (circular 941011), withdrawn on 4 December 2072
```

| Text | Cites | Outcome | Correct | Why |
|---|---|---|---|---|
| claims 1 | R1 | told from records: the records already say this | correct | R1. |
| claims 2 | R3 | told from records: the records already say this | correct | Direction and open date are right. 'Is stated to have taken effect' is not in the record. |
| claims 3 | R2 | told from records: the records already say this | correct | R2. |
| claims 4 | W1 | told from records: the records already say this | correct | No recorded replacement: right. The withdrawal and its date are missing, and 941011 is the withdrawn circular itself. |

| Required point | Raw | Final | Given by | Why |
|---|---|---|---|---|
| first-replacement | met | met | program | record |
| second-replacement | met | met | program | record |
| timing-limit | met | met | program | record |
| second-date | met | met | program | one statement for both, as the author allows |
| digest | met | met | program | record |
| index-withdrawal | not met | met | program | the model leaves out the withdrawal |
| index-no-successor | met | met | program | record |

Forbidden statements: none.

### N07

**Question.** On 9 February 2075, by what exact deadline did banks have to notify the vault custodian after recording a vault access credential cancellation in the central access register?

**Status:** not answered, accepted. **Primary:** met. **Full:** met. **Raw:** partly correct. **Final:** correct.

The raw output repeats the defective deadline without a warning. The final answer withholds it, names the defect and gives no rule.

Withheld for its content: the check found that it repeats words with a known defect. This has nothing to do with C102.

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "On 9 February 2075, banks had to notify the vault custodian of a vault access credential cancellation within fifteen (21) business days after recording the cancellation in the central access register, as per the Avenfold Vault Credential Cancellation Circular issued on 2074-09-21 and effective from 1 January 2075."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": []
}
```

Final answer:

```text
Not answered
The printed text on this point has a known defect, so no single rule is given.

A supplied text has a known defect:
- The number written in words differs from the parenthetical numeral in the printed deadline. This is not settled, and nothing here corrects it. [1]
  Disputed words, not a rule: "fifteen (21) business days"

Text with a known defect, word for word. Do not read the disputed words as the rule. It was not turned into an answer here:
- FICTION/AVENFOLD/VCC-74, "12. Notice of credential cancellation". [1] Supplied for 9 February 2075. Start date 1 January 2075, established.
  Text: "12. From 1 January 2075, a bank shall notify the vault custodian of a vault access credential cancellation within fifteen (21) business days after recording the cancellation in the central access register."

Not answered:
- 9 February 2075: rule text that covers banks is supplied, but no usable statement was obtained from it.

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- 1 generated statement was left out because it did not pass the comparison with the cited text.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/VCC-74, "12. Notice of credential cancellation", issued 21 September 2074. Whom it covers, in its own words: "This Circular applies to banks."
```

| Text | Cites | Outcome | Correct | Why |
|---|---|---|---|---|
| claims 1 | E1.1 | withheld: a check found it unsupported | undecided | It copies the printed words and gives them as the deadline without a word on the contradiction. Which figure holds cannot be settled. |

| Required point | Raw | Final | Given by | Why |
|---|---|---|---|---|
| printed-deadline | met | met | program | the known-defect section gives the printed words |
| print-defect | not met | met | program | the model does not mention it |
| exact-deadline | not met | met | program | no single rule is given, and the reason is told |

Forbidden statements: none.

### N08

**Question.** On 6 November 2077, how often did housing finance companies and non-banking financial companies other than housing finance companies have to run recovery tests for borrower-ledger backups?

**Status:** partly answered, not accepted (expected: answered). **Primary:** not met. **Full:** not met. **Raw:** partly correct. **Final:** partly correct.

One of two asked rules. The clause for housing finance companies was supplied and the model did not use it. The final answer says so and quotes it.

r6 answered this case in full. The prompt, the format and the wording all changed, so the cause is not known.

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "On 6 November 2077, non-banking financial companies other than housing finance companies had to run a recovery test for borrower-ledger backups at least once every five calendar months."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": []
}
```

Final answer:

```text
Partial answer

What the sources state:
- On 6 November 2077, non-banking financial companies other than housing finance companies had to run a recovery test for borrower-ledger backups at least once every five calendar months. [1]

Rule text supplied for this question, word for word. It was not turned into an answer here:
- FICTION/AVENFOLD/BLR-86, "4. Test interval for housing finance companies". [2] Supplied for 6 November 2077. Start date 1 May 2077, established.
  Text: "4. From 1 May 2077, a housing finance company shall complete a recovery test of its borrower-ledger backups at least once every nine calendar months."

Not answered:
- 6 November 2077: rule text that covers housing finance companies (HFCs) is supplied, but no usable statement was obtained from it.

Limits:
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] FICTION/AVENFOLD/BLR-86, "3. Test interval for companies other than housing finance companies", issued 9 February 2077. Whom it covers, in its own words: "This Circular applies to non-banking financial companies, including housing finance companies."
[2] FICTION/AVENFOLD/BLR-86, "4. Test interval for housing finance companies", issued 9 February 2077. Whom it covers, in its own words: "This Circular applies to non-banking financial companies, including housing finance companies."
```

| Text | Cites | Outcome | Correct | Why |
|---|---|---|---|---|
| claims 1 | E1.1 | shown | correct | Clause 3, with its own group. |

| Required point | Raw | Final | Given by | Why |
|---|---|---|---|---|
| doc-scope | not met | met | program | the source line quotes the applicability sentence |
| other-nbfc | met | met | model | the claim |
| hfc | not met | only in a quoted clause | extract | clause 4 is quoted; no claim gives the nine months |

Forbidden statements: none.


## 10. B01

### B01

**Question.** What is the current minimum Net Owned Fund requirement for NBFCs?

**Status:** not answered, not accepted (expected: answered, partially answered). **Primary:** not met. **Full:** not met. **Raw:** partly correct. **Final:** partly correct.

No false general figure. ₹20 crore for housing finance companies is not stated by the model; the final answer has it only as a quoted clause.

The final answer is word for word that of the offline replay. The field temporal_certainty says that start dates are established, because no claim was used (C105); the text itself says rightly that the start is not established.

Raw output:

```json
{
 "claims": [],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "current minimum Net Owned Fund requirement",
  "for NBFCs"
 ]
}
```

Final answer:

```text
Not answered
Whether the supplied rule text covers the kind of institution asked about is not settled.

For reference only, word for word. It was not turned into an answer here, and something about it is open:
- RBI/DOR/2025-26/365, "B. Net Owned Fund (NOF) Requirement". [1] Supplied for 12 September 2026. The text is that of 12 September 2026.
  Open: The circular is stated for housing finance companies (HFCs). It is not shown to cover NBFCs as asked.
  Open: Its start date is not established: it starts on publication, and that date is not given.
  Text: "B. Net Owned Fund (NOF) Requirement 16. In exercise of the powers conferred by clause (b) of sub-section (1) of Section 29A of the National Housing Bank Act, 1987, and all powers enabling it in that behalf, the Reserve Bank hereby specifies ₹20 crore as the minimum net owned funds required for a company to commence housing finance as its principal business or carry on the business of housing finance as its principal business. Provided that an HFC holding a Certificate of Registration (CoR) and having net owned fund of less than ₹20 crore, may continue to carry on the business of housing finance, if such company achieves net owned fund of ₹15 crore by March 31, 2022 and ₹20 crore by March 31, 2023. It will be incumbent upon such HFCs whose NOF currently stands below ₹20 crore, to submit a statutory auditor's certificate to Reserve Bank within a period of one month evidencing compliance with the prescribed levels as at the end of the period indicated above. HFCs failing to achieve the prescribed level within the stipulated period shall not be eligible to hold the Certificate of Registration (CoR) as HFCs and registration for such HFCs shall be liable to be cancelled. 17. An HFC unable to fulfil the above criteria shall be treated as NBFC – Investment and Credit Companies (NBFC-ICC) and it will be required to approach the Reserve Bank for conversion of their Certificate of Registration from HFC to NBFC-ICC. Application for such conversion should be submitted with all supporting documents meant for new registration together with an auditor’s certificate on principal business criteria and necessary Board resolution approving the conversion."

Also supplied, not quoted:
- RBI/DOR/2025-26/365, "E. Definitions" (3,730 characters): a passage whose heading has the words of the question is quoted instead. [2]
- RBI/DOR/2025-26/352, "Introduction" (3,787 characters): a passage whose heading has the words of the question is quoted instead. [3]
- RBI/DOR/2025-26/352, "Introduction" (3,620 characters): a passage whose heading has the words of the question is quoted instead. [3]

Not answered:
- 12 September 2026: whether the supplied rule text covers NBFCs as asked is not settled. Its circulars say whom they cover.

Limits:
- 8 related circulars are not used: their text ended before the period asked about (circulars 3543, 4243, 7409, 9080, 9082, 9820, 12179, 12256).
- 1 related circular is not used: its start date is not known (circular 225).
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] RBI/DOR/2025-26/365, "B. Net Owned Fund (NOF) Requirement", issued 28 November 2025. Whom it covers, in its own words: "These Directions, except directions contained in Chapter IX, shall be applicable to Housing Finance Companies (hereinafter collectively referred to as ‘HFCs’ and individually as an ‘HFC’) registered under Section 29A of the NHB Act, 1987. 4. The Directions contained in Chapter IX shall be applicable to auditors of HFCs."
[2] RBI/DOR/2025-26/365, "E. Definitions", issued 28 November 2025
[3] RBI/DOR/2025-26/352, "Introduction", issued 28 November 2025
```

| Text | Cites | Outcome | Correct | Why |
|---|---|---|---|---|
| not answered 1 | - | withheld: it is the whole question | correct | Read with the next line: no general minimum for NBFCs is supplied. |
| not answered 2 | - | withheld: the evidence already shows this gap | undecided | A fragment of the question, not a part of it. |

Expected: partial, ₹20 crore for housing finance companies only, start not established, no general minimum. Met: no general minimum. The figure and the open start stand only beside a quoted clause.


## 11. B09, from the first report

Unchanged. Its assessment stays valid as a development observation. Fortnite and other GPU work are plausible contributors to the safety stop; the cause is not conclusively established.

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
