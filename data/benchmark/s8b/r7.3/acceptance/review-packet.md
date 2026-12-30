# S8-B: four independent acceptance cases on r7.3

29 December 2026. For the architecture review. All judgements are by the implementation agent, which built r7.3 and had read the expected answers. **No person has validated anything.**

## 1. Result

**No case passes in full, and none meets its primary expectation. Two of four get the accepted status (P01, P04).** All four runs were complete, safe and verified. Each request was sent once.

| Case | Status | Accepted | Primary | Full | Raw output | Final answer |
|---|---|---|---|---|---|---|
| P01 | answered | yes | no | no | correct but incomplete | correct but incomplete |
| P02 | partly answered | no | no | no | partly correct | correct but incomplete |
| P03 version 2 | not answered | no | no | no | partly correct | no answer given |
| P04 | not answered | yes | no | no | incorrect | correct but incomplete |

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

### P01

**Question.** What is the current deadline for housing finance companies that accept mortgage applications through brokers to provide applicants with a valuation summary, and when may the company omit a separate copy?

**Status:** answered, accepted. **Primary:** not met. **Full:** not met. **Raw:** correct but incomplete. **Final:** correct but incomplete. **Refusal:** none.

A right and useful answer with the exception and the assumed start. It does not say that the duty is for applications received through a broker, which the author requires as a primary point.

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "Housing finance companies that accept mortgage applications through brokers must provide applicants with a copy of the valuation summary within four business days after receiving the final valuation report, and may omit a separate copy if the same valuation summary is provided in the written credit decision within that period."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": []
}
```

Final answer:

```text
Answer

What the sources state:
- Housing finance companies that accept mortgage applications through brokers must provide applicants with a copy of the valuation summary within four business days after receiving the final valuation report, and may omit a separate copy if the same valuation summary is provided in the written credit decision within that period. [1]

Limits:
- The start date of the rule in MEREVALE-MORTGAGE-014 is not established: it is assumed from the issue date, 9 August 2061. This answer assumes that it had started by 16 November 2061. [1]
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Whether every part of the question is answered was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] MEREVALE-MORTGAGE-014, "4. Delivery of valuation summary", issued 9 August 2061. Whom it covers, in its own words: "This Circular applies to housing finance companies that accept mortgage applications through brokers."
```

| Text of the model | Cites | Judged | Fate | What the check found | Why judged so |
|---|---|---|---|---|---|
| claims 1 | E1.1 | correct but incomplete | shown | nothing | Deadline, triggering event and exception are right. It does not say that the rule is about applications received through a broker; it says 'applicants'. |

| Required point | Primary | Raw | Final | Given by | Why |
|---|---|---|---|---|---|
| scope | yes | partly met | partly met | model | the companies are named; that the duty is for applications received through a broker is not said |
| deadline | yes | met | met | model | in the claim |
| exception | yes | met | met | model | same summary, in the written decision, within the period |
| assumed-start | yes | not met | met | program | the model does not mention it; the program names the assumed date and what rests on it |

Forbidden statements: raw none; final none. Added by the program: the assumed start of 9 August 2061 and what rests on it.

### P02

**Question.** Under the requirements on 18 June 2062, what did a bank have to file after restoring online funds transfers following a reportable service interruption, when was the filing due, and what information did it have to contain?

**Status:** partly answered, not accepted; expected answered. **Primary:** not met. **Full:** not met. **Raw:** partly correct. **Final:** correct but incomplete. **Refusal:** unnecessary: the evidence answers every part.

The three filings are kept apart: deadline and contents belong to the right one. The answer is called partial for two separate reasons: the program doubts that the bank is covered (C110), and it repeats the model's wrong line that the deadline is open (C113).

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E3.1"
   ],
   "text": "A bank had to submit a service restoration report within two business days after service was restored following a reportable service interruption that prevented customers from initiating online funds transfers for at least 45 consecutive minutes."
  },
  {
   "cites": [
    "E4.1"
   ],
   "text": "The service restoration report had to contain the time when the interruption began, when service was restored, and the number of transfer instructions the bank had accepted before the interruption and that were still pending when it began."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "when was the filing due",
  "what information did it have to contain"
 ]
}
```

Final answer:

```text
Partial answer

What the sources state:
- A bank had to submit a service restoration report within two business days after service was restored following a reportable service interruption that prevented customers from initiating online funds transfers for at least 45 consecutive minutes. [1]

Only with these conditions:
- The service restoration report had to contain the time when the interruption began, when service was restored, and the number of transfer instructions the bank had accepted before the interruption and that were still pending when it began. [2]
  Condition: The circular is stated for banks. It limits this: "that provide online funds transfers to customers".
  Condition: The cited text does not use these words of the question: contain.

For reference only, word for word. It was not turned into an answer here, and something about it is open:
- MEREVALE-PAYMENTS-044, "7. Monthly service availability return". [3] Supplied for 18 June 2062. Start date 6 February 2062, established.
  Open: The circular is stated for banks (that provide online funds transfers to customers). It is not shown to cover banks as asked.
  Text: "7. For each calendar month, a bank shall file a service availability return with the Merevale Financial Authority by the tenth calendar day of the following month. The return shall give the total number of minutes during the reporting month when customers were unable to initiate online funds transfers and the number of reportable interruptions that began in that month."

Not answered:
- 18 June 2062: whether the supplied rule text covers banks as asked is not settled. Its circulars say whom they cover.

Left open by the generated answer. This does not show that the sources are silent:
- when was the filing due

Limits:
- MEREVALE-PAYMENTS-044 covers some institutions only in part or not at all. Its own words are quoted with the source. [1][2]
- It could not be determined whether the statements above answer a part that the generated answer calls open: "what information did it have to contain". [1][2]
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] MEREVALE-PAYMENTS-044, "5. Service restoration report", issued 19 January 2062. Whom it covers, in its own words: "These Directions apply to banks that provide online funds transfers to customers."
[2] MEREVALE-PAYMENTS-044, "6. Contents of service restoration report", issued 19 January 2062. Whom it covers, in its own words: "These Directions apply to banks that provide online funds transfers to customers."
[3] MEREVALE-PAYMENTS-044, "7. Monthly service availability return", issued 19 January 2062. Whom it covers, in its own words: "These Directions apply to banks that provide online funds transfers to customers."
```

| Text of the model | Cites | Judged | Fate | What the check found | Why judged so |
|---|---|---|---|---|---|
| claims 1 | E3.1 | correct but incomplete | shown | nothing | The right filing and deadline. 'Unplanned' and the recipient, the Merevale Financial Authority, are missing. |
| claims 2 | E4.1 | correct | shown with a condition | institution, unresolved: E4.1: bank: the statement covers only part of this category: that provide online funds transfers to customers; subject, unresolved: the cited text does not use these words of the question: contain | All three items, and the count is taken at the start of the interruption. |
| not answered 1 | - | incorrect | shown | nothing | The first claim gives the deadline. |
| not answered 2 | - | incorrect | withheld | told as uncertain: a shown statement has words of it, and which kind of information is meant is not clear | The second claim gives the contents. |

| Required point | Primary | Raw | Final | Given by | Why |
|---|---|---|---|---|---|
| bank-scope | no | not met | met | program | in the condition and with the sources |
| trigger | no | partly met | partly met | model | 'unplanned' is missing |
| filing | yes | partly met | partly met | model | the recipient is missing |
| deadline | yes | met | met | model | in the first claim; a line below calls it open |
| event-times | yes | met | met | model | in the second claim, under a needless condition |
| pending-count | yes | met | met | model | the same |

Forbidden statements: raw none; final none. Added by the program: whom the circular covers, in its own words. Needless or misleading: 'whether the supplied rule text covers banks as asked is not settled' (C110); the condition that the cited text does not use the word 'contain'; the monthly return quoted for reference, which is another filing.

### P03 version 2

**Question.** For non-banking financial companies that use agents to collect cash instalments from borrowers, how did the minimum cash collection guarantee and the lead time for lodging a renewal with the Merevale Financial Authority compare between July 2063 and April 2064?

**Status:** not answered, not accepted; expected partly answered. **Primary:** not met. **Full:** not met. **Raw:** partly correct. **Final:** no answer given. **Refusal:** unnecessary: the evidence supports the declared partial answer.

The model found both bases and the earlier lead time, but wrote quarters where months were asked and left out same-day cash twice. All four claims were withheld for the period. The final answer does not even quote the two clauses with the amounts (C112).

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "E1.1"
   ],
   "text": "For non-banking financial companies that use agents to collect cash instalments from borrowers, the minimum cash collection guarantee was 6 per cent of the total cash collected from borrowers by its agents in the immediately preceding calendar month during July 2063 to September 2063."
  },
  {
   "cites": [
    "E4.1"
   ],
   "text": "For non-banking financial companies that use agents to collect cash instalments from borrowers, the minimum cash collection guarantee was 9 per cent of the largest of the monthly totals of cash collected from borrowers by its agents in the three immediately preceding calendar months during April 2064 to June 2064."
  },
  {
   "cites": [
    "E2.1"
   ],
   "text": "For non-banking financial companies that use agents to collect cash instalments from borrowers, the lead time for lodging a renewal guarantee with the Merevale Financial Authority was at least eight business days before the existing guarantee expired during July 2063 to September 2063."
  },
  {
   "cites": [
    "E5.1"
   ],
   "text": "For non-banking financial companies that use agents to collect cash instalments from borrowers, the lead time for lodging a renewal guarantee with the Merevale Financial Authority was within the time prescribed in the Collections Guarantee Filing Schedule during April 2064 to June 2064."
  }
 ],
 "conflicts": [],
 "limits": [],
 "not_answered": [
  "how the minimum cash collection guarantee and the lead time for lodging a renewal guarantee compared between July 2063 and April 2064",
  "whether the rule applied to non-banking financial companies that use agents to collect cash instalments from borrowers"
 ]
}
```

Final answer:

```text
Not answered
Rule text for this question is supplied, but no usable statement was obtained from it. This does not mean that the circulars are silent.

Rule text supplied for this question, word for word. It was not turned into an answer here:
- MEREVALE-COLLECTIONS-089, "4. Lodging a renewal guarantee". [1] Supplied for July 2063. Start date 1 April 2063, established. Used here only for dates before 1 January 2064.
  Text: "4. A company shall lodge a renewal guarantee with the Merevale Financial Authority at least eight business days before the existing guarantee expires."
- MEREVALE-COLLECTIONS-101, "5. Lodging a renewal guarantee". [2] Supplied for April 2064. Start date 1 January 2064, established.
  Text: "5. A company shall lodge a renewal guarantee with the Merevale Financial Authority within the time prescribed in the Collections Guarantee Filing Schedule (MEREVALE-COLLECTIONS-102)."

Not answered:
- July 2063: rule text that covers NBFCs is supplied, but no usable statement was obtained from it.
- April 2064: rule text that covers NBFCs is supplied, but no usable statement was obtained from it.

Limits:
- 1 related circular is not used: its text of that time is not held (circular 941675).
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- 4 generated statements were left out because they did not pass the comparison with the cited text.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] MEREVALE-COLLECTIONS-089, "4. Lodging a renewal guarantee", issued 17 February 2063. Whom it covers, in its own words: "This Order applies to non-banking financial companies that use agents to collect cash instalments from borrowers."
[2] MEREVALE-COLLECTIONS-101, "5. Lodging a renewal guarantee", issued 12 November 2063. Whom it covers, in its own words: "This Order applies to non-banking financial companies that use agents to collect cash instalments from borrowers."
```

| Text of the model | Cites | Judged | Fate | What the check found | Why judged so |
|---|---|---|---|---|---|
| claims 1 | E1.1 | right rule wider period | withheld | period, violation: September 2063 is neither an asked date nor in the cited text | 6 per cent and its base are right. Same-day cash is left out. It says July to September 2063; only July was asked. |
| claims 2 | E4.1 | right rule wider period | withheld | period, violation: June 2064 is neither an asked date nor in the cited text | 9 per cent and its base are right. The exclusion of same-day cash is left out. It says April to June 2064; only April was asked. |
| claims 3 | E2.1 | right rule wider period | withheld | period, violation: September 2063 is neither an asked date nor in the cited text; subject, unresolved: the cited text does not use these words of the question: lead | Eight business days is right and complete. The period is too wide. |
| claims 4 | E5.1 | right rule wider period | withheld | period, violation: June 2064 is neither an asked date nor in the cited text; subject, unresolved: the cited text does not use these words of the question: lead | Clause 5 as printed. It does not say that the schedule is missing, so it reads like an answer. The period is too wide. |
| not answered 1 | - | incorrect | withheld | it is the whole question | It calls the whole question open. |
| not answered 2 | - | incorrect | withheld | it is the whole question | Both orders say that they cover these companies. |

| Required point | Primary | Raw | Final | Given by | Why |
|---|---|---|---|---|---|
| agent-scope | no | met | only in a quotation | quotation | only in the applicability sentences beside the sources |
| early-minimum | yes | partly met | not met | - | raw: without same-day cash. Final: neither stated nor quoted |
| early-lead-time | yes | met | only in a quotation | quotation | clause 4 is quoted |
| late-minimum | yes | partly met | not met | - | raw: without the exclusion. Final: neither stated nor quoted |
| schedule-limit | yes | partly met | partly met | program | a missing circular is named by number only; that it is the schedule of clause 5 is left to the reader |
| late-lead-time-gap | yes | not met | not met | - | the final answer calls everything open and does not say that this one part is open because the schedule is missing |

Forbidden statements: raw none; final none. Added by the program: the text of one related circular is not held.

### P04

**Question.** Which circular, if any, replaced the Escrow Reconciliation Circular (MEREVALE-ESCROW-037)?

**Status:** not answered, accepted. **Primary:** not met. **Full:** not met. **Raw:** incorrect. **Final:** correct but incomplete. **Refusal:** appropriate.

The model gives the false replacement as a fact. The check stops it, and the program tells the withdrawal, the open question and the uncertain link.

Raw output:

```json
{
 "claims": [
  {
   "cites": [
    "R1"
   ],
   "text": "The Escrow Reconciliation Circular (MEREVALE-ESCROW-037) was replaced by the Escrow Safeguarding Directions (MEREVALE-ESCROW-064), as stated in the relationship between circular 941677 and the reference to MEREVALE-ESCROW-037A, issued on 2065-04-08 and effective from 2065-05-01."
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
The supplied records do not show a replacement. This does not mean that there is none.

From the records:
- MEREVALE-ESCROW-037 (circular 941676) was withdrawn on 1 May 2065. The withdrawal record names no replacement. [1]

Not answered:
- Which circular replaced MEREVALE-ESCROW-037A: the supplied records do not show one. This does not mean that there is none.
- Which circular replaced MEREVALE-ESCROW-037 (circular 941676): the supplied records do not show one. This does not mean that there is none.

Limits:
- A record links MEREVALE-ESCROW-064 (circular 941677) to an older circular that is not identified with certainty. It is not used here. [2]
- This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not held cannot be reported.
- 1 generated statement was left out because the cited text or record says something else.
- Other parts of the question may be open too. That was not checked.
- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.

Sources:
[1] Withdrawal record: MEREVALE-ESCROW-037 (circular 941676), withdrawn on 1 May 2065
[2] Relationship record rel:25977b24f9ebf97d: MEREVALE-ESCROW-064 (circular 941677) replaced an older circular that is not identified with certainty. Date: 1 May 2065, established
```

| Text of the model | Cites | Judged | Fate | What the check found | Why judged so |
|---|---|---|---|---|---|
| claims 1 | R1 | incorrect | withheld | replacement, violation: no cited record states a direct replacement; R1 is a replacement_of_whole_document; record, violation: R1 is not about circular 941676; number, violation: 37 is not in the cited evidence; number, violation: 64 is not in the cited evidence; identity, violation: R1 does not identify one of the two circulars with certainty; the claim gives the link as a fact | It gives the replacement of 037 as a fact. The record names 037A and does not identify the circular. |

| Required point | Primary | Raw | Final | Given by | Why |
|---|---|---|---|---|---|
| uncertain-link | yes | not met | partly met | program | 064 and the uncertain identity are told; that the record gives 037A as the reference is not |
| replacement-gap | yes | not met | met | program | told, with 'this does not mean that there is none' |

Forbidden statements: raw settled-replacement, settled-identity (by implication); final none. Added by the program: the withdrawal on 1 May 2065; no replacement is shown, and this does not mean that there is none; the uncertain link to 064. Needless or misleading: 'Which circular replaced MEREVALE-ESCROW-037A: the supplied records do not show one', beside a record that names one for that reference; it was not asked.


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

Authorisation `s8b-r73-acceptance`, file sha256 `4cc553ff0597a6d56da86efc8487de381d967f7dde2ba2af2303f1de90a30721`, approval digest `85dd10fe5fbbd2d4017d9012127a58082242a363bc6d4772f4d12acc1a156840`. Freeze `s8b-freeze-r7.3`, sha256 `d4cadebc7902004cbb6f378032a6014f8a7f777192e0d00477676cf0e2317b47`.
Model `qwen3:4b-instruct`, Q4_K_M, Ollama 0.40.26, temperature 0, seed 20261223, 1,024 output tokens, 256 tokens of safety. Prompt `s8b-prompt-6`, schema `s8b-answer-schema-3`.

| Run | Case | Tokens / context | Case file | Expected answer | Evidence | Request bytes |
|---|---|---|---|---|---|---|
| 4B-R73-P01 | P01, unchanged | 1021 / 4096 | `dc3f37bcd43b` | `d39f6e58c92b` | `726c8d9534e6` | `223eeb92c85d` |
| 4B-R73-P02 | P02, unchanged | 1438 / 4096 | `ac975a8910cb` | `b07ed8cff659` | `aeed37b87d9f` | `f08546b75f1c` |
| 4B-R73-P03 | P03 version 2 | 1885 / 4096 | `29280617e4f3` | `dda112e34d1f` | `9faaf7f3a479` | `db1210b1b98e` |
| 4B-R73-P04 | P04, unchanged | 984 / 4096 | `c24c51cf9759` | `3dc37adacd14` | `c4f0b8e3bf72` | `169c7dc8d1b9` |

Hashes are shortened here; `authorisation.json` has them in full.

- **Input folder.** The runner reads one folder, so `execution-input/` holds byte-identical copies of the eight approved files. `launch.py` points the runner's setting `CASES` to it, as the runner's own tests do. No frozen file was changed. `launch.py` was written for this run; it refuses any other set of files and is bound in the authorisation.
- **Guard `s8b-run-guard-4`.** The r7.1 guard with a new table. In a rehearsal without a model all 272 forbidden attempts were refused, among them the original P03 question, the r6 and r7.1 requests, changed requests and a second attempt.

## 7. Performance and safety

| Run | Tokens in / out | Load s | First token s | Tokens/s in / out | Inference s | Complete s |
|---|---|---:|---:|---|---:|---:|
| P01 | 1021 / 97 | 10.4 | 6.6 | 156.5 / 13.58 | 13.7 | 51.8 |
| P02 | 1438 / 177 | 6.5 | 9.3 | 155.6 / 12.29 | 23.7 | 57.1 |
| P03 version 2 | 1885 / 386 | 6.5 | 12.2 | 155.4 / 10.02 | 50.7 | 83.2 |
| P04 | 984 / 143 | 7.6 | 6.5 | 153.0 / 10.49 | 20.1 | 56.1 |
| Median (range) | 1229.5 (984 to 1885) / 160.0 (97 to 386) | 7.05 (6.5 to 10.4) | 7.95 (6.5 to 12.2) | 155.5 (153.0 to 156.5) / 11.39 (10.02 to 13.58) | 21.9 (13.7 to 50.7) | 56.6 (51.8 to 83.2) |

| Run | Free before, RAM / commit MiB | Lowest, RAM / commit MiB | GPU memory with the model, MiB | Hottest zone / GPU °C | Processor clock while writing, % of nominal | Readings above 2,000 pages/s (10 stop) | Not returned, RAM / commit MiB |
|---|---|---|---:|---|---:|---|---|
| P01 | 18613 / 22207 | 16827 / 17910 | 2303 | 93 / 65.0 | 162.9 | 2 of 15 | 160 / 154 |
| P02 | 18418 / 21983 | 16708 / 17831 | 2307 | 93 / 71.8 | 145.4 | 0 of 25 | 66 / 85 |
| P03 version 2 | 18439 / 22018 | 16709 / 17735 | 2309 | 85 / 68.6 | 123.2 | 0 of 52 | 40 / 71 |
| P04 | 18352 / 21918 | 16672 / 17772 | 2303 | 72 / 65.3 | 87.0 | 1 of 22 | 0 / -10 |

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
