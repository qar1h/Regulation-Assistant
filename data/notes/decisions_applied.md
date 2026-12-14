# Decisions applied — Tasks 1–8

Follow-up to `html_structure.md`. Concrete counts, real quoted text. Per-file
data in the CSVs and JSONL named at each section.

---

## Task 1a — encoding

**My earlier diagnosis was wrong, and the correction matters.**

The 14 stray `U+0080–U+009F` characters are **not** a fetch bug. Checking the
bytes on the wire for doc 7:

```
Content-Type: text/html; charset=utf-8
raw bytes: b'immediate effect, as follows, namely \xc2\x96</P><DIR>...'
whole document valid UTF-8: YES
```

`\xc2\x96` is the correct UTF-8 encoding of U+0096. RBI's own store contains
cp1252 punctuation that was double-encoded upstream; `requests` decoded it
correctly. Deleting and refetching the 4 files changed nothing (still 14 chars),
which is the expected result.

Fixed at **parse time** instead — `src/parse/normalize.py:repair_mojibake()`
maps the C1 range back through cp1252:

| doc | before | after |
|---|---|---|
| 7 | `namely \x96 In In paragraph 3` | `namely – In In paragraph 3` |
| 225 | `` `public deposit\x92. `` | `` `public deposit’. `` |
| 417 | `such \x91Trading Books\x92` | `such ‘Trading Books’` |

**14 bad chars → 0.** `fetch.py` now also decodes explicitly (UTF-8, cp1252
fallback) — correct on principle, but it is not what fixed this.

## Task 1b — exclusions

`data/lists/excluded.csv`, columns `doc_id, reason, body_length`, all 8 with
`reason=pdf_shell`. PDFs deliberately not chased.

**One correction: `455` is not a PDF shell.** It is a complete circular —
reference, addressee, salutation, body, signature — that merely also offers a
PDF:

> "Notifications ( 5 kb ) Priority Sector Lending Scheme for financing
> Agriclinics and Agribusiness Centres **RPCD.PLFS.BC.No. 18 /05.02.02/2001-02
> August 31, 2001** The Chairman/Managing Director... **Dear Sir** ... It has
> been decided that finance granted under the Scheme ... **Yours faithfully
> Sd/- (Smt. Vani Sharma) Chief General Manager**"

That was a false positive in my earlier heuristic (PDF-link prefix + short
body). It is still in `excluded.csv` as instructed; **recommend deleting that
row.** The other 7 are genuinely title-only.

## Task 1c — watermark filenames

Scanned all 281 files for any `images/Withdrawn*` reference. **Only two distinct
filenames exist:**

| filename | encodes | files |
|---|---|---:|
| `Withdrawn04122025.jpg` | 4 Dec 2025 | 265 |
| `Withdrawn15072024.png` | 15 Jul 2024 | 4 |

**The per-batch repeal date idea does not pay off** — the corpus is effectively
one batch. Confirms the note that the watermark is a sanity check, not a
feature.

Useful by-product: of the 12 files with no watermark, **10 are the
no-`table.td` / PDF-shell group** — there is no `table.td` element to carry the
style, so their absence is a structural artefact. Only **6892** and **8706** are
genuine content pages missing a mark. So the "13 discrepancies" from last
session is really **2**, and both are in `pilot_40.csv`.

Data: `data/notes/watermark_scan.csv`.

---

## Task 2 — mutable / immutable

`src/parse/extract_html.py`, output `data/parsed/documents.jsonl`.

| | count |
|---|---:|
| **mutable** | **123** |
| — via `Updated as on` / `as amended upto` stamps | 62 |
| — via Master Direction / Master Circular title | 61 |
| **immutable** | **158** |

By era:

| era | immutable | mutable |
|---|---:|---:|
| 1998-2003 | 26 | 3 |
| 2004-2007 | 21 | 10 |
| 2008-2011 | 34 | 29 |
| 2012-2015 | 36 | 56 |
| 2016-2019 | 15 | 7 |
| 2020-2026 | 20 | 13 |
| (no date) | 6 | 5 |

`update_history` works: `12030` → 20 stamps, newest first
(`2025-07-17, 2025-05-05, 2025-02-27, 2024-10-10, 2024-03-21, ...`),
issue 2021-02-17, `text_as_of` 2026-09-06. `11137` → 10. `12550` → 6.

Retrieval rule recorded in CLAUDE.md §3: a mutable document is eligible only
when `as_of_date >= text_as_of`.

---

## Task 3 — date fields

`withdrawal_list_date` and `issue_date` are separate fields; neither overwrites
the other. `issue_date_source` records which rule found the date.

Extraction: **266 / 281** have a page issue date.

| rule | n |
|---|---:|
| `p[align=right]` | 248 |
| `letterhead-dated` (anchored at paragraph start) | 11 |
| `date-only-paragraph` | 7 |
| not found | 15 (7 are PDF shells) |

### The check you asked for

| | comparable | mismatches | rate |
|---|---:|---:|---:|
| **mutable** | 118 | 25 | **21.2%** |
| **immutable** | 145 | 2 | **1.4%** |

**The hypothesis holds** — mismatches concentrate on mutable documents, 15×
the immutable rate, and 20 of the 25 are the list date being *later* than the
issue date, which is the predicted signature.

### The 2 real bugs on immutable circulars

| doc | issue_date (page) | withdrawal_list_date | delta |
|---|---|---|---:|
| **456** | 2001-08-13 | 2006-12-06 | 1941 days |
| **532** | 2002-01-01 | 2002-01-31 | 30 days |

Both verified by hand as genuine list/page disagreements, not parser errors:

- `456` header: `'DBOD No. Dir. BC. 12/13.03.00/2001-02'` /
  `'August 13, 2001 Shravana 22, ,1923(S)'` — a 2001 circular the list dates to
  2006. Also the only **dual-calendar** header in the corpus (Gregorian + Saka).
- `532` header: `'Notification No.DNBS. 154/CGM (LMF) -2002 dated January 1,
  2002'` — list says the 31st.

### Parser bugs found and fixed on the way

Four, all of the same family — *a plausible wrong date is worse than a null*:

1. **Cross-reference capture.** `dated <date>` in an opening paragraph refers to
   a *different* circular. Doc 7 opens "...hereby directs that the directions
   contained in **Notification No.DFC.117/DG(SPT)/98 dated January 2,1998**
   stand amended" and doc 229 "Please refer to the Notification No.DFC.119/DG
   (SPT)-98 **dated January 31, 1998**" — both were taking the amended
   circular's date as their own. Fixed by anchoring the rule to the start of a
   paragraph. Both now correctly return null.
2. **Space before the comma.** Doc 5322: `'October 22 , 2009'`.
3. **RBI's month typo.** Doc 12225: `'Febraury 10, 2022'`. Found by scanning
   every month-like token in all 281 bodies against the real month names —
   exactly one instance corpus-wide.
4. **Case.** Doc 632 uses `'NOTIFICATION No. ...'` in caps.

8 real documents (plus 7 shells) genuinely have no date in the page header —
e.g. `231.html` starts straight into `'Short title, commencement and
applicability of the directions :'` with no header block at all. Left null.

Data: `data/notes/date_check.csv`.

---

## Task 4 — the stratified pilot

`data/lists/pilot_40.csv`, 40 unique documents.

| role | n |
|---|---:|
| digital lending chain (12848, 12382, 12514) | 3 |
| era 1998-2003 / 2004-2007 / 2008-2011 / 2012-2015 / 2016-2025 | 6 each |
| mutable Master Directions (12030 ×20, 11137 ×10, 12550 ×6 stamps) | 3 |
| PDF shells to reject (1330, 2961) | 2 |
| no-watermark discrepancies (6892, 8706) | 2 |

Coverage: **16 Tier A / 24 Tier B**, 12 mutable, 5 with no watermark, 6 with no
issue date. The awkward cases are taken before the era quota so they are
guaranteed a slot.

`tests/test_pilot_40.py` — **0 failures, 7 warnings** (4 documents with no page
date, which is expected and asserted as such).

---

## Task 5 — Tier B regex experiment  ← REPORTED, CHUNKER NOT BUILT

`src/parse/experiment_tierb.py`, data `data/notes/tierb_experiment.csv`.

Detector: paragraphs opening `^\d+\.`, `^\d+\.\d+`, `^(\w)`, roman numerals,
`^a)`. Non-shell corpus: 273 docs — **144 Tier A, 129 Tier B**.

### The number

| strictness | Tier B recovered | | Tier A (sanity) |
|---|---:|---|---:|
| loose — ≥3 boundaries | 103/129 = **79.8%** | | 126/144 = 87.5% |
| medium — ≥3 boundaries, ascending run ≥3 | 84/129 = **65.1%** | | 113/144 = 78.5% |
| **strict** — plus ≥25% body coverage | **68/129 = 52.7%** | | 94/144 = 65.3% |

**At the strict definition Tier B shrinks from 129 to 61 documents.**

Read the Tier A column before reading the Tier B one. The same detector scores
only **65.3%** on documents we *know* have clause structure, because short
circulars legitimately have few numbered clauses. So the detector's ceiling is
not 100%, and the honest framing is **relative recovery: 52.7 / 65.3 = 81% of
what the detector achieves where structure is known to exist.**

By era (strict, Tier B only):

| era | n | recovered | rate |
|---|---:|---:|---:|
| 1998-2003 | 23 | 11 | 47.8% |
| 2004-2007 | 29 | 17 | 58.6% |
| 2008-2011 | 60 | 35 | 58.3% |
| 2012-2015 | 7 | 1 | 14.3% |
| (no date) | 10 | 4 | 40.0% |

### Hand-check of what it found

Sampled recovered documents; the boundaries are real clause structure, not
stray numbers:

- `2374`: `1. GENERAL` / `1.1 Reserve Bank of India has been regulating...` /
  `1.2 With the amendment...` / `2. BANK FINANCE TO REGISTERED NBFCs` / `2.1...`
- `224`: `1. In paragraph 2, in sub-paragraph (1), after clause (ix)...` through
  `8. ...` — a clean amendment list, run of 10
- `3619`: `1. (1) These Directions shall be known as...` / `(2) These Directions
  shall come into force with immediate effect.` / `(3) (i) The provisions...`

One caveat seen in `7222`: numbering scopes mix (`2, 3, 4` then `94, 95`)
because the document quotes another instrument's paragraphs. Real structure,
but a chunker will need to notice scope changes.

**Chunker not built, per instruction.**

---

## Task 6 — supersession, four sources measured separately

`src/graph/extract_relations.py` → `data/graph/candidate_edges.jsonl`;
`src/graph/measure_sources.py` → `data/notes/edge_measurement.csv`.

### Coverage

| source | candidates | resolved | distinct superseding docs | resolution rate |
|---|---:|---:|---:|---:|
| `annex_link` | 574 | 574 | 46 | 100% |
| `banner_link` | 2 | 2 | 1 | 100% |
| `prose` | 220 | 45 | 105 | **20.5%** |
| `list` | — | — | — | status only, no edges |

### The era ceiling — this is the finding

Distinct superseding documents, by source × era:

| era | annex_link | banner_link | prose |
|---|---:|---:|---:|
| 1998-2003 | **0** | 0 | 4 |
| 2004-2007 | **0** | 0 | 4 |
| 2008-2011 | 9 | 0 | 19 |
| 2012-2015 | 29 | 0 | 14 |
| 2016-2019 | 1 | 0 | 0 |
| 2020-2026 | 7 | 1 | 0 |

**The easy, near-perfect method reaches zero documents before 2008.** The eras
where prose extraction is least reliable are exactly the eras where nothing
else is available.

### Agreement with the official list (NOT precision)

| source | agrees | |
|---|---|---|
| `banner_link` | 2/2 | 100% |
| `annex_link` | 320/574 | 55.7% |
| `prose` | 7/45 | 15.6% |

**`annex_link`'s 55.7% is not an error rate.** The 254 non-agreements are
circulars the withdrawal lists simply do not contain. Probed directly:

```
'DNBS (PD) C.C. No. 27 / 02.05 / 2003-04'  -> not in list
'DNBS.PD/ C.C No. 109/ 03.10.001/2007-08'  -> not in list
list refs beginning DNBS: only 275 of 9,907
```

The lists hold 9,907 references but only 3,130 document ids. For an edge drawn
from an `Id=` hyperlink inside an explicit repeal annex, non-agreement means
**the official record has a gap** — the annex is the better source for older
circulars. Renamed the metric accordingly.

### A false-positive class found and fixed

Doc `9913` was contributing 64 edges from its **Table of Contents**, not a
repeal annex — the heading check was concatenating 6 paragraphs, so unrelated
text satisfied it. Now a table must also carry a header row naming a
circular/notification column. Tables of contents are headed `Para No |
Particulars` and are excluded. Verified after the fix:

```
12848 -> [11920, 12382, 12514]        exactly right
9913  -> 'List of Circulars'  cols=['sr. no.','circular no.','date']
12669 -> 'Annex VII: List of repealed circulars'
```

### Prose, per phrase, with the target-resolution filter

| phrase | hits | resolved | unresolved_target | rate |
|---|---:|---:|---:|---:|
| `in supersession of` | 53 | 34 | 19 | 64.2% |
| `shall be substituted` | 51 | 1 | 50 | 2.0% |
| `stands amended` | 45 | 1 | 44 | 2.2% |
| `stands repealed` | 36 | 0 | 36 | **0%** |
| `hereby repealed` | 11 | 0 | 11 | **0%** |
| `in partial modification of` | 11 | 8 | 3 | 72.7% |
| `stands withdrawn` | 9 | 0 | 9 | **0%** |
| `is being modified accordingly` | 2 | 0 | 2 | 0% |
| `in supercession of` (sic) | 2 | 1 | 1 | 50.0% |

**175 of 220 prose matches (79.5%) rejected as `unresolved_target`.**

That number is the finding. `stands repealed`, `hereby repealed` and `stands
withdrawn` resolve at 0% — they describe repeal in the abstract without naming
a target, so on their own they are status signals, not edges. The two
phrasings that actually carry a target are `in supersession of` (64%) and `in
partial modification of` (73%).

The canonical rejection, working as intended:

> "**NBS- 5 stands withdrawn** as submission of NBS 1 has been made quarterly."
> — `6727`, repeated verbatim in `7393`

---

## Task 7 — commencement parser

`src/parse/commencement.py`, run by `src/parse/build_commencement.py` →
`data/parsed/commencement.jsonl`, questions in
`data/eval/commencement_questions.jsonl`.

`12848` parses to exactly the target structure:

```json
{
  "default": "issue_date",
  "default_effective_from": "2025-05-08",
  "overrides": [
    {"para": 6,  "effective_from": "2025-11-01"},
    {"para": 17, "effective_from": "2025-06-15"}
  ],
  "source": "commencement_heading"
}
```

Both hard rules implemented: `"come into force immediately"` → `issue_date`,
never null; dates are assigned **only** from the commencement sentence, never
by proximity. The default is computed after the override clauses are removed
from the sentence, otherwise "except for para 6 ... November 1, 2025" is read
as the whole instrument's date.

Corpus-wide (273 non-shell):

| commencement source | n |
|---|---:|
| no commencement clause → default to issue_date | 155 |
| first commencing sentence | 81 |
| under a `commencement` / `short title` heading | 37 |

| | n |
|---|---:|
| default resolves to issue_date | 225 |
| default is an explicit date | 48 |
| default null (page has no issue date at all) | 8 |
| documents with applied paragraph overrides | **1** |

### Recall check — is 1 document right?

Scanned every sentence mentioning a paragraph + a commencement verb + a year.
**4 candidates corpus-wide**, so 12848 really is close to unique. But two of the
others are genuine and are now flagged `commencement_complex` for review rather
than silently recorded as "no overrides":

- `12567`: "The above instructions, **other than paragraph 2C(a)**, shall come
  into force with immediate effect."
- `12256`: "These directions shall be effective from April 01, 2022, **subject
  to stipulations as at paragraphs 5.3 and 9.3**."
- `229`: "While the modified norms referred to in **paragraphs 2(1) and 2(6)**
  above shall come into effect immediately, those referred to in other
  paragraphs shall be deemed to have come into force **retrospectively with
  effect from January 31, 1998**." — compound paragraph references *and* a
  retrospective date. Also flagged `retrospective: true`; it is the corpus's
  worked example of CLAUDE.md §9's retrospective case.

5 documents carry the `commencement_complex` flag, of which 3 are genuine and 2
are false positives (prose mentions of "para 2.1.1"). It is a review marker,
not an assertion.

### Generated questions

6 in `data/eval/commencement_questions.jsonl`, all `verified: false` pending
human check, e.g.:

> "On 2025-10-02, did paragraph 6 of *Reserve Bank of India (Digital Lending)
> Directions, 2025* apply?" → **no** (para 6 only comes into effect 2025-11-01)

> "The rest of the Directions took effect on 2025-05-08. Did paragraph 6 apply
> on that date?" → **no** (deferred to 2025-11-01)

Each override yields a matched pair straddling its start date plus a trap at
the document's default date. The answer follows from the parsed structure, so
verification checks the parse rather than the answer.

---

## Task 8 — CLAUDE.md

Updated §3 (mutable/immutable split + retrieval rule), §4 (era-stratified
pilot), §6 (note D corrected — relationships are hyperlinked, plus the
annex-detection requirement and the list-gap caveat), §8 (new document and
chunk fields, date-field separation), §9 (commencement pointers, the two hard
rules, and the date traps found), §10 (four sources, new phrasings and
misspellings, target-resolution filter), §11 (all metrics split by tier and
era), §15 (47% quantified with the per-era table, two-tier chunking, PDF
shells).

---

## Open items

1. **`excluded.csv` still lists `455`.** Recommend removing that row — it is a
   complete circular, not a shell.
2. **`456` and `532`** — genuine list/page date disagreements on immutable
   circulars, need a hand-check to decide which side is right.
3. **`6892` and `8706`** — on the withdrawal list, no watermark on the page.
   Left for the Phase 2 hand-check as agreed.
4. **8 documents have no issue date on the page.** Left null deliberately.
   `231` has no header block at all.
5. **Tier B chunker not built** pending your read of the 52.7%.
