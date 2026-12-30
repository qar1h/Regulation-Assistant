"""Retrieval on index revision 2 (C91, C92, C109): the unchanged S5 retriever over new data, behind the guarded parser.

`search.py`, `dense.py`, `bm25.py`, `fusion.py`, `rerank.py` and the settings are the frozen ones. What differs:

- the entries, units and store come from `data/index/v2/` (`build_index_v2`), so a draft cannot be ranked and a temporary
  provision leaves the eligible set on its day;
- the excluded lookup is `validity.ExcludedLookup`, which knows the new reasons;
- questions are read by `query_guard.parse`, and the parser's change dates are those of revision 2. A question parsed without
  the guard is guarded here as well, so no caller can go round it.

    data = load_data(); r = load_retriever(data); s5 = r.retrieve(parse("...", reference_date=..., data=data))
"""
import json

from src.index import build_index as X
from src.index import build_index_v2 as I2
from src.retrieve import query_guard
from src.retrieve import search as S
from src.retrieve import validity as V

RETRIEVAL_VERSION = "s5-retrieval-2"


def load_data(root=V.ROOT):
    docs = {}
    for name, corpus in (("documents", "withdrawn"), ("live_documents", "live")):
        for x in (root / "data" / "parsed" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
            if x.strip():
                d = json.loads(x)
                docs[d["id"]] = {**{k: d.get(k) for k in ("title", "rbi_ref", "dept_ref", "issue_date", "url", "status")}, "corpus": corpus}
    return S.SearchData(I2.load_entries(), I2.load_units(), docs)


class Retriever(S.Retriever):
    def retrieve(self, parsed):
        return super().retrieve(query_guard.guard(parsed))


def load_retriever(data=None, encoder=None, config=None):
    """`encoder`: anything with `config`, `encode` and `describe`; the real one loads bge-m3 at the first question."""
    from src.retrieve.dense import DenseSearcher, QueryEncoder, cached_vectors
    data = data or load_data()
    encoder = encoder or QueryEncoder()
    dense = DenseSearcher(client=X.open_local(I2.QDRANT), vectors=cached_vectors(data.entries, encoder.config))
    if dense.count() != len(data.entries):
        raise V.EligibilityError(f"the store holds {dense.count()} points, the entries file {len(data.entries)}: run build_index_v2 --qdrant")
    return Retriever(data, dense, encoder, V.ExcludedLookup.load(sources=V.Sources(), units=data.units), config)


def parse(question, *, reference_date, data=None, config=V.DEFAULT_CONFIG, **kw):
    if data is not None:
        kw.setdefault("change_dates", data.change_dates(config))
    return query_guard.parse(question, reference_date=reference_date, **kw)
