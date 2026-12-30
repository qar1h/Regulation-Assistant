"""Evidence preparation on the reviewed register (S9): `evidence_v2`, with the rows of `temporary_validity_v2.jsonl`.

A second instance of that module in which `registries()` reads the new register, so that `prepare` and its checker, which prepares the
bundle again, use the same rows. The bundle has the same shape.

- `registries()` gives, as before, (status rows, temporary rows by row id, scope notes). Only rows that **enforce** an end are in the
  second: they are what an excluded record can point to.
- `qualified()` gives the other rows, by row id: passages that are limited in time and stay eligible. `status_layer2` tells them.
"""
from src.generate import evidence_v2 as _E2
from src.index import build_index_v4 as I4
from src.retrieve import validity as V

EVIDENCE_LAYER_VERSION = "s9-evidence-status-2"


def registries(root=V.ROOT):
    return ({r["document_id"]: r for r in V._rows(root / V.STATUS_FILE)}, {r["row_id"]: r for r in I4.rows(root) if r["applied"] in ("chunk_end", "provision_unit")}, V._rows(root / _E2.NOTES_FILE))


def qualified(root=V.ROOT):
    return {r["row_id"]: r for r in I4.rows(root) if r["applied"] == "qualified"}


_M = V._second(_E2, registries=registries, EVIDENCE_LAYER_VERSION=EVIDENCE_LAYER_VERSION)
prepare, check = _M.prepare, _M.check


def scope_index(entries=None, root=V.ROOT):
    return _M.scope_index(I4.load_entries() if entries is None else entries, root)
