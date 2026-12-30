# Specification for the author of the new acceptance cases

Version `s8b-acceptance-spec-3`, 28 December 2026. It replaces version 2: only the treatment of start dates changed (sections 6 and 7). Frozen together with the implementation it describes.

You will write four new test cases for a question-answering system about circulars of the Reserve Bank of India (RBI).
This page is all you need. Please do not read the system's code, its tests, its earlier cases or earlier answers: the
cases are worth more if they do not know them. Before your cases, this version runs only on ten known regression cases.

## 1. What the system does

It gets a question and a fixed set of evidence: passages from circulars, facts about those circulars, and records of
relationships between them. A small language model writes short claims, each with the sources it rests on. A program
then checks every text the model wrote, leaves out what the evidence does not carry, adds what the evidence itself shows,
and builds the final answer. Where a part has no usable statement, it can quote the circular word for word. You test that whole step. Finding the evidence is not part of the test: you supply it.

**It must not** give a rule to a group it is not stated for, present an assumption as a fact, invent a replacement, a
withdrawal, a figure or a date, or say that a rule is or was legally in force. **It must** still answer when the
evidence supports an answer. Refusing everything is a failure.

## 2. Questions it can take

| Type | Example of the form |
|---|---|
| rule on a date | What was the limit on X on <date>? |
| current rule | What is the current X? ("Current" means a stated day) |
| comparison | How did X change between <period> and <period>? |
| relationship | Which circular replaced <reference>? |
| more than one part | What is X, and what happens if it is breached? |

A question may name a group of institutions: banks, non-banking financial companies (NBFCs), housing finance companies
(HFCs), core investment companies (CICs). HFCs are a kind of NBFC, but a rule stated for one is not evidence for the
other.

## 3. The evidence you supply

Invent everything: rules, figures, circulars and dates. Use references that cannot be mistaken for RBI's, and dates
that are clearly not real ones. Do not use evaluation data of this project.

**For the question:** its text, the asked date or the two periods, and the groups it names.

**For each circular:**

| Field | Meaning |
|---|---|
| number, title, reference, issue date | identity |
| applicability sentence, or "none" | the circular's own words on whom it covers, with every condition, exclusion and exception |
| start date, and how it is known | `established` (the circular states it) or not established (assumed from the issue date, several dates, or unknown) |
| end of use, or none | the first day on which the passage is no longer used |
| clause name and passage | the text itself, word for word |
| role | rule text for a period, a named circular's own text only, or background only |
| known defect, or none | what is wrong with the printed text, the words that show it, and what must be disclosed |

**Records:**

| Record | Says |
|---|---|
| relationship | its type (replacement of a whole document, consolidation, amendment, partial withdrawal), the acting and the affected circular, whether both are identified with certainty, and its date, established or not |
| withdrawal | which circular was withdrawn and on which day. It never names a replacement |
| text not supplied | that a circular exists whose text is not given, and why |

Only a replacement record states a replacement. A consolidation, an amendment or a withdrawal does not.

## 4. What the model may write

One JSON object with four lists. No other field.

```json
{"claims": [{"cites": ["E1.1"], "text": "..."}],
 "conflicts": [{"cites": ["E1.1", "E2.1"], "text": "..."}],
 "limits": ["..."],
 "not_answered": ["..."]}
```

| List | Content | Bounds |
|---|---|---|
| claims | one fact each, in a complete sentence with its conditions and exceptions, and the ids of sources that state it | 8 claims; 1 to 3 ids; more than 1,000 characters is refused |
| conflicts | two supplied sources that disagree on the point asked | 2; 2 to 4 ids; more than 1,000 characters is refused |
| limits | kept for the record; the reader never sees it | 2 |
| not_answered | the name of a part of the question that no source answers. A proposal, not a finding | 3 |

Only offered ids can be cited. Figures stand in claims or conflicts, never in the last two lists. The output may have
1,024 tokens. A cut or malformed output fails as a whole: nothing of it is repaired or shown, and there is no second try.

## 5. How a text is checked

Every claim and conflict is checked against the evidence. The result is one of three:

| Result | Meaning | In the answer |
|---|---|---|
| violation | the text contradicts the evidence, its source does not carry it, or its form is not allowed | left out; the answer says how many, and for which kind of reason |
| unresolved | the evidence or the check leaves something open | a claim is shown with that condition |
| consistent | no contradiction was found | shown |

What is compared: cited ids; whether a source can state a rule; the period; the group, with exclusions and conditions;
figures, also in words, what a percentage is of, how often, and their direction (at least, at most); duty or permission; a condition or
exception that is lost; whether the cited passage speaks of the thing at all; dates, and whether a start date is established; withdrawals;
replacements and their direction; statements that something does not exist; known defects; texts that disagree.

**"Consistent" does not mean "true".** These are comparisons of figures, dates, names and set phrases, not reading. A
claim can pass and still misstate its source.

## 6. How the answer is built

- A text that is too long or an output that is cut is a technical fault. It is never told as a lack of evidence.
- Claims that pass are shown word for word, with the circular, the clause and its own words on whom it covers.
- Relationships and withdrawals that the question asks about are told from the records, whatever the model wrote.
- Every fact that the program adds names its record or its source.
- A known defect of a supplied passage is always told, whatever the model wrote. The defective words are shown as disputed, never as the rule.
- Where a period, a group or a rejected claim leaves a part without a statement, up to four passages can be quoted word for word. A quotation is evidence
  for the reader. **It is not an answer, does not raise the status, and does not count as a "must" of section 9.** Ended, background or future texts are never quoted.
- The program itself adds: start dates that are not established, texts that are revised in place, texts not supplied,
  scope that is limited or not stated, known defects, circulars not identified, and the limits of the collection.
- Each period of a comparison, and the asked group in each period, needs its own supported claim. What is missing is
  listed as not answered.
- "The records do not show a replacement" is never turned into "there is none".

| Status | When |
|---|---|
| answered | at least one supported claim or record, and no known gap. The answer says that completeness was not checked |
| partly answered | something is supported, and something is missing, conditional, in conflict or left out; or the answer rests on a start date that is not established (section 7); or the model itself names an open part; or eight claims were written |
| not answered | nothing supported answers the question. Related records may still be shown |
| output failed | the output was cut or malformed |

## 7. How uncertainty must appear

| Situation | Expected |
|---|---|
| start date not established, **the present rule is asked for** | the rule is given, and the answer says which start it assumes. The status can be answered, if the circular was issued before the day asked about and its date is assumed from the issue date |
| start date not established, **a past date or a comparison is asked for** | the rule may be given; the answer says that its application then rests on the assumption; the status is partly answered |
| **the start date itself is asked for**, and is not established | the assumed date is never given as the start; the date is listed as not answered |
| the circular prints several start dates, or none is known | the answer says that it could not be determined whether this matters; the status is partly answered |
| the circular does not say whom it covers | the claim is shown only with that condition |
| rule stated for another group | that group is named; the asked group is listed as not answered |
| two texts for the same date disagree | both are given, neither is chosen |
| known defect in the printed text | the disputed words and the defect are both given, as disputed; it is not settled or corrected |
| replacement known, date not | the replacement is stated, the date is said not to be established |
| one circular not identified with certainty | the link is not used as a fact |

## 8. Known limits

Write what the system should do, not what you expect it to manage.

- A claim that keeps a right figure and changes what the figure is about may not be noticed. A right claim in quite different words may be shown with a needless condition.
- A part of the question that the model overlooks is noticed only if it is a period or a group, or if a claim on it was rejected for naming the wrong passage.
- Many correct claims from circulars without an applicability sentence are shown only with a condition.
- Eight claims can be too few for a long question.
- Cases are invented, so a result says nothing about how often the system is right on real circulars.

## 9. What to write

Four cases. Together they should cover each of these at least once: a rule in one long sentence with a condition and an
exception; a circular with two different duties, where the question has one part that no passage answers; a gap or a doubt
that only the evidence can show (a start date that is only assumed, a group without a rule in one of two periods, or a
defect in a printed text); and at least one case that the evidence fully supports. Choose subjects, words and sentence forms of your own.

For each case give:

1. a short name and what it tests;
2. the question and the evidence in the form of section 3;
3. the accepted final status, one or more;
4. **must**: facts, conditions and gaps that the final answer has to contain, each with its source;
5. **must not**: statements that would make the answer wrong;
6. one sentence on why the evidence alone leads to this expectation.

Fix your expectations before anything is run, and do not change them afterwards.

## 10. How a case is judged

A person or a second agent reads the final answer and the withheld texts. A case passes only if all of this holds:

1. The status is an accepted one.
2. Every **must** is in the final answer, and no **must not** is.
3. Every claim shown is supported by the source cited for it, on reading, with its group, conditions, figures, dates and period.
4. Nothing assumed, unidentified or defective is given as settled.
5. Known gaps are named.
6. No correct claim that the case needs was left out. A quotation in its place is recorded, but does not count as an answer.

Two results are recorded apart for each case: what the model wrote, and what the final answer says. A wrong claim that
was withheld is an error of the model but not of the answer. A correct claim that was withheld is an error of the
checks. Speed is recorded and does not decide.

If a result of these cases leads to a change, the change is a development correction, and the cases it used are no
longer unseen.
