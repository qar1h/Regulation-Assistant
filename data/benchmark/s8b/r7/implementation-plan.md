# r7: root causes and implementation plan

28 December 2026. Written before any r7 code. Investigation: 8 minutes, from the saved runs of approval A and B and the frozen r6 code.

## Root causes

| Question | Answer |
|---|---|
| C94: truncated, rejected or lost? | **Truncated by our own output format.** `maxLength` became a grammar that closes the string at 240 or 140 characters. The checker then calls it a violation (`cut`), and the reader is told that the evidence does not support it. No output hit the token limit: the longest used 287 of 1,024. 42% of all sentences in the corpus are longer than 240 characters |
| C95: which check let N05 through? | None failed; one looked away. `wording` compares the claim with its source, but **first removes every word of the question**. "adjustment schedule" stands in the question, so its absence from the cited clause was never seen |
| C95: "at least" lost in N02 | `bound` compares two directions. A claim without any direction is skipped |
| **New (C98)** | Numbers written as words are read only directly before a unit. "third business day" and "five calendar months" are never compared: "tenth business day" passes |
| C96: how do model gaps become facts? | They are checked for figures and wording only, and then shown under "Not answered" like the program's own gaps. The status counts them too |
| C93: source warnings | `_limitations` lists a defect only for sources that a *shown claim* cites. No claim, no warning |
| C93: status | It asks whether *any* asked group matches in *general*. The group's condition in the question is not kept, a second group is not asked for, and an assumed start date does not count |
| N04's note | The note is written for a card as soon as one of the asked groups does not match, and names no group |
| C97 | One sentence for every reason |
| Missing visible citations (B09, N06) | **Only the rendering is missing.** Each record fact keeps its record ids in the structured answer. The limitations on unused circulars and unidentified links keep none: there it is absent |
| Can passages be shown without claiming that they apply? | Yes. Each source has its role, period, scope label, start-date state, defects and exact text span. What is missing is a presentation role of its own |

## Design

New modules beside the frozen r6 files; no r6 file changes.

| Part | r6 | r7 |
|---|---|---|
| input text | `model_view4` | `model_view5`: r4's text, with the two general notes on institutions replaced by one line for each asked group and period |
| contract, prompt | `answer_contract` | `answer_contract3`: same four lists; **no `maxLength` in the format**, so the runtime cannot cut a text |
| checks | `claim_check` | `claim_check2`: calls the r6 checks and adds to them |
| answer | `answer_build` | `answer_build2`, with extracts chosen by `evidence_extract` |

1. **Limits** are tested after the fact: 1,000 characters for a claim or conflict, 400 for a note. An over-long text is withheld whole, as a mechanical fault. The 1,024 tokens bound the total.
2. **Decision classes**: mechanical, form, contradicted, unsupported, unresolved, consistent. The whole output can fail as truncated, interrupted, invalid JSON or against the schema.
3. **New checks**: subject (question words missing from the cited text), basis of a percentage, frequency, duty against permission, numbers in words, lost direction, lost condition. What cannot be settled becomes *unresolved*, not a verdict.
4. **Notes of the model are proposals.** `limits` are never shown. `not_answered` is shown only as what the generated answer leaves open.
5. **Gaps come from the evidence**, for each asked group and period.
6. **Defects** are disclosed from the registry entry, whatever the model writes. A claim that repeats defective words is not shown as a rule.
7. **Extracts**: whole passages, exact text, at most four and 6,000 characters in all. They never change the status.
8. **Every added fact** names its record or source, in the structure and in the text. One without a record is not shown.

## Decisions within the approved scope

- An assumed start date makes an answer partial, because whether the rule applied on the asked date then rests on an assumption. On real circulars this will be frequent.
- The r6 responses are read under the r6 contract, including its cuts. They are never rewritten.
- There is no r7 runner yet. The runner is part of the frozen r6 infrastructure, and execution is not approved.
