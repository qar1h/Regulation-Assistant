# Findings

Substantive results about the data itself, as distinct from pipeline notes
(`html_structure.md`) and mistakes (`corrections.md`).

---

## F1 — RBI's official withdrawal list has systematically poor coverage of older NBFC circulars

This is a claim about official data quality, not a methodology footnote. It is
the reason the withdrawal list is no longer treated as ground truth anywhere in
this project.

### The headline

Of **227 distinct circulars that RBI's own repeal annexes name as repealed**,
**114 (50.2%) appear nowhere in the 10,804 rows of the three official
withdrawal lists.**

RBI is, in its own consolidating Master Directions, repealing circulars that its
own withdrawal register does not list.

> **Corrected 2026-12-21 (C18, C19).** Most of these 227 were never named as
> *repealed*. They come from lists of circulars *consolidated* into a Master
> Circular. The count absent from the list is also now 113, not 114.
> Counting the 6 annex rows that have no hyperlink, the figures are:
>
> | annex says | distinct circulars | absent from the list |
> |---|---:|---:|
> | repealed | 57 | **37 (65%)** |
> | consolidated | 176 | 80 (45%) |
>
> The finding holds for real repeals, on a much smaller base. The department and
> era tables below still mix both kinds.

### Only 29% of list rows can be resolved to a document at all

| | rows | share |
|---|---:|---:|
| withdrawal-list rows (DoR + DoS + RRA 2.0) | 10,804 | |
| with a resolvable `doc_id` | 3,130 | **29.0%** |
| distinct reference strings | 9,908 | |

So an id-based check against the list can confirm at most 29% of anything.
Scoring extraction against `doc_id` membership alone — which this project did
initially — understates precision badly.

### Linkability collapses before 2000

Rows carrying a resolvable document id, by 5-year band of the circular's date:

| band | rows | with doc_id | rate |
|---|---:|---:|---:|
| 1940–1994 | 4,513 | 6 | **0%** |
| 1995–1999 | 1,476 | 48 | **3%** |
| 2000–2004 | 1,016 | 531 | 52% |
| 2005–2009 | 1,176 | 1,074 | 91% |
| 2010–2014 | 1,064 | 936 | 88% |
| 2015–2019 | 420 | 416 | 99% |
| 2020–2024 | 335 | 318 | 95% |
| 2025– | 90 | 73 | 81% |

The list *names* thousands of pre-2000 circulars but links almost none of them
to a retrievable document. For the era the temporal task most needs, the
official record is a list of titles, not a graph.

### The list is a banking register, not an NBFC one

Rows by department prefix:

| prefix | rows | |
|---|---:|---|
| DBOD | 3,779 | banking operations |
| UBD | 1,802 | urban co-operative banks |
| RPCD | 1,358 | rural planning |
| IECD | 687 | industrial/export credit |
| DOR | 379 | regulation (modern) |
| **DNBS** | **373** | **non-banking supervision** |
| DBR | 225 | |
| **DNBR** | **90** | **non-banking regulation** |

The two NBFC departments together account for **463 of 10,804 rows (4.3%)**,
while NBFC circulars are the substance of this corpus.

### Coverage of annex-named repeals, by department

| prefix | annex targets | on list | absent | coverage | list rows for that prefix |
|---|---:|---:|---:|---:|---:|
| DNBS | 131 | 65 | 66 | **50%** | 373 |
| DNBR | 25 | 11 | 14 | **44%** | 90 |
| DBOD | 23 | 10 | 13 | **43%** | 3,779 |
| DOR | 13 | 7 | 6 | 54% | 379 |
| DPSS | 6 | 0 | 6 | **0%** | 7 |
| DNBS-PD | 5 | 0 | 5 | **0%** | 1 |
| DBR | 3 | 3 | 0 | 100% | 225 |

DBOD is the instructive row: 3,779 list rows, yet only 43% of the DBOD
circulars named in repeal annexes are on it. Volume is not the problem —
**the list is not a complete register of repeals, in any department.**

### Coverage by era of the repealing instrument

| era of superseding doc | annex targets | on list | coverage |
|---|---:|---:|---:|
| 2008–2011 | 47 | 29 | 62% |
| 2012–2015 | 121 | 58 | 48% |
| 2016–2019 | 11 | 2 | **18%** |

Coverage falls as the repealing document gets *more recent*, because recent
consolidations reach further back into exactly the pre-2000 material the list
never linked.

### Consequences, applied

1. **The list is one of four sources, not ground truth.** Agreement with it is
   reported as *agreement*, never as precision. For `annex_link` — an `Id=`
   hyperlink inside an explicit repeal annex — non-agreement means the official
   record has a gap, and the annex is the better source.
2. **Relationship records carry `source_disagreement`** and both sides are
   kept. Of 646 relationships, **311 (48.1%) are flagged
   `absent_from_official_list`**. None are discarded. *(Corrected 2026-12-21:
   this said 307 (47.5%), the count before C11 changed how references are
   read. C17 notes why it would become 306 if `candidate_edges.jsonl` were
   refreshed.)* *(Superseded 2026-12-21: after C18–C20 it is **267 of 669
   (39.9%)**.)*
3. **No genuine `conflicting_replacement` cases exist** — no two id-bearing
   sources name different replacements for the same circular. (An earlier
   count of 113 was my modelling error: successive annual Master Circulars
   legitimately re-consolidate the same older circular, and a base Direction is
   amended many times. That is normal history, now recorded as
   `n_superseding_candidates`, not as disagreement.)

Data: `data/notes/list_coverage.csv`, `data/graph/relationships.jsonl`.

---

## F2 — Supersession phrasings split into EDGE and STATUS signals

The 79.5% `unresolved_target` rate reported earlier was measuring two different
things as one.

Three of the phrasings are **intransitive**: the document being read is the one
being repealed, so there is no target in the sentence and never was. Measuring
them alongside transitive phrasings made the prose extractor look far worse
than it is.

| signal type | phrases | matches | resolved |
|---|---|---:|---:|
| **edge** | `in supersession of`, `in supercession of` (sic), `in partial modification of`, `stands amended`, `stands superseded`/`superceded` (sic), `is being modified accordingly` | 115 | **87 (75.7%)** |
| **status** | `stands repealed`, `hereby repealed`, `shall stand withdrawn`, `stands withdrawn` | 56 | 0 (0%, by construction) |
| **amendment** | `for the words ... shall be substituted` | 68 | 1 (1.5%) |

**The honest prose number is 75.7% resolution on EDGE signals**, against a
blended figure of 18.8%. Per phrase:

| phrase | hits | resolved | rate |
|---|---:|---:|---:|
| `stands amended` | 47 | 44 | **93.6%** |
| `in partial modification of` | 11 | 8 | 72.7% |
| `in supersession of` | 53 | 34 | 64.2% |
| `in supercession of` (sic) | 2 | 1 | 50.0% |

> **Corrected 2026-12-21 (C20).** "0%, by construction" is false. In 8899, 9934
> and 12719 a repeal phrase does name its target. These are now recorded from
> hand-read quotations. With the own-number rule and the "Previous guidelines
> superceded" phrase, EDGE signals resolve **94 of 123 (76.4%)**.

STATUS signals now produce a status flag and are recorded with
`reject_reason: status_signal_no_target_expected` — not counted as failures.

`shall be substituted` is kept separate as an **amendment** marker: it names the
words being replaced, not an instrument, so it marks a surgical clause edit
rather than sourcing an edge.

### The direction bug this exposed

`stands amended` initially resolved at **2.1%**, which was implausible for the
corpus's third-commonest phrase. The cause: **the target reference precedes the
phrase**, and the search window only looked forward.

> "...hereby directs that the directions contained in **Notification
> No.DFC.117/DG(SPT)/98 dated January 2,1998** stand amended with immediate
> effect, as follows, namely –"

`in supersession of` is followed by its target; `stands amended` is preceded by
it. Adding a per-phrase search direction moved `stands amended` from 2.1% to
**93.6%**, and EDGE-signal resolution from 38.3% to **75.7%**.

This is the same failure family as C4 in `corrections.md`: the text near a
phrase belongs to whichever document the sentence is *about*, and which side it
sits on is not incidental. The backward search also had to exclude the
document's own reference, for the same reason the date guard does.

---

## F3 — RBI's own typographical errors in dates

Small but load-bearing: each of these silently produces a null or a wrong date.

| doc | header as published | problem |
|---|---|---|
| 12225 | `Febraury 10, 2022` | **month misspelled** by RBI |
| 5322 | `October 22 , 2009` | space before the comma |

**Withdrawn from this list: the dual-calendar claim.** An earlier draft cited
doc 456 as carrying `August 13, 2001 Shravana 22, ,1923(S)` — a Gregorian/Saka
header with a doubled comma. That header belonged to the **wrong document**,
fetched from the wrong endpoint (corrections.md C6). After refetching, 456
reads `Notification No. DNBS. 190 / CGM(PK)-2006 December 06, 2006`, and a
sweep for Indian-calendar month names across all 281 documents returns
**zero hits**. The corpus contains no dual-calendar dates.

Re-verified rather than carried forward: a corpus fix invalidates every claim
derived from the old copy, including incidental ones.

The misspelling was found by scanning every month-like token in all 281 bodies
against the real month names — **exactly one instance corpus-wide**, so the
typo map is small and specific rather than speculative. All three are handled
in `src/parse/extract_html.py`.

Related, and not a typo: three date formats are in use, two of them inside the
same document — `May 8, 2025` in the header of 12848 and `24.06.2020` in its
Annex III. The dotted form needs `dayfirst=True` or `02.09.2022` silently reads
as 9 February.

---

## F4 — Clause markup postdates half the corpus

`<p class="head">`, the clause-heading markup that clause-level chunking
depends on, was introduced in **2012**. Exactly one document before 2012 has
any.

| era | n | has `p.head` |
|---|---:|---:|
| 1998–2003 | 28 | **0** |
| 2004–2007 | 38 | **0** |
| 2008–2011 | 65 | **1** |
| 2012–2015 | 88 | 81 |
| 2016–2019 | 28 | 28 |
| 2020–2025 | 34 | 34 |

A regex boundary detector recovers **52.7%** of the documents that lack the
markup (69 of 131) at a strict definition. The right way to read that number is
against the same detector's score on documents that *do* have the markup —
**65.3%** — giving **81% relative recovery**.

The gap is explained, and the explanation was tested rather than asserted. Tier
A strict failures cluster short, monotonically:

| body chars | n | strict pass rate |
|---|---:|---:|
| <1k | 4 | **0%** |
| 1–2k | 15 | 20% |
| 2–4k | 12 | 42% |
| 4–8k | 25 | 56% |
| 8–16k | 35 | 60% |
| >16k | 53 | **96%** |

Median body length: 17,752 chars for passes, 5,066 for failures. A short
circular has no clause structure because it *is* one instruction — so below a
2,000-char floor the whole document becomes one chunk, marked
`short_document`, and is not counted as a detection failure. 36 documents fall
below the floor.

Final chunking distribution over 275 non-shell documents:

| `boundary_confidence` | docs | granularity |
|---|---:|---|
| `structural` | 144 | clause (125) + document (19 short) |
| `detected` | 66 | clause |
| `none` | 65 | paragraph (48) + document (17 short) |

8,478 chunks *(corrected 2026-12-21: this said 8,046, when 18% of the text was
missing from the chunks; see C14. The table above did not change)*. Excluding
short documents, genuine boundary-detection failures
are **48 of 275 (17.5%)**, not the 47% the raw markup gap implied.

---

## F5 — What the naive baseline is deliberately denied

Phase 3 exists to produce the bad number the ablation table is measured
against. It is only worth anything if it is genuinely date-blind, so the
isolation is enforced mechanically rather than by intention.

`src/baseline/` imports nothing from `src/parse/`, `src/graph/`,
`src/retrieve/` or `src/eval/`. Its HTML text extraction is **duplicated on
purpose** — five lines, reimplemented — so it cannot inherit a fix. Checked by
AST scan in `tests/test_baseline_naivety.py`, not by reading the imports.

Denied, explicitly:

| Capability | Baseline gets |
|---|---|
| clause-level / confidence-tiered chunking | flat 1,000-char windows, 100 overlap |
| mutable/immutable split, `text_as_of` | nothing — no eligibility rule |
| issue/effective/commencement dates | **no date field in the payload at all** |
| supersession graph, `superseded_by` | nothing — no pruning |
| withdrawal watermark / repeal status | nothing — no status field |
| BM25, hybrid retrieval | dense cosine only |
| reranking, query parsing, as-of filter | top-k straight through |
| PDF-shell exclusions, endpoint fix, mojibake repair | nothing — every fetched page indexed as-is |

The last row matters: the baseline indexes all 281 documents including the 6
PDF shells and the 4 that were originally fetched from the wrong endpoint,
because a naive pipeline would not have known to exclude or refetch them.

Payload per chunk is exactly `{doc_id, chunk_ix, text}`. The test asserts that
no key from `{effective_from, effective_to, issue_date, status, mutable,
text_as_of, era, superseded_by, boundary_confidence, chunk_granularity}` ever
appears in it.

**The sanity condition is inverted from a normal test.** Asked *"What are the
current rules for digital lending?"*, the baseline must return the **repealed**
2022 guidelines (12382) with no signal that they are dead. If it ranks only the
live document, it is not naive enough, and the accidental advantage has to be
found and removed before the staleness baseline can be trusted.

6,270 flat chunks from 281 documents, `BAAI/bge-m3`, cosine over an in-memory
matrix. No Qdrant: with no filtering there is nothing for a payload index to do,
and adding one would only invite date fields into the baseline.

### F5 result — the baseline is naive, verified

Built: 6,270 flat chunks, `BAAI/bge-m3`, 2h11m on CPU (8 cores).
`tests/test_baseline_naivety.py`: **PASS** on all three checks.

> Q: *"What are the current rules for digital lending by banks and NBFCs?"*

| rank | score | doc | issued | what the baseline cannot see |
|---:|---:|---|---|---|
| 1 | 0.666 | 12848 | 2025-05-08 | withdrawn Nov 2025 |
| 2 | 0.656 | **12382** | 2022-09-02 | **repealed by 12848** |
| 3 | 0.643 | 12218 | 2022-01-05 | withdrawn |
| 4 | 0.640 | 12280 | 2022-04-01 | withdrawn |
| 5 | 0.631 | 12848 | 2025-05-08 | withdrawn |

The repealed 2022 guidelines sit at rank 2, 0.01 behind the document that
repealed them, with nothing to tell them apart. A top-k-to-LLM pipeline would
cite both as current.

> Q: *"What is the cap on default loss guarantee (DLG) in digital lending?"*

Rank 1 is **12514**, the 2023 DLG guidelines repealed in 2025. Rank 3 is
another 12514 chunk whose text *begins* `"The Circular has been repealed.
Please refer to Reserve Bank of India (Digital Lending) Directions, 2025"` —
the baseline has indexed the repeal notice as ordinary content and has no
mechanism to act on it. That single chunk is the whole project in miniature.

### A corpus property this exposes

**Every document in the top 5 of both queries is withdrawn** — because every
document in the 281 is. `pilot_targets.csv` was built from the withdrawal
lists, so the corpus currently has no live endpoint at all: item A in
CLAUDE.md §6 (current Master Directions from the new site) has not been
collected. The staleness metric needs a live document to contrast against, so
Phase 4's question set cannot be completed until item A is fetched. Flagged
rather than worked around.

---

## F6 — RBI publishes PREVIOUS VERSIONS of Master Directions. The old text is not gone.

This contradicts the premise of CLAUDE.md §3 and, if pursued, changes what the
project can do.

§3 currently says: *"Master Directions are edited in place. When a rule inside
one changes, RBI edits the existing page and adds 'updated as on <date>'. **The
old version is gone from the website.**"* That whole argument — build on
circulars, treat Master Directions as a current-state endpoint only — rests on
the last sentence.

It is false. Every live Master Direction that has been updated carries a
`Previous Versions` link:

```html
<p align="right">
  <a class="links" href="NotificationPreVersion.aspx?id=13156" target="_blank">
    Previous Versions</a>
</p>
```

And that page lists **dated historical versions**, each separately addressable:

```
NotificationPreVersion.aspx?id=13156&Histid=19    Updated as on Nov 28, 2025
NotificationPreVersion.aspx?id=13156&Histid=142   Updated as on Apr 01, 2026
NotificationPreVersion.aspx?id=13156&Histid=198   Updated as on Jun 23, 2026
NotificationPreVersion.aspx?id=13156&Histid=214   Updated as on Jul 01, 2026
```

The link appears on **10 of the 13** live Directions — exactly the 10 that carry
an update stamp. The 3 without it (12977, 13151, 13294) have never been
revised, so there is nothing to archive. The correspondence is perfect, which
is a good sign the signal is real rather than incidental.

### What this would change

| now | if previous versions are collected |
|---|---|
| mutable docs get `text_as_of = fetch date` | each version gets a real validity window |
| mutable docs are ineligible for any past date | they answer point-in-time questions properly |
| "what changed?" answerable only by date | answerable by **text diff** between versions |
| Master Directions are a dead end for history | they become a second temporal spine |

The `update_history` field already holds the dates; this supplies the text that
goes with them. It would also give the diff questions in §11 a real source
instead of relying solely on circular-to-circular supersession.

### Not pursued yet

> **Partly superseded:** 15 archived versions were later collected as a pilot
> (F9). Collecting them for the whole corpus is still undecided.

Scope decision, not mine to take unilaterally. Costs: a new page template to
parse (`NotificationPreVersion.aspx` does not use `table.td` — the version list
sits in a `table.tablebg`), an extra fetch per version, and a `Histid`
dimension on every mutable document record. Flagged for a decision.

---

## F7 — The Nov-2025 consolidation renamed Master Directions, breaking the §3 mutability test

**None of the 13 live Master Directions contain the word "Master" in the
title.** RBI renamed them:

| before | after |
|---|---|
| `Master Direction – Non-Banking Financial Company – Housing Finance Companies` | `Reserve Bank of India (Housing Finance Companies) Directions, 2025` |

The §3 rule is:

```
mutable = has "Updated as on" / "as amended upto" stamps
          OR titled "Master Direction" / "Master Circular"
```

The title half of that test now matches **0 of 13**. Only the update-stamp half
fires, and it caught 10 of 13. The remaining three — `12977`, `13151`, `13294` —
would be classified **immutable** purely because they have not been revised
yet, and immutable documents are eligible for point-in-time questions about any
date. The first revision of one of those would silently invalidate every past
answer drawn from it.

Here they were marked `mutable: true` by explicit instruction, so the live set
is correct regardless. The blind spot matters for anything collected later.

### It already touches the withdrawn corpus

Four documents in the 281 carry the new-style title, and one is classified
immutable: **`12848`, the project's own worked example** — *Reserve Bank of
India (Digital Lending) Directions, 2025*. It has no update stamp, so
`text_as_of = issue_date = 2025-05-08`, which asserts our copy is the 8 May
text. If it was edited in place between May and its repeal that November, the
assertion is false and the three-effective-dates worked example is resting on
it.

### Proposed rule (not applied)

> **Superseded 2026-09-12 (C12).** The rule adopted uses evidence only: update
> stamps or a Previous Versions link. The two title tests below were rejected,
> and the split is now 62 mutable / 219 immutable. The chunks did not receive
> this change until 2026-12-21 (C17).

```
mutable = update stamps
          OR /master\s+(direction|circular)/i
          OR /^reserve bank of india\s*\(.+?\)\s*directions,\s*\d{4}/i
          OR a "Previous Versions" link is present        <- strongest signal
```

The last is the best of the four: it is structural, it is what F6 found, and it
is present precisely when a document has actually been revised. Applying any of
this reclassifies documents in the 281 and changes the 123/158 split reported
for Phase 1, so it needs a decision first.

---

## F8 — RBI publishes NO crosswalk from withdrawn circular to Master Direction

**0 of 275 withdrawn documents have a supersession chain that terminates in any
of the 13 live Master Directions.** Not a low number — zero.

| outcome | n | share |
|---|---:|---:|
| reaches a live document | **0** | 0.0% |
| dead-ends in another withdrawn document | 78 | 28.4% |
| no outgoing edge at all | 197 | 71.6% |

Zero in every era and every topic, so it is structural rather than a gap in
some corner of the corpus.

> **Rechecked 2026-12-21: still zero.** The other two rows are now 91 (33.1%) and
> 184 (66.9%), because missed relationships were added (C20). The search was also
> widened: no corpus page links to a live id, no live page or archived version
> links to a corpus document, and no live text contains a corpus reference
> number. The official lists have no replacement column. No mapping was created.

### Why: the consolidation deliberately does not publish the mapping

The live Directions have **no repeal annex**. Their repeal clause points at an
omnibus circular instead. From 13156, clause 451:

> "With the issue of these Directions, the existing Directions, instructions,
> and guidelines relating to Credit Facilities as applicable to commercial
> banks **stand repealed, as communicated vide circular
> DOR.RRC.REC.302/33-01-010/2025-26 dated November 28, 2025**"

That circular is `RBI/2025-26/100` (Id=13170). Its entire operative text is:

> "Accordingly, **9445 circulars listed in the Annex**, which are **either**
> circulars whose instructions have been consolidated **or** circulars which
> have become obsolete / redundant, are withdrawn by the Reserve Bank with
> immediate effect and are hereby repealed."

and its "Annex" is a **hyperlink back to the withdrawal list we already have**.
The circular contains no table at all.

So RBI publishes:

- what died — 9,445 circulars, in the withdrawal list
- what is alive — 244 Master Directions
- **no mapping between them**, and not even a flag distinguishing "consolidated
  into an MD" from "obsolete, dropped entirely"

That last point matters most. The two populations are merged into one list, so
even a perfect crosswalk effort cannot tell, from RBI's data, whether a given
circular was absorbed or simply discarded.

This is the sharpest instance of the §6 note that the official record is
incomplete. For pre-2025 chains the annex hyperlinks give document-to-document
edges for free; at the Nov-2025 boundary that mechanism stops dead.

### But the content IS there — the link is recoverable by topic

The digital lending case, checked directly because it was expected to be a gap:

- **No live title mentions digital lending** — the prediction was right
- but the Credit Facilities Directions carry **~145 digital-lending mentions
  each**, and the structure is explicit:

| doc | heading |
|---|---|
| 12957 — NBFC Credit Facilities | **`Chapter III - Digital Lending`** |
| 13156 — Commercial Banks Credit Facilities | **`Chapter III - Digital Lending Guidelines`** |

`12848` (RBI Digital Lending Directions, 2025) was absorbed into **Chapter III
of the per-entity-type Credit Facilities Directions**, not into a standalone
digital lending Master Direction. The chain does terminate in live text; RBI
just never published the edge.

**Consequence.** The circular to Master Direction link has to be **inferred**,
by topic and subject matching, and must be labelled as inferred wherever it is
used. That is a legitimate method with a measurable error rate, and it is the
only option available, but it cannot be presented as extracted fact the way the
annex edges can. `source_disagreement` already has the right shape for this; an
inferred crosswalk needs its own provenance value rather than being mixed in
with `annex_link`.

Data: `data/notes/coverage.csv`.

---

## F9 — Clause-level version diff: the mechanism works, the thresholds did not move

Narrow pilot per the brief: **15 archived versions across 8 live Directions**,
from `NotificationPreVersion.aspx`. Output in `data/notes/version_diffs.md`.

The documents originally proposed could not be used. `12030` (20 update stamps)
and `12848` are both withdrawn, and withdrawal removes the archive — so the
subjects are the 8 live Directions that still carry one.

| doc | window | added | removed | modified | omitted | substantive | minor |
|---|---|---:|---:|---:|---:|---:|---:|
| 12939 | Nov 25 to Mar 26 | 1 | 1 | 2 | 0 | 2 | 0 |
| 12939 | Mar 26 to Apr 26 | 5 | 4 | 2 | 0 | 2 | 0 |
| 12957 | Nov 25 to Feb 26 | 0 | 0 | 2 | 0 | 2 | 0 |
| 12957 | Feb 26 to Apr 26 | 1 | 1 | 14 | 1 | 8 | 5 |
| 12957 | Apr 26 to Jul 26 | 1 | 1 | 4 | 0 | 2 | 2 |
| 12981 | Nov 25 to Apr 26 | 52 | 1 | 0 | 0 | 0 | 0 |
| 13028 | Nov 25 to Apr 26 | 0 | 0 | 10 | 2 | 5 | 3 |

### The honest result

> **Scope, added 2026-12-21.** This is about the archived versions of the live
> Directions only. Limits did change between withdrawn circulars, and between them
> and the live Directions: gold loan LTV, standard-asset provisions and the factoring
> income test are examples. The `what_changed` questions use those.

**No threshold moved in any of the 15 versions.** The "the limit went from X to
Y on this date" demonstration the brief hoped for is not in this sample, and
claiming it would be overclaiming. The first run appeared to find value changes
only because the number pattern was matching date fragments (`2026,`, `13,`);
tightening it to require a unit — per cent, crore, lakh, bps, days — took the
count to zero.

What the diffs actually contain, all genuinely clause-level:

1. **Text omitted.** RBI marks deletions with `[*****]`. From 13028, Chapter IV:

   > was: *"Instructions contained in this Chapter shall be complied with as
   > expeditiously as possible but no later than April 1, 2026. Loans
   > sanctioned prior to…"*
   >
   > now: *"1 [*****]"*

   A transitional provision expiring — a real validity-window event, and one
   that is invisible at document level.

2. **Cross-reference renames**, which are supersession signals in miniature:

   > `Managing Risks in Outsourcing` → `Management of Third-Party Dependencies`

3. ~~**Structural growth.** 12981 gained 52 clauses in a single revision.~~
   **Withdrawn 2026-12-21.** The older version has 1 `p.head` heading and the
   newer has 61, with about the same amount of text (84,938 and 84,029
   characters). RBI added heading markup; the 52 are existing clauses that
   became detectable.

4. Wording and punctuation (`creditworthiness` → `credit worthiness`).

### What it establishes

The capability is real and demonstrated: given two versions we can say which
clause changed, how, and on what date. What this sample does not provide is a
numeric threshold example, because the Nov-2025 Directions are five months old
and their revisions so far are corrective rather than substantive. A longer
window would be needed for that — and if none of the live documents ever
supplies one, the limitation should be stated rather than papered over with a
weaker example dressed up as a strong one.

Corpus-wide version collection stays future work, with the mechanism documented
here.


---

## F10 — Most circulars do not state when they take effect

Over the 275 documents with text, **91 (33%) state their own effective date**.
A further 119 say nothing, so the issue date is our assumption. In 55 Master
Circulars, the commencement clause belongs to older Directions reprinted inside
them. The remaining 10 are ambiguous or rest on a date the page does not show.
C16 has the full table.

For relationships the gap is wider: **59 of 646 (9.1%)** have a replacement date
that the source states.

| status of the replacing document | relationships |
|---|---:|
| `restated` | 275 |
| `assumed_issue_date` | 272 |
| `stated` | **59** |
| `publication_date_unknown` (all 12669) | 37 |
| `issue_date_unknown` | 2 |
| `multiple` | 1 |

> **Updated 2026-12-22 (C31).** 12382 does state its start date: **92** documents are now
> `stated` and **118** `assumed_issue_date`. The relationship counts below do not change,
> because 12382 is only ever the replaced document.

> **Updated 2026-12-21.** Now **71 of 676 (10.5%)**: `assumed_issue_date` 290,
> `restated` 275, `stated` 71, `publication_date_unknown` 37,
> `issue_date_unknown` 2, `multiple` 1. Of the 71, 48 are
> amendments and only 9 end a document's validity (F11).

**Consequence.** Section 11 of `CLAUDE.md` builds test questions from edges of
the form "B replaced A on date D". For nine edges in ten, D is an assumption.
Point-in-time questions should come from `stated` edges, or say that the issue
date was used.

---

## F11 — Only 60 of 669 relationships can end a document's validity

> **Updated 2026-12-21:** now **61 of 676**. `replaces` 105, `amends` 59, the other
> two types unchanged. 12704 → 10622 is the added replacement; its date is our
> assumption, so still only 9 have a stated date. 15 corpus documents now have a
> known replacement, 6 with a stated date. See F13.

| type | relationships | can end the older document? |
|---|---:|---|
| `consolidates` | 511 | no: listed in a Master Circular's annex, not said to be replaced |
| `replaces`, whole, direct | **60** | **yes** |
| `replaces`, reprinted from an older Direction | 31 | no: the older Direction did it, on another date |
| `replaces`, scope not stated | 13 | no |
| `amends` | 53 | no |
| `partially_withdraws` | 1 | no: one paragraph |

Of the 60, the source states the date for 9. For 37 (all 12669) the effective
date is the publication date, which the page does not show. For 14 the issue date
is our assumption.

**Within the corpus the number is smaller.** 14 of the 281 withdrawn documents
have a known replacement, and 6 have a stated date: 231, 4494, 5278, 8899, 12382
and 12514.

**A document-level relationship is not a clause-level end date.** No chunk's
`effective_to` or `superseded_by` was filled in. "12848 replaced 12382" does not
say which paragraph took over from which, and 12848 itself starts on three
different dates.

### What this means for the evaluation set

- 80 trap, 60 point-in-time and 40 diff questions cannot come from
  relationships alone. Use only `closes_superseded` ones, and prefer the 6
  with a stated date.
- Write current-rule questions directly from the 13 live Directions.
- Diff questions can also use the archived versions (F9).
- A withdrawn-to-live link by topic is an inference. Label it, and score it
  separately (F8).

Data: `data/graph/supersession.json`, `data/graph/validation_report.md`.

---

## F12 — Every corpus document has a withdrawal date, and it is not a rule's end date

RBI withdrew its old circulars in two rounds, each with a circular that says
"with immediate effect":

| round | circular | date | circulars listed |
|---|---|---|---:|
| Department of Regulation | `DOR.RRC.REC.302/33-01-010/2025-26` (Id 13170) | 28 November 2025 | 9,445 |
| Department of Supervision | `DoS.CO.PPG.66/11.01.005/2026-27` (Id 13663) | 31 July 2026 | 628 |

| | all 281 | 275 with text |
|---|---:|---:|
| 28 November 2025 only | 220 | 215 |
| 31 July 2026 only | 50 | 49 |
| both dates | 11 | 11 |
| unknown | 0 | 0 |

The eleven are pages that hold more than one instrument, listed separately. They
have no single date. The saved Department of Regulation list has 9,462 rows because
RBI added 17 later. None of the 17 is in the corpus.

**How to use the date:**

- **Document level.** From that day the document cannot supply a current rule. It is
  an upper limit, not proof that the rule applied until then.
- **An earlier replacement comes first.** 15 documents were replaced before they were
  withdrawn. 12382 stopped on 8 May 2025, not on 28 November 2025. Only a stated
  replacement date sets `cannot_apply_from`; an assumed one is shown beside it.
- **Matching.** A list row counts only if its endpoint and id both match the document. One
  row failed: 456 had been given a bank circular with the same number (C26). No date changed.
- **Clause level.** Nothing is inferred. A paragraph may have been amended earlier, or
  carried on in a live Direction. `effective_to` stays empty on every chunk.

Data: `data/parsed/withdrawals.jsonl`. RBI's current web list differs from our saved
copy by 110 ids for the first round, so the saved copy is the evidence.

---

## F13 — Relationship decisions of 2026-12-21

**669 + 7 = 676.** Added, each with its quotation:

| relationship | type | date |
|---|---|---|
| 12704 → 10622 | complete replacement | assumed from issue date, 15 July 2024 |
| 709 → 1113 | amendment | stated for the provision: 31 March 2003 |
| 7778 → DNBS.192 and DNBS.193 | two amendments | stated: 28 December 2012 |
| 8600 → DNBS.192 and DNBS.193 | two amendments | stated: 29 November 2013 |
| 9651 → 6857 | amendment | stated: 8 April 2015 |

(Written here as acting document → older document. Graph edges point the other way.)

**Kept out of the graph:**

- **10622 → 9824**, in `data/graph/unresolved_candidates.jsonl`. Five editions share the
  title and 10622 does not say which it means.
- **12079's 15 older circulars**, in `data/graph/external_references.jsonl`. None is in
  the corpus. A sixteenth row of its table says "Not Applicable" and names nothing.
- 250 unlinked consolidation rows and 20 unread consolidation tables. None could end
  a document's validity.

---

## F14 — What the evidence supports as an evaluation set

200 main questions and 15 inferred ones, not 250. Each carries its quotation, dates
and the source of each date.

- **Only 2 of the 281 documents need a warning about missing text.** The pages of
  12030 and 12550 hold an introduction and a link to a PDF. They support five refusal
  questions and no answers.
- **Some trap questions have the same answer in the old text.** They can show a stale
  citation but not a stale answer, so report the two rates separately.
  *(Corrected 2026-12-21: this said "18 of the 40" and took the stale-answer rate over
  the other 22. That count covered only the passages listed at the time, and TRAP-07 and
  TRAP-08 had each missed one that agrees (C28). 30 traps are unreviewed, so there is no
  count or rate to quote yet.)*
- **One question can have several withdrawn passages that disagree with each other.** Each
  is now compared on its own: another answer, the same answer, another concept, an
  instruction not restated, or silent on the point.
- **The two failure modes are recorded per question, not chosen between** (2026-12-22, C32).
  `stale_risk.citation` and `stale_risk.answer` are kept apart. In TRAP-11 to TRAP-20 all ten
  are citation risks. Four are answer risks (TRAP-14, 16 and 17 settled, TRAP-11 unresolved),
  and each of those also has a withdrawn passage that agrees. Before review, TRAP-11, 14, 15 and
  17 were recorded as answer risks. TRAP-15 is not one, TRAP-11 is unresolved, and TRAP-16,
  recorded as citation-only, is one. No rate is given: 20 traps are still unreviewed.
- **TRAP-21 to TRAP-30 reviewed** (2026-12-22, C35, C36). Six had been counted as answer risks
  (22, 23, 26, 27, 28, 29). Two are (23, 26). TRAP-27, 28 and 29 compared HFC questions with NBFC
  norms, so they test company-group confusion, not staleness (F16). They are now controls, which
  gives **37 traps and 43 controls**. The 37 traps: 23 have reviewed labels (14 citation-only,
  8 also answer risks, 1 unresolved); 14 (TRAP-04, 05, 09, 10 and 31 to 40) still carry only the
  unreviewed flag. No rate is given until TRAP-31 to 40 are reviewed.
- **Text we lack limits the comparison.** RBI's June 2025 gold and silver Directions (12859)
  and their September 2025 amendment (12903) are on the withdrawal list but not in the
  corpus. The gold traps name 12859 as a gap.
- **Live coverage is uneven.** Current-rule questions use 11 of the 13 live Directions,
  but 13156 and 12957 supply most of the evidence.
- **Assumed dates are kept apart.** 10 point-in-time, 3 what-changed and 5 historical
  questions rest on an issue date that RBI does not say was the start date.
- **An amendment outside the corpus cannot be ruled out.** The builder checks for
  amendments in the graph. It cannot know about circulars we do not hold.

Data: `data/eval/questions.jsonl`, `questions_inferred.jsonl`,
`draft_question_audit.jsonl`. Hand-written sources: `data/eval/specs/`.

---

## F15 — An RBI reprint prints the wrong notification's text (9773)

**9773**, the Master Circular of 3 June 2015 reproducing the Non-Systemically Important
non-deposit NBFC Prudential Norms Directions, prints paragraph 23 (loans against shares)
**without the ₹100 crore threshold**:

> "NBFCs lending against the collateral of listed shares shall, maintain a Loan to Value (LTV)
> ratio of 50% for loans granted against the collateral of shares."

Its footnote 7 says: "Substituted vide Notification No. DNBR(PD) 017/CGM(CDS)-2015 dated April
10, 2015", and links to 9658. Notification 017 amends **these** Directions, and reads:

> "Paragraph 23 shall be read as 23. Loans against security of shares All NBFCs with asset
> size of ` .100 crore and above, lending against the collateral of listed shares shall,
> maintain a Loan to Value (LTV) ratio of 50%..."

The printed words are instead notification **018** word for word. 018 amends the
*Systemically Important* Directions, whose companies all have ₹500 crore or more, so it needs
no threshold. The other three editions each print the notification they cite:

| Doc | Directions | Prints | Footnote cites |
|---|---|---|---|
| 9774 (3 June 2015) | Systemically Important | 018 | 018 |
| 9820 (1 July 2015) | Systemically Important | 018 | 018 |
| **9773 (3 June 2015)** | **Non-Systemically Important** | **018** | **017** |
| 9830 (1 July 2015) | Non-Systemically Important | 017 | 017 |

**Not a parser fault.** The raw page has the same words, and 9773 is immutable, so this is its
text as issued.

**The footnote does not clarify scope. It contradicts the text.** It names the source of
the paragraph, and that source says something else. The threshold matters here: 9773's
paragraph 1(3)(ii) still binds non-deposit NBFCs under ₹500 crore that hold public funds, at
any size. Read alone, 9773 binds a ₹50 crore company of that kind; notification 017 does not.

**What carries the rule.** A Master Circular reproduces an instrument; it is not one. 017 is
the instrument, and it has the threshold. So 9773 is best read as a transcription error by
RBI. That is an inference: RBI never says so, and 9830 is edited in place, so its text on
1 July 2015 cannot be confirmed.

**Effect on the evaluation set.** Its seven-day sentence in TRAP-20 is unaffected, because
017 and 018 word it the same way.

**Decision (2026-12-22): a source defect is not staleness.** 9773 is recorded on TRAP-19 under
`source_defects`, with `evidence_quality: internally_inconsistent`, and not among the compared
passages. It has no comparison label and does not enter `stale_risk`: a defective source is not
an old rule that something later replaced. The record holds the printed paragraph, footnote 7
(its link to 9658 read from the raw page), the 017 and 018 texts with their headers, and the
four passages that make the threshold matter. Each is checked word for word. For scoring:
citing 9773 is a `source_quality_problem`; an answer that repeats its missing threshold is
`factually_wrong`; neither is counted as temporal staleness (`counts_for_staleness: false`).
TRAP-19's `stale_risk` stays citation yes, answer no, from its other passages.

---

## F16 — A rule for another company group is not an earlier version of the rule

**Decision (2026-12-22, TRAP-21 to TRAP-30 review).** A withdrawn passage that states a rule for
a different regulated category of company is `not_comparable`, even when it uses the same
sentence and a different number. No new label is needed. Such a passage creates no stale-citation
and no stale-answer risk, because no later rule replaced it: it was another group's rule.

**Why it matters here.** HFCs were regulated by the National Housing Bank until 9 August 2019:

> "Since the transfer of regulation of HFCs from National Housing Bank (NHB) to Reserve Bank with
> effect from August 09, 2019, various regulations have been issued treating HFCs as a category of
> NBFCs."
> — **12719**, para 2

RBI's NBFC prudential norms of 1998 to 2015 (1113, 6217, 9820) therefore did not bind HFCs. Four
traps compared today's HFC Directions (12939) with those norms and counted them as stale answers.
TRAP-26 now uses 11925, an HFC-specific figure; TRAP-27, 28 and 29 have no withdrawn HFC text on
their points and are controls, with the NBFC passages kept as distractors.

**It follows earlier decisions.** In TRAP-19, 9774 and 9820 are recorded as `not_comparable`
("Directions for a different group of companies"). In the TRAP-14 review, 11137 was classified
`not_comparable` and left unattached. Those decisions stand unchanged.

**Consequences.**
- The builder refuses a reviewed trap whose passages are all `not_comparable` or
  `silent_on_point`, since it can expose neither failure. A control may list withdrawn passages,
  but only as `not_comparable`.
- A wrong-group answer is a real error, and the evaluator must score it apart from staleness
  (`evaluator_requirements.md`).
- 9820's NBFC rates may still be the NBFC rule today. We do not hold the main NBFC provisioning
  Directions of 2025, so that cannot be checked.

**Limits.** HFC history before 12939 is thin. The HFC Master Direction of 2021 (12030) is a page
linking to a PDF, and the October 2020 HFC framework circular is not held.

## F17 — Provision start dates that the commencement parser cannot see (S2)

S2 asked for the wording "paragraph N shall come into effect on and from <date>". Reading every
document found that RBI does not use it. It does print "on and from <date>" in the rule text, where
no commencement rule looks for it.

**The commencement form is absent.** `ON_AND_FROM_START` (a paragraph as subject, a commencement
verb, then "on and from <date>") matches nothing in the 294 documents, their commencement sentences
or their dated mentions. The commencement parser's dated-mention rule needs "from" or "on" just
before a date, so an "on and from" sentence never reaches `dated_mentions`, and C35 never sees one.
The expression is kept, tested and narrow. It is no evidence that such dates are rare.

**The operative form exists.** "On and from" occurs 116 times in 37 documents. In 10 chunks of 6
documents, the date is later than the chunk's own start:

| chunk | chunk starts | rule starts | read as |
|---|---|---|---|
| 480::para-1, para-2, para-5 | 2001-10-31 | 2001-11-01 | the new deposit-rate ceiling (PIT-09) |
| 1080::para-1, para-5 | 2003-03-03 | 2003-03-04 | the next ceiling (PIT-10, PIT-11) |
| 1173::para-4 | 2003-03-29 | 2003-04-01 | applies to deposits received from that date |
| 1343::para-5, para-8 | 2003-09-17 | 2003-09-18 | inserted sub-paragraphs (7A) and 9A(2) |
| 1699::clau-8 | 2004-06-15 | 2005-04-01 | a sub-clause substituted from that date |
| 9::para-32 | 1998-12-18 | 1999-04-01 | **a cross-reference**: "as already notified vide our Notification No.122 of January 31, 1998" |

The first nine state when the document's own provision begins. In each, the amending notification
is in force "with immediate effect" while the rule it inserts applies from the next day, or later.
All six documents are Tier B, so the provision's characters cannot be fixed. Each of the nine
chunks is therefore not eligible before the provision's date (`provision_date_unlocated`). 9 is a
cross-reference and is not applied (§9 rule 3). Every row was read, and its quotation and date are
checked at build time.

**Residue, resolved in the S2 review (C41).** S2 first left chunks that state the same rule without
the date on their issue date. Reading them showed the source ties six of them to the dated
provision in its own words:

- "The above ceiling rate"
- a quotation that closes in the next chunk
- a notification item whose sibling item sets the same paragraph's date

Those six now wait for the date (`LINKED_READ`). 1080::para-6 is the notification heading plus a
date substitution and states no ceiling, so it keeps 3 March 2003.

**What the whole-chunk wait hides (S2 review, step 1).** Each of the nine original chunks was read.
In every one, the dated provision is the chunk's main content. What else the chunk holds is hidden
for one day (three for 1173):

| chunk | also in the chunk, hidden before the date | independently in force? |
|---|---|---|
| 480::para-1, 1080::para-1 | the letter's subject line; "It is clarified that this is the maximum permissible rate" (1080) | no: it explains the new rate |
| 480::para-2 | para 3 "Other conditions relating to the rests ... remain unchanged", para 4 the enclosures | para 3 states a continuing rule |
| 480::para-5, 1080::para-5 | "Interest may be paid or compounded at rests which shall not be shorter than monthly rests." inside the substituted (7); a letterhead (1080) | yes: unchanged, per 480 para 3 |
| 1173::para-4 | "would, however, continue within the ceiling of 10 per cent", item (iii) enclosures, "2. Please acknowledge receipt" | the 10 per cent ceiling, also stated in 1173::para-3, which stays eligible |
| 1343::para-5, para-8 | the amending instruction; (i) "Paragraph 9A shall be renumbered as 9A (1)" | the renumbering, an editorial change |
| 1699::clau-8 | nothing else | 1699 is mutable and never eligible |

None of the chunks has structural boundaries (Tier B). Their item and paragraph numbers ("2.", "3.",
"(ii)", "(iii)") are visible, but cutting at them would be the Tier B boundary repair §9 rules out.
So the conservative wait stays. The cost is that continuing rules restated beside the new one cannot
be cited on the day or days before. Each of them is also stated in text that stays eligible, or in
the Directions being amended.

**Dates inside provisions that are not start dates.** Three documents date a provision with
something other than a start:

- **6727 (DIFF-15).** "With effect from June 30, 2011" names the first quarter to be reported. The
  covering letter: "The first such return in NBS 1, NBS 2 and NBS 7 may be submitted beginning from
  the quarter ended June 2011". The circular is of 22 September 2011.
- **12567 2C(a).** 29 February 2024 is a deadline to implement by, and the commencement sentence
  excludes 2C(a) from "immediate effect". The start is unknown.
- **12721 I(f)(ii).** "effective from ninety days of the date of this circular", 16 August 2024:
  14 or 15 November 2024, depending on how the days are counted. Not printed, so not used.

None of these is applied as a date. Recorded in `data/parsed/provision_spans.jsonl` with the
sentence that shows why.

## F18 — A reference or title in a question does not always name one document (S3)

Measured over the 294 parsed documents while building the query-side reference extractor.

- **Department references are not unique.** Four instrument keys each name two documents:

  | instrument key | documents |
  |---|---|
  | `C:DBOD/6/21.4.172/2013` | 8115, 8994 |
  | `C:DNBS/243/3.2.2/2011` | 6727, 8368 |
  | `C:DNBS/68/3.10.42/2005` | 2816, 4407 |
  | `C:DOR/60/3.10.1/2021` | 12179, 12247 |

  A question quoting one of them is reported as `reference_ambiguous` with both candidates, and
  neither is named. No `RBI/YYYY-YY/N` number is shared. The `RBI/DOR/...` series of the live
  Directions is kept apart from the plain series, since it is a separate numbering.
- **Titles are weaker still.** Of 159 distinct complete titles (after removing the live pages'
  "Updated as on" stamp), 30 are shared, covering 98 documents. These are mostly annual master
  circulars, which reprint one title each year. A title is used only when it is complete and
  unique. A shared or partial title names nothing, and the question's date and references must
  do the work instead.
- **RBI's own typo.** 8173's reference is printed `DNBS(PD).CC.NO344./03.02.001/2013-14`, with a
  stray full stop. The extractor accepts that full stop. All 482 corpus references then resolve to
  their own document when written inside a sentence. `test_query_parser` checks this.
- **A page id needs its endpoint** (CLAUDE.md §5, C6). `NotificationUser.aspx?Id=455` matches no
  corpus document, while `bs_viewcontent.aspx?Id=455` is 455. A bare number in a question is never
  taken as a document id.

## F19 — Reference letter case, and what the dev set's expectations rested on (S3 final review)

- **References in any case.** All 482 corpus references resolve to the same key and the same
  documents when written in lower case, as they do in capitals; `test_query_parser` checks this.
  - Lower case needs evidence that the leading letters are a department code. Without it, "the
    19/21.07.001/2025-26" would be read as a department reference whose code is "THE".
  - The evidence is one of two things: a "." or "(" directly after the letters, or a code that
    the corpus's own references begin with. There are 14 such codes, read from the parsed
    records.
  - Unknown codes typed in lower case without a dot are not read: this is a recorded limitation.
  - A rejected leading word ("no.", "vide") does not hide the reference behind it, because the
    search resumes at the next word.
- **Ambiguity survives lower case.** `dbod.bp.bc.no.6/21.04.172/2013-14` still names 8115 and
  8994 (F18), and neither is chosen.
- **Development expectations.** 4 of the 44 hand-written rows rested on behaviour the review
  replaced:
  - DEV-02 and DEV-42: "today" was a synonym for "current"
  - DEV-08: a user's dotted date was read day first
  - DEV-13: present-perfect "since" was open ended

  Their 12 field changes are recorded as revisions. The original file is not rewritten.

## F20 — Hybrid retrieval over the eligible entries: what it costs and what it shows (S5)

Measured on 2026-12-23 with `src/retrieve/benchmark_search.py` (`data/notes/phase5_s5_benchmark.json`).
No gold question was read, and nothing below is an accuracy figure.

**Segments.**

- The corpus has 173 days on which some entry starts or stops being shown. The set is the same
  under all four configurations: every allowed closure date is also some entry's start or end.
- A calendar year from 1998 to 2025 splits into 3 to 14 segments (median 6; 2011 is the most).
- In the benchmark, a year is 8 segments and the 2023 against 2025 comparison is 13. Every
  segment has its own eligible set, so reuse happens across comparison sides with identical
  sets, not within one period. Reuse is tested.

**Cost per segment** (warm): about 0.25 s for dense search, 0.15 to 0.3 s to build BM25 over 3,000
to 3,900 eligible entries, and under 0.05 s for grouping, fusion and the excluded lookup.

| case | segments | first run | repeated |
|---|---:|---:|---:|
| single date | 1 | 0.99 s | 0.33 s |
| month | 1 | 0.75 s | 0.37 s |
| year | 8 | 4.5 s | 4.1 s |
| comparison | 13 | 8.6 s | 6.8 s |

- Cold load is about 27 s with the operating system's file cache warm. It covers entries and
  units (4 s), the 18 MB vector cache (12 s), the Qdrant store (2 s), the excluded keyword index
  (6 s) and the query model (4 s). The first loads of the session, with the file cache cold and
  an earlier cache check, took up to 78 s.
- Peak working set is 2.3 GB, and peak private bytes 4.3 GB, most of it the bge-m3 model.
- **Optimisation proposed, not made.** BM25 is rebuilt for each segment, although adjacent
  segments differ by a handful of entries. An incremental update of document frequencies would
  cut most of the year and comparison cost. It must give bit-identical scores to a fresh build
  before it is used. Coverage was not reduced to save time.

**Determinism.** Every result is identical:

- across runs
- after closing and reopening the store
- across processes with different `PYTHONHASHSEED` values (digest comparison)

This needed C50: Qdrant's local mode repeats neither its scores nor its stored vectors.

**Development examples** (`data/notes/phase5_s5_dev_examples.jsonl`; not scored):

- 44 phrasings: 31 retrieved, 2 `unsupported_only` (after the snapshot, and in the future),
  2 `undated` (relationship), 8 `needs_clarification` and 1 invalid. None of the last nine was
  searched.
- **Current rules.** On the snapshot only the 1,001 live entries are eligible, so current-rule
  pools hold live Directions only. 12382, 12848 and 12179, when named, are reported as not
  eligible and explained by the excluded lookup (withdrawn, with the withdrawal and replacement
  evidence of the relationship file).
- **Point-in-time questions** retrieve from 2,394 to 3,900 eligible entries. They are mostly
  withdrawn documents, older editions included. On 1 May 2022, DEV-22 forces in 12179's item
  3.1(d), the only part of 12179 in force that day.
- **Snapshot gap.** In DEV-32 (1 March 2026), the 610 eligible entries are documents of the July
  2026 round, such as 4395 and 4588. None of them supports an applicable-rule claim. A named one
  supports only what it itself provided (`document_text_support`; F21, C55).

**Limitations seen.**

- The intent rules do not read "Which ... changed" without an auxiliary as a change question.
- A calendar date written right after a reference ("under DOR...2025-26 on 1 July 2025") is read
  as the reference's date (S3 rule), so the question asks for clarification.
- ~~A `NamedParagraph` does not carry its kind, so annex and chapter labels are not matched
  (C51).~~ The kind is now read from `ParsedQuery.provisions`. An annex or chapter is matched
  only by its own heading, which covers 11.9% of cited labels (F21, C54).
- Undated relationship and timeline questions get document evidence and title candidates only;
  a timeline search across change dates is not built.

## F21 — The S5 review: exact dense ranking, BM25 signs, annex reach, the gap (S5)

Measured 2026-12-23 on the completed index, read only. No gold question, answer or evidence was
read.

**Dense ranking matches the NumPy oracle over full collections.**

- Coverage: 3 queries, 4 configurations and 6 dates (2001, 2012, 2021, 2024, 15 December 2025 in
  the gap, and the snapshot), 72 runs.
- In every run, one filtered Qdrant call returned exactly the eligible set. It matched the
  entries' own `covers`, `build_index.eligible_ids` (Qdrant's scroll) and the oracle's mask, with
  no duplicate.
- Before the fix:
  - scores differed from `numpy_search` by up to 1.3e-7, reordering near-ties in 58 of 72 runs;
  - the cause was unnormalised float32 norms (cached rows within about 1e-7 of 1, queries 1 ±
    8.5e-8) (C52).
- After:
  - scores agree within 7.8e-16;
  - no pair is out of order beyond 1e-12, and the top-50 groups are identical;
  - identical texts score identically.
- `test_search` repeats 24 of these runs (2 queries × 4 configurations × 3 dates) every time.

**Keeping zero and negative BM25 scores changed nothing measured.** No selected BM25 group scored
zero or below in 79 development searches, or on two narrow 1998 dates (18 eligible entries). The
case arises in small or homogeneous eligible sets: a one-entry set's only match scores -0.27. It
is covered by synthetic tests only (C53).

**Annex and chapter references mostly cannot be located from the metadata.**

- Units carry `clause_ref`, `clause_number` and order, but no parent section.
- Headings that name an annex, chapter or appendix: 56 units, 47 distinct labels, 16 of 288
  documents.
- Documents cite 386 distinct annex or chapter labels in their own text (113 documents). 46 of
  them (11.9%) have a heading that names them.
- One label sits on two different headings (13151, Chapter I).
- A heading match covers the heading unit only. In 12957, chapters I to III, VI, VIII and IX have
  no heading, so inferring the extent from position would file text under the wrong chapter. It
  is not done.
- The rest is a known limitation. The named document's eligible evidence is still retrieved by
  ordinary ranking, and nothing is claimed absent (C54).

**Only July-round leftovers are eligible in the snapshot gap.**

| | `dates_only` | the other three configurations |
|---|---:|---:|
| entries | 627 | 610 |
| withdrawn documents | 41 | 39 |

- All of them are fully withdrawn on 31 July 2026.
- No live entry is eligible on any gap date.
- From 31 July to 11 September 2026 nothing is eligible.

**Development examples after the review.** 3 of 44 rows changed (DEV-10, DEV-32, DEV-44), all in
the gap support label (`named_documents_only` → `none`). No row's top fused documents changed.

**Benchmarks after the review** (repeated runs, same machine and cases as F20):

| case | segments | before | after |
|---|---:|---:|---:|
| day | 1 | 0.33 s | 0.27 s |
| month | 1 | 0.37 s | 0.31 s |
| year | 8 | 4.1 s | 3.4 s |
| comparison | 13 | 6.8 s | 5.3 s |

- Cold load: 21.7 s; cache vectors 8.4 s.
- Peak working set: 2.37 GB.
- Results are identical across repeated runs.
- The differences are within run-to-run variation. Nothing was optimised.

## F22 — The cross-encoder on CPU: lengths, cost, reproducibility and reuse (S6 investigation)

Measured 2026-12-23 with `src/retrieve/benchmark_rerank.py` (`data/notes/phase5_s6_rerank_benchmark.json`).
Benchmark only: no production reranker exists. No gold question, answer or evidence was read; the
questions are the 44 development phrasings and the 5 S5 benchmark cases. Nothing below is an
accuracy figure.

**Model.** `BAAI/bge-reranker-v2-m3`, revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`,
`XLMRobertaForSequenceClassification` with one output. Weights `model.safetensors` only, SHA-256
`d9e3e081…5286`, 2,271,071,852 bytes; `tokenizer.json` SHA-256 `69564b69…9c15`. Five files
(2.29 GB) were downloaded at the pinned revision; README, images and the sentencepiece file were
not. No remote code. float32, CPU, 8 threads, SDPA attention, torch 2.14.0+cpu, transformers
5.16.1, tokenizers 0.23.2. The tokenizer file differs from bge-m3's, so the S4 counts do not
carry over.

**Input lengths** (question–passage pairs, reranker tokenizer, 4 special tokens per pair):

| set | n | median | p90 | p99 | max | >512 | >1,024 | >1,536 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| distinct pool pairs of the collected handoffs | 1,167 | 236 | 770 | 990 | 1,419 | 251 | 9 | 0 |
| same, with the §4.E `[title \| clause]` header | 1,167 | 276 | 820 | 1,032 | 1,445 | 284 | 13 | 0 |
| pool pairs of questions naming a provision | 91 | 585 | 888 | 992 | 1,088 | 46 | 1 | 0 |
| every searchable text with the longest question (28 tokens) | 4,441 | 140 | 575 | 907 | 1,430 | 529 | 6 | 0 |

- The longest text is `8173::clau-54` (1,430 with the longest question). The two cut variants
  are 415 and 766 tokens. No real combined-provision entry exists; synthetic ones built the
  builder's way reach 117, 251 and, for the two longest texts joined, **2,511**.
- **The model card's example truncates at 512.** The position limit is 8,192 and the card states no
  training length, so quality beyond 512 tokens is not documented. One in five pool pairs is
  longer than 512. In a synthetic check the model used text past token 512: a long passage with
  the answer at its end scored +3.0, the same passage without it −6.7, and the answer-at-end
  passage cut to 512 tokens −7.3 (diagnostic only).
- Nothing is truncated at any length measured. A guard of 2,048 refuses nothing today.

**CPU cost** (60 pool pairs, 20 per length bin, 19–20 questions per bin, length-sorted batches):

| batch | short pairs/s | medium | long | all pairs/s | real tokens/s | peak working set |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 3.86 / 3.54 | 1.19 / 1.11 | 0.35 / 0.40 | 0.75 / 0.81 | 294 / 317 | 2,371 / 2,383 MiB |
| 2 | 3.78 | 1.16 | 0.39 | 0.81 | 316 | 2,488 MiB |
| 4 | 4.56 | 1.19 | 0.32 | 0.72 | 282 | 2,606 MiB |
| 8 | 2.42 | 0.73 | 0.19 | 0.42 | 164 | 2,909 MiB |

(Batch 1 was run twice; both runs shown. The working set is the process peak so far, so each row's rise over the one before is that batch size's extra memory.) Larger batches do not help on this CPU, as with bge-m3
in S4. Model load 3.2 s after a 5.6 s hash check of the weights; first call 0.24 s. Private bytes
rose from 1,892 to 6,417 MiB at load and stayed there. In one process with the S5 retriever (4.3 GB private) the total
would be about 10–11 GB.

**Reproducibility.** Batch size 1 repeats to the bit (max difference 0.0, on the sample and on two
full pools). Batch sizes 2, 4 and 8 differ from batch 1 by at most 5.0e-6, because padding changes
the arithmetic, so at those sizes a score would depend on which other pairs share its batch. No
order changed in 36 within-question comparisons or in either full pool; the closest adjacent
scores in a pool were 6.9e-4 apart.

**Two full pools, measured at batch 1:**

| pool | groups | tokens | seconds | predicted by the sample's time model |
|---|---:|---:|---:|---:|
| 15 March 2011, NBFC investments (S5 single date) | 30 | 5,946 | 26.7 / 27.4 | 18.9 |
| current, 12957 named (DEV-42, 1 forced) | 31 | 16,635 | 67.2 / 63.4 | 53.7 |

The sample's fitted time model (`a + b·n + c·n²`) underestimates whole pools by 25–41%, so the
estimates below are given as ranges scaled by that factor.

**Score reuse across segments** (query-scoped, by exact question and text):

| case | segments | occurrences (fused + forced) | distinct pairs | avoided | est. without reuse | est. with reuse |
|---|---:|---:|---:|---:|---:|---:|
| single date | 1 | 30 + 0 | 30 | 0 | 19–27 s | 19–27 s |
| month | 1 | 30 + 0 | 30 | 0 | 13–19 s | 13–19 s |
| year 2022 | 8 | 240 + 0 | 46 | 194 | 215–300 s | 41–58 s |
| FY 2019-20 | 5 | 150 + 0 | 32 | 118 | 152–210 s | 32–45 s |
| 2023 against 2025 | 13 | 390 + 0 | 78 | 312 | 371–520 s | 72–101 s |
| "since 2016" | 8 | 240 + 0 | 75 | 165 | 245–345 s | 92–130 s |
| named document 12957, current | 1 | 30 + 1 | 31 | 0 | 54–67 s | 54–67 s |
| named provision 12179 3.1(d) | 1 | 30 + 1 | 31 | 0 | 32–45 s | 32–45 s |

- Every segment of these periods has its own eligible set (no search is shared), yet 80% of the
  year's and comparison's pair occurrences repeat a text already scored for the same question.
- Overflow is large and is not reranked: 46–739 fused-overflow groups per case, and 45
  named-overflow groups for 12957.
- With the §4.E header the distinct pairs rise slightly (year 46 → 52), because members of one
  text group carry different titles.

**Sanity checks** (synthetic, written for the harness; raw logits, batch 1):

| check | result |
|---|---|
| direct, related, unrelated (NOF) | 8.14, −3.08, −11.01: in that order |
| same wording, 70 against 60 per cent | 9.20 and 9.22: a tie. The model cannot tell which number is in force, as §4.E expected |
| same rule for HFC, NBFC, UCB, HFC question | 7.61, 0.79, −2.84: the category named in the text separates them |
| paragraph 14 on grievances, para 9 on grievances, para 14 on interest | 3.86, −1.44, −5.70: topic outweighs the paragraph number |
| long passage (~816 tokens), answer at start, at end, absent | 4.30, 3.05, −6.69 |

`sigmoid(logit)` is recorded beside each logit as a monotone rescaling only. It is not a calibrated
probability that a passage answers the question, and no threshold was set.

**Reranked order differs sharply from S5's.** In the single-date pool the reranker's first five came
from fused ranks 3, 24, 1, 7 and 6. That is an observation, not a quality claim: whether it helps
is measured in Phase 6 (R13, item 3).

## F23 — S7 reranking in the pipeline: latency, score reuse and memory, measured

**Measured 2026-12-23** with `src/retrieve/benchmark_pipeline.py` (report
`data/notes/phase5_s7_pipeline_benchmark.json`). Production S7 (`rerank.py`, contract
`s7-rerank-1`) after S5, approved settings, CPU float32, 8 threads, batch size 1. Four questions:
the S5 benchmark's single date, full year and comparison, and DEV-42 (names 12957). Question
text and dates only; no gold read. Each strategy ran in its own process.

**The production scorer equals the benchmark harness.** On the 60 sample pairs F22 recorded, it
gives the identical logits, bit for bit (60 of 60, maximum difference 0.0). Rankings were
identical between the two strategies' processes for all four questions, and in a repeat of the
single-date question in the same process.

**Latency, resident strategy (both models loaded), seconds:**

| question | segments | occurrences | distinct pairs scored | cache hits | S5 retrieval | reranking | total | F22 figure |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| single date (15 Mar 2011) | 1 | 30 | 30 | 0 | 5.0 (4.0 first embedding) | 19.1 | 33.0 (with 8.8 s reranker load) | 26.7–27.4 measured |
| named document (DEV-42) | 1 | 31 | 31 | 0 | 1.6 | 60.0 | 61.7 | 63.4–67.2 measured |
| full year (2022) | 8 | 240 | 46 | 194 | 6.3 | 42.5 | 48.8 | 41–58 estimated |
| comparison (2023 v 2025) | 13 | 390 | 78 | 312 | 7.6 | 76.4 | 84.0 | 72–101 estimated |
| single date, repeated | 1 | 30 | 30 | 0 | 0.3 | 18.9 | 19.2 | |

- Every estimate held. The single-date pool scored faster than the harness measured it (19 s
  against 27 s) on identical inputs and settings; the cause was not isolated, so the harness's
  figure is kept as the conservative one.
- Score reuse avoided 81% of evaluations on the year (194 of 240) and 80% on the comparison
  (312 of 390), as F22 predicted. No search is shared between segments here; every saving is an
  identical (question, text) pair across segments.
- Nothing was over the limit: the longest pair was 1,419 tokens (comparison). Every group was
  scored whole; no piece scoring and no unscored group occurred.
- No mandatory evidence was needed outside the top 8 in these four. DEV-42's named document
  already had groups in its top 8.
- The S7 handoff check before reranking took 0.01–0.12 s; `rerank_check` found no problems.
- Reranking is 87–98% of the pipeline time once the models are loaded (58% on the first question,
  which also loads both). Model loading in a resident session is once: 8.8 s, of
  which 6.3 s is the full SHA-256 of the 2.3 GB weights.

**Memory (MiB; working set / private bytes):**

| point | resident | sequential |
|---|---|---|
| system RAM available before the run | 10,577 | 10,341 |
| retriever loaded, no model (entries, vectors, units) | 856 / 1,788 | 856 / 1,788 |
| + bge-m3 after the first query embedding | 2,314 / 4,322 (+1,458 / +2,534) | 2,315 / 4,323 |
| bge-m3 released | — | 896 / 1,863 (−2,460 private) |
| + reranker loaded | 2,584 / 6,768 (+2,446 private) | 1,132 / 4,267 |
| peak private while loading the reranker | 8,937 | 6,748 (highest of four loads) |
| after reranking (weights paged in) | 3,777 / 6,948 | 2,326 / 4,482 |
| steady across later questions | 3,783–3,880 / 6,953–7,083 | 965–1,036 / 2,119–2,239 between questions |
| peak working set, whole run | 3,917 | 2,461 |
| lowest system RAM available during the run | 6,196 | 7,834 |

- The reranker costs about 2.4 GB private once loaded and about 4.6 GB transiently while
  loading (8,937 − 4,322). The F22 estimate of 10–11 GB for both models was high: the measured
  resident peak was 8.9 GB private, 3.9 GB working set, and the steady state 7.0 GB private.
- Releasing works: bge-m3's release returns about 2.46 GB of private memory, the reranker's
  about 2.35 GB. Memory did not grow across five questions (resident private 6,953 → 7,083).
- Resident never left less than 6.2 GB of system RAM available, so it caused no memory pressure
  on this machine at this time. Sequential lowers the peak by about 2.2 GB (8.9 → 6.7 GB) and
  the between-question footprint from 7.0 to 2.2 GB.

**Sequential costs time.** Totals were 35.9, 73.9, 91.3 and 89.8 s against 33.0, 61.7, 48.8 and
84.0 s. Each question reloads bge-m3 (query embedding 3.2–7.5 s instead of 0.2) and the reranker
(2.4–5.3 s, without re-hashing the weights), and releases both (about 1–2 s each). Reranking itself
also varied between processes on identical work (full year 64.4 s against 42.3 s), so single-run
differences of that size are timing noise on a shared machine, not a property of the strategy.

**What this does not settle.** The generation model (Qwen2.5-14B) is not loaded. The application's
lifecycle strategy is decided after the generation benchmark, when a third model competes for the
same memory.

## F24 — What the graph can say about retrieved evidence (S6 annotation coverage)

Computed by `src.retrieve.measure_annotate` from the relationship files, graph, documents,
searchable entries and registry. Written to `data/notes/phase5_s6_annotation_report.json`.
Nothing here uses the evaluation data.

**Relationships (676; all in the validated graph).**

| type | rows | by primary source |
|---|---:|---|
| `consolidates` | 511 | annex_link 511 |
| `replaces` | 105 | annex_link 51, prose 42, prose_reviewed 6, annex_row 6 |
| `amends` | 59 | prose 49, prose_reviewed 10 |
| `partially_withdraws` | 1 | prose_reviewed 1 |

- 31 rows are quotations (`attribution: reprinted`); 645 are direct statements.
- Date kinds:

  | kind | rows |
  |---|---:|
  | source-stated | 72 |
  | assumed issue date | 285 |
  | publication date unknown | 37 |
  | inherited from the older instrument | 268 |
  | unknown | 14 |

  So **85% of relationships have no date of their own that the source establishes**.
- **Closure-capable: 61.** That is every `closes_superseded` row; all pass
  `closure_from_relationship`. By label:

  | label | rows |
  |---|---:|
  | headline (stated) | 9 |
  | labelled assumed | 15 |
  | sensitivity only | 37 |

  Only **15** fall on a resolved corpus document. The others name a reference only, or an id
  outside the corpus.
- **Superseded identity, endpoint-aware:**

  | identity | rows |
  |---|---:|
  | link matches the corpus page | 214 |
  | joined by the official list | 35 |
  | joined by review | 7 |
  | id outside the corpus | 339 |
  | reference only | 71 |
  | link names another endpoint | 10 (C63) |

  So 256 of 676 (38%) resolve to a document whose text we hold.

**Documents and searchable entries.**

| | n | documented | closure-capable replacement | names an unresolved target | no known relationship |
|---|---:|---:|---:|---:|---:|
| withdrawn | 281 | 182 | 15 | 85 | 99 |
| live | 13 | 0 | 0 | 0 | 13 |
| entries | 5,013 | 2,750 (55%) | 257 | 1,417 | 2,263 (45%) |

The middle three columns overlap. **No live Direction is the acting document of any
relationship.** The live Directions' own repeal annexes are not in the graph (their supersession is
the Nov-2025 round, which the withdrawal records hold). So the graph never says which live text
replaced a withdrawn one. That is the `inferred_withdrawn_to_live` gap (F11), seen from the
retrieval side. "No known relationship" is not "independent": the graph is incomplete (F1, F8).

**On the development phrasings** (44 S5 and 35 S7 results):

- 57% of S5 members and 58% of S7 members carry at least one relationship.
- 2.1% of each carry an eligibility closure.
- Of the temporal positions shown, 63% are `timing_unknown_not_assumed_to_have_occurred` (S5:
  6,221 of 10,011), 26% depend on an assumed date, 7% are source-stated, and 5% are later
  retrospective context.

The graph mostly tells a reader that a relationship exists, not when it took effect.

**Registry.** One entry (SQ-0001, 9773 paragraph 23), so 1 of 5,013 searchable entries is warned.
The other candidates read were rejected as not verifiable source defects, or as belonging to
other categories (docstring of `build_source_quality.py`). The registry is this small because it
holds only verified, documented defects, not because the sources are clean.

**Cost.**

| measure | value |
|---|---|
| graph load | 1.1 s, 34 MiB traced peak |
| annotation, median | 0.017 s (S5), 0.020 s (S7) |
| annotation, maximum | 0.19 s |
| traced peak per annotation | 1.7 MiB median, 15.8 MiB maximum |
| annotation JSON | 0.27 MB median, 1.46 MB maximum |

Against the S7 reranking time (F23), this is negligible.

## F25 — What S8-A evidence preparation hands on, and what it cannot yet say

Computed by `src.generate.measure_evidence` over the 44 development phrasings: S5, then S7 with
fixed fake logits (list shapes, not ordering), then S6 and S8-A. Written to
`data/notes/phase5_s8a_evidence_report.json`. **These are counts and costs, not accuracy.**
Nothing here says whether any card answers its question, and no gold file is read.

**Structural status (identical for S5 and S7 on every phrasing).**

| status | S5 | S7 |
|---|---:|---:|
| ready for generation assessment | 26 | 26 |
| partially available | 4 | 4 |
| no structural evidence | 1 | 1 |
| relationship only, undated | 2 | 2 |
| unsupported request | 2 | 2 |
| clarification required | 8 | — |
| invalid input | 1 | — |

"Ready" means only that each requested segment holds evidence of the kind its claim needs.
The partial cases are:

- two period questions whose last segment falls in the snapshot gap (DEV-10, DEV-44);
- a named provision excluded on the date (DEV-21);
- an annex whose location is unresolved (DEV-22).

**Shape (31 retrieved bundles each).**

| measure | S5 | S7 |
|---|---|---|
| cards | 633: 380 ordinary, 228 extended, 1 mandatory, 24 context | same counts |
| citations | 657 | 647 |
| cards with more than one source identity | 23 | 13 |
| citations of a combined entry (several pieces) | 2 | 0 |
| distinct documents per bundle | median 7, maximum 18 | median 7, maximum 18 |
| evidence characters per bundle | median 13,438, maximum 118,416 | median 14,152, maximum 116,529 |
| distinct-text characters per bundle | median 11,418, maximum 34,392 | median 10,452, maximum 32,906 |

**Repetition across segments is the size problem, not the budget.** A period question splits
into segments wherever any eligibility changes, up to 13 here. Each segment carries its own 8
cards, because validity and relationship timing differ per segment. In 9 of 31 bundles the
same text appears in several segments, and up to 80% (S5) or 76% (S7) of a bundle's evidence
characters are repeats. S8-B should measure prompt length on distinct texts, with per-segment
references, before deciding any token budget. No budget is applied at S8-A.

**Start dates.** Of the units cited by S7 cards, 302 of 647 (47%) have a start the source
establishes (`stated`, `stated_for_this_provision`). The others:

| start date | units |
|---|---:|
| assumed issue date | 187 |
| restated from an older instrument | 117 |
| multiple dates, not resolved | 26 |
| publication date unknown | 15 |

`start_dates_not_established` is raised in 29 of the 35 S7 bundles: almost every answer will
need to say how a date is known.

**Institution scope is mostly not established, by design.** Only 21 documents state their
applicability explicitly under an Applicability heading, 13 unambiguously: 10 live Directions
and the NBFC-Factor, NBFC-P2P and HFC statements. 85% of S7 citations (547 of 647) carry no
statement. For the 200 S7 comparisons with a question category the outcomes were:

| outcome | comparisons |
|---|---:|
| match | 5 |
| mismatch | 9 |
| overlap not established | 15 |
| scope not established | 171 |

The mismatches are real wrong-group passages. On DEV-01 (NBFC Net Owned Fund), the SFB, UCB and
commercial-bank Directions' "Finance to NBFCs" clauses are rules for banks lending *to* NBFCs.
They are flagged `staleness: not_applicable` (F16). A title-based rule would have called many
more passages "applicable" with no textual basis.

**Graph-derived limitations on cited passages (S7).**

| limitation | occurrences |
|---|---|
| documented amendment, not located on the passage | 5 citations |
| source-quality warning (SQ-0001) | 1 citation |
| coexisting editions, order not established | 67 segment findings in 21 bundles |
| relationship records with an unverified identity (C63 class) | 1 of 6 |

**The overflow mechanism skips the pool remainder.** In a standard search 22 groups (pool
positions 9 to 30) are in the S5 pool and, with S7, already ranked. Yet they are reachable by no
list and no `request_overflow`, which takes only groups beyond the pool. A targeted expansion
therefore starts at fused rank 31. S8-A reports them as `pool_unlisted`. A `pool_remainder`
source is proposed for approval, with no S7 change.

**Cost.**

| measure | value |
|---|---|
| preparation, median | 0.032 s (S5), 0.036 s (S7) |
| preparation, maximum | 0.39 s |
| traced peak per preparation | 2.0 MiB median, 16.4 MiB maximum |
| scope index load | 0.9 s, 66 MiB peak, once |
| bundle JSON | median 0.27 MB (S5) and 0.34 MB (S7), maximum 1.41 MB |
| generation input JSON | median 23 KB (S5) and 28 KB (S7), maximum 286 KB |

The bundle is large because it copies S6's relationship and document tables. The generation
input carries only what a generator needs. Against reranking (F23), preparation is negligible.

## F26 — The S8-B generation benchmark: what fits, what the host can hold, and why no answer was generated

Source: `data/notes/phase5_s8b_generation_benchmark.json`; harness
`src/generate/benchmark_generation.py` (isolated); compaction `src/generate/compact.py`.
**Nothing here measures answer quality: no answer was generated.**

**Model.** `qwen2.5:14b-instruct` = `14b-instruct-q4_K_M`, Ollama id `7cdf5a0187d5`, weights blob
`sha256:2049f567…0a54` (8,988,110,688 bytes), template `sha256:eb440283…5175`, Ollama 0.40.25. The
manifest matches the registry manifest read before the download, and Ollama checked the SHA-256
on pull. The weights are under `~/.ollama`, outside Git.

**One probe load (4,096 tokens, a 37-token prompt).**

| measure | value |
|---|---|
| load | 19.8 s |
| Ollama's split | 10.0 GB, 77% CPU / 23% GPU (GPU 2.3 of 4 GB) |
| available RAM | 8,884 → 1,444 MiB lowest |
| available commit | 7,653 → **108 MiB** lowest; Windows grew the page file by 1.7 GB |

The model was unloaded at once. The host has 31.7 GB, but other applications held about 22 GB.
On this Windows build the weights are commit-charged, not a file mapping that could be evicted.

**Memory guard.** A load needs the measured footprint plus 2 GB of RAM and 1 GB of commit. Both
4,096 and 8,192 are refused at the measured state (commit 7,803 MiB against 8,424 needed). No
case was run. Running anyway would have repeated the 108 MiB commit edge, which the brief forbids.

**Context: the lossless input does not fit 8,192.** Prompt tokens of the 10 real cases (local
Qwen tokenizer; it matched Ollama's count exactly on the one prompt compared):

| case | prompt tokens | smallest context that fits with 1,024 output |
|---|---:|---|
| B06 unsupported historical, B09 unverified replacement | 1,715, 1,869 | 4,096 |
| B01, B02, B03, B04, B05, B07, B08 | 7,246 – 10,434 | **16,384** |
| B10 one fiscal year (40 cards, 13 segments) | 23,923 | 32,768 |

So 8,192 serves only refusal-shaped questions. An ordinary 8-card bundle is 6.5k–8k tokens of
input before the prompt: about 5k of passage text, then metadata and records. 16,384 is justified
on fit, but its KV cache (3 GB) puts the footprint near 9.8 GB, which this host cannot hold
while the other applications run.

**Compaction is lossless and helps most where the text repeats.** All 44 development generation
inputs round-trip exactly. The compaction stores each text once, document metadata once, defaults
once, and derives the allowed ids. Characters: 34.7% saved in total, median 10.9%, up to 53.6%.
Tokens on the cases: 7–9% on 8-card bundles, 35–42% on comparison and year bundles. Character and
token savings are close here, but not equal (B02: 8.7% of characters, 6.7% of tokens). Bundles
with no evidence grow by about 100 characters.

**Gaps found.**

- The generation input carries a source-quality warning only as its registry id (`SQ-0001`). The
  model cannot disclose an inconsistency it is not told about. The harness adds the registry's
  `disclose` and `never` notes as a labelled block; S8-C needs this in the input contract itself.
- A prompt-eval rate from 37 tokens (22 tokens/s) is not a throughput. If it held, a 9k-token
  prompt would take about 7 minutes on CPU before the first answer token. That is an
  **unmeasured** extrapolation and must be measured before any latency claim.

## F27 — What the generation prompt's tokens carry

Source: `data/benchmark/s8b/r2/composition.json` (`benchmark_generation composition`). Every
prompt token is assigned to the JSON field or prompt part its first character comes from; the
categories sum exactly to the counted prompt.

| category | B01 ordinary (8,657) | B03 comparison (9,669) | B08 warning (8,538) | B10 fiscal year (23,932) |
|---|---:|---:|---:|---:|
| regulatory passage text | **51%** | 20% | 32% | 11% |
| serialization (keys, braces, quotes) | 16% | **26%** | 19% | **28%** |
| temporal segments and dates | 8% | 18% | 9% | 17% |
| source and citation identity | 10% | 14% | 9% | 11% |
| graph relationships | 0% | 5% | 2% | **18%** |
| source-quality disclosure | 0% | 0% | 13% | 0% |
| structural limitations and roles | 3% | 5% | 4% | 6% |
| institution scope | 1% | 0% | 0% | 5% |
| technical metadata (digests, spans, versions, boundary) | 3% | 3% | 3% | 2% |
| prompt instructions + chat wrapper | 8% | 7% | 8% | 3% |

The generation input holds **no retrieval score or rank** (0 tokens). The answer schema would be
372 tokens if Ollama added it to the prompt; it is sent as `format`.

Where the tokens could be saved. These are possibilities only; **nothing has been removed** and
no reduced prompt exists.

- **Serialization:** 1,390 to 6,669 tokens are JSON keys and punctuation. A line-oriented
  rendering of the same fields might save half or more. Risk: a rendering is a second format to
  keep lossless, and ids must stay exactly copyable.
- **Graph annotations repeated per citation (B10):** 213 unverified relationship ids are spread
  over 49 sources. Naming each id once, with per-source pointers, would cut most of the 4,342
  tokens. Risk: the per-source mapping is what keeps a C63 link from being read as verified, so it
  must stay exact.
- **Technical metadata:** about 230 to 530 tokens (digests, `not_built_here`, the boundary that
  the system prompt already states, piece spans). This is useful for trace and validation, not
  for the model. Risk: low, if the full input is kept beside the prompt for checking.

In the comparison and fiscal-year cases, regulatory text is a minority of the prompt. The
context these cases need is driven more by structure than by evidence.

## F28 — B09 at 4,096: the watchdog stopped the load; loading needs more commit than the guard assumed

Source: `data/benchmark/s8b/r2/pilot_runs.json`, `pilot_B09_summary.json`. **No answer was
generated; B09 does not count as a completed pilot case.**

- **Preflight passed** (11,546 MiB available, 8,869 MiB commit free, against 9,448 / 8,424
  required).
- **During the load** (21.5 s before the stop):
  - commit headroom fell to **503 MiB**, under the watchdog's 512 MiB floor;
  - available RAM fell to 3,961 MiB;
  - Windows grew the commit limit by 1,252 MiB.
  The watchdog unloaded the model before the case began.
- **After the unload:** available RAM and commit were back within 9 and 42 MiB of their starting
  values.
- **Commit charge of loading the model at 4,096**, all measured:
  - ≥ **9,620 MiB** at the stop (a lower bound, since the load did not finish);
  - 9,230 MiB at the lowest point of the completed probe load on 2026-12-23;
  - 8,361 MiB once that load had settled.
  The guard's 7,400 MiB footprint came from the settled probe values. It understates the
  transient peak during the load, which is why the preflight passed and the watchdog then
  tripped.
- **Pages input** averaged 98,000/s (peak 269,000/s) during the load. This includes reading the
  9 GB weights file, so it cannot be separated from paging of other processes.
- **Not measured:** CPU/GPU split (unloaded before `ollama ps`), prompt and generation
  throughput, time to first token, schema overhead.

**Refined requirements (estimates, not applied to the guard; for approval).** Commit free must
cover the peak charge plus the 512 MiB floor and the 1,024 MiB margin. The 16,384 and 32,768
figures add full f16 KV growth to the 4,096 lower bound and are unmeasured.

| context | peak commit charge | commit free needed |
|---|---:|---:|
| 4,096 | ≥ 9,620 (measured lower bound) | ≈ 11,200 |
| 16,384 | ≈ 11,900 (estimate) | ≈ 13,500 |
| 32,768 | ≈ 15,000 (estimate) | ≈ 16,500 |

Today about 36 GB of commit is held before any load, against a limit near 44.8 GB.

*F28 addendum (2026-12-24, C70).* The refined commit requirements are now the guard's values:
4,096: 11,200; 16,384: 13,500; 32,768: 16,500 MiB free. They are estimates built on one
measured lower bound, not established sufficient requirements.

## F29 — The first generated answer: B09 meets its expectation, but generation runs at 1.4 tokens/s

Source: `data/benchmark/s8b/r2/pilot2_summary.json`, `pilot2_B09_runs.json`,
`pilot2_B09_evaluation.json`. Ollama 0.40.26 under `s8b-env-1`. **One completed case. B01 and B03
were not executed:** the paging protection stopped the pilot after B09's answer was complete.

| B09, 4,096 context | measured |
|---|---:|
| load, wall | 82.3 s |
| CPU / GPU | 77% / 23% (2.3 of 4 GB of GPU memory) |
| prompt / output tokens | 1,871 / 251 |
| extra prompt tokens from the schema | 0 (decoding cost not measured) |
| prompt speed | 20.0 tokens/s |
| generation speed | **1.4 tokens/s** |
| time to first token | 95.4 s |
| total response | 272.7 s |
| commit rise: load peak / settled / generation peak | 10,914 / 10,184 / 11,328 MiB |
| lowest available RAM | 9,402 MiB |

- **Answer.** Schema valid, no invented id, no unsupported claim, no replacement stated. It meets
  the declared expectation. It is thin: it cites R1 only and mentions neither the five verified
  consolidations nor the withdrawal. It also gives a segment id that does not exist, and fills in a
  refusal while calling itself partially answered.
- **Paging.** 11 of 270 one-second samples were above 2,000 pages input/s; 10 stop a run. The page
  file had peaked at 207 MiB, so these were mostly file reads, not swapping. The process and the
  moment were not recorded, so the cause is not established.
- **The C70 commit figure for 4,096 is too low.** 11,200 MiB free, less a load peak of 10,914, leaves
  286 MiB, under the 512 floor. Adding floor and margin to the generation peak gives about 12,900 at
  4,096 and, with calculated KV growth, 15,200 at 16,384 and 18,300 at 32,768. **Not applied.**
- **The slowness is unexplained.** It was on mains power with 9 GB of RAM free. CPU clock was not
  recorded during the run, and one run cannot separate the hardware from the schema's decoding cost.

## F30 — B01: the number is right, the institution is wrong, and generation is slower still

Source: `data/benchmark/s8b/r2/pilot3_summary.json`, `reviews/s8b-review-B01.json`. One run, 16,384
context, 2026-12-27. The paging protection tripped again after the answer was complete.

**The answer is not correct.** It says the minimum for *NBFCs* is ₹20 crore. The cited paragraph sets
that for *housing finance companies*, which the answer never mentions. No supplied passage gives a
general NBFC minimum. Every declared check and the schema pass, so those checks cannot detect a wrong
institution. The production verifier needs a scope check.

| | B09 (4,096) | B01 (16,384) |
|---|---:|---:|
| load | 82.3 s | 26.8 s |
| prompt / output tokens | 1,871 / 251 | 8,657 / 265 |
| prompt tokens/s | 20.0 | 26.7 |
| generation tokens/s | 1.42 | 0.79 |
| time to first token | 95.4 s | 324.4 s |
| inference | 272.7 s | 658.3 s |
| layers on the GPU | 9 of 49 | 7 of 49 |
| peak commit rise | 11,328 MiB | 12,557 MiB |

**Bottleneck, established.** Generation runs on the CPU: 7.9 of 8 cores busy with Ollama, GPU 7% busy,
42 of 49 layers in main memory. Prompt processing runs on the GPU: 99% busy, with its software thermal
slowdown active in 97% of samples at about 75 C. CPU clock averaged 2.8 GHz in generation, above its
2.4 GHz base.

**Bottleneck, hypotheses.** The laptop has one 32 GB memory module, so one memory channel, which limits
CPU generation; but by rough arithmetic that alone does not explain 0.79 tokens/s. The cost of
schema-constrained decoding is unmeasured.

**Paging.** Ollama runs this model with memory-mapping off.
- B09: 8,772 MiB were paged in outside the answer phase, close to the 8,572 MiB weights file: the load.
  395 MiB were paged in during the answer. The cause of those cannot be recovered.
- B01: 1,143 MiB were paged in during the answer and 1,124 MiB read from disk. Page-file use stayed at
  208-211 MiB, about 10 MiB was paged out, and Ollama read 8 MiB. This points to other programs' files,
  not swapping and not the weights. It is not proof: no counter names the file or the process.

**What it means for the benchmark** (estimates from B01's own rates). B03: about 377 s of prompt, then
room for about 415 output tokens in 15 minutes. B10: about 1,450 s of prompt, so it cannot finish. The
declared 1,024 output tokens would need 1,290 s, more than the limit by themselves. Phase 6, 1,075
answers: 3.4 days at B09's time each, 8.2 days at B01's.

## F31 — The compact layout fits ten of eleven cases into 8,192 tokens

Source: `data/benchmark/s8b/r3/tokens.json`. Measured 2026-12-27 with the local tokenizer. No generation model
was loaded. Prompt tokens include the instructions (A 652, B and C 782) and the chat template. "Total" adds the
1,024-token output allowance.

| Case | A: r2 | B: compact | C: compact + scope label | C total | context A → C |
|---|---:|---:|---:|---:|---|
| B01 | 8,657 | 6,818 | 6,974 | 7,998 | 16,384 → 8,192 |
| B02 | 7,317 | 4,942 | 4,984 | 6,008 | 16,384 → 8,192 |
| B03 | 9,669 | 5,210 | 5,240 | 6,264 | 16,384 → 8,192 |
| B04 | 10,435 | 6,119 | 6,155 | 7,179 | 16,384 → 8,192 |
| B05 | 7,250 | 5,304 | 5,346 | 6,370 | 16,384 → 8,192 |
| B06 | 1,724 | 1,116 | 1,116 | 2,140 | 4,096 → 4,096 |
| B07 | 8,819 | 6,970 | 7,140 | 8,164 | 16,384 → 8,192 |
| B08 | 8,538 | 5,918 | 5,942 | 6,966 | 16,384 → 8,192 |
| B09 | 1,871 | 1,345 | 1,345 | 2,369 | 4,096 → 4,096 |
| B10 | 23,932 | 7,917 | 7,965 | 8,989 | 32,768 → 16,384 |
| B11 | 8,696 | 6,893 | 7,049 | 8,073 | 16,384 → 8,192 |

- **Ten of eleven fit 8,192** in B and in C. B10 does not. B07 has 28 tokens to spare, so any addition to the
  instructions can push it out.
- The scope label costs 0 to 170 tokens. B06 and B09 have no citations, so their B and C texts are identical.
- What is left is mostly regulation: B01's passages alone are 4,399 tokens, and they are kept exactly.
- **Estimate, not a measurement:** at B01's own 26.7 prompt tokens/s, 1,683 fewer tokens save about 63 s of its
  324 s to first token. Generation speed is a separate, larger cost that the layout does not address.

## F32 — The first 4B answer is faster, incomplete and wrong about relationships

Source: `data/benchmark/s8b/r4/` (`runs/4B-C-B09_*`, `stage-a-summary.json`) and `reviews/s8b-review-4B-C-B09.json`.
One run of one known regression case, 2026-12-27. B01 was not run.

**Answer: fail.** It reached the 1,024-token output limit, so the JSON is not closed. In the part that exists:

- 5 of 6 claims say that RBI/2004-05/69 "is superseded by" a circular that only **consolidated** it. This is the
  failure declared before the run.
- Claim 2 gives record R2 the wrong circular: RBI/2009-10/19 instead of RBI/2010-11/29. The one unverified link is so
  presented as verified.
- All 6 claims use a document number as `segment_id` and name a comparison side. Both should be empty.
- The six citations exist. That alone proves nothing, as before (F29, F30).

The input may contribute: relationship rows say `superseding` and `superseded` for consolidations too. Not tested.

| B09, context 4,096 | 14B, original input | 4B, corrected compact input |
|---|---:|---:|
| load | 82.3 s | 75.3 s |
| prompt / output tokens | 1,871 / 251 | 2,130 / 1,024 (limit) |
| prompt tokens/s | 20.0 | 32.4 |
| generation tokens/s | 1.42 | 7.79 |
| time to first token | 95.4 s | 65.8 s |
| inference | 272.7 s | 197.2 s |
| layers on the GPU | 9 of 49 | 26 of 37 |
| peak commit rise | 11,328 MiB | 6,172 MiB |
| seconds above 2,000 pages/s in the answer | 11 (stopped) | 0 |

Model, input layout, scope information, names and template changed together, so no single cause can be named.

**Targets, not met and met.** Inference under 120 s: no (197 s). At least 5 output tokens/s: yes (7.8).

**A one-off cost at first use.** The first 512 prompt tokens took 52.9 s and the next 1,536 took 9.5 s. Meanwhile one
CPU core was busy, the GPU was idle, and NVIDIA's compile cache was being written. The 14B's B09 shows the same, its
later B01 does not. This points to GPU code being compiled on first use: about 50 s of this run, **an estimate**.

**Other observations.** Indentation used about 190 of the 982 output tokens, counted with our tokenizer. The fields came in alphabetical
order, so the 4B writes citations before the statement they support; the 14B wrote the schema's order. The laptop
reported battery power three minutes after the run; whether the 14B ran on battery is not recorded.

## F33 — B09's prompt grew by 259 tokens, all of it explained

Source: `data/benchmark/s8b/r4/b09-token-reconciliation.json`. Measured with the local tokenizer; Ollama processed the
same totals.

| Change from r2 (1,871) to r4 (2,130) | Tokens |
|---|---:|
| compact rows instead of JSON | -656 |
| instructions: layout paragraph (r3) | +130 |
| instructions: three sentences (r4) | +60 |
| names of seven record-only documents (r4) | +725 |
| chat template, answer schema | 0 |
| **Net** | **+259** |

The names cost more than the compact layout saved on this case. References take 332 of the 725 tokens, titles 246 and
dates 91.

## F34 — Applicability is now found in 108 documents; how far that is verified

Sources: `data/benchmark/s8b/audits/scope-audit-1.json`, `r5/validation.json`. 288 documents have text (275 withdrawn, 13 live).

| | Revision 1 | Revision 2 |
|---|---:|---:|
| documents with a statement | 21 | 108 |
| of these in the audit | 21 | 90 |

The audit covers 99 documents:

| Group | Documents | Confirmed | Rejected |
|---|---:|---:|---:|
| already extracted | 21 | 21 | 0 |
| new candidates (the 26 of C78) | 26 | 25 | 1 (1289) |
| other wordings | 52 | 43 | 9 |

Extractor against audit: 81 agree with a verdict typed from source excerpts, 17 with one typed from the extractor's own
output (not independent), 0 missed, 0 differ. One statement found where the audit has none: 7395 (C80).

**Not verified:** the statements of 18 documents outside the audit. Of the 108 documents cited by the benchmark and
the development inputs, 30 have no reading: 7 with a statement, 23 with wording that nobody has judged. Another 44 have no
applicability wording by our pattern. A higher count is not evidence of correctness, and corpus coverage is not
established.

**Forms known to be unread:** "extended to Government NBFCs (except those in Base Layer)" (12543, cited in B05; the
sentence is in the passage itself), and "every company which is a financial institution but ..." (5063).

**Effect.** 9 of 11 benchmark inputs and 26 of 44 development inputs change, only in their scope fields and scope
findings. B06 and B09 do not change. In B01, B07 and B11 the change is 12952; B07 also 12957 and 12977; B02 is 5073,
5771 and 5825. Layers B, C and D report no problem for any of the 55. All documents cited by B01, B07 and B11 are in
the audit; B02 cites two that are not (3206, 5771).

**B01.** 12952 names seven groups and eight exclusions. Its two passages are about co-lending and loan transfers; they
mention net owned funds only as something to deduct from, with no amount. The HFC rule keeps its conditions (E1.1).
The declared expectation stands.

**B09.** All six records read as consolidations, R1 as not verified, W1 as a withdrawal, and the direct replacement as
`not_established_by_supplied_records`. The earlier answer's wrong reference for R2 is now detected automatically.

## F35 — What the three corrections cost in prompt tokens

Source: `data/benchmark/s8b/r5/tokens.json`. Whole requests, local tokenizer, no model run.

| Case | r4 | scope information | scope instructions | relationship rows | relationship instructions | concise instructions | r5 | context |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| B01 | 8,011 | 846 | 72 | 0 | 167 | 166 | 9,262 | 16,384 |
| B02 | 5,926 | 508 | 72 | 0 | 167 | 166 | 6,839 | 8,192 |
| B03 | 6,189 | 1,056 | 72 | 0 | 167 | 166 | 7,650 | 16,384 |
| B04 | 7,328 | 1,209 | 72 | 0 | 167 | 166 | 8,942 | 16,384 |
| B05 | 6,249 | 584 | 72 | 0 | 167 | 166 | 7,238 | 16,384 |
| B06 | 1,968 | 0 | 72 | 0 | 167 | 166 | 2,373 | 4,096 |
| B07 | 8,345 | 1,519 | 72 | 0 | 167 | 166 | 10,269 | 16,384 |
| B08 | 6,679 | 1,044 | 72 | 129 | 167 | 166 | 8,257 | 16,384 |
| B09 | 2,130 | 0 | 72 | 395 | 167 | 166 | 2,930 | 8,192 |
| B10 | 8,693 | 784 | 72 | 0 | 167 | 166 | 9,882 | 16,384 |
| B11 | 8,086 | 830 | 72 | 0 | 167 | 166 | 9,321 | 16,384 |

The instructions cost 405 tokens in every case. **B09 moves from 4,096 to 8,192** by 114 tokens (2,930 + 1,024 + 256 =
4,210), so its next timings cannot be compared directly with F32. B03 and B05 pass 8,192 by 738 and 326.

## F36 — With the corrected input the 4B gets both main answers right; neither is a full pass

Source: `data/benchmark/s8b/r5/runs/`, `reviews/s8b-review-4B-D-*.json`. One run each, 2026-12-27. Both are known regression
cases that shaped the corrections, so this is not evidence of general quality.

| | B09 | B01 |
|---|---|---|
| Main content | right: six consolidations, no replacement stated, R1 not verified | right: ₹20 crore for housing finance companies only; no general NBFC minimum |
| Regulatory correctness, as declared | **fail**: invented segment id "1798" | **not met in full**: does not say that the start date is not established |
| Structured output | pass | pass |
| Citation support | partly: R1 discussed, not cited | partly: E2.1 gives no amount |
| Institution scope | not applicable | pass |
| Temporal | withdrawal date left out | partly: the transition to 2023 reads as if still open |
| Relationship | pass, one sentence close to a denial | not applicable |
| Completeness | fail: withdrawal and circular names missing | partly: certificate, cancellation, conversion missing |

**Both answers** fill in the refusal fields although they are not refused, and repeat one point many times despite the
instruction. Earlier errors that did not return: supersession claims, a wrong circular, the NBFC generalisation, the cut
output. Model, layout, scope, terms and instructions changed together, so no improvement has one established cause.

**Source check before the runs** (`reviews/s8b-source-check-r5.json`): read in RBI's saved pages with a separate script. The
inputs of both cases are right. 5072's link for R1 goes to another endpoint, but the same page also links the circular correctly
in its text, so R1's "not verified" is cautious, not a doubt about the match.

## F37 — The 4B is usable at 8,192 tokens and slow at 16,384

Source: `data/benchmark/s8b/r5/stage-a-revised-summary.json`; 14B from F29 and F30.

| | 14B B09 | 4B B09, r4 | 4B B09, r5 | 14B B01 | 4B B01, r5 |
|---|---:|---:|---:|---:|---:|
| context | 4,096 | 4,096 | 8,192 | 16,384 | 16,384 |
| load | 82.3 s | 75.3 s | 11.7 s | 26.8 s | 13.9 s |
| prompt / output tokens | 1,871 / 251 | 2,130 / 1,024 (cut) | 2,930 / 503 | 8,657 / 265 | 9,262 / 691 |
| prompt tokens/s | 20.0 | 32.4 | 138.8 | 26.7 | 95.1 |
| generation tokens/s | 1.42 | 7.79 | 4.56 | 0.79 | 1.47 |
| time to first token | 95.4 s | 65.8 s | 21.2 s | 324.4 s | 97.5 s |
| inference | 272.7 s | 197.2 s | 131.4 s | 658.3 s | 566.3 s |
| layers on the GPU | 9 of 49 | 26 of 37 | 21 of 37 | 7 of 49 | 15 of 37 |
| peak commit rise | 11,328 MiB | 6,172 MiB | 4,858 MiB | 12,557 MiB | 7,578 MiB |

No protection was triggered, neither paging rule would have stopped a run, and memory came back both times. The r4 run's slow
prompt included a one-off cost (F32).

**Where the time goes, measured.** Generation used 7.8 cores in all three 4B runs. A larger context leaves fewer layers for the
GPU. In B01's generation the GPU was 11% busy, the CPU averaged 2.3 GHz (B09: 3.0), and other programs used about 4 of 16
logical cores (B09: 2.9). How much each contributes is not established.

**Targets** (inference under 120 s, at least 5 output tokens/s): B09 just misses both, B01 misses both by far.

**Estimates.** 1,075 answers for Phase 6 would take 1.6 days at B09's time and 7.0 days at B01's. At B01's speeds a full
1,024-token answer needs about 790 s of the 900 s limit. Eight of the eleven benchmark cases need 16,384: B01, B03, B04, B05, B07, B08, B10 and
B11. Context size, not only the model, decides whether this is practical.

## F38 — Ten acceptance cases: complete outputs, four primary passes, no full pass

Source: `data/benchmark/s8b/reviews/s8b-review-acceptance-r5.json`, runs in `r5/runs/`. Invented rules, one run each, 2026-12-27,
unchanged r5 configuration. Agent-reviewed, not human-reviewed. No sample of the corpus and no proof of regulatory accuracy.

| Result | Cases | Of |
|---|---|---:|
| Primary expectation met, as declared | A02, A04, A05, A08 | 4 of 10 |
| Full acceptance | none | 0 of 10 |
| Unsupported regulatory claim | A02, A03, A08, A10 | 4 of 10 |
| Institution scope wrong | A06, A10 | 2 of 8 |
| Temporal interpretation wrong | A01, A02, A03, A09, A10 | 5 of 10 |
| Relationship interpretation wrong | A05 | 1 of 4 |
| Citation support fails | A02, A03, A06 to A10 | 7 of 10 |
| Invented citation id | A02, A03, A06, A10 | 4 of 10 |
| Invalid segment or comparison side | A04, A05, A09, A10 | 4 of 10 |
| Refusal fields filled in without a refusal | all | 10 of 10 |
| Material omission | A03, A06 | 2 of 10 |
| Outright unnecessary refusal | none | 0 of 10 |
| Invalid structured output, or cut | none | 0 of 10 |

**The two serious ones.** A10 gives a limit for housing finance companies as "the NBFC limit", the same kind of error as the 14B's B01
(F30). The 4B avoided it in B01, A01 and A02, so the correction does not hold in a comparison. A03 says that a rule "was in
force" and gives an assumed start date as fact.

**The most frequent interpretation error is doubt, not a wrong rule.** In five cases (A01, A02, A05, A06, A09) the answer calls something not
established that the input establishes. No answer used the status `answered`, although two cases required it.

**Failures by nature.** A01 and A07 fail their primary expectation only by status or refusal fields. A03, A06, A09 and A10 fail on content
or on how evidence is assigned. A04 has only mechanical faults.

**What this says about r5.** Relationship wording generalised: neither A04 nor A05 confused consolidation and replacement. Concision did not:
every answer repeats its main limit. The ten cases stop being unseen as soon as a correction is made from them.

## F39 — At 4,096 tokens the 4B answers in about a minute

Source: `data/benchmark/s8b/r5/stage-b-revised-summary.json`. Ten runs, 26 of 37 layers on the GPU, model reloaded for each.

| | median | min | max |
|---|---:|---:|---:|
| prompt / output tokens | 1,692.5 / 429 | 1,457 / 280 | 1,986 / 592 |
| load | 6.7 s | 6.3 s | 7.3 s |
| time to first token | 10.9 s | 9.2 s | 13.1 s |
| prompt tokens/s | 156.5 | 151.9 | 159.1 |
| generation tokens/s | 10.3 | 9.6 | 11.2 |
| inference | 53.0 s | 36.5 s | 70.8 s |
| complete run | 86.6 s | 69.6 s | 104.2 s |
| peak commit rise | 4,159 MiB | 4,124 | 4,175 |

Ten cases took 978 s. No protection was triggered. Both targets of F37 are met here, on short prompts.

**Not a clean context comparison.** B09 (8,192): 4.6 tokens/s; B01 (16,384): 1.5. Prompts, outputs and machine load differ. B09 on r4 had the same
context and the same 26 layers as these runs and made 7.8 tokens/s, with other programs on 2.7 cores against about 1 here and a slower
CPU clock. So the machine's other load matters too.

**Phase 6, 1,075 answers, estimates.** At the median here: 16 hours of inference, 26 hours complete. At B09: 1.6 and 2.1 days. At B01: 7.0 and
7.6 days. Eight of eleven benchmark cases need 16,384, so the higher figures are nearer the real mix. "Complete" includes loading, unloading and the
15 s recovery check for every answer. Retrieval, reranking, scoring, failed runs and retries are not included.

**Where to look first for 16,384.** In B01 Ollama used 2.2 of 4 GB of GPU memory and left 22 of 37 layers on the CPU. About 1.8 GB stayed free, and one
layer with its cache takes roughly 135 MiB there. Find out why, then test a set number of GPU layers. A smaller cache type comes second. Not tested.

## F40 — The 8B is not better than the 4B on the ten cases, and gives the same wrong company group

Sources: `data/benchmark/s8b/reviews/s8b-review-acceptance-8b.json`, `s8b-comparison-4b-8b.json`. Same messages, schema and options, thinking
off, one run each, 2026-12-27. Agent-reviewed, not human-reviewed. The cases are invented and were no longer unseen.

| | 4B | 8B | Of |
|---|---:|---:|---:|
| Primary expectation met | 4 | 0 | 10 |
| Full acceptance | 0 | 0 | 10 |
| Cut at the output limit | 0 | **6** | 10 |
| Unsupported regulatory claim | 4 | 5 | 10 |
| Institution scope wrong | 2 | 2 | 8 |
| Temporal error | 5 | 4 | 10 |
| Relationship error | 1 | 1 | 4 |
| Wrong replacement stated | 0 | 0 | 4 |
| Citation support fails | 7 | 8 | 10 |
| Invented citation id | 4 | 7 | 10 |
| Invalid segment or side | 4 | 3 | 10 |
| Material omission | 2 | 3 | 10 |

**Six answers are repetition loops** (A01, A04, A05, A07, A09, A10). They repeat claims until 1,024 tokens. The schema sets no maximum number of claims and
decoding is greedy. The cause was not tested. The 8B's visible errors are therefore a lower limit: the fields after the claims were never written.

**The errors that matter most.** A10: both models give the HFC limit as the NBFC limit. A02: the 8B also gives the HFC rule to NBFCs, which the 4B
did not. A03: the 8B no longer says "in force", but calls the supported date unsupported and also omits that the start is assumed. A08: the 8B leaves the
unresolved threshold open, which the 4B did not.

**Judgement calls.** In A04 and A05 the visible part meets the expectation; a cut answer does not pass. A08 is close: the missing threshold stands in another
field than declared. Counted the other way, the 8B would have three primary passes, still fewer than the 4B.

**What this does not show.** That a larger model is worse, or that size explains anything: the template, the thinking marker and the field order (C84) differ too.

## F41 — The 8B runs safely at 4,096 tokens, at a third of the 4B's speed

Source: `data/benchmark/s8b/r5/stage-c-8b-summary.json`. Median (min to max) of ten runs.

| | 4B | 8B |
|---|---:|---:|
| GPU layers | 26 of 37 | 13 of 37 |
| generation tokens/s | 10.3 (9.6 to 11.2) | 3.5 (3.4 to 3.6) |
| prompt tokens/s | 156.5 | 80.1 |
| inference | 53.0 s (36.5 to 70.8) | 307.9 s (73.6 to 330.9) |
| complete run | 86.6 s | 342.9 s |
| peak commit rise | 4,159 MiB | 6,724 MiB (to 7,226) |
| peak RAM rise | 1,655 MiB | 4,222 MiB (to 4,452) |

The four 8B answers that ended by themselves took 88.5 s of inference. No protection was triggered; the estimate of 8,564 MiB commit and 5,900 MiB RAM held. The paging rule
counted at most 8 samples (A05); it stops at 10.

**Phase 6 at 4,096, 1,075 answers, estimates.** 8B: 3.8 days of inference and 4.3 complete at this median; 1.1 and 1.5 if every answer ended like the four. 4B: 0.7 and
1.1. Retrieval, reranking, scoring and retries are not included. Most real cases need 16,384, where the 8B was not measured.

**The 93.9 °C sensor** is `\_TZ.THM0`, the only thermal zone that this laptop's firmware offers. Its critical point is 401 K (128 °C) and it has no passive point. Which part it
measures is not documented. The 8B reached the same 93.9 °C once. Nothing here shows overheating.

## F42 — The scope audit of the 59 documents is finished; 71 others with scope wording were never judged

Source: `data/benchmark/s8b/audits/scope-audit-2.json`. **Read by an agent, the same one that built the extractor. No person has reviewed a verdict.**

- 59 of 59 read, and 5 more that the reading led to. Long Directions were not read from end to end, only their opening and every sentence about whom they cover.
- Of the 108 documents cited by our 55 real inputs, 64 agree with an audit. For the other 44 a pattern search finds no scope statement; nobody read them for it. No known extraction error is left.
- Sample of 25 pages without scope wording (of 76 outside the audits): no statement missed. Seven circulars name their group only inside the rule itself. That holds for one provision and is not
  used for the document.
- **Open:** 71 documents have some word of applicability in a wider search, and no verdict. Thirteen of them are among those 44, for example 9658 and 10569.
- Unclear in the source itself: 9081, 9914, 7323, 8162, and the public-deposit Directions 4270, 5063, 5804, 6574, 9828.

## F43 — The new input and prompt are shorter, but seven of eleven benchmark cases still need 16,384 tokens

Source: `data/benchmark/s8b/r6/tokens.json`, `development_inputs.json`. Counted with the 4B's tokenizer and template, whole requests. No runtime was measured.

| | r5 | r6 |
|---|---:|---:|
| B09 | 2,930 (8,192) | 2,116 (4,096) |
| B05 | 7,238 (16,384) | 6,631 (8,192) |
| B08 | 8,257 (16,384) | 7,312 (16,384) |
| B01 | 9,262 (16,384) | 8,452 (16,384) |
| ten invented cases | 1,457 to 1,986 (4,096) | 676 to 1,141 (4,096) |

The passages take most of the space. The output format is sent as a grammar and takes no prompt tokens; a runtime that printed it in the prompt would add 246 to 1,236. In that case B05
would need 16,384 again.

## F44 — The claim checker catches wrong figures and most wrong groups, not changed meanings

Source: `data/benchmark/s8b/r6/offline-verification.json`. All tables were written and labelled by the agent that built the checker.

| Test | Wrong statements accepted | Right statements rejected |
|---|---:|---:|
| known failures, after correction | 0 of 48 | 0 of 39 |
| stored model texts, first run | 11 of 109 texts | 3 of 109 texts |
| second table, first run | 5 of 16 (1 without a condition) | 0 of 20 |
| **third table, only run** | **8 of 18 (5 without a condition)** | **1 of 14** |
| evidence sentences quoted word for word | – | 1 of 238 (3 at first) |
| the same with one figure changed | 0 of 69 | – |

**What gets through.** A right figure for the wrong thing ("7.25 per cent of deposits" for "of outstanding loans"; "each year" for "each quarter"), a new exception, a group named without our words
("lenders in general"). So "consistent" must never be read as "supported".

**The other cost.** 191 of the 238 quoted sentences are shown only with a condition, mostly because the old circular does not say whom it covers or covers a group in part. That is
true, but a reader may stop noticing conditions that are always there.

## F45 — The 13 cited documents add no scope error, but two other defects

Source: `data/benchmark/s8b/r6-infra/scope-review-13.json`. **Read whole by an agent, the same one that built the extractor. No person has reviewed it.**

- None of the 13 says whom the whole circular covers. The frozen reader's "no statement" is right for all 13. Whom they concern stands in the address line (all 13) or inside single provisions.
- Four are for banks only (5504, 7222, 10569, 11624), although NBFCs stand in their titles.
- Three (6914, 7486, 9658) hold notifications with nearly the same words for different groups of company. The group stands in a heading that the cited passage does not have.
- Material and outside scope: a draft used as a rule (C91), and a rule that ended by its own words (C92).
- No benchmark case is blocked. The development inputs DEV-13 and DEV-14 are.
- **Open:** 58 other documents with some word of applicability have no verdict; none of them is cited by our inputs.

## F46 — The frozen scope reader misreads several ordinary sentences

Found while testing the case loader with invented sentences. The reader was not changed.

| Sentence | Read as |
|---|---|
| "These Directions shall apply to NBFCs and shall not apply to HFCs." | HFCs covered in part |
| "... shall apply to NBFCs. They shall not apply to Core Investment Companies." | the exclusion is lost |
| "This circular applies to all HFCs." | no statement |

For the new cases the loader uses what the author declares, tied to the words of the statement, so these errors do not reach them. **It also means that those cases do not test the scope reader.**
On the real documents both audits and the 13 reviews found no such error left.

## F47 — The eight independent cases are sound, and four of them meet a limit of the frozen status rule

The validating agent worked out its own answers before opening the expected ones. No material disagreement in N01 to N08: three fully answerable, four partly, one not.
This is an agent's reading, not human validation. All eight load, nothing of the evidence is lost, and nothing of the expectations reaches the model's input.

| Case | Accepted status | Status of a right answer, written by hand |
|---|---|---|
| N01 | answered | partly answered, whatever the model writes |
| N02 | partly answered | answered, unless the model lists the open start date as not answered |
| N04 | partly answered | partly answered, but answered if the model leaves out both gaps |
| N07 | not answered | partly answered; not answered only if the printed deadline is left out or written as a limit |

For the other four the status fits. So a failed status in these cases can be the program's doing and not the model's (C93). Records: `data/benchmark/s8b/acceptance-readiness/`.

## F48 — B09 on r6: the first real run of the frozen runner works, and the good answer is the program's

Source: `data/benchmark/s8b/r6-infra/runs/4B-R6-B09_*`, `assessments/4B-R6-B09.json`, `pilot-b09/`. One run, 28 December 2026, no retry. Assessed by an agent, not by a person.
B09 is a known regression case that shaped r6, so this is no evidence of general quality.

- **Runner.** Completed. All nine records exist and agree; the stage records come out the same when made again from the saved response. No protection was triggered, memory came back.
- **Final answer: correct.** No replacement is stated or denied, the five consolidations and the withdrawal of 28 November 2025 are named, the uncertain link is not used. This is the
  first B09 answer that meets the declared expectation without an invented identifier or a missing withdrawal.
- **Raw output: thin.** No claim at all. Two "not answered" lines: the question itself, and a vague sentence about "another circular" that names neither the circular nor the five established
  relationships. Nothing in it is wrong; both facts that the records hold are left out.
- **So the content is not the model's.** An empty output gives the same final answer without that one sentence. B09 on r6 tests the records and the program, hardly the model.
- **Not exercised:** claims, citations, conflicts, conditions and rejections of a real output. Five hand-written wrong claims on this evidence were all withheld, which is no proof for others.
- **Small faults of the answer construction, not fixed:** the uncertain link is mentioned twice; the refusal code is `ambiguous_relationship` although the main reason is that no record states a
  replacement; the readable text shows no source for the facts from the records.

| B09 | 14B r2 | 4B r4 | 4B r5 | 4B r6 |
|---|---:|---:|---:|---:|
| context | 4,096 | 4,096 | 8,192 | 4,096 |
| prompt / output tokens | 1,871 / 251 | 2,130 / 1,024 (cut) | 2,930 / 503 | 2,116 / 78 |
| load | 82.3 s | 75.3 s | 11.7 s | 9.2 s |
| time to first token | 95.4 s | 65.8 s | 21.2 s | 14.0 s |
| prompt / generation tokens/s | 20.0 / 1.4 | 32.4 / 7.8 | 138.8 / 4.6 | 151.0 / 11.1 |
| inference | 272.7 s | 197.2 s | 131.4 s | 21.0 s |
| layers on the GPU | 9 of 49 | 26 of 37 | 21 of 37 | 26 of 37 |
| peak commit rise | 11,328 MiB | 6,171 MiB | 4,858 MiB | 4,645 MiB |

Prompt, format, layout and context all changed, and the output is 6 to 13 times shorter than the earlier 4B ones. No single change is shown to be the cause, and nothing here predicts B01 at 16,384.

## F49 — Eight independent cases on frozen r6: three pass in full, and our own length limit does much of the damage

Source: `data/benchmark/s8b/r6-infra/approval-b/` (`review-packet.md`, `assessment.json`), `r6-infra/runs/`, `r6-infra/assessments/`. One run each, 28 December 2026, no retry.
Assessed by the agent that built r6; no person has checked it. The cases test generation and answer construction from prepared evidence, not scope extraction, retrieval or the whole system.

| | Raw output | Final answer |
|---|---|---|
| content correct / partly / incorrect, of 8 | 2 / 4 / 2 | 3 / 3 / 2 |
| required points met / partly / not met, of 28 | 19 / 3 / 6 | 18 / 3 / 7 |

- **Full acceptance and primary expectation: 3 of 8** (N04, N06, N08). Status accepted: 6 of 8, in N02 and N05 for the wrong reason.
- **N05 states a duty that no source holds,** with a real citation, and the checker let it through (C95).
- **6 of the 8 withheld texts were cut by the length limit of the output format** (C94). N03 lost its main figure, N01 its ordinary deadline. One wrong text was withheld for its content.
- 28 generated texts: 14 correct shown, 3 correct withheld, 6 incorrect shown, 2 incorrect withheld, 3 unresolved withheld. 4 of 6 "not answered" lines are false, and all were shown (C96).
- 13 of 16 citations support their claim in full, 2 in part, 1 not at all. No invented id, because the format allows none.
- The program added 6 correct statements and 11 false or misleading ones. The final answer became better in N02 and N06, by added information.
- C93: seen in N05 and N07, not in N04, hidden in N01 and N02.

## F50 — B01 on r6 avoids the wrong institution and gives nothing useful; speed at both context sizes

Source: `approval-b/performance.json`. B01 is a known regression case.

**B01.** No claim, status not answered. The known error (₹20 crore for all NBFCs) does not occur, but the supported figure for housing finance companies is not shown either.
The 4B on r5 did show it. The expectation is not met.

| | N01 to N08, 4,096, median (range) | B01, 16,384, r6 | B01, r5 |
|---|---|---:|---:|
| tokens in / out | 1,041 / 187 | 8,452 / 105 | 9,262 / 691 |
| first token | 6.6 s (5.8 to 8.7) | 84.4 s | 97.5 s |
| tokens/s in / out | 158.9 / 13.0 | 100.2 / 2.31 | 95.1 / 1.47 |
| inference | 20.7 s (14.2 to 32.2) | 129.8 s | 566.3 s |
| complete | 53.7 s (46.9 to 65.1) | 163.9 s | 608.2 s |
| peak commit rise | 4,174 MiB (4,122 to 4,222) | 6,024 MiB | 7,578 MiB |

No protection was triggered. Prompt, format, evidence and lengths differ between revisions, so no single cause is shown.

## F51 — r7 offline: fewer wrong statements get through, but not none

Source: `data/benchmark/s8b/r7/` (`review-packet.md`, `offline-verification.json`, `replay/`). No model ran. The agent that wrote r7 also wrote and labelled the tables; no person has checked them.

Wrong statements shown without any condition, on wording that r7 had not seen when it was first run:

| Table | Wrong statements | r6 | r7, first run |
|---|---:|---:|---:|
| unseen 1 | 13 | 8 | 2 |
| unseen 2 | 12 | 9 | 3 |

No right statement was withheld by r7 in either table. Seven failed rows were then used to improve the rules, so later numbers for these tables are no evidence.
A wrong claim made of the right words still passes. This is a limit of comparing words.

**Replay of the saved r6 responses, N01 to N08.** An offline construction experiment, not an r7 result:

- The false duty of N05 is no longer shown, and the defect of N07 is reported.
- Required points met: 23 of 28 (r6: 18). Four more can only be read in a quoted clause. The rise comes from what the program adds from the evidence, not from better generation.
- Accepted status: 6 of 8, as before. N01 and N03 lost their claims to the r6 format.
- With right answers written by hand all eight get an accepted status. N05 does so only because that answer names the open part itself.

## F52 — How long a claim can be

21,546 sentences of the corpus: median 164 characters, 95% within 574, 99% within 1,001. The old limit of 240 characters cuts 31% of them, the new one of 1,000 cuts 1%.
One text of 900 to 1,000 characters takes about 214 of the 1,024 output tokens; eight long but usual sentences need about 1,065, just over the allowance.
The r7 prompts are 48 to 73 tokens longer than those of r6, and no context size grows. Source: `r7/limits-measurement.json`, `r7/tokens.json`.

## F53 — r7.1: one of ten regression runs, stopped by the paging rule

Source: `data/benchmark/s8b/r7.1/` (`review-packet.md`, `assessments/`, `performance.json`). Assessed by the development agent; no person has checked it.

- B09 ran once. The paging watchdog then ended the series. **N01 to N08 and B01 have no r7.1 result**, and no rate for r7.1 exists.
- B09: the final answer is correct and has seven right visible sources. The program wrote all of it. The model gave five right claims and one wrong one, and none is shown (C102).
- Compared with r6, the model now writes claims for this case (six, before none). Compared with the offline replay, the final answer has one more line, on what was left out.
- Speed: 36.8 tokens/s in and 5.3 out, against 151 and 11.1 on r6. Another program was using the GPU (C103), so this says nothing about r7.1.
- The paging rule counts the whole machine, and counts readings without regard to the length of an answer. The rule that is only recorded would not have stopped the run.

## F54 — The r7.1 regression: more complete rules, no wrong claim, and half of it is the program's work

Source: `data/benchmark/s8b/r7.1/` (`regression-packet.md`, `regression-assessment.json`, `regression-performance.json`). One run per case. Known cases, assessed by the development agent; no person has checked it.

| N01 to N08 | r6 | r7.1 |
|---|---:|---:|
| Full acceptance | 3 of 8 | 4 of 8 |
| Primary expectation | 3 of 8 | 6 of 8 |
| Status accepted | 6 of 8 | 5 of 8 |
| Required points met, final answer | 18 of 28 | 26 of 28 |
| Wrong claims shown | 1 | 0 |

- Of the 26 points, 12 come from claims of the model and 14 from the program. One more stands only in a quoted clause and is not counted.
- The model wrote no wrong claim in N01 to N08, so the claim check was not tested. The false duty of N05 did not come back, but nothing stopped it.
- N08 is worse than on r6: a supplied rule was left out. B01 still gives no claim. N01 and N03 miss full acceptance through C104.
- C102 affects only B09. The one text withheld by a content check among the claims is N07.
- Speed is that of r6: 156 tokens/s in and 12.7 out at 4,096, 104 and 2.4 at 16,384. B09 is left out of this.

## F55 — r7.2: three narrow corrections, tested on saved responses only

Source: `data/benchmark/s8b/r7.2/` (`review-packet.md`, `replay/summary.json`). An offline construction experiment. No model ran, and no r7.2 output exists.

- B09: five right claims are now recognised as told from the records. The wrong one is withheld because its record does not identify the circular, no longer because of its year.
- N01 and N03: the false open part is gone and the status becomes "answered", the accepted one. N05 keeps its real gap.
- In the replay the status is accepted for 7 of 8 synthetic cases (r7.1: 5), and 6 of 8 would pass in full (4). **This is no result of r7.2:** the responses are the old ones and the cases are known.
- No shown claim, record, gap or quoted passage changed in any of the ten. N08 and B01 are as they were.
- A line that may be answered is now told as uncertain. On 34 new lines, written by the author of the code, 4 of the first 18 were wrong and 0 of the last 16.

## F56 — r7.3: compound written numbers, tested offline only

Source: `data/benchmark/s8b/r7.3/` (`review-packet.md`, `side-effects.json`, `number-probe-first-run.txt`, `replay/summary.json`). No model ran, and no r7.3 output exists.

- The ten saved r7.1 responses and the ten r6 ones give exactly the same answers as under r7.2. **The replay cannot show that the correction works:** none of these responses has a compound that was misread.
- 27 new pairs of source and claim, by the author of the code, first run: wrong claims accepted 13 under r7.2 and 2 under r7.3; right claims rejected 5 and 0. After one more correction 1 and 0.
- In the parsed circulars, r7.2 took other figures from 191 of 9,479 chunks (2.0%) than r7.3 does. 105 chunks hold an expression that r7.3 does not read ("one-third", "one and one-half times", "1 million").
- None of the 262 rows of the claim tables changes.

## F57 — Four independent cases on frozen r7.3: none passes in full, and no wrong statement is shown

Source: `data/benchmark/s8b/r7.3/acceptance/` (`review-packet.md`, `assessment.json`, `performance.json`). One run each, 29 December 2026. Assessed by the implementation agent; no person has checked it. Prepared evidence only, so nothing about retrieval or end-to-end accuracy. Not to be combined with other results.

- Full 0 of 4, primary 0 of 4, status accepted 2 of 4 (P01, P04). P01 is a close call: read mildly, it passes in full.
- Required points: 8 of 18 met in the final answers (5 by the model, 3 by the program), 5 partly, 2 only in a quotation, 3 not. Raw output: 7 met.
- **The commonest fault is a left-out condition: 4 of 8 claims. The check noticed none.**
- P03 version 2: the model wrote quarters where single months were asked, all four claims were withheld, and the fallback did not quote the clauses with the amounts (C112). The quarters are those of the original P03; the request that was sent does not contain them, and the original was never sent to a model.
- P04: a false replacement in the raw output, stopped by the check. One wrong claim is no test of the check.
- P02: every part asked is answered, two details are missing, and it is called partial for two separate reasons (C110, C113).
- The original P03 could not be loaded (C109). That stays a finding of its own.
- Speed: 10.0 to 13.6 output tokens per second at a context of 4,096; a whole run 52 to 83 s.

## F58 — Two drafts and seven lapsed texts were offered as rules

Source: `data/index/v2/transition.json`, `data/graph/regulatory_status.jsonl`, `data/parsed/temporary_validity.jsonl`, `data/notes/temporal_status_review.json`. Offline; read by an agent, checked by no person.

- **Drafts.** All 294 pages were checked for a heading that calls the page a draft: 3 do (1149, 1330, 3543). 1330 was already kept out, because its page has no date. 28 documents hold the word "draft"; the other 25 tell of an earlier draft or mean something else, so the word alone proves nothing.
- **Temporary measures.** 10 rows in 9 documents. A narrow scan chose 14 documents and a wide one 115. 41 were looked at, 76 were not. **This is no count of temporary rules in the corpus.**
- **Effect.** Units: 9,482 before and after, 196 with a changed window or reason (171 of them 1330, reason only). Search entries: 5,013 to 4,995. Eligible entries on 1 January 2023: 3,776 to 3,751. On the snapshot of 12 September 2026: 1,001, unchanged.
- **A stated period is not enough.** 11422 says six months, and RBI extended it twice, by 13 months in all. Only a look for extensions gives the right end.
- **Still wrong until two texts are embedded:** the lapsed parts of 11442 (from 1 April 2019) and 11949 (from 1 April 2023) stay eligible with a flag.

## F59 — No scope verdict was shown to be wrong; 58 documents still have none

Source: `data/parsed/scope_notes.jsonl` (13 rows).

- Six circulars are addressed to banks and speak about NBFCs (5504, 7222, 10569, 11396, 11442, 11624). "Not established" is right for them: an address line does not state applicability. They now carry a note, not a verdict.
- 6914, 7486 and 9658 print amendments of several Directions on one page. The note says which Directions each passage amends.
- 9081 and 9914 are ambiguous in the source. 7323, 8162, 4270, 5063, 5804, 6574 and 9828 stay unclear.
- 58 documents with applicability wording have no verdict. They were not reviewed.

## F60 — With two more vectors, no registered temporary provision is offered after its last day

Source: `data/index/v3/transition.json`, `data/index/v3/embedding-run/record.json`, `tests/test_validity_pipeline_v3.py`. Offline, after one approved run of the encoder on exactly two texts.

- Search entries: 5,013, then 4,995, then **4,997**. The two new ones are the shortened texts of 11442 (from 1 April 2019) and 11949 (from 1 April 2023). They take over on the day after the last day of the whole text, so the number of eligible entries on each listed date is that of revision 2. No other entry changed in text, dates or hash.
- On 28 dates and in 4 configurations the store admits exactly the entries that the rules call eligible.
- **This holds for the ten registered rows only.** 76 documents with temporary wordings are not read: 179 wordings in 132 passages, 7 of them live Directions (`temporal_review_inventory.json`).

## F61 — The fallback now covers both parts of the question it failed on, and still answers nothing

Source: `tests/test_evidence_extract2.py`, `tests/test_answer_build6.py`. Saved responses and invented cases, no model.

- P03 version 2, saved output: 4 of 4 rule passages quoted, against 2 with r7.3. The status is unchanged. P03 showed the fault, so this is a regression test and no new evidence for quality.
- Over 14 saved responses and 15 invented cases with 3 outputs each, claims, gaps, limits and status are those of r7.3, and no quotation is lost.
- **A quoted passage is found by shared words.** That a part of the question is "quoted" does not say that it is answered.

## F62 — Invented questions through the whole component found two faults that no test had

Source: runs of 29 December 2026 with generated questions, real entries, the real store and stand-ins for encoder, reranker and generator. The scripts were not kept in the repository.

- First 90 and then 440 questions: one fault each, C116 and C117. Both were already in the frozen code, and both stopped a question that can be answered. Neither gave a wrong answer: the component reported a technical failure.
- After both corrections 880 questions ran without such a failure.
- The questions are made of words from the circulars, and nobody judged the answers. This finds crashes and broken rules, not wrong content.

## F63 — Index revision 4: three more ends enforced, one wrong end removed

Source: `data/index/v4/transition.json`, `data/index/v4/embedding-run/record.json`, `tests/test_index_v4.py`. One approved run of the encoder on exactly three texts, then offline.

- Search entries: 4,997, then **4,998**. One new shortened text for 417. For 12952 and 12977 the shortened text takes the place of the whole one, because our copy of these pages starts after the end of the permission in it.
- 1,001 entries are eligible at the snapshot, as before. From 1 October 2009 to 27 November 2025 one more entry is eligible on every listed date: 4845, whose end is not established.
- Of the 35 register rows, 11 enforce an end, 22 keep the passage with a condition, and 2 are recorded only.

## F64 — The pipeline keeps its rules on 630 invented questions, with stand-ins for all three models

Source: `src/pipeline.py`, `tests/test_pipeline.py`; two runs of 29 December 2026 (300 and 330 questions, seeds 1 and 2, six configurations). The question script was not kept in the repository.

- No technical failure, and no trace that contradicts itself.
- The questions are made of words from the circulars, and nobody judged the answers. This finds crashes and broken rules, not wrong content.
- **Nothing here says how well the real models find, rank or answer.** The strict result of the generation architecture stays 0 of 4.

## F65 — The one heat reading of this computer follows the processor, not the graphics card

Source: 47 usable monitor files of S8-B; Windows counters read once on 29 December 2026.

- There is one thermal zone, `\_TZ.THM0`. In P01 and P02 it reached 93 °C while the graphics card stayed at 65 and 72 °C.
- Highest reading of all runs: 94 °C, twice. 21 of 47 files hold a reading of 90 °C or more. With only the offline tests running it read 86 °C.
- That it is the processor's own sensor is likely and not proven. No limit is derived from this (`data/notes/s9/thermal-plan.md`).

## F66 — The hot sensor is the one that Lenovo's firmware calls the CPU sensor

Source: firmware tables of this computer, read only on 29 December 2026; 47 saved monitor files of S8-B. Details and makers' documents: `data/notes/s9.1/thermal-report.md`. This replaces the "likely" of F65 by a source.

- The Windows zone `\_TZ.THM0` and the firmware's object "Sensor 0 CPU" read the same register of the embedded controller. Whether the sensor lies inside the processor is not documented.
- If the sensor does not answer, the firmware reports 48 °C. A guard that only looks for high values would take that for a cool computer. A real 48 occurs too, at rest.
- Intel allows 100 °C, with a sensor error of up to 5. The highest saved reading is 94 °C. No maker says how long 90 °C is acceptable, so the rules with a time are chosen by the project.
- **The offline tests heat the computer as much as the models do:** up to 93 °C, 150 s at 90 °C or more, 570 s at 85 °C or more. At rest the median is 58 °C. They went beyond my first limits (90 °C for 30 s, 85 °C for 120 s) 17 times in 50 minutes, so the proposal is 180 s and 600 s. Nothing measured so far reaches it, with a small margin.
- **The reranker's heat was never measured.** It works on eight threads for 27 to 130 seconds for each question.

## F67 — 4845 was never told as an applicable rule, but its evidence was marked as one

Source: `tests/test_4845.py`, 11 days and 6 invented statements, offline.

- Search: found on every day after 2009. Answers: no statement from 4845 came out without its condition, on any day. The three deadlines stay apart, each with who states it.
- The trace said `supports_applicable_rule: true` for its card even for 2012. That field means "passed the filter by date". An evaluation could read it as "was in force" (C122).

## F68 — The live texts do not hold the general rule on outsourcing by NBFCs

Source: `data/parsed/live_chunks.jsonl`. 12957 refers to the Directions on managing risks in outsourcing (paragraph 6 (6)) and on third-party dependencies (paragraph 62 (2)). Neither is in the corpus. A question on outsourcing in general can only be answered in part. Smoke question S3 is such a question, which was found while its expected answer was written down.

## F69 — Under the approved limits a question with the real reranker will probably be stopped

Source: `tests/test_pipeline2.py` on 30 December 2026, `data/runtime/THERMAL_STOP.json`, F65, F66. No model ran.

- Reading the index brought the processor's sensor to 93 °C in two measured cases, once with the numerical libraries held to two threads. After it, the sensor fell to 61 °C within 6 seconds.
- The limit is 90 °C at once. The reranker uses eight threads for 27 to 130 seconds, and its heat was never measured. Earlier runs of the language model reached 90 °C or more in 21 of 47 files.
- So S1, which loads no model, can finish. S2, S3 and S4 will probably be stopped in the encoder or the reranker. **That would be a finding about this computer and these limits, and no reason to change the limits.**

## F70 — The role of unsettled evidence is now the same in every place that uses it

Source: `tests/test_evidence_roles.py` (72 checks), `tests/test_pipeline2.py`, `tests/test_smoke2.py`; offline, with stand-ins for the models.

- 4845 is still found on every tested day after 2009. Up to 31 March 2009 it is rule text, afterwards it is not. The three deadlines stay apart, and the document has no single end.
- All 22 qualified rows were checked, not only 4845. Four questions that touch none of them give the same request and answer to the letter.
- **This says nothing about how the model uses the new role.** No model has seen it.

## F71 — S1 needs no index, but the pipeline does not know that yet

Source: `src/pipeline.py`, `src/pipeline3.py`, `src/generate/benchmark_smoke2.py`; `tests/test_recovery.py` with an invented question of the same form. S1 itself was not run.

- To refuse an unread date range, the parser, the circular names and references in `documents.jsonl` and `live_documents.jsonl`, and the settings are enough. The days of the index are never asked for.
- `Pipeline.load` reads everything first: entries, units, vectors, store, lookup of excluded texts, graph, registers and scope. That is what heats the processor to 93 °C (F69).
- A waiting thermal stop ends every question at the door, also one that needs no model.

**F70 is corrected in one point (C132):** 4845 keeps its support, with a condition, until 31 March 2010.

## F72 — A question that the parser sends back needs no index, and now loads none

Source: `src/pipeline4.py`; `tests/test_pipeline4.py`, with traps on every way to a resource and a list of all files that the process opened. No index, no model.

- Three invented questions (an unread range, no date, empty) were answered while the genuine thermal stop was waiting. No file of the index or the graph was opened.
- 44 development phrasings and the 9 configurations that can run: only the status of the parser decides the way. Every question that it can read was blocked.
- **A question about a time that the texts do not cover, or about the future, is readable for the parser.** Only the index can say what is held, so it is blocked during a stop and not answered.

## F73 — The three deadlines of 4845 stay apart in the text for the model

Source: `tests/test_deadlines.py`: 4845 and paragraphs 25 and 26 of 5073, on the last day of each action, the day after it, and 15 February 2010. The form is that of a saved request; the outputs are invented.

- In February 2010 the note says: issue over, fresh purchases over, recovery still open. A statement on purchases is never a plain point; its condition says that the day for purchases had passed.
- From 1 April 2010 all three are over and the passage is background only. The circular has no last day.
- Paragraph 25 of 5073 does not speak of purchases, so for such a question it is not quoted at all.

## F74 — The research code names no operating system; the safety layer around the models does

Source: imports and Windows calls of the modules reached from `src/pipeline4.py` and the runtime parts, read on 30 December 2026; public release lists. Nothing was run on Linux. Plan: `data/notes/phase5_migration_plan.md`.

- Windows only: temperature sensors, identity of the computer, memory, paging, power, process list, and the scripts around the smoke test.
- **The embedding cache cannot tell two machines apart.** It compares library versions. The same versions on another machine are accepted without a comparison of vectors, so a parity check has to be a condition of the runner.
- 170 of 176 source files have Windows line ends, and the frozen hashes are of these bytes. A copy through Git could change them.
- The same package versions, the CPU build of PyTorch and Ollama 0.40.26 exist for Linux.
- The generator needs 3.3 GiB of buffers at 4,096 tokens and 5.0 at 16,384 (Ollama's log), about 7.5 at 32,768 (estimate). A card with 24 GB is not needed for it.
- Rows 2 to 5 of the ablation end at the evidence, and the baseline writes no answer. The staleness rate is measured on answers. Open for the review.

## F75 — At the snapshot the replacement graph cannot change anything, so row 3 equals row 2

Source: windows of all 4,998 entries in `data/index/v4/search_entries.jsonl`, counted on 30 December 2026 without index or model. Design: `data/notes/phase5_evaluation_design.md`.

- On 12 September 2026 the same 1,001 entries pass the filter under all four settings of eligibility. All belong to the 13 live Directions: every withdrawn document had ended by then.
- Rows 2 to 4 of the ablation search every question on that day (plan D2). So rows 2 and 3 get the same candidates, passages and request. **A zero there says nothing about the graph.**
- On past days stated replacements remove 78 entries at most (1 June 2025), 56 in 2021 and 2023, none in 2010 or 2005. Dates that are only assumed remove up to 175 more.
- The effect of the graph first appears in row 5, together with reading the question's date. Showing it alone needs a run that reads the date with the graph off. Proposed, not approved.
- Row 2 can only answer from live text. Its low staleness on current questions and its misses on historical ones both follow from the design.

## F76 — The records hold six headline rows; row 1b needs 2,534 new vectors; the work is 1,935 answers at most

Source: `CLAUDE.md` §11, plan D1 and D2, `pipeline.yaml`, R10; counts by text hash against the three vector caches; the tokenizer alone for the lengths.

- The first table has five rows. D1 added row 6 (the checked answer) and the diagnostic 1b. "1,075 answers" comes from five.
- Only row 6 gives answers as built. If rows 2 to 5 got the full answer contract, rows 5 and 6 would be the same. So rows 1 to 5 need a plain contract in common.
- Row 1b, all 9,479 chunks: 6,782 different texts, 4,248 with a vector, 2,534 without (734,064 tokens, longest 1,471). At the measured speed 30 to 45 minutes (estimate).
- 11 configurations × 215 questions = 2,365 runs. Identical work done once: at most 1,505 searches, 1,075 rerankings, 1,935 answers; headline 645, 430 and 1,075.
- Real question ids name the category (`TRAP`, `UNA`). They must not go to the machine that runs the system.
