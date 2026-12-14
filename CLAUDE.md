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
- **50.2%** of the circulars RBI's own repeal annexes name as repealed appear
  nowhere in it

Where sources disagree, record both and flag it — never silently pick one.
Relationship records carry `source_disagreement`
(`absent_from_official_list` / `conflicting_replacement`). Full numbers in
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
list**: 254 of 574 annex-linked repeals name circulars that appear nowhere in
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
  → hybrid search (BM25 + dense embeddings) on what survives
  → cross-encoder rerank top 30 → top 5
  → prune superseded chunks using the graph (but remember what was pruned)
  → generate answer with citations + "what changed" note
```

**The filter-before-rank ordering is not optional.** If you rank first and
filter after, the top results fill with old versions and there's nothing left.

---

## 8. Data schemas

### Document record (`data/parsed/documents.jsonl`)
```json
{
  "id": 12848,
  "url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12848&Mode=0",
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

A null `issue_date` is correct when the page has none (8 documents). Never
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

When `chunk_granularity` is `"paragraph"`, `clause_ref` is `null` — do not
invent one. **All downstream metrics report across all three confidence
values.** If `detected` performs close to `structural`, say so: a regex
recovering most of the value of absent markup is a result worth stating.

`effective_to` is `null` while valid, filled in when something supersedes it.
Those two dates define the validity window — the date filter is a range check
against them.

Note `effective_from` on the chunk, not the document. Same document, different
paragraphs, different start dates.

### Supersession graph (`data/graph/supersession.json`)

Directed graph. A → B means B replaced A. A rule is **currently in force** if
nothing points away from it (it's a leaf). Use `networkx`. Do not use a graph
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
   does "with immediate effect" and "from the date of its issue".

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
- Dual-calendar headers: `August 13, 2001 Shravana 22, ,1923(S)` (doc 456).
- `"dated <date>"` in the body is a cross-reference to a *different* circular.
  Anchor any such rule to the start of a paragraph, or it will silently take
  the wrong document's date (this bit docs 7, 8 and 229).

Log all dates per document with the rule that found each one
(`issue_date_source`), so a wrong date is traceable. Hand-check 20 before
trusting the pipeline.

---

## 10. Supersession extraction

**Four sources, measured separately. Never report one blended number.**

| # | Source | Mechanism | Precision | Era reach |
|---|---|---|---|---|
| 1 | `annex_link` | `Id=` hyperlinks in a repeal annex table on the **superseding** doc | near-100% | 2008+ only |
| 2 | `banner_link` | repeal banner on the **superseded** doc links forward | near-100% | rare (2 docs) |
| 3 | `prose` | regex + LLM over phrasings | measured, low | all eras |
| 4 | `list` | official withdrawal list | status only — **no edges** | all eras |

Sources 1 and 2 hand you a document id and need no text parsing. **The
interesting finding is that the easy method has an era ceiling**: annex links
reach zero documents before 2008, so the eras where prose extraction is least
reliable are exactly the eras where nothing else is available. Report coverage
and precision **per source and per era**, because that shape is the result.

Prose is still two passes:

1. **Rule-based** — regex over known phrasings. Cheap, catches most.
2. **LLM pass** — structured JSON on whatever the regex missed. Must return
   `null` when unsure rather than guessing.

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

### Test set: ~250 questions

| Group | Count | Tests |
|---|---|---|
| Trap questions | 80 | Current-rule questions where a near-identical old version exists |
| Point-in-time | 60 | "What was the rule on 15 March 2021?" |
| Diff questions | 40 | "What changed about X since 2019?" |
| Control | 50 | Normal questions, no temporal conflict — checks nothing broke |
| Unanswerable | 20 | Plausible but not in the corpus — should refuse |

**Build them from the graph.** Every "B replaced A on date D" edge
automatically yields one trap question, one point-in-time question, and one
diff question. LLM drafts them, human verifies each. Verification is fast
because the answer is already known from the graph.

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

One change per row. Re-run all 250 questions each time.

---

## 12. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Scraping | `requests` + `BeautifulSoup` | Plain HTML, nothing fancy needed |
| Vector store | **Qdrant** | Range filtering on payload is first-class, not an afterthought |
| Keyword search | BM25 (via Qdrant sparse vectors or `rank_bm25`) | Notice numbers are exact strings that dense search handles badly |
| Embeddings | `BAAI/bge-m3` | Strong, multilingual, handles long context |
| Reranker | `BAAI/bge-reranker-v2-m3` | Cross-encoder over top 30 |
| Graph | `networkx` | A graph DB is overkill here |
| LLM | `Qwen2.5-14B-Instruct` via Ollama or vLLM | Runs locally, follows citation instructions reliably |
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

| Phase | Work | Status |
|---|---|---|
| 0 | Corpus collection | **done** — 281 documents, 6 excluded as PDF shells |
| 1 | HTML parsing, dates, mutable/immutable, chunking | **done** — 8,046 chunks, 3 confidence tiers |
| 2 | Supersession extraction, 4 sources measured separately | **done** — 646 relationships |
| 3 | Naive RAG baseline (deliberately date-blind) | **done** — 6,270 chunks, naivety test passes |
| 4 | Evaluation set — 250 questions | ← current — **blocked on §6 item A**: corpus has no live document to contrast against |
| 5 | Temporal retrieval, graph pruning, query parsing | |
| 6 | Run all ablations, fill the table | |
| 7 | Streamlit demo, README, writeup | |

Baseline comes **before** the eval set so the first evaluation can run
immediately and produce the shocking bad number.

**Run phases 0–7 on `pilot_40.csv` first** (§4) before the full 281, and the
full 281 before the wider NBFC corpus. 40 era-stratified documents are enough
to find every problem in the pipeline, and fixing them at that scale takes an
afternoon instead of a week.

### Phase 3 isolation rule

`src/baseline/` imports **nothing** from `src/parse/`, `src/graph/`,
`src/retrieve/` or `src/eval/`. Its HTML handling is duplicated on purpose. If
the baseline inherited any of the temporal work, the headline staleness number
would be measuring our own fixes and the whole ablation table would be
worthless.

Enforced by `tests/test_baseline_naivety.py`, which AST-scans every module in
`src/baseline/` for forbidden imports, checks the vector payload carries no
date/status/supersession field, and asserts the baseline **does** return the
repealed 2022 digital-lending guidelines when asked for the current rules. A
baseline that gets that right is not naive enough and the advantage must be
found and removed.

### Keep `data/notes/corrections.md` running

Every bug found, with symptom, how it was found, root cause, fix and affected
documents. Nine entries so far, including two retractions of previously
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

**PDF-only pages.** 8 documents are content-free shells whose entire body is a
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
- `data/raw/` is gitignored (hundreds of MB); everything else is committed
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
