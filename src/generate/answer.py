"""Answer synthesis with citations and a what-changed note.

Qwen2.5-14B-Instruct via Ollama, local. Chosen because it follows citation
instructions reliably.

Every claim carries a citation to chunk_id + rbi_ref + clause_ref. When the
retrieved set does not support an answer, refuse -- 20 of the 250 evaluation
questions exist purely to check that refusal happens.

Traced with Langfuse so a failure can be traced back to the retrieval step that
caused it.
"""

# TODO(phase 3 baseline, phase 5 temporal):
#   answer(query, chunks, pruned) -> Answer(text, citations, change_note)
