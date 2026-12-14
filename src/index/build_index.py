"""Build the Qdrant collection with the temporal payload schema.

Qdrant is chosen because range filtering on payload is first-class here, not an
afterthought -- and the validity-window filter is the whole point.

Payload per point:
    document_id, chunk_id, clause_ref, rbi_ref, title,
    effective_from, effective_to (null = still valid), status,
    supersedes, superseded_by

Index effective_from / effective_to as datetime or integer-epoch fields so the
as-of-date filter is a real range query, not a post-filter in Python.

Hybrid: dense vector + BM25 sparse. Notice numbers (RBI/2025-26/36) are exact
strings that dense search handles badly.
"""

# TODO(phase 3):
#   create_collection(client, cfg)
#   upsert_chunks(client, chunks, vectors)
