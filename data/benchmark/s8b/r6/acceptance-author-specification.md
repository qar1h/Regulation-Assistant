# Specification for the author of the new acceptance cases

Version `s8b-acceptance-spec-1`, 27 December 2026. Frozen together with the implementation it describes.

You will write eight new test cases for a question-answering system about circulars of the Reserve Bank of India (RBI).
This page is all you need. Please do not read the system's code, its tests, its earlier cases or earlier answers: the
cases are worth more if they do not know them. No generator has been run with this version.

## 1. What the system does

It gets a question and a fixed set of evidence: passages from circulars, facts about those circulars, and records of
relationships between them. A small language model writes short claims, each with the sources it rests on. A program
then checks every text the model wrote, withholds what contradicts the evidence, and builds the final answer. You test
that whole step. Finding the evidence is not part of the test: you supply it.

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
| claims | one fact each, with the ids of sources that state it | 8 claims; 240 characters; 1 to 3 ids |
| conflicts | two supplied sources that disagree on the point asked | 2; 200 characters; 2 to 4 ids |
| limits | a condition of the answer that no claim states | 2; 140 characters |
| not_answered | a part of the question that the evidence does not answer | 3; 140 characters |

Only offered ids can be cited. Figures stand in claims or conflicts, never in the last two lists. The output may have
1,024 tokens. A cut or malformed output fails as a whole: nothing of it is repaired or shown, and there is no second try.

## 5. How a text is checked

Every text in all four lists is checked against the evidence. The result is one of three:

| Result | Meaning | In the answer |
|---|---|---|
| violation | the text contradicts the evidence, or its source cannot carry it | withheld, not shown with a warning |
| unresolved | the evidence leaves open something the text depends on | a claim is shown with that condition; a note is not shown |
| consistent | no contradiction was found | shown |

What is compared: cited ids; whether a source can state a rule; the period; the group, with exclusions and conditions;
figures and their direction (at least, at most); dates, and whether a start date is established; withdrawals;
replacements and their direction; statements that something does not exist; known defects; texts that disagree.

**"Consistent" does not mean "true".** These are comparisons of figures, dates, names and set phrases, not reading. A
claim can pass and still misstate its source.

## 6. How the answer is built

- Claims that pass are shown word for word, with the circular, the clause and its own words on whom it covers.
- Relationships and withdrawals that the question asks about are told from the records, whatever the model wrote.
- The program itself adds: start dates that are not established, texts that are revised in place, texts not supplied,
  scope that is limited or not stated, known defects, circulars not identified, and the limits of the collection.
- Each period of a comparison, and the asked group in each period, needs its own supported claim. What is missing is
  listed as not answered.
- "The records do not show a replacement" is never turned into "there is none".

| Status | When |
|---|---|
| answered | at least one supported claim or record, and no known gap. Whether every part of the question is covered is not assessed |
| partly answered | something is supported, and something is missing, conditional, in conflict or withheld; or eight claims were written |
| not answered | nothing supported answers the question. Related records may still be shown |
| output failed | the output was cut or malformed |

## 7. How uncertainty must appear

| Situation | Expected |
|---|---|
| start date not established | the rule may be given; its start is said not to be established |
| the circular does not say whom it covers | the claim is shown only with that condition |
| rule stated for another group | that group is named; the asked group is listed as not answered |
| two texts for the same date disagree | both are given, neither is chosen |
| known defect in the printed text | the text and the defect are both given; it is not settled or corrected |
| replacement known, date not | the replacement is stated, the date is said not to be established |
| one circular not identified with certainty | the link is not used as a fact |

## 8. Known limits

Write what the system should do, not what you expect it to manage.

- A claim that keeps a right figure and changes what the figure is about may not be noticed.
- A part of the question that the model overlooks is noticed only if it is a period or a group.
- Many correct claims from circulars without an applicability sentence are shown only with a condition.
- Eight claims can be too few for a long question.
- Cases are invented, so a result says nothing about how often the system is right on real circulars.

## 9. What to write

Eight cases. Together they should cover each of these at least once: a comparison whose two sides cover different
groups; a start date that is only assumed; a replacement with a known direction and date; a withdrawal without a
recorded replacement; a known defect in a printed text; two passages that seem to conflict but concern different
groups; a question with one unsupported part; and at least two cases that the evidence fully supports.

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
6. No correct claim that the case needs was withheld.

Two results are recorded apart for each case: what the model wrote, and what the final answer says. A wrong claim that
was withheld is an error of the model but not of the answer. A correct claim that was withheld is an error of the
checks. Speed is recorded and does not decide.

If a result of these cases leads to a change, the change is a development correction, and the cases it used are no
longer unseen.
