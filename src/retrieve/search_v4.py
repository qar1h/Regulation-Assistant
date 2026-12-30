"""Retrieval on index revision 4 (S9): `search_v3` on the units, entries, vectors and store of `build_index_v4`, and nothing else.

The retriever, the date guards, the ranking and the settings are those of revision 3. This is a second instance of that module, so the
frozen one does not change. Eligibility comes from the store's filter and the entries, before any ranking.

One difference, which changes no result: on a day on which no text at all is eligible, the question is not embedded. There is nothing to
compare it with, and bge-m3 (2.3 GB) would be loaded for nothing.

    data = load_data(); r = load_retriever(data); s5 = r.retrieve(parse("...", reference_date=..., data=data))
"""
import numpy as np

from src.index import build_index_v4 as I4
from src.retrieve import search_v3 as _S3
from src.retrieve import validity as V

RETRIEVAL_VERSION = "s5-retrieval-4"
_M = V._second(_S3, I3=I4, RETRIEVAL_VERSION=RETRIEVAL_VERSION)


class Retriever(_M.Retriever):
    def _search(self, elig, first, last, plan, qtoks, cfg, parsed, qvec_holder, timings):
        return super()._search(elig, first, last, plan, qtoks, cfg, parsed, qvec_holder if elig else {"v": np.zeros(1)}, timings)


_M.Retriever = Retriever
load_data, load_retriever, parse = _M.load_data, _M.load_retriever, _M.parse
