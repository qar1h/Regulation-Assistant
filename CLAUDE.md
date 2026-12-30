# CLAUDE.md

Context file for this project. Read this first before doing anything.

---

## 1. What this project is

A question-answering system over RBI (Reserve Bank of India) regulations that
understands **time**.

Regulations change. A rule from 2022 gets replaced in 2025. A normal search
system doesn't know this — it finds the 2022 document because it looks similar
to the question, and confidently gives an answer that stopped being true three
years ago.

This system knows every rule has a lifespan. It can answer:

1. **"What's the rule right now?"** — returns only the version currently in force
2. **"What was the rule in March 2021?"** — returns the version valid on that date
3. **"What changed?"** — shows old version, new version, and when it switched

---

## 2. Why this project exists

It's a portfolio project. The goal is a resume entry backed by real numbers.

The headline metric is **staleness rate** — how often the system gives an
outdated rule as if it were current. Target: bring it from ~40% (naive) down to
under 5%.

Most RAG portfolio projects report retrieval accuracy. Almost none report
staleness. That's the differentiator.

---

## 3. Domain background (important — read this)

### Why RBI and not GST/CBIC

- RBI publishes circulars as **plain HTML web pages**, not PDFs. No OCR needed.
- OCR mangles digits and dates. This project runs entirely on notice numbers,
  dates, and thresholds — the exact things OCR gets wrong. Avoiding it is not
  convenience, it protects the core signal.
- RBI states supersession explicitly in the text ("in supersession of...").
- RBI publishes an **official withdrawal list**, which gives us ground truth.

### The November 2025 consolidation

On 28 November 2025, RBI issued circular `RBI/2025-26/100`
(`DOR.RRC.REC.302/33-01-010/2025-26`). It:

- Consolidated instructions into **244 Master Directions**
- **Withdrew and repealed 9,445 circulars** listed in an Annex
- Of those, roughly 3,809 were absorbed into Master Directions; the rest were
  repealed as obsolete

A second round happened in July 2026: the Department of Supervision replaced
628 circulars with 64 consolidated Master Directions.

### CRITICAL: RBI search only indexes live documents

**Repealed circulars are removed from RBI's search index.** They still exist at
their direct URLs, but no search will find them.

This means: **search cannot build the historical corpus.** Search gives you
today's documents only. Old documents must be reached via the withdrawal list
and direct URLs.

This was discovered the hard way. Don't rediscover it.

### CRITICAL: the mutable / immutable split

Master Directions are **edited in place**. When a rule inside one changes, RBI
edits the existing page and adds "updated as on <date>".

> **RETRACTED:** this section used to add *"The old version is gone from the
> website."* That was false, and it was the entire justification for the
> circulars-only design. RBI publishes a version archive at
> `NotificationPreVersion.aspx?id=<N>&Histid=<H>`, one dated entry per
> revision. See `findings.md` F6 and `corrections.md` C12.
>
> The archive is **live-documents-only**. Once a document is withdrawn the
> history goes with it: `NotificationPreVersion.aspx?id=12030` returns
> *"No Master Directions - Privious Version Found."* (RBI's typo). So the claim
> is true for withdrawn documents and false for live ones — which is the
> opposite of convenient, because the withdrawn corpus is the historical one.

Circulars are **immutable**. Once issued, the text never changes. They stay up
permanently with their original date.

Both are served from the same `NotificationUser.aspx?Id=` endpoint and look
identical structurally, so this is a property to be **detected per document**,
not assumed from where the document came from.

```
mutable   = has "Updated as on" / "as amended upto" stamps
            OR has a Previous Versions link (NotificationPreVersion.aspx)
immutable = everything else
```

**Both tests are evidence that the text has actually been revised.** There is
no title test: `titled "Master Direction"/"Master Circular"` was a stand-in for
evidence we did not have, and it was wrong in both directions — the Nov-2025
consolidation renamed Master Directions to `Reserve Bank of India (X)
Directions, YYYY`, so it matched **0 of 13** live ones, while it also marked
never-revised Master Circulars mutable when their pages genuinely do carry
their issue-date text.

A document that has never been revised really does have its issue-date text on
the page. Classifying it immutable is *more correct*, not merely different.

Measured on the 281-document withdrawn corpus: **62 mutable, 219 immutable**
(was 123/158 under the title rule; 61 documents reclassified
mutable → immutable). On the 13 live Directions the two evidence tests agree
exactly: 10 of 13 have both update stamps and a Previous Versions link, and the
3 without either have never been revised.

Every document record carries:

| field | meaning |
|---|---|
| `mutable` | bool, per the rule above |
| `text_as_of` | **fetch date** if mutable, **issue_date** if immutable |
| `update_history` | every update stamp, newest first (doc 12030 has 20) |

**Retrieval rule — a mutable document is eligible only when
`as_of_date >= text_as_of`.** Asking about 2019 must drop Master Directions
from the candidate set entirely: we hold today's text, not their 2019 text, and
must not pretend otherwise. This is the difference between an honest refusal
and a confidently stale answer, which is the whole point of the project.

Don't drop mutable documents from the corpus — give them a different job. They
are the current-state endpoint and the source of replacement mappings, and
`update_history` is valuable on its own: it gives amendment **dates** for free,
which answers "when did this change?" even where we cannot say *what* changed.

Build point-in-time answers on the immutable side.

### Worked example — the digital lending chain

| Date | Document | Status |
|---|---|---|
| Sept 2022 | Guidelines on Digital Lending (Id=12382) | Repealed, page carries a repeal banner |
| June 2023 | Guidelines on Default Loss Guarantee | Repealed |
| May 2025 | RBI (Digital Lending) Directions, 2025 (Id=12848, `DOR.STR.REC.19/21.07.001/2025-26`) | Repealed Nov 2025 |
| Nov 2025 | Consolidated Master Directions | Current |

Three levels of chain in one small topic. This is the pilot.

**Extra difficulty worth exploiting:** the May 2025 Directions had *three
different effective dates* — most provisions from 8 May 2025, multi-lender
arrangement rules from 1 November 2025, and DLA reporting from 15 June 2025.
One document, three start dates depending on which paragraph you read. This is
the clause-level temporal problem, spelled out explicitly. It's the best test
case in the corpus.

---

## 4. Corpus scope

**Pilot (do this first, end to end): era-stratified, not topic-filtered.**
`data/lists/pilot_40.csv` — 40 documents.

The digital-lending pilot is retired. Era variation, not topic, is what breaks
the parser: the page template changed twice between 1998 and 2025 (see §15), and
a topic filter selects documents from a single era, so it never exercises the
thing most likely to fail. Composition:

| n | role |
|---:|---|
| 3 | digital lending chain (12848, 12382, 12514) — the worked example |
| 6 × 5 | one per era band: 1998-2003, 2004-2007, 2008-2011, 2012-2015, 2016-2025 |
| 3 | mutable Master Directions carrying update stamps |
| 2 | PDF shells — the parser must **reject** these |
| 2 | no-watermark documents — official list and page disagree |

**The parser must pass on all 40 before it touches the 281.**

**Expansion (only after the pilot works):** the full 281, then NBFC rules —
scale-based regulation, credit facilities, housing finance companies. Target
300–500 circulars, 2015–present.

**Do not** try to ingest all 9,445 withdrawn circulars. Most are noise —
sanctions-list updates, reporting format changes, Hindi-language policy
circulars. Filter for circulars that set a **number, threshold, percentage, or
deadline**. Those are what change over time in a way you can ask about.

---

## 5. Key URLs

| Purpose | URL |
|---|---|
| Withdrawal list (all 3 tables) | `rbi.org.in/Scripts/NotificationUserWithdrawnCircular.aspx` |
| Withdrawal circular RBI/2025-26/100 | `rbi.org.in/Scripts/BS_CircularIndexDisplay.aspx?Id=13170` |
| Individual circular | `rbi.org.in/Scripts/NotificationUser.aspx?Id=<N>&Mode=0` |
| Notifications list | `rbi.org.in/Scripts/NotificationUser.aspx` |
| Circular index | `rbi.org.in/Scripts/BS_CircularIndexDisplay.aspx` |
| Advanced search | `rbi.org.in/scripts/SearchResults.aspx` |
| Newer site (Master Directions section) | `website.rbi.org.in/web/rbi/notifications` |

`Id` is a plain integer. Don't brute-force it — collect real IDs from index
pages and the withdrawal list.

### CRITICAL: the Id spaces of different endpoints are NOT shared

**Always fetch the URL the list gives you. Never rebuild it from the Id.**

`bs_viewcontent.aspx?Id=455` and `NotificationUser.aspx?Id=455` are **different
documents**. `fetch.py` originally constructed every URL as
`NotificationUser.aspx?Id=<n>`, which silently fetched the wrong circular for
the 4 rows whose canonical URL is `bs_viewcontent.aspx` — with no error
anywhere, and a plausible-looking body, date and reference on every one.

It was caught only because the extracted **title** disagreed with the list
title; the body and date both looked healthy. See `corrections.md` C6.

Use `src/collect/refetch_by_url.py` for any row whose URL is not
`NotificationUser.aspx`.

**Scraping etiquette:** 1.5 second delay between requests. Cache everything on
first fetch. Never re-download during development.

---

## 6. The four things being collected

| # | What | Where from | Why |
|---|---|---|---|
| A | Current Master Directions | Master Directions section | "What's the rule now" answers |
| B | Old circulars | Direct URLs by Id | "What was the rule then" answers |
| C | Withdrawal list | `NotificationUserWithdrawnCircular.aspx` | Which documents are dead |
| D | Replacement mapping | Annexes inside each Master Direction | What killed what |

**Note on C — the withdrawal list is NOT ground truth.** It is one of four
imperfect sources. It says *what* was withdrawn, never *what replaced it*, so
it produces no edges; and its coverage is systematically poor:

- only **29%** of its 10,804 rows resolve to a document id at all
- **0%** of pre-1995 rows do, 3% of 1995–99, rising to 91%+ only after 2005
- the two NBFC departments account for **4.3%** of rows (DNBS 373, DNBR 90)
  against DBOD's 3,779
- **65%** (37 of 57) of the circulars RBI's own annexes name as *repealed*
  appear nowhere in it. The 50.2% previously given here mixed in lists of
  *consolidated* circulars (F1, C18)

Where sources disagree, record both and flag it — never silently pick one.
Relationship records carry `source_disagreement`
(`absent_from_official_list` / `conflicting_replacement` /
`link_and_reference_differ`). Full numbers in
`data/notes/findings.md` F1.

**Note on D — the earlier claim here was wrong.** This section used to say the
replacement side had to be assembled from prose. It does not. Repeal annexes
are **HTML tables whose every row hyperlinks the repealed circular's document
id**, so the relationship is machine-readable with no text parsing at all.
`12848.html`, Annex III:

```html
<a href="https://rbi.org.in/Scripts/NotificationUser.aspx?Id=12382&Mode=0">
  RBI/2022-23/111DOR.CRE.REC .66/21.07.001/2022-23</a>
```

The same holds in reverse: a repealed page's red banner links **forward** to
its replacement (`12382 → Id=12848`).

Detecting an annex needs two conditions together — a header row naming a
circular/notification column, **and** a nearby heading mentioning
repeal/annex/list of circulars. Heading alone is not enough: a Master
Circular's "Table of Contents" also carries `Id=` links and contributed 64
false edges from one document before the header-row test was added.

Note also that the annex is often a **more complete record than the official
list**: 254 of 574 annex links (most of them consolidations, not repeals; see
C18) name circulars that appear nowhere in
the 9,907-row withdrawal lists. Disagreement there is a gap in the official
record, not an extraction error, so it must not be scored as one.

---

## 7. Architecture

### Ingestion
```
Circular HTML pages
  → parse (extract text, dates, reference numbers, repeal banners)
  → chunk at CLAUSE level (not fixed character count)
  → extract supersession relationships from text
  → build supersession graph
  → store chunks with validity windows
```

### Query time
```
Question + as-of date (defaults to today)
  → parse intent: current | point_in_time | diff
  → filter chunks by validity window FIRST
      (a closure-capable replacement ends the window: superseded text never reaches ranking,
       and what was excluded stays visible as excluded evidence)
  → hybrid search (BM25 + dense embeddings) on what survives
  → cross-encoder rerank top 30 → top 5
  → annotate with the graph and source quality (read-only; changes nothing)
  → prepare evidence cards, institution scope, structural sufficiency (S8-A)
  → generate answer with citations + "what changed" note
```

**Closure before ranking replaces post-retrieval pruning** (C65). There is no pruning step after
retrieval: the stub `src/retrieve/prune.py` was removed.

**The filter-before-rank ordering is not optional.** If you rank first and
filter after, the top results fill with old versions and there's nothing left.

---

## 8. Data schemas

### Document record (`data/parsed/documents.jsonl`)
```json
{
  "id": 12848,
  "url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12848&Mode=0",
  "url_verified": true,
  "rbi_ref": "RBI/2025-26/36",
  "dept_ref": "DOR.STR.REC.19/21.07.001/2025-26",
  "title": "Reserve Bank of India (Digital Lending) Directions, 2025",
  "issue_date": "2025-05-08",
  "issue_date_source": "p[align=right]",
  "withdrawal_list_date": "2025-05-08",
  "effective_date": "2025-05-08",
  "era": "2020-2026",
  "mutable": false,
  "mutable_reason": null,
  "text_as_of": "2025-05-08",
  "update_history": [],
  "tier": "A",
  "repeal_banner": "This circular has been repealed...",
  "watermark": "Withdrawn04122025.jpg",
  "banner_target_id": null,
  "status": "withdrawn",
  "is_pdf_shell": false,
  "text": "...",
  "char_count": 24193
}
```

**`withdrawal_list_date` and `issue_date` are different things and neither
overwrites the other.** The column previously called `date_iso` in
`pilot_targets.csv` is *not* an issue date — for revised documents it holds a
later revision date. `12030` is listed as 2025-05-05 but issued 2021-02-17.

- `withdrawal_list_date` — from `pilot_targets.csv` / the official lists
- `issue_date` — from the page header, **authoritative**
- `issue_date_source` — which rule found it, so a bad date is traceable

`url` is copied from the official list, never built from the id (§5).
`url_verified` is true when the saved page names the same endpoint and id.

A null `issue_date` is correct when the page has none: 6 documents (7, 8, 228,
229, 231, 1330) plus the 6 PDF shells. *(This said 8 before C13.)* Never
substitute the list date for it: a plausible wrong date is worse than a null,
which is the §9 failure mode.

`mutable`, `text_as_of`, `update_history` — see §3.
`tier` — see §15. `chunk_granularity` lives on the chunk, below.

### Chunk record (`data/parsed/chunks.jsonl`)
```json
{
  "chunk_id": "12848::para-6",
  "document_id": 12848,
  "clause_ref": "Paragraph 6",
  "chunk_granularity": "clause",
  "text": "...",
  "effective_from": "2025-11-01",
  "effective_to": null,
  "status": "active",
  "supersedes": [12382],
  "superseded_by": null
}
```

Every chunk also carries:

| field | values |
|---|---|
| `boundary_confidence` | `"structural"` (p.head markup) / `"detected"` (regex at strict) / `"none"` |
| `chunk_granularity` | `"clause"` / `"paragraph"` / `"document"` |
| `short_document` | true below the 2,000-char floor — see §15 |
| `effective_from_source` | `commencement_default` or `commencement_override` |
| `effective_from_status` | how the date is known — see §9. Only `stated` is established by the source |
| `part_index`, `n_parts` | position when a long clause is split; `1` of `1` otherwise |
| `overlap_chars` | characters repeated from the previous part |

**Chunks hold 100% of the document text, and must keep doing so.** A clause over
4,000 characters is split into parts (`12848::clau-34.1`, `.2`), never cut.
`core_text()` in `src/parse/chunk.py` removes the overlap. When counting
clauses, count `part_index == 1`, not rows (C14).

When `chunk_granularity` is `"paragraph"`, `clause_ref` is `null` — do not
invent one. **All downstream metrics report across all three confidence
values.** If `detected` performs close to `structural`, say so: a regex
recovering most of the value of absent markup is a result worth stating.

`effective_to` is `null` while valid, filled in when something supersedes it.
Those two dates define the validity window — the date filter is a range check
against them.

Note `effective_from` on the chunk, not the document. Same document, different
paragraphs, different start dates.

### Withdrawal record (`data/parsed/withdrawals.jsonl`)

One per withdrawn document, all 281 dated (F12): 28 November 2025, 31 July 2026, or
both for 11 pages that hold several instruments. `withdrawn_on` is null for those 11.
**A withdrawal date is an upper limit for the document, not a rule's end date. Never copy
it into `effective_to`.** An earlier stated replacement takes precedence.

A list row belongs to a document only if the endpoint and the id both match (§5, C26).
`excluded_list_rows` keeps a row that shared only the number (456), and `source_warnings`
marks a row whose own link looks wrong (9829).

`data/parsed/live_chunks.jsonl` holds the 1,001 chunks of the 13 live Directions.
`content_incomplete` marks 12030 and 12550, whose rules are only in a PDF: never use
their page text as if it were the document.

### Supersession graph (`data/graph/supersession.json`)

Directed graph, built by `src/graph/build_graph.py`. A → B means **B acted on
A**; `relation_type` says how. Only edges with `closes_superseded: true` mean B
replaced A.

| field | values |
|---|---|
| `relation_type` | `replaces` / `partially_withdraws` / `amends` / `consolidates` |
| `scope` | `whole` / `part` / `unspecified` |
| `attribution` | `direct`, or `reprinted` when a Master Circular quotes an older Direction's words |
| `closes_superseded` | true for a direct replacement of a whole document: **61 of 676** |
| `closing_date` | the date A ended, only when the source states it: **9** |
| `date_basis` | how the date is known; `effective_from_status` (§9) is kept beside it |

**A leaf is NOT "in force".** This section used to say it was. Every corpus
document is withdrawn, and 184 of 275 have no outgoing edge. Take current status
from `status`. **Do not copy an edge's date into a chunk's `effective_to`**: a
document-level relationship is not a clause-level end date (F11).

Use `networkx`. Do not use a graph
database — it adds a dependency with nothing to show for it.

---

## 9. The three dates problem

Every circular has up to three dates and confusing them will silently break
everything:

| Date | What it is |
|---|---|
| Issue date | When it was signed |
| **Effective date** | When it starts applying — "with effect from 1st April 2022" |
| Publication date | When it hit the gazette |

There is a fourth in practice — the **withdrawal-list date**, which is not an
issue date and must be kept in its own field (§8) — and, for mutable
documents, `text_as_of` (§3).

**Key on effective date.** Some circulars are retrospective, meaning effective
date is *before* issue date. Doc 229 is the worked case: "...shall be deemed to
have come into force **retrospectively with effect from January 31, 1998**".

### Effective dates are POINTERS, not proximate dates

This is the rule that matters most, and it is counter-intuitive.

`12848` carries three effective dates. All three are stated in **one sentence**
under `2. Short title and commencement`:

> "These Directions shall come into force **immediately** except for **para 6**,
> which shall come into effect from **November 1, 2025**, and **para 17**, which
> shall come into effect from **June 15, 2025**."

Para 6's date sits **23 paragraphs away from para 6**.

**Two hard rules:**

1. **Never attach dates by proximity.** Only the commencement sentence assigns
   dates. A date appearing near a clause is almost always a cross-reference to
   another circular, not that clause's commencement.
2. **`"come into force immediately"` resolves to `issue_date`. Never null.** So
   does "with immediate effect" and "from the date of its issue". The one
   exception is a page with no issue date: the result is then null, with status
   `issue_date_unknown`.

**A third rule, added after C16: the sentence must be about the instrument
itself.** "With effect from <date>" usually concerns one provision, another law,
or history. Taking the first match gave 9913 a 2007 date from a sentence on bond
reporting. Other dates go in `dated_mentions` and are never applied.

**But a `dated_mentions` sentence can still date one provision (C35).** 12179: "The instructions
relating to ceiling on IPO funding given vide para 3.1(d) of the Annex shall come into effect from
April 01, 2022", against the framework's 1 October 2022. It names an annex paragraph, so it never
became an override. The question builder now refuses a passage inside such a provision unless it
gives that date (`eff`/`effq`). The paragraph must be the *subject* of "shall come into effect /
force", "be(come) effective" or "take effect": with "with effect from" or "applicable", all ten
other matches in the corpus were false positives. 12179 is the only such case in the corpus. Its
chunk `12179::clau-9` still carries 2022-10-01 for all of 3.1, items (a) to (d).

`effective_date_status` records how the default is known:

| status | docs | `default_effective_from` |
|---|---:|---|
| `stated` | 92 | the date the document gives |
| `assumed_issue_date` | 118 | issue date, **our assumption** |
| `restated` | 55 | issue date; the printed clause belongs to older Directions (`restated_effective_from`) |
| `multiple` | 3 | several dates, kept in `stated_dates` |
| `issue_date_unknown` | 5 | null |
| `publication_date_unknown` | 1 | effective on publication, date not shown |
| `unparsed_clause` | 1 | has a clause we cannot resolve |

**Only `stated` establishes a date**, which covers 71 of 676 relationships
(`findings.md` F10). Never present the others as fact.

Parse the commencement clause into a structure, not a scalar:

```json
{
  "default": "issue_date",
  "default_effective_from": "2025-05-08",
  "overrides": [
    {"para": 6,  "effective_from": "2025-11-01"},
    {"para": 17, "effective_from": "2025-06-15"}
  ]
}
```

Overrides can only be applied where paragraph boundaries are reliable, i.e.
Tier A (§15). Tier B gets the default plus
`commencement_overrides_unapplied: true` — flagged, never guessed.

Where a commencement sentence scopes itself to paragraphs but cannot be parsed
into clean overrides, set `commencement_complex: true` for review rather than
silently recording "no overrides". Compound references defeat the pattern:
`12567` — "The above instructions, **other than paragraph 2C(a)**, shall come
into force with immediate effect"; `12256` — "effective from April 01, 2022,
**subject to stipulations as at paragraphs 5.3 and 9.3**".

### Date-parsing traps found in the corpus

- Three formats, two of them inside the same document: `May 8, 2025`,
  `September 02, 2022`, and `24.06.2020` in annex tables. The dotted form needs
  `dayfirst=True` or `02.09.2022` silently reads as 9 February.
- A space before the comma is real: `October 22 , 2009` (doc 5322).
- RBI misspells a month: `Febraury 10, 2022` (doc 12225). One instance
  corpus-wide, found by scanning every month-like token; keep a typo map.
- ~~Dual-calendar headers: `August 13, 2001 Shravana 22, ,1923(S)` (doc 456).~~
  **Retracted (C10):** that was the wrong document. The corpus has none.
- No space after the comma: `30,2013`. `dateutil` reads it as a decimal and
  silently fills in the *current* year (doc 8985, C13).
- Four documents print their date outside any `<p>` (1281, 3543, 4845, 4860).
- `"dated <date>"` in the body is a cross-reference to a *different* circular.
  Anchor any such rule to the start of a paragraph, or it will silently take
  the wrong document's date (this bit docs 7, 8 and 229, and 419 by way of C11).

Log all dates per document with the rule that found each one
(`issue_date_source`), so a wrong date is traceable. Hand-check 20 before
trusting the pipeline.

---

## 10. Supersession extraction

**Four sources, measured separately. Never report one blended number.**

| # | Source | Mechanism | Precision | Era reach |
|---|---|---|---|---|
| 1 | `annex_link` | `Id=` hyperlinks in an annex table on the **superseding** doc | near-100% on *which* document, not on what happened to it | 2008+ only |
| 2 | `banner_link` | repeal banner on the **superseded** doc links forward | near-100% | rare (2 docs) |
| 3 | `prose` | regex + LLM over phrasings | measured, low | all eras |
| 4 | `list` | official withdrawal list | status only — **no edges** | all eras |

Sources 1 and 2 hand you a document id and need no text parsing. **The
interesting finding is that the easy method has an era ceiling**: annex links
reach zero documents before 2008, so the eras where prose extraction is least
reliable are exactly the eras where nothing else is available. Report coverage
and precision **per source and per era**, because that shape is the result.

**Read the annex heading before calling it a repeal.** 511 of 562 annex links
sit under "List of Circulars" or "Consolidated in the Master Circular". They are
`consolidates`, never `replaces` (C18). Two smaller sources were added:
`annex_row` (repeal-annex rows with no hyperlink) and `prose_reviewed` (hand-read
statements in `data/graph/reviewed_relationships.jsonl`, each with its quotation).

**Compare references with `src/graph/refs.py`, never as strings** (C19). A number
can be issued twice, so the date must agree as well (C21).

Prose is still two passes:

1. **Rule-based** — regex over known phrasings. Cheap, catches most.
2. **LLM pass** — structured JSON on whatever the regex missed. Must return
   `null` when unsure rather than guessing. **Not built.** 29 edge phrases still
   have no resolved target; the clearest misses were read by hand instead.

Phrasings to match — including RBI's own misspellings, which are in the corpus:

| Phrase | Files | Note |
|---|---:|---|
| `in supersession of` | 48 | full replacement |
| `in supercession of` | 2 | **misspelling**, RBI's own |
| `stands superseded` / `stands superceded` | — | second is a misspelling |
| `stands amended` | 31 | **commoner than partial modification** — the main partial-amendment verb |
| `in partial modification of` | 9 | partial replacement |
| `stands repealed` / `hereby repealed` | 36 / 11 | old rule dead |
| `shall stand withdrawn` / `stands withdrawn` | 9 | |
| `is being modified accordingly` | 2 | amends a Master Direction |
| `for the words ... shall be substituted` | 25 | surgical clause edit |

### The target-resolution filter

**A phrase match is only an edge if its target resolves** to a circular
reference (`XXX.YYY/NN.NN.NNN/YYYY-YY`) or a document id. Otherwise log it as
`unresolved_target` and count it.

### Split the phrasings by type first

*(Corrected 2026-12-21: "cannot" is too strong. 8899, 9934 and 12719 do name one,
and are recorded by hand. Edge phrases now resolve 76.4%. See F2.)*

Three of them **structurally cannot** name a target: the document being read is
the one being repealed. Measuring those alongside transitive phrasings produced
a meaningless blended figure.

| type | phrases | resolves |
|---|---|---:|
| **edge** — produces a graph edge | `in supersession of`, `in supercession of` (sic), `in partial modification of`, `stands amended`, `stands superseded`/`superceded` (sic), `is being modified accordingly` | **75.7%** |
| **status** — flag only, NEVER an edge | `stands repealed`, `hereby repealed`, `shall stand withdrawn`, `stands withdrawn` | 0%, by construction |
| **amendment** — surgical clause edit | `for the words ... shall be substituted` | 1.5% |

**Report prose recall on the EDGE subset alone: 75.7%.** The blended number was
18.8% and meant nothing.

### Search direction is per phrase, not global

`in supersession of` is **followed** by its target. `stands amended` is
**preceded** by it:

> "...the directions contained in **Notification No.DFC.117/DG(SPT)/98 dated
> January 2,1998** stand amended with immediate effect..."

A forward-only window resolved `stands amended` at 2.1%; adding direction took
it to **93.6%**. The backward search must also reject the document's own
reference — same guard as the date rule, same reason.

The canonical false positive:

> "**NBS-5 stands withdrawn** as submission of NBS 1 has been made quarterly."

`NBS-5` is a regulatory *return form*, not a circular. Without the filter this
becomes a false edge. `stands repealed`, `hereby repealed` and `stands
withdrawn` currently resolve at **0%** — they describe the repeal in the
abstract rather than naming a target.

Normalise before matching: strip whitespace *inside* references. `DNBS. 193`
as written in the text finds nothing; `DNBS.193` matches the list.

### Validating against the official list

Report agreement, **not** "precision", and say which side is being checked. The
list can confirm that a superseded circular was withdrawn; it cannot confirm
that the replacement named is the right one.

Non-agreement does **not** mean the edge is wrong. The withdrawal lists hold
9,907 references but only 3,130 document ids, and 254 of 574 annex-linked
repeals name circulars absent from the lists entirely. For `annex_link` a miss
is a **gap in the official record**. Check a sample by hand and classify.

---

## 11. Evaluation

### Test set: 200 questions, plus 15 inferred

Built by `python -m src.eval.build_questions` from the hand-written files in
`data/eval/specs/`. Edit those, never the output. "Current" means the snapshot of
**12 September 2026**.

| Group | Count | Tests |
|---|---|---|
| `current_rule_trap` | 37 | Current rule, with a similar withdrawn version in the corpus |
| `current_rule_control` | 43 | Current rule, no temporal conflict — checks nothing broke. TRAP-27 to 29 are here (F16) |
| `point_in_time` | 50 | "What was the rule on 15 March 2021?" 10 rest on an assumed date |
| `what_changed` | 30 | Old value, new value and when |
| `historical_replacement` | 15 | Which circular replaced this one |
| `unanswerable` | 25 | Plausible but not supported — should refuse |
| `inferred_withdrawn_to_live` | 15 | **Separate file and score.** RBI has not confirmed the link |

Never combine inferred with confirmed results, or assumed-date with stated-date ones.
Report stale citations and stale answers separately (F14). The earlier count, "18 of the 40
traps have the same answer in the old text", is withdrawn: two reviewed questions had missed a
withdrawn passage that agrees (C28). **Give no stale-answer rate until all 37 are reviewed.**
Reviewed traps compare each withdrawn passage on its own (`historical_comparison`):
`different_answer`, `same_answer`, `not_comparable`, `earlier_instruction_not_restated` (the current
passages do not repeat it and nothing we hold says it was withdrawn) or `silent_on_point` (it discusses
the subject but sets no rule on the point asked; silence is **not** evidence of a change). A label that
cannot be settled from the text carries `historical_comparison_provisional` and a note (12514, TRAP-11).
A relevant document we do not hold is listed in `historical_evidence_gaps`.
A withdrawn passage whose own text is defective goes in `source_defects`, never among the compared
passages (F15: 9773 prints notification 018 under a footnote citing 017). It has no label and **never
enters `stale_risk`**. Citing it is a source-quality problem, and repeating it gives a wrong answer.
Neither counts as staleness.

Every trap carries `stale_risk`, worked out from those labels (C32):
`citation` is `yes` when a passage addresses the point (`same_answer`, `different_answer`,
`earlier_instruction_not_restated`), so citing it as current is stale **even when the answer would
be right**; `answer` is `yes` for a settled `different_answer`, `unresolved` when that label is only
provisional, else `no`. `basis` says whether the labels or, for an unreviewed trap, the old `same`
flag decided it. A mixed question is both a stale-citation and a stale-answer risk.

**A rule for another company group is `not_comparable`, not an earlier rule (F16).** This holds
even when it uses the same sentence with another number. Example: the NBFC prudential norms
against an HFC question, since HFCs were under the National Housing Bank until 9 August 2019. It
adds no stale risk. The builder refuses a reviewed trap with no passage that addresses the point:
such a question is a control. A control may list withdrawn passages, but only as `not_comparable`
distractors (TRAP-27 to 29), and it never counts for staleness. A historical value that the live
text repeats is `same_answer` (TRAP-22). What the scorer must handle, including these, is in
`data/notes/evaluator_requirements.md`. It is not built yet.

`data/eval/dataset_notes.json` holds what applies to many questions: which companies the live
NBFC credit Directions (12957) cover, and the three dates of its gold chapter (C27). **1 April
2026 was the last day to adopt that chapter, not its start date, and loans sanctioned before
adoption stayed under the earlier instructions.**

**The graph alone cannot supply them** (F11). 15 corpus documents have a complete
replacement, 6 with a stated date. Current-rule questions come from the live
Directions. The builder checks quotations, dates and links; **no question is
marked as reviewed by a person yet**, and reading them found errors the checks missed (C25).

Document the process. Interviewers care about method more than score.

### Metrics

1. **Staleness rate** ↓ — % of answers citing a superseded rule as current (headline)
2. **Recall@5** ↑ — was the right chunk in the top 5?
3. **Point-in-time accuracy** ↑
4. **Citation precision** ↑ — do cited sources actually support the claim?
5. **Refusal rate on unanswerable** ↑

**Every metric is reported split by tier AND by era.** A single blended number
hides the two things this corpus actually does: clause-level chunking is only
available for Tier A (§15), and the cheap supersession sources only reach
2008+ (§10). An aggregate score would average a well-served modern slice with a
poorly-served old one and describe neither.

So each metric gets three views:

| View | Why |
|---|---|
| overall | the headline |
| × tier (A / B) | isolates the chunking limitation |
| × era (5 bands) | isolates the template and extraction-source ceilings |

An improvement that only moves Tier A, or only moves post-2012 documents, must
be visible as such — that pattern is a finding, not noise to be smoothed away.

Commencement questions are generated directly from the parsed structure (§9):
each paragraph-level override yields a matched pair straddling its start date
plus a trap at the document's default date, e.g. *"On 1 July 2025, did the
multi-lender arrangement rules (para 6) apply?"* — no, not until 1 November.
The answer follows from the structure, so verification checks the parse rather
than the answer.

### Ablation table (goes at the top of the README)

Build the naive version first, on purpose. The bad baseline number is the story.

| Configuration | Staleness ↓ | Recall@5 ↑ | Point-in-time ↑ |
|---|---|---|---|
| Vanilla RAG, no date awareness | | | |
| + date metadata filter | | | |
| + supersession graph pruning | | | |
| + cross-encoder reranker | | | |
| + temporal query parsing | | | |

One change per row. Re-run all 200 questions each time.

---

## 12. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Scraping | `requests` + `BeautifulSoup` | Plain HTML, nothing fancy needed |
| Vector store | **Qdrant** | Range filtering on payload is first-class, not an afterthought |
| Keyword search | `rank_bm25` in process, rebuilt over each date's eligible entries (`src/retrieve/bm25.py`) | Notice numbers are exact strings that dense search handles badly |
| Embeddings | `BAAI/bge-m3` | Strong, multilingual, handles long context |
| Reranker | `BAAI/bge-reranker-v2-m3` | Cross-encoder over top 30 |
| Graph | `networkx` | A graph DB is overkill here |
| LLM | Not decided. Next benchmark candidate `qwen3:4b-instruct`, fallback `qwen3:8b`, via Ollama | `Qwen2.5-14B-Instruct` ran at 0.8 to 1.4 tokens/s here and got B01 wrong (F29, F30) |
| Tracing | Langfuse | See where retrieval failed |
| UI | Streamlit | Date slider is the demo |
| Data wrangling | `pandas` | |

Everything runs locally on open models. That's a stated project requirement.

---

## 13. The demo

Streamlit page with a **date slider at the top**.

User asks a question → gets an answer. User drags the slider back to 2022 →
same question, different answer, different citations, plus a note on what
changed in between.

Ten seconds long, makes the whole idea obvious. Record it as a GIF for the
README.

---

## 14. Build phases

> **PAUSED, 31 December 2026, at the owner's request. Phase 5 is open.** Read
> `data/notes/project-checkpoint.md` first: state, open decisions, where to resume.
> - Phases 0 to 4 are completed, with documented limits. Phases 6 and 7 are not started.
> - Phase 5 is implemented and accepted offline only. S1 passed its 11 checks; S2 to S4 are suspended;
>   the local thermal stop is active; strict acceptance of answers is 0 of 4.
> - Six headline configurations are approved. The other decisions of the evaluation design are open.
>   Renting a machine and moving evaluation data are not authorised.
> - **The GitHub repository is public. Never use `git add -A` or `git add .`:** the evaluation
>   questions and some personal files are left out on purpose (section 5 of the checkpoint).

| Phase | Work | Status |
|---|---|---|
| 0 | Corpus collection | **done** — 281 documents, 6 excluded as PDF shells |
| 1 | HTML parsing, dates, mutable/immutable, chunking | **done**, repaired 2026-12-21 (C13–C17) — 8,478 chunks (was 8,046), 100% text coverage, 3 confidence tiers |
| 2 | Supersession extraction, 4 sources measured separately | **done**, repaired 2026-12-21 (C18–C21) — 676 typed relationships, 61 of which end a document's validity. Not built: the LLM pass (§10) |
| 3 | Naive RAG baseline (deliberately date-blind) | **done** — 6,270 chunks, naivety test passes. A second index, `data/baseline_live/`, adds the 13 live Directions (7,877 chunks) and is the one to compare against |
| 4 | Evaluation set — 200 questions + 15 inferred | **done, with limits** — prepared 2026-12-21 and machine-checked. A person has decided on TRAP-01 to TRAP-30 and those decisions are applied (TRAP-27 to 29 became controls: 37 traps, 43 controls); nothing is marked as human reviewed. No scoring code and no evaluation run yet |
| 5 | Temporal retrieval, graph pruning, query parsing | in progress — S0–S4 done (S4 built before S3). S5, hybrid retrieval (dense + eligible-only BM25 + RRF, forced inclusion, excluded-evidence lookup, handoff to reranking), built 2026-12-23, reviewed (C52–C58) and approved. **S7, cross-encoder reranking, built 2026-12-23 before S6** (the plan's numbering stands, D-S6a, C59): `BAAI/bge-reranker-v2-m3` at a pinned revision, CPU float32 batch 1, exact question + exact `SearchEntry` text, raw logits, no threshold, no truncation (2,048-token limit, piece/unscored fallback), query-scoped score reuse, ordinary top 5 + extended 6–8 + mandatory evidence, overflow on request only; contract `s7-rerank-1` (`src/retrieve/rerank.py`, checker `rerank_check.py`, model `rerank_model.py`, lifecycle `session.py`); measured in `findings.md` F22–F23. **S7 approved 2026-12-23**, then corrected (C61 gap context left unscored, C62 ambiguous requested references kept as `reference_candidate`): contract `s7-rerank-2`. **S6, read-only graph and source-quality annotation, built 2026-12-23** (contract `s6-annotate-1`, `src/retrieve/annotate.py`, checker `annotate_check.py`, coverage `measure_annotate.py`, F24): one implementation for S5 and S7 results. It changes no candidate, score or eligibility. Registry `data/graph/source_quality.jsonl` (`src/graph/build_source_quality.py`) holds 1 verified entry (9773 para 23). Amendment masking and `entity_scope` are not built. **S6 approved 2026-12-23.** S8 is split into S8-A (evidence preparation), S8-B (Qwen environment and benchmark) and S8-C (generation and verification). **S8-A built 2026-12-23** (contract `s8-evidence-1`, `src/generate/evidence.py`, `scope.py`, `sufficiency.py`, `expansion.py`, `generation_input.py`, checker `evidence_check.py`, measure `measure_evidence.py`, F25; settings `retrieve.evidence`): evidence cards per segment and group, a citation per source identity (`E<n>.<k>`, pieces `:p<j>`), roles, conservative institution scope from explicit applicability statements only, documented amendments (no masking), structural sufficiency (`semantic_sufficiency: not_assessed`, no thresholds), bounded caller-driven expansion (bounds proposed), and a model-independent generation input. Cleanups C64–C66. **S8-A approved 2026-12-23**: `s8-evidence-1` is the authoritative evidence contract (S0's `EvidenceCard` kept, legacy); τ removed from the plan permanently; eligibility is never a legal "in force" finding. **S8-B built 2026-12-23, incomplete**: expansion `s8-expansion-2` approved and active (1 request per segment, ≤3 groups per request, ≤12 per question; pool remainder first, never rescored; targeted overflow); C63 containment by endpoint-aware pair verification (C67, C68); `qwen2.5:14b-instruct` Q4_K_M obtained (Ollama id `7cdf5a0187d5`, Ollama 0.40.25, weights outside Git); lossless compaction `s8-compact-1` (`src/generate/compact.py`, `tests.test_compact`); isolated harness `src/generate/benchmark_generation.py` with provisional prompt `s8b-prompt-1`, schema `s8b-answer-schema-1`, 11 declared cases and a memory guard. **No answer was generated then**: the guard refused 4,096 and 8,192 on commit, and the lossless input of an ordinary question needs 16,384 (F26, `phase5_s8b_generation_benchmark.json`). Production generation settings stay inactive. **S8-B supporting implementation approved 2026-12-24; S8-B open until generation is benchmarked.** Benchmark artifacts in `data/benchmark/s8b/` (r1 original declaration and inputs, protected; r2 inputs under `s8-generation-input-2`, which carries verified source-quality disclosures, C69; compact `s8-compact-2`); prompt token composition in F27. The first pilot attempt (B09, 4,096) was stopped by the watchdog during the load (F28); the memory preflight then required 11,200 / 13,500 / 16,500 MiB of free commit at 4,096 / 16,384 / 32,768 (C70). Ollama 0.40.26 is approved by the pinned amendment `s8b-env-1` (C71). Two answers exist. B09 passes its primary expectation but is not fully correct (F29). B01 passes every declared check yet gives the housing-finance figure as the NBFC minimum, at 0.79 tokens/s and 658 s (F30). B03 is not executed. Commit requirements are now 12,900 / 13,700 / 15,200 / 18,300 MiB (C72); never edit a file listed in `data/benchmark/s8b/protected_manifest.json` or `data/benchmark/manifests/protected-current.json`. **Compact model input built 2026-12-27** (`s8-model-view-1`, `src/generate/model_view.py`, independent checker `model_view_check.py`) with the stated institution restored by `s8-scope-label-1` (`scope_label.py`, C75); ten of eleven cases fit 8,192 tokens (F31). Configuration B (`s8-model-view-1-control-c75`) keeps the old loss on purpose and is never for production. Six runs (`r3/runs_declared.json`) and ten synthetic acceptance cases (`acceptance/cases_declared.json`) are declared. **Stage A, 2026-12-27** (F32, C76, C77): `qwen3:4b-instruct` downloaded (approval `environment/s8b-env-2.json`); configuration C is now r4 (`s8-model-view-2`, `s8b-prompt-3`, `s8-record-names-1`), r3 unchanged; runs go through `src/generate/benchmark_runner.py`, which starts only a run named in a pinned authorisation, once. B09 ran: 7.8 tokens/s, 197 s, but cut at the output limit and it gives consolidations as supersession (fail). B01 was then approved alone but **held** before generation: 12952's applicability statement is missed by `scope.py` and the input says "not_stated" (C78, `r4/b01-hold.json`); its authorisation is prepared, not pinned. The other declared runs and the acceptance cases have not run. **Corrections built 2026-12-27, no model run** (C79 to C81, F34, F35): 0 scope extraction by wording, not heading (`s8-scope-2`, `s8-scope-label-2`; revision 1 frozen in `scope_v1.py`), A relationship terms (`s8-relation-label-1`, `s8-model-view-3`), B concise instructions (`s8b-prompt-4`). Inputs, four-layer validation and plan `s8b-comparison-2` are in `r5/` (`src/generate/benchmark_r5.py`); it supersedes the four open runs. **B09 and B01 ran once each on r5, 2026-12-27** (F36, F37; authorisation `s8b-r5-b09-b01`): both main answers right, neither a full pass (B09 invents a segment id, B01 omits that the start date is not established); 4.6 tokens/s at 8,192 and 1.5 at 16,384. Correction 0 is accepted for those two cases only. **The ten acceptance cases ran once each** (F38, F39, C82, C83; authorisation `s8b-r5-acceptance`): all outputs complete, 4 of 10 meet their declared expectation, none passes in full; A10 gives an HFC limit as the NBFC limit; 10 tokens/s at 4,096. **`qwen3:8b` ran the same ten cases once** (F40, F41, C84, C85; authorisation `s8b-8b-acceptance`, approval `s8b-env-3`, always `think: false`): no primary pass, six answers cut in repetition loops, the same A10 error, 3.5 tokens/s. Recommended for the next revision: the 4B. **Contract redesign built 2026-12-27, offline, no model run, awaiting review** (r6, frozen by `r6/freeze.json`; F42 to F44, C86 to C89): `s8-scope-3` with scope audit 2 (59 of 59 read by an agent, not by a person; 58 documents with scope wording still have no verdict, none of them cited), `s8-model-view-4`, `s8b-prompt-5`, `s8b-answer-schema-2` (four lists: claims, conflicts, limits, not_answered), `s8-claim-check-1` (`claim_check.py`: violation / unresolved / consistent, never "verified"; it accepted 8 of 18 wrong statements in its last unseen table) and `s8-answer-1` (`answer_build.py`). The 4B is the development model; no model is approved for production. Never tune the checker or the prompt to the new acceptance cases. **r6 is provisionally approved for development testing only (2026-12-27). Built since, no model run, awaiting review:** `s8-case-loader-1` (`case_loader.py`, invented cases to r6 inputs; expected answers live in a second file that it never opens), `s8b-runner-r6-1` (`benchmark_runner_r6.py`, run ids `4B-R6-…`; nothing runs until an approval is pinned in `benchmark_pins_r6.py`), `s8b-assessment-1` (`benchmark_assessment.py`; raw output and final answer judged apart, no score), the author's folder `data/benchmark/s8b/author-handoff/`, and the review of the 13 cited documents (F45): no scope error, but a draft used as a rule (3543, C91) and a relaxation without its own end (11422, C92), both unfixed; DEV-13 and DEV-14 are blocked. Frozen by `r6-infra/infrastructure-freeze.json`: a change to a listed file needs a new freeze record. Never write or read the independent cases while changing code. **Independent cases N01 to N08 validated offline 2026-12-27** (F47, C93; records in `data/benchmark/s8b/acceptance-readiness/`): evidence and expectations sound, but the frozen status rule cannot give N01 its accepted status and strains N02, N04 and N07. Not fixed. Two draft authorisations (B09 pilot, then the other nine). **Approval A, 2026-12-28: B09 ran once on frozen r6** (F48, `r6-infra/pilot-b09/`): runner sound, final answer correct, but written almost wholly by the program; the model gave no claim. The cases were copied to `independent-cases/`. **Approval B, 2026-12-28: N01 to N08 and B01 ran once each on frozen r6** (F49, F50, C94 to C97; `r6-infra/approval-b/review-packet.md`): 3 of 8 independent cases pass in full (N04, N06, N08), B01 does not meet its expectation; the length limit of the output format cuts right claims, and N05 shows a false duty with a real citation. N01 to N08 are now regression cases, never call them unseen again. **r7 built offline 2026-12-28, no model run, awaiting review** (F51, F52, C98 to C101; `r7/review-packet.md`; frozen by `r7/freeze.json`): `s8-model-view-5`, `s8b-prompt-6`, `s8b-answer-schema-3` (no length in the format), `s8-claim-check-2` (`claim_check2.py`), `s8-evidence-extract-1` (quoted passages, never raise a status), `s8-answer-2` (gaps, status and source defects come from the evidence, not from the model). C93 to C97 are corrected in r7 only. The replay of r6 responses is an offline construction experiment, never an r7 result. **r7.1 (`s8-answer-3`, `answer_build3.py`) and its runner `s8b-runner-r71-1` are built and frozen, 2026-12-28** (F53, C102, C103; `r7.1/review-packet.md`, `r7.1/freeze.json`): an assumed start date alone no longer makes an answer partial. B09 ran first and ended in a safety stop (paging; another program on the machine is a plausible cause, not a proven one). **N01 to N08 and B01 then ran once each, 2026-12-28** (F54, C104, C105; `r7.1/regression-packet.md`): 4 of 8 pass in full, 26 of 28 required points, 14 of them given by the program and not by the model; no wrong claim shown, but none was written, so the check was not tested; N08 is worse than on r6 and B01 still gives no claim. Never remove a `STOP` file or resume without a decision of the review. Before a series, run `r7.1/environment.ps1`. **r7.2 built and frozen offline 2026-12-28, no model run, awaiting review** (F55, C106, C107; `r7.2/review-packet.md`, `r7.2/freeze.json`): `s8-claim-check-3`, `s8-open-parts-1`, `s8-answer-4` and runner `s8b-runner-r72-1` are second instances of the frozen modules (`claim_check3.revised`) that correct C102, C104 and C105; the request is unchanged. The replay is no r7.2 result. r7.2 is accepted by the review, with "could not be determined" making an answer partial. **r7.3 built and frozen offline 2026-12-28, no model run, awaiting review** (F56, C106; `r7.3/review-packet.md`, `r7.3/freeze.json`): `s8-claim-check-4` and `s8-answer-5` read a compound written number whole or not at all; runner `s8b-runner-r73-1`; nothing else changed. C108 (a second figure told with "it") is open. The four fresh cases P01 to P04 are delivered (`independent-cases-r7.3/`, author folder `r7.3/author-handoff/`); never read those cases while changing code. **Their run stopped before generation, 2026-12-28** (C109, C110; `r7.3/acceptance/stop-report.md`): the frozen loader cannot read the two ranges compared in P03; no model ran then. **P01, P02, P03 version 2 and P04 ran once each on frozen r7.3, 2026-12-29** (F57, C111 to C113, none fixed; `r7.3/acceptance/review-packet.md`): 0 of 4 pass in full, 2 of 4 have the accepted status, no wrong statement shown, 4 of 8 claims leave out a condition and the check does not see it. Never call them unseen again. **S8-B is closed, 2026-12-29, as completed experimentation, not as successful validation of answers** (`data/benchmark/s8b/closure/`): r7.3 with `qwen3:4b-instruct` is the development architecture; 0 of 4 pass; never give one combined accuracy; never run either P03 version again; C112 is for S8-C; C108, C110, C111 and C113 are deferred; a thermal stopping policy is needed before long Phase 6 runs (the hottest sensor reached 93 °C, its component and limits are not known). **Temporal corrections built offline 2026-12-29, no model run, awaiting review** (C91, C92, C109, F58, F59; packet `data/notes/phase5_pre_integration_packet.md`): eligibility revision 2 is `src/retrieve/validity.py` (`s1-validity-2`), a second instance of the frozen `eligibility.py`; a draft for comments is never eligible (`data/graph/regulatory_status.jsonl`), a temporary provision ends at its own date with its extensions (`data/parsed/temporary_validity.jsonl`); index 2 in `data/index/v2/` (4,995 entries, no new embedding); `query_guard.py` refuses a comparison whose periods were not all read; `search_v2.py`, `evidence_v2.py` and `scope_notes.jsonl` carry it on. The review accepted them on 2026-12-29. **S8-C built offline 2026-12-29, awaiting review** (F60 to F62, C112, C114, C116, C117; packet `data/notes/phase5_s8c_packet.md`). One interface: `src/generate/component.py` (`s8c-generation-1`), question in, one of eight outcomes out (`answered`, `partial`, `insufficient_evidence`, `no_usable_statement`, `unsupported_question`, `invalid_model_output`, `runtime_failure`, `safety_interruption`); **a technical outcome never says that the circulars lack something**. It uses index revision 3 (`data/index/v3/`, 4,997 entries; 11442 and 11949 embedded in one approved run), `search_v3.py`, `range_guard.py` (a range with an unread end is refused, C114), `status_layer.py` (temporary provisions, drafts, scope notes, beside the unchanged generation input), `model_view6.py` (notes only; a question that touches none of these gets the r7.3 request to the letter), `evidence_extract2.py` and `answer_build6.py` (quoted passages for each part, period and group; never raise a status). Prompt, schema and claim checks are those of r7.3. `runtime.py`: the local model is off by default, takes one request, and has never run; **product code may not import a `benchmark_` module** (`benchmark_runtime_parts.py` hands the safety functions in). The checks are no semantic verifier: `material_omission` is always `not_checked`. **S8-C accepted by the review, 2026-12-29**, with `no_usable_statement` and with skipping the model when no admissible evidence can support the answer; skipped questions stay in the evaluation denominators. **The 76 documents were read by two agents, independently (62 agreements, 14 disagreements), and the review accepted the reconciled register, 2026-12-29** (`data/notes/temporal_review/acceptance-record.md`; agents, not a person). **S9 built offline and accepted by the review, 2026-12-29** (F63 to F65, C118 to C121; packet `data/notes/phase5_s9_packet.md`, record `data/notes/s9.1/acceptance-record.md`; the 630 invented questions used stand-ins and validate no model). Its entry is `src/pipeline.py` (`s9-pipeline-1`): `Pipeline.load(NAME, runtime).ask(question, reference_date=...)`. **For real models use only `src/pipeline2.py`, below.** NAME is a configuration of `pipeline.yaml` (`src/pipeline_config.py`); there is no default, and an unknown, wrong or unavailable one is refused. Every question leaves a local trace with all twelve stages (`src/trace.py`, `data/traces/`, not in Git, never sent anywhere; it holds the question as asked). Register revision 2 is `data/parsed/temporary_validity_v2.jsonl` (35 rows: 11 confirmed ends enforced, 22 **qualified**, 2 recorded). **Qualified means: the passage stays eligible, its validity is not settled or concerns a period that is over, and evidence, statement check and answer say so. Never give it an end date.** Index revision 4 is `data/index/v4/` (4,998 entries; three approved embeddings, no further one is approved). `component2.py` (`s9-generation-2`) replaces `component.py`, which stays frozen: `skip` names why the model was not asked, and skipped questions stay in every denominator. **Never edit `config.yaml` (frozen with r6-infra, C121), `component.py`, `search_v3.py`, `answer_build6.py` or index 3; the S9 versions are second instances.** **Thermal guard, trace privacy and the frozen smoke test built offline 2026-12-29, awaiting review** (F66 to F68, C122 to C126; packet `data/notes/phase5_thermal_readiness_packet.md`). **The entry for real models is `src/pipeline2.py`** (`s91-pipeline-2`): `Pipeline.load(NAME, harness=None, purpose="interactive")`, the same answers with a heat guard around encoder, reranker and generator. It refuses while `operations.yaml` has `status: proposed`; **only the review may approve the numbers** (approval names their hash). The hot sensor is what Lenovo's firmware calls the CPU sensor (`data/notes/s9.1/thermal-report.md`); a jump to exactly 48 °C means that it does not answer. The graphics card is switched off when idle and is then `asleep`, not missing. The offline tests alone heat the computer to 93 °C: never run them beside a real model. After a stop `data/runtime/THERMAL_STOP.json` blocks every start: **never remove it without a decision of the review.** A stop is a `safety_interruption`, never missing evidence. Traces (`src/trace2.py`): `development` and `evaluation` keep the question, `interactive` (the default) keeps its hash only, `debugging` needs its switch. **An evaluation must read `applicable_rule_support`, not `supports_applicable_rule`** (C122). Smoke test: `src/generate/benchmark_smoke.py`, four questions frozen in `data/benchmark/s9.1/smoke/`; any change of code in `src/` breaks that freeze. No real model has run in the pipeline. **The review rejected the proposed thermal numbers and set `thermal-policy-2`, 2026-12-30** (processor sensor: 90 °C at once, 85 °C for 60 s; card: 85 °C, 80 °C for 30 s; start at 70 and 65 °C or less). They are chosen by the project, not certified by a maker. **Never loosen them because a workload does not finish.** **The active guarded path is `src/pipeline4.py` (`s94-pipeline-4`): it reads the question first, answers what the parser sends back without loading anything, also while a thermal stop waits, and checks the stop, the approval, the computer and the heat before it reads the index (F72, C134; `data/notes/phase5_s1_readiness.md`).** `src/pipeline3.py` stays as its accepted predecessor. **`src/pipeline2.py` is protected, was changed in place by mistake and is restored (C131); it can load no real model. Naming a file as the path to use is never permission to edit it.** (F69 to F71, C127 to C132; `data/notes/phase5_smoke_readiness.md`, `phase5_s1_only.md`): `thermal2.py` writes temperatures by stage; **`src/model_gate.py` locks every real model outside the running guard, also for the baseline, the index builders and the benchmark runners**, so Phase 6 needs a guarded way for them; evidence whose time is not settled has the role `unresolved_applicability_evidence` (`evidence_v5.py`, `status_layer3.py`, `model_view8.py`, `answer_build8.py`, `component4.py`) and never supports an applicable rule. A scheme with several dated actions (4845, 5073) keeps its support, with a condition, while one of them was open: `settled_through` is no end date (C132). The supervised smoke runner is `src/generate/benchmark_smoke2.py` with the same four questions (`data/benchmark/s9.2/smoke/`, freeze `4b70d913…`): each question needs the project owner's own words that they are present (`presence/S<n>.json`; **never write that file without them**), and the next one needs their approval. Their overlap with the evaluation set has not been assessed. Reading the index alone heats the processor to 93 °C, so let it cool after `Pipeline.load`. **A genuine thermal stop of 30 December, 12:18, is waiting (`data/runtime/THERMAL_STOP.json`): never remove, rename or go round it. S2 to S4 are suspended. S1 alone has a runner, `src/generate/benchmark_s1.py` (`data/benchmark/s9.4/smoke-s1/`, freeze `4d020027…`): without index and model. **It ran once on 30 December 2026, after the owner's own words, and is never run again** (`smoke-s1/assessment.md`): all 11 checks hold, and the answer does not meet one frozen reader point as worded, which a person has to judge. Reading the index under the guard would, as measured, cause a new stop: an open blocker for S2 to S4.** `benchmark_smoke2.py` and its freeze name the earlier files and refuse now. **S1 accepted 2026-12-30** (`data/notes/s9.4/acceptance-record.md`; one frozen point unmet as written, human validation pending). **A plan to run S2 to S4 and Phase 6 on a Linux machine awaits review** (`data/notes/phase5_migration_plan.md`, F74): nothing is rented, transferred or implemented. Transfer bytes, never through Git (line ends, frozen hashes); encoder and reranker stay on the CPU; the laptop's limits and stop file do not move. **Migration decided in part, evaluation runs designed, 2026-12-30, awaiting review** (`data/notes/s9.5/migration-decisions.md`, `data/notes/phase5_evaluation_design.md`, F75, F76): the parity check is a condition of every remote run; all headline rows run on one verified machine and all give answers; results of two machines are never pooled. The amounts are not approved. **Rows 2 and 3 are identical at the snapshot (the same 1,001 entries), so a zero in row 3 says nothing about the graph.** Proposed, not approved: one plain answer contract for rows 1 to 5, a diagnostic without the graph, row 1b over all 9,479 chunks (2,534 new vectors). Real question ids name the category and never go to the machine that runs the system. **Before Phase 6:** the smoke test. `run_eval.py` is not built. Retrieval and reranking settings live only in `config.yaml` `retrieve:` (`src/retrieve/settings.py`). Plan: `data/notes/phase5_architecture_plan.md`; scoring: `evaluator_requirements.md` R12–R22 |
| 6 | Run all ablations, fill the table | not started |
| 7 | Streamlit demo, README, writeup | not started |

Baseline comes **before** the eval set so the first evaluation can run
immediately and produce the shocking bad number.

**Run phases 0–7 on `pilot_40.csv` first** (§4) before the full 281, and the
full 281 before the wider NBFC corpus. 40 era-stratified documents are enough
to find every problem in the pipeline, and fixing them at that scale takes an
afternoon instead of a week.

### Phase 3 isolation rule

`src/baseline/` imports **nothing** from the rest of the project: not
`src/parse/`, `src/graph/`, `src/retrieve/`, `src/eval/`, `src/index/` or
`src/generate/`, and not any package added later. Its HTML handling is
duplicated on purpose. If the baseline inherited any of the temporal work, the
headline staleness number would be measuring our own fixes and the whole
ablation table would be worthless.

Enforced by `tests/test_baseline_naivety.py`.

- **Imports:** it AST-scans every module in `src/baseline/` against an
  allow-list, so only `src.baseline` itself may be imported. It catches
  relative forms (`from .. import parse`), dynamic loading, and string paths to
  other project code or to `data/parsed|graph|eval|index|traces`. The checker
  is tested on synthetic code, and on a scratch copy of the baseline with one
  forbidden import added (C37).
- **Payload:** every row of `data/baseline/` and `data/baseline_live/` must be
  exactly `{doc_id, chunk_ix, text}`.
- **Naivety:** both indexes **must** return the repealed 2022 digital-lending
  guidelines when asked for the current rules. A baseline that gets that right
  is not naive enough, and the advantage must be found and removed.

### After changing a parser, rebuild everything below it

```
build_documents, build_live_documents   (src.parse)
  → build_commencement                  (src.parse)
  → chunk (src.parse), extract_relations (src.graph)
  → build_relationships                 (src.graph)
  → build_graph, coverage               (src.graph)
  → build_withdrawals                   (src.graph)
build_live_documents → build_live_chunks (src.parse)
  → build_questions                     (src.eval)
chunk, build_live_chunks, build_commencement
  → build_provision_spans               (src.parse)
  → build_units                         (src.index)
  → build_search_entries                (src.index)
  → gold_reachability                   (src.eval)
build_search_entries
  → embed --run --approved-bulk-run    (src.index; only texts not yet cached)
  → build_index --build, verify_index  (src.index; the Qdrant store is gitignored)
build_documents, chunk, build_live_chunks
  → build_regulatory_status (src.graph), build_temporary_validity, build_scope_notes (src.parse)
  → measure_temporal_status            (src.parse; the review list)
build_index, build_regulatory_status, build_temporary_validity
  → build_index_v2, build_index_v2 --qdrant   (src.index; index revision 2)
  → build_index_v3, build_index_v3 --qdrant   (src.index; index revision 3, used by S8-C; a new cut needs an approved embedding)
build_index_v3, build_regulatory_status
  → build_validity_sources, build_temporary_validity_v2   (src.parse)
  → build_index_v4, build_index_v4 --qdrant   (src.index; index revision 4, used by the pipeline)
```

Skipping a step left 2,006 chunks contradicting their own documents while every
test passed (C17). `tests/test_rebuild_consistency.py` now catches this, a
stale `coverage.csv` (C33), and a stale `provision_spans.jsonl` or `units.jsonl` (S2). Run the
suites one by one with `python -m tests.<name>`; there is no pytest. None of
this touches the Phase 3 index, which has its own chunks. S5 retrieval
(`src/retrieve/search.py`) only reads this chain, including the embedding cache and
the Qdrant store, and writes nothing. After any rebuild, rerun `tests.test_search`,
whose real-data part also checks the store is unchanged and compares dense ranking with
`numpy_search`. After changing `config.yaml`, rerun `tests.test_settings`. S7 reranking (`src/retrieve/rerank.py`) reads only the S5 result and writes
nothing; after a rebuild or a change to `retrieve.rerank`, rerun `tests.test_rerank`. S6 annotation reads the graph files and
the registry and writes nothing; after a graph rebuild, a registry change (`build_source_quality --check`)
or a change to `retrieve.annotate`, rerun `tests.test_annotate`. S8-A evidence preparation reads S5/S7
results, their S6 annotation and the parsed chunks (scope) and writes nothing; after any of those changes,
or a change to `retrieve.evidence`, rerun `tests.test_evidence`. After changing `generation_input.py`, `compact.py` or the S8-B harness, rerun `tests.test_compact`. After changing those, `scope.py`, `scope_label.py` or `model_view.py`, rerun `tests.test_scope_label`, `tests.test_model_view`, `tests.test_benchmark_views` and `tests.test_benchmark_runner` (also after changing `record_names.py` or `benchmark_runner.py`), and `tests.test_scope`, `tests.test_corrections` and `tests.test_benchmark_r5` (also after changing `relation_label.py` or `evidence_validation.py`), and `tests.test_benchmark_8b` after changing the runner or `BG.chat`; after changing the scope reader, `model_view4.py`, `answer_contract.py`, `claim_check.py` or `answer_build.py`, rerun `tests.test_model_view4`, `tests.test_claim_check`, `tests.test_preserved_outputs`, `tests.test_answer_contract`, `tests.test_answer_build` and `tests.test_benchmark_r6` (r5 uses `scope_v2`, never edit it); a new field in the generation input must be given a place in `model_view.LEDGER`, or rendering fails. After changing the loader, the r6 runner or the assessment form, rerun `tests.test_case_loader`, `tests.test_benchmark_runner_r6`, `tests.test_benchmark_assessment` and `tests.test_r6_infrastructure`. For r7: `tests.test_claim_check2`, `test_answer_contract3`, `test_model_view5`, `test_evidence_extract`, `test_answer_build2`, `test_benchmark_r7` and `test_r7_freeze`; for r7.1 also `test_answer_build3` and `test_benchmark_runner_r71`; for r7.2 `test_claim_check3`, `test_answer_build4`, `test_benchmark_runner_r72` and `test_r72_freeze`; for r7.3 `test_claim_check4`, `test_benchmark_runner_r73` and `test_r73_freeze`; `data/benchmark/s8b/r7/run_guard/suites.sh` runs all suites that need neither a model nor gold data (C101). For revision 2 of eligibility: `test_regulatory_status`, `test_temporary_validity`, `test_validity`, `test_query_guard`, `test_validity_pipeline` and `test_scope_notes`, and `--check` of each new builder. For S8-C: `test_range_guard`, `test_validity_pipeline_v3`, `test_evidence_extract2`, `test_answer_build6`, `test_status_layer` and `test_component`, one after the other (those that use index 3 share a store that takes a file lock), and `build_index_v3 --check`. For S9: `test_temporary_validity_v2`, `test_index_v4`, `test_open_validity`, `test_component2`, `test_pipeline_config`, `test_trace` and `test_pipeline`, and `--check` of `build_validity_sources`, `build_temporary_validity_v2` and `build_index_v4`. For the guard, traces and smoke test: `test_thermal`, `test_thermal_sources`, `test_operations`, `test_trace2`, `test_pipeline2`, `test_4845`, `test_evidence_roles`, `test_thermal_policy`, `test_model_gate`, `test_pipeline3`, `test_dated_actions`, `test_recovery`, `test_deadlines`, `test_pipeline4`, `test_s1_only` and `test_smoke2` (since the restoration of `pipeline2.py`, `test_model_gate`, `test_smoke2`, `test_evidence_roles` and `test_pipeline2` describe earlier states in part; `test_operations` and `test_smoke` check the state of 29 December and fail by design since the new policy). **Run Python through `bash tests/offline/guarded.sh LABEL ...`** (no model, no network, no evaluation file); `bash tests/offline/selection.sh` runs the whole offline selection, and `tests/offline/README.md` says what is not in it and why. **`tests.test_rerank` and `tests.test_benchmark_rerank` load the real reranker**; where models are forbidden use `test_rerank --synthetic` and leave the other's scorer section out (C90). The S8-B harness never runs in a suite: it loads a 9 GB model and is started by hand, only after its `preflight` passes. Test output is UTF-8 (`tests/__init__.py`, C66).

### Keep `data/notes/corrections.md` running

Every bug found, with symptom, how it was found, root cause, fix and affected
documents. One hundred and thirty-four entries so far, including retractions of previously
reported findings. When the README is written, a "things I got wrong" section
will be more persuasive than any results table — and the entries are the
evidence that the numbers elsewhere were actually checked.

---

## 15. Known pitfalls

**Date confusion.** The most likely thing to silently break results. See §9.

**Clause boundaries are absent from 47% of the corpus. This is quantified, not
a worry.**

`<p class="head">` — the clause-heading markup everything downstream depends on
— was introduced in **2012**. Exactly one document before 2012 has any.

| Era | n | has `p.head` |
|---|---:|---:|
| 1998–2003 | 28 | **0** |
| 2004–2007 | 38 | **0** |
| 2008–2011 | 65 | **1** |
| 2012–2015 | 88 | 81 |
| 2016–2019 | 28 | 28 |
| 2020–2025 | 34 | 34 |

So chunking has **three confidence tiers**, and no attempt is made to force one
strategy:

| `boundary_confidence` | docs | strategy | `chunk_granularity` | `clause_ref` |
|---|---:|---|---|---|
| `structural` | 144 | clause-level on `p.head` | `"clause"` | populated |
| `detected` | 66 | regex boundaries at strict | `"clause"` | detected number |
| `none` | 65 | paragraph windows | `"paragraph"` | `null` |

The regex detector recovers **52.7%** of documents lacking the markup (69 of
131). Read that against the same detector's **65.3%** on documents that *do*
have the markup — **81% relative recovery**. The detector's ceiling is not
100%, so 52.7% against 100% would understate it.

### The short-document floor

The Tier A shortfall was tested, not assumed. Strict failures cluster short,
monotonically: 0% pass below 1k chars, 20% at 1–2k, rising to **96% above 16k**.
Median body length is 17,752 chars for passes against 5,066 for failures.

A short circular has no clause structure because it **is** one instruction.
Below **2,000 characters** the whole document becomes one chunk with
`chunk_granularity: "document"` and `short_document: true`, and it must **not**
be counted as a boundary-detection failure. 36 documents fall below the floor.

Excluding those, genuine detection failures are **48 of 275 (17.5%)** — not the
47% the raw markup gap implies.

**Partial amendments.** When a circular changes only clause 3(b) of an older
one, the rest of the older circular is still valid. Clause-level chunking
handles this — but only if clause boundaries are detected correctly, which per
the table above is impossible for pre-2012 documents by markup alone. This is
the hardest case in the project. **Where it can't be cracked, document it as a
known limitation rather than pretending it works.** Documented limitations read
as maturity; silent failures read as carelessness.

**PDF-only pages.** 6 documents (first counted as 8) are content-free shells whose entire body is a
PDF link (`'Notifications ( 375 kb ) Statement 3: Asset Quality'`). They are
listed in `data/lists/excluded.csv` and the parser must reject them. **Do not
chase the linked PDFs** — that reopens the OCR problem RBI was chosen to avoid
(§3). Note that a file-size test cannot find them: RBI's nav chrome is ~100 KB,
so every page is 105–383 KB regardless of content. Test **extracted body
length**, not file size.

**Scope creep.** The temptation to add more document types is constant. Two
topics done rigorously beats ten done shallowly.

**Filter-after-rank.** Covered in §7. Worth repeating because it's an easy
mistake with quiet consequences.

**Noise in the NBFC corpus.** Sanctions-list updates and reporting-format
circulars make dull test questions and pad the corpus. Filter for circulars
that set numbers.

---

## 16. Conventions

- Save **raw HTML**, not just extracted text — repeal banners live in the markup
  and are easier to find by structure than by wording
- Cache every fetch; never re-download while iterating on the parser
- `data/raw/` is gitignored (hundreds of MB). What else stays out of Git, and why, is in
  section 5 of `data/notes/project-checkpoint.md`
- Every claim in the README traces to a number in `results/ablation_table.md`
- Keep `data/notes/log.md` updated as you go — which searches were run with
  which settings, how many results each gave, what was dropped and why
- Add a disclaimer in the app and README: research project, not legal or
  financial advice

---

## 17. Target resume line

> **Time-aware regulation assistant** — Built a question-answering system over
> N RBI circulars (2015–2026) that tracks how rules supersede each other over
> time. Automatically extracted rule-replacement relationships from circular
> text and validated them against RBI's official withdrawal list of 9,445
> circulars, achieving X% precision. Built a 250-question evaluation set. Cut
> outdated answers from A% to B% and raised point-in-time accuracy from C% to
> D% through date-filtered retrieval and graph-based pruning.

Every number must trace to a table in the repo.
