"""Retrieval on index revision 3: the unchanged S5 retriever, the applied temporary provisions and both date guards (C92, C109, C114).

As `search_v2`, with three differences: entries, units and store come from `data/index/v3/`; the two vectors of the approved run
come from their own cache; and a question is read by `range_guard`, so an interval or comparison that was not read whole never
reaches a search, whoever parsed it.

    data = load_data(); r = load_retriever(data); s5 = r.retrieve(parse("...", reference_date=..., data=data))
"""
from src.index import build_index as X
from src.index import build_index_v3 as I3
from src.retrieve import range_guard
from src.retrieve import search as S
from src.retrieve import search_v2 as S2
from src.retrieve import validity as V

RETRIEVAL_VERSION = "s5-retrieval-3"


def load_data(root=V.ROOT):
    return S.SearchData(I3.load_entries(), I3.load_units(), S2.load_data(root).documents)


class Retriever(S.Retriever):
    def retrieve(self, parsed):
        return super().retrieve(range_guard.guard(parsed))


def load_retriever(data=None, encoder=None, config=None):
    """`encoder`: anything with `config`, `encode` and `describe`; the real one loads bge-m3 at the first question."""
    from src.retrieve.dense import DenseSearcher, QueryEncoder
    data = data or load_data()
    encoder = encoder or QueryEncoder()
    dense = DenseSearcher(client=X.open_local(I3.QDRANT), vectors=I3.vectors(data.entries, encoder.config))
    if dense.count() != len(data.entries):
        raise V.EligibilityError(f"the store holds {dense.count()} points, the entries file {len(data.entries)}: run build_index_v3 --qdrant")
    return Retriever(data, dense, encoder, V.ExcludedLookup.load(sources=I3.Sources(), units=data.units), config)


def parse(question, *, reference_date, data=None, config=V.DEFAULT_CONFIG, **kw):
    if data is not None:
        kw.setdefault("change_dates", data.change_dates(config))
    return range_guard.parse(question, reference_date=reference_date, **kw)
