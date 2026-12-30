# S8-B: proposal for the next generation contract

2026-12-27. **Proposal only. Nothing here is built, and no model has seen it.** It rests on 20 answers to ten invented cases
(4B and 8B, one run each, findings F38 and F40), read by the assistant and not by a person.

## The idea

The model writes only what needs reading: statements, their citations, what is missing and what conflicts. Code works out everything
that follows from the evidence, and adds the limits that we already know. Both models failed at these bookkeeping fields, and both
gave a rule for housing finance companies (HFCs) to NBFCs.

## 1. Input

| Now | Proposed | Seen in |
|---|---|---|
| `corpus withdrawn` on every document of that collection | Leave it out. Only a withdrawal record may say that something was withdrawn | 4B: A01, A02. 8B: A06, A07 |
| A05's record: replacement stated, and `order not_established` | Two separate facts: "990007 replaced 990006 (whole document)" and "date of replacement: not given" | A05, both models |
| Citation ids are described | One row lists them: `allowed_citation_ids E1.1 E2.1 R1`. Clause and document numbers no longer look like ids | 4B: 4 cases. 8B: 7 |
| `overlap nbfc "HFCs are treated as a category of NBFCs (12719 para 2, F16)"` | "This source is stated for HFCs only. It gives no rule for NBFCs in general." A rendering test refuses internal references | A02, A10 |

The last row matters most. The present sentence can be read as permission, and the 8B quoted it when it gave the HFC rule to NBFCs.

## 2. Output

The model would write four lists and nothing else:

- `claims`: statement, citation ids, conditions
- `not_supported`: the part of the question
- `conflicts`: citation ids, what differs
- `limits`: anything else that matters

**Removed:** status, refusal, segment, side, claim type, quoted values, claim ids and schema version.

**Two technical points, both to be tested before use:**

- **A maximum number of claims.** Six of ten 8B answers repeated claims until the output limit.
- **The same field order for every model.** Ollama sorts the fields for the 4B and not for the 8B (C84).

If the allowed ids are part of the schema of each request, the model cannot write another one.

## 3. What code works out

| Field | Rule | If it is not clear |
|---|---|---|
| Segment and side | Those of the cited card. None for a claim about records only | A claim that cites two segments is rejected, never assigned by guess |
| Status | `answered`: every segment and side has an accepted claim and `not_supported` is empty. `partially_answered`: some do. `refused`: no claim is accepted | Marked "coverage not assessed". A question with two topics (A07) is only covered as far as the model lists the missing part |
| Refusal code | From the known candidates, only when the status is `refused` | `insufficient_evidence` |
| Known limits | Added by code as fixed sentences: assumed start date, source defect, other company group | – |

Uncertainty that the model reports itself is kept and shown as the model's own.

## 4. Checks on the whole output

Every text field is read, not only the statements. A claim that fails a hard check is not shown. It is not repaired and there is no second attempt.

| Check | Would have caught |
|---|---|
| A company group in the claim that the cited source is not stated for | A10 (both), A02 (8B) |
| "In force" or "in effect" anywhere | A03, A10 (4B) |
| "Withdrawn" without a withdrawal record | A01, A02 (4B); A06, A07, A09 (8B) |
| "Replaced" or "not replaced" without a record that says so | A09 (8B) |
| A number that is not in the cited text | A08 (4B) |
| "Date not established" where the start date is established | A09 (4B) |

If a claim names no company group, code adds the group that the source states. If a source has a known defect, the disclosure is added by code, and a value
known only from the defect record may not appear in a claim.

**This table was checked against the answers by reading, not by running code.** Wording varies, so the checks will miss some cases and flag some good claims.
Both error rates have to be measured.

## 5. What still needs regulatory reading

- Does the statement say what the passage says, with every condition?
- Do two passages really conflict, or do they cover different things? The 8B picked one of two (A06).
- Is a doubt justified? The 8B called a supported date unsupported (A03).
- Is every part of the question answered?
- Is a group named only indirectly ("such companies")?

No check here makes an answer correct. These points need a person during evaluation.

## 6. New unseen cases

The ten present cases become regression cases. Eight new ones are proposed, each to be written and fixed **before** the new contract runs, preferably by
someone who did not write the contract:

1. A comparison in which the two sides cover different company groups, other than HFC and NBFC
2. A start date that is only assumed
3. A replacement with a known direction and date
4. A withdrawal with no replacement recorded
5. A source defect in which the missing condition is a date
6. Two passages that seem to conflict but cover different groups
7. A question with two parts, one unsupported
8. A control: one simple rule, fully supported, with no limit to report

## 7. Decisions needed

1. Approve the reduced output (section 2).
2. Is a claim that fails a hard check hidden, or shown with a warning? Hidden is proposed.
3. Who writes the new cases?
4. Is the 8B tried again once the number of claims is limited? Proposed: only if the 4B fails the new cases on reading, not on bookkeeping.
