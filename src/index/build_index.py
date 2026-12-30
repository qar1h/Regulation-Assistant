"""The dense index: search entries in a local embedded Qdrant collection, filtered before ranking.

Stage S4 of `data/notes/phase5_architecture_plan.md`. Decision D6: Qdrant in local embedded mode
(`QdrantClient(path=...)`), no server and no Docker. The store, `data/index/qdrant/`, is rebuildable
from `search_entries.jsonl` and the embedding cache, and is gitignored.

**One point per search entry,** never per text. Two entries with the same text carry the same vector
(from the cache) under different point ids, payloads and windows, so citations stay distinct.
Point ids are `uuid5(ENTRY_NAMESPACE, entry_id)`: stable across rebuilds.

**Payload** (no text: the entries file is authoritative and the card reads the text from it):

- identity: `entry_id`, `variant`, `shown_unit_id`, `shown_unit_kind`, `cited_units`, `chunk_id`,
  `document_id`, `corpus`, `clause_ref`
- text and provenance: `text_hash`, `source_text_hash`, `source_segments` (`{"start", "end"}`
  offsets into the chunk's `text`), `included_provisions`, `cut_provisions` (unit ids)
- per configuration `periods__<config>`: a list of `{"from": day, "until": day}` objects. Days are
  `date.toordinal()`; an open end is `OPEN_UNTIL` (31 December 9999), so there is no null to handle.

**The date filter is a nested condition.** For date d it requires ONE element of the configuration's
period list with `from <= d` AND `until > d`. A flat condition over the two arrays would accept an
entry whose first period started before d and whose second period ends after it, even when d falls
in the gap between them. `tests/test_index.py` shows the flat form failing on that case.

**Filter before ranking.** The filter is passed to `query_points(query_filter=...)`, so Qdrant scores
only eligible points: an ineligible point can never take a ranking slot, however similar. Searches
use `exact=True`. `numpy_search` is the independent reference: a boolean mask from
`SearchEntry.covers()` and exact dot products over unit vectors.

BM25 (later): candidate selection AND scoring statistics must respect the eligible collection. A
filter applied after BM25 scoring is not enough (plan §5 and the S4 notes in §9).

    ./venv/Scripts/python.exe -m src.index.build_index --build   # from the verified full cache
    ./venv/Scripts/python.exe -m src.index.verify_index          # full-index checks
"""
import argparse
import pathlib
import sys
import uuid
from datetime import date

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
QDRANT_DIR = ROOT / "data" / "index" / "qdrant"
COLLECTION = "search_entries"
OPEN_UNTIL = date(9999, 12, 31).toordinal()
ENTRY_NAMESPACE = uuid.UUID("6f1d3c52-8a0e-5b7c-9e41-2a3b4c5d6e7f")


def day(d):
    if type(d) is not date:
        raise TypeError(f"need a datetime.date, got {d!r}")
    return d.toordinal()


def point_id(entry_id):
    return str(uuid.uuid5(ENTRY_NAMESPACE, entry_id))


def period_key(config):
    return f"periods__{config.value}"


def payload_for(entry, configs):
    p = {"entry_id": entry.entry_id, "variant": entry.variant.value,
         "shown_unit_id": entry.shown_unit_id, "shown_unit_kind": entry.shown_unit_kind.value,
         "cited_units": list(entry.cited_units), "chunk_id": entry.chunk_id,
         "document_id": entry.document_id, "corpus": entry.corpus.value,
         "clause_ref": entry.clause_ref, "text_hash": entry.text_hash,
         "source_text_hash": entry.source_text_hash,
         "source_segments": [{"start": a, "end": b} for a, b in entry.source_segments],
         "included_provisions": list(entry.included_provisions),
         "cut_provisions": [c.unit_id for c in entry.cut]}
    for c in configs:
        p[period_key(c)] = [{"from": day(i.valid_from),
                             "until": day(i.valid_until) if i.valid_until else OPEN_UNTIL}
                            for i in entry.window(c).intervals]
    return p


def eligibility_filter(as_of, config):
    """Exactly the entries with one period of `config` that covers `as_of`."""
    from qdrant_client import models
    d = day(as_of)
    return models.Filter(must=[models.NestedCondition(nested=models.Nested(
        key=period_key(config),
        filter=models.Filter(must=[
            models.FieldCondition(key="from", range=models.Range(lte=d)),
            models.FieldCondition(key="until", range=models.Range(gt=d))])))])


def create(client, dimension, name=COLLECTION):
    from qdrant_client import models
    if client.collection_exists(name):
        client.delete_collection(name)
    client.create_collection(name, vectors_config=models.VectorParams(
        size=dimension, distance=models.Distance.COSINE))


def upsert(client, entries, matrix, configs, name=COLLECTION, batch=256):
    """One point per entry; row i of `matrix` is entry i's vector."""
    from qdrant_client import models
    if len(entries) != len(matrix):
        raise ValueError("one vector per entry")
    ids = [point_id(e.entry_id) for e in entries]
    if len(set(ids)) != len(ids):
        raise ValueError("two entries map to one point id")
    for i in range(0, len(entries), batch):
        client.upsert(name, points=[
            models.PointStruct(id=ids[j], vector=matrix[j].tolist(),
                               payload=payload_for(entries[j], configs))
            for j in range(i, min(i + batch, len(entries)))])


def search(client, query, as_of, config, limit=50, name=COLLECTION):
    """[(entry_id, score)] among the entries eligible on `as_of` under `config`, best first."""
    import warnings
    from qdrant_client import models
    with warnings.catch_warnings():
        # Local mode is always brute force and warns that `exact` has no effect there. The flag is
        # kept so that a server-mode store would still search exactly.
        warnings.filterwarnings("ignore", message="Local mode performs exact", category=UserWarning)
        res = client.query_points(name, query=np.asarray(query, dtype=np.float32).tolist(),
                                  query_filter=eligibility_filter(as_of, config), limit=limit,
                                  with_payload=["entry_id"],
                                  search_params=models.SearchParams(exact=True))
    return [(p.payload["entry_id"], float(p.score)) for p in res.points]


def eligible_ids(client, as_of, config, name=COLLECTION):
    """Every entry id the filter admits, without ranking (for checks)."""
    out, offset = [], None
    while True:
        pts, offset = client.scroll(name, scroll_filter=eligibility_filter(as_of, config),
                                    limit=1024, offset=offset, with_payload=["entry_id"],
                                    with_vectors=False)
        out += [p.payload["entry_id"] for p in pts]
        if offset is None:
            return set(out)


def numpy_search(entries, matrix, query, as_of, config, limit=50):
    """The reference: mask by `SearchEntry.covers`, exact cosine over unit-normalised rows."""
    mask = np.array([e.covers(as_of, config) for e in entries], dtype=bool)
    if not mask.any():
        return []
    m = matrix.astype(np.float64)
    m = m / np.linalg.norm(m, axis=1, keepdims=True)
    q = np.asarray(query, dtype=np.float64)
    q = q / np.linalg.norm(q)
    idx = np.flatnonzero(mask)
    scores = m[idx] @ q
    order = np.lexsort((np.array([entries[i].entry_id for i in idx]), -scores))[:limit]
    return [(entries[idx[k]].entry_id, float(scores[k])) for k in order]


def open_local(path=QDRANT_DIR):
    from qdrant_client import QdrantClient
    path.mkdir(parents=True, exist_ok=True)
    return QdrantClient(path=str(path))


def main():
    from src.index import build_search_entries as bse
    from src.index import embed
    from src.retrieve.eligibility import CONFIGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    a = ap.parse_args()
    if not a.build:
        ap.print_help()
        return 0
    entries = bse.load()
    config = embed.EmbeddingConfig.local()
    cache = embed.EmbeddingCache.open(embed.CACHE_DIR, config, create=False)
    _, matrix = embed.vectors_for(entries, cache)       # fails unless every entry has a vector
    client = open_local()
    create(client, config.dimension)
    upsert(client, entries, matrix, CONFIGS)
    print(f"{COLLECTION}: {client.count(COLLECTION).count} points in {QDRANT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
