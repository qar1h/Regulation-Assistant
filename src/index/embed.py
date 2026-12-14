"""Dense embeddings for chunks. BAAI/bge-m3, run locally.

Everything in this project runs on local open models -- a stated requirement.

Cache vectors keyed by a hash of the chunk text so re-indexing after a metadata
change does not re-embed the corpus.
"""

# TODO(phase 3):
#   embed_texts(texts) -> np.ndarray
#   embed_query(text) -> np.ndarray
