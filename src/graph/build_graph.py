"""Build the supersession graph with networkx (data/graph/supersession.json).

Directed: A -> B means B replaced A. A rule is currently in force if nothing
points away from it, i.e. it is a leaf.

No graph database. It would add a dependency with nothing to show for it.

Building the graph also back-fills chunk.effective_to: when B supersedes A on
date D, A closes at D.
"""

# TODO(phase 2):
#   build(relations) -> nx.DiGraph
#   current_version(node) -> node          walk to the leaf
#   chain(node) -> list[node]              full history, for diff answers
#   detect cycles and report them; they mean an extraction error
