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
