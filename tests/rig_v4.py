"""`rig_v3` on index revision 4: real entries, the real store, cached vectors, a stand-in for the reranker, no model."""
from src.generate import evidence_v3 as E3
from src.index import build_index_v4 as I4
from src.retrieve import search_v4 as S4
from src.retrieve import validity as V
from tests import rig_v3 as _R3

_M = V._second(_R3, S3=S4, I3=I4, E2=E3)
REF, Rig, cards, supports = _M.REF, _M.Rig, _M.cards, _M.supports
