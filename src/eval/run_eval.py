"""Run one ablation configuration over all 250 questions.

    python -m src.eval.run_eval --config vanilla

Configs (one change per row, CLAUDE.md section 11):
    vanilla                  no date awareness -- the deliberately bad baseline
    date_filter              + validity-window filter before ranking
    graph_pruning            + supersession pruning
    reranker                 + cross-encoder rerank
    temporal_query_parsing   + intent and as-of-date parsing

Writes data/eval/runs/<config>.jsonl (one row per question: retrieved ids,
answer, citations, latency) and appends the scored row to
results/ablation_table.md.

Re-run ALL 250 for every row. No partial runs -- a partial row is not
comparable and the table is the whole story.
"""

# TODO(phase 6):
#   run(config_name) -> run rows
#   main() with argparse
