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
   kept. Of 646 relationships, **307 (47.5%) are flagged
   `absent_from_official_list`**. None are discarded.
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

8,046 chunks. Excluding short documents, genuine boundary-detection failures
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

3. **Structural growth.** 12981 gained 52 clauses in a single revision.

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
