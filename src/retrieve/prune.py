"""Graph-based supersession pruning.

Drop retrieved chunks that something else has superseded as of the query date,
but REMEMBER what was pruned -- the pruned set is what produces the
"this replaced the 2022 rule in November 2025" note in the answer.

For point_in_time queries, prune relative to the as-of date, not to today.
"""

# TODO(phase 5):
#   prune(chunks, graph, as_of) -> (kept, pruned)
#   change_note(kept, pruned) -> str
