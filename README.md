# Time-Aware RBI Regulation Assistant

A question-answering system over RBI circulars that knows every rule has a
lifespan. It answers *"what is the rule now"*, *"what was the rule on 15 March
2021"*, and *"what changed"* — and refuses to hand back a rule that stopped
being true three years ago.

> **Status: paused in Phase 5 (31 December 2026).** The corpus, the supersession
> graph and the evaluation set are prepared. The time-aware pipeline is built and
> tested offline, but has not yet run from start to end with real models. No
> evaluation has been run, so the table below is empty. See the
> [checkpoint](data/notes/project-checkpoint.md).

---

## Headline result

| Configuration | Staleness ↓ | Recall@5 ↑ | Point-in-time ↑ |
|---|---|---|---|
| Vanilla RAG, no date awareness | — | — | — |
| + date metadata filter | — | — | — |
| + supersession graph pruning | — | — | — |
| + cross-encoder reranker | — | — | — |
| + temporal query parsing | — | — | — |

**Staleness rate** — how often the system cites a superseded rule as if it were
current — is the metric this project is built around. One change per row, all
200 evaluation questions re-run for each.

---

## Why this is hard

RBI consolidated its rulebook on 28 November 2025: circular `RBI/2025-26/100`
withdrew **9,445 circulars** and folded ~3,809 of them into 244 Master
Directions. A second round in July 2026 replaced another 628.

Two facts make naive retrieval fail badly:

1. **Repealed circulars are removed from RBI's search index.** They still live
   at their direct URLs, but no search will find them. Search gives you today's
   documents only — the historical corpus has to be reached through the
   withdrawal list.
2. **Master Directions are edited in place.** When a rule changes, the page is
   rewritten and stamped "updated as on &lt;date&gt;"; the old text is gone. Only
   **circulars** are immutable, so only circulars give you a timeline.

So the corpus is built on circulars, and Master Directions are used only as the
current-state endpoint and as a source of replacement mappings.

## How it works

**Ingestion** — circular HTML → parse (text, three dates, reference numbers,
repeal banners) → chunk at *clause* level → extract supersession relationships
(regex pass, then an LLM pass on the remainder) → build a `networkx`
supersession graph → store chunks with validity windows.

**Query time** — question + as-of date → parse intent (`current` /
`point_in_time` / `diff`) → **filter by validity window first** → hybrid search
(BM25 + dense) on what survives → cross-encoder rerank 30 → 5 → prune
superseded chunks via the graph, remembering what was pruned → answer with
citations and a "what changed" note.

Filtering before ranking is the load-bearing decision. Rank first and the top
results fill with old versions.

## Validation

Supersession relationships extracted from circular text are scored against
RBI's **official withdrawal list of 9,445 circulars** — precision and recall
against a real answer key rather than a hand-checked sample of 100. See
[`data/graph/validation_report.md`](data/graph/validation_report.md).

## Evaluation set

200 questions: 37 trap questions (current-rule questions with a similar withdrawn
version in the corpus), 43 control, 50 point-in-time, 30 what-changed, 15 historical
replacement and 25 unanswerable. A further 15 rest on an inferred link from a
withdrawn circular to a live one and are scored separately. Every quotation and date
is checked by machine. A person has decided on the
first thirty trap questions. Three of them turned out to compare housing finance
companies with rules for other NBFCs, a different group of companies rather than an
older rule, and are now controls. The other questions have not had a human review.

## Stack

Everything runs locally on open models: `requests` + `BeautifulSoup`, Qdrant
(range filtering on payload is first-class), BM25, `BAAI/bge-m3`,
`BAAI/bge-reranker-v2-m3`, `networkx`, `Qwen2.5-14B-Instruct` via Ollama,
Langfuse for tracing, Streamlit for the demo.

## Demo

A date slider at the top of the page. Ask a question, drag the slider back to
2022, get a different answer with different citations and a note on what
changed in between.

![demo](results/figures/demo.gif)

## Layout

```
data/lists/     official withdrawal lists + replacement map (the ground truth)
data/parsed/    documents.jsonl, chunks.jsonl
data/graph/     supersession.json + validation report
data/eval/      the 200 + 15 questions, one run file per ablation config
src/collect/    fetch by ID (cached, rate-limited), ID extraction, list parsing
src/parse/      HTML to document record, three-dates logic, clause chunking
src/graph/      relation extraction, graph build, validation
src/index/      embeddings, Qdrant collection
src/retrieve/   query parsing, filter -> hybrid -> rerank, graph pruning
src/generate/   answer synthesis + prompts
src/eval/       question generation, metrics, ablation runner
app/            Streamlit demo
```

`data/raw/` (saved HTML, hundreds of MB) is gitignored. Raw HTML is kept
locally rather than text alone — repeal banners live in the markup and are
easier to find by structure than by wording.

## Setup

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Scraping runs with a 1.5 s delay between requests and caches everything on
first fetch.

---

## Disclaimer

Research and portfolio project. **Not legal or financial advice.** Output may
be incomplete or wrong; verify against the original circulars on rbi.org.in
before relying on anything here.
