# RBI circular HTML structure — investigation notes

Findings from inspecting real files in `data/raw/circulars/`. No parser written
yet. Every class name and quoted string below is copied from an actual file.

Files inspected in depth: `12848` (Digital Lending Directions 2025), `12382`
(Guidelines on Digital Lending 2022), `12514` (Default Loss Guarantee 2023),
plus `12567` and `12304` picked at random, and `8173` (2013) for age contrast.

---

## 1. Page skeleton

Every page is the full RBI website chrome with the circular embedded in it.
The content sits in a single element:

```
html > body > form#form1 > div > div.container_12
  > div.grid_11.omega.right_blue_border#pnlDetails
    > div > div.text1#NotificationUser
      > div#example-min > div#doublescroll
        > table > table.tablebg > tr.tablecontent2 > td
          > table.td          <-- THE CONTENT CONTAINER
```

**`table.td` is the anchor.** There is exactly one per page. In 12848 the whole
page yields 45,246 chars of text; `table.td` yields 39,012. All 6,234 chars of
nav/footer junk fall outside it, so selecting `table.td` *is* the strip step —
no blocklist of nav classes needed.

`div#NotificationUser` (class `text1`) is a usable fallback anchor if `table.td`
is ever missing.

### Junk that sits outside `table.td`
Header nav (`Skip to main content`, `Change Language`, `हिंदी`, the whole
About Us / Notifications menu tree) and the footer (`© Reserve Bank of India.
All Rights Reserved.`, `Sitemap | Disclaimer`, `Website last updated date:
Sep 05, 2026`, browser-support line). There are also 10 `<script>` and 3
`<style>` tags per page, all outside the container.

---

## 2. Where each field lives

Inside `table.td`, the header is the first two or three `<p>` elements. Exact
markup from `12848.html`:

### RBI reference + department reference — **same `<p>`, split by `<br/>`**
```html
<p>
 RBI/2025-26/36
 <br/>
 DOR.STR.REC.19/21.07.001/2025-26
</p>
```
No class, no id. Both references are in one element. Splitting on the `<br/>`
is what separates them — `get_text()` alone will run them together as
`'RBI/2025-26/36 DOR.STR.REC.19/21.07.001/2025-26'`.

**This `<p>` is not always index 0** — see the repeal banner below, which is
inserted *above* it.

### Date — `<p align="right">`
```html
<p align="right">
 May 8, 2025
</p>
```
The `align="right"` attribute is the identifying feature. This is the **issue
date** only.

### Title — `<p align="center" class="head">`
```html
<p align="center" class="head">
 Reserve Bank of India (Digital Lending) Directions, 2025
</p>
```
In 12567 the title `<p class="head">` has **no** `align="center"`, so align is
not reliable; `class="head"` plus position is.

### Addressee and salutation — plain `<p>`, no class
`'All Commercial Banks, Primary (Urban) Co-operative Banks, ...'` then
`'Madam/ Sir,'` (12382), `'Madam/ Dear Sir,'` (12514), `'Madam/Dear Sir,'`
(12567), `'Dear Sir/ Madam,'` (12304), `'Dear Sirs,'` (8173). Punctuation and
word order vary; do not match this exactly.

### Clause headings — `<p class="head">` with an anchor
```html
<p class="head">
 <a id="1">
 </a>
 1. Preamble
</p>
```
**This is the clause-boundary signal.** In 12848 there are 40 of them and they
reproduce the document outline exactly: `1. Preamble`, `2. Short title and
commencement`, ... `30. Repeal provisions`, plus chapter headers
(`Chapter I: Preliminary`) and annex headers (`Annex III: ...`). The `<a id="N">`
anchor matches the clause number.

### Body text — plain `<p>` with no class
Everything between the title and the signature block.

### Body end — signature block
```
'Yours faithfully,'            (sometimes <p align="right">, e.g. 8173)
'(Vaibhav Chaturvedi) Chief General Manager'
```
Then footnotes. In 12514 a bare rule marks the transition:
`'_______________________________________________________________________________'`

### Footnotes — `<p class="footnote">` (**unreliable**)
```html
<p class="footnote">
 <sup><a id="FN13"></a>13</sup>
 It has been assumed that till date zero principal/interest have been received towards these loans.
</p>
```
Counter-example in `12514.html`: p[50] is
`'1 As defined under Para 2.3 of the Annex to the Circular on ...'` — a
footnote with **`class=None`**, while p[51]–p[53] in the same document do carry
`class="footnote"`. So the class catches most footnotes but not all. The
`______` rule and the leading `<sup>` are better boundary signals.

### Nested tables — `table.tablebg`
12848 has 4 inside `table.td`: the index, two data tables, and Annex III.

---

## 3. The repeal banner — TWO independent signals

This is the most important structural finding, and the wording-based approach
alone would miss most of it.

### Signal A — watermark image on the `table.td` style attribute

`12382.html` and `12514.html`:
```
<table align="center" border="0" class="td" width="100%"
  style="background: url(https://www.rbi.org.in/scripts/images/Withdrawn15072024.png);
         background-repeat: no-repeat;background-position: top;">
```
`12567.html` and `12304.html` use a different image and position:
```
background: url(https://www.rbi.org.in/scripts/images/Withdrawn04122025.jpg);
background-repeat: no-repeat;background-position: top;      (12567)
background-repeat: no-repeat;background-position: center;   (12304)
```
So: the marker is `images/Withdrawn<DDMMYYYY>.<ext>` in the `style` attribute of
`table.td`. The filename encodes the withdrawal batch date
(`15072024` = 15 July 2024, `04122025` = 4 December 2025), which is itself
useful metadata.

### Signal B — a red banner paragraph, inserted above the reference `<p>`

`12382.html` and `12514.html` (identical markup in both):
```html
<p>
 <span class="head" style="color: red">
  The Circular has been repealed. Please refer to
 </span>
 <a class="links" href="https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12848&amp;Mode=0" target="_blank">
  Reserve Bank of India (Digital Lending) Directions, 2025 dated May 8, 2025
 </a>
 .
</p>
```
Element: `span.head` with inline `style="color: red"`, followed by
`a.links` whose href contains **the replacing document's `Id`**.

### The two signals do not always co-occur

| doc | watermark | banner `<p>` | replacement link |
|---|---|---|---|
| 12382 | `Withdrawn15072024.png` | yes | `Id=12848` |
| 12514 | `Withdrawn15072024.png` | yes | `Id=12848` |
| 12567 | `Withdrawn04122025.jpg` | **no** | none |
| 12304 | `Withdrawn04122025.jpg` | **no** | none |
| 8173  | `Withdrawn04122025.jpg` | **no** | none |

12567 and 12304 are withdrawn — the watermark says so — but carry **no banner
text and no supersession wording anywhere in the document**. Their p[0] is the
RBI reference, not a repeal notice.

**Consequence:** detect repeal from the `style` attribute, not from wording.
Wording-based detection would have found 2 of the 5 files inspected.

---

## 4. Supersession is machine-readable in both directions

### Backward — repeal banner on the old document
`12382` and `12514` each link forward to `Id=12848`. That is a
`superseded_by` edge with a hard document id, no text parsing.

### Forward — `Annex III` on the new document
`12848.html` ends with
`'Annex III: List of circulars to be repealed with the issuance of these Directions'`
(`<p class="head">`) followed by a `table.tablebg`:

| S.No. | Circular No. | Date | Subject |
|---|---|---|---|
| 1. | RBI/2019-20/258 DOR(NBFC)(PD) CC.No.112/03.10.001/2019-20 | 24.06.2020 | Loans Sourced by Banks and NBFCs over Digital Lending Platforms: Adherence to Fair Practices Code and Outsourcing Guidelines |
| 2. | RBI/2022-23/111 DOR.CRE.REC .66/21.07.001/2022-23 | 02.09.2022 | Guidelines on Digital Lending |
| 3. | RBI/2023-24/41 DOR.CRE.REC .21/21.07.001/2023-24 | 08.06.2023 | Guidelines on Default Loss Guarantee (DLG) in Digital Lending |

**Every row's `Circular No.` cell is a hyperlink carrying the doc id:**
```
https://rbi.org.in/Scripts/NotificationUser.aspx?Id=11920&Mode=0
https://rbi.org.in/Scripts/NotificationUser.aspx?Id=12382&Mode=0
https://rbi.org.in/Scripts/NotificationUser.aspx?Id=12514&Mode=0
```

This matters for CLAUDE.md §6 note D, which assumed the replacement side had to
be reconstructed from Master Direction annexes with no "superseded by" column
available. For consolidating circulars it is available, structured, and
id-linked. `11920` is not in `pilot_ids.txt` — the annex reaches outside the
pilot set, so following these links is also a corpus-expansion mechanism.

Note two data-quality traps in the annex cells:
- **stray space inside the reference**: `DOR.CRE.REC .66/21.07.001/2022-23`
- **link text has no space between the two refs**:
  `RBI/2022-23/111DOR.CRE.REC .66/21.07.001/2022-23`

---

## 5. Supersession wording actually present

Exhaustive across the five inspected files. **`in supersession of` does not
appear in any of them.** Neither does `shall stand withdrawn`, `hereby
rescinds`, or `for the words ... shall be substituted`.

> Scope note: that is a statement about these five files only. Corpus-wide,
> `in supersession of` appears in 48 of 281 files — see §10. The five inspected
> here are all recent, and recent consolidating instruments express repeal
> through a structured annex instead of a supersession sentence.

### 12848.html
> `30. Repeal provisions` *(p[149], `class="head"`)*

> "i. With the issuance of these Directions, the instructions/guidelines
> contained in the circulars mentioned in the Annex - III issued by RBI **stand
> repealed**." *(p[150])*

> "ii. Notwithstanding the **repeal** under sub-para (i), anything done or any
> action taken or purported to have been done or taken, or any direction given
> or any proceeding taken or any penalty or fine imposed under the **repealed**
> enactments shall, insofar as it is not inconsistent with the provisions of
> these Directions, be deemed to have been done or taken under the
> corresponding provisions of these Directions." *(p[151])*

> "Annex III: List of circulars to be **repealed** with the issuance of these
> Directions" *(p[165])*

### 12382.html
> "The Circular **has been repealed**. Please refer to Reserve Bank of India
> (Digital Lending) Directions, 2025 dated May 8, 2025 ." *(banner, p[0])*

That is the only match in the file. The 2022 guidelines contain no supersession
language of their own.

### 12514.html
> "The Circular **has been repealed**. Please refer to Reserve Bank of India
> (Digital Lending) Directions, 2025 dated May 8, 2025 ." *(banner, p[0])*

Again the only match.

### 12567.html
None. No match for any supersession phrase anywhere in `table.td`.

### 12304.html
None. The closest is p[7], which is an amendment statement with no repeal verb:
> "3. The Master Direction – Non-Banking Financial Companies Acceptance of
> Public Deposits (Reserve Bank) Directions, 2016 **is being modified
> accordingly**."

`is being modified accordingly` is a phrasing not in the CLAUDE.md §10 list and
is worth adding — it signals a partial amendment to a Master Direction.

---

## 6. Effective dates in 12848

All three effective dates are in **one sentence**, in `p[9]`, under the heading
`2. Short title and commencement`. They are not distributed across the
paragraphs they govern.

> "ii. These Directions **shall come into force immediately** except for **para
> 6**, which **shall come into effect from November 1, 2025**, and **para 17**,
> which **shall come into effect from June 15, 2025**."

Resolving it:

| Scope | Effective from | How it is expressed |
|---|---|---|
| default (all other paras) | 2025-05-08 | `"come into force immediately"` — **no date literal**; must be resolved to the issue date |
| para 6 | 2025-11-01 | `"except for para 6, which shall come into effect from November 1, 2025"` |
| para 17 | 2025-06-15 | `"and para 17, which shall come into effect from June 15, 2025"` |

Cross-checking the headings confirms the targets:
- `6. RE-LSP arrangements involving multiple lenders` (p[32]) → 1 Nov 2025
- `17. Reporting of DLAs to RBI` (p[88]) → 15 June 2025

This matches CLAUDE.md §3 (multi-lender from 1 Nov, DLA reporting from 15 June).

**Implications for the date logic (CLAUDE.md §9):**
1. The commencement clause is a *pointer structure* — `except for para N, which
   ...` — not a date near the text it governs. Attaching dates by proximity
   gets this wrong: para 6's date sits ~23 paragraphs before para 6.
2. `"immediately"` has no date literal and must be resolved from the issue date.
3. The other 39 clauses inherit the default. Only 2 of 30 numbered paragraphs
   have their own date.

No other paragraph in 12848 matches any effective-date pattern.

---

## 7. Date formats seen so far

Three distinct formats, two of them inside the same document:

| Format | Example | Where |
|---|---|---|
| `Month D, YYYY` | `May 8, 2025` | 12848 header |
| `Month DD, YYYY` (zero-padded) | `September 02, 2022`, `June 08, 2023`, `May 02, 2022`, `November 16, 2023` | 12382, 12514, 12304, 12567 headers |
| `DD.MM.YYYY` | `24.06.2020`, `02.09.2022`, `08.06.2023` | 12848 Annex III table |

So the header date and the annex date in the *same file* use different formats.
`python-dateutil` handles the first two; `DD.MM.YYYY` needs `dayfirst=True` or
it will silently read `02.09.2022` as 9 February.

---

## 8. Character encoding

Files are clean UTF-8 (`<meta charset="utf-8" />`), no replacement characters.
Non-ASCII actually present in 12848: `’` U+2019 (43), `₹` U+20B9 (24),
`–` U+2013 (23), `‘` U+2018 (19), NBSP U+00A0 (13), `▼` U+25BC (8),
`“`/`”` U+201C/201D (7 each).

Normalise before regex matching — circular titles are quoted with curly quotes
(`‘Guidelines on Digital Lending’`), so a pattern written with `'` will not
match. `unicodedata.normalize("NFKC", ...)` plus NBSP → space is enough.

---

## 9. Consistency across all 281 files (Task 3)

Per-file results in `data/notes/structure_scan.csv`, `quality_scan.csv`,
`inplace_edits.csv`, `date_mismatch.csv`.

### One template family, three feature generations

All 281 pages share the same outer chrome and **all 281 have
`div#NotificationUser`**. But `table.td` is present in only **270 of 281**, and
the header features appear at different points in time. Classifying on the
three signals that matter to a parser:

| Template | Count | Definition |
|---|---:|---|
| A — modern | 132 | `table.td` + `p.head` clause headings + `RBI/YYYY-YY/N` ref |
| B1 | 69 | `table.td` + RBI ref, **no** `p.head` |
| B3 | 57 | `table.td` only — no `p.head`, no RBI ref |
| B2 | 12 | `table.td` + `p.head`, no RBI ref |
| C | 11 | **no `table.td`** — PDF-linked page |

### It correlates with age, sharply

| Era | n | table.td | p.head | RBI ref | right-aligned date | watermark | median body chars |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1998–2003 | 28 | 27 | **0** | **0** | **0** | 27 | 6,327 |
| 2004–2007 | 38 | 30 | **0** | 13 | 10 | 30 | 3,786 |
| 2008–2011 | 65 | 63 | **1** | 49 | 59 | 62 | 9,957 |
| 2012–2015 | 88 | 88 | 81 | 85 | 88 | 87 | 10,881 |
| 2016–2019 | 28 | 28 | 28 | 24 | 28 | 28 | 5,213 |
| 2020–2025 | 34 | 34 | 34 | 30 | 34 | 34 | 13,346 |

Three transitions, all datable:

1. **`RBI/YYYY-YY/N` reference numbering starts around 2004.** Zero of the 28
   pre-2004 documents carry one. They use a departmental notification number
   only, e.g. `Notification No. DFC. 119 /DG(SPT)-98 Dated January 31, 1998.`
2. **The `<p align="right">` date starts around 2004** and is universal from
   2012. Before that the date is inline in the reference line
   (`... Dated January 31, 1998.`).
3. **`class="head"` clause headings start in 2012.** Exactly one document
   before 2012 has any. This is the biggest parsing consequence: **the
   clause-boundary signal that clause-level chunking depends on does not exist
   for the 131 documents dated before 2012** — 47% of the pilot corpus.

Cross-era markup differences worth noting:

- Pre-2004 pages use **uppercase** align values (`align="CENTER"`,
  `align="JUSTIFY"`); modern pages use lowercase (`align="right"`).
- Pre-2004 pages open with a letterhead block:
  `'Reserve Bank of India Department of Financial Companies Central Office
  15, Netaji Subhas Road Post Box No. 571 Calcutta'`
- `<font>` tags appear only in older documents (20 in `2659`, 15 in `1149`,
  0 in every modern file).
- Some pre-2004 documents have **no header block at all** — `231.html` (1998)
  starts straight into `'Short title, commencement and applicability of the
  directions :'` with no reference, date, addressee or salutation.

### Repeal banners

| Signal | Count |
|---|---:|
| Withdrawn watermark in `table.td` style | **268 / 281 (95.4%)** |
| — `Withdrawn04122025.jpg` | 264 |
| — `Withdrawn15072024.png` | 4 |
| No watermark | 13 |
| Red banner paragraph with wording | **2** |
| Banner carrying a replacement `Id` link | **2** |

The watermark is near-universal because `pilot_targets.csv` was built *from* the
withdrawal lists — so this is not a base rate for RBI circulars generally, only
confirmation that the list and the pages agree 268 times out of 281.

**The 13 with no watermark are a ground-truth discrepancy**: they are on the
official withdrawal list but their pages carry no withdrawal marking. Examples:
`6892` (2011-12-26), `8706` (2014-01-23) — both have `style=None` on
`table.td`. Worth a hand-check during Phase 2 validation; they are either list
errors or pages RBI never stamped.

**Only 2 of 268 withdrawn pages state their replacement.** The banner-with-link
pattern that makes `12382 → 12848` free is rare. For the other 266 the
replacement has to come from the annex side (§4) or from the official list.

### Supersession language

**97 of 281 files (34.5%)** contain at least one supersession phrase. The other
184 are withdrawn with no textual trace of it.

| Phrase | Files | Total hits |
|---|---:|---:|
| `in supersession of` | 48 | 53 |
| `stands/stand repealed` | 36 | 36 |
| `stands amended` | **31** | — |
| `shall be substituted` | 25 | 51 |
| `superseded` | 13 | — |
| `are/is withdrawn` | 13 | 13 |
| `hereby rescinds/repeals` | 11 | 11 |
| `in partial modification of` | 9 | 11 |
| `stands withdrawn` | 9 | 9 |
| `superceded` (**misspelled**) | 9 | — |
| `supercession` (**misspelled**) | 2 | — |
| `is being modified accordingly` | 2 | — |

### Additions to the CLAUDE.md §10 pattern list

Four phrasings are missing from §10 and are common enough to matter:

1. **`stands amended`** — 31 files, the third-most-common phrase in the corpus
   and the main *partial amendment* verb. From `1080`:
   > "hereby directs that the said directions contained in Notification No. DFC.
   > 118 / DG (SPT)-98 dated January 31, 1998 **shall stand amended**, with
   > immediate effect, as follows, namely – In Paragraph 4, sub-paragraph (7)
   > **shall be substituted** by the following ..."

2. **`supercession` / `superceded`** — RBI's own misspellings, 11 files
   combined. From `45` (1999):
   > "7. The above instructions are issued **in supercession of** those
   > contained in our earlier circular IECD.No.26/08.12.01/96-97 dated April 15,
   > 1997."

   From `1289`:
   > "Accordingly, **in supercession of** the existing RBI norms, the following
   > norms will be applicable to restructuring /rescheduling / renegotiation of
   > the terms of agreement relating to infrastructure loans."

3. **`is being modified accordingly`** — 2 files, signals an amendment to a
   Master Direction. From `12304`:
   > "3. The Master Direction – Non-Banking Financial Companies Acceptance of
   > Public Deposits (Reserve Bank) Directions, 2016 **is being modified
   > accordingly**."

### A known false-positive class

`stands withdrawn` matches **return forms, not circulars**. From `6727`, and
repeated verbatim in `7393`:

> "**NBS- 5 stands withdrawn** as submission of NBS 1 has been made quarterly."

`NBS-5` is a regulatory return, not an instrument. Any regex on `stands
withdrawn` needs its object resolved before an edge is created — exactly the
case where the LLM pass must return `null` rather than guess.

### References are by notification number, not document id

Supersession sentences name their target in prose, never with an `Id=`:

> "... **in supersession of** the earlier directions contained in **Notification
> No.DFC.114/DG(SPT)-98 dated January 2, 1998** gives to every non-banking
> financial company the directions hereinafter specified." — `6574`

> "... **in partial modification of** **Notification No. DNBS. 193 dated DG
> (VL)-2007 dated February 22, 2007**, the Reserve Bank hereby notifies as
> follows" — `5867`

Resolving those to document ids is a fuzzy string-match against
`circular_number` in the withdrawal lists, and it is lossy:

- `DNBS. 193` (as written, with a space) → **0 matches**; `DNBS.193` → 1 match.
  Whitespace inside reference numbers must be stripped before matching.
- `DFC.114` → **0 matches** in the 10,090 combined DoR+DoS rows.
- `DNBS(PD).214` → **0 matches**.

Many supersession targets predate the withdrawal lists' coverage entirely, so
they can never be resolved to a node. This caps achievable recall in Phase 2 and
should be measured and reported rather than treated as extraction failure.

---

## 10. Data quality problems found

### PDF-only pages — 8 documents have no usable text

`table.td` is absent in exactly the 11 pages that are PDF-linked. Of those, 3
(`45`, `1149`, `2659`) still carry their full text in the surrounding markup.
The other **8 are content-free shells** whose entire body is a PDF link:

| doc | date | body |
|---|---|---|
| 1330 | 2008-06-02 | `'Notifications ( 375 kb ) Statement 3: Asset Quality'` — 51 chars |
| 2961 | 2006-07-01 | `'Notifications ( 583 kb ) Master Circular – Bank Finance to Non-Banking Financial Companies (NBFCs)'` — 100 |
| 2962, 2963, 2964, 2967 | 2006-07-01 | same shape, 125–139 chars |
| 2034 | 2004-11-13 | 206 chars |
| 455 | 2006-12-06 | 822 chars |

These must be excluded from the corpus or fetched as PDFs. They are the real
version of the "error page" check — and the file-size test cannot find them.

### The <10KB size check does not work on this site

**Zero of 281 files are under 10KB.** The smallest is 105KB (`2967`), median
119KB, largest 383KB. RBI's nav chrome alone is ~100KB, so a content-free shell
and a 40,000-word Master Direction differ by less than 4x in file size.

The working test is **extracted body length**, not file size. 16 files have
under 1,000 chars of body text inside the container; 8 of those are the PDF
shells above. The rest (`11567`, `11775`, `12304`, `12543`, `2891`, `3074`,
`5488`, `7`) are genuinely short circulars — real content, a paragraph or two.

### Undecoded Windows-1252 bytes in 4 old files

`fetch.py` uses `requests`' `r.text`, which guesses the encoding. Four pre-2002
files contain characters in the `U+0080–U+009F` C1 range, which is never valid
text — Windows-1252 punctuation decoded as Latin-1:

| doc | date | bad chars |
|---|---|---:|
| 7 | 1998-12-18 | 1 |
| 224 | 2000-01-13 | 2 |
| 225 | 2000-01-13 | 5 |
| 417 | 2001-06-27 | 6 |

In `7.html` the sequence reads `"...with immediate effect, as follows, namely
\x96 In In paragraph 3..."` — `\x96` is a Windows-1252 en-dash. 14 characters
across the whole corpus, so cosmetic, but it will corrupt any regex that spans
one. Fixable at parse time by remapping `U+0080–U+009F` through cp1252.

Modern files are clean UTF-8 (§8).

---

## 11. The corpus is 19% mutable documents — this contradicts a core assumption

CLAUDE.md §3 says to build on circulars because they are immutable, and to avoid
Master Directions because they are edited in place. **`pilot_ids.txt` contains
106 documents titled "Master Direction" or "Master Circular" (38%), and 53 of
the 281 (19%) carry in-place edit stamps.**

They are served from the same `NotificationUser.aspx?Id=` endpoint and are
structurally identical to circulars. The marker is a stack of update stamps in
the header, newest first. From `12030`:

> `RBI/2020-21/73 DOR.FIN.HFC.CC.No.120/03.10.136/2020-21 February 17, 2021`
> `(Updated as on July 17, 2025*) (Updated as on May 05, 2025*)`
> `(Updated as on February 27, 2025*) ...`

`12030` carries **20** such stamps. `11137` carries 10, `12550` 6.

| Marker | Files |
|---|---:|
| `Updated as on` | 53 |
| `as amended upto` / `up to` | 27 |
| `as amended from time to time` | 47 |

The 1998 file `1113.html` shows the oldest form of the same thing:
`'(AS AMENDED UPTO October 1, 2002)'` — a 1998 notification whose page reflects
2002 text.

**Consequence:** for these 53 documents the fetched HTML is *today's* text, not
the text as of the issue date. A point-in-time question answered from one of
them can be silently wrong in exactly the way this project exists to prevent.

Options, none free:

1. Exclude the 53 from the temporal corpus and use them only as current-state
   endpoints — closest to the CLAUDE.md §3 intent.
2. Keep them but set `effective_from` to the **latest** update stamp rather than
   the issue date, so they never claim to describe an earlier period.
3. Treat each update stamp as a version boundary with unknown text — record that
   a change happened on that date without being able to say what changed.

Decision needed before validity windows are built. Option 1 costs 53 of 281
documents but keeps the headline metric honest.

### Related: 35 documents have a CSV date that is not the page's date

Comparing `pilot_targets.csv:date_iso` against the date in each page header —
266 comparable, **231 match, 35 do not**. 21 of the 35 mismatches are in-place
edited documents, where **the CSV holds a later update date and the page holds
the original issue date**:

| doc | csv date | page date | update stamps |
|---|---|---|---:|
| 12030 | 2025-05-05 | **2021-02-17** | 20 |
| 11137 | 2017-11-09 | 2017-10-04 | 10 |
| 12550 | 2025-05-05 | **2023-10-19** | 6 |
| 12256 | 2024-10-10 | **2022-03-14** | 3 |
| 12267 | 2022-10-14 | 2022-04-01 | 3 |
| 12669 | 2025-04-23 | 2024-04-24 | 2 |
| 9824 | 2016-04-11 | 2015-07-01 | 2 |

`12030` is off by more than four years. Per CLAUDE.md §9 the pipeline keys on
the effective date and logs all three — here there is effectively a fourth date
(last update) currently sitting in the `date_iso` column of the ground-truth
file. Full list in `data/notes/date_mismatch.csv`.

---

## 12. Summary of what a parser will need

1. Anchor on `div#NotificationUser`, not `table.td` — 11 files lack the latter.
2. Detect and drop the 8 PDF-only shells by **body length**, not file size.
3. Branch on template generation: `p.head` exists only from 2012 (150 files);
   the other 131 need text-pattern clause detection or must be chunked
   differently, and that limitation should be measured, not hidden.
4. Split the reference `<p>` on `<br/>`; handle pre-2004 files that carry a
   departmental notification number and no `RBI/` reference at all.
5. Parse three date formats; `DD.MM.YYYY` needs `dayfirst=True`.
6. Read repeal from the `table.td` `style` watermark, not from wording.
7. Harvest the free supersession edges: banner `a.links` href (2 files) and
   annex-table hrefs (structured and id-linked).
8. Normalise NFKC, NBSP, and whitespace-inside-references before any regex.
9. Decide the in-place-edit question (§11) before building validity windows.
