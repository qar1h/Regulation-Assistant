"""Retrieval: filter -> hybrid -> rerank. The ordering is not optional.

    1. filter chunks by validity window against the as-of date  FIRST
    2. hybrid search (BM25 + dense) over what survives
    3. cross-encoder rerank top 30 -> top 5   (BAAI/bge-reranker-v2-m3)

Rank first and filter after, and the top results fill with old versions and
there is nothing left. This is the single easiest mistake in the project and it
fails quietly. See CLAUDE.md sections 7 and 15.

Validity window test for as-of date D:
    effective_from <= D AND (effective_to IS NULL OR effective_to > D)
"""

# TODO(phase 5):
#   search(query, cfg) -> list[Chunk]
#   date_filter(as_of) -> qdrant Filter
#   For the vanilla ablation row the filter is bypassed entirely -- keep that
#   switch explicit rather than commenting code out.
