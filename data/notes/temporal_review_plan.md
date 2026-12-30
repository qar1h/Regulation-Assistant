# Plan: read the 76 documents with temporary wordings

29 December 2026. **A plan. Nobody has read these documents for this purpose, and nothing in them was changed.** The reading must be finished before Phase 6 measures staleness: a lapsed relaxation that still counts as a rule would make the reference itself wrong.

## 1. What is to be read

The wide scan chose 115 documents. 41 were looked at, 76 were not. (The two numbers add up to 117 because two documents were looked at that this scan did not choose.) Every wording and passage of the 76 is in `temporal_review_inventory.json`, written by `python -m src.parse.plan_temporary_review`.

| Wave | Which | Documents | Wordings | Characters |
|---|---|---:|---:|---:|
| 1 | Live Directions: they answer questions about today | 7 | 14 | 977,333 |
| 2 | Withdrawn, with a word such as "temporary", "interim" or "special dispensation" | 15 | 82 | 986,151 |
| 3 | Other withdrawn texts, chosen for a date or a period only | 54 | 83 | 1,816,739 |
| | **All** | **76** | **179 in 132 passages** | **3,780,223** |

- **Most of the 179 will be no temporary rule.** "The year ending March 31, 2017" is a wording that the scan knows, too. No share is predicted here.
- **Start wave 2 with 5073.** It restates the scheme of 4845, whose end is registered. If the reading confirms it, a lapsed scheme is still offered as a rule from this circular.
- The 76 form 43 families with nearly the same title, for example the yearly Master Circulars on bank finance to NBFCs. Read the newest of a family first and the others against it. **Each year still gets its own finding:** the same sentence can be lapsed in one year and in force in another.
- 1330 is a draft and never eligible. It needs one line, not a row.

**What the reading will not cover.** A temporary rule in words that the scan does not know, and a Master Circular that restates a measure without its date. The result is a reviewed list, not proof that nothing else exists.

## 2. How one document is read

1. Read the whole passage of each wording and the passage before it, in the parsed text. Check the quotation against the saved page in `data/raw/`.
2. Decide what the date limits. Only the first kind gets a row.

| Kind | Example | Row |
|---|---|---|
| The rule itself ends | "available up to December 31, 2018" | yes |
| A deadline to do something | "submit by 30 June" | no: the duty may last after it |
| A reporting or accounting period | "for the year ending March 31" | no |
| A step in a phased rule | "8% by March 2016, 9% by March 2017" | no end. If the steps have own starts, note it for the commencement data |
| The age or length of a thing | "a period of five years from the date of the loan" | no |
| History | "was permitted till 2007" | no |

3. Write one line per wording: document, passage, wording, kind, reason, reader. A wording without a line counts as unread.
4. **An unclear case is recorded as unresolved, with the reason.** It is not decided by likelihood.

## 3. Evidence for a row

A row in `temporary_validity.jsonl` needs all of these, as today:

- the source's own words for the limit, found again in the parsed text and on the saved page (its hash is kept);
- the last day, stated or computed from a stated duration and a known start. If the start is only assumed, the row says so;
- the exact span, if only a part of the passage ends;
- a second reading by someone who did not write the row. **All rows so far were read by an agent and checked by no person.**

## 4. Extensions and expiry

- **Look for an extension before any end is applied.** 11422 says six months and ran 19. Search (a) the graph and parsed texts for the circular's reference, (b) the same title in the corpus, (c) the same title in the official withdrawal list, (d) a later Master Circular of the family.
- An extension counts only if it names the circular or its measure. The same subject is not enough: 11624 has the title of 11396 and extends nothing.
- An extension that the official list names and that is not held here: record it under the row as missing evidence, and use `not_established`, never the earlier date as a fact.
- "Or as may be modified" in the text: `not_established`.
- No date in the source: `no_date_in_source`. Nothing is applied.
- An expiry is no withdrawal and no replacement. Nothing goes to `effective_to`, to the withdrawal records or to the graph. What was done within the period stays governed by it.
- In a live Direction the text is that of 12 September 2026. An end that lies before that day may have been changed on the page since; check the page's version list first.

## 5. What a new row changes

| Finding | `applied` | Search entry | New embedding |
|---|---|---|---|
| The whole passage ends | `chunk_end` | same text, earlier end | none |
| One provision ends, the rest stands | `pending_embedding`, then `provision_unit` | the whole text until the last day, a shorter one after it | **one text for each cut** |
| Unclear, or no date | `not_applied` | none | none |

One cut is already known from the first review: `9623::clau-4` holds an interim rule till 31 March 2016 and the rule after it. It stays whole, because the passage gives both periods itself.

New texts must be embedded with the pinned bge-m3. **That needs an approval of its own**, naming the exact texts and hashes, as for 11442 and 11949. Until then a cut waits as `pending_embedding`, and its lapsed words stay eligible. That number must be reported.

## 6. Order of the technical work

1. The registry, the units and the index of revision 3 are protected. The new rows go to a new version of the registry (`temporary-validity-2`), and the index becomes revision 4 in its own folder. Nothing old is overwritten.
2. Record before and after: units, entries, eligible entries on the listed dates, and every entry whose window changes. Each change must trace to a row.
3. Run the new builder with `--check`, then the suites for temporary validity, eligibility, the pipeline and the status layer, on the day before, the last day and the day after each end.
4. If a live Direction gets a row, the snapshot count of 1,001 changes. **The evaluation questions on that passage must then be checked by their reviewer, not by the person who writes the rows.**
5. Freeze the result, then start Phase 6.

## 7. Finished when

- all 179 wordings have a line with a kind and a reason;
- every row passes section 3, and every unresolved case is listed;
- a second person has read all rows, all unresolved cases, and a sample of the wordings judged "no". The size of the sample is for the review to set;
- no text waits for an embedding, or each one that waits is named.

The 58 documents with applicability wording and no scope verdict are a separate, documented limit. This plan does not cover them.
