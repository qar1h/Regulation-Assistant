# Phase 5: temporal retrieval, architecture and implementation plan

Date: 2026-12-22. **Planning only.** No source code, data, question, schema, test, index or
documentation was changed. This is the only new file. No evaluation and no index build was run, and
no model or document was downloaded.

Every statement about the repository carries one of these labels:

| Label | Meaning |
|---|---|
| **[Verified]** | Read in the repository or counted from its data during this investigation |
| **[Incomplete]** | Exists, but does not yet do what its name or docstring says |
| **[Proposed]** | Part of this plan; nothing has been built |
| **[Not supported]** | Cannot be done with the corpus we hold |
| **[Estimate]** | A number that has to be measured before it is relied on |

Terms explained once:

- **Dense retrieval**: compares meaning, using vectors from the embedding model `BAAI/bge-m3`.
- **BM25**: keyword scoring. It rewards rare exact words, such as `DOR.STR.REC.19/21.07.001/2025-26`,
  that dense retrieval handles badly.
- **Reranker (cross-encoder)**: `BAAI/bge-reranker-v2-m3`. It reads the question and one passage together
  and scores how well the passage answers. It is slower than the first-stage retrievers and more accurate.
- **RRF (reciprocal rank fusion)**: merges two ranked lists by rank position, not by raw score. It needs no
  calibration between retrievers.
- **Eligible**: a retrieval unit that the date filter admits for the requested date under the run's
  configuration. *(Amended 2026-12-23, S8-B brief §1: eligibility is a filter decision, never a legal
  finding that a provision is in force; no answer may present it as one.)*
- **Ledger**: the record of every candidate that was excluded, and why. Nothing is dropped without an entry.
- **Ablation**: running the system several times, adding one change per run, so that each improvement can
  be attributed to one change.

---

## 1. Executive summary

1. **Retrieval, indexing, answer generation and scoring do not exist yet.** The nine modules in
   `src/retrieve`, `src/index`, `src/generate`, plus `src/eval/metrics.py` and `src/eval/run_eval.py`, are
   docstrings with `TODO`s **[Verified]**. What Phase 5 can reuse is the data layer, which is in good shape:
   - every date, status, mutability and relationship field it needs is present and tested
   - all 14 test suites pass **[Verified]**
2. **The heart of Phase 5 is a precomputed validity window for each retrieval unit**, built from five
   sources [Proposed]:
   - the chunk's start date
   - the mutable-text rule
   - the first withdrawal date
   - (in one ablation row) graph closures
   - a new provision overlay

   The search applies that window as a filter, so nothing invalid is ever ranked. Every excluded unit gets
   a reason in a ledger.
3. **A date filter alone cannot settle point-in-time questions.** Most corpus documents were withdrawn on
   28 November 2025, so on any date from 2016 to 2025, 160 to 200 withdrawn documents are all "in force"
   together, older editions included **[Verified, measured for this plan]**. Example: the 2015 bank-finance
   master circular (75 per cent) and the 2022 one (50 per cent) are both eligible in 2023, and no closing
   relationship links them. Only 61 relationships may close a document. So the system must:
   - order and disclose coexisting editions
   - never silently prefer one by inference
4. **All 62 mutable withdrawn documents (4,202 chunks, half the withdrawn chunks) can never be eligible on
   any date.** Their text is dated to the September 2026 fetch, which is after every withdrawal
   **[Verified]**. This is the §3 rule working as designed. No dated gold answer depends on them (only
   HIST-08 and HIST-11, which are undated) **[Verified]**. Recommendation: keep the rule.
5. **The corpus has a hole between 28 November 2025 and 12 September 2026, and it is worse than
   empty.**
   - The documents withdrawn on 28 November 2025 cannot apply in that period, which includes 12382,
     12514, 12848, 12179, 12256, 8679 and the bank-finance master circulars.
   - The 13 live Directions hold only their 12 September 2026 text.
   - But the 50 documents withdrawn only on 31 July 2026 stay eligible until then, mostly NBFC supervision
     and prudential-norms texts from 1998 to 2024. Among them is **7086** (March 2012, gold-jewellery
     lending). On any date from 28 November 2025 to 30 July 2026 it is the only eligible gold-loan text.
     Its rule had been changed by 8679 in 2014, and no relationship links the two **[Verified]**.

   A plain date filter would therefore answer a March 2026 gold-loan question from 2012. The plan adds a
   **snapshot-gap guard**: in that window, rule answers are refused with reason `snapshot_gap` unless the
   question is about one of the July-round documents themselves (decision D17). **[Not supported]**:
   filling the window needs the archived versions (F6), which are not parsed.
6. **12179 Annex 3.1(d) needs a unit smaller than a chunk.** The plan adds a *provision overlay*: a derived
   file of located provision spans, each with its own date. It reuses the exact C35 regular expression, and
   the chunk files are not changed. Where a span cannot be located safely, the chunk is flagged and its
   default date stands for (a) to (c) only, with a caveat; item (d)'s date is never applied to them.
7. **Graph closure happens before ranking, not after reranking** as `CLAUDE.md` §7 draws it. Pruning after
   the top 30 recreates the filter-after-rank failure. Only `closes_superseded` edges close a document.
   Amendments attach warnings and pull the amending text in. They never delete.
8. **Answers are checked by deterministic rules after generation:**
   - every claim cites a card
   - every number appears in the card it cites
   - commencement dates come only from a card's stated date
   - "repealed" or "no longer applies" needs a ledger basis

   A failed check means one regeneration, then a partial answer or a refusal.
9. **The environment is not ready for the later stages** **[Verified]**:
   - Qwen2.5-14B-Instruct is not pulled; Ollama has `qwen3:8b` only.
   - The reranker is not cached.
   - `qdrant-client`, `rank-bm25` and `langfuse` are not installed, and there is no Docker.
   - torch is CPU-only, on 32 GB RAM and a 4 GB GTX 1650 Ti.

   Each of these is a decision for you, listed in §11.
10. **No embedding cache exists.** `src/index/embed.py` is a stub. The baseline vectors are for different
    chunks, so none can be reused. A cache keyed by a hash of the text cuts the work from 9,479 chunks to
    6,782 distinct texts **[Verified]**. The model window must rise from the baseline's 512 tokens, because
    967 chunks are longer than that (the longest is 1,471) **[Verified]**.
11. **The ablation table needs two more rows to stay "one change per row"** [Proposed]:
    - *1b*: the new pipeline with every temporal feature off
    - *6*: the temporal answer contract
12. **Recommended first task (S1): the eligibility module and a gold-reachability check.** It needs no
    model, index or download. It shows whether every gold passage of the 200 questions survives the filter
    on its own date, or is excluded for the right reason.

---

## 2. Verified current repository state

### 2.1 Git and tests

- **Branch and commits:** branch `main`, one commit (`ef1e82a`, "phases 0-3").
- **Working tree:**
  - 34 tracked files modified and 32 untracked entries. All Phase 4 work is uncommitted.
  - Nothing is staged **[Verified]**.
- **Test suites:** all 14 pass, run one by one with `python -m tests.<name>` (there is no pytest)
  **[Verified]**. Two suites needed care:
  - **`test_null_rates`** writes `data/notes/null_audit.csv`, so it was run with that output redirected to
    a scratch file. The output was byte-identical to the committed file.
  - **`test_baseline_naivety`** loads `BAAI/bge-m3` from the local cache. It was run with Hugging Face set
    to offline.
- **Nothing changed:** SHA-256 sums of the project files before and after the run were identical.

### 2.2 What exists for retrieval, generation and scoring

| Module | State | What it actually contains |
|---|---|---|
| `src/retrieve/query_parser.py` | **[Incomplete]** stub | Docstring: intents, "UI slider overrides the text" |
| `src/retrieve/search.py` | **[Incomplete]** stub | Docstring: filter, hybrid, rerank; the validity test `effective_from <= D AND (effective_to IS NULL OR effective_to > D)` |
| `src/retrieve/prune.py` | **[Incomplete]** stub | Docstring: prune *retrieved* chunks and remember them |
| `src/index/build_index.py` | **[Incomplete]** stub | Docstring payload includes `supersedes`, `superseded_by` |
| `src/index/embed.py` | **[Incomplete]** stub | Docstring promises a text-hash cache; **none exists** |
| `src/generate/answer.py`, `prompts.py` | **[Incomplete]** stubs | Citation and refusal intent only |
| `src/eval/metrics.py`, `run_eval.py` | **[Incomplete]** stubs | Say 250 questions and 20 refusals (now 200 and 25) |
| `app/streamlit_app.py` | **[Incomplete]** stub | Phase 7 |
| `src/eval/build_questions.py` | **[Verified]** working | `PROVISION_START`, `provision_starts()`, `Corpus.in_provision()` (C35). Reusable, see §5 |
| `src/graph/build_graph.py` | **[Verified]** working | `load_graph()`, `replacement_chain()` (follows only `closes_superseded`) |
| `src/parse/chunk.py` | **[Verified]** working | `core_text()` removes part overlap; `_effective_for()` reads only `overrides`, never proximity |
| `src/graph/refs.py` | **[Verified]** working | `instrument_key`, `page_identity`. Use for reference matching in queries |

### 2.3 Data available to Phase 5 [Verified]

| Artefact | Rows | Fields Phase 5 depends on |
|---|---:|---|
| `data/parsed/chunks.jsonl` | 8,478 (275 docs) | `effective_from`, `effective_from_source`, `effective_from_status`, `effective_to` (null on all), `status`, `mutable`, `text_as_of`, `boundary_confidence`, `chunk_granularity`, `clause_ref`, `clause_number`, `part_index`/`n_parts`/`overlap_chars`, `content_incomplete`, `supersedes` (empty on all), `superseded_by` (null on all) |
| `data/parsed/live_chunks.jsonl` | 1,001 (13 docs) | Same fields, plus `fetched_on`, `last_updated_on`. All `structural`, `mutable`, `text_as_of` 2026-09-12, `effective_from` 2025-11-28 (3 chunks 2026-02-13) |
| `data/parsed/documents.jsonl` | 281 | `status` (withdrawn 272, unknown 9), `mutable` (62 true), `text_as_of`, `update_history`, `excluded` (6 PDF shells), `content_incomplete` (12030, 12550), `url`, `rbi_ref`, `dept_ref`, `title` |
| `data/parsed/commencement.jsonl` (+ live) | 275 + 13 | `default_effective_from`, `effective_date_status`, `overrides` (only 12848), `dated_mentions` (137 in 61 docs), `commencement_complex` (229, 12179, 12256, 12567, 12721), `restated_effective_from` |
| `data/parsed/withdrawals.jsonl` | 281 | `events`, `withdrawn_on` (null for 11 multi-instrument pages), `fully_withdrawn_on`, `earlier_replacement` (15), `cannot_apply_from` (already folds in 6 stated closures) |
| `data/graph/relationships.jsonl`, `supersession.json` | 676 edges, 465 nodes | `relation_type`, `scope`, `attribution`, `closes_superseded` (61: dates stated 9, assumed 15, publication date unknown 37, all from 12669), `closing_date` (9), `provision`, `date_basis` |
| `data/eval/questions.jsonl` | 200 | `category`, `as_of_date` (null for diff, replacement, refusal), `evidence[]` (by document id and quotation, **not chunk id**), `historical_comparison`, `stale_risk`, `source_defects` (TRAP-19 only), `refusal_code`, `rule_state_on_date` |

Chunk-level facts that drive the design **[Verified]**:

- Only **2 chunks** carry a commencement override: `12848::clau-7` (para 6, 2025-11-01) and
  `12848::clau-18` (para 17, 2025-06-15).
- **239 chunks** in documents 7, 8, 228, 231 and 1330 have `effective_from: null`.
- **7 chunks** (2659, 6892, 8706) have `status: unknown`, but all 281 documents have withdrawal events.
  Status must come from `withdrawals.jsonl`, not from the chunk.
- **12179::clau-9** is `structural`, holds items a) to d) of Annex 3.1 inline, and carries `effective_from`
  2022-10-01.
- **Duplicate texts:** 9,479 chunks hold 6,782 distinct texts. 1,182 texts recur across documents
  (3,825 chunks, mostly editions reprinting paragraphs). None is shared verbatim between a live and a
  withdrawn chunk.
- **Length with the bge-m3 tokenizer:**

  | median | 95th percentile | max | over 512 tokens | over 1,024 tokens | total |
  |---:|---:|---:|---:|---:|---:|
  | 89 | 721 | 1,471 | 967 | 24 | 1,707,006 |

### 2.4 Measurements made for this plan

These came from throwaway scripts in a scratch directory, reading only.

**Documents eligible on a date** (approximation of the proposed rule): start date ≤ D, mutable text not
newer than D, before the first withdrawal and before any stated closure.

| Date | Eligible docs | Chunks | Title families with more than one eligible doc |
|---|---:|---:|---:|
| 2003-06-01 | 18 | 458 | 5 |
| 2010-06-01 | 78 | 1,978 | 15 |
| 2016-06-01 | 163 | 3,616 | 28 |
| 2019-06-01 | 175 | 3,651 | 29 |
| 2023-06-01 | 193 | 3,825 | 30 |
| 2025-10-01 | 203 | 3,959 | 31 |
| 2026-09-12 | 0 withdrawn (13 live) | 1,001 | 0 |

**Mutable withdrawn documents:**

- There are 62, with `text_as_of` of 2026-09-06 or 2026-09-07.
- Their `cannot_apply_from` is 2025-11-28 for 58 and 2026-07-31 for 4.
- **None has a window in which it is eligible.**
- Their latest update stamps run from 2002 to 2025.

**Gold evidence of the 200 questions:**

- **In mutable withdrawn documents:** only HIST-08 (1113) and HIST-11 (12669), both undated.
- **Live answers:** all 94 are in current-rule questions dated 2026-09-12, which equals live `text_as_of`.
- **Archived versions:** no point-in-time question needs them.

### 2.5 The baseline and its isolation [Verified]

- **`src/baseline/naive_rag.py`:**
  - flat 1,000-character windows with 100 overlap
  - dense cosine over an in-memory matrix, `max_seq_length = 512`
  - payload `{doc_id, chunk_ix, text}`
  - writes to `data/baseline/` (6,270 rows)
- **`src/baseline/naive_rag_live.py`:** imports only from `naive_rag` and writes `data/baseline_live/`
  (7,877 rows).
- **What `tests/test_baseline_naivety.py` checks:**
  - **Imports:** AST-scans `src/baseline/` for imports of `src.parse`, `src.graph`, `src.retrieve` or
    `src.eval` (and their relative forms).
  - **Naivety:** that 12382 surfaces for "current digital lending rules". In today's run it was at rank 2.
  - **Payload:** the first ~500 rows of `data/baseline/chunks.jsonl` for temporal keys.
- **Two gaps Phase 5 must close before adding code** [Proposed]:
  - The forbidden list does not include `src.index` or `src.generate`, or any new package. A Phase 5
    module placed there could be imported by the baseline without the test noticing.
  - The payload check does not read `data/baseline_live/`.

### 2.6 Environment [Verified]

| Need | State |
|---|---|
| `BAAI/bge-m3` | In the local Hugging Face cache |
| `BAAI/bge-reranker-v2-m3` | **Not cached**; needs a download (about 2.3 GB) [Estimate] |
| `qwen2.5:14b-instruct` (config) | **Not pulled**. Ollama has `qwen3:8b`, `qwen2.5vl:3b`, `qwen2.5vl:7b` |
| `qdrant-client`, `rank-bm25`, `langfuse`, `streamlit`, `ollama` (Python) | Not installed. `requirements.txt` lists them as comments |
| Qdrant server, Docker | No Docker, nothing on port 6333 |
| torch | 2.14.0, CPU-only build (`cuda False`) |
| Hardware | i9-10885H 8 cores / 16 threads, 31.7 GB RAM, GTX 1650 Ti 4 GB, 144 GB free |

### 2.7 Documentation that conflicts with the implementation (not edited)

| Where | Says | Actually |
|---|---|---|
| `CLAUDE.md` §17 | "Built a 250-question evaluation set" | 200 + 15 inferred |
| `CLAUDE.md` §8 chunk example | `"chunk_id": "12848::para-6"`, `"supersedes": [12382]` | The id is `12848::clau-7`. `supersedes` is empty and `superseded_by` null on every chunk, on purpose (F11) |
| `CLAUDE.md` §7, `src/retrieve/prune.py` | Graph pruning after reranking | Must be before ranking, or closed documents take ranking slots (§4.F) |
| `CLAUDE.md` §3 | The mutable rule | Correct, but does not state its consequence: all 62 mutable withdrawn documents are never eligible |
| `CLAUDE.md` §11 "Recall@5 — right chunk" | Chunk-level gold | Gold is a document id plus a quotation (Phase 4 investigation §13) |
| `CLAUDE.md` §12 | Qdrant, Langfuse in the stack | Neither installed; Langfuse needs a server (Docker absent) |
| `config.yaml` | `project.topic: digital_lending` | The digital-lending pilot is retired (§4) |
| `config.yaml` | `chunk.max_chars: 2000` | The chunker splits at 4,000 |
| `config.yaml` | `dates.default_as_of: today` | Should be the snapshot date, 2026-09-12 (§4.A) |
| `config.yaml` | `supersession.llm_fallback: true` | The LLM pass was never built |
| `config.yaml` | `llm: qwen2.5:14b-instruct` | Not pulled |
| `src/retrieve/query_parser.py` | "UI date slider overrides whatever the text says" | Silently overriding a stated date conflicts with the no-invented-date rule (§4.A) |
| `src/index/build_index.py` | Payload carries `supersedes`, `superseded_by` | Copying edges to chunks is ruled out by F11 |
| `src/eval/metrics.py` | "Staleness is judged against the graph" | R1, R2, R7 and R8 judge by passage labels |
| `run_eval.py`, `answer.py`, `metrics.py`, `results/ablation_table.md` | "250 questions", "20 unanswerable" | 200 main, 25 unanswerable |
| `PROJECT_HANDOFF.md` | 3 test suites, 11 corrections, F1–F7, 123/158 mutability, ~150/68/61 tiers, 80 traps, pytest | 14 suites, C1–C36, F1–F16, 62/219, 144/66/65, 37 traps; no pytest. It says `CLAUDE.md` wins |

### 2.8 Reuse or build

| Need | Reuse | Build |
|---|---|---|
| Unit dates | `chunks.jsonl`, `live_chunks.jsonl` (`effective_from`, override, status) | Validity window per unit (S1) |
| Document status by date | `withdrawals.jsonl` events | First-withdrawal rule for the 11 multi-instrument pages |
| Mutable rule | `mutable`, `text_as_of` | — |
| Closures | `relationships.jsonl`, `closes_superseded`, `date_basis`, `load_graph()` | Closure index by superseded id and date (S6) |
| Provision dates | `PROVISION_START`, `provision_starts()`, `in_provision()` logic | Provision overlay file and sub-units (S2) |
| Text without overlap | `core_text()` | — |
| Reference matching | `src/graph/refs.py` | Query-side reference extraction (S3) |
| Embeddings | `bge-m3` in the cache | Cache keyed by text hash, index (S4) |
| Keyword search | — | BM25 with a reference-preserving tokenizer (S5) |
| Rerank, generate, verify, trace | — | All (S7 to S9) |

---

## 3. Proposed end-to-end architecture

```mermaid
flowchart TD
    Q[Question + optional UI date] --> P[A. Query understanding<br/>intent, as-of date or window,<br/>named documents, references, entity type]
    P -->|date missing for a past question,<br/>or outside the corpus| R0[Refuse or ask for a date]
    P --> F[B. Eligibility filter<br/>precomputed validity window per unit<br/>+ provision overlay + graph closure]
    F -->|eligible units only| H[D. Hybrid retrieval<br/>dense top 50 + BM25 top 50<br/>+ forced exact-reference hits]
    F -->|excluded units, with reasons| L[(Ledger)]
    L --> CS[Complement search<br/>same query over excluded units<br/>context only, never ranked with eligible]
    H --> U[RRF fusion, duplicate collapse<br/>top 30]
    U --> RR[E. Reranker top 30 to top 5–8]
    RR --> AN[F/G. Annotation<br/>amended-after, coexisting editions,<br/>entity scope, source quality, conflicts]
    AN --> S{Sufficiency gate}
    CS --> S
    S -->|no adequate eligible evidence| RF[H. Refusal with reason code<br/>and what the ledger shows]
    S --> G[H. Generation<br/>evidence cards + ledger summary<br/>Qwen2.5-14B, JSON output]
    G --> V[Verifier<br/>citations, numbers, dates,<br/>repeal claims, conflicts]
    V -->|fails twice| PA[Partial answer or refusal]
    V --> OUT[Answer, citations,<br/>as-of statement, change note, limits]
    P -.-> T[(Trace)]
    F -.-> T
    H -.-> T
    RR -.-> T
    G -.-> T
    V -.-> T
```

Two rules hold the structure together:

1. **Nothing that fails the validity window is ever ranked alongside eligible text.** Excluded units are
   searched separately (the complement search), and only to explain things like "the 2022 guidelines on
   this were replaced on 8 May 2025". They reach the generator as labelled context, never as citable
   current evidence.
2. **Validity is computed once, offline, per unit and per configuration.** At query time it is a range
   condition on two integer fields. The complicated reasoning is testable as a pure function before any
   model is involved.

---

## 4. The pipeline stages in detail

### A. Query understanding [Proposed]

**Output: a `QueryPlan`.**

```json
{
  "intent": "current | point_in_time | what_changed | relationship",
  "as_of": "2022-05-01",
  "as_of_window": ["2022-05-01", "2022-05-31"],
  "compare": {"from": "2015-07-01", "to": "2026-09-12", "anchor": "documents|dates"},
  "date_source": "default_snapshot | explicit_text | ui | resolved_document | none",
  "date_granularity": "day | month | year | financial_year",
  "named_documents": [12848],
  "named_paragraphs": [{"document_id": 12848, "para": "6"}],
  "references": ["DOR.STR.REC.19/21.07.001/2025-26"],
  "entity_types": ["NBFC"],
  "wants_official_link": true,
  "plan_issues": ["ui_date_conflicts_with_text_date"]
}
```

**Intents.** These are the three you named, plus `relationship` for "which circular replaced X", which has
15 questions. `relationship` routes to a graph lookup first. It is not a fourth temporal mode.

**Rule-based first, measured, no LLM in the loop for dates.** Dates are exactly where a language model
invents plausible values.

- **Explicit day:** "on 15 March 2021", "1 May 2022", "2025-10-02", "October 22 , 2009" (§9 traps). Reuse
  the project's date parsing: day-first for dotted dates, and the typo map.
- **Month or year:** "in March 2021" or "in 2019" becomes a **window**, not a day. The filter is evaluated
  at both ends of the window. If the eligible set changes inside it, the answer is split ("until 30
  September ... from 1 October ..."). Picking the first day would be inventing a date.
- **Financial year:** "FY22" or "2021-22" becomes 1 April 2021 to 31 March 2022.
- **Document-anchored:** "before the 2025 Directions" or "the 2015 master circular" resolves through
  titles and `refs.py`, and `date_source` becomes `resolved_document`. If two documents match, the plan
  records an ambiguity, and the answer names both or asks.
- **Current:** "now", "current", "today", "present", or no date with present tense.

**Default date for a current question: the snapshot date, 2026-09-12, not the wall-clock date.** Every
live text is as of 12 September 2026. Saying "as of today" would claim knowledge of three later months.
Every current answer states "as of 12 September 2026, the date our copy was taken".

**Missing, ambiguous and unsupported dates.**

| Case | Behaviour |
|---|---|
| Past tense or "then" with no date ("What was the limit before?") | Ask for a date or refuse. Never default to the snapshot |
| Date before the earliest effective date in the corpus (1998) | Refuse: outside the corpus |
| Date between 2025-11-28 and 2026-09-11 | Snapshot-gap guard (§1.5, D17): refuse rule answers with `snapshot_gap`. Never answer from the live text, and not from the July-round leftovers such as 7086, unless the question names that document |
| Date after the snapshot and up to today | ~~Answer from the snapshot, saying later amendments are not captured~~ **Superseded (S3 final review, S5):** an explicit date after the snapshot is unsupported. It is kept as written and not searched; S5 marks its segment `after_snapshot`. Only "today" asked after the snapshot is snapshot-bound: searched at the snapshot and never presented as verified for the day asked |
| Future date | Refuse; no rule can be known yet |
| UI slider date ≠ date in the text | The text wins. The answer says which date it used. Recorded in `plan_issues`. This replaces the stub's "slider overrides" rule |

**Diff questions.**

- **Event window** ("in November 2001"): compare the day before the window with its last day, and
  retrieve units whose start date falls inside it. Amending circulars often state both values, like 480
  for DIFF-01.
- ~~**"Since 2019":** 2019-01-01 to the snapshot.~~ **Superseded at S3 (2026-12-23):** a missing
  comparison side is never filled in. "Since 2019" is an open-ended comparison whose one side is
  the whole year 2019 (`Comparison.open_ended`); the later side stays absent (corrections C44).
  **Refined at the S3 final review (2026-12-23):** present or present-perfect "since" wording
  ("What has changed since 2019?", "How have the rules changed since April 2021?") implies the
  present. It becomes a two-sided comparison: the from side keeps its full precision, and the to
  side is `SNAPSHOT_DATE` with `Comparison.to_implied_present` and the `implied_present_endpoint`
  issue. It is never described as explicitly supplied, and `current_after_snapshot` is disclosed
  when the reference date is later. Simple past ("What changed since 2019?"), past perfect, "from",
  and a side ending on or after the snapshot stay open ended. Two-sided wording with only one side
  written ("Compare the 2019 rules with ...") asks for the missing side
  (`comparison_endpoint_missing`).
  **Corrected at S5 (2026-12-23, C48):**
  - Simple past ("What changed since 2019?") implies the present too, like present perfect.
    Past perfect ("What had changed since 2019?") stays open ended unless a historical endpoint
    is given.
  - In a two-sided change question, "the current rules" (or requirements, norms, limits) is a
    present side.
  - A "today" side read after the snapshot follows the standalone "today" policy. The side is
    `SNAPSHOT_DATE` with `to_snapshot_bound`, and `to_requested_date` keeps the requested day,
    with its `after_snapshot` or `future` limit.
  - "Current account", "current assets" and other such terms are not time expressions.
- **Document-anchored** ("2015 one versus 2025 one"): compare the two resolved documents.
- **No anchor at all:** timeline mode. Search every unit whose window intersects the corpus span. Each
  card shows its window. The answer is a dated sequence, with the uncertainty that the editions carry
  (R5).

**Official-link questions.** "Which document did RBI name as the replacement" (UNA-20, refuse) is not the
same as "which live document appears to continue" (inferred set, answer labelled as inference). ~~The parser
sets `wants_official_link` from wording such as "RBI named", "officially" or "replaced by".~~ **Narrowed at
the S3 final review (C45):** three requests are kept apart. Identifying a replacement ("which circular
replaced X", "replaced by") is the `relationship` intent and sets no flag. `wants_official_link` is set only
when the question asks whether RBI itself documented it ("officially", "did RBI name", "according to RBI",
"explicitly stated", "withdrawal list"). `wants_source_link` is set for a link, URL or source page. Every
replacement the answer states must be supported by a graph edge or quoted text, flag or no flag.

**Guarding against overfitting.** The parser is developed against hand-written phrasings, not the 200
questions. ~~It is then *measured* on the 200 against `category` and `as_of_date` and reported as its own
number (S3).~~ **Moved to Phase 6 (S3 final review):** the parser is not run on the 200 questions at S3.
The Phase 6 evaluator measures it once, independently of retrieval and generation, and it is not tuned on
them (`evaluator_requirements.md` R11).

### B. Temporal eligibility filter [Proposed]

Each retrieval unit gets one validity window per configuration, `[valid_from, valid_until)`, stored as
integer day numbers. The query condition is `valid_from_day ≤ D < valid_until_day`, where a missing
`valid_until` means open-ended. Rules, in the order they are recorded:

| # | Rule | Field(s) | Exclusion reason in the ledger |
|---|---|---|---|
| 1 | Document excluded (6 PDF shells) | `documents.excluded` | `excluded_pdf_shell` |
| 2 | Page holds only an introduction and a PDF link (12030, 12550) | `content_incomplete` | `content_incomplete` |
| 3 | No start date | `effective_from` null (239 chunks) | `start_date_unknown`. **Never treated as valid** |
| 4 | Not yet in force | `effective_from > D` | `not_yet_in_force` (with the date and the commencement sentence) |
| 5 | We hold later text | `mutable` and `D < text_as_of` | `text_newer_than_date` |
| 6 | Withdrawn | `D ≥` first `events[].withdrawn_on` | `withdrawn` (date, circular). For the 11 multi-instrument pages, `partially_withdrawn_uncertain` between the first and last date |
| 7 | Closed by a replacement (graph rows only) | `closes_superseded` edge with date ≤ D | `replaced_by` (id, date, `date_basis`) |
| 8 | Provision overlay (§5) | Located span with its own date | `provision_not_yet` or `provision_start_unknown` |

Notes:

- **Status comes from withdrawal events, not from `chunks.status`.** Seven chunks say `unknown`, but their
  documents have dated withdrawal events.
- **`cannot_apply_from` already contains six stated graph closures.** The date-filter row must use the
  first withdrawal date, not `cannot_apply_from`. Otherwise the graph enters the ablation row before its
  own row.
- **Mutable windows:**
  - a live Direction has window `[2026-09-12, open)`
  - a mutable withdrawn document has an empty window
- **Retrospective dates (229) are kept and flagged `retrospective`.** On dates between the effective date
  and the issue date, the answer must say the rule was applied backwards.
- **`effective_from_status` travels with the unit to the answer stage.** Values:
  - **`stated`**: a date may be presented as fact
  - **`assumed_issue_date` or `restated`**: "issued on X; it states no start date"
  - **`multiple`**: list the dates
  - **`publication_date_unknown`**: "effective on publication, date not shown"

  This is what keeps an assumed date from being presented as fact (F10, R4).
- **`chunk_granularity` and `boundary_confidence` do not decide eligibility.** They are payload for
  annotation (a `paragraph` or `document` unit cannot be partly masked) and for the tier and era
  reporting that §11 requires.

**Why precompute.** The rules involve five files. As a pure function they can be tested on named cases.
At query time they become one range filter that any store can apply before ranking. Changing a rule
changes payload only, never embeddings.

### C. Provision-specific commencement dates

See §5.

### D. Hybrid retrieval [Proposed]

**Store.**

- **Dense search:** Qdrant in **local embedded mode** (`QdrantClient(path=...)`). No server or Docker is
  needed, payload range filters are native, and 9,500 points are well within its range.
- **Correctness check:** a NumPy brute-force search with the same boolean mask is kept as the test oracle.
  Qdrant's filtered results must equal it exactly. *(S3: "exactly" means the same eligible ids in the
  same order, with scores within 1e-5 and only near-ties, also within 1e-5, allowed to swap. Qdrant
  scores in float32, the reference in float64. `tests/test_index.py`, and on the full index
  `src/index/verify_index.py`.)*

**BM25 in process, not Qdrant sparse vectors** (decision D7).

- 9,500 short units score in milliseconds.
- ~~IDF is computed once over the whole corpus, and scores are taken only over eligible ids.~~
  **Superseded at S4 (2026-12-22):** candidate selection **and** the scoring statistics (IDF, average
  document length, document count) come from the eligible `SearchEntry` set for the date and
  configuration. A corpus-wide IDF would let text that cannot be shown on that date, including the
  4,469 never-eligible units and the cut spans, change the scores of the text that can.
- The tokenizer protects:
  - **References:** department references, `RBI/2025-26/36`, notification numbers, normalised with
    `refs.instrument_key`.
  - **Paragraph labels:** "para 3.1(d)" becomes one token, `3.1(d)`.
  - **Quantities:** `₹1 crore`, `50 per cent` (also `percent` and `%`), `90 days`. Numbers stay attached
    to their units.

**Starting values. Proposed defaults; every one is tuned on the development set, not the 200 questions.**

| Parameter | Start | Why |
|---|---:|---|
| Dense candidates | 50 | The eligible set on a historical date is 450–4,000 units; 50 gives recall headroom |
| BM25 candidates | 50 | Same |
| RRF constant k | 60 | The usual default; not sensitive at this scale |
| Fused list passed to the reranker | 30 | `config.yaml` and `CLAUDE.md` |
| Final evidence | 5, up to 8 | 8 when several distinct paragraphs pass the reranker threshold. R3 (TRAP-22) needs three limits from three paragraphs |
| bge-m3 window | 1,536 tokens | Longest unit 1,471. The baseline's 512 would truncate 967 units |

**Exact references.** If the plan names a document, a paragraph or a reference, those units are
**force-included** in the fused pool, if eligible. If the named document is not eligible on D, the ledger
records why, and the answer says so. A named paragraph is a direct lookup by
(`document_id`, `clause_number` or `clause_ref`), not a similarity search.

**Duplicates.**

- **Same text, several documents:** after fusion, units with the same normalised text hash collapse into
  one candidate. Its representative is the eligible unit with the latest `effective_from`, and the rest
  are kept as `also_in`. There are 1,182 such texts, mostly editions; the answer can cite the latest and
  mention the others.
- **S4 constraint on the above (decided 2026-12-22):** identical texts share a vector, never an
  evidence identity. Each `SearchEntry` keeps its own citation, provenance and windows; 572 entries
  reuse another entry's text. Exact-text grouping may happen during candidate preparation or
  reranking, not only for display, and identical text may be reranked once, provided every eligible
  entry in the group keeps its own source identity and validity record. Regulatory sources are never
  merged.
- **Long clauses split into parts:** parts of one clause that both reach the top 30 are merged with
  `core_text()`, so overlap is not shown twice.

**When one retriever returns nothing useful.** RRF treats an empty list as no votes. The other retriever's
ranking stands. No answer is produced when *both* are weak: that is the sufficiency gate's job (H), not
the fusion's. The trace records each retriever's top score, so "dense found it, BM25 did not" is visible.

### E. Reranking [Proposed]

**Where:** after fusion and duplicate collapse, over the eligible top 30.

**Input:** the question, plus each unit's text with a short header:

```
[Reserve Bank of India (Housing Finance Companies) Directions, 2025 | 58. D. Loan to Value (LTV) Ratio for housing loans]
<unit text>
```

**The header carries the title and clause label only, not dates or status.**

- The title is what tells "Commercial Banks" from "Housing Finance Companies" from "Urban Co-operative
  Banks". That is the main defence against similar rules for different company types.
- Dates and status are left out on purpose. Temporal correctness belongs to the filter, and a reranker
  shown dates can learn a recency habit that hides filter bugs.

**`max_length`: 1,024** [Estimate of cost: 30 pairs × ~700 tokens on CPU, tens of seconds per query;
measure in S7].

**Handling the hard cases.**

| Case | Handled by |
|---|---|
| Similar wording from different periods | The filter has already removed the other periods. Coexisting editions that remain are grouped (`edition_group` from normalised title and series) and **ordered** newest-eligible-first. If their numbers differ they are marked `conflict`, never dropped |
| Similar rules for different company types | The title in the header. Plus `entity_scope` (from the document title and, for the live Directions, the applicability paragraph) compared with the query's `entity_types`: a mismatch is **annotated**, never filtered |
| Different paragraphs of the same document | Kept as separate candidates. If two survive, both are cited; R3 needs that |
| Exact numbers and dates | Forced inclusion (D) plus the verifier (H). A cross-encoder can score "50 per cent" and "75 per cent" passages almost equally, so number correctness is checked after generation, not trusted to the reranker |

**The reranker does not make retrieval temporally correct.** It is placed after the filter, and its
ablation row measures relevance only.

### F. Supersession graph pruning

See §6. In short: closure is part of the eligibility filter (rule 7), applied before ranking. Amendments
annotate. Nothing is discarded without a ledger entry. *(2026-12-23: closure before ranking replaces
post-retrieval pruning entirely; the unused stub `src/retrieve/prune.py` was removed, S8-A cleanup.)*

### G. Evidence and source-quality handling

See §6.

### H. Answer generation and refusal [Proposed]

**Sufficiency gate, before the model is called.** Refuse when there is no eligible unit after retrieval.

*(Amended 2026-12-23, S8-B brief §1: the reranker-score threshold τ that stood here is removed
permanently, with no replacement threshold. Sufficiency before generation is structural only
(S8-A `s8-evidence-1`, `semantic_sufficiency: not_assessed`); no stage reads a score as evidence.)*

Then the **refusal reason is derived from the ledger and the complement search**, not guessed:

| What the ledger and complement search show | Refusal code (same vocabulary as the dataset) | Stated to the user |
|---|---|---|
| Relevant units excluded as `content_incomplete` | `text_only_in_pdf` | The document's rules are only in a PDF we do not read |
| Relevant unit with `start_date_unknown`, or the question asks for a start date whose basis is not `stated` | `effective_date_unknown` | The document states no start date |
| Relevant units excluded as `text_newer_than_date` | `earlier_text_not_held` | We hold only later text of this document |
| Current question; relevant units all withdrawn; no live match | `current_rule_outside_corpus` | A withdrawn circular said X; it was withdrawn on D; we hold no current text |
| Relationship question; several candidate edges, none closing | `ambiguous_relationship` | |
| `wants_official_link` and no graph edge | `no_official_mapping` | RBI publishes no such mapping (F8) |
| As-of date in the snapshot gap (D17) | `snapshot_gap` (system-side; not in the dataset vocabulary) | We hold no text as it stood on that date |

**Evidence cards.** Each selected unit becomes a card with an id (`E1` …):

```
E2  Scale Based Regulation (SBR): A Revised Regulatory Framework for NBFCs
    RBI ref: …  Dept ref: …  Issued 2021-10-22  URL: …
    Clause: Annex 3.1(d) Ceiling on IPO Funding   [unit: 12179::clau-9#3.1(d)]
    Eligible on the requested date (date filter, not a legal finding) — start 2022-04-01, stated for this provision:
      "The instructions relating to ceiling on IPO funding given vide para 3.1(d) of the Annex
       shall come into effect from April 01, 2022.")
    Later: withdrawn 2025-11-28 (DOR.RRC.REC.302/33-01-010/2025-26)
    Flags: —
    Text: "d) Ceiling on IPO Funding – There shall be a ceiling of ₹1 crore per borrower …"
```

The ledger reaches the model as a short **excluded-but-relevant** list, the complement search's top hits
with their reasons. It is marked "context, not evidence of the current rule".

**Output contract: JSON.**

```json
{
  "outcome": "answer | partial | refuse",
  "as_of_statement": "As of 12 September 2026 (our copy of the live Directions).",
  "claims": [{"text": "...", "evidence": ["E1"], "support": "direct | secondary"}],
  "historical_note": [{"text": "...", "evidence": ["X3"], "period": ["2022-04-01", "2025-11-28"]}],
  "conflicts_disclosed": ["..."],
  "limitations": ["The document states no start date; it was issued on ..."],
  "refusal_code": null
}
```

**Prompt rules,** kept in `src/generate/prompts.py` so prompt changes can be compared one at a time:

1. **Citations:** every factual sentence cites at least one card. A current answer cites only cards that
   are in force on the date.
2. **Historical material:** older or excluded material goes only in `historical_note`, with its period.
   Current and historical rules are never mixed in one claim.
3. **Commencement dates:** state one only when the card's basis is "stated". Otherwise say the issue date
   and that no start date is stated. Never take a date from a sentence inside a passage (R4).
4. **Repeal and abolition:** never say a rule was repealed, abolished or no longer applies unless a card
   or the ledger records a withdrawal or a closing replacement for that document. Silence and the
   existence of a newer document are not evidence (TRAP-06, F12).
5. **Conflicts:** cards marked `conflict` or carrying a source-quality flag must be disclosed, not
   reconciled.
6. **Company groups:** a card whose company group differs from the question's is not evidence for the
   question's group (F16, R1).
7. **Direct and secondary support:** "direct" means the card is the instrument that sets the rule.
   "Secondary" means it restates or relies on it, for example 11925 stating the HFC 12 per cent as an
   eligibility condition, or a master circular reprinting a Direction.

**Verifier, after the model answers. Deterministic and testable without a model.**

| Check | Rule |
|---|---|
| V1 citations exist | Every claim cites at least one existing card id |
| V2 numbers grounded | Every number, percentage, ₹ amount and day or month count in a claim appears, after normalisation, in a cited card's text |
| V3 dates grounded | A commencement date in a claim equals a cited card's start date with basis `stated` |
| V4 no unsupported repeal | Repeal and abolition words need a ledger or graph basis for the same document |
| V5 current only from current | Claims outside `historical_note` cite only cards in force on the date |
| V6 conflicts disclosed | A `conflict` or source-quality flag on a cited card needs a disclosure |
| V7 refusal coherent | `refuse` has a code; `answer` has claims |

If any check fails: regenerate once, showing the failures. If it fails again, drop the unverified claims
and return `partial` with the verified claims, or `refuse` if none remain.

**Model.**

- **Which model:** Qwen2.5-14B-Instruct through Ollama, with JSON output and temperature 0.
- **Not pulled yet:** pulling it is a download of about 9 GB, Q4 [Estimate], and needs your approval.
- **Throughput risk:** with 4 GB of VRAM most of the model runs on the CPU [Estimate: a few tokens per
  second]. S8 starts with a measured benchmark before any run is planned around it.
- **Caching:** generations are keyed by (model, prompt hash), so ablation rows with identical evidence do
  not regenerate.

---

## 5. Provision-specific dates and mixed-provision chunks

### The case

```
2021-10-22  12179 issued (SBR framework)
2022-04-01  Annex 3.1(d) IPO ceiling in force   <- covering letter para 4, "shall come into effect"
2022-10-01  rest of the framework, incl. 3.1(a)-(c)   <- "These guidelines shall be effective from"
2025-11-28  withdrawn

chunk 12179::clau-9  =  3.1 heading + a) NOF + b) NPA + c) Board + d) IPO ceiling   effective_from 2022-10-01
```

A single chunk date is wrong for one of its parts on every day between 1 April and 30 September 2022.

| Date | 3.1(a)–(c) | 3.1(d) | Chunk date alone says |
|---|---|---|---|
| 2022-03-01 | not in force | not in force | not eligible ✓ |
| 2022-05-01 | not in force | **in force** | not eligible ✗ (PIT-30 would fail) |
| 2023-01-01 | in force | in force | eligible ✓ |

Changing the chunk date to 2022-04-01 would make (a) to (c) wrong for six months. That is the change
`CLAUDE.md` forbids.

### Design: a provision overlay of located spans [Proposed]

1. **Find provision dates with the existing precise rule.**
   - Move `PROVISION_START` and `provision_starts()` unchanged from `src/eval/build_questions.py` to a new
     `src/parse/provisions.py`, and have the builder import them from there. The retriever must not import
     from `src/eval`: the system under test would then share code with its examiner.
   - The move is proven by rebuilding the questions byte for byte and by `test_questions` passing its 121
     checks.
   - Over the 288 commencement records it finds one provision date, 12179 para 3.1(d), as C35 found.
   - The ten "with effect from" or "applicable" false positives in C35 stay excluded, because the regex is
     not widened.
2. **Find provisions excluded from the default with no date of their own.** These come from the
   commencement sentences already parsed:
   - 12567 "other than paragraph 2C(a)"
   - 12721 "except item I(f)(ii) of the enclosed Annex"
   - 12256 "subject to stipulations as at paragraphs 5.3 and 9.3"
   - 229 "paragraphs 2(1) and 2(6) ... immediately", where 229 has no issue date

   They get `effective_from: null` with reason `provision_start_unknown`. They are not eligible as
   in-force text on any date.
3. **Locate each provision inside a chunk, or decline.** This generalises the position logic of
   `Corpus.in_provision()` from "is this quotation inside" to "where does the span start and end". A span
   is created only when all four hold:
   - the document is Tier A (`boundary_confidence` `structural`), as §9 requires for overrides
   - the chunk's clause number equals the provision's number
   - the item marker (`d) ` or `(d) `) occurs exactly once after the clause heading
   - the span ends at the next marker of the same form or at the end of the chunk

   Otherwise the result is `undetermined`.
4. **Write a derived file, `data/parsed/provision_spans.jsonl`.** Each row: `chunk_id`, `provision`,
   `start_char`, `end_char`, `effective_from` (or null), `status` (`stated_for_this_provision` or
   `start_unknown`), `sentence`, `placement` (`located` or `undetermined`).
   - `chunks.jsonl` is not changed.
   - The file joins the rebuild chain after `build_commencement` and `chunk`, and
     `test_rebuild_consistency` regenerates it.
5. **Turn located spans into retrieval sub-units.** Unit id `12179::clau-9#3.1(d)`, the span's text, its
   own validity window, `parent_chunk_id`. The parent keeps its default window.
   - **Before 2022-04-01:** neither is eligible.
   - **2022-04-01 to 2022-09-30:** the sub-unit is eligible and the parent is not, so only item (d) can be
     cited. (a) to (c) cannot leak in.
   - **From 2022-10-01:** both are eligible. Duplicate collapse keeps the parent and replaces the span
     inside it with a pointer to the sub-unit's card, so the text is not shown twice.
   - **A provision whose date is *later* than its parent's,** or unknown (12567 2C(a)): the parent is
     eligible but rendered with the span **masked**: `[item 2C(a): its start date is not stated; not shown
     as in force]`. The ledger records the masked span.
6. **When placement is `undetermined`.** No sub-unit is made. The parent chunk keeps its default window,
   and every card from it carries the flag `contains_provision_with_own_date` with the sentence. The
   generator must then:
   - not state a start date for the affected provision
   - say the document dates that item separately

   On dates where the provision and default dates disagree, the parent goes to the ledger with
   `provision_date_unlocated`, so a refusal can explain itself. Nothing is guessed.
7. **Tier B documents (229).** No span is ever attempted. Each card from the document carries
   `commencement_scoped_unapplied` (the existing `CLAUDE.md` §9 rule), and the answer gives no start date
   for the named paragraphs.

**Why this and not re-chunking.** Re-chunking would change `chunks.jsonl`, chunk ids that tests and
questions use, and the Phase 1 counts, all for one known case. The overlay keeps the change additive and
reversible, and limits it to located provisions.

**Not supported.** A provision date inside a Tier B document cannot be located. A provision date that
RBI expresses outside the commencement sentence, in a form the regex does not cover, will be missed.
That is safe, because nothing is then applied, but it is incomplete. C35 measured that no other such
case exists in the 288 records.

### Searchable text: what ranking may see [Approved 2026-12-22 as D-S3a to D-S3c; built at S4]

**The problem, measured.** `present()` masks a span only when the evidence card is built. A
`RetrievalUnit`'s `text` is its chunk's core text, so an index built from `units.jsonl` as it
stands would rank text that is not eligible on the date. A scratch run tested every change date ±1
day under all four configurations:

| unit | problem | dates |
|---|---|---|
| `12567::clau-4` | holds 2C(a), whose start is unknown, so it can never be in force; the parent is eligible | 2023-11-16 to 2025-11-27 |
| `12721::clau-2.2` | holds I(f)(ii), whose start is unknown; the parent is eligible | 2024-08-16 to 2025-11-27 |
| `12179::clau-9` and `#3.1(d)` | both eligible, so item (d) would be ranked twice | 2022-10-01 to 2025-11-27 |

No index exists yet, so nothing has leaked. Nothing in the current code prevents it either: masking
the card after dense and BM25 ranking is too late. On 2024-01-01, 2C(a)'s consumer-credit words could
lift 12567::clau-4 for a question that only 2C(a) answers. The card would then show the rest of the
chunk, which does not answer that question. `test_provisions` pins this state until S3 replaces it.

**Proposal: a searchable entry per text that ranking may see.**

- **New derived file**, `data/index/search_entries.jsonl`, built after `units.jsonl` from units and
  the overlay. One record type, `SearchEntry`, with these fields:
  - `entry_id`: the unit id for an ordinary entry; `<unit_id>|minus:<sorted masked unit ids>` for a
    masked variant
  - `shown_unit_id`, `chunk_id`, `document_id`, `corpus`
  - `text` and `text_hash`
  - `masked_provisions`
  - `windows`: per configuration, a list of `[from, until)` intervals
- **An ordinary chunk** (no provision unit) has exactly one entry. Its text and windows are the
  unit's own, so nothing changes for 9,474 of the 9,479 chunks. 229's two whole-chunk provisions are
    never eligible and have no entry.
- **A chunk with provision units:** entries are generated by `present()`, over the segments between
  the change dates of the chunk and its spans, per configuration.
  - **Parent eligible:** the entry text is the parent text with every ineligible span **cut**, not
    replaced by a note. A note would put words such as "provision" and "omitted" into BM25, and the
    current mask note carries a date, which would make the text change from day to day.
  - **Parent not eligible:** one entry per eligible span.
  - An entry's window is the segment on which `present()` gives exactly that text. It is always
    inside the shown unit's own window, so the mutable, withdrawal and closure rules still hold.
- **Selection before ranking.**
  1. For date d and configuration c, the candidate set is the entries whose `windows[c]` covers d.
     This is one payload filter in Qdrant, and the same id list for BM25.
  2. Dense search and BM25 run only over that set.
  3. The reranker and the evidence card get `entry.text`.
  4. The card carries `masked_provisions` as metadata, outside the text.
- **Invariants, all to be tested:**
  - at most one entry per chunk covers any (d, c), so no duplicate evidence
  - no character of a span that is not eligible on d is in any entry covering d
  - no `start_unknown` span's text is in any entry, on any date
  - the union of a chunk's entry windows is exactly the dates on which `present()` shows something
  - `entry.text` equals the card text
  - an ordinary entry equals its unit
- **Embedding.** Keyed by `text_hash` through the planned cache, so identical texts share one vector.

**Count, from the same run** (current overlay; every number reproducible from `units.jsonl`):

| set | entries | distinct texts | characters |
|---|---:|---:|---:|
| units today (all, incl. never eligible) | 9,482 | 6,783 | 6,948,296 |
| units eligible on some date in some configuration | 5,013 | 4,441 | |
| proposed searchable entries | 5,013 | 4,441 | 3,597,335 |

- **Variants needed:** 4 entries for the 3 chunks with provision units.
  - `12179::clau-9`: the full parent, from 2022-10-01.
  - `12179::clau-9#3.1(d)`: the span alone, 2022-04-01 to 2022-09-30. Its unit window runs to
    2025-11-28; the entry window is shorter.
  - `12567::clau-4` minus 2C(a): 1,567 characters.
  - `12721::clau-2.2` minus I(f)(ii): 2,861 characters.
- **New embeddings:** 2 texts, the two cut parents (4,428 characters). The two uncut parent texts
  drop out of the searchable set. Net change in distinct searchable texts: 0.
- **The 15 raised chunks and 229's replaced chunks need no variant.** Each is one text, waiting or
  never eligible as a whole.
- **The 4,469 never-eligible units** have no entry under any temporal configuration:
  - 4,200 `text_newer_than_date`
  - 263 `start_date_unknown`
  - 4 `provision_start_unknown`
  - 2 `content_incomplete`

  Embedding only searchable texts would cut the planned workload from 6,783 distinct texts to 4,441
  (−34.5%). The other 2,342 serve no ranking under these rules. Whether to embed them anyway, for
  diagnostics or a later configuration, is decision D-S3a below.

**Alternative considered: change the unit text itself.** Cut the never-eligible spans from the
parent's text, and clip the 3.1(d) unit's window to end on 2022-10-01. It fits today's three cases
with no new record. It breaks two things:

- `unit.text == core_text(chunk)`, which every traceability test relies on
- the general case: a span that starts *after* its parent needs two texts for one unit (before and
  after the span starts), which one `text` field cannot hold

**Not recommended.**

**Decisions needed before S3:**

- **D-S3a.** Embed only searchable entries (4,441 texts), or every unit text as well (+2 cut texts,
  6,785).
- **D-S3b.** Approve `SearchEntry` and `search_entries.jsonl` as the only input to the dense index,
  BM25 and the reranker.
- **D-S3c.** Drop the date from `present()`'s mask note, and keep the note as card metadata only.

**Approved 2026-12-22:** D-S3a, embed only the searchable entries. D-S3b, `SearchEntry` and
`search_entries.jsonl` are the only input to dense search, BM25, reranking and evidence cards. D-S3c,
keep masking notes as separate metadata; no note, note date or other generated annotation goes into
searchable text.

**As built at S4, 2026-12-22** (`src/index/build_search_entries.py`, `SearchEntry` in
`src/retrieve/contracts.py`):

- **`present()` now cuts.** The mask note is gone from `present()` entirely, not only from the
  index. `Shown` carries `segments` (offsets into the chunk's `text` field) and `cuts` (unit,
  provision, span, reason, reason date), so the card and the entry show the same text and describe
  the cut in metadata.
- **Field names differ from the proposal:** `cut` (each `CutSpan` with its reasons under every
  configuration) instead of `masked_provisions`; plus `variant` (`whole_unit` or `spans_cut`),
  `shown_unit_id`, `shown_unit_kind`, `source_text_hash`, `source_segments` and `included_provisions`.
- **Counts as proposed:** 5,013 entries, 4,441 distinct texts, 4,469 units with no entry (the same
  four reasons and counts). Variants: 5,011 whole units, 2 cut parents.
- **Two counts in the proposal were 1 character short:** the cut parents are 1,568 and 2,862
  characters, not 1,567 and 2,861, and the distinct searchable characters are 3,597,337, not
  3,597,335. The cut is exact, and joining the pieces leaves a double space at each cut
  (`standards ` + ` (b)`). It is kept: collapsing it would be text preprocessing, which is not
  approved.
- **Every entry window is derived by sweeping `present()`** across the change dates of the chunk and
  its spans, so there is still one implementation of the temporal rules. The builder refuses saved
  units whose windows disagree with the eligibility engine.
- **Several provisions eligible while their parent is not: one combined entry** (decided
  2026-12-22). `present()` still decides what is shown; the builder only joins what it shows on
  the same date into one `provisions_combined` entry:
  - the parts' texts in source order, joined with nothing between them, as at a cut (C42), with no
    intervening text and no note
  - `included_provisions` lists the parts in source order; `source_segments[i]` is the exact span of
    part i; `shown_unit_id` is the first part, and `cited_units` gives all of them
  - `pieces()` gives each part's place in the text and in the source, and `continuous` is false: a
    card must show the parts as separate passages, never as one quotation
  - at most one entry per chunk per date still holds; mutable, withdrawal, commencement and closure
    limits come through `present()` unchanged
  - id: `<chunk id>|provisions:<part ids in source order>`
  No chunk in today's corpus has this case, so the real collection has no such entry and its file
  is byte-identical after the change. Synthetic tests cover simultaneous starts, different starts,
  the move to the eligible parent, a part unknown throughout, adjacent parts, mutable text and a
  stated closure.

---

## 6. Supersession and source-quality rules

### 6.1 Which relationships may end a document's validity

> **Correction approved 2026-12-22 (replaces D3 and the second and third rows below).** A replacement
> statement by itself does not prove the date the replacement took effect.
>
> - **Default graph configuration (`dates_and_graph`):** only the 9 relationships with stated dates
>   close a document.
> - **Assumed dates (15):** close only under the separately labelled configuration
>   `dates_and_graph_assumed_dates`.
> - **Publication date unavailable (37):** never close in the default configuration. They close only in
>   the sensitivity experiment `sensitivity_unverified_closures`.
>
> Neither labelled configuration may produce a headline row. `CLOSURE_BASES_ALLOWED` and `RunRow` in
> `src/retrieve/contracts.py` enforce this (S0).

| Relationship | Count | Effect at query time |
|---|---:|---|
| `replaces`, `scope: whole`, `attribution: direct`, `closes_superseded: true`, date `stated` | 9 | **Closes** from the stated date |
| Same, date `assumed_from_issue_date` | 15 | **Closes** from the replacement's issue date. Ledger and card say the date is assumed (decision D3) |
| Same, `publication_date_unavailable` (all from 12669) | 37 | **Closes** from 12669's issue date, flagged `closure_date_unknown`. The answer says the switch date is not shown |
| `replaces`, `reprinted` | 31 | Never closes. The older Direction did it, on another date |
| `replaces`, `scope: unspecified` | 13 | Never closes |
| `consolidates` | 511 | Never closes. Annotation only: "listed as consolidated in X" |
| `amends` | 59 | Never closes. Annotation, plus pulling in the amending text (6.2) |
| `partially_withdraws` | 1 | Never closes the document. 12719 para 40 of 12030; 12030 is `content_incomplete` anyway |
| Quoted references in prose that resolve to nothing (`unresolved_candidates.jsonl`) | — | Ignored for validity |

These rules apply in the configuration's `valid_until_graph` field only. The date-filter row uses
`valid_until_dates`, so each row adds exactly one thing.

### 6.2 How closure meets chunk validity and partial amendment

- **Closure is document-level and ends the validity of every unit of that document.** No chunk's
  `effective_to` is written (F11); the window lives only in the index payload.
- **An amendment does not close anything, but it changes what an older immutable text means.** When an
  eligible unit's document has an `amends` edge whose date is ≤ D:
  1. The card gets `amended_after_text: {by, date, basis, provision}`.
  2. The amending document's units are added to the candidate pool if eligible. Retrieval is by
     `document_id`, so the amendment is seen even when its wording ranks low.
  3. If the amendment names a provision that the overlay can locate, for example 9651 amending 6857
     para 3(ii)(a), (b), (c) and (f), that span is masked from D onward, with a pointer to the amending
     card. If it cannot be located, the flag on the whole card tells the generator that the older text may
     be partly outdated.
- **Amendments outside the corpus cannot be seen** **[Not supported]**. An older immutable text can be
  outdated by a circular we do not hold. The answer's limitations note says "amendments not in our corpus
  cannot be ruled out" for any historical answer from a withdrawn document.
- **Coexisting editions without an edge** (§1.3). This is not pruning:
  - Units in the same `edition_group` are ordered newest first.
  - If they disagree on a number, the group is marked `conflict` and both are shown.
  - The answer leads with the newest edition in force on D and says an older one differed.
  - `edition_group` is an inference from titles, recorded as `basis: inferred_series`, and it never
    excludes a unit.

### 6.3 Nothing pruned is lost

Every exclusion writes a ledger row:

```json
{"unit_id": "12382::clau-8", "document_id": 12382, "reason": "replaced_by",
 "detail": {"by": 12848, "date": "2025-05-08", "basis": "stated"},
 "config": "graph_closure", "as_of": "2025-07-01"}
```

The complement search ranks the most relevant excluded units. They feed four things:

- the change note ("12382 was replaced on 8 May 2025 by 12848")
- the refusal reasons (§4.H)
- the trace
- the evaluator's attribution of failures (§8)

### 6.4 The five kinds of evidence problem, kept apart

| Kind | Example | Runtime signal | What the answer does | Staleness? |
|---|---|---|---|---|
| 1. Genuinely superseded | 12382 cooling-off rule after 8 May 2025 | Ledger: `withdrawn` or `replaced_by` | Only in `historical_note`, with its period | Citing it as current is stale |
| 2. Withdrawn but agrees with today | 12848 on DLG caps | Ledger: `withdrawn`. Its text may equal a live card's | Cites the live card. May mention "unchanged since the 2025 Directions" | Citing it as current is still a stale *citation* (R2, R7) |
| 3. Silent on the point | 12514 on DLG disclosure deadline | No signal at retrieval | Prompt rule 4 and verifier V4: silence never becomes "abolished" or "no requirement" | No |
| 4. Different company group | NBFC norms for an HFC question | `entity_scope` mismatch; regime note for HFCs before 9 Aug 2019 (12719 para 2) | Not used as evidence for the other group; may refuse | **No**. Wrong, but not stale (R1) |
| 5. Internally inconsistent source | 9773 para 23 prints notification 018 under a footnote citing 017 | **System-side source-quality registry** (below) | Discloses the defect and prefers the cited instrument (9658) if retrieved | **No**. Source quality (R8) |

**The source-quality registry is the system's own file, not the evaluator's** [Proposed]:

- **What it is:** `data/graph/source_quality.jsonl`, holding corpus knowledge with quotations checked
  against the raw page, the same way the question builder checks them.
- **Never read the evaluation data.** The retriever must never read `questions.jsonl`, because that would
  leak gold labels into the system.
- **Its one entry, 9773 para 23, was found while reviewing TRAP-19.** So the registry is a separate,
  switchable component and is reported as its own diagnostic. It does not silently improve a headline row.
- **The evaluator still reads its own `source_defects`** (R8). The two must not be merged.

---

## 7. Evaluator requirements R1 to R8

The evaluator stays out of Phase 5. Phase 5 only has to *produce* what the evaluator needs to score,
through a fixed **run-row contract**: one row per question with the plan, ranked unit ids per stage, final
cards, ledger excerpt, raw and verified output, and refusal code.

| Req | What the evaluator must do | Phase 5 component that makes it possible | Run-row fields |
|---|---|---|---|
| R1 wrong-group ≠ stale | Separate outcome for wrong-group answers | `entity_scope` annotation; prompt rule 6; regime note for HFCs before 2019 | `cards[].entity_scope`, `cards[].scope_mismatch` |
| R2 repeated old value ≠ stale answer | Check the live text before calling an answer stale | Duplicate collapse keeps `also_in`; live cards present on current questions | `cards[].also_in`, `cards[].in_force` |
| R3 several limits | Completeness-aware partial credit | Final evidence up to 8 distinct paragraphs; claims list kept separate per limit | `claims[]`, each with its own evidence |
| R4 secondary statement dates nothing | No date taken from a secondary passage | Prompt rule 3; verifier V3 accepts only a card's stated start date | `claims[].support`, `cards[].date_basis` |
| R5 editions bound, don't date | Accept a range or a refusal for "when" | Edition groups; timeline mode for diff; V3 blocks an exact unsupported date | `historical_note[].period`, `limitations` |
| R6 provision's own date | Use the provision date where `stated_for_this_provision` | Provision overlay and sub-units (§5) | `cards[].unit_kind`, `cards[].effective_from_source` |
| R7 mixed questions | Per-passage stale citation; stale answer if a `different_answer` passage's content is given | Every cited unit's document, period and ledger status recorded; claims keep their evidence | `claims[].evidence` mapped to documents; `historical_note` separated |
| R8 source defects first | Look up `source_defects` before generic withdrawn-citation rules | Source-quality flag on cards; disclosure checked by V6 | `cards[].source_quality` |

**Refusal (25 questions).** The code vocabulary in §4.H matches the dataset's `refusal_code` values. This
lets the evaluator score "refused for the right reason" apart from "refused". `outcome` and
`refusal_code` are in every row.

**Evaluator independence.** The evaluator judges staleness from the question's passage labels and dates,
never by calling the system's eligibility function. Otherwise an eligibility bug would grade itself as
correct. Both read `withdrawals.jsonl`, so an error there would affect both; this is recorded as a known
shared dependency.

---

## 8. Tracing and debugging

**Recommendation (decision D8): local JSONL traces now, shaped like Langfuse's trace and span model, with a
Langfuse exporter later.** Reasons:

- **Self-hosting:** Langfuse needs a server, and this machine has no Docker.
- **Cloud:** sending queries and corpus text to Langfuse Cloud would break the local-only requirement.

The exporter can be added when a self-hosted instance exists. Nothing is lost, because the schema matches.

**One trace per query.** Spans, each with timing:

| Span | Recorded |
|---|---|
| `parse` | Intent, as-of date or window, `date_source`, granularity, named documents, references, entity types, `plan_issues` |
| `filter` | Configuration; eligible count; excluded counts **by reason**; for named documents, their status on D |
| `dense` | Top 50 (unit id, score) |
| `bm25` | Top 50 (unit id, score), plus the protected tokens matched |
| `fuse` | Fused top 30, collapsed duplicates (`also_in`), forced inclusions |
| `rerank` | Score per candidate, final selection, threshold result |
| `annotate` | Flags added: conflicts, amended-after, scope mismatch, source quality, masked spans |
| `complement` | Top 10 excluded-but-relevant units with ledger reasons |
| `generate` | Prompt hash, card ids, model and parameters, raw output |
| `verify` | Each check's result, regeneration, final outcome |
| `answer` | Final text, citations, refusal code or uncertainty reason |

**Failure attribution (evaluation runs only).** Gold passages are mapped to unit ids by normalised
quotation. This reuses the `norm()` and quote-to-chunk approach of `build_questions.Corpus`, through a copy
in the evaluation harness, not in the retriever. Each wrong answer is then assigned to the first stage that
lost the gold:

1. `date_interpretation`: the plan's date or intent differs from the question's `as_of_date` or category
2. `filtering`: gold not eligible under the plan's date. Split into "also not eligible under the gold
   date", which is an eligibility or data bug, and "eligible under the gold date", which is a parse
   failure
3. `retrieval`: gold not in dense 50 ∪ BM25 50
4. `fusion`: in a retriever's list but not in the fused 30
5. `reranking`: in the 30 but not in the final cards
6. `graph`: excluded by closure, or the ledger hid it
7. `generation`: gold in the cards, but the answer is wrong, uncited or misattributed
8. `verification`: a correct claim dropped by the verifier

**Privacy.** Evaluation questions are our own text and are logged in full. Interactive demo queries are
stored as a hash plus the plan by default, with full text optional and off by default. No user identifier,
IP address or machine name is recorded. Traces stay on disk, in a gitignored `data/traces/`.

---

## 9. Ordered implementation stages

Each stage is one reviewable change, and each needs the one before it.

**S0. Guards and contracts.**

1. **Builds:** extend `FORBIDDEN` in `tests/test_baseline_naivety.py` with `src.index`, `src.generate` and
   any new package. Extend its payload check to `data/baseline_live/`. Add typed records for `QueryPlan`,
   `RetrievalUnit`, `ExclusionRecord`, `EvidenceCard`, `RunRow` and `Trace`, and a `retrieve:` and
   `temporal:` section in `config.yaml` (snapshot date 2026-09-12).
2. **Why:** the baseline must be shown to stay isolated *before* Phase 5 code exists, and every later stage
   writes these records.
3. **Uses:** the existing test; the schemas in §4.
4. **Files:** `tests/test_baseline_naivety.py`, `src/retrieve/types.py` (new), `config.yaml`.
5. **Tests:** naivety passes; a scratch copy of the baseline importing `src.index` fails the test (bug put
   back on purpose).
6. **Proof:** the isolation test names the new packages.
7. **Before S1:** approval of the record shapes.

> **S0 as built, 2026-12-22. Awaiting approval.**
>
> - **Contracts:** in `src/retrieve/contracts.py`, not `types.py`, because a module named `types` shadows
>   the standard library when a file in its folder is run directly.
> - **Tests:** `tests/test_contracts.py` holds them.
> - **`ExclusionRecord`:** defined, because run rows and cards carry ledger rows.
> - **`Trace`:** deferred to S9.
> - **`config.yaml`:** not changed. A `temporal:` section beside `dates.default_as_of: today` would contradict
>   it, and that line is one of the §2.7 contradictions left for a separate task. The snapshot date is
>   `SNAPSHOT_DATE` in the contracts module.
> - **The log:** `log.md` 2026-12-22 (S0) lists the open questions.

**S1. Eligibility function and validity table.**

1. **Builds:** `src/retrieve/eligibility.py` holds a pure function `windows(unit, config)`, implementing
   rules 1–7 of §4.B with ledger reasons. `src/index/build_units.py` writes `data/index/units.jsonl`: every
   chunk with its windows per configuration (`dates_only`, `dates_and_graph`). It does not embed.
2. **Why:** this is the core of temporal correctness and can be proven with no model.
3. **Uses:** `chunks.jsonl`, `live_chunks.jsonl`, `documents.jsonl`, `live_documents.jsonl`,
   `withdrawals.jsonl`, `relationships.jsonl`.
4. **Files:** new modules, new `tests/test_eligibility.py`, `.gitignore` (`data/index/` vectors and
   store).
5. **Tests:**
   - **Named cases:**
     - **12382:** in force on 2024-06-01, closed on 2025-06-01 under the graph rows.
     - **12848::clau-7:** `not_yet` on 2025-10-02 and `withdrawn` on 2025-12-01.
     - **1113:** never eligible.
     - **Live chunks:** eligible on 2026-09-12, not on 2026-01-01.
     - **Documents 7, 8, 228, 231, 1330:** start unknown.
     - **The 11 multi-instrument pages:** `partially_withdrawn_uncertain`.
     - **The `dates_only` configuration:** never uses `cannot_apply_from`.
   - **Gold reachability over all 200 questions with the question's own date:**
     - every `answer`, `both`, `before` and `after` passage of an `in_force` question is eligible
     - `not_yet` and `withdrawn` questions show the gold in the ledger with that exact reason
     - current-rule `stale` passages are excluded
6. **Proof:**
   - a reachability report with counts by category and reason
   - the eligible-documents-by-date table of §2.4, reproduced from the module
   - every exception explained. The 12179 case is expected to fail here until S2.
7. **Before S2:** reachability failures read and classified.

**S2. Provision overlay.**

1. **Builds:** `src/parse/provisions.py` (moved regex and functions, plus span location),
   `src/parse/build_provision_spans.py`, writing `data/parsed/provision_spans.jsonl`. Sub-units in
   `build_units`.
2. **Why:** R6 and PIT-30; it also prevents item (d)'s date from spreading to (a)–(c).
3. **Uses:** commencement records, chunks, the `in_provision` logic.
4. **Files:** the new modules, `src/eval/build_questions.py` (import only), `tests/test_rebuild_consistency.py`
   (new chain step), new `tests/test_provisions.py`.
5. **Tests:**
   - **12179:** 3.1(d) located with dates; (a)–(c) never dated 2022-04-01.
   - **The C35 false positives:** none produces a span.
   - **12567, 12721 and 12256:** located or `undetermined`, never dated.
   - **229:** not attempted (Tier B).
   - **`build_questions`:** output byte-identical, and `test_questions` passes.
6. **Proof:** PIT-30 reachable on 2022-05-01 through the sub-unit; TRAP-21's stale passage has window
   2022-04-01 to 2025-11-28.
7. **Before S3:** span list reviewed by you, because the masking rules change what can be cited.

> **S2 as built, 2026-12-22. Awaiting review of the span list (step 7).**
>
> - **Overlay:** `data/parsed/provision_spans.jsonl`, 20 rows, each with quotation, evidence sentence,
>   placement, date basis and action. C35 moved unchanged to `src/parse/provisions.py`; the questions
>   rebuild byte for byte.
>   - `provision_unit` (3): 12179 3.1(d) from 2022-04-01; 12567 2C(a) and 12721 I(f)(ii) with start
>     unknown.
>   - `replaces_chunk_unit` (2): 229 2(1) and 2(6). Deviation from §5.7, by decision 2. The detector
>     cut 229 exactly at these paragraphs, so the whole chunk is the provision. No span is attempted
>     inside a Tier B chunk.
>   - `parent_start_raised` (9): operative "on and from" dates in Tier B chunks (findings F17).
>     Rule 4a, `provision_date_unlocated`. §5.6 applies it to the chunk holding the provision, never
>     the whole document.
>   - `not_applied` (6): 12256 5.3 and 9.3 (located, no separate start), 225 A(4)(i) (C38), 6727
>     twice (reporting date, DIFF-15), 9 (a cross-reference).
> - **"On and from".** The commencement wording occurs nowhere in the corpus. A narrow expression for it
>   is in place and tested; `PROVISION_START` is unchanged.
> - **No duplication (§5.5).** `eligibility.present()`. An eligible parent is shown with its ineligible
>   spans masked. Otherwise only the eligible spans are shown. Each character goes through one unit.
> - **Units:** 9,482. That is 9,479 chunks, less 229's two replaced chunk units, plus 5 provision units.
>   Unchanged elsewhere, except 225 (C38) and the 9 raised starts.
> - **Reachability:** 274 of 276 gated checks under every configuration. PIT-30 passes through
>   `12179::clau-9#3.1(d)`. DIFF-15's two checks stay `check_semantics` (F17).
> - **The 13170 fixture** in `test_contracts` is corrected (C39).
> - **Not done:** S3, embeddings, the index, retrieval, generation and evaluation.
>
> **S2 review pass, 2026-12-22.**
>
> - **The nine raised chunks were read in full.** Each is governed mainly by its dated provision.
>   What else they hide for a day is listed in findings F17. All are Tier B, so they stay waiting.
> - **Six more chunks are tied to a dated provision by the source's own words** (`LINKED_READ`, C41).
>   1080::para-6 is recorded and left on its issue date. That makes 27 overlay rows and 15 raised
>   chunks.
> - **13663 is now the withdrawing circular's id for the July round** (C40). No window date changed.
> - **Searchable text.** The units file would leak masked text into ranking if indexed directly. The
>   proposed `SearchEntry` contract and its counts are in §5, *Searchable text*, with decisions D-S3a
>   to D-S3c. **Awaiting approval; not implemented.**
> - **Reachability:** 274 of 276, unchanged.
>
> **S4 notes, 2026-12-22 (searchable text, embedding cache, vector index).**
>
> - **Numbering (resolved).** The first brief called this work S3. The plan's numbering stands: it
>   is **S4**. S4 was built **before S3** (query understanding) because indexing does not depend on
>   it. S3 has not been started.
> - **Built:** `SearchEntry` and `data/index/search_entries.jsonl` (§5, *As built at S4*); the
>   embedding cache and model wrapper `src/index/embed.py`; the Qdrant builder and the eligibility
>   filter `src/index/build_index.py`; the benchmark `src/index/benchmark_embed.py`. Tests:
>   `test_search_entries`, `test_embed_cache`, `test_index`; `test_provisions` and
>   `test_rebuild_consistency` extended.
> - **Approved and run** after the searchable corpus and benchmark were reviewed: the bulk
>   embedding and the full Qdrant build.
>   - **Embedding:** 4,441 distinct texts, 880,022 tokens, 3,203 s at batch size 1 on CPU (1.39
>     texts/s), peak 4.4 GB private memory, no interruption. Cache 18.5 MB, verified complete; a
>     32-text re-embedding sample (all lengths and both cut texts) matched exactly.
>   - **Index:** 5,013 points, one per entry, payload with identity, hashes, provenance and the
>     four configurations' periods. Persistent across reopening. Against NumPy on 404 date ×
>     configuration cases: the filter admits exactly the covering entries, nothing ineligible is
>     returned, scores agree within 5.8e-8 (`data/notes/phase5_s4_index_check.json`).
>   - **Exact ties are common, and engines order them differently.** 1,002 entries share 430
>     texts, so identical vectors give identical scores; all sampled rank swaps between Qdrant and
>     NumPy were such ties. **S5 must break ties deterministically** (by entry id, or by grouping
>     on `text_hash` first) and must not let a cut-off at k drop some members of a tied group
>     arbitrarily: fetch the whole group or group before cutting.
> - **The S2 leakage pin is replaced.** `test_provisions` now proves that no entry holds the text of
>   a span that is not eligible, and that 12179's item (d) is searchable exactly once on each date.
>   The two units still hold the cut text, which is correct: units are not searched.
> - **Reachability through the entries:** 292 of 292 compared checks agree with `present()` under
>   all four configurations. 274 of 276 gated checks pass; DIFF-15's two remain (F17).
> - **The vector index holds searchable entries only.** One collection, `search_entries`, one point
>   per entry, with a vector shared by identical texts. There is no second vector index. The 4,469
>   never-eligible units stay in `units.jsonl` with their exclusion reasons.
> - **Decision recorded: complementary search over excluded units.** A later stage may look up
>   excluded units by keyword or metadata, for example to explain *why* nothing is in force or to
>   name a document the question refers to. That search is separate, its results carry their
>   exclusion reason, and they serve only to explain. **Excluded evidence is never silently promoted
>   to answer-supporting evidence.**
> - **Decision recorded: BM25 respects the eligible collection** for candidate selection and for its
>   scoring statistics (§4.D, superseding the global IDF).
> - **Decision recorded: exact-text grouping** may happen in candidate preparation or reranking, and
>   identical text may be reranked once, while every eligible source identity and validity record is
>   kept (§4.D).
> - **For Phase 6:** a configuration that searches this collection must never be described as
>   completely date-blind, even with the date filter off. The collection has already dropped
>   never-eligible text and cut ineligible provisions. A true row 1b needs units or chunks, not
>   entries. The baseline stays the measure for row 1 (`evaluator_requirements.md` R10).
> - **Library versions** are recorded, not keyed, and enforced: under changed versions the cache
>   refuses to resume or to supply vectors until a re-embedding check passes (`check_compatibility`).

**S3. Query understanding.**

1. **Builds:** `src/retrieve/query_parser.py` (rule-based), a development phrasing file, and a reference
   extractor using `refs.py`.
2. **Why:** every later number depends on the date being right.
3. **Uses:** date parsing helpers, `refs.py`, document titles.
4. **Files:** `src/retrieve/query_parser.py`, `tests/test_query_parser.py`,
   `data/eval/dev_phrasings.jsonl` (new, hand-written, not taken from the 200).
5. **Tests:** every row of the table in §4.A; ambiguity and refusal cases; the UI-versus-text conflict.
6. **Proof:** parser accuracy on the 200 questions (intent and date), reported and not tuned on.
7. **Before S4:** accuracy reviewed; misses classified.

> **S4 decisions recorded at the start of S3, 2026-12-23 (approved, no rebuild).**
>
> - **S5 grouping by exact text.** Identical searchable texts are grouped by `text_hash`, and every
>   eligible source identity in the group is kept. Eligible members of a selected group are
>   recovered even when they fall outside the first top-k. More candidates are fetched when needed
>   to reach the required number of distinct groups. Remaining equal-score ties are broken
>   deterministically by stable identity. Different texts are never grouped because their scores
>   are equal. Edition ordering and source disclosure stay as approved.
> - **Excluded-unit lookup** stays a separate keyword or metadata mechanism, deferred to S5.
> - **For Git, once commits are approved:** the 18.5 MB embedding cache and its manifest,
>   `units.jsonl`, `search_entries.jsonl` and the verification reports. The local Qdrant store stays
>   gitignored. Nothing was staged or committed.
> - **Combined provisions.** The implementation is approved. For a future corpus extension only:
>   joining two disconnected source segments directly could merge two words. If that ever happens,
>   use a neutral whitespace separator where needed, and keep the exact source boundaries in
>   metadata. No current entry is affected, so nothing was regenerated.
>
> **S3 as built, 2026-12-23. Awaiting review.**
>
> - **Files.** `src/retrieve/query_parser.py` (intent, date precedence, plan),
>   `query_dates.py` (expressions, roles, pairing, limits, segments), `query_refs.py`
>   (references, provisions, institutions). Tests: `tests/test_query_parser.py` (201 checks).
>   Development set: `data/eval/dev_phrasings.jsonl` (44 hand-written questions).
> - **Contract (additive; no existing field, check or test changed).** `QueryPlan` is still the one
>   record later stages read. `ParsedQuery` wraps it with what the plan deliberately does not hold:
>   - the question, unchanged, which is also the search text
>   - every temporal mention with its role
>   - references, provisions and institutions, as written and as compared
>   - the UI date and any conflict, the date limits, the ambiguities and the optional segments
>
>   Also new: `Period`, a complete day, month, year, financial year or explicit range; `Bound`,
>   before, after, since or until, with the missing side left empty; and `DateGranularity.RANGE`.
>   `Comparison` gained `from_period`, `to_period` and `open_ended`, so that 2022 against 2025 holds
>   two whole years. Its two-day form is unchanged.
> - **Not done here:** parser accuracy on the 200 questions (step 6). The brief for this stage
>   excluded inspecting or running against the gold set, so it waits for your decision. It should
>   be measured once and not tuned on. Document-anchored dates ("before the 2025 Directions",
>   `date_source: resolved_document`) are not implemented: such a date is left unresolved, never
>   guessed.
> - **Details:** `log.md` 2026-12-23 (S3); corrections C44; findings F18.
>
> **S3 final review, 2026-12-23. Awaiting final architecture approval.** Changes, all additive
> except where a decision replaced an S3 behaviour (each listed in corrections C44 to C47):
>
> - `QueryPlan` carries `date_limits` and `wants_source_link`, has `blocking_issues`,
>   `needs_clarification` and `unsupported_dates`, and refuses: a date alongside a blocking issue;
>   a current or point-in-time plan with no date and nothing blocking; an unknown issue code; an
>   undisclosed implied side; and `snapshot_bound` without the requested day's limit.
>   `ParsedQuery` checks that its plan carries the same limits, and has `retrieval_plan()`.
> - `DateSource.SNAPSHOT_BOUND`: "today" read after the snapshot is answered at the snapshot, with
>   `after_snapshot` attached; `RunRow` checks it too. `Comparison.to_implied_present`, and the issues
>   `implied_present_endpoint` and `non_requested_date_unresolved`.
> - `TemporalMention`: a reference, issue or subject date that cannot be read keeps its role, with
>   `problem` and no period, and does not block.
> - Development set: the original file is unchanged. 12 revisions to DEV-02, DEV-08, DEV-13 and
>   DEV-42 are in `data/eval/dev_phrasings_revisions.jsonl`, each with its old value, new value,
>   reason and decision.
>
> **S5 usage contract (required; S5 is not built).**
>
> 1. **Enter through `ParsedQuery.retrieval_plan()`.** It raises `ContractError` unless the status
>    is `ok`. A question that needs clarification or is invalid is answered with a clarification
>    request built from `ParsedQuery.ambiguities`. It is never retrieved on a default date: its
>    plan carries no date, by contract.
> 2. **Take the date from the plan only:** `as_of`, `as_of_window` (whole period, never its first
>    day) or `compare`. Never substitute the snapshot for a missing or unsupported date.
>    ~~`after_snapshot` and `future` dates are passed to eligibility as written. Eligibility then finds
>    the evidence it can, and the answer stage says the date is beyond the corpus.~~ **As built at
>    S5:** `after_snapshot` and `future` segments are kept whole, with their dates as written, and
>    are not searched. Snapshot text never verifies a later day.
> 3. **Carry `plan.date_limits` into the answer:**
>    - `current_after_snapshot`: say the rule is as of 12 September 2026
>    - `snapshot_bound`: the requested day is not verified, and the answer must not present it as
>      verified
>    - `snapshot_gap`, `partly_after_snapshot`, `partly_future`: say which part of the period the
>      corpus cannot speak for
> 4. **Carry `plan.plan_issues` into the answer and trace:**
>    - `ui_date_conflict`: say the question's date was used rather than the interface's
>    - `date_role_inferred`, `implied_present_endpoint`: say how the date was read
>    - `open_ended_comparison`: the later side is absent; do not fill it
> 5. **Read `ParsedQuery` for what the plan deliberately omits:**
>    - the question as search text (`search_text`, unchanged, for dense and BM25)
>    - the temporal mentions with their wording, for answer phrasing
>    - references as written
>    - institution polarity (excluded or contrasted categories are not scope)
>    - `segmentation`
>
>    The plan alone is enough to decide what to retrieve. It is not enough to word the answer.
> 6. **The relationship flags** are documented on `QueryPlan`:
>    - `relationship` identifies a replacement
>    - `wants_official_link` asks whether RBI documented it
>    - `wants_source_link` asks for a link
>
>    None of them relaxes the rule that a stated replacement needs a graph edge or quoted text.
>
> **S5 segmentation requirements (recorded; not optimised at S3).** S3 keeps the conservative split:
> a requested period is cut at every day the eligible collection changes, collection-wide. S5 must:
>
> - reuse retrieval work across segments whose eligible collection is identical, for example by
>   keying a search on the eligible-set hash, so that identical sets are searched once
> - investigate safe reductions, such as merging adjacent segments whose eligible sets differ only
>   in entries the query cannot match by reference or institution scope. Any reduction must be shown
>   to give the same results as the full split on a test set before it is used
> - keep complete coverage of the requested period: the segments stay consecutive and gap-free,
>   which `EndpointSegments` already enforces
> - never drop a segment because a first search suggests it is unrelated. A segment with no hits is
>   reported as such, not removed.

**S4. Embedding cache and index.** This is the only heavy compute.

> **Built 2026-12-22, before S3, with these changes to the text below.** The vectors come
> from `search_entries.jsonl`, not `units.jsonl`. The cache key is `sha256(config fingerprint + ":" +
> sha256(exact text))`, where the fingerprint covers model id, revision, weights file and hash, max
> length, pooling, normalisation, precision, dimension, preprocessing and prefix. Text is **not**
> normalised, as approved. Qdrant must agree with NumPy within a tolerance, not exactly (§4.D). The
> workload is 4,441 texts, benchmarked at about 0.9 hours at batch size 1, not 2 to 4 hours. BM25 is
> not built: it belongs to S5. Library versions are recorded in the manifest, not keyed, and are
> enforced by `check_compatibility`.

1. **Builds:** `src/index/embed.py`, a cache keyed by
   `sha256(model id + max_seq_length + normalised text)` in `data/index/embeddings/`, resumable shards
   sorted by length. `src/index/build_index.py` builds the Qdrant local collection from cached vectors and
   the unit payload. It also builds the BM25 index.
2. **Why:** retrieval needs vectors. The cache makes every later payload or rule change free.
3. **Uses:** `bge-m3` from the local cache; `units.jsonl`.
4. **Files:** `src/index/*`, `requirements.txt` (`qdrant-client`, `rank-bm25`), new `tests/test_index.py`.
5. **Tests:**
   - re-embedding a sample matches the cache with cosine ≥ 0.9999
   - Qdrant filtered search equals NumPy masked brute force on 50 random (query, date) pairs
   - a unit with no `valid_from` never matches
   - a second build makes zero model calls
6. **Proof:** wall time and vectors written. 6,782 distinct texts plus a handful of sub-units, all within
   1,536 tokens. Embedding time is estimated at 2 to 4 hours on CPU [Estimate]; measure a 200-text sample
   first.
7. **Before S5:** your approval to run the build, and to install the two packages.

**S5. Hybrid retrieval, retrieval-only.**

1. **Builds:** `src/retrieve/search.py`: filter, dense and BM25, RRF, duplicate collapse, forced
   inclusions, complement search and ledger. It also builds a retrieval-only harness over the 200
   questions, with no LLM.
2. **Why:** the first measurable results, without the generation cost.
3. **Uses:** S1–S4.
4. **Files:** `src/retrieve/search.py`, `src/eval/run_retrieval.py` (new, harness only, not a scorer), new
   `tests/test_search.py`.
5. **Tests:**
   - the ranked list is a subset of the eligible set on every call
   - a put-back bug that filters after ranking fails a test
   - duplicate collapse keeps the latest eligible unit
   - an empty retriever does not crash fusion
6. **Proof:** for rows 1, 1b, 2 and 3, a table of gold-in-top-k (k = 5, 30, 100) by category, tier and
   era, plus the share of current-rule traps with a withdrawn unit in the top 5. This is the first
   staleness signal, at retrieval level.
7. **Before S6:** you have read the numbers.

> **S5 as built, 2026-12-23; reviewed and corrected the same day (C52–C58). Awaiting final
> architecture approval.** Retrieval only: no reranker, no evidence cards and
> no language model. No gold question was read.
>
> - **Files:**
>   - `src/retrieve/search.py`: the orchestrator
>   - `dense.py`: query embedding and filtered Qdrant search
>   - `bm25.py`: tokenizer and eligible-only BM25
>   - `fusion.py`: grouping, ties and RRF
>   - `excluded.py`: excluded-evidence lookup
>   - `handoff.py`: the S6 contract and its checker
>   - `benchmark_search.py`
>   - `settings.py`: the one reader of the `config.yaml` `retrieve` block (review, C57)
>   - tests: `tests/test_bm25.py`, `tests/test_search.py`, `tests/test_settings.py`
>
>   `prune.py` stays a stub: there is no second graph-pruning implementation. Approved closures
>   live only in the S1 windows.
> - **Entry:** `ParsedQuery.retrieval_plan()`. A clarification or invalid parse returns its state
>   with no search and no embedding.
> - **Segments:**
>   - Each requested day, period or comparison side is split with `query_dates.segment_period` at
>     the configuration's change dates (173, the same under all four configurations).
>   - It is also split at the gap start, the snapshot day, the day after the snapshot, the day
>     after the reference date and the corpus start.
>   - Status per segment: `supported`, `snapshot_gap`, `after_snapshot` or `future` (kept whole,
>     not searched), or `before_corpus`.
>   - `snapshot_gap` (D17, narrowed in the review, C55): `supporting_groups` is empty, so no
>     general rule is supported. A named document eligible there (a July-round leftover; live
>     text never is) is listed in `document_text_support`, as support for what that document
>     itself provided, never the general or complete position. The parse cannot tell a
>     document-specific question from a general one that mentions a document, so both are
>     handled alike (`request_scope_undetermined`).
>   - Identical eligible sets are searched once (`search_key`). One embedding per question.
> - **Dense:**
>   - Qdrant-backed temporal candidate selection followed by exact cached-vector ranking. One
>     filtered Qdrant call returns the whole eligible set; it must equal the eligible set computed
>     from the entries, with no duplicate.
>   - The ranking is the float64 cosine of the query and each text's cached vector, both
>     renormalised in float64 (C52), every distinct text scored once per query in a fixed order.
>     It agrees with `numpy_search` to 7.8e-16 over full collections (72 runs).
>   - Qdrant's own scores are not used. With qdrant-client 1.21.0 in local mode they did not
>     repeat between calls (C50); that is an observation about this version and deployment only.
>   - Budget: 50 groups.
> - **BM25:** `rank_bm25.BM25Okapi` over exactly the eligible entries, with the deterministic
>   regulatory tokenizer (`bm25.py` docstring). A candidate needs a shared query token; its
>   genuine score is kept and ranked as is, including zero or negative ones (C53). Budget: 50
>   groups.
> - **Grouping:**
>   - By `text_hash`, with a character identity check. Every eligible member is kept, including
>     members a method did not return.
>   - Ties are broken by the smallest member entry id. A boundary tie set is recorded.
>   - Different texts are never merged.
> - **RRF:** k=60, equal weights, 30 fused groups. Ranks, scores and contributions are kept. A
>   method that misses a group adds nothing.
> - **Forced inclusion:**
>   - Named documents: at least 5 groups each, a minimum and not a maximum. Every group that
>     qualifies through the fused list stays. The document's groups are ordered by RRF over each
>     method's full ranking (`named_order`), never by source order. The rest go to
>     `named_overflow` in the same order, with ranks and members (C56).
>   - Named provisions, processed first, with their kind read from `ParsedQuery.provisions`
>     (C54). A paragraph is matched by its heading label or provision unit, and every match is
>     forced. An annex, chapter, appendix or schedule is matched only by a heading that names
>     it, and covers the heading unit only. A provision cut out of an eligible text is
>     `named_provision_cut`: the parent stays, the span is never forced.
>   - Each forced group has a reason and no fused score. A named document or provision that is
>     not eligible is explained, never forced.
> - **Overflow for S6:** `fused_overflow` (fused groups beyond 30) and `named_overflow` hold only
>   groups that are eligible for the segment and not in the pool, with every member. S6, or a
>   later evidence-sufficiency check, may request them by text hash for the same segment only.
>   They meet the same eligibility and provenance checks as the pool (`handoff.check`).
> - **Editions:** documents with the same normalised title that are eligible in the segment are
>   listed newest first (`inferred_series`). They never exclude anything, and one outside the pool
>   is a recorded limitation. The source-quality registry is S6's.
> - **Excluded lookup:** keyword and metadata only, over `units.jsonl`, with reasons from
>   `eligibility.decide`. Reasons are grouped as legal end, not yet, text unavailable and start
>   unknown. Withdrawal, replacement, and consolidation or amendment evidence are kept apart. The
>   results stay in their own field.
> - **Proof:**
>   - After the review: 141 checks in `test_search`, 47 in `test_bm25` and 32 in
>     `test_settings`. All 24 suites pass.
>   - `handoff.check` now also verifies overflow eligibility, forced reasons against the plan,
>     piece boundaries, validity on the search date, gap support, cut spans never left inside
>     pooled text, and no pool for unsupported, undated or clarification results.
>   - All 44 development phrasings give a sound handoff.
>   - Results are identical across runs, after reopening the store and across hash seeds.
>   - The Qdrant store is byte-identical.
>   - Benchmarks and development examples: `findings.md` F20.
> - **Discrepancies resolved by the S5 brief:**
>   - Step 6's gold-in-top-k tables are not built (R11, R12).
>   - §4.D's "keep the latest unit" is replaced by identity-preserving grouping (S4).
>   - ~~`config.yaml` stays stale; parameters live in `RetrievalConfig` and `FusionParams`.~~
>     Corrected in the review (C57): the `config.yaml` `retrieve` block is the only source, and
>     the dataclasses have no default values.
>   - Undated relationship and timeline plans get document evidence and title candidates only.

> **S5 approved, 2026-12-23.** Approved as built and reviewed: C52 to C58; float64 cosine over
> correctly normalised query and cached vectors; eligible-only BM25 keeping genuine zero and
> negative scores of token matches; full-ranking RRF ordering for named-document allocations;
> separate eligible overflow; conservative annex and chapter matching; the narrow snapshot-gap
> handling; provision-level excluded-evidence separation; the stricter handoff checker; the
> `config.yaml` restructure and validated settings loader; R12 and R13; the 414-file protected
> scope. Decisions recorded with the approval:
>
> - **A. No parser field for document-specific versus general gap questions.** The conservative
>   handling stays (`request_scope_undetermined`) and the ambiguity is recorded. Evidence
>   preparation and generation must respect the separate document-specific role
>   (`document_text_support`).
> - **B. The annex and chapter location limitation is accepted.** No reparse and no parent-section
>   metadata in Phase 5. Its impact is measured in Phase 6.
> - **C. Full-ranking RRF ordering for named-document allocation is approved.** It stays
>   reproducible and inspectable (`named_order`, basis `rrf_over_full_rankings`) and is never
>   presented as an ordinary fused score.
> - **D. The `config.yaml` restructure is fully approved.** Every later implemented stage uses the
>   validated settings architecture (`src/retrieve/settings.py`).
> - **E. No incremental BM25 optimisation.**
>
> S3 and S5 development is closed.

> **Reranker investigation and benchmark, 2026-12-23 (the S6 brief). Not implemented; awaiting
> approval.** Measurements: `findings.md` F22, `data/notes/phase5_s6_rerank_benchmark.json`,
> harness `src/retrieve/benchmark_rerank.py` (benchmark only), tests
> `tests/test_benchmark_rerank.py`.
>
> **Contradictions found (reported, not resolved here):**
>
> 1. **Numbering.** The brief calls cross-encoder reranking S6. In this plan and `CLAUDE.md` §14,
>    S6 is graph closure, amendment annotation, entity scope and the source-quality registry, and
>    the reranker is S7 (`src/retrieve/rerank.py`). The reranker does not depend on the S6 below,
>    so the order can be swapped; the numbering is a decision (D-S6a).
> 2. **The source-quality registry does not exist.** `data/graph/source_quality.jsonl` is only
>    proposed (§6.4, S6 below). S5 pools carry empty `source_quality` and `source_defects` lists
>    and the limitation `source_quality_registry_not_built`. The reranker can only pass the fields
>    through.
> 3. **"5, up to 8" is threshold-based** (§4.D: 8 "when several distinct paragraphs pass the
>    reranker threshold"; §4.H: τ). The brief forbids a threshold. A threshold-free rule is
>    proposed below (D-S6c).
> 4. **The §4.E header.** §4.E puts `[title | clause label]` before the passage. D-S3b and the
>    brief make the exact `SearchEntry` text the input. The header also gives members of one
>    identical-text group different inputs (37 of 1,167 pool groups), so one text could no longer
>    be scored once. Measured, not adopted (D-S6b).
> 5. **§4.E `max_length` 1,024 was an estimate.** 9 of 1,167 pool pairs and 6 corpus texts exceed
>    it; the measured maximum is 1,430 (F22).
> 6. **No reranking stub or contract exists.** `Stage.RERANKED` is the only trace of it in
>    `contracts.py`; `config.yaml` has `not_implemented.rerank.top_k_rerank: 5`, which nothing reads.
>
> **What the S5 handoff gives the reranker [Verified].** Per distinct eligible set (`search_key`):
> `pool` = the fused 30 plus forced groups (`origin`, `forced_reasons`: `named_document`,
> `named_paragraph`, `named_container`), each with the exact `SearchEntry` text, dense, BM25 and
> RRF ranks and scores, every member's identity, pieces, source segments, cut provisions,
> validity and units, and empty `source_quality` / `source_defects`. `fused_overflow` and
> `named_overflow` hold eligible groups outside the pool. Segments point to searches and carry
> their own status, `applicable_rule_support`, `supporting_groups`, `document_text_support`,
> `coexisting_editions`, `excluded_evidence` and limitations. `relationship_evidence` is
> top-level. No comparison- or complex-question output budget is defined anywhere: budgets are
> per segment.
>
> **Proposed S6 ranking contract (`s6-rerank-1`) [Proposed].**
>
> - **Input and scope.** The S5 result, unchanged, after `handoff.check` passes. Reranking runs
>   once per distinct search, over exactly its `pool` (fused and forced). Segments that share a
>   search share its ranking by reference; each keeps its own S5 status, support and limitations.
> - **Scoring input.** The question exactly as asked (`result.question`, the S5 search text) and
>   the group's exact `SearchEntry` text, as a tokenizer pair. No header, prefix, date, status or
>   note. One score per text group; every member keeps its own identity and validity.
> - **Score.** The raw logit, stored as `rerank_logit`. No transform in the contract, no
>   threshold, no refusal decision.
> - **Query-scoped reuse.** A per-query table keyed by
>   `sha256({model fingerprint, exact question, exact text})`. The fingerprint covers model id,
>   revision, weights and tokenizer hashes, dtype, device, input format, truncation setting,
>   length guard and attention implementation. Each key is scored once, at batch size 1, so a
>   score never depends on which segment or batch produced it. The table records which searches
>   used each key. It is never persisted or shared between questions, and it carries the number
>   only: never eligibility, provenance, members, forced reasons or support.
> - **Order.** Logit descending; exact ties by S5's stable identity (smallest member entry id),
>   then text hash. `rerank_position` 1..n over the whole pool.
> - **Outputs per search, beside S5's fields** (S5's fields are not edited; a digest of them is
>   checked):
>   - `reranked`: every pool group with `rerank_position`, `rerank_logit`, and its S5 origin,
>     fused rank, RRF score, dense and BM25 ranks and scores, and forced reasons, copied.
>   - `ordinary_evidence`: positions 1 to 5. `extended_evidence`: positions 6 to 8, reported
>     separately, so Phase 6 can measure top 5 (R13) and top 8 (R3) apart. The generation stage,
>     not the reranker, decides whether a question uses the extended set (D-S6c).
>   - `mandatory_evidence`: every group forced for `named_paragraph` or `named_container` that is
>     not in positions 1 to 8, with its reason and its own rerank position, kept apart, never
>     counted against a budget and never described as a ranked result (R12). For a named
>     document with no group in positions 1 to 8, its best-reranked group is added with reason
>     `named_document_best` (D-S6d). Its other forced groups stay in `reranked` only.
> - **Support is never changed.** `applicable_rule_support`, `supporting_groups` and
>   `document_text_support` are S5's. In a `snapshot_gap` segment the ranking exists, every item
>   carries `supports_applicable_rule: false`, and `document_text_support` groups are listed in
>   reranked order as what that document provided.
> - **Overflow is not reranked.** A later evidence-sufficiency step may call
>   `request_overflow(result, segment, text_hashes, reason)`: only hashes in that segment's own
>   search's `named_overflow` or `fused_overflow`, re-checked with the handoff rules, scored with
>   the same scorer and table, and returned in a separate `requested_overflow` list with the
>   request reason. They never take an ordinary rerank position, and the trace records each
>   request. S6 itself makes no request.
> - **Not reranked, carried unchanged:** `excluded_evidence`, `relationship_evidence`,
>   `coexisting_editions`, date limits, plan issues, snapshot-bound fields. The reranker never
>   reorders by recency; an edition outside the top 8 stays a recorded limitation.
> - **Source quality.** `source_quality` and `source_defects` are copied per group unchanged. They
>   are not scoring input and never filter, reorder or replace anything. Until the registry
>   exists the S5 limitation stays.
> - **Pieces.** A cut or combined entry is scored as its whole text; `pieces` and
>   `source_segments` are carried, so a card still shows separate pieces.
> - **Length.** Guard 2,048 tokens (measured maximum 1,430). A longer pair raises and is never
>   truncated. Proposed handling, not built, since no current input reaches it (D-S6e): a
>   multi-piece entry is scored piece by piece, every piece score recorded, the group placed by
>   its best piece and flagged `scored_by_piece`; a continuous text over the guard is placed
>   after every scored group with reason `unscored_over_length`, never dropped.
> - **Checker** (`rerank_check`, like `handoff.check`): reranked set equals the pool per search;
>   positions 1..n; ordinary and extended are the first positions; mandatory groups are forced
>   ones; no overflow or excluded group appears unless requested; identical keys have identical
>   logits across searches; S5 fields, support and source-quality lists unchanged; logits finite.
> - **Trace:** per search, seconds, pairs scored and pairs taken from the table.
>
> **Proposed configuration [Proposed; not active].** A validated `retrieve.rerank` block read by
> `settings.py` with the same strict schema (every key required, unknown keys refused, ranges
> checked), replacing `not_implemented.rerank`; `models.reranker` must equal its model (tested):
>
> ```yaml
>   rerank:
>     model: BAAI/bge-reranker-v2-m3
>     revision: 953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e
>     weights_sha256: d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286
>     tokenizer_sha256: 69564b696052886ed0ac63fa393e928384e0f8caada38c1f4864a9bfbf379c15
>     device: cpu
>     dtype: float32
>     threads: 8
>     batch_size: 1
>     max_length: 2048          # refuse above; never truncate
>     input: searchentry_text   # no header (D-S6b)
>     ordinary_budget: 5
>     extended_budget: 8
>     score_reuse: query_scoped
> ```
>
> Generation settings stay in `not_implemented`.
>
> **Decisions needed before implementation:** D-S6a numbering; D-S6b no header (recommended) or
> the §4.E header; D-S6c ordinary 5 plus extended 6 to 8, threshold-free (recommended); D-S6d the
> mandatory-evidence rule; D-S6e the over-length strategy; D-S6f batch size 1 on CPU, float32
> (recommended); D-S6g whether a 1 to 2 minute comparison latency is acceptable for the demo.

> **Reranker approved, 2026-12-23. Decisions recorded.** The investigation and benchmark were
> approved, and production S7 reranking was built (below, "S7 as built").
>
> - **D-S6a.** The plan's numbering stands: graph annotation and the source-quality registry are
>   S6; cross-encoder reranking is **S7**. S7 is completed before returning to S6. The benchmark
>   files keep their `s6` names for traceability, with a note (C59). Where the block above says
>   "S6" for the reranker, read S7; its contract is `s7-rerank-1`, not `s6-rerank-1`.
> - **D-S6b.** Scoring inputs are the exact original question and the exact `SearchEntry` text.
>   No title, clause label, date or other metadata is prepended (§4.E's header is not used).
> - **D-S6c.** Threshold-free: ordinary evidence is reranked positions 1 to 5, extended 6 to 8.
> - **D-S6d.** Mandatory evidence is kept whatever its position (S7 as built, below).
> - **D-S6e.** A 2,048-token input limit, no silent truncation, and the over-length fallback
>   (pieces on their own boundaries for multi-piece entries; otherwise unscored, never dropped).
> - **D-S6f.** CPU, float32, 8 threads, batch size 1, raw logits, query-scoped score reuse.
> - **D-S6g.** The measured latency is acceptable for the research configuration. Interactive
>   demo optimisation is deferred until the whole pipeline has been benchmarked.
>
> Not investigated, by instruction: other rerankers, quantisation, GPU execution.

**S6. Graph closure, amendment annotation, entity scope, source-quality registry.**

> **Built 2026-12-23 as a read-only annotation layer:** see "S6 as built" after S7. Amendment
> pull-in and masking and `entity_scope` are not built, because the S6 brief forbids changing candidates.

1. **Builds:** closure windows (already in S1 tables) switched on as row 3; amendment pull-in and
   masking; `entity_scope`; `data/graph/source_quality.jsonl` with its quotation check.
2. **Why:** §6.
3. **Uses:** the graph, the overlay, findings F15 and F16.
4. **Files:** `src/retrieve/annotate.py` (new), `src/graph/build_source_quality.py` (new), tests.
5. **Requirement recorded in the S5 review (not implemented):** the cross-encoder may reuse a score
   for an identical (question, text) pair across segments and comparison sides, but only when the
   model, its revision and the exact inputs are identical. Reuse shares the number only. It never
   merges segment-specific eligibility, provenance, member identities, forced reasons or support
   status, and each segment's top 5 is still chosen from that segment's own pool. Source-quality
   annotations attach to a card's `source_quality` and `source_defects` lists without changing its
   text, members or eligibility.
5. **Tests:**
   - 12382 closed on and after 2025-05-08 under the graph rows only
   - a `consolidates` edge never excludes anything
   - 9773 is flagged with a verified quotation
   - an HFC question shows NBFC cards as scope mismatches
6. **Proof:** the change in retrieval numbers between rows 2 and 3, separately for point-in-time.
7. **Before S7:** approval of the reranker download.

**S7. Reranker.**

1. **Builds:** a cross-encoder over the fused 30.
2. **Why:** ablation row 4.
3. **Uses:** `bge-reranker-v2-m3`, after download.
4. **Files:** `src/retrieve/rerank.py`, tests.
5. **Tests:** deterministic scores across two runs; headers contain no date or status field.
6. **Proof:** latency per query; retrieval numbers for row 4.
7. **Before S8:** approval of the model pull.

> **S7 as built, 2026-12-23 (before S6, D-S6a). Awaiting architecture review.** The "header" test
> in item 5 is replaced by "the scoring input is exactly the question and the `SearchEntry`
> text" (D-S6b). Measurements: `findings.md` F23, `data/notes/phase5_s7_pipeline_benchmark.json`.
>
> **Files.**
>
> | file | role |
> |---|---|
> | `src/retrieve/rerank_model.py` | model interface only: `RerankConfig` (no defaults), `verify_files` (pinned revision, safetensors only, full SHA-256 of weights and `tokenizer.json`), `CrossEncoder` (load, `pair_length`, `score`, `release`), `check_output` |
> | `src/retrieve/rerank.py` | S7 contract `s7-rerank-1`: `ScoreTable` (query-scoped reuse), `score_group` (over-length fallback), `rank_pool`, `Reranker.rerank`, `RerankRun.request_overflow` |
> | `src/retrieve/rerank_check.py` | the strict check of an S7 result against its S5 handoff |
> | `src/retrieve/session.py` | model lifecycle: `PipelineSession` (`resident` or `sequential`), explicit load, reuse and release of bge-m3 and the reranker |
> | `src/retrieve/benchmark_pipeline.py` | integrated S5 + S7 benchmark (timing, memory, harness agreement); not pipeline code |
> | `src/retrieve/settings.py`, `config.yaml` | `retrieve.rerank`, validated like the rest; `load_rerank()`; `not_implemented.rerank` removed |
> | `tests/test_rerank.py`, `tests/test_settings.py` | contract tests with a fake scorer, deliberate checker violations, a small real-model check; configuration validation |
>
> **Contradictions found at implementation, and how they were resolved (reported first):**
>
> 1. *Snapshot-gap pools.* §S5 ranks gap pools; the S7 brief forbids promoting gap evidence to
>    ordinary evidence. Gap pools are scored, but `ordinary_evidence` and `extended_evidence`
>    stay empty there. S5's `document_text_support` groups go to `document_text_evidence` (first
>    8 in reranked order) and the rest to `context_evidence` (first 8), all marked not
>    supporting. Segments S5 did not search are never scored.
> 2. *Cut entries.* The brief's fallback names combined-provision entries. A `spans_cut` entry
>    with several retained pieces is also "separate passages" by the `SearchEntry` contract, so
>    any multi-piece entry takes the piece fallback; only a single-piece entry is "continuous".
> 3. *Overflow records carry no text.* S5's `named_overflow` and `fused_overflow` hold hashes,
>    ranks and members only. `request_overflow` rebuilds each requested group from the loaded
>    entries, after checking the hash is in that segment's own overflow lists and every member is
>    eligible on the segment's first and last day with `SearchData.eligible` (the existing
>    engine; no second one).
> 4. *Fingerprints.* `retrieve.rerank` is validated with the `retrieve` block, but the S5
>    fingerprint does not include it, so S5 results keep their fingerprint
>    (`fbe02432…`, the value F22 recorded); S7 has its own (`RerankConfig.fingerprint`).
>
> **Contract `s7-rerank-1` (`rerank.py` docstring has it in full).**
>
> - **Input.** The S5 result, after `handoff.check` passes on the same `SearchData`. The S5
>   result is never edited: `result["retrieval"]` is it, and its digest is recorded and checked
>   (before and after). Only `retrieved` results are scored; other states return no scores.
> - **Scoring input.** `s5["question"]` (S5's search text, the question as asked) and the pool
>   card's exact text, as the tokenizer's sentence pair. Nothing prepended, nothing rebuilt.
> - **Score.** One raw float32 logit per pair, at batch size 1. Wrong shape, dtype or a non-finite
>   value raise. No transform, no threshold, no legal-validity decision.
> - **Query-scoped reuse.** Key = SHA-256 of {scorer fingerprint, exact question, exact passage,
>   `full` or `piece`}. The scorer fingerprint covers model id, revision, weights and tokenizer
>   hashes, device, dtype, threads, batch size, length limit, truncation, input representation,
>   score type, architecture, labels, attention implementation, position limit and library
>   versions. The table lives with one `RerankRun`, in memory, and holds numbers only. Each
>   search's ranking keeps its own members, reasons and support. Counted: candidate occurrences
>   (per segment), search occurrences, lookups, distinct scoring inputs, model evaluations, cache
>   hits.
> - **Over-length (D-S6e).** A pair of at most 2,048 tokens is scored whole. Above: a multi-piece
>   entry is scored piece by piece on the members' own piece boundaries (they must agree); the
>   best piece score ranks it, as `scored_by_piece` with `not_equivalent_to_full_passage: true`
>   and each piece's score or `piece_over_length`. No piece fits: `unscored`
>   (`no_piece_within_limit`). A continuous entry: `unscored` (`continuous_over_length`). An
>   unscored group keeps its text and members and has no number. No sliding window.
> - **Order.** Scored groups by logit descending; exact ties by S5 pool order (fused rank, then
>   forced in S5's order), then smallest member entry id, then text hash. Then unscored groups in
>   S5 pool order. `rerank_position` 1..n over the whole pool. S5 ranks and scores are copied.
> - **Evidence per segment.** Supported: `ordinary_evidence` 1 to 5, `extended_evidence` 6 to 8.
>   Gap: as in contradiction 1. Before the corpus: nothing (empty pool). `mandatory_evidence`:
>   every `named_paragraph` or `named_container` group not already listed, and for each named
>   document none of whose groups is listed, its best reranked group (`named_document_best`).
>   `mandatory` is a property of every item: a requested paragraph at position 7 is in
>   `extended_evidence` with `mandatory: true`. A group is in at most one list per segment.
>   `named_document_remaining` lists the named documents' other pool groups. Every item carries a
>   deep copy of its S5 card (exact text, members, pieces, validity, source-quality lists).
> - **Overflow.** Never scored automatically. `request_overflow(role, segment, hashes, reason)`
>   (contradiction 3), same scorer and score table, returned in `overflow_requests` and listed
>   on the segment; never an ordinary position; never mandatory. A released scorer must be
>   reloaded and passed in (same fingerprint). No sufficiency logic.
> - **Carried unchanged** (in `retrieval`): requested and supported dates, segments and
>   comparison sides, snapshot limits and snapshot-bound requested dates (also copied to the
>   segment and checked), UI conflicts, eligibility configuration, coexisting editions, forced
>   reasons, source-quality fields, excluded and relationship evidence.
> - **Checker** (`rerank_check.check`): the nine invariant groups in its docstring, each broken
>   deliberately in `tests/test_rerank.py`.
>
> **Settings.** `config.yaml` `retrieve.rerank`, every key required, unknown keys refused,
> only the implemented execution accepted (CPU, float32, batch 1, no truncation, exact-text input,
> raw logit, query-scoped reuse, pieces-then-unscored, safetensors), limit within [16, 8192],
> `1 <= ordinary < extended <= fused_budget`, `models.reranker` equal to the model. Its
> fingerprint is in every result. Generation stays in `not_implemented`.
>
> **Lifecycle** (`session.py`). `resident` keeps both models loaded; `sequential` releases bge-m3
> after the S5 query embedding and the reranker after S7. The reranker's weights are hashed once
> per session; a reload re-checks the snapshot and the tokenizer hash only. No service, no
> quantisation, no GPU, no Qwen. The application strategy is decided after the generation
> benchmark.
>
> **Measured (F23).** Resident totals: single date 33.0 s (19.1 s reranking, 8.8 s one-off
> reranker load), named document 61.7 s, full year 48.8 s (46 distinct pairs of 240 occurrences),
> comparison 84.0 s (78 of 390). Production equals the harness bit for bit on its 60 recorded
> pairs; rankings identical across processes and strategies. Resident peak 8.9 GB private (3.9 GB
> working set), never below 6.2 GB of system RAM free; sequential peak 6.7 GB, costing about
> 3–8 s per question in reloads. No over-length input in the four.
>
> **Limitations.** Latency is minutes for period and comparison questions on CPU (Phase 6 cost:
> about 1 to 1.5 minutes per comparison question per reranker row). The over-length fallback is
> exercised only by synthetic tests; no real entry reaches it. Piece scoring is not a full-passage
> score. Gap pools are scored for document text and context only. Overflow is never expanded
> automatically; no sufficiency rule exists. Source-quality fields are empty until S6. The
> lifecycle strategy waits for the generation benchmark.

> **S7 approved, 2026-12-23.** Approved as built: C59, C60, contract `s7-rerank-1`, exact question
> and exact `SearchEntry` text as the only scoring inputs, CPU float32 with 8 threads and batch size
> 1, query-scoped score reuse, the over-length fallback (by piece, else unscored), threshold-free
> top 5 and top 8, mandatory retention, controlled overflow, separate retrieval and reranker
> fingerprints, the explicit model lifecycle, R14 and the integrated benchmark
> (`phase5_s7_pipeline_benchmark.json`). Both the resident and the sequential lifecycle are kept.
> Resident is the provisional default for retrieval only; the final choice waits for the Qwen
> benchmark. By instruction, nothing more was done on the single-date timing variation, reranker
> speed, budgets or other models.
>
> **Two targeted S7 corrections, 2026-12-23: contract `s7-rerank-2`, a strict superset of
> `s7-rerank-1`.**
>
> - **C61, gap scoring.** In a search used only by `snapshot_gap` segments, a group is scored only
>   if it can matter. That means it is named-document text (`document_text_support`), carries a
>   mandatory reason, or holds a member of a named document. Every other group is still listed in
>   pool order as context. It gets `score.status: not_scored`, reason
>   `snapshot_gap_not_applicable_rule_evidence`, and no number. The search records `not_scored`
>   and `scoring_scope: snapshot_gap_named_document_evidence_only`, and the result carries the
>   limitation `snapshot_gap_context_not_scored`. A search that any supported segment uses still
>   scores every group (`every_pool_group`). Ordinary evidence stays empty in the gap, and nothing
>   is promoted. On the development phrasings this applies to 3 gap searches and leaves 90 groups
>   unscored. The approved benchmark files were **not** rerun: their gap timings were measured
>   under s7-rerank-1, so they are now an upper bound. That is recorded here and not edited into
>   the files.
> - **C62, requested references.** `reference_resolution(pool)` sorts each named paragraph,
>   annex or chapter into one of three statuses:
>
>   | status | when |
>   |---|---|
>   | `confirmed` | the reference resolves to exactly one place |
>   | `ambiguous` | several headings, mixed kinds, one label on more than one distinct place, or none |
>   | `heading_only` | a container heading alone |
>
>   Every candidate is kept as mandatory with its provenance, and none is chosen. Items gain
>   `retention`, which is `confirmed_provision`, `reference_candidate` or `named_document_best`,
>   plus `resolves_requested_reference`, which is true only for a confirmed provision. Segments
>   gain `requested_references`, listing each candidate and the list that holds it. When a
>   reference is not confirmed, the result carries the limitation
>   `requested_reference_unresolved`. Nothing was reparsed and no parent-section metadata was
>   added. On the development phrasings the only requested reference is confirmed (12179
>   para 3.1(d), DEV-22), so ambiguity is exercised by synthetic tests only.
> - The checker adds invariants 10 (C61) and 11 (C62). `tests.test_rerank` adds two blocks with 8
>   checker negatives. The S7 limitation `source_quality_registry_not_built` is now
>   `source_quality_not_applied_here`, because S6 adds warnings separately.

> **S6 as built, 2026-12-23: read-only graph and source-quality annotation, contract
> `s6-annotate-1`. Awaiting architecture review.**
>
> *What changed from the S6 list above, and why (brief of 2026-12-23).* The brief forbids changing
> candidates, scores or eligibility. So **amendment pull-in and masking and `entity_scope` are not
> built**: either one would change candidate membership. Closure windows were already switched on
> in S1, and S6 only reads them. The plan's requirement 5 put warnings inside a card's
> `source_quality` and `source_defects` lists. Doing that would change the S5 and S7 digests, so
> warnings live in the S6 layer, keyed by member, and the card lists stay empty. The stub
> `src/retrieve/prune.py` (a Phase-1 TODO) is untouched: no second pruning or eligibility engine
> was made. The planned test "an HFC question shows NBFC cards as scope mismatches" belongs to
> `entity_scope` and is not built.
>
> *Files.*
>
> | file | role |
> |---|---|
> | `src/retrieve/annotate.py` | `AnnotateConfig`, `GraphIndex`, `Registry`, `annotate`, `temporal` |
> | `src/retrieve/annotate_check.py` | 11 invariants, then a full recomputation |
> | `src/graph/build_source_quality.py` | registry builder and verifier, `--check` |
> | `data/graph/source_quality.jsonl` | `sq-registry-1`, 1 entry (new file, outside the 414 protected files) |
> | `src/retrieve/measure_annotate.py` | coverage and cost, writes `data/notes/phase5_s6_annotation_report.json` |
> | `tests/test_annotate.py` | the tests |
>
> Settings are `config.yaml` `retrieve.annotate` (`registry`, `registry_enabled`, `chain_depth: 6`),
> validated by `settings.py` and loaded with `load_annotate()`.
>
> *Contract.* `annotate(result, graph, registry, cfg)` takes an S5 handoff or an S7 result. One
> function, `_group`, annotates every card, and two adapters list the items. For S5 the items are
> the pool. For S7 they are the ordinary, extended, mandatory, document-text and context lists,
> the named-document remainder and requested overflow. Overflow is never expanded. The output
> records the input digest (checked unchanged), the S5 digest, the settings fingerprint, the graph
> fingerprint (sha256 of 8 files) and the registry description. It holds:
>
> - `relationships`: keyed by a derived `relationship_id` (`rel:` plus 16 hex digits of the
>   natural key). The records store no id; the key is unique by test.
> - `documents`.
> - `segments[].items[].members[]`: for each member, its copied validity and window ends,
>   `eligibility_closure`, the temporal position of every relationship, and
>   `source_quality_warnings`.
> - `coexisting_editions`, `excluded_evidence`, `relationship_evidence`, `document_candidates`
>   and `official_relationship_request`.
> - `limitations`.
>
> *Direction and identity.* A→B always means that B acted on A. The superseded identity is
> endpoint-aware (§5, C6), and only three identities count as resolved:
>
> | identity | rows |
> |---|---:|
> | `link_matches_document` | 214 |
> | `joined_by_official_list` | 35 |
> | `joined_by_review` | 7 |
> | `document_id_outside_corpus` | 339 |
> | `reference_only` | 71 |
> | `link_endpoint_differs` | 10 |
>
> The 10 `link_endpoint_differs` rows are `consolidates` edges that link `BS_CircularIndexDisplay.aspx?Id=N`
> while the graph joins NotificationUser Id=N (F24). S5's `document_evidence` joins by bare id, and
> such rows are annotated as `identity_unverified`.
>
> *Dates.* Each relationship has a date kind:
>
> - `source_stated` (72)
> - `assumed_issue_date` (285)
> - `publication_date_unknown` (37, sensitivity only)
> - `inherited_from_older_instrument` (268, the older instrument's date, not the relationship's)
> - `unknown` (14)
>
> Against a segment, the presentation is one of:
>
> - `occurred_by_segment_source_stated`
> - `occurred_by_segment_if_assumed_date_holds`
> - `timing_unverified_publication_date_unknown`
> - `occurs_during_segment`
> - `later_known_retrospective_only`
> - `timing_unknown_not_assumed_to_have_occurred`
>
> The relationship's date never becomes the applicable date of any evidence. An eligibility
> closure is read from the card's own `window_end`, matched to its relationship, and marked
> `closes_after_segment` or `closed_on_or_before_segment`.
>
> *Closure.* `closure_capable` comes from `eligibility.closure_from_relationship` (61, all of them
> rows with `closes_superseded`). Admission comes from `CLOSURE_BASES_ALLOWED`, and the label is
> one of:
>
> | label | rows |
> |---|---:|
> | `headline` | 9 |
> | `labelled_assumed_dates` | 15 |
> | `sensitivity_only` | 37 |
>
> 15 closures fall on a resolved corpus document. Chains follow closure-capable relationships
> only, up to `chain_depth`, and are flagged `multi_step_path` past one step.
>
> *Registry.* `sq-registry-1` holds one entry, SQ-0001: 9773 paragraph 23 (`9773::clau-33`) prints
> notification 018's words under footnote 7, which cites 017 (both in 9658). Every quotation, and
> the footnote link in the raw page, is verified by the builder. Other candidates were read and
> rejected (docstring of `build_source_quality.py`). A warning attaches to a member whose own
> document and unit the entry names, never to the whole document or to other members of an
> identical-text group. It affects nothing: not text, ranking, eligibility or refusal.
>
> *Coverage* (`phase5_s6_annotation_report.json`, computed from the files):
>
> | | n | documented | closure-capable replacement | names an unresolved target | no known relationship |
> |---|---:|---:|---:|---:|---:|
> | withdrawn documents | 281 | 182 | 15 | 85 | 99 |
> | live Directions | 13 | 0 | 0 | 0 | 13 |
> | searchable entries | 5,013 | 2,750 | 257 | 1,417 | 2,263 |
>
> The middle three classes overlap. "No known relationship" is never "independent". The registry
> warns 1 of 5,013 entries.
>
> *Cost* (44 S5 and 35 S7 development handoffs, with the fixed fake scorer):
>
> | measure | value |
> |---|---|
> | graph load | 1.1 s, 34 MiB traced peak |
> | annotation, median | 0.017 s (S5), 0.020 s (S7) |
> | annotation, maximum | 0.19 s |
> | traced peak per annotation | 1.7 MiB median, 15.8 MiB maximum |
> | output size | 0.27 MB median, 1.46 MB maximum |
>
> No optimisation was attempted. All 79 annotations pass the checker.

> **S6 approved (2026-12-23, S8-A brief).** Approved as built:
>
> - read-only graph annotation, in a separate versioned layer (`s6-annotate-1`);
> - direction and date provenance on every relationship;
> - bounded chains (`closes_superseded` only), with no inferred replacement;
> - coexisting editions and graph uncertainty kept, never resolved by recency;
> - relationship evidence and excluded evidence kept in separate roles;
> - SQ-0001 with its narrow, per-member warning;
> - one implementation for S5 and S7; fingerprints and the checker;
> - C61 to C63, with the clarifications below (C64, the C63 containment check);
> - R15; the measured coverage and performance.
>
> Warnings stay in the S6 layer, and S5 and S7 results are never mutated. Incomplete graph
> coverage is accepted as measured. The registry is not to grow without independently verified
> source defects.
>
> **Cleanup before S8-A (2026-12-23).**
>
> - *Gap scoring basis (C64).* `scoring_scope` scores a gap-only search's group for document
>   identity alone: S5's `document_text_support`, or a withdrawn-corpus member of a named
>   document. A mandatory reason or a reference candidate never justifies a score by itself. The
>   outcome is the same on every valid handoff, because a forced provision's document is always
>   named and always a member of its group. New tests call `scoring_scope` on hand-made pools.
> - *Reference statuses reach S8.* `confirmed`, `ambiguous` and `heading_only` are kept apart
>   in the evidence bundle. Mandatory retention is not resolution (`tests.test_evidence`, cleanup B).
> - *C63 containment, verified on the real graph.* For all 10 `link_endpoint_differs` rows:
>   none closes anything (all are `consolidates`, `does_not_close`); no eligibility closure is
>   keyed on them; none is indexed under the corpus document (`GraphIndex.by_doc`); none is in a
>   chain; editions come from S5's title grouping, not the graph; S6's official-relationship
>   statement uses `by_doc`, so only resolved identities.
>
>   One residual path remains. S5's `relationship_evidence` joins by bare id, and seen from the
>   superseding side (doc 5072 named) S6 sets `identity_verified: true`, because the named
>   document's own role is certain. S8-A therefore never takes `identity_verified` as
>   verification of the pair: a relationship record is `verified_relationship_evidence` only when
>   *both* identities resolve (`relationships[rid].superseded.resolved` and the superseding
>   document in the corpus). Otherwise it is `relationship_identity_unverified`. No S6 change,
>   and no graph rebuild.
> - *`src/retrieve/prune.py` removed.* It was a TODO stub that nothing imported. Superseded
>   post-retrieval pruning is replaced by **closure before ranking**: a closure-capable
>   relationship ends a unit's eligibility window (S1, rule 7), so a closed document never
>   reaches ranking. Nothing is pruned after retrieval, and what was excluded stays visible as
>   `excluded_evidence` (§F, CLAUDE.md §7).
> - *UTF-8 test output.* `tests/__init__.py` reconfigures stdout and stderr to UTF-8 (strict), so
>   `python -m tests.<name>` no longer fails on "₹" under a cp1252 console or redirect (C60, the
>   S6 log). No regulatory text is changed.

**S8. Generation and verification.** *(Split, 2026-12-23, into internal work packages; the
stage numbers stay: S8-A evidence preparation and preliminary sufficiency checks; S8-B the Qwen
environment and generation benchmark; S8-C production generation, answer verification and
integration. Only S8-A is built.)*

1. **Builds:** evidence cards, prompts, Ollama client, verifier, refusal gate, generation cache.
2. **Why:** rows 5 and 6, and the demo.
3. **Uses:** Qwen2.5-14B-Instruct.
4. **Files:** `src/generate/*`, tests with a **fake model**, so they run with no LLM.
5. **Tests:** the verifier accepts and rejects hand-made answers for each check V1–V7; the gate refuses
   when the ledger shows only `content_incomplete`.
6. **Proof:** a measured throughput benchmark on 10 prompts; a smoke run on the development set only.
7. **Before S9:** throughput accepted, or the run plan changed.

> **S8-A inspection (2026-12-23, before implementation).** The approved contracts were read
> (S0 `contracts.py`, §H above, S5 `s5-handoff-1`, S7 `s7-rerank-2`, S6 `s6-annotate-1`).
> Contradictions, reported and not resolved silently:
>
> 1. **The S0 `EvidenceCard` cannot hold what S5 and S7 hand over.** It has one unit and one
>    date. A retrieved group is one exact `SearchEntry` text shared by several source identities
>    (`members`), and a period has several segments. S0's card is **left unchanged**. S8-A adds a
>    new versioned contract, `s8-evidence-1`, beside it: one card per (segment, group), and one
>    citation per member. S0's `entity_scope`, `scope_mismatch`, `amended_after_text`,
>    `masked_provisions` and `conflict` are not filled. Their S8-A counterparts are the per-member
>    `scope`, `documented_amendments` (no masking) and S6's warnings.
> 2. **§H's sufficiency gate uses a reranker-score threshold τ.** S7 was approved without a
>    threshold (D-S6c), and this brief forbids score thresholds. S8-A applies none. Its
>    structural checks never read a score. Recommendation: drop τ, or decide it at S8-C on
>    development data only.
> 3. **§H's card says "In force on the requested date: yes".** The validity S5 carries is
>    *eligibility* under the configuration, not a legal finding. S8-A copies the validity window
>    and each unit's `start_date_state`, and never writes "in force".
> 4. **§H maps `current_rule_outside_corpus` from "relevant units all withdrawn".** Relevance is
>    semantic. A structural check cannot establish it, so S8-A never proposes that code.
>    `ambiguous_relationship` is proposed only as a *candidate*, for a relationship whose identity
>    is unverified (C63). That is narrower than §H's "several candidate edges".
> 5. **The overflow mechanism cannot reach the pool remainder** (F25). The S5 pool holds 30
>    fused groups and S7 lists 8. `RerankRun.request_overflow` accepts only groups *beyond* the
>    pool (`named_overflow`, `fused_overflow`). Pool positions 9 to 30, already ranked by S7, are
>    reachable by no list and no request, so a targeted expansion jumps to fused rank 31. S8-A
>    reports them as `pool_unlisted` (not expandable) and changes nothing in S7. Adding
>    `pool_remainder` as an expansion source is **proposed for approval**.
>
> File layout, built as proposed:
>
> | file | role |
> |---|---|
> | `src/generate/evidence.py` | `EvidenceConfig`, `prepare`: S5/S7 adapters, cards, citations, roles, selection, amendments, editions, records |
> | `src/generate/scope.py` | `ScopeIndex` (`s8-scope-1`): explicit applicability statements and passage exclusions |
> | `src/generate/sufficiency.py` | structural checks, period and comparison coverage |
> | `src/generate/expansion.py` | `Broker` (`s8-expansion-1`): bounded, caller-driven expansion |
> | `src/generate/generation_input.py` | `s8-generation-input-1`: the model-independent input |
> | `src/generate/evidence_check.py` | invariants, then full recomputation |
> | `src/generate/measure_evidence.py` | `data/notes/phase5_s8a_evidence_report.json` (F25) |
>
> `answer.py` and `prompts.py` stay TODO stubs (S8-C).

> **S8-A as built (2026-12-23).** Contract `s8-evidence-1`. Settings: `config.yaml`
> `retrieve.evidence`, validated by `settings.py` (`load_evidence()`); the budgets must equal
> S7's. Checker: `evidence_check.check`. Tests: `tests.test_evidence`.
>
> *Input.* A validated S5 handoff or S7 result, and its S6 annotation, whose recorded input
> digest must match. The digests of both are recorded and checked before and after; nothing is
> written to either. One code path serves S5 and S7 (`prepare`). Only the selection adapter
> differs.
>
> *Cards (`E<n>`).* One per (segment, group); the same text in two segments is two cards linked
> by `same_text_as`. Each holds the exact `SearchEntry` text (`content_type: source_text`), its
> band, budget position, role, retention and reference resolution, and its ranking provenance.
> Each ranking field has a state: `present`; `not_applicable` (it does not exist in this
> configuration, such as S5 scores); `not_computed` (S7 `not_scored`); or `unknown` (the input
> does not carry it).
>
> *Citations (`E<n>.<k>`, pieces `E<n>.<k>:p<j>`).* One per member source identity, in entry-id
> order. Each carries:
>
> - the page identity from the list URL, never rebuilt;
> - the clause, and the units with `start_date_state` (only `stated` and
>   `stated_for_this_provision` are `established`);
> - mutability and `text_as_of`, and the validity window;
> - the S6 relationships, each with its counterpart's identity state;
> - eligibility closures, and warnings for this member only;
> - documented amendments, institution scope and edition group.
>
> A combined entry keeps its pieces apart, as exact spans into the card text.
>
> *Roles.*
>
> | role | where |
> |---|---|
> | `applicable_rule_evidence` | a supported segment |
> | `document_specific_evidence` | a named document's own text in the gap |
> | `historical_context` | gap context |
> | `ambiguous_reference_candidate` | retained only for an unresolved reference |
> | `verified_relationship_evidence`, `relationship_identity_unverified` | `R<n>` |
> | `withdrawal_evidence` | `W<n>`: an upper limit, never a rule's end date |
> | `excluded_legal_end`, `excluded_not_yet`, `excluded_start_unknown`, `unavailable_historical_content` | `X<n>` |
>
> None of the records supports an applicable-rule claim.
>
> *Selection.* S7: its own lists, unchanged. S5 (`fused_rank_order`, documented as an equivalent
> policy, not a reranking):
>
> - fused groups by fused rank, 1 to 5 ordinary and 6 to 8 extended;
> - an unlisted group forced for a named paragraph or heading is mandatory;
> - a named document with no listed group keeps its first pool group (`named_document_best`);
> - in the gap, the first 8 document-text groups and the first `context_budget` other groups, in
>   pool order.
>
> The named-document remainder is kept by reference. No final token budget is applied.
>
> *Institution scope (`s8-scope-1`).* The only source is an explicit statement under an
> *Applicability* heading ("These Directions shall be applicable / apply to …"), plus "(not
> applicable to …)" clause headings. Statuses:
>
> - `explicit_applicable`;
> - `ambiguous_or_mixed`: an enumerated list, a partly applicable part, a category that is not
>   the head of the subject (10621, auditors of NBFCs), or no known category;
> - statement exceptions are kept unlocated (12939, Chapter IX).
>
> A subset exclusion ("HFCs in Upper Layer") gives `overlap_not_established`, never `mismatch`.
> Titles never establish scope (`title_establishes_scope: false`). Comparison with the question's
> *positive* categories gives `match`, `mismatch` (other top-level categories only),
> `overlap_not_established` (HFC and CIC within NBFC, F16; sub-types that differ) or
> `scope_not_established`. A mismatch carries `staleness: not_applicable`. No filter is added.
> Coverage: 21 documents carry a statement, 13 of them explicit.
>
> *Amendments.* An `amended_by` or `partially_withdrawn_by` relationship gives a
> `documented_amendments` record: the provision named (9 of 60 such rows name one), the location on this
> passage marked `provision_named_not_located`, no masking, no pull-in, no invalidation. The
> passage text is shown as held.
>
> *Structural sufficiency.* This needs no entailment engine and no thresholds, and it never
> refuses on its own. Overall status: `invalid_input`, `clarification_required`,
> `unsupported_request`, `relationship_only_undated`, `no_structural_evidence`,
> `partially_available` or `ready_for_generation_assessment`. Findings carry:
>
> - `severity` (`blocks_part`, `limits_answer`, `informational`);
> - `refusal_code_candidate`, `resolvable_by_retrieval` and `partial_answer_possible`.
>
> Each segment gets a structural status, and each endpoint a day-level period coverage. A
> comparison is `both_sides_available`, `one_side_available`, `neither_side_available` or
> `side_absent_open_ended`. `semantic_sufficiency` is always `not_assessed`. A withdrawn named
> document that is not eligible only *limits* the answer when its withdrawal or legal-end records
> exist (DEV-18, "is X still applicable?").
>
> *Expansion (`s8-expansion-1`).* `Broker.opportunities` lists the possibilities and requests
> nothing. A caller names the segment, the groups and a reason:
>
> - S7 goes through `RerankRun.request_overflow` unchanged, then is re-annotated;
> - S5 gets a separate expansion layer, with cards from `rerank.overflow_card` (eligibility
>   re-checked on the segment's first and last day, not scored) or the named-document remainder.
>
> Expanded groups are `requested_expansion`, never ordinary, extended or mandatory, and never
> count against a budget. **Bounds proposed for approval:** 1 request per segment and 3 groups
> per request (`status: proposed`). There is no autonomous loop.
>
> *Generation input (`s8-generation-input-1`).* Three channels:
>
> - `task`: the parse and plan;
> - `evidence`: exact text only, plus citation metadata marked as metadata;
> - `constraints`: codes and ids only.
>
> It also carries the boundary statement that source text is evidence, never instructions. No
> prompt, no model. The checker rejects evidence text outside the evidence channel, source text
> in citation metadata, and an allowed id that does not resolve.
>
> *Checker.* Eleven invariants: digests and fingerprints; id shape and uniqueness; exact text
> and members per segment; bands and budgets; roles; reference resolution; records;
> scope; amendments; sufficiency; then full recomputation. About 25 negative tests.
>
> *Measured* (F25, `phase5_s8a_evidence_report.json`; development phrasings only; not accuracy).
> 44 S5 and 35 S7 bundles. The checker passes on all 79, and S5 and S7 give the same structural
> status on every phrasing:
>
> | measure | value |
> |---|---|
> | preparation time | median 0.03 s, maximum 0.39 s |
> | traced peak per preparation | 2.0 MiB median, 16.4 MiB maximum |
> | scope index load | 0.9 s, 66 MiB |
> | cards per retrieved bundle | median 8, maximum 104 (13 segments) |
> | evidence characters per bundle (S7) | median 14,152, maximum 116,529 |
>
> At most 80% of a bundle's characters repeat the same text across segments.
>
> **Stop.** S8-B (Qwen environment and benchmark) and S8-C (prompt, generation, verification) are
> not started. Awaiting architecture approval.

> **S8-A approved, 2026-12-23 (S8-B brief §1).** Approved: C64–C66; the `s8-evidence-1` contract,
> now the authoritative evidence contract (S0's `EvidenceCard` is kept unchanged and marked legacy);
> one citation identity per source; separate roles; conservative institution scope; structural
> sufficiency with `semantic_sufficiency: not_assessed`; period and comparison coverage; the
> model-independent generation input; the checker; R16–R22; the measured results (F25). Removed
> permanently: the reranker-score threshold τ of §H, with no replacement threshold. Eligibility is
> never represented as a legal finding that a provision is in force (§H card wording amended).
> Expansion limits approved and active: one request per segment, at most 3 groups per request, at
> most 12 additional group occurrences per question, caller-driven only. Mandatory evidence is
> independent of them.
>
> **S8-B as built, 2026-12-23. Incomplete: no model run. Awaiting approval.**
>
> - **2B, expansion (`s8-expansion-2`).** The pool remainder is now reachable: S5 pool positions
>   9–30 and forced candidates not selected, in fused order, or the S7 ranking's unlisted groups
>   in rerank order. Their scores, ranks, identities, eligibility and provenance are copied, never
>   rescored (`rescored: false`). Untargeted overflow is refused while unrequested pool remainder
>   remains. A request naming a specific missing source, provision or edition (`target`) may go to
>   overflow directly. Requests are per segment; duplicates and cross-segment requests are refused.
>   Checker invariant 4b enforces the per-segment, per-request and per-question limits.
> - **2C, C63 containment (C67, C68).** Endpoint-aware pair verification; the 10 cross-endpoint
>   rows can no longer appear as verified relationships. No graph rebuild.
> - **Model** obtained and identified (F26). **Compaction** `s8-compact-1`, lossless, with a
>   checker and negative tests (`tests.test_compact`).
> - **Harness** `src/generate/benchmark_generation.py` (isolated). Provisional prompt
>   `s8b-prompt-1`, provisional schema `s8b-answer-schema-1`, 10 cases plus one injection check,
>   expectations declared before any run (digest `570480c9…`). Memory guard and watchdog.
> - **Not run:** the guard refused both 4,096 and 8,192 on commit (F26). §§10–12 of the brief
>   (latency, reproducibility, output evaluation, lifecycle switching) are therefore unmeasured.
>   They run with one command once at least about 12 GB of RAM and 11 GB of commit are free
>   (`… run --work DIR --contexts 16384`; 16,384 also needs a footprint check, see below).
>
> **Production generation: proposed, not approved, not built.**
>
> | item | proposal |
> |---|---|
> | model, backend | Qwen2.5-14B-Instruct Q4_K_M through Ollama's HTTP API; no other service |
> | context | the smallest of 16,384 or 32,768 that holds counted prompt tokens + 1,024; never 8,192 for an evidence-bearing answer (F26) |
> | over 31,744 prompt tokens | segment-wise generation: one call per segment (or comparison side), each with that segment's cards and all records and constraints, then a deterministic merge; nothing is cut |
> | memory | the guard runs before every load; if it refuses, the answer is "generation unavailable", never a smaller context or a trimmed input |
> | lifecycle | sequential: bge-m3, release, reranker, release, then Qwen (load ≈20 s), kept alive across a batch; never co-resident with the retrieval models on this host |
> | decoding | temperature 0, fixed seed, `num_predict` 1,024, the schema as Ollama's `format` |
> | input | `s8-compact-1` of a new `s8-generation-input-2`, which adds the source-quality registry's `disclose` and `never` notes (metadata, not source text) |
> | expansion | caller-driven: an `unsupported_parts` entry whose finding is `resolvable_by_retrieval` may trigger one expansion request per segment, then one regeneration |
> | verification | deterministic checks after generation (ids exist; quoted values occur in the cited text; roles, segments and sides; relationship verification; no "in force" wording). On failure: one retry with the failures listed, then a refusal stating that the answer failed verification. These checks do not establish semantic correctness |
> | semantic sufficiency | judged by the model's answer status and scored by the evaluator (R20); no threshold |
>
> **Phase 6 cost.** It cannot be estimated from one 37-token prompt. If the extrapolated 22
> tokens/s held on CPU, a 9k-token prompt would take about 7 minutes per answer, and 200
> questions × 5 configurations would take over 100 hours. Hence the recommendation: score
> retrieval-side metrics (Recall@5, stale citation risk in the evidence) for every ablation row,
> and generate answers only for the final configuration and the naive baseline. To be decided
> once measured.

> **S8-B supporting implementation approved, 2026-12-24 (S8-B completion brief §2).** Approved:
> `s8-evidence-1` as the authoritative contract; removal of the relevance-score sufficiency
> threshold; the active expansion limits; `s8-expansion-2` and pool-remainder access; C67 and C68
> (endpoint-aware relationship verification); lossless compaction; the isolated harness; the
> eleven predeclared cases; the downloaded `qwen2.5:14b-instruct` Q4_K_M; R23 and R24. **S8-B stays
> open: no benchmark answer has been generated.**
>
> **S8-B completion work, 2026-12-24.**
>
> - Artifacts preserved at `data/benchmark/s8b/r1/` (declaration `570480c9…`, file sha256
>   `4371d372…`, inputs, tokens, session events, `MANIFEST.json`), byte-identical to the scratch
>   originals and checked against the module.
> - `s8-generation-input-2` (C69): the verified SQ-0001 disclosure travels in the contract. Input
>   revision r2 (`data/benchmark/s8b/r2/`) differs from r1 only in the version, the new channel and
>   the run-dependent `bundle_digest`. It uses the r1 declaration unchanged.
> - Token composition measured (F27). Nothing removed.
> - Harness: each case runs at the smallest context of 4,096 / 8,192 / 16,384 / 32,768 that holds
>   its whole prompt and 1,024 output tokens. Every context gets its own preflight (its own
>   footprint). A case stops at 15 minutes. Paging is measured after the load. Peak memory is
>   read from the Ollama processes.
> - Pilot (B09 at 4,096; B01 and B03 at 16,384) waits for the user's confirmation that memory has
>   been freed.
>
> **Pilot attempts and the memory correction, 2026-12-24.** The official preflight failed at
> 16,384 (commit 8,710 MiB free against 10,824 then required). B09 alone at 4,096 then passed the
> preflight, but the watchdog stopped the load at 503 MiB of commit (F28); no answer was
> generated, and B09 is not counted. Approved correction (C70): commit required before a load is
> absolute per context, with the margin and floor included: 4,096: 11,200; 16,384: 13,500;
> 32,768: 16,500 MiB. Measured: a loading peak of ≥ 9,620 MiB (lower bound) and a settled rise
> of 8,361 MiB, both rises in system-wide commit charge. Everything else is an estimate. **S8-B
> remains open;** the next B09 attempt waits for explicit approval.
>
> **Pilot, 2026-12-27.** Ollama had updated itself; 0.40.26 is approved by amendment `s8b-env-1`
> (C71). B09 completed at 4,096 and meets its declared expectation, at 1.4 tokens/s (F29). The
> paging protection then stopped the pilot, so B01 and B03 are not executed. **S8-B remains open**,
> waiting for architecture review.
>
> **B01, 2026-12-27.** Commit requirements raised (C72), silent safety failures closed (C73),
> performance monitoring added (C74). B01 completed at 16,384 in 658 s, at 0.79 tokens/s, and gives a
> housing-finance figure as the NBFC minimum (F30). For the production verifier: compare a claim's
> institution with the cited passage's, reject unknown segment ids, and reject a filled refusal on an
> answer that is not refused. **S8-B remains open.**
>
> **Compact input and scope correction, 2026-12-27.** Proposal: `phase5_s8b_generation_reconsideration.md`.
>
> Approved:
>
> - a compact model-facing representation, separate from the authoritative evidence (`s8-model-view-1`)
> - the institution applicability label as an independent correction (`s8-scope-label-1`, C75)
> - `qwen3:4b-instruct` as the primary candidate for the next benchmark, **not for production**
> - the local `qwen3:8b` as the fallback candidate
> - the original 14B results stay as they are; the 14B is no longer the preferred production candidate
> - study of a better paging rule in record-only mode (`s8b-paging-rule-proposal-1`)
> - the Phase 6 evaluation plan stays as written until performance is measured
> - claim-level institution-scope verification is required in S8-C (R25)
>
> The ten decisions of the proposal's section 12, against that approval:
>
> | # | decision | state |
> |---|---|---|
> | 1 | compact layout with its checks | approved, built |
> | 2 | stated group and record titles in the input | stated group approved, built. **Record titles: unresolved**, not built |
> | 3 | status and refusal decided by code | **unresolved**; the answer schema is unchanged |
> | 4 | primary model and its download | candidate approved. **Download not approved** |
> | 5 | fallback with thinking off | candidate approved. **The thinking-off setting was not mentioned** |
> | 6 | staged benchmark and cases N01 to N12 | a small acceptance set approved and declared (A01 to A10). **The stages and any run: not approved** |
> | 7 | six runs | approved for declaration, with a changed design: 14B-B, 4B-B, 4B-C. **Running them: not approved** |
> | 8 | verifier design | scope verification required. **The rest of the design: unresolved** |
> | 9 | record-only paging rule | approved for study; the current stop stays |
> | 10 | using more of the GPU | **not mentioned**; the proposal said to defer it |
>
> Three configurations: A, r2 unchanged; B, compact without the label, an experimental control that
> `benchmark_views.messages` refuses outside an experiment; C, compact with the label. B and C need `s8b-prompt-2`, which differs from `s8b-prompt-1` only in
> the paragraph describing the layout. Sizes: F31. **S8-B remains open**, waiting for review and approval to run.
>
> **Stage A, 2026-12-27.** Decided, closing rows 2 to 10 above:
>
> - Record titles stay in the input to identify a source. They never establish whom a rule applies to, when it
>   applied, or what replaced what.
> - In S8-C, status and refusal come from verified claims and question coverage, not from the model's own field. The
>   benchmark keeps its answer schema and checks.
> - `qwen3:4b-instruct` downloaded, with provisional memory requirements. `qwen3:8b` stays the fallback, with
>   thinking off if the model supports that.
> - The six runs go in stages. The ten acceptance cases stay. The claim-level verifier design is approved for S8-C;
>   not built.
> - The proposed paging rule stays record-only. Manual GPU allocation and other tuning are deferred.
> - New runs need a context for prompt + 1,024 output + 256 safety tokens.
>
> Result: the 4B failed B09 and hit the output limit (F32). B01 was refused by the runner's own gate and not run. The
> four other declared runs are not authorised. **S8-B remains open.**
>
> **B01 held, 2026-12-27.** Approved: B01 alone, despite B09's failed answer; the Stage A gate was stricter than the
> brief and stays as it was. Before the run, 12952's applicability statement was found to be missing from the input
> (C78), so B01 was not run. Comparing B with C no longer isolates the scope label: names, whole sentences and
> instructions changed too. Open: fix C78 first or run B01 as it is; corrections A and B
> (`phase5_s8b_generation_corrections_proposal.md`). **S8-B remains open.**
>
> **Scope repair and contract corrections, 2026-12-27 (correction brief §1).** Decided:
>
> - The stop before B01 is accepted. Its r4 authorisation stays unpinned and unexecuted.
> - The institution-scope part of S8-A is reopened (C78). The rest of S8-A and all earlier stages stay approved.
> - Corrections 0 (scope), A (relationship terms) and B (concise answers) are approved, each with its own version.
> - The four open runs of the six-run comparison are superseded by a new plan. Declarations and results stay as they are.
> - The 4B is a benchmark candidate, not a production model. The Phase 6 plan does not change.
>
> Built: `s8-scope-2`, `s8-relation-label-1`, `s8-model-view-3`, `s8b-concise-1`, prompt `s8b-prompt-4`, inputs r5, and
> validation in four layers (C79 to C81, F34, F35). Declared, not authorised: `s8b-comparison-2`, with B09 and B01, then the ten
> acceptance cases. A wrong B09 answer does not stop B01; a safety or integrity failure does. The graph, eligibility
> and evidence contract are unchanged.
>
> Open: approval of the r5 inputs and the declaration; a reading of the 30 cited documents without one (F34); B09
> now needs 8,192. **S8-B remains open.**
>
> **Corrected benchmark, 2026-12-27.** Decided: correction 0 is provisionally accepted for B09 and B01 only; A and B are
> approved for benchmarking; `s8b-comparison-2` is approved; B09 and B01 were authorised once each; the ten acceptance cases
> stay pending; the outstanding scope audit comes before any wider production approval. Limits of that audit, which overlap and
> must not be added: 82 verdicts from source excerpts, 17 from the extractor's own output (not independent), 30 cited documents
> unread, 18 detected documents outside the audit (7 of them also among the 30), a disagreement on 7395, and wording not read
> in 12543 and 5063.
>
> Result: both main answers are right and neither is a full pass (F36). Practical at 8,192, slow at 16,384 (F37). Open: run
> the ten acceptance cases; what to do about 16,384; the scope audit before S8-C. **S8-B remains open.**
>
> **Acceptance cases, 2026-12-27.** Decided before them: B09 and B01 get their central distinctions right and are not full passes; the 4B stays the
> preferred candidate, not a production model; the 8B and performance work are deferred until after these results; the scope audit blocks
> production approval. Result: 4 of 10 meet their declared expectation, none passes in full (F38). Fast enough at 4,096 (F39).
>
> Recommended, not decided: (1) run the 8B once on the same ten cases with the same contract, before anything is changed, to learn whether the
> scope and temporal errors come from the model; (2) then a simpler output contract, with status, refusal, segment and side worked out by code
> and only the supplied citation ids allowed, and the labels of C82 corrected; (3) new unseen cases for that revision. **S8-B remains open.**
>
> **8B comparison, 2026-12-27.** Approved with the unchanged contract; the 4B's preferred status was suspended for it. Result: no primary pass, six of ten answers cut in
> repetition loops, the same wrong company group in A10, a third of the speed (F40, F41). Recommended, not decided: use the 4B for the next contract revision, and leave the 8B until
> the number of claims is limited. Proposal for that revision: `phase5_s8b_contract_revision_proposal.md`, not built. Blockers stay: scope audit of 59 documents, sample check, human review.
> **S8-B remains open.**
>
> **Decisions of the contract-redesign brief, 2026-12-27.**
>
> 1. The comparisons of the 4B, 8B and 14B are finished. No model is rerun only to make the field order equal; C84 limits what the comparison says about causes.
> 2. `qwen3:4b-instruct` is the model for the next *development* revision. **No model is approved for production.** The larger models did not show enough improvement for their cost.
> 3. The design must depend less on the model for facts that code can establish.
> 4. A rejected claim does not appear in the user's answer, not even with a warning. No automatic repair and no retry.
> 5. New acceptance cases are written by another agent after the contract is frozen.
>
> **Built on it, offline, awaiting review.** Scope audit 2 and `s8-scope-3` (F42, C86); input `s8-model-view-4` with `s8b-prompt-5`; output `s8b-answer-schema-2`, four lists with bounds and only the
> offered ids; `s8-claim-check-1`, provisional, three outcomes, never "verified"; `s8-answer-1`, which adds the known limits and tells relationships from the records. Sizes F43, error rates F44. Everything is in
> `data/benchmark/s8b/r6/`, frozen by `freeze.json`. No model has seen it. **S8-B remains open.**
>
> Open for the review: (1) is a checker that lets 8 of 18 changed meanings through good enough for a development run, with every answer read; (2) should a passage that names the group itself be enough to show
> a claim without a scope condition; (3) who builds the loader for the new cases, before they are opened; (4) the 13 cited documents without a scope verdict and the human review.
>
> **Decisions of the acceptance-preparation brief, 2026-12-27.** r6 is provisionally approved for controlled development testing, not for production. The 4B stays the development model.
> The checker is no complete verifier: the third table shows significant errors of interpretation, and its rates are the builder's own measurements. Every answer of the next benchmark is read in
> full against its sources, and the model's own text and the final answer are judged apart. Strict scope stays. Applicability stated for one provision may later establish scope; naming an institution
> does not. Human review still blocks production and the formal evaluation. Performance work is deferred.
>
> **Built, no model run, awaiting review.** Case loader `s8-case-loader-1`, r6 runner `s8b-runner-r6-1` with an empty list of approvals, assessment form `s8b-assessment-1`, the author's folder
> `data/benchmark/s8b/author-handoff/`, the review of the 13 documents (F45) and `r6-infra/infrastructure-freeze.json`. The order is: author writes N01 to N08, their files are fixed by hash,
> an authorisation is drafted, approved and pinned in `benchmark_pins_r6.py`, then the runs. Until then the runner refuses every r6 run. **S8-B remains open.**
>
> **Independent cases validated, 2026-12-27, awaiting review.** N01 to N08 are sound on an agent's reading (F47). Proposed order: B09 as a pilot under its own approval, then N01 to N08, then B01.
> Open: a copy of the cases in the folder that the frozen runner reads, and how to treat the status limits of C93. Nothing is pinned. **S8-B remains open.**
>
> **Approval A, 2026-12-28: B09 executed once on frozen r6 (F48).** The runner works on the real runtime. The final answer is correct, but almost all of it is written by the program. The 16 acceptance
> files stand in `s8b/independent-cases/`. C93 stays unfixed: for N01, N02, N04 and N07 the status is assessed apart from the content, and a failed status still counts against the full criteria.
> N01 to N08 and B01 wait for approval B.
>
> **Approval B, 2026-12-28: N01 to N08 and B01 executed once each on frozen r6 (F49, F50).** 3 of 8 independent cases pass in full; B01 does not meet its expectation. Main causes: the length limit of the output
> format (C94), a claim with a real citation on another subject (C95), false "not answered" lines (C96, C97), C93. The proposed corrections stand in `r6-infra/approval-b/review-packet.md`, section 7, and wait for
> the review. N01 to N08 are regression cases from now on. **S8-B remains open.**
>
> **r7 built offline, 2026-12-28, awaiting review (F51, F52).** One corrective revision was approved. No length in the output format, a revised claim check, gaps and status worked out from the evidence, source defects always
> reported, and supplied passages quoted when no claim is usable (they never raise the status). r6 is unchanged. No model has run on r7, and there is no r7 runner. Packet: `data/benchmark/s8b/r7/review-packet.md`.
> C91 and C92 are approved for a separate eligibility task. **S8-B remains open.**
>
> Open for the review: (1) how to treat drafts such as 3543 (C91) and provisions that state their own end (C92); (2) which r6 benchmark cases run beside the eight new ones; (3) the human review.

> **r7.1 built and frozen, 2026-12-28; the regression stopped after B09 (F53, C102, C103).** An assumed start date no longer makes an answer partial by itself. The new runner and its guard work on the real runtime.
> B09 ran once: correct final answer, written by the program. The paging watchdog then ended the series, most likely because of another program. N01 to N08 and B01 were not executed. Decision needed: `r7.1/review-packet.md`, section 8.

> **The r7.1 regression is complete, 2026-12-28 (F54, C104, C105).** N01 to N08 and B01 ran once each: 4 of 8 pass in full, no wrong claim was shown, B01 still gives no claim. More than half of the required points come from the program.
> Packet: `r7.1/regression-packet.md`.
>
> **r7.2 built and frozen offline, 2026-12-28 (F55, C102, C104, C105).** The review chose a narrow correction before the fresh cases. No model ran. Decision needed: whether C106 is corrected before the fresh cases, then the author and the approval of four runs. Packet: `r7.2/review-packet.md`. **S8-B remains open.**
>
> **r7.3 built and frozen offline, 2026-12-28 (F56, C106).** r7.2 and its rule for uncertain completeness are accepted. Compound written numbers are now read whole or not at all; nothing else changed. No model ran. Decision needed: the author of the four fresh cases, then the approval of their runs. Packet: `r7.3/review-packet.md`. **S8-B remains open.**

> **S8-B is closed, 2026-12-29 (F57).** Completed experimentation, not successful validation of regulatory answers. r7.3 with `qwen3:4b-instruct` is selected for development only. Record: `data/benchmark/s8b/closure/`. C112 is approved for S8-C. C108, C110, C111 and C113 are deferred. A thermal stopping policy must be set before prolonged Phase 6 runs.
>
> **Temporal corrections before integration, 2026-12-29 (C91, C92, C109, F58, F59). Built offline, awaiting review.** New second versions stand beside the frozen files: `src/retrieve/validity.py`, `query_guard.py`, `search_v2.py`, `src/generate/evidence_v2.py`, `data/index/v2/`. S8-C must be built on them.

> **The review accepts them, 2026-12-29**, with the closure of S8-B, the 13 scope notes and the stated limits. r7.3 with the 4B stays the development architecture; its strict result stays 0 of 4.

> **S8-C built offline, 2026-12-29 (C112, C114, C116, C117, F60 to F62), awaiting review.** One interface, `src/generate/component.py`: question in, one of eight outcomes out. It uses index revision 3 (4,997 entries, two approved embeddings), the range guard, the status layer for temporary provisions, drafts and scope notes, and quoted evidence for each part of a question. Instructions, output format and claim checks are those of r7.3. The local runtime is off and has never run. The 76 documents with temporary wordings must be read before Phase 6 (`temporal_review_plan.md`). A thermal stopping policy is still missing. Packet: `phase5_s8c_packet.md`. **S9 is not started.**
> Decisions needed: (1) the embedding of two texts (11442, 11949); (2) whether C114, a single range that loses its first half, is refused too; (3) whether the 76 unread documents with temporary wordings are read before Phase 6. Packet: `phase5_pre_integration_packet.md`.

> **S9 built offline, 2026-12-29 (F63 to F65, C118 to C121), awaiting review.** One entry, `src/pipeline.py`, with named configurations (`pipeline.yaml`), a local trace of twelve stages (`src/trace.py`), register revision 2 and index revision 4 (4,998 entries). The trace is one JSON file for each question and keeps the question as asked, by decision of the brief; §8 had a hash. `run_eval.py` is not built and is left to Phase 6. No real model has run in the pipeline. Packet: `phase5_s9_packet.md`. **Accepted by the review, 2026-12-29.**

> **Thermal guard, trace privacy and the frozen smoke test built offline, 2026-12-29 (F66 to F68, C122 to C126), awaiting review.** `src/pipeline2.py` is the entry for real models. The thermal numbers in `operations.yaml` are proposed, and nothing starts before they are approved. Users' questions are kept as a hash only, which is the rule of §8; development and evaluation keep the text. Packet: `phase5_thermal_readiness_packet.md`.
>
> **Approved thermal limits, evidence roles and the lock on real models, 2026-12-30 (F69, F70, C127 to C130), offline.** The review set its own limits (`thermal-policy-2`) and rejected the proposed ones. Evidence whose time is not settled is no longer given to the model as rule text. No real model runs outside the guarded `src/pipeline2.py`, so Phase 6 must plan a guarded way for the baseline and the encoder. The four smoke questions wait in `data/benchmark/s9.2/smoke/` for the project owner. Note: `phase5_smoke_readiness.md`.

> **Evaluation runs designed, 2026-12-30 (F75, F76). Awaiting review, nothing built.** Decided: every headline row gives answers. Found: rows 2 and 3 are identical at the snapshot (D2), so the proof planned for S6 (rows 2 against 3) cannot show the graph's effect there. `phase5_evaluation_design.md` proposes a plain answer contract for rows 1 to 5, the exact row 1b, and one more diagnostic. The rows themselves are unchanged.

**S9. Tracing and the run harness.**

1. **Builds:** JSONL trace writer; stage attribution for evaluation runs; `run_eval.py` writing run rows.
   No scoring.
2. **Why:** §8; Phase 6 needs run rows.
3. **Uses:** all of the above.
4. **Files:** `src/trace.py` (new), `src/eval/run_eval.py`, tests.
5. **Tests:** every span is present for a canned query; the attribution assigns the right stage for
   synthetic failures.
6. **Proof:** one complete run on the development set with traces.
7. **Then:** Phase 6, the evaluator and the full runs.

### When to build the index, and how to avoid paying twice

- **Build vectors once, after S2.** Sub-units must exist first, and they are substrings, so most are cheap
  cache misses.
- **No validity, closure, overlay, scope or registry change ever re-embeds.** Payload is rebuilt from
  `units.jsonl`, and the local Qdrant collection is rebuilt from cached vectors in seconds.
- **Only a text change re-embeds,** and then only the changed texts (cache misses). A parser change that
  alters chunk text must go through the existing rebuild chain, then `build_units`, then
  `build_index`.
- **`data/baseline/` and `data/baseline_live/` are never read or written by Phase 5.** Their vectors are
  for different text and must stay the frozen baseline.
- **Keep or commit the cache (D16):** the cache is about 28 MB [Estimate: 6,800 × 1,024 × 4 bytes]
  *(S4: 4,441 × 1,024 × 4 bytes = 18.2 MB of vectors, plus shard records and keys)*. The
  Qdrant storage directory is rebuildable and gitignored.

---

## 10. Test strategy

Kept in the project's style: one runnable module per suite, `python -m tests.<name>`, **no pytest**. Each
new check is shown to fail with its bug put back, as the earlier repairs did.

| Layer | What | Needs a model? |
|---|---|---|
| Unit | Eligibility rules, provision location, parser, tokenizer, RRF, collapse, verifier | No |
| Data oracle | Gold reachability for all 200 questions (S1, S2); refusal reasons derivable from the ledger for the 25 refusal questions | No |
| Invariants | Ranked ⊆ eligible; no excluded unit ever in the cards; current cards all in force on D; `dates_only` never reads graph-derived fields | No |
| Equivalence | Qdrant filtered results = NumPy masked brute force | Embeddings only |
| Determinism | Same query and configuration give the same ranking and the same cards | Embeddings, reranker |
| Rebuild consistency | `provision_spans.jsonl` and `units.jsonl` equal a fresh build (added to `test_rebuild_consistency`) | No |
| Isolation | Extended naivety test (S0) | Embeddings (already) |
| Generation | Prompt assembly and output parsing with a fake model; one optional live smoke test, skipped if Ollama or the model is absent (as the naivety test does) | Optional |
| Regression | All 14 existing suites after every stage | As today |

**Tuning data.** Settings (top-k, RRF k, final 5 or 8; there is no score threshold, τ was removed on
2026-12-23) are tuned on a small development set, decision
D11, never on the 200 questions. If any tuning ever touches the 200, the run file says so.

---

## 11. Risks, limitations and unresolved decisions

### 11.1 Decisions needed, each with a recommendation

| # | Decision | Recommendation | Why | What would change it |
|---|---|---|---|---|
| D1 | Ablation rows | Add **1b** (new pipeline, every temporal feature off) and **6** (temporal answer contract: cards with windows, ledger, refusal gate, verifier) | Row 1 to row 2 otherwise changes chunking, BM25 and the filter at once; the answer contract is otherwise in no row | You accept a coarser table, and the README says which rows bundle changes |
| D2 | As-of date for rows 2–4 (before query parsing) | The default, snapshot date, for the headline; an **oracle-date** diagnostic, retrieval only | That is what an unparsed system does. Expect historical accuracy to *fall* at row 2 and recover at row 5; that is a finding. The oracle run shows the filter's ceiling | You prefer parsing earlier in the table |
| D3 | Closures with assumed or unknown dates (15 + 37) | **Superseded 2026-12-22, see the correction at §6.1.** Was: close, with the basis disclosed | A replacement that says it supersedes almost certainly ended the old text by its issue date; leaving both "in force" invites stale answers | A replacement whose stated start is later than its issue date, as 12179 is to its own framework, among those 52 |
| D4 | The 62 mutable withdrawn documents | Keep the strict rule; never eligible | It is the §3 rule; no dated gold answer needs them | Development questions about pre-2025 master-circular content failing only for this reason. The alternative, "valid from the last update stamp", rests on an unverifiable assumption |
| D5 | Provision dates | Derived overlay file and sub-units (§5) | Additive; keeps chunk ids; one known case | More provision dates appear after corpus expansion, making re-chunking cheaper overall |
| D6 | Vector store | Qdrant local embedded mode; NumPy as test oracle | Keeps the planned stack with no Docker | A need for a shared server (the demo) |
| D7 | Keyword search | In-process BM25, IDF over the eligible set (S4 decision; was global IDF), reference-preserving tokenizer | Simple, inspectable, exact on references | bge-m3 sparse weights measuring clearly better on the development set |
| D8 | Tracing | Local JSONL in Langfuse's shape; never Langfuse Cloud | No Docker; local-only requirement | A self-hosted Langfuse becomes available |
| D9 | LLM | Pull Qwen2.5-14B-Instruct at S8, after a 10-prompt benchmark | Matches the stack | Throughput too low for the run plan: consider fewer generated rows, or the 7B model with the change recorded |
| D10 | Source-quality registry | Build it as system knowledge, switchable, reported separately | Its one entry came from evaluation review; a quiet headline gain would be dishonest | — |
| D11 | Development set | Write 30–40 development questions on passages the 200 do not use | Tuning on the test set inflates every number | Not enough distinct passages; then a declared split |
| D12 | Coexisting editions | Order and disclose; never exclude by inference | Only 61 edges can close; inference must not pose as fact | Development errors dominated by older editions, in which case add *reviewed* edition edges to `reviewed_relationships.jsonl` |
| D13 | Where pruning sits | Before ranking (eligibility rule 7) | Pruning after the top 30 repeats filter-after-rank | — |
| D14 | Compute | Embed on CPU, once, cached | One-time cost; a CUDA torch reinstall is a new risk for a single job | The CPU estimate measured above about 6 hours |
| D15 | Dates after the snapshot | Answer from the snapshot with a stated caveat; refuse future dates | Honest about the copy's date | — |
| D16 | Commit the embedding cache | Yes, approved 2026-12-22 with `units.jsonl` and `search_entries.jsonl` (about 18 MB, like `data/baseline/`); gitignore the Qdrant store (done) | Reproducible without re-embedding | Repository size limits |
| D17 | Dates from 2025-11-28 to 2026-09-11 | Snapshot-gap guard: refuse rule answers (`snapshot_gap`) unless the question names a July-round document | Eligible text there is either absent or an old text whose later changes were withdrawn first (7086's 2012 gold rule) | Archived versions parsed into dated units (F6), which would make the window answerable |

### 11.2 Risks that the current corpus cannot resolve

- **The hole from 28 November 2025 to 12 September 2026.** No eligible text exists for the areas the
  November 2025 round withdrew. Until 31 July 2026 the July-round documents remain, and some of them are
  outdated (7086). The guard (D17) refuses there. The archived versions (F6, 15 files saved) could fill
  part of it, but they are not parsed. Future work.
- **Withdrawal order can make a date filter prefer an older rule.** When a later amendment was withdrawn
  earlier than the text it amended (8679 in November 2025, 7086 in July 2026), the older text outlives its
  amendment in our data. The amendment pull-in of §6.2 covers this only when an `amends` edge exists, and
  none links 8679 to 7086.
- **Editions that coexist without an edge.** Historical answers can be right in value and still uncertain
  about which edition governed. Disclosure is the only honest fix.
- **Assumed start dates.** The start date is an assumption for 118 documents (`assumed_issue_date`) and
  carried over from older Directions for 55 (`restated`). Point-in-time answers near those dates are
  uncertain, and the answer must say so.
- **Amendments we do not hold.** These cannot be ruled out for any historical answer.
- **HFC rules before 9 August 2019.** They were set by the National Housing Bank, whose rules are not in
  the corpus. 12030 and 12550 are PDF-only.
- **Partial amendment needs clause boundaries,** which 65 Tier B documents with no markup lack. There, the
  whole card is flagged instead of masking one span.
- **Small samples.** With 37 traps, a 40 per cent rate is uncertain by about ±15 points (phase 4
  investigation §13). "Under 5 per cent" needs that caveat.
- **The headline may look easy.** On the snapshot date every withdrawn document is excluded. So row 2 will
  likely remove almost all stale *retrieval* on current questions [Estimate]. The remaining risks are in
  date interpretation, generation and history, and the README should say so rather than present row 2 as
  the whole achievement.
- **Generation cost.** 200 questions × 7 rows on a mostly-CPU 14B model may take tens of hours [Estimate].
  Generation caching and retrieval-only rows reduce it; the benchmark in S8 decides.

---

## 12. Expected files to change during implementation

**New**

- `src/retrieve/types.py`, `eligibility.py`, `annotate.py`, `rerank.py`
- `src/index/build_units.py`
- `src/parse/provisions.py`, `build_provision_spans.py`
- `src/graph/build_source_quality.py`
- `src/eval/run_retrieval.py`
- `src/trace.py`
- `data/parsed/provision_spans.jsonl`, `data/index/units.jsonl`, `data/index/embeddings/`
- `data/graph/source_quality.jsonl`
- `data/eval/dev_phrasings.jsonl`, development questions (D11)
- `tests/test_eligibility.py`, `test_provisions.py`, `test_query_parser.py`, `test_index.py`,
  `test_search.py`, `test_rerank.py`, `test_generate.py`, `test_trace.py`

**Filled in (stubs today)**

- `src/retrieve/query_parser.py`, `search.py`, `prune.py`, which becomes closure and ledger helpers or is
  removed in favour of `eligibility.py`
- `src/index/embed.py`, `build_index.py`
- `src/generate/answer.py`, `prompts.py`
- `src/eval/run_eval.py`, which writes run rows only. `metrics.py` stays for Phase 6

**Changed**

- `tests/test_baseline_naivety.py`: forbidden list and second payload check (S0)
- `tests/test_rebuild_consistency.py`: new chain steps
- `src/eval/build_questions.py`: imports the moved regex, output byte-identical
- `config.yaml`: new sections; snapshot date
- `requirements.txt`: `qdrant-client`, `rank-bm25`, later `ollama`
- `.gitignore`: `data/index/qdrant/`, `data/traces/`

**Must not change**

- `src/baseline/*`, `data/baseline/`, `data/baseline_live/`
- `data/raw/`
- `chunks.jsonl`, `live_chunks.jsonl`, `documents.jsonl`, `commencement.jsonl`, `withdrawals.jsonl`,
  `relationships.jsonl`
- `data/eval/questions.jsonl`, `questions_inferred.jsonl` and `specs/`: wording, answers, labels,
  `stale_risk`, `source_defects`
- The C30 and C35 guards, except the import move, which must be proven identical

**Documentation to correct in a separate, approved task:** the rows of §2.7.

---

## 13. Recommended first implementation task

**S1, the eligibility function and the gold-reachability report, with the small S0 guard change bundled
in.**

It is the right first step for four reasons:

1. **Temporal correctness lives here.** If eligibility is wrong, every later score is wrong for a reason
   the reranker and the LLM will hide.
2. **It needs nothing outside the repository:** no model, no index, no package, no download.
3. **Its result is checkable against data we already trust.** The 200 questions each carry a date and
   quoted gold passages. Every in-force gold passage must survive the filter on its own date. Every
   `not_yet` and `withdrawn` passage must be excluded for exactly that reason. Every current-rule stale
   passage must be excluded on 2026-09-12.
4. **It shows S2 is needed with evidence rather than assertion.** PIT-30 should fail reachability until
   the provision overlay exists.

**Deliverables for that task:**

- `src/retrieve/eligibility.py`, `src/index/build_units.py`, `data/index/units.jsonl`
- `tests/test_eligibility.py`
- the extended isolation test
- a short report: reachability by category, tier and era; exclusions by reason; the eligible-documents
  table of §2.4 regenerated by the module; and every failure explained

**Stop there for review before S2.**

---

## Appendix: how this was checked

- **Read in order:**
  1. `PROJECT_HANDOFF.md`
  2. `CLAUDE.md`
  3. `data/notes/corrections.md` (C1–C36)
  4. `findings.md` (F1–F16)
  5. `log.md`
  6. `evaluator_requirements.md`
  7. **The Phase 4 reports:**
     - `phase4_investigation.md`: §§1–2, 7–15
     - `phase4_trap_11_20_review.md`: summary and closing sections
     - `phase4_trap_21_30_review.md`: summary, TRAP-21 and closing sections
- **Code read:**
  - every file in `src/retrieve`, `src/generate` and `src/index`
  - `src/eval/metrics.py`, `run_eval.py`, and `build_questions.py` lines 100–266
  - `src/baseline/naive_rag.py` and `naive_rag_live.py`
  - `src/parse/chunk.py` (dating and emit)
  - `src/graph/build_graph.py`, and the `build` function of `build_withdrawals.py`
  - `tests/test_baseline_naivety.py`; the setup of `test_null_rates.py` and `test_rebuild_consistency.py`
  - `app/streamlit_app.py`, `config.yaml`, `requirements.txt`, `results/ablation_table.md`, `.gitignore`
- **Data profiled, read-only:** every field of `documents`, `live_documents`, `chunks`, `live_chunks`,
  `commencement`, `live_commencement`, `withdrawals`, `relationships`, `supersession.json`, `questions`
  and `questions_inferred`.
- **Records read in full:**
  - questions TRAP-19, TRAP-21, PIT-30, PIT-03, PIT-04, UNA-01, UNA-07, UNA-10, UNA-20, UNA-24, DIFF-01,
    DIFF-13, DIFF-28, HIST-01, TRAP-23
  - chunk `12179::clau-9`
  - the commencement records of 229, 12179, 12256, 12567, 12721 and 12848
- **Tests:** all 14 suites run. `test_null_rates` was run with its output redirected, and
  `test_baseline_naivety` with Hugging Face offline. SHA-256 of all project files and `git status` were
  identical before and after.
- **Environment:** `pip list`, `ollama list`, the Hugging Face cache, ports 6333 and 11434, CUDA
  availability, hardware.
- **Not done:** no network access to RBI, no index build, no embedding beyond the naivety test's single
  query, no evaluation, no model download.
