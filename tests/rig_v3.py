"""The corrected retrieval and evidence chain on index revision 3, for tests: real entries and the real store, and no model.

The question vector is the cached vector of the passage that the question is about, the hardest case for a filter; the reranker is
the stand-in of `measure_annotate`, whose scores mean nothing. `EC`-type checkers run at every stage.
"""
from datetime import date

import numpy as np

from src.generate import evidence_check as EC
from src.generate import evidence_v2 as E2
from src.generate import generation_input as GI
from src.index import build_index_v3 as I3
from src.index import embed
from src.retrieve import annotate as A
from src.retrieve import annotate_check as AC
from src.retrieve import handoff as HO
from src.retrieve import rerank as RR
from src.retrieve import search_v3 as S3
from src.retrieve import settings as ST
from src.retrieve.dense import QueryEncoder
from src.retrieve.measure_annotate import _Scorer

REF = date(2026, 9, 12)


class CachedVector:
    """Stands in the place of the encoder's model."""

    def __init__(self, by_hash):
        self.by_hash, self.now = by_hash, None

    def encode_query(self, text):
        return np.asarray(self.by_hash[self.now], dtype=np.float32)


class Rig:
    def __init__(self):
        cache = I3.cache()
        self.data = S3.load_data()
        self.hash = {e.entry_id: e.text_hash for e in self.data.entries}
        self.encoder = CachedVector({e.text_hash: cache.get(cache.config.cache_key(e.text_hash)) for e in self.data.entries})
        self.retriever = S3.load_retriever(self.data, QueryEncoder(embedder=self.encoder))
        self.graph, self.acfg, self.ecfg, self.rcfg = A.GraphIndex.load(), ST.load_annotate(), ST.load_evidence(), ST.load_rerank()
        self.registry = A.Registry.load(self.acfg)
        self.scope = E2.scope_index(self.data.entries)
        self.reranker = RR.Reranker(_Scorer(self.rcfg.max_length), self.rcfg)

    def about(self, entry_id):
        self.retriever.encoder._vectors.clear()
        self.retriever.encoder._embedder.now = self.hash[entry_id]

    def ask(self, q, about, parser=S3.parse, **kw):
        """{"parsed", "s5", "problems", "b5", "b7", "b5_gi", "b7_gi"}: evidence from the first retrieval and after reranking."""
        self.about(about)
        p = parser(q, reference_date=REF, **kw)
        s5 = self.retriever.retrieve(p)
        out = {"parsed": p, "s5": s5, "problems": list(HO.check(s5, self.data))}
        if s5["state"] not in ("retrieved", "unsupported_only", "undated"):
            return out
        for name, res in (("b5", s5), ("b7", self.reranker.rerank(s5, self.data).result)):
            ann = A.annotate(res, self.graph, self.registry, self.acfg)
            out["problems"] += AC.check(ann, res, self.graph, self.registry, self.acfg)
            b = E2.prepare(res, ann, self.scope, self.ecfg)
            out[name], out[name + "_gi"] = b, GI.build(b, self.registry)
            out["problems"] += E2.check(b, res, ann, self.scope, self.ecfg) + EC.check_generation_input(out[name + "_gi"], b, self.registry)
        return out


def cards(o, seg=None):
    return {ci["document_id"] for n in ("b5", "b7") for c in o[n]["cards"] if seg in (None, c["segment_id"]) for ci in c["citations"]}


def supports(o, d):
    return any(c["supports_applicable_rule"] for n in ("b5", "b7") for c in o[n]["cards"] for ci in c["citations"] if ci["document_id"] == d)
