# Ablation table

Every number in the README traces here. One configuration change per row.
All 250 evaluation questions re-run for each row — no partial runs.

**Status: not yet run.** Rows fill in at Phase 6.

| # | Configuration | Staleness ↓ | Recall@5 ↑ | Point-in-time ↑ | Citation precision ↑ | Refusal on unanswerable ↑ |
|---|---|---|---|---|---|---|
| 1 | Vanilla RAG, no date awareness | | | | | |
| 2 | + date metadata filter | | | | | |
| 3 | + supersession graph pruning | | | | | |
| 4 | + cross-encoder reranker | | | | | |
| 5 | + temporal query parsing | | | | | |

## Metric definitions

- **Staleness rate** — % of answers that cite a superseded rule as if it were
  current. The headline metric. Lower is better.
- **Recall@5** — was the correct chunk in the top 5 after reranking?
- **Point-in-time accuracy** — for as-of-date questions, did the answer come
  from the version valid on that date?
- **Citation precision** — do the cited sources actually support the claim?
- **Refusal rate on unanswerable** — % of the 20 unanswerable questions
  correctly refused instead of answered.

## Run record

| Row | Config id | Run file | Date run | Commit |
|---|---|---|---|---|
| 1 | `vanilla` | | | |
| 2 | `date_filter` | | | |
| 3 | `graph_pruning` | | | |
| 4 | `reranker` | | | |
| 5 | `temporal_query_parsing` | | | |

Run files live in `data/eval/runs/`, one per configuration.
