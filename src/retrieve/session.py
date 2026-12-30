"""Model lifecycle for S5 retrieval plus S7 reranking: explicit load, reuse and release.

Two models are involved: bge-m3 (S5's query encoder, loaded on the first query embedding) and
bge-reranker-v2-m3 (S7). Together they were estimated at about 10 to 11 GB of process memory
against about 10 GB free (F22), so neither is assumed resident. A `PipelineSession` runs one of
two strategies, chosen explicitly:

- `resident`: both models stay loaded across questions.
- `sequential`: one model at a time. After S5 has embedded the question, bge-m3 is released;
  the reranker is loaded for S7 and released afterwards. The next question loads bge-m3 again.

Either way the reranker's files are verified in full (weights SHA-256, about 5.6 s) once per
session; a reload in the same session re-resolves and re-checks the snapshot but does not hash
the 2.3 GB of weights again. Settings come from `config.yaml` only. No service, no quantisation,
no GPU, no generation model. The application strategy is decided after the generation benchmark.
"""
import gc
import time

from src.retrieve import settings
from src.retrieve.rerank import Reranker
from src.retrieve.rerank_model import CrossEncoder

STRATEGIES = ("resident", "sequential")


def release_query_model(retriever):
    """Drop S5's bge-m3 weights. The encoder keeps its configuration and its per-text vector
    cache, and loads the model again on the next new question."""
    enc = retriever.encoder
    released = getattr(enc, "_embedder", None) is not None
    if released:
        enc._embedder = None     # QueryEncoder loads lazily through its `embedder` property
        gc.collect()
    return released


class PipelineSession:
    def __init__(self, strategy, retriever=None, rerank_config=None):
        if strategy not in STRATEGIES:
            raise ValueError(f"strategy must be one of {STRATEGIES}")
        self.strategy = strategy
        self.rerank_config = rerank_config or settings.load_rerank()
        self.retriever = retriever
        self.scorer = None
        self._verified = None
        self.events = []

    def _event(self, what, seconds, **kw):
        self.events.append({"event": what, "seconds": seconds, **kw})

    def load_retriever(self):
        if self.retriever is None:
            from src.retrieve.search import Retriever
            t = time.perf_counter()
            self.retriever = Retriever.load()
            self._event("load_retriever", time.perf_counter() - t)
        return self.retriever

    def load_reranker(self):
        """The loaded reranker, loading it if needed (weights hashed once per session)."""
        if self.scorer is None or self.scorer.released:
            t = time.perf_counter()
            self.scorer = CrossEncoder(self.rerank_config, _verified=self._verified)
            if self._verified is None:
                self._verified = {"path": self.scorer.path, "record": self.scorer.verification}
            self._event("load_reranker", time.perf_counter() - t,
                        weights_hashed=self.scorer.verification.get("weights_verified_earlier_in_session")
                        is not True, **self.scorer.load_record)
        return self.scorer

    def release_reranker(self):
        if self.scorer is not None and not self.scorer.released:
            t = time.perf_counter()
            self.scorer.release()
            self._event("release_reranker", time.perf_counter() - t)

    def release_query_model(self):
        if self.retriever is not None:
            t = time.perf_counter()
            if release_query_model(self.retriever):
                self._event("release_query_model", time.perf_counter() - t)

    def run(self, parsed, hook=None):
        """(S5 result, S7 run) for one parsed question. `hook(stage)` is called between stages
        (the benchmark measures memory there)."""
        r = self.load_retriever()
        hook and hook("before_retrieve")
        t = time.perf_counter()
        s5 = r.retrieve(parsed)
        t_retrieve = time.perf_counter() - t
        hook and hook("after_retrieve")
        if self.strategy == "sequential":
            self.release_query_model()
            hook and hook("after_release_query_model")
        scorer = self.load_reranker()
        hook and hook("after_load_reranker")
        t = time.perf_counter()
        run = Reranker(scorer, self.rerank_config).rerank(s5, r.data)
        t_rerank = time.perf_counter() - t
        hook and hook("after_rerank")
        if self.strategy == "sequential":
            self.release_reranker()
            hook and hook("after_release_reranker")
        run.result["timings"]["retrieve_seconds"] = t_retrieve
        run.result["timings"]["rerank_seconds"] = t_rerank
        return s5, run

    def close(self):
        self.release_reranker()
        self.release_query_model()
