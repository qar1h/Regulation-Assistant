"""Evaluation metrics.

    staleness_rate            % of answers citing a superseded rule as current
                              -- the headline number, lower is better
    recall_at_5               was the right chunk in the top 5
    point_in_time_accuracy    did the answer come from the version valid then
    citation_precision        do the cited sources actually support the claim
    refusal_rate              % of the 20 unanswerable correctly refused

Staleness is judged against the graph, not against the answer text: an answer
is stale if any cited chunk was superseded as of the query date and the answer
presents it as current.
"""

# TODO(phase 4):
#   score_run(run, questions, graph) -> dict
