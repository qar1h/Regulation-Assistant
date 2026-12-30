# Corrections

Running log of things we got wrong and fixed. Newest last.

Format: **symptom → how found → root cause → fix → docs affected.**

This file exists because a "things I got wrong" section is more persuasive than
a results table. Every entry below was a claim made confidently before it was
checked.

---

## C1 — Mojibake blamed on the fetcher

**Symptom.** 14 characters in the `U+0080–U+009F` C1 range across 4 pre-2002
documents. `7.html` read `"...as follows, namely \x96 In In paragraph 3..."`.
C1 codepoints are never valid text, so something had clearly gone wrong.

**How found.** Scanned every document body for the C1 range while profiling the
corpus.

**Wrong diagnosis (mine).** "`requests` guessed ISO-8859-1 for these old pages
and left Windows-1252 punctuation undecoded." Prescribed fix: set
`r.encoding = "utf-8"` with a cp1252 fallback, delete the 4 files, refetch.

**Why it was wrong.** Did the refetch — still 14 bad characters. Checked the
bytes on the wire:

```
Content-Type: text/html; charset=utf-8
raw bytes:  b'immediate effect, as follows, namely \xc2\x96</P>...'
whole document valid UTF-8: YES
```

`\xc2\x96` is the correct UTF-8 encoding of U+0096. The header declares UTF-8
and the document decodes cleanly. `requests` was right all along.

**Root cause.** RBI's own content store. cp1252 punctuation was encoded a
second time as if the bytes were codepoints, upstream of us. It is bad data,
not bad decoding — no fetch strategy can fix it.

**Fix.** Repair at parse time. `src/parse/normalize.py:repair_mojibake()` maps
the C1 range back through cp1252.

| doc | before | after |
|---|---|---|
| 7 | `namely \x96 In In paragraph 3` | `namely – In In paragraph 3` |
| 225 | `` `public deposit\x92. `` | `` `public deposit’. `` |
| 417 | `such \x91Trading Books\x92` | `such ‘Trading Books’` |

**14 → 0.** The `fetch.py` encoding change was kept — explicit decoding is
better practice — but it is not what fixed this.

**Docs affected:** 7, 224, 225, 417.

**Lesson.** Check the bytes before blaming the client. "The library guessed
wrong" is a comfortable explanation that costs nothing to verify.

---

## C2 — Doc 455 wrongly classified as a content-free PDF shell

**Symptom.** 455 appeared in the list of 8 "PDF shells" to exclude from the
corpus.

**How found.** Reading the full body before writing `excluded.csv`, rather than
trusting the earlier classification.

**Root cause.** The classifier was `body starts with "Notifications ( N kb )"
AND body_length < 1000`. 455 satisfies both but is a **complete circular** —
reference, addressee, salutation, body, signature, all in 819 characters:

> "Notifications ( 5 kb ) Priority Sector Lending Scheme for financing
> Agriclinics and Agribusiness Centres **RPCD.PLFS.BC.No. 18 /05.02.02/2001-02
> August 31, 2001** The Chairman/Managing Director/ Chief Executive Officer All
> Scheduled Commercial Banks (excluding RRBs) **Dear Sir** ... **It has been
> decided that** finance granted under the Scheme ... **Yours faithfully Sd/-
> (Smt. Vani Sharma) Chief General Manager**"

Body length is not a signal for shellness. It correlates with it, which is why
the mistake survived a first look.

**Fix.** Replaced the length threshold with **circular apparatus** detection —
salutation, closing, signature block, or characteristic opening phrasing
(`in exercise of`, `it has been decided`, `please refer`), or two or more
sentences. Recorded as `pdf_shell_reason` so every decision is auditable rather
than a bare boolean.

Hand-checked all 7 remaining candidates. All are genuinely title-only, e.g.
`1330`: `'Notifications ( 375 kb ) Statement 3: Asset Quality'` (51 chars).
The new classifier also correctly rescues 3 more documents that carry a PDF
link alongside full text: **45, 1149, 2659**.

**Docs affected:** 455 (restored), 45, 1149, 2659 (never excluded but now
correctly reasoned about).

**Lesson.** A threshold that works on the sample is not a signal. Ask what the
category actually *is* — here, "has no circular in it" — and test that.

---

## C3 — "13 documents on the withdrawal list have no watermark"

**Symptom.** Reported 13 documents as list/page disagreements about withdrawal
status — a claim about RBI's data quality.

**How found.** Scanning watermark filenames for Task 1c and cross-tabulating
against the container type.

**Root cause.** The withdrawal watermark is a `background:url(...)` on the
`table.td` element. **10 of the 13 have no `table.td` at all**, so there is no
element to carry the style. Their lack of a watermark is a structural artefact
of the page type, not evidence that RBI failed to mark them.

**Fix.** Count only documents that have a `table.td` and still lack a
watermark. **13 → 2:** `6892` (2011-12-26) and `8706` (2014-01-23). Both are in
`pilot_40.csv` for the Phase 2 hand-check.

**Docs affected:** 11 wrongly counted; 6892 and 8706 remain genuine.

**Lesson.** Absence of a marker is only evidence when the marker *could* have
been present. Condition on that before counting.

---

## C4 — `dated <date>` captured from a cross-reference

**This is the most important bug found so far.** It produces confident,
well-formed, wrong answers — the exact failure this project exists to prevent.
It does not throw, it does not look odd in the output, and the resulting date is
plausible.

**Symptom.** Doc 7 was assigned issue date 1997-04-30 against a withdrawal-list
date of 1998-12-18. Doc 229 was assigned 1998-01-31 against 1999-01-21.

**How found.** The Task 3 check — comparing `withdrawal_list_date` against
`issue_date` and asking specifically whether mismatches on **immutable**
documents could be explained. They could not, so they were bugs by construction.
The hypothesis-driven check found these; eyeballing the dates would not have.

**Root cause.** The pre-2004 fallback rule searched the first 400 characters of
the body for `dated <date>`. In these documents that string belongs to a
**different circular** — the one being amended:

> doc 7: "...hereby directs that the directions contained in **Notification
> No.DFC.117/DG(SPT)/98 dated January 2,1998** stand amended, with immediate
> effect, as follows, namely –"

> doc 229: "**Please refer to** the Notification No.DFC.119/DG (SPT)-98 **dated
> January 31, 1998** in terms of which Prudential Norms Directions were issued
> to NBFCs and RNBCs for mandatory compliance."

An amending circular almost always names the amended circular's date in its
opening sentence. So the rule was, in effect, systematically picking up the
*predecessor's* date — precisely inverted for the temporal task.

**Fix.** Anchor the rule to the **start of a paragraph** (`re.match`, not
`re.search`), so only a genuine letterhead line matches:

```
Notification No. DFC. 119 /DG(SPT)-98 Dated January 31, 1998.   <- letterhead, accepted
...contained in Notification No.DFC.117/... dated January 2,1998 <- mid-sentence, rejected
```

Both documents now correctly return **null**. A null is the right answer: the
page carries no issue date of its own. Generalised further — see C7.

**Docs affected:** 7, 229 directly. Regression-tested in
`tests/test_date_guard.py`.

**Lesson.** A null is a better answer than a plausible wrong one. Any rule that
reads a date out of running prose is reading someone else's date.

---

## C5 — Table of Contents mistaken for a repeal annex

**Symptom.** `annex_link` produced 631 candidate edges, with doc 9913 alone
contributing 64 — implausible for a repeal annex.

**How found.** Sorting extracted edges by producing document and looking at the
biggest producer instead of accepting the aggregate.

**Root cause.** Annex detection accumulated up to 6 preceding paragraphs into
one string and tested that blob for `annex|repeal|withdraw|list of circulars`.
Unrelated text several paragraphs away satisfied the test. 9913's matched table
was headed `Para No | Particulars` — a Table of Contents, whose entries are also
`Id=` hyperlinks.

**Fix.** Two conditions, both required:
1. the table's header row must name a circular/notification column
   (`circular no.`, `notification no.`, `ref no.`);
2. the **nearest** preceding heading, tested individually rather than as a
   concatenated blob, must mention repeal/annex/list of circulars.

Verified after the fix: `12848 → [11920, 12382, 12514]`, exactly right;
9913 now resolves to its genuine `List of Circulars` annex.

**Docs affected:** 9913 (64 false edges), 4 documents dropped from the
annex-link set overall (50 → 46).

**Lesson.** Check the extremes of a distribution, not just its total. The
aggregate looked fine.

---

## C6 — Four documents fetched from the wrong endpoint  ← corpus integrity

**Symptom.** Doc 455's extracted body was about "Priority Sector Lending Scheme
for financing Agriclinics", while `pilot_targets.csv` titled it "Non-Banking
Financial Companies Acceptance of Public Deposits (Reserve Bank) Directions".
Two unrelated documents.

**How found.** Task 1d — verifying that body extraction actually worked for the
11 documents with no `table.td`, rather than assuming it had. The bodies
extracted fine; the **titles** did not match, which is what exposed it.

**Root cause.** `fetch.py` constructs every URL as
`NotificationUser.aspx?Id=<n>`. But 4 rows in `pilot_targets.csv` carry a
different canonical URL:

```
https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=455
```

**The Id spaces of the two endpoints are not shared.**
`bs_viewcontent.aspx?Id=455` and `NotificationUser.aspx?Id=455` are different
documents. We fetched, parsed, dated and classified the wrong circular for all
four, with no error anywhere.

Verified by fetching the correct endpoint:

```
bs_viewcontent.aspx?Id=455 -> 'RESERVE BANK OF INDIA DEPARTMENT OF NON-BANKING
  SUPERVISION ... Notification No. DNBS. 189 / CGM(PK)-2006 December 06, 2006'
```

which matches the list row exactly (`Notification No.DNBS.189/CGM(PK)-2006`,
2006-12-06).

**Fix.** `src/collect/refetch_by_url.py` — fetch using the URL the list
actually gives, not a constructed one. Refetched all 4.

**This retracts a previous finding.** Doc **456** was reported last session as
one of two "real bugs on immutable circulars" — a 1941-day list/page
disagreement presented as evidence of RBI data-quality problems. It was our
fetch bug. After refetching:

| doc | issue_date before | after | list date | verdict |
|---|---|---|---|---|
| 455 | 2001-08-31 | **2006-12-06** | 2006-12-06 | now matches |
| 456 | 2001-08-13 | **2006-12-06** | 2006-12-06 | **retracted, not a bug** |
| 1149 | *none* | **2008-01-24** | 2008-01-24 | now matches |
| 1330 | *none* | *none* | 2008-06-02 | body 51 → 23,614 chars |

1330 was also wrongly on the PDF-shell list for the same reason — the page we
had was a stub; the real document is 23,614 characters. **Shell count 8 → 6.**

Immutable date-mismatch rate falls from 2.7% to **0.7%** (1 document, 532).

**Docs affected:** 455, 456, 1149, 1330.

**Lesson.** Two of the three signals we had — extracted body and extracted date
— looked perfectly healthy. Only the *third* (title vs list title) disagreed.
Cross-field consistency checks catch what per-field validation cannot. Also:
never reconstruct an identifier you were given verbatim.

---

## C7 — Generalising the C4 date guard: it caught nothing more

**What was asked.** Generalise C4 into a rule — reject a date if it sits within
N tokens of a circular reference that is not the document's own — tune N, run
corpus-wide, and report how many ADDITIONAL documents it catches. If it catches
more, the bug was wider than we thought.

**Implemented.** `date_is_foreign()` in `src/parse/extract_html.py`, applied to
every rule that reads a date out of running prose.

**Result: zero additional documents, at every N tried.**

| N (tokens) | documents changed | rescued | harmed |
|---:|---:|---:|---:|
| 0, 4, 8, 12, 20, 30, 50 | **0** | 0 | 0 |

**Why.** The guard has almost no surface on this corpus. Of the four extraction
rules, three cannot express the bug and the fourth is already anchored:

| rule | docs | can it capture a foreign date? |
|---|---:|---|
| `p[align=right]` | 249 | no — the paragraph *is* the date |
| `date-only-paragraph` | 8 | no — same |
| `letterhead-dated` | 8 | anchored to paragraph start since C4 |
| `date-beside-ref` | **0** | yes, but it never fires |

`date-beside-ref` is the only rule with the failure shape, and no document in
the corpus reaches it.

**So the bug was NARROWER than feared, not wider.** It lived entirely in the
pre-2004 letterhead fallback, which the anchoring fix closed. Reporting this as
a null result rather than quietly keeping the guard and implying it did
something.

The guard is retained as a second line of defence for corpus expansion — the
NBFC widening will add documents that do reach `date-beside-ref` — but it is
currently inert, and it must not be credited with the C4 fix.

**One thing it did catch, in the wrong direction:** the first version of the
guard rejected doc 632's valid letterhead date, because in
`Notification No. DNBS.157/CGM(CSM)-2002 dated April 22, 2002` the adjacent
reference IS the document's own. Excluded that rule from the guard, and pinned
632 in the regression test so the mistake cannot come back.

**Regression test:** `tests/test_date_guard.py` pins docs 7 and 229 to `None`
(with the old wrong dates recorded so a regression is named, not just failed),
plus five positive controls — 45, 632, 5322, 12225, 12848 — so tightening the
guard cannot silently cost coverage.

---

## C8 — Target search looked only forward, halving prose recall

**Symptom.** `stands amended` — the corpus's third-commonest supersession
phrase, 47 matches — resolved to a target in **1 case (2.1%)**. Implausible.

**How found.** Splitting phrasings into EDGE and STATUS signals (Task 3) and
looking at the per-phrase table instead of the aggregate. `stands amended` was
classified EDGE, so a near-zero resolution rate was a contradiction rather than
an expected outcome.

**Root cause.** The extractor searched a 320-character window **after** each
phrase for the target reference. For `in supersession of` that is right — the
target follows. For `stands amended` the target **precedes** it:

> "...hereby directs that the directions contained in **Notification
> No.DFC.117/DG(SPT)/98 dated January 2,1998** stand amended with immediate
> effect, as follows, namely –"

> "...that directions contained in **Notification DFC(COC) No. 108/ED(JRP)-97
> dated April 30, 1997** stand amended with immediate effect as under :"

The reference is always there. We were looking the wrong way.

**Fix.** Per-phrase search direction (`DIRECTION` in
`src/graph/extract_relations.py`): `after` for `in supersession of`,
`in partial modification of`, `in supercession of`; `before` for
`stands amended`, `stands superseded`, `is being modified accordingly`. The
backward search takes the **nearest** preceding reference and rejects the
document's own reference — the same guard as C4, for the same reason.

| | before | after |
|---|---:|---:|
| `stands amended` resolution | 2.1% | **93.6%** |
| EDGE-signal resolution overall | 38.3% | **75.7%** |
| agreement with official list (EDGE) | 13.6% | 35.6% |

**Lesson.** Same family as C4: text near a phrase belongs to whichever document
the *sentence* is about, and which side it sits on is part of the grammar, not
an implementation detail. Both bugs were found by noticing a number that
contradicted a structural expectation, not by reading output.

---

## C9 — "conflicting_replacement" counted normal history as disagreement

**Symptom.** The first run of `build_relationships.py` flagged **113 of 250**
relationships as `conflicting_replacement` — 45%. That would mean the sources
contradict each other constantly.

**How found.** Printing the conflicts instead of the count. They looked like
this:

```
superseded 45 -> candidates [4294, 5064]
superseded ref:... -> candidates [224, 532, 632, 706, 883, 1173, 3619, ...]
```

Twenty-one "conflicting" replacements for one circular is not a data conflict;
it is a list of every Master Circular that ever consolidated it.

**Root cause.** Relationships were grouped by the **superseded** document, and
any second superseding document was called a conflict. But a circular being
superseded more than once is normal: successive annual Master Circulars each
re-consolidate the same older material, and a base Direction is amended many
times across its life. Both are history, and the temporal graph *needs* them.

**Fix.** One relationship per **(superseded, superseding) pair**. Multiplicity
is recorded as `n_superseding_candidates` — information, not a warning. A
genuine conflict now requires two **id-bearing** sources (`annex_link`,
`banner_link`) naming different replacements for the same circular, since those
are the only sources precise enough to actually contradict each other.

**Result: 646 relationships, 0 genuine conflicts, 307 (47.5%) flagged
`absent_from_official_list`.**

**Lesson.** Before calling something a contradiction, check that the domain
forbids it. Here the domain positively requires it.

---

## C10 — A stale claim survived the corpus fix

**Symptom.** `findings.md` F3 listed doc 456 as carrying a dual Gregorian/Saka
header, `August 13, 2001 Shravana 22, ,1923(S)`, offered as a date-parsing
trap.

**How found.** Re-reading F3 after writing it, and noticing that 456 was one of
the four documents refetched from the correct endpoint in C6. The claim had
been made against the copy we no longer hold.

**Root cause.** The Saka header belonged to `NotificationUser.aspx?Id=456` —
the wrong document. The real 456 (`bs_viewcontent.aspx?Id=456`) reads
`Notification No. DNBS. 190 / CGM(PK)-2006 December 06, 2006`, with no Indian
calendar date at all.

Swept all 281 documents for Indian-calendar month names (Shravana, Chaitra,
Vaisakha, Asadha, ...): **zero hits**. The corpus contains no dual-calendar
dates, and the parser never needed to handle them.

**Fix.** F3 amended to state the withdrawal explicitly rather than quietly
deleting the row.

**Lesson.** A corpus fix invalidates every claim derived from the old copy,
including incidental ones noticed in passing. C6 corrected the headline finding
(456's date mismatch) but this second, smaller claim rode along unexamined for
one more pass. After changing source data, re-verify *everything* that touched
it — not just the finding that prompted the change.

---

## C11 — Departmental reference format changed in Nov 2025; regex returned null

**Symptom.** Parsing the 13 live Master Directions, `dept_ref` was null for 12
of 13 — despite the reference being plainly present in the header.

**How found.** Checking extraction coverage field by field on the new set
rather than assuming the existing parser transferred. The `rbi_ref` field was
13/13, which is what made the `dept_ref` gap conspicuous.

**Root cause.** Two changes in the Nov-2025 reference format, either of which
alone defeated the pattern:

1. **Hyphens replaced dots** in the middle segment.
   old `DOR.STR.REC.19/21.07.001/2025-26` — new `DOR.CRE.REC.73/07-01-001/2025-26`
   The regex required `[\d.]+` there.
2. **`No.` is now often absent.** `DOR.CRE.REC.73/...` versus
   `DOR.CRE.REC.NO.266/...`. The regex required an `N`.

**Fix.** Allow `[\d.\-]+` in the middle segment and make `No.` optional.

| | before | after |
|---|---:|---:|
| 13 live Directions | 1/13 | **13/13** |
| 281 withdrawn corpus | 233/281 | **256/281** |

The 281 gain was unintended and is a second finding: 23 older documents were
also failing on the optional-`No.` half, silently, since the parser was written.

**Follow-on.** Three of the newly matched refs absorbed a leading document-type
word (`CIRCULARDNBS(PD).CC68/...`, `MASTERDIRECTIONDNBS.PPD.03/...`). Stripped
in `normalize_ref()` so the normalised form is comparable against the
withdrawal lists.

**Docs affected:** all 13 live; 29 of the 281 changed value, 23 from null.

**Lesson.** A format that has been stable for twenty years can change in one
circular. The parser was written against pre-2025 references and silently
returned null rather than failing — the same shape as C6, where the wrong
document produced healthy-looking fields. Per-field coverage counts on any
newly added set catch this; nothing else does.

---

## C12 — RETRACTION: "the old version is gone from the website"

**Not my claim — it was in CLAUDE.md §3 from the start**, and it was the
justification for the entire circulars-only design. Recorded here because the
log is about what the project got wrong, not about who wrote it.

**The claim.** *"Master Directions are edited in place ... The old version is
gone from the website."* Therefore: build the corpus on circulars, use Master
Directions only as a current-state endpoint.

**How found.** Parsing the 13 live Master Directions and reading their header
paragraphs, rather than only the fields the parser extracts. Paragraph 2 of
13156 is:

```html
<p align="right">
  <a class="links" href="NotificationPreVersion.aspx?id=13156" target="_blank">
    Previous Versions</a>
</p>
```

**Root cause of the error.** The 281-document corpus was built entirely from
the withdrawal lists, so every document in it is withdrawn — and for withdrawn
documents the claim is *true*. The assumption was formed on a sample that could
not falsify it. No live document had ever been fetched.

**What is actually the case.** `NotificationPreVersion.aspx?id=<N>` lists dated
versions, each separately addressable:

```
?id=13156&Histid=19    Updated as on Nov 28, 2025
?id=13156&Histid=142   Updated as on Apr 01, 2026
?id=13156&Histid=198   Updated as on Jun 23, 2026
?id=13156&Histid=214   Updated as on Jul 01, 2026
```

Present on 10 of the 13 live Directions — exactly the 10 carrying update
stamps. The 3 without have never been revised.

**The limit, which matters as much as the finding.** The archive is
**live-only**. Withdrawn documents lose it:

```
NotificationPreVersion.aspx?id=12030  ->  "No Master Directions - Privious Version Found."
NotificationPreVersion.aspx?id=12848  ->  "No Master Directions - Privious Version Found."
```

(RBI's own typo, "Privious".) `12030` has **20** update stamps and none of
those 20 versions is retrievable. **0 of 281** withdrawn documents have an
archive. So the original claim is true for the historical corpus and false for
the live one — the opposite of useful, since history is what the project needs.

**Consequence for the worked example.** `12848` has neither update stamps nor
an archive link: it was never revised, so our copy **is** the 8 May 2025 text
and the three-effective-dates commencement parsing is attached to the right
text. The risk flagged in F7 does not materialise.

**Fix.** §3 rewritten: the false sentence retracted in place, and the
mutability rule changed to two pieces of evidence — update stamps, or a
Previous Versions link. The title test is gone.

| corpus | old rule | new rule |
|---|---|---|
| 281 withdrawn | 123 mutable / 158 immutable | **62 / 219** |
| 13 live (detected) | 0 by title, 10 by stamps | **10 by both signals, agreeing exactly** |

61 documents reclassified mutable → immutable, every one of them by the dropped
title test.

**Lesson.** An assumption that cannot be falsified by the data you have is not
a finding, it is an untested premise — and it should be labelled as one until a
sample that *could* falsify it has been looked at. Thirteen documents from
outside the original sampling frame overturned a design decision that had stood
through four phases.

---

## C13 — C11's wider reference pattern gave doc 419 another circular's date

**Symptom.** Doc 419 had `issue_date: 2000-10-10`. Its own header reads
`June 27, 2001`.

**How found.** The audit of 20 December 2026. No test covered 419.

**Root cause.** C11 made `No.` optional in the department-reference pattern.
Paragraph 7 of 419 cites *another* circular (IECD. 3, dated October 10, 2000),
and the wider pattern matched that citation. The rule "a date on the same line
as the reference" ran before the rule that reads the document's own letterhead,
so the cited circular's date won. This is C4 again, through a new door.

**Fix.** The letterhead is read first, and a reference only counts when the
paragraph *starts* with it. Mid-sentence, it is a citation.

**The same check over all 281 documents.** 419 was the only document with this
error. Comparing every date with its page found two other faults:

- Dates printed with no space after the comma (`30,2013`) were
  read as a decimal, and the missing year was filled with the *current* one.
  Doc 8985's revision date was 2026-05-25; the page says 2015-05-25.
- Four documents print their date outside any `<p>`, so it was never seen:
  1281 (2003-07-31), 3543 (2007-05-21), 4845 (2009-02-18), 4860 (2009-03-02).

**Still null, correctly.** 7, 8, 228, 229, 231 and 1330 print no date of their
own. 1330 is a draft dated "June _, 2008". Nothing was filled in from the list.

**Docs affected:** 419, 8985, 1281, 3543, 4845, 4860.

**Lesson.** C11 was checked by counting how many nulls it filled. A pattern
that matches more also matches more wrongly, and only comparing values shows
that.

---

## C14 — 18% of the corpus text was missing from the chunks

**Symptom.** 131 chunks ended at exactly 4,000 characters, mid-sentence.

**How found.** The audit found the cut. Measuring it found a larger loss: the
chunks held 3,789,021 of 4,640,431 non-space characters (81.65%), with 167,348
words missing across 212 documents.

**Root cause.** Four separate losses, none of which raised an error:

1. Clauses were cut at 4,000 characters and the rest discarded.
2. Text before the first clause heading was dropped.
3. A heading followed directly by another heading was dropped.
4. Only `<p>` text was read, so tables, lists and bare text were lost.

**Fix.** The chunker now walks every string in the document once, in order. A
clause over 4,000 characters is split into parts (`12848::clau-34.1`, `.2`),
each repeating up to 200 characters of the one before. `part_index`, `n_parts`
and `overlap_chars` record this, so the repeated text can be removed exactly.

| | before | after |
|---|---:|---:|
| chunks | 8,046 | 8,478 (8,238 clauses; 159 of them split into 399 parts) |
| non-space characters kept | 81.65% | **100%** |
| cut chunks | 131 | **0** |

Boundary detection still runs on the same input, so the confidence tiers did
not move: 144 structural, 66 detected, 65 none.

**Docs affected:** 212.

**Lesson.** Chunk counts and tier counts both looked healthy. Nobody had
compared the text going in with the text coming out.

---

## C15 — C6's wrong URLs were still being written to every record

**Symptom.** 455, 456, 1149 and 1330 carried
`NotificationUser.aspx?Id=<n>`, which opens a different circular.

**Root cause.** C6 fixed the *fetch*. `parse_document` still rebuilt the URL
from the id, so the text was right and the citation was wrong.

**Fix.** The URL is the one the official list gives. It is never constructed;
with no source it is null. Each saved page also names its own endpoint and id
in its form action, and `url_verified` records whether the two agree: true for
all 281 withdrawn and 13 live documents.

The four corrected URLs (`bs_viewcontent.aspx?Id=<n>`) were also opened live on
21 December 2026. All four returned the expected endpoint and id, with text
identical to the saved copy.

**Docs affected:** 455, 456, 1149, 1330. Some other URLs changed in form only
(host, `#anchor`, parameter order), because they now match the list exactly.

**Lesson.** C6 recorded the rule "never rebuild a URL from the id" and one
module went on doing it. A rule needs a test, not only a note.
`data/lists/fetch.py` still builds URLs from ids and should not be used for
these four.

---

## C16 — Most parsed "effective dates" belonged to something else

**Symptom.** The audit reported that 281 of 646 relationships used the issue
date although a different effective date had been parsed, and recommended
copying the parsed dates across.

**That recommendation was wrong, and following it would have damaged good
data.** Most of the parsed dates were the error:

- 9913 was given 2007-09-01, from a sentence about reporting bond trades
- 8368 was given a date in 2026
- Master Circulars were given the commencement date of older Directions that
  they reprint

**Root cause.** The parser took the first "with effect from <date>" anywhere in
the document. That phrase usually concerns one provision, another law, or
history.

**Fix.** A sentence now has to be about the instrument itself ("These
Directions shall come into force ..."). Other dates are kept in
`dated_mentions` and are not applied. `effective_date_status` says how each
default is known:

| status | docs | meaning |
|---|---:|---|
| `stated` | 91 | the document says so |
| `assumed_issue_date` | 119 | it says nothing; the issue date is our default |
| `restated` | 55 | the commencement printed in it belongs to older Directions |
| `issue_date_unknown` | 5 | resolves to an issue date the page lacks |
| `multiple` | 3 | more than one date (229, 630, 1699) |
| `unparsed_clause` | 1 | has a clause we cannot resolve (225) |
| `publication_date_unknown` | 1 | effective on publication, date not shown (12669) |

49 documents' default date changed. Relationships now take `effective_from`
from this parse; five changed: 419 and 632 (one each) and 1281 (three, which
were null).

**What remains uncertain.** Only `stated` establishes a date. That covers
**59 of 646 relationships**; the other 587 are labelled with the reason.

**Docs affected:** 49 documents, 5 relationships.

**Lesson.** When two fields disagree, the disagreement does not say which one is
wrong. The audit assumed the more specific-looking value was right.

---

## C17 — Chunks were never rebuilt after the mutability rule changed

**Symptom.** 2,006 chunks in 56 documents had a `mutable` value that differed
from their own document's.

**Root cause.** C12 changed the mutability rule and `documents.jsonl` was
rebuilt. `chunks.jsonl` was not. Every test read one file or the other, so all
of them passed.

**Fix.** Chunks rebuilt: **0** mismatches.
`tests/test_rebuild_consistency.py` compares chunks and relationships with
their documents, and reruns the builders to check that the saved files are what
the current code produces.

**Docs affected:** 56.

**Found while checking, not fixed.** `data/graph/candidate_edges.jsonl` has also
been out of date since C11. 129 `target_ref` strings differ by a leading word
such as `NOTIFICATION`. Refreshing it would move five relationships from absent
to present on the official list (311 to 306).

**Lesson.** A change to a rule is finished when everything derived from it has
been rebuilt.

---

## C18 — 511 of 646 "supersessions" were lists of consolidated circulars

**Symptom.** Every one of the 646 relationships was labelled `superseded`.

**How found.** Reading the heading and sentence behind each one:

| what the source says | records |
|---|---:|
| "List of Circulars" / "Consolidated in the Master Circular" | 511 |
| annex headed as repealed (10622, 12669, 12848) | 51 |
| amendment ("stands amended", "in partial modification of") | 49 |
| "in supersession of", reprinted from an older Direction | 31 |
| "in supersession of", the document's own statement | 4 |

At most 55 of 646 were this document replacing that one.

**Root cause.** The extractor recorded which phrase or annex it had matched,
and the builder dropped that distinction.

**Fix.** Each relationship now has a `relation_type` (`replaces`,
`partially_withdraws`, `amends`, `consolidates`), a `scope`, and an
`attribution` (`direct` or `reprinted`). `closes_superseded` is true only for a
direct replacement of the whole document. `closing_date` is filled only when
the source also states the date.

**Docs affected:** all relationships. No pair was removed for this reason.

**Lesson.** The annex was near-100% precise about *which* circulars it names.
That was reported as precision about what happened to them.

---

## C19 — "Absent from the official list" often meant "punctuated differently"

**Symptom.** C17 found `candidate_edges.jsonl` stale, and said a refresh would
move five relationships from absent to present on the official list.

**The five.** 5867 → DNBS.193, 6125 → DNBS.192, 6125 → DNBS.193,
6857 → DNBS.193, 8368 → DNBS.193.

A fresh run changed 129 `target_ref` strings and nothing else. RBI's list does
hold both notifications, dated 22 February 2007, with matching titles and no
document id. So the refresh is right about the **label**. It adds no
relationship, and all five are amendments, not replacements. In 6125 RBI prints
192 as "1920"; its title, date and signatory identify it as 192.

**Root cause.** References were compared as strings. `DFC.118/DG(SPT)-98` was
"on the list" while `DFC.118/DG(SPT)/98` was "absent".

**Fix.** `src/graph/refs.py` compares the parts of a reference (number, officer
or department, file, year). When both sides give a date, the dates must agree.
50 labels moved from absent to present, these five among them. None moved the
other way. (The first version moved 51. The extra one, 4071, was a false match
with another circular of the same number; see C21.)

**Docs affected:** 50 relationships' list labels, no relationship itself.

**Lesson.** A failed lookup is evidence about the lookup first.

---

## C20 — A notification that superseded itself, and 24 relationships missed

**Symptom.** 4494 was recorded as superseding its own notification number.

**Root cause.** The search took the nearest reference to "in supersession of",
which was the document's own. The one it supersedes is DFC.117.

**Fix.** The self-reference is gone and a document's own number is rejected.
Checking for the opposite error found 24 relationships that RBI states and the
extractor missed:

- 8 annual Bank Finance circulars under "Previous guidelines superceded" (sic)
- 6 rows of repeal annexes that carry no hyperlink (10621: 1, 10622: 2,
  12704: 3)
- 10 sentences no pattern covers, such as "the Directions ... shall stand
  repealed" with the target named by number or title

The sentences were read by hand and are in
`data/graph/reviewed_relationships.jsonl` with their quotations, plus two that
confirm annex rows. The build fails if a quotation is not in the saved page.

**646 − 1 + 24 = 669.** The expected count in `test_rebuild_consistency.py` was
changed from 646 to 669, by type, for this reason only.

**Docs affected:** 4494 and the 24.

---

## C21 — Three mistakes made during this repair

1. **A reference number is not unique.** `CC.No.8/SCRC/10.30.000/2007-08` was
   issued twice: 2 July 2007 (3628) and 5 March 2008 (4071). The first version
   of the new matcher reported a correct link to 4071 as wrong. Matching now
   uses the date.
2. **Annex dates were read month-first**, so `02.09.2022` became 9 February.
   That is the trap `CLAUDE.md` §9 already describes.
3. **An `<a>` tag with no text counted as evidence** (9082's annex, for 8368).
   Blank links are now skipped. The relationship stands on a visible link in
   the previous row.

**How found.** Comparing each annex row's date with the date of the page it
links to. One real disagreement remains: for 7778 RBI prints 20 December 2012
in the annex and 28 December 2012 on the page.

**Found while checking, not fixed.** `dept_ref` in `documents.jsonl` disagrees
with the official list for 30 of the 256 documents that can be compared. Some
differ only in formatting. Others hold another instrument's number (4494, 8368,
8994). This is a Phase 1 parser defect; relationships use document ids, so it
does not change them.

---

## C22 — Two statements in the Phase 4 investigation were wrong

1. **709 amends 1113, not 231.** The report gave 231 as the target. 709 names
   the 1998 Prudential Norms Directions, notification DFC.119. That is 1113. 231
   has the same title but is DFC.115 of 2 January 1998, which DFC.119 replaced.
2. **The withdrawal split is not 222 and 53.** Of the 275 usable documents, 226
   are on the November 2025 list and 60 on the July 2026 list. Eleven are on both.

Also corrected: `log.md` says 221 unlinked consolidation rows. There are 253.

**How found.** The first by reading the notification number printed on each page,
the second by joining both lists to the corpus on document id.

---

## C23 — Three live Directions were dated by one of their parts

**Symptom.** 12952, 12977 and 13151 came out as starting on 1 January 2026.

**Root cause.** The commencement sentence gives the document one date and Part B
(co-lending) another. The parser kept only the second.

**Fix.** The default is 28 November 2025 with status `multiple`, and 1 January
2026 is kept as the date for Part B. No withdrawn document was affected.

---

## C24 — The question validator skipped the end date of eleven documents

**Symptom.** A question set after a document's withdrawal was accepted.

**Root cause.** Eleven documents hold instruments withdrawn on two dates, so their
single `withdrawn_on` is null. The validator read null as "no end".

**How found.** `tests/test_questions.py` feeds it broken questions and expects each
to be rejected. This one was not.

**Fix.** It uses the list of withdrawal dates and refuses any question set between
them. No question in the set was affected.

---

## C25 — Question drafts corrected while checking their claims

- **Draft 4** (paragraph 6 of 12848 on 1 December 2025) said "yes". The document was
  withdrawn on 28 November 2025, so the answer is "no".
- **TRAP-19** claimed the 2014 LTV circular applied to every NBFC. It applies from
  an asset size of ₹100 crore, like the live rule.
- **DIFF-17** said "larger NBFCs". The passages amend the Directions for
  deposit-taking NBFCs.
- **UNA-07** cited the April 2022 edition for the 50 per cent factoring test. The
  January 2022 edition already has it.

Each had verbatim quotations and passed the machine checks. Only reading the
surrounding text showed the error, so the set still needs a human review.

---

## C26 — Document 456 was given another circular's withdrawal event

**Symptom.** 456, an NBFC notification of December 2006, had two withdrawal events. One was
row 3449, a bank circular of August 2001 on exposure norms.

**How found.** Comparing the URL of every event's list row with the URL of its document.

**Root cause.** `build_withdrawals.py` joined on the id number alone. The row links to
`NotificationUser.aspx?Id=456` and the document is `bs_viewcontent.aspx?Id=456`. This is C6
again, in a place written after C6 was fixed.

**Fix.** A row must match on endpoint and id (`page_identity` in `src/graph/refs.py`). Row 3449
moved to `excluded_list_rows`, so it can still be seen. Row 2548 is the right one.
`tests/test_withdrawals.py` checks an invented case and every real event.

**Effect.** 353 events became 352. The date did not change: both rows are on the November list.

**Left as a warning.** Row 635 is about bank current accounts, but its own link opens 9829.
The endpoint is right, so no check can catch it, and the intended target is unknown. It is in
`source_warnings`. Row 577 names 9829 correctly.

**Docs affected:** 456 (event), 9829 (warning only).

---

## C27 — The gold chapter was given one start date

**Symptom.** Evidence from paragraphs 31 to 50 of 12957 said "effective from 28 November 2025"
and nothing else. That reads as if every gold loan came under the new rules that day.

**Root cause.** The start date is taken from the document. The chapter's own transitional
paragraph (31) was deleted from the live text on 1 April 2026 and survives only in RBI's
archived version of 28 November 2025.

**Fix.** Three facts are kept apart: the general commencement (28 November 2025), the last day
to adopt the chapter (1 April 2026), and the rule that loans sanctioned before adoption stay
under the earlier instructions. The deadline is not used as a start date for any paragraph.

**Questions affected:** TRAP-01 to TRAP-06, INF-07, INF-08, UNA-19. For TRAP-04, TRAP-05, INF-07,
INF-08 and UNA-19 only these dates were added.

---

## C28 — Trap questions compared with too few withdrawn passages

- **TRAP-07 and TRAP-08** were counted as stale-answer traps. The withdrawn 2022 Directions
  (12256, paragraphs 3.1 and 5.1) give the same answer. The passages listed instead are tests
  for a qualifying asset of an NBFC-MFI, which is another concept.
- **TRAP-03** described the 2015 rule as only a 30-day average. Paragraph 3 of the same circular
  also allowed historical spot prices from a commodity exchange.
- **TRAP-01 and TRAP-02** did not rule out bullet-repayment loans, where the amount due at
  maturity decides the tier.

**How found.** Human review, and a search of the whole withdrawn corpus for each rule.

**Fix.** Each withdrawn passage has its own label, and relevant documents we do not hold are
listed as gaps. The "18 of 40" figure in F14 is withdrawn.

---

## C29 — DIFF-13 said the 2014 rule covers all NBFCs

The 2014 Directions (8899) apply to every NBFC "except Primary Dealers". The answer now says
so and quotes the sentence. The builder rejects an answer that says all or every NBFC is
covered.

---

## C30 — Paragraph 6 of 12848 was given the document's start date

**Symptom.** TRAP-18 and INF-03 quote paragraph 6 of the May 2025 Digital Lending Directions
(12848), on lending service providers that work with several lenders. Both records said it took
effect on 8 May 2025.

**How found.** Human review of TRAP-11 to TRAP-20. The parsed chunk already carried the right
date: `effective_from` 2025-11-01, `effective_from_source: commencement_override`.

**Root cause.** The question builder took every passage's date from the document's default and
never read the chunk's override. PIT-03 to PIT-05 were right only because their specs gave the
date by hand.

**Source.** 12848 paragraph 2(ii): "These Directions shall come into force immediately except
for para 6, which shall come into effect from November 1, 2025, and para 17, which shall come
into effect from June 15, 2025." Paragraph 6 is the section that holds the quoted sentence.

**Fix.** Both specs give the date and that sentence. The builder now rejects any passage whose
chunk has a commencement override and whose date differs from it. Run over all 215 questions,
it found these two and no others.

**Docs affected:** TRAP-18, INF-03. Neither answer changes. 12848 was withdrawn on 28 November
2025, so paragraph 6 was in force for 27 days.

---

## C31 — 12382 states its start date, but it was recorded as assumed

**Symptom.** The 2022 Digital Lending Guidelines (12382) were recorded as
`assumed_issue_date`, as if they said nothing about when they applied.

**How found.** Human review of TRAP-16.

**Source.** Covering circular, paragraph 3: "It is further advised that the instructions
contained in this circular shall be applicable to the ‘existing customers availing fresh loans’
and to ‘new customers getting onboarded’, from the date of this circular. However, in order to
ensure a smooth transition, REs shall be given time till November 30, 2022, to put in place
adequate systems and processes to ensure that ‘existing digital loans’ (sanctioned as on the
date of the circular) are also in compliance with these guidelines in both letter and spirit."

**Root cause.** The commencement parser needed "applicable" next to "from". Here the words
between them name who the rule applies to.

**Fix.** `src/parse/commencement.py` accepts "applicable to … from the date of this circular /
its issue", with at most 120 characters between, and reads it as the issue date. A dry run over
all 275 withdrawn and 13 live documents changed only 12382. `stated` is now 92 and
`assumed_issue_date` 118. The date is still 2 September 2022. The 30 November 2022 deadline for
existing loans is a compliance deadline, not a start date, so it is kept in TRAP-16's date note
and not recorded as a commencement. No paragraph of 12382 has a date of its own.

**Rebuilt:** commencement, chunks (16 chunks of 12382 changed only `effective_from_status`),
candidate edges, relationships, graph, coverage, withdrawals, live chunks, questions.
Relationships, graph and withdrawals came out byte for byte the same.

**Docs affected:** 12382. Records whose 12382 passage now shows a stated date with its
quotation: TRAP-06, TRAP-14, TRAP-15, TRAP-16, TRAP-17, DIFF-26, HIST-01, INF-01. No answer and
no date group changed.

---

## C32 — TRAP-11 to TRAP-20 compared with too few withdrawn passages

The same fault as C28, in the next ten questions.

- **12848 left out.** TRAP-11, 14, 15 and 17 listed only the 2022 or 2023 text, and were marked
  as stale-answer traps. The May 2025 Directions, also withdrawn, give the current answer in the
  current words, so each is also a stale-citation risk.
- **12382 paragraph 8 left out of TRAP-16.** For loans of seven days or more it required at
  least three days of cooling-off, not one. The question now names a 30-day loan.
- **Silent passages forced into a label.** Some older passages discuss the subject but say
  nothing on the point asked: 12514 sets no deadline for DLG disclosure (TRAP-13), 12382 says
  nothing on data processed abroad (TRAP-15), and the 2014 texts on loans against shares set no
  period for restoring the LTV (TRAP-20). They are now `silent_on_point`. Silence is not
  counted as a change of rule.
- **TRAP-20 covered every NBFC.** Paragraph 106 of 12957 binds only NBFCs with an asset size of
  ₹100 crore and above. The question now says so.
- **TRAP-19 left out core investment companies.** 12957 paragraph 3(2)(ii) applies paragraph
  106 to them.

**Fix.** Each passage carries its own label. The question-level `stale_text_gives_same_answer`
is replaced by `stale_risk`, which records the two failure modes apart (F14).

---

## C33 — coverage.csv was stale against the relationships

**Symptom.** Rebuilding after C31 changed seven rows of `data/notes/coverage.csv` (231, 1113,
6857, 7323, 8162, 9068, 10622). 10622 went from no outgoing edge to directly replaced. Neither
the graph nor the relationships changed in that rebuild.

**Root cause.** An earlier session changed the relationships and rebuilt the graph but not
`coverage`. `tests/test_rebuild_consistency.py` does not compare `coverage.csv`.

**Fix.** Rebuilt in order. Running `coverage` a second time gives the same file, so the output
is deterministic. The consistency test was not extended in this task.

**Test (added 2026-12-22, evidence audit).** `tests/test_rebuild_consistency.py` now regenerates
the coverage table in memory (`src.graph.coverage.build_table`, split out of `main` with no
change to its output) and compares it line by line with the saved file, naming the rows that
differ. Run against the pre-C33 file kept in `data/backups/2026-12-22-trap-11-20-decisions/`,
it fails on exactly the seven rows above. A second check stops one replacement in memory from
closing its document and expects that row, and only it, to change.

---

## C34 — TRAP-19 said core investment companies are covered "on the same terms"

**Symptom.** The answer said registered core investment companies are covered "on the same
terms" and did not say whether the ₹100 crore threshold applies to them.

**How found.** Human review of the TRAP-11 to TRAP-20 decisions.

**Source.** 12957 paragraph 3(2)(ii): "Paragraphs 105, 106 and 107 of Chapter VIII, but no
other provision of these Directions, shall be applicable to CIC registered with the RBI under
the provisions of the RBI Act, 1934." Paragraph 106: "The NBFC with asset size of ₹100 crore
and above shall comply with the following conditions while lending against the collateral of
listed shares". 3(2)(ii) applies the paragraph without changing its words, so its subject,
threshold included, applies to a core investment company. Paragraph 107, applied by the same
sentence, has no threshold, which shows the Directions state one where they mean one. "Asset
size" is not defined in 12957.

**Not used.** Withdrawn 11949 (2020) says core investment companies under ₹100 crore are "not
required to register". It is withdrawn text, and "not required" does not mean that every
registered company is over ₹100 crore, so the threshold is not redundant for them.

**Fix.** The answer now says that registered core investment companies are covered when their
own asset size is ₹100 crore and above, and that one below that size is not bound.
`test_questions` checks for this and rejects "same terms". No passage, label or `stale_risk`
changed.

**Docs affected:** TRAP-19 only.

---

## C35 — 12179 para 3.1(d) was given the framework's start date, and the C30 guard could not see it

**Symptom.** TRAP-21 quotes the IPO-funding ceiling of the Scale Based Regulation framework
(12179, Annex paragraph 3.1(d)). Its record said the passage took effect on 1 October 2022,
`stated`, and quoted only the framework's general sentence. INF-14 quotes the same passage with
the same date. PIT-30 had the right date, 1 April 2022, given by hand, so the dataset
contradicted itself, as it did for TRAP-18 (C30).

**How found.** Human review of TRAP-21 to TRAP-30 (`phase4_trap_21_30_review.md`).

**Source.** 12179, covering letter, paragraph 4: "These guidelines shall be effective from
October 01, 2022. The instructions relating to ceiling on IPO funding given vide para 3.1(d) of
the Annex shall come into effect from April 01, 2022."

**Root cause.** The builder took the document's default date. The C30 guard reads only chunk
overrides, and the commencement parser had put the second sentence in `dated_mentions`, not in
`overrides`, because it names a paragraph of the Annex, not of the instrument. 12179 is marked
`commencement_complex: true` ("scoped commencement not parsed to overrides"), which flags it for
review but stops no question.

**Fix.** TRAP-21's passage gives `eff: 2022-04-01` with the covering-letter sentence as `effq`. The
builder now also reads `dated_mentions` for provision-specific start dates
(`PROVISION_START` and `provision_starts()` in `src/eval/build_questions.py`). The named paragraph
must be the subject of "shall come into effect / force", "shall be(come) effective" or "shall take
effect". `Corpus.in_provision()` then places a quotation inside or outside that provision, using
the chunk's clause number and the last item marker before it. A passage inside the provision must
carry the provision's date and the sentence that states it. If its position cannot be
established, the builder asks for `eff`. Nothing is applied as a date automatically: a mention
only makes the builder refuse a passage that lacks its date.

**What the check finds.** Over all 288 commencement records (219 dated mentions) it finds one
provision-specific date, 12179 para 3.1(d). A looser rule ("with effect from" or "applicable"
next to a paragraph number) would also have matched ten other sentences, and every one was a
false positive. In 9078 and 9913 the date is for a higher risk weight for breaching paragraphs
2.1 to 2.3, not for those paragraphs. In 6727, 7410, 9080 and 9829 the named paragraphs only
identify companies excused from a return. Over the 215 questions it flags TRAP-21 (fixed) and
INF-14 (left for a separate task: `DEFERRED_DATE_FIXES` reports it as a warning on every build,
and the builder fails if that entry stops matching). It places TRAP-33 and UNA-04, the other
12179 passages, outside 3.1(d), and accepts PIT-30.

**Not changed.** The parsed data. Chunk `12179::clau-9` covers all of clause 3.1, items (a) to
(d), and keeps `effective_from` 2022-10-01. A chunk-level date cannot be right for both item (d)
and items (a) to (c), so Phase 5 retrieval must not take a 3.1(d) date from that chunk.

**Docs affected:** TRAP-21 (fixed), INF-14 (still wrong, deferred). No answer changes.

---

## C36 — TRAP-22 to TRAP-29: an incomplete answer, missing editions and NBFC rules used for HFCs

The C28 and C32 faults again, plus two new kinds.

- **NBFC rules compared with HFC questions (TRAP-26 to 29).** The withdrawn passages were RBI's
  NBFC prudential norms (1113, 9820, 6217). Until 9 August 2019 HFCs were regulated by the
  National Housing Bank, outside those norms (12719 para 2; 9843 para 3(v)). An answer built
  from them takes another company group's rule; nothing later replaced it. All four were counted
  as stale-answer traps. Each passage is now `not_comparable`. TRAP-27, 28 and 29 had no other
  withdrawn passage and are now controls with NBFC distractors. TRAP-26 gains 11925 (July 2020),
  which states the HFC minimum as 12 per cent on 31 March 2019. 11925 is a secondary statement of
  the requirement, not the instrument that set it, so it gives no start or end date.
- **An "old" value that is still in force (TRAP-22).** The 2018 circular's cap, one per cent of
  the bank's capital funds for each NBFC or HFC issuer, is repeated in live 13156 paragraph 439.
  The expected answer left that paragraph out and so counted the 2018 text as a different answer.
  The answer now gives the issue, issuer and bank limits (paragraphs 426, 439, 436(2)), and 11407
  is `same_answer`.
- **Agreeing editions left out (TRAP-23).** Only the 2015 edition (75 per cent) was attached.
  The 2025 edition, also withdrawn, gives today's 50 per cent in today's words, and the 2012
  edition gives 80 per cent. Both are added. The question is mixed.

**How found.** Human review of TRAP-21 to TRAP-30. Every machine check passed on all of these.

**Fix.** Passage labels as above. Gaps are named, not guessed at. The builder now refuses a
reviewed trap in which no withdrawn passage addresses the point, and lets a control list
withdrawn passages only as `not_comparable`. Plan: 37 traps, 43 controls.

**Effect.** Among TRAP-21 to 30, six were counted as stale-answer risks (22, 23, 26, 27, 28, 29).
Two are now (23, 26). The other risks are unchanged.

**Docs affected:** TRAP-22 to TRAP-29. TRAP-24, 25 and 30 changed only in representation
(`same: true` became `cmp: same_answer`, and 24 and 25 gained an agreeing passage). INF-11 has
TRAP-22's misreading and is left for a separate task.

---

## C37 — The baseline isolation check missed four of the ways to import the temporal system

**Symptom.** `tests/test_baseline_naivety.py` listed `src.parse`, `src.graph`, `src.retrieve` and
`src.eval` and matched them as substrings of each import's module path. Run against synthetic code,
the committed check missed all of these:

| Import | What it reaches |
|---|---|
| `from .. import parse` | `src.parse`, already on the list |
| `from src import parse` | `src.parse`, already on the list |
| `import src.index`, `from src.generate import answer` | packages Phase 5 will fill |
| `importlib.import_module('src.parse')` | anything |

`from ..parse import chunk` was caught. The test passed throughout, because the baseline does none
of these.

**How found.** Phase 5 S0. The plan flagged that `src.index` and `src.generate` were missing. Reading
the checker showed the relative and `from src import` gaps as well, and the old check function, run on
the same snippets, confirmed all four.

**Root cause.** A deny-list matched on the module path alone. `from .. import parse` has module `..`
and name `parse`, and `from src import parse` has module `src`, so neither path contains `parse`. A
deny-list also cannot name packages that do not exist yet.

**Fix.** An allow-list. Every import is resolved to its absolute name, relative ones from the file's
own package and `from X import y` as `X.y`. Any project module (`src`, `app`, `tests`) other than
`src.baseline` itself fails. The test now also fails on:

- dynamic loaders (`import_module`, `__import__`, `runpy`, `spec_from_file_location`)
- string paths to other project code, or to `data/parsed|graph|eval|index|traces` (docstrings
  excepted)

The checker is tested on 21 forbidden and 8 allowed forms. Every package or module present under
`src/` is checked as an absolute and a relative import, so a new one is covered when it appears. A
scratch copy of the real baseline with `from src.index import build_index` or
`from ..generate import answer` appended fails.

The payload check read only the first ~500 rows of `data/baseline/`. It now reads every row of both
`data/baseline/` and `data/baseline_live/` and requires exactly `{doc_id, chunk_ix, text}`, one vector
per row, and no other file in either store. The naivety assertion now also runs on
`data/baseline_live/`: 12382 ranks 6th, beside live 12957 at 1st.

**Not changed.** `src/baseline/` and both stores. Nothing in them needed to change: the baseline was
isolated all along, and only the guard was weaker than it looked.

**Docs affected:** `CLAUDE.md` §14 (isolation rule). No data or question.

## C38 — S1 opened 225 on its issue date because a sentence about one item said "retrospectively"

**Symptom.** S1 made all 24 units of 225 eligible from its issue date, 13 January 2000, under an
exception to rule 3: a commencement clause of status `unparsed_clause` was trusted when the record
was marked `retrospective`. The reasoning was that text which applies retrospectively was certainly
in force on its issue date.

**How found.** S2, reading 225 for the overlay. The sentence the commencement parser took as the
document's own is the last sentence of item A(4)(i), in `225::para-5`:

> "These instructions are effective retrospectively from the first day of the quarter beginning
> January 1, 2000."

It closes a paragraph about counting term deposits with banks as liquid assets. It is not the
circular's commencement clause, and it says nothing about when the rest of 225 began.

**Root cause.** The S1 rule trusted the `retrospective` flag without reading which text it came
from. The flag is accurate for A(4)(i) and is not evidence about the document. The reviewer did not
approve the rule as a general one (S2 decision 4).

**Fix.** The exception is removed from `eligibility._never`. An `unparsed_clause` is never eligible,
whatever its flags, so all 24 units of 225 are now `start_date_unknown` on every date and under
every configuration. The flag `start_from_issue_date_clause_unparsed` is gone. The finding is
recorded as an overlay row, `225::para-5#A(4)(i)`, dated 1 January 2000 and `not_applied`: the date
is printed, but the item cannot be located in a Tier B paragraph window, and it cannot date the
rest of the document.

**Not fixed.** The commencement record itself. A Phase 1 change would give 225 an
`assumed_issue_date` default and date A(4)(i) separately. It is left alone because S2 may not
change the parsed files.

**Affected.** 225 (no gold passage). Units: 24 now never eligible. Reachability: no question
changes.

**Docs affected:** `eligibility.py` docstring (rule 3), `phase5_architecture_plan.md` §9 (S2 as built).

## C39 — S0's contract tests named the November 2025 circular by a NotificationUser id it does not have

**Symptom.** In `tests/test_contracts.py`, the fixtures `withdrawn_end()` and `ledger()` gave
`by_document_id=13170` to the November 2025 withdrawal. The real eligibility code leaves the field
empty and records the reference, for the reason in C6.

**How found.** The S1 review. It is an approved S2 decision (5).

**Root cause.** RBI/2025-26/100 is `BS_CircularIndexDisplay.aspx?Id=13170`. `by_document_id`
names a `NotificationUser.aspx` document, and the two endpoints do not share an id space (CLAUDE.md
§5). The fixture was written before that rule was applied to withdrawals, and nothing compared it
with the data.

**Fix.** Both fixtures now carry `reference="DOR.RRC.REC.302/33-01-010/2025-26"` and no document id.
A new check reads `withdrawals.jsonl`: the November round is one circular, 13170, on the
`BS_CircularIndexDisplay` endpoint, and the fixtures must agree with it.

**Open, not changed.** The July 2026 round's circular is `NotificationUser.aspx?Id=13663`, a valid
id in that space. Eligibility still leaves `by_document_id` empty for it, as S1 did. Whether to fill
it is a separate decision.

**Affected.** Test fixtures only. No data or unit.

## C40 — The July 2026 withdrawals did not name their circular, which has a valid id

**Symptom.** Every withdrawal end had `by_document_id` empty. That is right for the November 2025
round (C39) and wrong for the July 2026 round. Its circular, DoS.CO.PPG.66/11.01.005/2026-27, is
`NotificationUser.aspx?Id=13663`.

**How found.** Noted as open in C39. The S2 review asked for it to be settled from the existing source
evidence.

**Verified.** `data/raw/withdrawal_circulars/13663.html` links to itself as
`NotificationUser.aspx?Id=13663&Mode=0`. It prints `RBI/DoS/2026-27/221`,
`DoS.CO.PPG.66/11.01.005/2026-27` and `July 31, 2026`, and says "the 628 circulars listed in the Annex
... are hereby repealed by the Reserve Bank with immediate effect". `withdrawals.jsonl` already
records `circular_id: 13663` with that source URL for 72 documents' events. 13663 is not a corpus
document, and no relationship names it.

**Root cause.** S1 left the field empty for every withdrawal, because one of the two rounds sits on
another endpoint.

**Fix.** A new `eligibility.withdrawal_source_id(event)` gives the id only when the event's own
source URL is `NotificationUser.aspx` with the same `Id`. The id is never rebuilt from
`circular_id` alone (C6). `Withdrawal` carries `first_source_id` and `last_source_id`, and the
withdrawal `WindowEnd` and ledger row fill `by_document_id` from them. The contract already defines
that field as "the replacement, or the withdrawing circular", and `reason` tells the two apart.

- The id is not added to the corpus, the graph or any relationship.
- `withdrawals.jsonl` is unchanged. It already held the id with its endpoint, so the authorised
  exception to its protection was not needed.

**Checked.** No window date changed. 627 unit windows under `dates_only`, and 610 under each graph
configuration, now end `withdrawn` with `by_document_id 13663`. All are on 2026-07-31. On the 11
multi-instrument pages, the `partially_withdrawn_uncertain` end (November) still names no id.

**Docs affected:** `eligibility.py` docstring (rule 6).

## C41 — S2 left four chunks of the same rules on their issue date, and missed two

**Symptom.** S2 gave a later start to the chunks that print "on and from <date>". It recorded as a
"residue" chunks that state the same rule without the date (1080::para-2, and the notification
text of 480 and 1080). It also missed the Explanations of 1343's inserted sub-paragraphs
(1343::para-6 and para-9).

**How found.** S2 review, steps 1 and 2. Each raised chunk and its neighbours were read in full.

**Root cause.** The S2 measurement looked only for the literal phrase. A chunk boundary can cut a
rule away from its date:

- 1343's quoted sub-paragraph (7A) opens in para-5 and closes in para-6.
- Notification 166's items 1 and 2 fall in different chunks.

**Fix.** A new reviewed list, `LINKED_READ`, in `build_provision_spans`. A chunk gets the date only
when the source's own words tie it to an "on and from" provision in the same document. The builder
checks both quotations, the date and the document.

| chunk | link in the source | date |
|---|---|---|
| 480::para-7 | Notification 152 puts "November 1, 2001" into paragraph 9A. The letter: "On and from November 1, 2001, the ceiling rate ... is also applicable to ... miscellaneous non-banking companies" | 2001-11-01 |
| 1080::para-2 | "The above ceiling rate of interest of 11 per cent", the rate para 1 sets "on and from March 4, 2003" | 2003-03-04 |
| 1080::para-7 | item 2 of Notification 166, whose item 1 (para-6) puts "March 4, 2003" into the same paragraph 9A; the letter dates the chit-fund ceiling | 2003-03-04 |
| 1343::para-6, para-9 | the Explanation closes the quotation that opens "(7A)On and from September 18, 2003" (and "(2)On and from ...") | 2003-09-18 |
| 1699::clau-9 | continues the substituted "(ii) Investments" (1699 is mutable: no effect) | 2005-04-01 |

1080::para-6 is recorded and not applied. It holds the notification heading ("shall stand amended
with immediate effect"), in force on 3 March, and item 1, which only substitutes one date for
another. Nothing in it states a ceiling.

The corpus does not hold the text of paragraph 9A of the 1977 Directions. The 9A links therefore
rest on the circulars' own statements, which are quoted above.

**Affected.** Five units now start one day later (480::para-7, 1080::para-2, 1080::para-7,
1343::para-6, 1343::para-9), and 1699::clau-9 gains a flag. Reachability is unchanged at 274 of 276.

**Docs affected:** `findings.md` F17 (residue).

## C42 — The S2 review counted each cut parent one character short

**Symptom.** Plan §5 gave the cut parents as 1,567 and 2,861 characters and the distinct searchable
text as 3,597,335 characters. The S4 builder gives 1,568, 2,862 and 3,597,337.

**How found.** S4, reconciling the built `search_entries.jsonl` with the S2 proposal before
accepting the counts.

**Root cause.** The S2 scratch run collapsed the double space left where a span is cut out
(`standards ` + ` (b)`). The built entry keeps the exact characters on each side of the cut.

**Fix.** None to the data. The exact cut stands: removing the space would be unapproved text
preprocessing, and it would make the entry differ from the source segments it is traced to. The
plan now gives the built counts.

**Affected.** `12567::clau-4|minus:12567::clau-4#2C(a)` and
`12721::clau-2.2|minus:12721::clau-2.2#I(f)(ii)`. No count of entries, texts or units changed.

**Docs affected:** `phase5_architecture_plan.md` §5.

## C43 — The embedding benchmark reported zero peak memory

**Symptom.** The first S4 benchmark runs at batch sizes 1, 4 and 8 recorded a peak working set and
private memory of 0 MiB.

**How found.** The numbers were read before being reported. A 2.3 GB model cannot run in 0 MiB.

**Root cause.** `memory()` called `GetCurrentProcess` and `GetProcessMemoryInfo` through `ctypes`
without declaring their argument and return types. The 64-bit pseudo-handle was truncated, the call
failed, and the failure was not checked.

**Fix.** The types are declared and a failed call raises. Peak memory was measured again on the
long texts (batch 1: 4,137 MiB private; batch 8: 4,362 MiB). The timings from the first runs are
unaffected, since timing did not depend on the call.

**Affected.** `src/index/benchmark_embed.py` only. Nothing in `data/` was written from it.

## C44 — The plan read "since 2019" as running to the snapshot, which invents the later side

**Symptom.** Plan §4.A said: "Since 2019: 2019-01-01 to the snapshot". The S0 contract test accepted
it as a comparison from 1 January 2019 to 12 September 2026. That does two things the S3 brief rules
out:

- it turns the whole year 2019 into its first day
- it fills a comparison side the question never stated

**How found.** By reading the S3 brief against the S0 contract before writing the parser.

**Root cause.** `Comparison` held only two days, so a year could not be one side of a comparison,
and a side could not be left empty.

**Fix.** The fix is additive.

- `Comparison` gained three fields: `from_period`, `to_period` and `open_ended`.
- "Since 2019" is now an open-ended comparison whose one side is the whole year 2019; the other
  side is absent.
- `Bound` records each one-sided expression with its anchor period and whether the anchor is
  included.

The S0 test case still passes: a comparison of two days is still valid. The parser just never
produces it for "since".

**Affected.** Plan §4.A (struck through, with a pointer here). Nothing that had been built: no
earlier stage parsed questions.

**Refined at the S3 final review (2026-12-23).** The C44 fix went one step too far: it made every
"since" open ended, including the questions where the wording does name the later side.
"What has changed since 2019?" and "How have the rules changed since April 2021?" are present
perfect. They ask about the change up to now, so they are comparisons with the present.

- **Now:** a present or present-perfect "since" question with one written side becomes a two-sided
  comparison.
  - The from side keeps its full precision (a year stays a year, a month a month).
  - The to side is `SNAPSHOT_DATE`, the latest text held, with `Comparison.to_implied_present` and
    the issue `implied_present_endpoint`.
  - The basis says the to side was implied by the wording and bounded at the snapshot. It never
    calls the side explicit.
  - With a reference date after the snapshot, `current_after_snapshot` is disclosed.
- **Still open ended:**
  - simple past ("What changed since 2019?") and past perfect ("What had changed since 2019?")
  - "from 2019"
  - a side ending on or after the snapshot ("since 2026"), which leaves nothing to compare with
- **Not a comparison:** "What regulations were introduced after 2019?" is a one-sided bound. As a
  rule question it asks for clarification (`open_bound_without_comparison`).
- **Clarification:** two-sided wording with one side written ("Compare the 2019 rules with ...")
  is `comparison_endpoint_missing`. Before this pass it was read as an event window in 2019.
- **Not adopted:** no general rule invents endpoints. The implied side exists only for the
  present-oriented "since" pattern above.
- **Affected:**
  - DEV-13: revisions R08 to R10 in `dev_phrasings_revisions.jsonl`
  - two targeted tests that used the present-perfect wording for the open-ended case now use the
    simple past
  - one UI test: a UI date between 2019 and the implied present side is now a conflict, as it is
    between two compared years

## C45 — "replaced by" set the official-link flag on every ordinary replacement question

**Symptom.** `wants_official_link` was set by the words "replaced by" and "superseded by". So "Was
X replaced by another circular?" asked, by the flag, whether RBI itself had named the
replacement. That is a different and harder question: UNA-20's answer is a refusal.

**How found.** S3 final review, item 7.

**Root cause.** The plan's §4.A text listed "replaced by" among the official-link cues, and S3
followed it.

**Fix.** Three requests are now kept apart:

1. **Identifying a replacement** is the `relationship` intent, and sets no flag.
2. **Whether RBI itself documented it** sets `wants_official_link`. The cues are "officially",
   "did RBI name/state/document ...", "according to RBI", "explicitly stated" and "withdrawal list".
3. **A link, URL or source page** sets the new `wants_source_link`.

The meanings are documented on `QueryPlan`. Neither flag relaxes the rule that every stated
replacement needs a graph edge or quoted text.

**Affected.**

- Plan §4.A (struck through, with a pointer here).
- No development expectation changed: DEV-15 was already `false` and DEV-16 `true`.
- 13 new checks, positive and negative.

## C46 — A question that needed clarification could still carry a date in its plan

**Symptom.** Before this pass, two cases left a date in the plan while the status was
`needs_clarification`:

- "What was the rule on 1 April 2022 and on 03/04/2022?": an as-of date beside an unreadable
  one
- a comparison with a further requested date (`multiple_as_of_dates`): a dated comparison

A stage that read the plan without the status would have retrieved on a date the question had
not settled. Date limits (`after_snapshot`, `current_after_snapshot`) existed only on
`ParsedQuery`, so a stage reading only the plan could lose them too.

**How found.** S3 final review, item 1, by reading which fields the plan alone carries. A new
test confirms it. The parser's "read but not used" basis is written only when a date was taken
out of the plan, and the test sees that basis.

**Root cause.** The plan's date and the clarification status were decided separately, and
nothing tied them together.

**Fix.**

- `QueryPlan` refuses a date alongside any blocking issue, and refuses a current or
  point-in-time plan with no date unless an issue blocks.
- The parser takes the date out of the plan when it must ask. The date stays in `temporal`, and
  in `date_basis` as "read but not used".
- `QueryPlan.date_limits` carries the limits, and `ParsedQuery` checks they match.
- `ParsedQuery.retrieval_plan()` is the one entry point for retrieval, and refuses anything but
  `ok`.

**Affected.** No development expectation changed: none of the 44 rows combined a blocking issue
with a date.

## C47 — A user's dotted numeric date was given RBI's day-first convention

**Symptom.** "What applied on 02.09.2022?" was read as 2 September 2022 without asking. A user
may equally mean 9 February. The slash and dash forms of the same date already asked.

**How found.** S3 final review, item 6.

**Root cause.** The S3 parser applied CLAUDE.md §9's rule for RBI's annex tables, that dotted
dates are day first, to dates typed in a question. Those are different contexts.

**Fix.**

- A numeric date whose first two parts are both 12 or under asks for clarification, whatever
  its separator. ISO dates, and dates with a written month, are unaffected.
- A date of this kind that only identifies a document, accompanies a reference, or names the
  rule's subject keeps that role. It carries its problem with no period, and raises the
  informational `non_requested_date_unresolved`: it selects no date, so it does not block.
- The corpus parser is unchanged: `extract_relations.py` still reads annex dates day first, and
  a test pins this.

**Affected.** DEV-08: revisions R03 to R07.

## C48 — Three S3 readings left after the final review: simple-past "since", a present comparison side, "current account"

**Symptom.**

- "What changed since 2019?" was open ended, while "What has changed since 2019?" implied the
  present. Both ask about the period up to now.
- "Compare the 2019 rules with the current rules" (or "today", "now", "current requirements")
  had no later side and asked for clarification.
- A "today" comparison side read after the snapshot stayed the reference day, which the corpus
  cannot speak for. A standalone "today" was already snapshot-bound.
- Not a bug yet, but a risk once present sides were read: "current account", "current assets"
  and "current liabilities" are financial terms, not dates.

**How found.** S5 brief, §1 (items A, B and C).

**Root cause.** `_present_since` accepted only present or present-perfect auxiliaries. The
comparison pairing had no present endpoint other than a bare "current". The S3 decision for a
"today" side predates the decision for a standalone "today".

**Fix** (`query_dates.py`, `query_parser.py`, `contracts.py`):

- Simple-past change verbs (`changed`, `evolved`, `altered`, `shifted`) in a "since" question
  imply the present, as present perfect does. "What had changed since 2019?" (past perfect)
  stays open ended. The full starting period, the implied-endpoint flag and the snapshot
  limitation are kept.
- In a two-sided change question, "the current/present/prevailing rules, requirements,
  regulations, norms, limits..." is a present side.
- A "today" side read after the snapshot uses the standalone policy. `Comparison` gained
  `to_snapshot_bound` and `to_requested_date`: the side is retrieved at the snapshot, the
  requested day is kept, and the plan must carry `after_snapshot` or `future`. An explicit
  calendar date after the snapshot is never bound and stays unsupported.
- `_CURRENT_WORD` ignores "current" before account, assets, liabilities, investments, ratio,
  deposits, maturity, portion, tax, expenditure, income, value and market price.
- C and D needed no code: an ambiguous reference (8115 and 8994) still names neither document;
  an unreadable date beside a reference stays a non-blocking `reference_date`; an issue-date
  listing question ("Which circulars were issued in 2019?") still asks for clarification, with
  no new intent or field. Tests now pin all of this.

**Targeted tests changed, and why.** Four earlier tests used "What changed since ..." to mean
open ended. They now use "What had changed since ...", which is still open ended. Two "today"
comparison tests now expect the snapshot-bound side. One test used "Which NBFC rules changed
since April 2021?". The intent rules do not read "Which ... changed" without an auxiliary as a
change question (S3 limitation, not reopened), so that test now uses "What changed for NBFCs
since April 2021?". No development row changed, so no revision was needed.

**Affected.** `test_query_parser`: 330 checks (was 295), all passing.

## C49 — S5's first segmentation classified the snapshot day as part of the gap

**Symptom.** A period from 1 to 30 September 2026 came out as one `snapshot_gap` segment from
1 to 12 September. The snapshot day itself, on which the live text is held, was not supported.

**How found.** The synthetic S5 test of a period crossing the gap, the snapshot, after-snapshot
dates and the future. It failed before the code was used on anything else.

**Root cause.** Segments were cut at the corpus's change dates, plus the day after the snapshot.
In the real corpus the live Directions start on the snapshot, so it is a change date, and the
bug could not show there. The synthetic corpus has no such change, so the gap ran on to the
snapshot.

**Fix.** The snapshot day is always a cut, with the gap start, the day after the snapshot, the
day after the reference date and the corpus start. A segment's status is read from its first
day, so each status now covers whole segments only.

**Affected.** None outside the test. The real corpus already cut there.

## C50 — Qdrant's local mode (qdrant-client 1.21.0, as installed) did not repeat its own scores, or even its stored vectors

**Symptom.** Two identical retrievals in one process gave dense scores differing by up to 5e-8.
The orders were unchanged, but near-ties could have swapped. A float64 re-score of the vectors
Qdrant returned still differed: the returned stored vectors themselves differ between two calls
by one float32 step (2.98e-8).

**How found.** The S5 real-data test "a repeated run is identical", then a direct comparison of
two `query_points` calls with the same query.

**Root cause.** In qdrant-client 1.21.0's local (embedded) mode, as installed here, scores are
computed in float32 and vectors appear to be renormalised for cosine distance on each call. This
was observed for that version and deployment only; it is not a claim about Qdrant servers or
other versions (S5 review). S4 measured agreement with NumPy within 5.8e-8, and treated
differences as ties. Nobody had checked whether a second call repeats the first.

**Fix** (`src/retrieve/dense.py`):

- Qdrant applies the date filter and returns the eligible ids, and nothing more. One filtered
  call fetches the whole eligible set. It takes about 0.26 s for 3,900 points, the same as a
  top-256 call.
- Every returned entry is scored in float64 with its text's vector from the verified embedding
  cache: the vectors the index was built from, read only.
- The ranking is then the same to the bit at every depth, across runs, after reopening the
  store, and across processes with different hash seeds (benchmark digests).
- An adaptive top-k mode remains, with a 1e-5 margin over the engine's lowest score, for a store
  too large to fetch whole. It is tested on synthetic data only.

**Affected.** None in S4: its verification compared membership and allowed for ties. S5 never
used the unstable scores in a result.

## C51 — A named annex or chapter would have been reported "not found"

**Symptom.** DEV-22 names "Annex III" of 12179. The excluded lookup reported `not_found`, which
reads as "this provision does not exist".

**How found.** A by-hand check of the development examples.

**Root cause.** Named provisions are matched against unit headings. 12179 has no unit headed
"Annex III". Its annex text may sit inside a chunk under no heading of its own. `NamedParagraph`
also does not carry the provision's kind, so "III" or "3" cannot safely be matched against
"Annex III" or "Chapter 3".

**Fix.** The status is now `no_heading_match` (`named_paragraph_not_matched` in the search
record). Its wording says the text may still hold the provision, and nothing is claimed absent.
Annex and chapter labels stay unmatched, which is a recorded limitation.

**Affected.** DEV-22. 12179's item 3.1(d), which has its own provision unit, is matched and
forced into the pool.

## C52 — The dense "cosine" was a dot product of vectors that are not exactly unit length

**Symptom.** Against `build_index.numpy_search` over the full eligible collection, S5's float64
scores differed by up to 1.3e-7, which reordered near-ties in 58 of 72 runs. After that was
fixed, identical texts at different row positions still scored one bit apart.

**How found.** The S5 review's dense verification: 3 queries, 4 configurations and 6 dates,
each compared over every eligible entry with the NumPy oracle.

**Root cause.**
- The cached vectors are float32 vectors that bge-m3 normalised in float32. Their norms are 1
  only to about 1e-7, and the query's to 8.5e-8. S5 took the plain dot product. The oracle
  divides both by their float64 norms.
- The returned rows were then stacked in the order Qdrant returned them. A matrix-vector product
  can round identical rows at different positions differently.

**Fix** (`src/retrieve/dense.py`):
- The query and every cached row are normalised in float64 (`unit64`).
- Every distinct text is scored once per query, in a fixed order sorted by text hash
  (`TextScores`). Each segment reads its candidates' scores from that table.
- An entry returned twice, or a returned set that is not exactly the eligible set, raises
  `FilterViolation`.

Now 72 of 72 runs agree with the oracle: scores within 7.8e-16, no pair out of order beyond
1e-12, and the same top 50 groups. Identical texts score identically by construction.

**Affected.** S5 dense ranks at near-ties only. No development row's top fused documents changed.

## C53 — BM25 dropped genuine matches that score zero or below

**Symptom.** `EligibleBM25.score` kept an entry only if it held a query token *and* scored above
zero.

**How found.** S5 review, item 3.

**Root cause.**
- `rank_bm25.BM25Okapi` floors the IDF of a term found in more than half the entries at
  `epsilon * average_idf`.
- In a small or homogeneous eligible set, that average can be zero or negative. A one-entry set
  is enough: its only match scores -0.27.
- Filtering on the sign then empties the BM25 list. A non-matching entry scores exactly 0.0 and
  would outrank every such match, if membership were decided by score.

**Fix** (`src/retrieve/bm25.py`):
- Membership is query-token overlap alone.
- Scores are kept as BM25 gives them, including zero and negative ones, and ranked as they are.
- An entry with no query token is never returned.

14 synthetic checks cover:
- a collection where every entry holds the term;
- a one-entry set;
- zero scores (epsilon 0) and negative scores;
- non-matching entries;
- a rarer term outranking a common one;
- no-match queries and ties;
- invariance when 40 excluded entries are added.

**Affected.** Nothing measured. In 79 development searches and two narrow 1998 dates, no
selected BM25 group scored zero or below. The defect was latent.

## C54 — "Annex III" was matched as "paragraph III"

**Symptom.** The parser records "Annex III of <document>" as `NamedParagraph(para="III")`. S5
then matched heading labels, so a clause headed "III." in that document would have been forced
into the pool as Annex III.

**How found.** S5 review, item 5 (annex and chapter investigation).

**Root cause.** `NamedParagraph` carries no kind. The kind is kept in `ParsedQuery.provisions`,
which S5 did not read.

**Fix** (`src/retrieve/excluded.py`, `search.py`; no parser change):
- `requested_provisions` reads each named provision's kind from `ParsedQuery.provisions`.
- Paragraph-like kinds keep label matching.
- An annex, appendix, chapter or schedule is matched only by a heading that itself names that
  kind and label (`container_of`). The match covers the heading unit only (`extent`); the rest
  of the annex's location is not recorded.
- No match gives `container_location_unresolved` (S5) or `location_unresolved` (lookup). Neither
  is a claim of absence.
- A heading that exists but is not eligible gives `named_provision_not_eligible`.

**Measured** (metadata only):
- Documents cite 386 distinct annex, chapter or appendix labels in their own text. 46 of them
  (11.9%) have a heading naming them.
- 16 of 288 documents have such headings.
- One label sits on two different headings (13151, Chapter I). Both are kept, as
  `ambiguous_heading`.

**Affected.** DEV-22 (12179 "Annex III": now `container_location_unresolved`, where it was
`no_heading_match`). 12848 Annex III is matched by its heading, both parts. Supersedes the
limitation recorded in C51.

## C55 — The snapshot-gap exception was broader than decision D17

**Symptom.** In the snapshot gap, S5 set `applicable_rule_support: named_documents_only`. It also
listed every pool group of a named document in `supporting_groups`, the field that means support
for the rule in force.

**How found.** S5 review, item 6, against plan §1.5 and D17. D17 says rule answers are refused
"unless the question is about one of the July-round documents themselves".

**Root cause.** "May support" was attached to naming a document. Nothing restricted it to that
document's own text.

**Fix** (`search.py`, `handoff.py`):
- In the gap, `applicable_rule_support` is `none` and `supporting_groups` is empty, always.
- A document the question names, and that is eligible there (only July-round leftovers are), is
  listed separately in `document_text_support`. It may support "what that document itself
  provided". It never supports the general or complete position.
- Live text is never eligible in the gap, under any configuration (measured), and is excluded
  from the exception explicitly.
- The parse does not record whether a question is about the document or about the general rule.
  Both are handled alike, and `request_scope_undetermined` is recorded.
- `handoff.check` refuses gap support for a general rule, and document support for a document
  the question does not name.

**Affected.** DEV-10, DEV-32 and DEV-44: their gap segments' support label changed. No
development row named a gap-eligible document.

## C56 — Pooled groups were also listed as overflow

**Symptom.** Two cases, both caught by the stricter handoff checks added in the review:
- A group forced in for a named paragraph was also listed in its document's `named_overflow`
  (synthetic test).
- A forced group ranked beyond the fused 30 was also listed in `fused_overflow` (DEV-42, and the
  12567 question).
Either way, S6 could have taken one group twice.

**Root cause.**
- Named documents were processed before named provisions.
- Fused overflow did not exclude forced groups.

**Fix** (`search.py`):
- Named provisions are processed first, and their groups count toward the document's minimum.
- Neither overflow list holds a pooled group.

**Also in this pass** (S5 review, item 4):
- A named document's groups are ordered by the RRF rule applied to each method's full ranking
  (`named_order`, basis `rrf_over_full_rankings`), never by source order. Before, the key was
  the better single rank.
- In the adaptive dense mode, the dense ranking is completed when the plan names a document.
- A relevant provision late in a long document is forced ahead of the early paragraphs, which
  is shown on synthetic data.

## C57 — Retrieval settings had two sources, and the one in config.yaml was stale

**Symptom.** `config.yaml` said `top_k_retrieve: 30`, a Qdrant server URL and collection
`rbi_chunks`, and no code read it. The approved S5 values were dataclass defaults in three
modules.

**How found.** S5 review, item 8.

**Fix:**
- The `retrieve` block of `config.yaml` holds the approved values. They are unchanged:
  - dense 50, BM25 50
  - RRF k=60, equal weights, fused 30
  - named-document minimum 5
  - `dates_and_graph`
  - BM25 1.5 / 0.75 / 0.25
  - excluded lookup 10 / 5
- `src/retrieve/settings.py` reads and validates that block: every key required, unknown keys
  refused, types and ranges checked. `Retriever` uses it by default.
- `FusionParams`, `BM25Params` and `RetrievalConfig` have no default values, and
  `RetrievalConfig.fingerprint` is recorded with every result.
- The `index` block now names the local store (`data/index/qdrant`, `search_entries`).
- The S6 reranking and generation fields moved to a `not_implemented` block that nothing reads.
- `tests/test_settings.py`: 32 checks.

**Affected.** None: the values in use did not change.

## C58 — The protected-file count changed between S3 (415) and S5 (409) without explanation

**Symptom.** The S3 final review reported 415 protected files and S5 reported 409. Neither said
what its scope was.

**How found.** S5 review, item 11.

**Root cause.** Two hash scripts were written independently. Compared file by file:
- S3 alone hashed `dev_phrasings.jsonl`, `null_audit.csv`, `phase5_s4_index_check.json`, the
  Qdrant `.lock` file and three `src/baseline/__pycache__` files.
- S5 alone hashed `data/ids/.gitkeep`.
- The 408 files both hashed had identical hashes.
- S5 omitted a required artefact, the development phrasings. They were unchanged when checked
  against S3's baseline.

**Fix.** One scope, the union of the two, plus `dev_phrasings_revisions.jsonl`, minus the
compiled `.pyc` files: 414 files. Python regenerates `.pyc` files whenever a source's timestamp
changes, and their sources are hashed. The scope is listed in the S5 review entry of `log.md`.

**Affected.** None: nothing protected changed.

## C59 — The reranker investigation was labelled S6; reranking is S7

**Symptom.** The reranker investigation brief, the benchmark harness
(`src/retrieve/benchmark_rerank.py`), its report (`phase5_s6_rerank_benchmark.json`), F22 and
the proposed contract (`s6-rerank-1`) called cross-encoder reranking "S6". In this plan and
`CLAUDE.md` §14, S6 is graph closure, amendment annotation, entity scope and the source-quality
registry, and the reranker is S7.

**How found.** Reported as contradiction 1 of the investigation; decided at S7 approval
(D-S6a).

**Root cause.** The brief numbered stages by the order of work, the plan by the pipeline.
Reranking was done first, so it took the next number.

**Fix.** The plan's numbering stands. Reranking is S7 and was built before S6. The contract is
`s7-rerank-1` (`src/retrieve/rerank.py`). The benchmark files keep their `s6` names for
traceability; their docstrings, F22 and the plan say they belong to S7. R13 item 3 now says
S7.

**Affected.** Names only; no number changed.

## C60 — The benchmark harness's test_null_rates exit code of 1 was the scratch wrapper's

**Symptom.** The reranker benchmark report said `test_null_rates` printed PASS but exited with
1 under a scratch wrapper, and put that down to the wrapper without showing it.

**How found.** The S7 brief asked for the exit status under the normal runner.

**Root cause.** The wrapper (run so that the test wrote its audit CSV to a scratch path)
called `sys.exit(T.main())`. `main()` returns `True` on a pass, and `sys.exit(True)` exits with 1.
The module's own entry point is `raise SystemExit(0 if main() else 1)`.

**Fix.** Run normally, `python -m tests.test_null_rates` exits with 0 and prints PASS. It
rewrites `data/notes/null_audit.csv` byte for byte (that file is in the 414-file protected scope,
and its hash did not change). See the S7 entry of `log.md`.

**Affected.** None: the test had passed.

## C61 — S7 scored snapshot-gap context that could support nothing

**Symptom.** In a search used only by `snapshot_gap` segments, S7 scored every pool group with
the cross-encoder. Ordinary evidence is empty in the gap (D17, C55), so the scores for general
context were never used for anything. On a CPU model they were the largest avoidable cost of a
gap question.

**How found.** S7 approval review (the S6 brief, correction A).

**Root cause.** `rank_pool` had a single scope, "every group". Whether a group could matter in the
segment was decided after scoring, when the lists were filled.

**Fix.** `rerank.scoring_scope(s5, key)` covers a search that only gap segments use. Inside it, a
group is scored only if it is named-document text, carries a mandatory reason, or holds a member
of a named document. Any other group gets `{"status": "not_scored", "logit": null, "reason":
"snapshot_gap_not_applicable_rule_evidence"}` and stays in pool order as context. The search
records `not_scored` and `scoring_scope`, and the limitation `snapshot_gap_context_not_scored` is
added. No score is invented. Excluded evidence was already never scored. The checker's invariant
10 enforces both directions: "left unscored in a search that needs every score" and "gap context
that supports nothing was scored". The contract becomes `s7-rerank-2`, additive.

**Affected.** Gap questions only. On the development phrasings that is 3 searches and 90 groups.
The approved S7 benchmark files were not rerun, so their gap timings (measured under
s7-rerank-1) are now an upper bound.

## C62 — An ambiguous requested reference was retained as if resolved

**Symptom.** S7 kept every group matching a named paragraph, annex or chapter as mandatory. It
did not say whether the match was the provision the question meant. For example, doc 199 has
three headings labelled "6". Each was retained exactly as a reliably resolved provision would be.

**How found.** S7 approval review (correction B).

**Root cause.** The forced reasons from S5 record *how* a group matched (`matched_by`, `extent`,
`kinds`) but not *whether* the match is unique. The parser sees no ambiguity here: a label sits
on more than one distinct heading in 454 of 1,898 (document, label) pairs, and identical heading
text occurs on distinct clause instances 215 times.

**Fix.** `rerank.reference_resolution(pool)` gives each requested reference one status:

- `confirmed`: one place. The parts of a split clause count as one place.
- `ambiguous`: several headings, mixed kinds, one label on more than one place, or none.
- `heading_only`: a container heading alone.

Every candidate stays mandatory with its provenance, and none is chosen. Items carry `retention`
(`confirmed_provision` / `reference_candidate` / `named_document_best`) and
`resolves_requested_reference`, which is true only for a confirmed provision. Segments carry
`requested_references` with each candidate's list. When a reference is unresolved, the
limitation `requested_reference_unresolved` is added. The checker's invariant 11 catches a
candidate presented as resolved, an upgraded retention, a relabelled resolution and a dropped
candidate. There was no reparse and no new metadata.

**Affected.** Retention labels only; membership is unchanged. On the development phrasings the
only requested reference (12179 para 3.1(d), DEV-22) is confirmed.

## C63 — Ten consolidation edges join a document whose endpoint their own link does not name

**Symptom.** The S6 identity check found 10 `consolidates` rows whose evidence link is
`BS_CircularIndexDisplay.aspx?Id=N`, while `superseded_id` joins the corpus document
`NotificationUser.aspx?Id=N`:

- 5072 → 1798, 3099, 3128, 4243, 4503 and 4860
- 5073 → 2034
- 5825 → 2034
- 9079 → 9255
- 9082 → 9180

**How found.** S6 compares each row's `target_url` with the joined document's URL using
`refs.page_identity` (endpoint and id).

**Root cause.** The relationship builder joins hyperlinks by id alone. Different endpoints do not
share id spaces (CLAUDE.md §5, C6), so the join is unverified. It may be right, since the index
page can point at the same circular, but nothing establishes that.

**Fix.** Not in the graph: S6 is read-only and the graph was not rebuilt. S6 annotates these rows
as `link_endpoint_differs`, not resolved. They are not indexed under the corpus document, and
when S5's bare-id `document_evidence` returns one, it is labelled `identity_unverified`. None can
close anything, because all of them are consolidations. A graph fix is left for a later rebuild,
with a decision needed.

**Affected.** 10 of 676 relationships and 9 corpus documents as superseded. No closure, window
or score changes.

## C64 — C61 stated a mandatory reason as a basis for scoring gap evidence

**Symptom.** C61 and the `rerank.py` docstring said that a gap-only search scores a group that
"carries a mandatory reason". A forced paragraph or a reference candidate would then be scored
in the snapshot gap because it was requested, whether or not it was document-specific evidence of
a named document.

**How found.** S8-A brief, cleanup A.

**Root cause.** `scoring_scope` had two paths: the named document's own groups, and any group
with a `named_paragraph` or `named_container` reason. The second was redundant on valid input,
but it stated the wrong basis.

**Fix.** The second path is removed. A gap-only search scores S5's `document_text_support` and
the groups holding a withdrawn-corpus member of a named document, so the basis is document
identity alone. On every valid handoff the set is unchanged: `QueryPlan` requires a named
paragraph's document to be named, and `handoff.check` requires a forced provision group to hold
a member of that document. The contract stays `s7-rerank-2`. `tests.test_rerank` gains two
checks on hand-made pools: an unnamed document's mandatory group is not scored, and a named
document's withdrawn candidate is scored whether or not it carries a retention reason.

**Affected.** No result: the same groups are scored on every valid input. C61's wording.

## C65 — `prune.py` still promised post-retrieval pruning

**Symptom.** `src/retrieve/prune.py` was a TODO stub for "prune superseded chunks after
retrieval". CLAUDE.md §7 still listed pruning as a query-time step.

**How found.** S8-A brief, cleanup D. A search found no import of it anywhere: only
documentation mentions, the `answer.py` TODO and a `test_settings` fixture string.

**Root cause.** The design changed at S1 (rule 7): a closure-capable relationship ends a unit's
eligibility window, so a closed document never reaches ranking. The stub outlived the design.

**Fix.** The file is deleted. The plan (§F, S8-A cleanup) and CLAUDE.md §7 now say that closure
before ranking replaces post-retrieval pruning, and that what was excluded stays visible as
`excluded_evidence`.

**Affected.** No behaviour; nothing imported it.

## C66 — Suites failed on "₹" under a cp1252 console

**Symptom.** `python -m tests.test_questions` exited 1 when its output was redirected, because
Windows' cp1252 cannot encode "₹". C60 and the S6 log recorded this as a wrapper artifact and
reran the suite with `PYTHONIOENCODING=utf-8`.

**How found.** S8-A brief, cleanup E.

**Root cause.** Python takes the console's code page for stdout when it is not a UTF-8 terminal.

**Fix.** `tests/__init__.py` reconfigures stdout and stderr to UTF-8 with strict errors when they
are not UTF-8 already. Every `python -m tests.<name>` imports it first. No regulatory text, data
or expectation changed.

**Affected.** Test output encoding only.

## C67 — C63 relationships could still reach generation as verified, through S6's one-sided flag

**Symptom.** For a question naming 5072 (RBI/2009-10/19), S6 marks each of its relationship rows
`identity_verified: true`, including the six whose superseded link opens `BS_CircularIndexDisplay`
pages (C63). That flag means only that the *named* document's role is certain. Nothing downstream
compared endpoints, so the S5 relationship-evidence path could carry a C63 row as if both sides
were known.

**How found.** S8-B brief, item 2C: "resolving numeric ids alone is insufficient".

**Root cause.** Pair verification was inferred from `superseded.resolved` and S6's one-sided
`identity_verified`, never from the link's endpoint and id (CLAUDE.md §5).

**Fix.** `evidence.relationship_identity` verifies a pair only when the record was read from the
superseding page and every link naming the superseded id opens that corpus document's own page
(`refs.page_identity`), or it carries no link and was joined by the official list or by review.
R records carry `identity_verification` and keep S6's flag apart as
`s6_identity_verified_one_side`. Citations and the generation input carry
`pair_identity_verified` and `superseded_endpoint_check`. The checker (invariant 7 and
`check_generation_input`) refuses a verified role without endpoint verification. No graph file,
relationship record, eligibility or ranking changed. Over all 676 records the new rule verifies
the same 256 as before, and none of the 10 C63 rows.

**Affected.** None of the 10 rows was presented as verified in any earlier bundle checked, but
nothing prevented it. Regression tests: `tests.test_evidence` real part (all 10 rows; the S5
path for 5072 end to end; forged bundle and generation input both rejected).

## C68 — The endpoint check first failed verified links when the bundle lacked the document

**Symptom.** The first version of C67's check marked 5072's links to 225 and 1280 as
`page_not_confirmed`, although both open the corpus documents' own pages.

**How found.** The end-to-end 5072 test before the fix landed: 2 of 22 records were unexpectedly
unverified.

**Root cause.** It took the corpus page from the bundle's `documents`, which holds only the
documents the result touched. 225 and 1280 were not among them.

**Fix.** When the bundle lacks the document, the check uses S6's own `superseded.page` on the
record, which S6 sets from the document's official URL whenever it resolved one. The test asserts
both links stay verified.

**Affected.** Nothing published; caught before any report.

## C69 — The benchmark told the model about SQ-0001 outside the contract

**Symptom.** `s8-generation-input-1` gave the model only a warning's registry id (`SQ-0001`).
The model cannot disclose an inconsistency it is not told about. The S8-B harness worked around
this by adding the registry's `disclose` and `never` notes as an undocumented `<harness_notes>`
block on B08's prompt, so the benchmark would have measured an input that production does not
build.

**How found.** S8-B report (F26); S8-B completion brief §3.

**Root cause.** The S8-A generation input copied the citation's warning ids and dropped the rest
of the S6 warning and registry entry.

**Fix.** `s8-generation-input-2` adds a `source_quality` channel. Each entry is the registry
entry's verified disclosure: the affected source and provision, the citations that carry it (and
only those), the description, the supporting quotations (`content_type: source_quotation`), the
scope, version restriction and interpretation, and provenance. `build(bundle, registry)` refuses
a registry whose fingerprint is not the annotation's. It also refuses to build when a warning is
carried and no registry is given, or when an entry lacks its verified fields.
`check_generation_input(gi, bundle, registry)` checks the channel against the bundle and the
registry. Compaction carries it unchanged (`s8-compact-2`). The harness no longer adds notes.
Benchmark inputs were re-prepared as revision r2 (`data/benchmark/s8b/r2`). The r1 declaration
and expectations are unchanged.

**Affected.** B08's prompt only (8,538 tokens, was 7,273; it still needs 16,384). Real-data test:
the B08 phrasing yields SQ-0001 on 9773's paragraph-23 citations only, not on 9658's related
paragraph 23.

## C70 — The memory preflight understated what loading the model needs

**Symptom.** The 4,096 preflight passed B09 (8,869 MiB commit free against 8,424 required).
During the load, commit headroom fell to 503 MiB, and the watchdog unloaded the model before the
case began (F28).

**How found.** The B09 pilot attempt, 2026-12-24.

**Root cause.** The guard's footprint (7,400 MiB) and commit margin (1,024 MiB) came from the
probe load's **settled** values: about 6.7 GB less commit after the load, read without accounting
for page-file growth. Three quantities had been treated as one:

| quantity | what it is | measured |
|---|---|---|
| loading peak | the highest rise in system-wide commit charge while the model loads | ≥ 9,620 MiB at the stop (lower bound; the load had not finished); 9,230 MiB at the lowest point of the completed probe load |
| settled usage | the rise once loading is over | 8,361 MiB (probe) |
| system-wide commit consumption | charge = commit limit − commit available; includes every process, and Windows may grow the limit (page file) during the load | the figures above are rises in this, **not** the model's own allocation |

**Fix.** The commit requirement is absolute per context (`COMMIT_REQUIRED_MIB`, approved):

| context | before | now |
|---|---:|---:|
| 4,096 | 8,424 | 11,200 |
| 8,192 | 9,224 | 12,000 (derived the same way; not set by the approval; no case uses it) |
| 16,384 | 10,824 | 13,500 |
| 32,768 | 13,824 | 16,500 |

Each figure already includes the 1,024 MiB margin and the 512 MiB watchdog floor, so nothing is
added twice. The RAM requirement (settled footprint + 2,048 MiB), watchdog floors, paging
threshold, time limit and emergency unload are unchanged. The figures are provisional safety
estimates. A pass is necessary for a load and never sufficient. Tests: `tests.test_compact`,
"memory preflight (C70)": B09's own readings are refused; each context has its own requirement;
RAM and commit are each checked alone; the boundaries hold; the watchdog is unchanged; an
interrupted load records no completed case.

**Affected.** No result: the failed attempt is kept as recorded and is not counted.

## C71 — Ollama updated itself, so the declared benchmark environment no longer existed

**Symptom.** Before the pilot, the harness's identity check returned `matches: False`: Ollama was
0.40.26, and the r1 declaration names 0.40.25.

**How found.** The identity check, 2026-12-27, before any model load.

**Root cause.** Ollama's Windows app installs its own updates when it starts (2026-12-25, 18:30).
The harness had one place for a version, `MODEL`, which is inside the cases digest. The version
could not change without also changing the declaration.

**Fix (approved).** `data/benchmark/s8b/environment/s8b-env-1.json` records the declared and the
approved version, the reason, what was verified unchanged and that no result exists under 0.40.25.
The harness pins the amendment's digest and accepts 0.40.26 only: 0.40.25, any later version, and a
missing, edited or mismatched amendment are all refused before a load. Every run record carries the
actual version and the amendment's id and digest. A run also refuses to overwrite an earlier record.
`MODEL`, the cases digest, r1, r2 and the earlier B09 record (0.40.25) are unchanged. Tests:
`tests.test_compact`, "environment amendment (C71)".

**Affected.** No result. It can happen again at any Ollama start; the check will then refuse again.

**Also recorded, not a code error.** B09's declared note calls an unverified consolidation document
1798's *only* link. The input also carries five verified consolidations (R2-R6). The expectation
still holds: all six are `consolidates`, none ends 1798. Recorded before generation in
`data/benchmark/s8b/clarifications/s8b-clar-1.json`; the declaration is unchanged.

## C72 — The commit requirement was still too low

**Symptom.** B09's load raised commit by 10,914 MiB. With exactly the 11,200 MiB that C70 asked for,
286 MiB would have been left, under the watchdog's 512 floor.

**Root cause.** C70's basis was an unfinished load, a lower bound, and it ignored the generation phase.

**Fix (approved).** 12,900 / 13,700 / 15,200 / 18,300 MiB at 4,096 / 8,192 / 16,384 / 32,768: B09's
measured generation peak (11,328) plus calculated KV growth, plus margin and floor, counted once. RAM
requirements and every other guard are unchanged. B01 then used 12,557 MiB at 16,384.

## C73 — A failed safety reading did not stop the run

**Symptom.** None in a result. Found by reading the harness.

**Root cause and fix.**
- If the memory or paging readings failed, the watchdog's threads ended silently and the model ran on
  unguarded. Now nothing loads until both readings arrive, and 30 s without either one stops the run
  and unloads the model.
- The 15-minute limit was checked only when output arrived, so it did not act while a prompt was being
  processed. It and the watchdog are now checked twice a second and cut the request.
- An error in the run could leave the model loaded. It is now always unloaded.
- Completed, interrupted and not-executed cases carry a `status`; evaluations never overwrite.

No threshold changed. Tests: `tests.test_compact` (`lost_readings`, `cut_connection`).

**Also corrected.** F29 said B09's page reads were "mostly file reads, not swapping". The records
support that but do not prove it (F30).

## C74 — The first monitored run labelled five columns wrongly

**Symptom.** B01's record shows a thermal zone of 2 K and a "limit flag" of 83.

**Root cause.** `typeperf` sometimes leaves a counter out of its header but not out of its rows (1 of
8 tries). Every later label then moves by one.

**Fix.** Header and row lengths must agree, or typeperf is restarted; after five retries the fields are
unavailable. B01's raw files are as written; `pilot3_summary.json` holds the corrected labels. The
thermal throttle reasons are lost for that run. The watchdog reads one counter of its own and was not
affected.

## C75 — The model was never told whom a rule applies to

**Symptom.** B01 answered with the housing-finance minimum (₹20 crore) as if it were the minimum for NBFCs
(F30). The generation input said only `explicit_applicable` and `overlap_not_established` for that passage.
It did not say that the document's own applicability clause names housing finance companies.

**How found.** Tracing the scope record of `12939` stage by stage, before changing anything.

**Root cause.** `_source()` in `src/generate/generation_input.py` copies `scope.status` and the outcome of the
comparison with the question. It drops the stated group, the quoted statement and its clause, the exceptions and
the basis of an overlap. Extraction and the evidence bundle were right; compaction is lossless and passed the
loss on. "Housing Finance Companies" was still in the document's title and passage, so the loss **contributed
to** B01's error. It does not fully explain it.

**Affected.** 6 of 8 citations in B01 and B11, 5 of 8 in B07, none in the other eight cases.

**Fix.** `src/generate/scope_label.py` (`s8-scope-label-1`) takes the group, exact words, clause, exceptions and
basis from the bundle's own scope record. It never uses a title and never turns "not stated" into a group. HFCs
and NBFCs are not treated as exclusive: the label says that the overlap is known and that the rule's reach to
NBFCs in general is not established. The bundle, `s8-generation-input-2` and r2 are unchanged. The old loss
survives only in configuration B, a control that `benchmark_views.messages` refuses outside an experiment.

Tests: `tests.test_scope_label`, `tests.test_model_view`. Whether a model now answers B01 correctly is unknown:
nothing has been run.

## C76 — The compact input dropped a condition and left cited records without names

**Symptom.** None in an answer: found by comparing r3's inputs with the internal evidence before any run.

- B01: 12939's rule applies to HFCs "registered under Section 29A of the NHB Act, 1987". The compact view kept the
  group and the Chapter IX exception, not that condition.
- A document named only by a relationship or withdrawal record had a number and no title or reference. In B09 this
  was all seven documents, including the one that the question asks about.

**Fix.** `s8-model-view-2` quotes the whole applicability sentence. `s8-record-names-1`
(`src/generate/record_names.py`) adds title, references and issue date, for identification only. The prompt became
`s8b-prompt-3`. r3 is unchanged; r4 holds the new inputs and `r4/amendment.json` says what changed, why, and which
comparisons no longer isolate one cause.

**Known, not fixed.** The scope extractor quotes one sentence, so follow-on sentences are missing (12939 paragraph 4,
12957's list). Some corpus titles are only reference strings (7394, 9078, 9913).

## C77 — Three wrong statements about how Ollama identifies and prompts a model

- **Template.** r3 says that `qwen3:4b-instruct` gets one extra line break after the system text. That is the registry's
  template. Ollama 0.40.26 uses the one inside the weights file, which gives plain ChatML. Token counts are the same.
  The first gate refused because the approval pinned the registry's template; it now pins the one in use.
- **Digest.** `s8b-env-1` calls 6cc76deb… the 14B's manifest hash. It is the hash of Ollama's own copy, which has one
  more entry. The registry's digest is 7cdf5a01…. The first version of the runner compared the two and would have
  refused the right model. No run was affected.
- **Thinking flag.** llama-server was expected to log `thinking = 0` for the 4B. It logged 1. The prompt had the counted
  2,130 tokens and no thinking text was produced.

Tests: `tests.test_benchmark_runner`.

## C78 — Applicability statements under another heading are missed, and the model is told there is none

**Symptom.** B01's input says that 12952 is `applies_to not_stated`. Its paragraph 3 names seven groups, HFC among them,
and eight excluded groups.

**How found.** Reading the applicability clause of every document cited in B01 before running it.

**Root cause.** `read_statement` in `src/generate/scope.py` reads only chunks whose heading says "Applicability". In
12952 the paragraph is inside a chunk headed "Introduction". The compact view (C75, C76) passed the loss on.

**Affected.** 21 documents have a statement that is found; 26 more use the same wording under another heading (matched
by pattern, not all read). Declared cases: B01, B07 and B11 (12952), B07 also 12977, perhaps B02 (1289).

**Not fixed.** The brief says to stop and to add no input revision. B01 was not run
(`data/benchmark/s8b/r4/b01-hold.json`). C76 said that the known gaps were follow-on sentences; that was incomplete.
Proposal: `phase5_s8b_generation_corrections_proposal.md`.

**Later:** fixed in `s8-scope-2` (C79, C80, F34).

## C79 — The preservation check could not see what was already lost

**Symptom.** B01's r4 input passed every check, and 12952's applicability statement was missing from it.

**Root cause.** `model_view_check` compares the text for the model with the generation input. The statement was lost
earlier, in the extractor, so both sides lacked it. Passing meant "nothing lost since the bundle", and the reports did
not say that this left extraction completeness unproven.

**Fix.** Four layers, checked and reported apart (`src/generate/evidence_validation.py`, `benchmark_r5 validate`):
A extraction against readings of the source, B bundle against the parsed files, graph and withdrawal records,
C text against the bundle, D messages against their hashes. A test shows that revision 1 of the extractor fails
layer A on 12952 and the old B01 bundle fails layer B, while its r4 text still passes layer C.

The extractor is now `s8-scope-2`: a statement is found by its wording, not by a heading. It keeps the whole quotation,
included, excluded and partly included groups, its reach and its place. Revision 1 is kept as `scope_v1.py`, only to
reproduce r2 to r4.

## C80 — The scope audit missed two forms, and its record claimed more reading than was done

**Missed forms.** After the audit, 19 more documents turned out to hold a statement: an exclusion in a later Part, or
"Application To all Scheduled Commercial Banks (except ...)", which has no verb. The extractor reads both now. One, 7395,
is in the audit as "none, a known miss", so audit and extractor disagree there. The other 18 are not in the audit.

**Overstated record.** `scope-audit-1.json` said that every verdict was typed after reading the statement in the source
with its surrounding structure. Checked against the session's own output, that holds in part:

- 82 verdicts were typed from excerpts of the source, of limited length, before the new extractor existed. Four of them
  were changed after its output was seen (5809, 12256, 12669, 12704);
- 17 were added from the extractor's own shortened quotation. Agreement there proves little.

**Fix.** The file says so, every verdict carries its `basis`, and the validation counts the two groups apart. No person
has reviewed the audit.

## C81 — A check of B01 took letters for rupees

The first validation reported an amount in passage E6.1 of 12952. The pattern read the end of "transferors," as "Rs,".
Reading the passage showed no amount. The pattern now needs a word start and a digit, with a test.

## C82 — Two labels in the model's input invite a wrong reading

**Symptom.** Found by reading the acceptance answers (F38), not by the input check before them, which passed.

- `corpus withdrawn` names the collection a document sits in. Nothing in the prompt explains it. In A01 and A02 the model took
  it as a withdrawal: "not established due to its withdrawal status", "does not apply after the withdrawal date". No withdrawal is
  recorded there. Real documents of the withdrawn collection carry the same label.
- A05's record states a replacement of the whole document and also `order not_established`, because no dates are held. The model
  repeated both: 990007 replaced 990006, and it is not known which came first.

**Also.** The overlap note prints internal notes ("12719 para 2, F16"); A02 copied them into its answer. Citation ids are described,
not listed, and four answers invented `E1.1:clau-4`, the shape of a clause id.

**Status.** Not fixed: the contract may not change after the answers were seen. One run each, so the cause is likely, not proven.

## C83 — The automatic check for "in force" reads claim statements only

A03 says "the rule was in force at the time of the query" in its limitations. The check did not flag it. It also cannot see that a
claim names another group than its source (A10), which needs R25's check. **Not fixed.** Earlier reviews read the answers in full,
so none of their verdicts depended on this check.

## C84 — The two Qwen3 models were asked to write their fields in a different order

**Symptom.** The 4B's answers have their fields in alphabetical order, the 8B's in the order that our schema declares.

**Found.** While reading the 8B's answers. The request comparison before the runs passed: the requests are the same.

**Cause.** Ollama uses the template inside the 4B's weights file, and on that route it re-encodes the schema, which sorts the fields. For the
8B it renders the prompt itself and passes the schema as it is. So the 4B writes citation ids and qualifications before the statement, and the 8B
after it.

**Effect.** The comparison of the two models has one difference more than planned. It does not touch any verdict. It limits what the comparison can
show (F40). The 14B took the 8B's route.

**Status.** Recorded, not fixed. A later contract should fix the order for every model and check it.

## C85 — The overlap note can be read as permission to generalise

The input says "HFCs are treated as a category of NBFCs" next to a rule that is stated for HFCs. The 8B gave the HFC rule to NBFCs in A02 and
quoted this sentence as its reason. C82 named only the internal reference inside the note. The same row says `overlap_not_established`, and a
finding and the quoted source say the same, so the evidence was adequate; the wording is a likely influence, not a proven cause. **Not fixed**: the
contract was not to change.

## C86 — The scope reader gave one item's statement to a whole page, and missed two statements

**Symptom.** Ten of the 64 documents read in the second scope audit had a wrong scope record under `s8-scope-2`.

**Found.** By reading the saved RBI pages with a separate reader and writing the verdict before comparing (`audits/scope-audit-2.json`).

| Documents | Defect |
|---|---|
| 5073, 5825, 8160, 9005, 9835 | A compilation reprints several circulars. The statement of one item was used for all of them |
| 12543 | "it has been decided to extend the same to Government NBFCs" was not read as a statement |
| 8168 | "the instructions contained in the master circular" was not read; a doubtful later sentence was used instead |
| 6585, 7409, 9830 | An exclusion of Core Investment Companies *that are not systemically important* was also recorded without its condition |

9082 and 9773 have the wording of the last row and changed with it. No other document of the corpus changed.

**Fix.** `s8-scope-3`, with a test per defect against the recorded verdict. Revision 2 is frozen in `scope_v2.py`, so r5 still reproduces. No
passage, ranking, eligibility, graph or index changed. Of our inputs, B02, B05 and six development inputs got another scope result;
in B03, B04, B08 and B10 only the listed exclusions changed.

**Left as it is.** Eight old Directions say they apply "to every company which is a financial institution but ...". Their scope stays unsettled.

## C87 — The input wording of C82 and C85 is corrected, and the check of C83 now reads every text

`s8-model-view-4` no longer prints the collection a document sits in, names the replacing and the replaced circular, lists the only ids that can be
cited, uses plain sentences without our own references, and says of an HFC rule: "The statement names housing finance companies (HFCs), not NBFCs in
general. Do not carry the rule over from one to the other." `s8-claim-check-1` tests claims, conflicts, limits and unanswered parts alike.

**Not shown.** Whether a model reads the new wording better. No model has seen it.

## C88 — The new view refused a question about a date after our snapshot

**Symptom.** Rendering stopped at DEV-30: no plain sentence for the date limit `after_snapshot`. The 21 benchmark and acceptance inputs had passed.

**Cause.** The sentences were written from the codes seen in those inputs, not from the list in the code. **Fix.** All seven date limits have a sentence, and a test now
takes every finding and date-limit code from the source. The refusal itself was right: an unknown code must not be printed raw.

## C89 — The claim checker was wrong on text it had not seen

**Symptom.** Its first run on 109 stored model texts accepted 11 that should be withheld (7 only against the new contract, 4 wrong) and rejected 3 right ones. On a
second table of 36 statements it accepted 5 of 16 wrong ones.

**Cause.** Word lists built from the failures already known. Examples: "The date of withdrawal is not established" takes a withdrawal for granted; "All NBFCs" was
accepted for a source that covers some; a change "in March 2020" took its date from the question.

**Fix.** General rules, not single sentences. A third table was then run once and the checker left alone: it still accepts 8 of 18 wrong statements (F44). **This is a
limit of the method, not a bug to be fixed with more words.**

## C90 — Models ran in a task that forbade it, and one of them was not reported

**Symptom.** The brief of the contract redesign (27 December) said that no model may be loaded or run. The bge-m3 query encoder ran for the 44 development inputs and inside
the test suites. That was reported. The **reranker** also ran, inside `test_rerank` and `test_benchmark_rerank`, in both full test runs. That was not reported, and
`r6/source-transition.json` says the opposite.

**How found.** By reading which suites load a model before starting the next full run.

**Root cause.** "All suites passed" was treated as harmless. Nobody checked what the suites load.

**Fix.** Recorded as an instruction deviation in `r6-infra/model-use-record.json`; the older records are protected and stay as they are. Full runs now use a guard that refuses rerankers,
generators, Ollama and outside connections and logs every encoder load. `test_rerank` has a switch for its synthetic part; `test_benchmark_rerank` has none.

**Effect.** None found on any result. No generator ran.

## C91 — A draft circular is used as a rule

**Symptom.** 3543 is a covering letter with a "Draft Circular - For Comments" of 21 May 2007. Its paragraph 3 ("It has now been decided to prescribe that: no deposit taking NBFC will be
permitted to accept deposit, if its NOF is less than Rs. 200 lakh") is offered as rule text in DEV-13. The word "draft" stands in another chunk.

**How found.** By reading the 13 cited documents that no audit had judged.

**Root cause.** The official withdrawal list names it like any circular, and no step asks whether a page is an instruction at all.

**Not fixed, awaiting approval.** Proposed: one reviewed entry that marks it as a draft, and no draft as rule evidence. 1149 is the only other page whose opening calls itself a draft.
**Docs affected:** 3543 (perhaps 1149). DEV-13 is blocked. B01, B06 and B11 only count it among circulars not used.

**Update 2026-12-28.** The correction is approved as a separate, bounded eligibility task. It is not part of r7.

**Corrected 2026-12-29 in eligibility revision 2; r7.3 and the first index are unchanged.** Two more drafts were used the same way: 1149 (eligible from 24 January 2008) and 1330 (never eligible, but for want of a date). `data/graph/regulatory_status.jsonl` holds a status with its quotations. A draft needs its own page heading and one more fact; a mention of a draft is not enough (4243 and 4395 mention one and are the rule). A draft is never eligible and has no search entry. It stays readable as contextual evidence with that label. **Docs affected:** 3543, 1149, 1330: 18 search entries gone.

## C92 — A relaxation for six months counts as a rule for seven years

**Symptom.** 11422 (29 November 2018) relaxes the holding period for transactions "carried out during a period of six months". Our data ends it only with the withdrawal of 28 November
2025, so DEV-14 gets it as rule text for November 2021.

**Root cause.** Only replacements and withdrawals end a text. A provision that states its own end is not read.

**Not fixed, awaiting approval.** Proposed: a reviewed list of such provisions with their quotation. How many there are is not known. Whether RBI extended this one was not checked. **Docs affected:** 11422.

**Update 2026-12-28.** Approved together with C91 as a separate task. Not part of r7.

**Corrected 2026-12-29 in eligibility revision 2; r7.3 and the first index are unchanged.** RBI did extend it: 11567 to 31 December 2019 and 11775 to 30 June 2020. Neither was linked to 11422, so a bare "six months" would have ended it 13 months too early. `data/parsed/temporary_validity.jsonl` holds ten rows with period, extensions and quotations. Seven chunks now end at their own date: 11422, 11567, 11775, 11396, 4845 and two of 11925 (the last with an end that is not established). **Two rows are not applied:** cutting the lapsed part out of 11442 and 11949 makes a text that has no embedding. 4716 names a temporary measure without a date and is left as it was. **Not complete:** 76 documents with such wordings were not read (`temporal_status_review.json`).

**Completed 2026-12-29 for the two waiting rows.** The two shortened texts of 11442 and 11949 were embedded in one approved run, and index revision 3 (`data/index/v3/`) uses them: the whole text until the last day, the text without the lapsed words after it. The 76 documents are still not read; the plan is `temporal_review_plan.md`.

## C93 — A right answer cannot always get the right status

**Symptom.** Three effects of the frozen answer construction (`s8-answer-1`), seen with answers written by hand:

- **Asked group with a condition.** N01 asks about "banks that operate shared cash-counting centres", exactly whom its circular covers. The asked group is stored as `bank` alone, so the
  program always adds "a rule that is shown to cover banks in general" as an unanswered part. The status can never be `answered`. N05 gets the same needless line.
- **Two asked groups.** N04 asks about banks and HFCs in two periods. One covered group in a period is enough, so an answer without the two gaps is shown as `answered`. The specification,
  section 6, says that the asked group in each period needs its own claim.
- **A defective printed figure.** For N07, quoting "fifteen (21) business days" in a claim gives `partly_answered`. Without a claim the program does not show the defect at all.

**How found.** While validating the independent cases, before any run. No model was involved.

**Root cause.** `answer_build.build` asks whether *any* asked group matches in general, and `_limitations` lists defects only for sources that a shown text cites. In N04 one of the notes in the
evidence also says "stated for other kinds of institution than the one asked about" although one of the two groups is covered.

**Not fixed.** The implementation is frozen, and these cases may not shape it. A later fix is a development correction, and N01, N04, N05 and N07 are then no longer unseen tests of it.
**Docs affected:** none of the corpus.

**Update 2026-12-28, corrected in r7** (`s8-answer-2`, offline only): one state for each asked period and group, with its condition; an assumed start makes the answer partial; defects come from the source register. r6 keeps the fault.

## C94 — The length limit cuts right claims, and the checker then drops them

**Symptom.** On frozen r6, 6 of the 8 withheld texts of N01 to N08 end in the middle of a sentence. N03 loses its 7.25% minimum although only the word "month" is missing. N01 loses its ordinary deadline.

**How found.** By reading the nine runs of approval B.

**Root cause.** The output format stops a claim at 240 characters and a note at 140 (`claim_check.BOUNDS`). The prompt does not mention it, and the check `cut` withholds what is cut.
A text that is cut right after a full stop is not noticed: B01 shows a sentence that ends in "(e.".

**Not fixed, awaiting review.** Proposed: higher limits, a request for short sentences, and a cut recognised by its length alone. **Docs affected:** none of the corpus.

**Update 2026-12-28, corrected in r7** (`s8b-answer-schema-3`, offline only): no length in the output format; 1,000 and 400 characters are tested afterwards and count as a technical fault. The cut r6 texts stay lost.

## C95 — A claim can cite a real passage about something else

**Symptom.** N05 says that the adjustment schedule must go through the Quartz Portal and cites clause 9, which says this of another filing. The checker found nothing. In N02 it did not notice that "at least" was lost.

**Root cause.** The checker compares figures, dates, groups and relationships, not what the duty is about and not the direction of a limit. Both limits of the checker were known (F42 to F44); this is the first false duty
that reached a reader in an unseen case.

**Not fixed, awaiting review.** Proposed: withhold a claim when a term of the question that it uses is missing from the cited passage but stands in another one. First measure how many right claims this drops.
**Docs affected:** none.

**Update 2026-12-28.** Root cause found: the wording check first removed every word of the question. Corrected in r7 (`s8-claim-check-2`), together with the lost "at least". The check still compares words only, see F51.

## C96 — "Not answered" lines are not compared with the evidence

**Symptom.** 4 of the 6 lines in N01 to N08 are false: the supplied clause answers the point, twice in a claim shown just above. All were shown.

**Root cause.** The checker tests such lines for figures and wording only. **Not fixed, awaiting review.** Proposed: head them "The generated answer does not cover" and drop a line that a shown claim answers.
**Docs affected:** none.

**Update 2026-12-28, corrected in r7**: the model's list is shown only as what its answer leaves open; gaps come from the evidence.

## C97 — The answer gives a false reason for withheld texts

**Symptom.** "3 generated statements were left out because the evidence does not support them." In six answers (N01 to N05, N07) this is true for one text only. The others were cut or held an internal id.

**Root cause.** `answer_build` has one sentence for every reason. **Not fixed, awaiting review.** Proposed: say "incomplete" or "did not pass the checks". **Docs affected:** none.

**Update 2026-12-28, corrected in r7**: technical reasons, failed comparisons and source defects are told apart.

## C98 — Numbers written as words were never compared

**Symptom.** "By the end of the tenth business day" passes the r6 checks against a clause that says "third business day". The same holds for "five calendar months".

**How found.** While looking for the cause of C95.

**Root cause.** `claim_check` reads number words only directly before a unit, and no ordinals at all.

**Fix.** `claim_check2` (r7). r6 is frozen and keeps the fault. No r6 output is known to have been wrong because of it. **Docs affected:** none.

## C99 — The r6 check for "at least" cuts words in half

**Symptom.** The window around a figure is counted in characters. "Capital" can become "cap", which the check then reads as a maximum.

**How found.** A row of the first unseen r7 table.

**Fix.** r7 has a window of its own that ends at whole words. r6 is frozen and keeps the fault. **Docs affected:** none.

## C100 — Faults in drafts of r7, found before the freeze

- Paragraph numbers were read as figures, so two clauses numbered 18 and 19 with the same sentence were reported as a conflict of sources. Found by running all 21 development inputs with an empty output.
- The month "May" was read as a permission. Found by the replay of N04.
- A clause for "NBFCs other than HFCs" could support a claim about HFCs, "the same bank" was read as a wider group, and a figure for days also matched months. Found by the test tables.

**Fix.** Each was added as a failing test first, then corrected. **Docs affected:** none; no r7 output existed.

## C101 — My list of "model-free" suites held one that loads the encoder and one that reads gold questions

**Symptom.** During the r7 regression `test_compact` tried to load bge-m3, and the guard refused. `test_eligibility` stood later in the list; its last part checks the 200 gold questions, which the task forbade.

**How found.** By searching the tests for the names of the gold files while the run was going on. The run was stopped before `test_eligibility` started, so no gold data was read.

**Root cause.** The same as C90: the list was made from what the suites test, not from what they open.

**Fix.** `r7/run_guard/suites.sh` holds the corrected list. The guard still blocks only models and connections, not files. **Docs affected:** none.

## C102 — A bare year before a comma is not read as a date, and a wrong claim was stopped only by that

**Symptom.** In the r7.1 run of B09 all six claims were withheld with "2010 is not in the cited evidence" (2009 to 2015). The years stand in the cited records.

**How found.** By comparing the reason in the check record with the record itself, then trying sentences with and without the comma.

**Root cause.** The pattern for a bare year in `claim_check.dates` refuses a year that a comma follows. The year is then compared as a plain figure with the cited passages, and a relationship record has none.
"In 2010." and "in May 2010," are read rightly.

**What it hid.** Claim 1 names a circular that its record calls not identified. Without the fault the claim is shown under a condition and the status becomes partial. The clean answer was partly luck.

**Fix.** In r7.2 (`claim_check3.py`), both parts together; r6, r7 and r7.1 stay as they are. Until then: repairing the pattern alone would let the wrong claim through, so both belong in one change, after a decision of the review.
**Affected:** five right claims of B09 on r7.1. No saved r5 or r6 response has such a year. **Docs affected:** none.

## C103 — The pre-flight does not see what else uses the machine

**Symptom.** B09 on r7.1 ran at a quarter to half of the r6 speed and ended with a safety stop for severe paging (13 of 159 readings; 10 end a series).

**How found.** The monitor shows the GPU 58% busy during the load and 1.4 GB of its memory in use after the unload. The list of programs, read afterwards, showed a game with 6.6 GB of memory.

**Root cause.** `preflight` checks free memory, power, model and runtime, not GPU use by others. The free memory was 4.7 GB lower than before the r6 run. That was seen and not followed up.

**Fix.** None in code. Before a series, look at GPU use and running programs by hand. **Docs affected:** none. The timing of this run is not used as a speed of r7.1.

## C104 — An open part that the model names is believed even when a claim answers it

**Symptom.** N01 and N03 on r7.1 give the complete rule, then list "later deadline usage" and "which balances and co-lender shares counted" as open. The status becomes partial instead of answered.

**How found.** Reading the final answers against the expected ones. Rebuilt offline without the line, both are "answered".

**Root cause.** The program drops an open part only when the words of a shown claim cover it. Here the claim answers it in other words.

**Fix.** In r7.2 (`open_parts.py`); r7.1 stays as it is. **Affected:** N01 and N03 on r7.1. N03 had the same line on r6. **Docs affected:** none.

## C105 — `temporal_certainty` says "established" when no source was used

**Symptom.** B01 on r7.1 has `start_dates_established: true` and an empty list of sources, while its quoted clause rightly says that the start date is not established.

**Root cause.** The field looks at the sources of shown claims only. With no claim, nothing contradicts "established".

**Fix.** In r7.2 (`answer_build4.py`): `state`, and null when nothing was assessed. The text for the reader was right, only the data field is wrong. **Affected:** B01, and any answer without a claim. **Docs affected:** none.

## C106 — "Twenty-fifth" is read as "fifth"

**Symptom.** `quantities("by the twenty-fifth day")` gives 5, "thirty-first" gives 1, and "within twenty-five days" gives 5 days.

**How found.** By a probe of new lines for C104: a later deadline on the twenty-fifth was taken for an earlier one.

**Root cause.** The lists of number words in `claim_check` and `claim_check2` have no compound words, and a hyphen counts as the start of a word.

**What it means.** A claim "by the fifth day" passes the check against a source that says "by the twenty-fifth day". That is a wrong figure shown as consistent. Tried and confirmed.

**Fix.** In r7.3 (`claim_check4.py`, frozen r7.2 unchanged). Number words that belong together are found first. A regular number up to 999,999 is read whole. Any other compound ("one-fifth", "two dozen", "one and one fourth per cent", "2½ years") gives no figure at all; in a claim it leaves the claim unresolved, unless the cited text has the same expression.

**The defect was wider than the symptom.** Cardinals had it too: "two hundred days" was read as 2 and 100, "one hundred and twenty days" as 20. In the parsed circulars r7.3 reads other figures in 191 of 9,479 chunks, for example 25 per cent where r7.2 read 20 and 5. My first draft still cut "eight hundred and ninety thousand" and "one and one fourth per cent", and lost the first figure of "one to three years". A sweep over generated numbers and the check on real circulars showed that, not my examples.

**Affected:** every revision from r6 to r7.2; the 20 saved responses give the same answers. **Docs affected:** none.

## C107 — Faults in drafts of r7.2, found before the freeze

- N02 got a false open part: "start date of the retention period" was read as the start of the rule. Found by the replay. The old rule had dropped the line because of shared words.
- Two real gaps were called answered: a deduction in words that no list had ("shall be left out"), and "minimum" for a figure that the source does not call one. Found by a first probe of 18 new lines (4 errors).
- A claim that calls only the *date* of a link uncertain passed as an uncertain link.
- The frozen word shortener makes "shar" of "shares" and leaves "share". `open_parts` has its own; the frozen one is unchanged.

**Fix.** Each as a failing test on another subject first, then corrected. A second probe of 16 new lines had no error. **Docs affected:** none; no r7.2 output exists.

## C108 — An answered part is called open when the passage says "it" (not fixed)

**Symptom.** The passage gives a second deadline as "the company may submit *it* by the twenty-fifth day". The answer states both deadlines. The model's line "when a later deadline applied" is still listed as left open, so a complete answer becomes partial.

**How found.** One line of the r7.2 probe stayed wrong after C106 was fixed. The r7.2 packet named C106 as its cause. That was only half of it: with "25th" in figures the result is the same, and with the thing named again it is right.

**Root cause.** `open_parts` accepts a second figure as an alternative "for the same thing" only when the two sentences share two content words. "It" shares none.

**Fix.** None. It is no number defect and needs its own approval. The error is on the careful side: a needless "partly answered", no wrong statement. **Affected:** r7.2 and r7.3. **Docs affected:** `r7.2/review-packet.md` section 4, which is frozen and stays as it is.

## C109 — A comparison of two multi-month periods cannot be read (refused since 2026-12-29)

**Symptom.** The frozen loader refuses the independent case P03. The question compares "1 July 2063 through 30 September 2063" with "1 April 2064 through 30 June 2064"; the reader finds three single days.

**How found.** Offline validation before the r7.3 acceptance run. 28 other wordings of two three-month ranges were tried; none is read.

**Root cause.** `query_parser` takes each side of a comparison as one day, month, year or financial year. A range is only read as one asked period. The author's format page allows any period and does not say this. **Fix.** None; the reader is frozen. **Affected:** every question that compares two ranges, also outside the benchmark. **Docs affected:** `r7.3/author-handoff/case-format.md`, frozen.

**Corrected 2026-12-29 as a refusal, not as support.** Outside the loader it was worse than a refusal: some wordings came back `ok` with a date nobody asked for. Causes: a first date without a year is dropped ("1 July to 30 September 2021" becomes 30 September), and a second pair of compared dates overwrites the first. `src/retrieve/query_guard.py` stops a comparison whose periods were not all read, with `unsupported_date_expression` and no date. Of 774 invented unsupported wordings the parser passed 248 and the guard passes none; the wordings and the guard have the same author. The 44 development phrasings read as before. The original P03 and version 2 were not run again.

## C110 — A bank that plainly meets the condition is treated as covered only in part (not fixed)

**Symptom.** The circular covers banks "that provide online funds transfers to customers"; the question is about a bank "restoring online funds transfers". The answer says that it is not settled whether the bank is covered, and becomes "partly answered" for every correct output that was tried (4 of 4, case P02).

**How found.** Hand-written correct outputs through the frozen r7.3 checks, before any run.

**Root cause.** Whether the question meets a condition is decided by comparing words. **Fix.** None. The error is on the careful side. **Affected:** r7 to r7.3. **Docs affected:** none.

## C111 — A reference without a slash is read as a figure (not fixed)

**Symptom.** P04 on r7.3: the check says "37 is not in the cited evidence" and "64 is not in the cited evidence" for a claim that names MEREVALE-ESCROW-037 and -064.

**How found.** Reading the findings of the withheld claim. Confirmed with a probe: `quantities("MEREVALE-ESCROW-037 was withdrawn")` gives 37; a reference with a slash gives nothing.

**Root cause.** `claim_check._REF` knows a reference by its slash. **Fix.** None. The claim was wrong anyway, but a right claim with such a reference would be withheld. **Affected:** r6 to r7.3; in practice references like the invented ones, as RBI references usually contain a slash (not measured). **Docs affected:** none.

## C112 — The fallback leaves out the clauses that hold the answer to a two-part question (corrected in S8-C)

**Symptom.** P03 version 2: all claims were withheld, and the final answer quotes clauses 4 and 5 (lead time) but not the two clauses with the guarantee amounts. The reader does not learn that something is missing.

**How found.** Comparing the final answer with the required points.

**Root cause.** `evidence_extract.select` wants a clause to share a minimum part of the words of the *whole* question. A clause answers one part of it, so a longer question lets fewer clauses through. **Affected:** r7 to r7.3, every question with several parts whose claims are withheld. **Docs affected:** none.

**Corrected 2026-12-29 in the S8-C component only; r7.3 is frozen.** There were three causes: the measure above; one limit of four passages for the whole answer, with no place kept for a part or a period; and a passage with too few words was named in the trace only, so the reader learnt nothing. `src/generate/evidence_extract2.py` cuts the question at its joints and serves each part, period and asked group once before any gets a second passage, within 8 passages and 10,000 characters. What does not fit is named with its source. A passage stays evidence and never raises a status. On the saved P03 version 2 all four rule passages are quoted instead of two, and the status is the same. P03 was how the fault was found, so this is a regression test and no new evidence. Relevance is still shared words.

## C113 — "When was the filing due" stays open beside the deadline (not fixed)

**Symptom.** P02 on r7.3: the shown claim says "within two business days after service was restored". The model's line "when was the filing due" is still listed as left open.

**How found.** Assessment of the run. It is the defect of C104 again, in a wording that `open_parts` does not catch. **Root cause.** Not investigated. **Fix.** None. The error is on the careful side. **Affected:** P02. **Docs affected:** none.

## C114 — A single range without a comparison loses its first half (refused since 2026-12-29)

**Symptom.** "What was the rule on provisioning from 1 July to 30 September 2021?" comes back `ok` for 30 September 2021 alone. "From July to September 2021" is read rightly, and "from July 2021 to September 2021" asks for clarification.

**How found.** A probe after the C109 correction. **Root cause.** The first of C109: a day and month without a year is no date for the parser. **Risk:** an answer for the last day is shown as the answer for the period. **Docs affected:** none.

**Corrected 2026-12-29 as a refusal, in `src/retrieve/range_guard.py`.** A range of which one end was not read asks for clarification before any search. If the sentence is in the present tense, the lost range even became a question about today. Of 2,790 invented wordings the comparison guard alone let 1,124 through with a wrong date, and now none. The wordings and the guard have the same author. Ranges that were read before are read as before, and C109 behaves as before.

## C115 — Faults in my own work on C91, C92 and C109, found before delivery

- The evidence checker prepares the evidence a second time with the frozen code, which does not know the new reasons, and crashed. It now runs with the new preparation.
- The reasons for five passages that were read and not registered were first written from memory and were wrong or loose. Read again: 9623 clause 4 does hold an interim rule, with the rule that follows it in the same clause.

**Fix.** Both corrected. **Docs affected:** none.

## C116 — Every question that touches one circular of April 2024 stops with an error (corrected in S8-C)

**Symptom.** "What must an asset reconstruction company do on 1 June 2025?" cannot be answered: the text for the model is not built. In the component it came back as `runtime_failure`, "failed in model input".

**How found.** 90 invented questions through the whole component, not by a test written for it.

**Root cause.** The frozen `model_view4.HISTORY` has no word for `timing_unverified_publication_date_unknown`. That is the state of the 37 relationships of 12669, which is effective on publication, on a day that its page does not show. **Affected:** r6 to r7.3, every question about a time after April 2024 whose evidence touches one of these relationships. No benchmark case did.

**Fix.** `src/generate/model_view6.py` uses a second instance of the view with that one word. It says `date_unknown`, as for every other relationship without a known date. **Docs affected:** none.

## C117 — A question that names a group twice cannot be answered (corrected in S8-C)

**Symptom.** "What applied to NBFCs, and may an NBFC ..." stops at the check of the text for the model, or the answer lists the same gap twice.

**How found.** The second round of the same invented questions, 1 of 440.

**Root cause.** The frozen `Evidence2` keeps one entry for each *mention* of a group. The view writes a note for each, and its checker counts one for each kind of group. The checker also refuses a right note if the question names "banks" and "commercial banks" and only one of them is covered.

**Fix.** `Evidence6` in `model_view6.py` has each asked group once, and `_group_notes` checks the notes for each group with its detail. **Affected:** r7 to r7.3, without a benchmark case. **Docs affected:** none.

## C118 — The first register of temporary provisions had one wrong end and missed three right ones (corrected for S9)

**Symptom.** 4845, a liquidity scheme of 2009, was never shown from 1 October 2009. But RBI had extended parts of it: purchases until 31 December 2009, recovery of dues until 31 March 2010. Three provisions that had ended were still offered as rules: the higher tolerance in 417 after 31 March 2002, and the new use of the phase-in in item (i) of the security-receipt provisions of 12952 and 12977 after 31 March 2026.

**How found.** The second agent read the 76 candidate documents and the 41 earlier ones from the sources first, and then compared. It disagreed with the first reading on 14 of 76.

**Root cause.** One date was applied to a whole circular that has three dates for three actions. The two live Directions were read in part only.

**Fix.** `data/parsed/temporary_validity_v2.jsonl` (35 rows). Confirmed ends are applied to the exact sentences. Where the end is not established no date is made up: the passage stays, and evidence, statement check and answer say so. The first register is unchanged. **Docs affected:** 417, 12952, 12977, 4845, and 22 rows in 16 documents that now carry a condition.

## C119 — `config.yaml` names a language model that is no longer used (not corrected there)

**Symptom.** `models.llm` is `qwen2.5:14b-instruct`. All work since S8-B uses `qwen3:4b-instruct`. No code reads that line, so nothing noticed.

**Handling.** The file is frozen with the records of S8-B, so the line stays. The model in use stands in `pipeline.yaml`, and `src/pipeline_config.py` refuses one that the component was not built with. **Docs affected:** none.

## C120 — "The hottest sensor reached 93 °C" was not the whole record

**Symptom.** The closure of S8-B names 93 °C in two runs. Two earlier runs reached 94 °C, and 21 of 47 usable monitor files hold a reading of 90 °C or more.

**How found.** All saved monitor files were read again for the thermal plan. **Root cause.** The closure looked at the runs of r7.3 only. **Fix.** `data/notes/s9/thermal-plan.md`. The closure files are frozen and stay as they are. **Docs affected:** none.

## C121 — I changed `config.yaml`, which is frozen (found by the old suites, undone)

**Symptom.** `test_r6_infrastructure` and `test_benchmark_runner_r71` failed: a frozen file is not as frozen.

**How found.** The first run of all suites, about an hour after the edit. **Root cause.** Before the edit I looked into the lists of `data/benchmark/manifests/` only. `config.yaml` is in a freeze record of another folder, `r6-infra/infrastructure-freeze.json`.

**Fix.** The file is back, byte for byte (`9576df51…`, the frozen hash). The configurations of the pipeline have their own file, `pipeline.yaml`. `tests/offline/verify_protected.py` now reads all lists **and** all freeze records. **Docs affected:** none. No model ran in between, and no result was made with the changed file.

## C122 — A passage whose time is not settled was marked as evidence for the applicable rule (corrected beside the frozen code)

**Symptom.** For a question about 1 June 2012 the trace gives the card of 4845 `role: applicable_rule_evidence` and `supports_applicable_rule: true`. All dated actions of that scheme ended by 31 March 2010.

**How found.** The check of 4845 that the review asked for. The answers were right, so no test of answers could show it.

**Root cause.** The field is set from the filter by date. Since register revision 2 a passage can pass that filter *because* its end is not established, and the field had no word for that.

**Fix.** `src/pipeline2.py` adds `applicable_rule_support` to each card in the trace (`established`, `partly_established`, `not_established`, `none`) and `evidence_validity` to the result. The old fields, the input of the model and the answers are unchanged. The model still sees such a passage under "rule text for this period", with the note that its validity is not established. **An evaluation must read the new field.** **Docs affected:** the 22 qualified rows in 16 documents.

## C123 — "The processor's performance limit fell to 83%" is no sign of heat

**Symptom.** `data/notes/s9/thermal-plan.md` lists it as an open sign of throttling. **How found.** The counter was below 100 in all 6,046 saved samples, also in cool ones, and Windows reports a standing limit of the firmware every day. **Root cause.** The reading was not compared with cool times. **Fix.** The thermal guard does not use it. For the processor there is no usable sign of throttling without administrator rights. **Docs affected:** none.

## C124 — A stop for heat in the reranker was told as a program failure (found by its own test before use)

**Symptom.** `runtime_failure` in place of `safety_interruption`. **How found.** The simulated stop between two texts. **Root cause.** The accepted `rerank.py` wraps every error of its scorer in its own. **Fix.** `thermal.Guard.run` looks for a stop first and raises that. **Docs affected:** none. No model ran.

## C125 — The new heat guard would have stopped almost every question, because the graphics card was asleep (found before use)

**Symptom.** In a recording of 30 minutes the card had no usable reading in 1,722 of 1,797 rows. The guard stops after 5 seconds without one.

**How found.** The recording ran beside the offline tests. The live test of the sensor took ten seconds, which is just less than the time after which the computer switches an idle card off. So it always passed.

**Root cause.** `nvidia-smi` gives "[Unknown Error]" for a card that is switched off, and an old temperature. The encoder and the reranker work without the card, so it sleeps then.

**Fix.** The guard asks Windows for the power state. Off is a valid answer; unreadable without being off is still a stop. The live test now lasts 50 seconds, and the whole guard ran on the real sensors for seven minutes. **Docs affected:** none. No model ran.

## C126 — A real 48 °C would have been taken for a dead sensor (found before use)

**Symptom.** At rest the sensor stayed at 48 °C for ten seconds, between two readings of 49. The guard would have stopped a cool computer. **How found.** The recording at rest reached 43 °C, and I had written that 48 was never seen. **Root cause.** The saved runs behind that sentence were all under load. **Fix.** 48 is no answer only after a jump of more than three degrees. All 4,193 readings of the day pass without a stop. **Docs affected:** none.

## C127 — Evidence whose time is not settled was given to the model as the rule for the period (corrected)

**Symptom.** For 1 June 2012 the text for the model had 4845 under "rule text for this period", with a note that its validity is not established.

**How found.** I described it in the last packet and recommended leaving it. The review rejected that. **Root cause.** The role of a passage came from the filter by date alone. C122 corrected the trace only.

**Fix.** `evidence_v4.py` gives such a passage the role `unresolved_applicability_evidence`, or `historical_context` if its own period had ended, and no support for an applicable rule. Input for the model, claim check, quoted passages, answer and trace all read that role. The frozen instructions know no such role, so the passage is written there as `background_only`, with its note. Passages with only one limited provision stay rule text with the note. Instructions and output format are unchanged. **Docs affected:** 16 qualified rows with an entry in the index: 8 for the whole passage, 8 for one provision. The other 6 were never eligible.

## C128 — The older ways to a real model had no thermal guard (closed)

**Symptom.** `src/pipeline.py`, the benchmark runners, the index builders and the baseline could load a real model without any watch for heat. **How found.** The review asked for every path. **Root cause.** The guard was built into the new entry only, and the older files are frozen.

**Fix.** `src/model_gate.py`, installed by `src/__init__.py`, locks the model classes and the requests to Ollama for all code of this repository unless the guard is running with real sensors and an approved policy. No frozen file was changed. **Consequence:** the baseline and the encoder runs also refuse now. Phase 6 needs a guarded way for them. **Limit:** it does not hold for programs outside this repository.

## C129 — A graphics card that stops answering during generation would have counted as switched off (found before use)

**Symptom.** "Switched off" was a valid state at any time (C125). **How found.** The review asked for the difference between an inactive card and a missing sensor during use. **Root cause.** The guard did not know when a model is in the card. **Fix.** From the end of the load to the unload, "switched off" counts as no reading in `thermal2.py`, and the guard stops after 5 seconds. **Docs affected:** none. No model ran.

## C130 — Reading the index heats the processor over the limit, and a test wrote a real stop file

**Symptom.** On 30 December 2026 at 12:18 `tests.test_pipeline2` ended with a thermal stop: 93 °C, limit 90, nothing running. `data/runtime/THERMAL_STOP.json` was written.

**How found.** The guard did what it should, at its first reading after the index had been read. **Root cause.** Two things. Reading the index takes the processor over 90 °C for some seconds, also from below 70 °C and with two threads (F69). And the test let the guard use the application's own stop file.

**Fix.** The smoke runner lets the computer cool down after reading the index and writes the temperatures down; the guard then begins with its own full minute and unchanged limits. The test has a stop file of its own. **The real stop file was not removed: that is a decision of the review.** Open: any other caller that asks at once after `Pipeline.load` can be stopped in the same way. **Docs affected:** none. No model ran.

## C131 — I changed two protected files in place (restored)

**Symptom.** `src/pipeline2.py` and `tests/test_pipeline2.py` differed from the list `protected-s9.1-1.json`.

**How found.** I knew it and told it in the readiness report. The review decided that naming a file as the approved path is no permission to change it. **Root cause.** I read an instruction about which path to use as one about which file to edit.

**Fix.** Both files are back byte for byte (`9da4cde6…`, `2379c1b5…`). The revised versions are kept as they were frozen, in `data/benchmark/s9.2/revised/`, and go on as `src/pipeline3.py` and `tests/test_pipeline3.py`. No list and no freeze was rewritten: `protected-s9.2-1.json` and the freeze of 30 December still name the revised bytes at the old paths, so a check of that list shows these two files as different. That is right. **Docs affected:** none. No model ran with either version.

## C132 — Circular 4845 lost its support as a rule six months too early (corrected in the successor)

**Symptom.** From 1 April 2009 the circular was `background_only`, although the register's own days say that paper could be issued until 30 September 2009, purchases ran until 31 December 2009, and recovery was due by 31 March 2010.

**How found.** The review asked for the source of the day 31 March 2009. **Root cause.** The field `settled_through` means "up to here nothing at all is open". For 4845 it holds the first day that the circular itself gave. `evidence_v4` (C127) read it as "after this day nothing is established". The restatement of the same scheme in 5073 has 30 September 2009 in that field, so the two did not agree.

**Fix.** `status_layer3.py`, used by `evidence_v5.py` and `component4.py`: for a passage with several dated actions, support is withdrawn only when none of them was open on all dates asked about. Until then it is rule text with a condition that names each action, its day and its source. After 31 March 2010 it is `background_only`, as accepted. No end date was added and the register is unchanged. **Docs affected:** 4845 and paragraphs 25 and 26 of 5073. The other 19 qualified rows are told as before, on five days each.

## C133 — The note for the model did not say which action of circular 4845 was over (corrected in the successor)

**Symptom.** For February 2010 the text for the model said only that "one provision of these sources is limited in time". The permission to buy paper had ended on 31 December 2009 and only the recovery was still open, but the model could not see that. The answer did name the three days.

**How found.** The review asked whether an open recovery could make an ended permission look applicable. **Root cause.** The note has a fixed wording for each state, and the state of a passage with several dated actions is one word for all of them.

**Fix.** `model_view9.py`, used by `component5.py`: for such a passage the note names each action as still open, over or not started, and says that an open action does not keep another one open. It gives no day. A statement from the passage keeps its condition with the three days. Eligibility, roles, register, instructions and format are unchanged. **Docs affected:** 4845 and paragraphs 25 and 26 of 5073. The requests of all other tested passages are the same to the letter. No model has read the new note.

## C134 — The index was read before the guard began to watch (corrected in the successor)

**Symptom.** `pipeline3.load` reads the index and only then starts the guard, with the first question. Reading it heats the processor to 93 °C (F69), above the limit of 90 °C, and nothing in the program was watching.

**How found.** While moving the loading behind the reading of the question. **Root cause.** The guard was made for models, and I took reading files for harmless.

**Fix.** `pipeline4.py` waits for a cool minute and then reads the index under the guard, with the approved limits. **The consequence is a blocker for S2 to S4, not a solution:** as measured, this reading would cause a new thermal stop. **Docs affected:** none.
