"""Dense search for S5: one query embedding, Qdrant-backed temporal candidate selection, exact
cached-vector ranking.

Stage S5 of `data/notes/phase5_architecture_plan.md` (§4.D). Nothing here builds, rebuilds or
writes the index or the embedding cache.

- **Query embedding.** `QueryEncoder` uses `src.index.embed.Embedder` under the approved
  configuration (`EmbeddingConfig.local()`: BAAI/bge-m3 at the cached revision, 1,536 tokens, CLS
  pooling, normalised, float32, no prefix). Before the model is loaded the configuration is checked
  against the embedding cache's manifest (`check_cache_manifest`: format, fingerprint, key fields
  and library versions, the rules of `EmbeddingCache.open`, without loading the shards), so a
  query is never embedded under a configuration other than the documents'. A question is embedded
  once and the vector is reused for every segment and comparison side.
- **Filter before ranking.** `_engine_search` passes the nested date filter of
  `build_index.eligibility_filter` to Qdrant (`query_filter`, `exact=True`): Qdrant scores only the
  entries eligible on the date. Every returned id is then checked against the eligible set computed
  independently from `SearchEntry.covers`; one id outside it raises `FilterViolation`.
- **Architecture: Qdrant-backed temporal candidate selection followed by exact cached-vector
  ranking.** Qdrant applies the date filter and returns the eligible candidates; the ranking is
  computed here, as the cosine of the query and each candidate text's vector from the verified
  embedding cache (the vectors the index was built from), both normalised in float64
  (`unit64`). Every distinct text is scored once per query, in a fixed order (`TextScores`), so
  identical texts score identically in every segment and no score depends on the order in which
  candidates came back. Against `build_index.numpy_search` the scores agree to 7.8e-16 and the
  orderings agree (S5 review, 72 runs: 3 queries, 4 configurations, 6 dates).
- **Why the engine's scores are not used.** With qdrant-client 1.21.0 in local (embedded) mode,
  as installed here, two identical calls returned scores about 5e-8 apart and stored vectors
  one float32 step apart (2.98e-8; corrections C50). That is an observation about this version
  and deployment only; it is not a claim about Qdrant servers or other versions. Ranking from the
  cache makes the result independent of it either way. The cached vectors' float32 norms are 1
  only to about 1e-7, which is why they are renormalised (C52).
- **Exhaustive by default.** With the cached vectors, one filtered call returns every eligible
  entry (about 0.26 s for 3,900 points here, the same as a top-256 call). The returned ids must
  be exactly the independently computed eligible set, with no duplicate, or `FilterViolation` is
  raised; so nothing is lost to a limit or to pagination, and every member of every group is
  available. The adaptive mode below remains for a store too large to fetch whole.
- **Adaptive mode (`exhaustive=False`).** Qdrant returns a top-`limit` list, and a cut at `limit`
  could keep some members of a tied group and drop others. The search is repeated with a larger
  limit (256, then x4) until at least `need_groups` distinct texts score more than `MARGIN` (1e-5)
  above the lowest engine score returned, or the eligible set is exhausted. Every entry above that
  floor was necessarily returned, so every group at or above the budget's boundary is complete,
  including every group tied with the last selected one. Members are still recovered from the
  eligible set by `text_hash` in `fusion.group_ranking`, as a check.
- **Read only.** The local store is opened in place; opening and searching it changes no byte of
  it (checked by hash before and after S5). Tests that need synthetic points use a temporary copy
  or an in-memory collection.
"""
import json
import time

import numpy as np

from src.index import build_index as X
from src.index import embed

FIRST_LIMIT = 256
GROWTH = 4


class FilterViolation(AssertionError):
    """The index returned an entry that is not eligible on the date: never acceptable."""


def check_cache_manifest(config, cache_dir=embed.CACHE_DIR):
    """The query is embedded under the configuration the documents were: the cache manifest's
    format, fingerprint and key fields must match `config`, and this environment's library
    versions must be the recording ones or an accepted environment (the rules of
    `EmbeddingCache.open` and `.compatible`, read from the manifest alone: loading the shards'
    vectors is not needed to embed a question). Reads only."""
    m = json.loads((cache_dir / "manifest.json").read_text(encoding="utf-8"))
    if m.get("format") != embed.CACHE_FORMAT:
        raise embed.CacheError(f"cache format {m.get('format')} is not {embed.CACHE_FORMAT}")
    if m.get("fingerprint") != config.fingerprint or m.get("config") != config.key_fields():
        raise embed.CacheError("the query configuration differs from the cache's: "
                               f"{config.key_fields()} != {m.get('config')}")
    v = embed.library_versions()
    if not (m.get("library_versions") in (None, v)
            or any(a.get("library_versions") == v for a in m.get("accepted_environments", []))):
        raise embed.IncompatibleCacheError(f"library versions {v} are neither the cache's "
                                           f"{m.get('library_versions')} nor an accepted environment")
    return m["fingerprint"]


class QueryEncoder:
    """One embedding per question text, under the approved configuration."""

    def __init__(self, config=None, embedder=None):
        self.config = config or embed.EmbeddingConfig.local()
        check_cache_manifest(self.config)
        self._embedder = embedder
        self._vectors = {}
        self.encode_seconds = []

    @property
    def embedder(self):
        if self._embedder is None:
            self._embedder = embed.Embedder(self.config)
        return self._embedder

    def encode(self, text):
        v = self._vectors.get(text)
        if v is None:
            t = time.perf_counter()
            v = self.embedder.encode_query(text)
            self.encode_seconds.append(time.perf_counter() - t)
            self._vectors[text] = v
        return v

    def describe(self):
        c = self.config
        return {"model_id": c.model_id, "revision": c.revision, "max_seq_length": c.max_seq_length,
                "pooling": c.pooling, "normalize": c.normalize, "dtype": c.dtype,
                "dimension": c.dimension, "fingerprint": c.fingerprint}


MARGIN = 1e-5
"""How far above the lowest engine score a group must be to count as fetched in full. Qdrant's
local mode scores in float32 and its scores move by up to about 1e-7 between identical calls
(5.8e-8 measured against float64 at S4); the margin is a hundred times that."""


def unit64(v):
    """`v` in float64, divided by its float64 norm. The cache stores float32 vectors that bge-m3
    normalised in float32, so their norms are 1 only to about 1e-7; a plain dot product of them is
    not the cosine, and differed from the NumPy reference by up to 1.3e-7, enough to reorder
    near-ties (review, C52). Normalising here makes the score the cosine of `numpy_search`."""
    v = np.asarray(v, dtype=np.float64)
    n = np.linalg.norm(v)
    if not np.isfinite(n) or n == 0:
        raise ValueError("a zero or non-finite vector has no direction")
    return v / n


def cached_vectors(entries, config):
    """text_hash -> float64 vector from the verified embedding cache (read only). The rows are
    normalised in float64 where they are scored (`TextScores`)."""
    cache = embed.EmbeddingCache.open(embed.CACHE_DIR, config, create=False)
    _, mat = embed.vectors_for(entries, cache)
    out = {}
    for e, row in zip(entries, mat):
        if e.text_hash not in out:
            out[e.text_hash] = np.asarray(row, dtype=np.float64)
    return out


class TextScores:
    """Cosine of one query against every distinct text, computed once and in a fixed order.

    The rows are the float64 unit vectors of the distinct texts sorted by `text_hash`, and the
    scores one matrix-vector product, the arithmetic of `build_index.numpy_search`. A text's score
    therefore depends on neither the date, nor the segment, nor the order in which Qdrant returned
    the candidates: identical texts score identically by construction, in every segment. (Scoring
    only the returned rows, stacked in returned order, gave identical rows at different positions
    scores one bit apart.)"""

    def __init__(self, vectors):
        self.order = sorted(vectors)
        self.matrix = (np.stack([unit64(vectors[h]) for h in self.order]) if vectors
                       else np.zeros((0, 0)))
        self._cache = {}

    def for_query(self, q64):
        key = q64.tobytes()
        got = self._cache.get(key)
        if got is None:
            got = dict(zip(self.order, (float(x) for x in self.matrix @ q64))) if self.order else {}
            self._cache = {key: got}          # one question at a time
        return got


def _engine_search(client, name, query, as_of, config, limit, with_vectors=True):
    """[(entry_id, engine score, stored vector)] from Qdrant, filtered before ranking: the same
    nested filter as `build_index.search` (`build_index.eligibility_filter`), with the stored
    vectors returned so that the scores can be recomputed exactly."""
    import warnings
    from qdrant_client import models
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Local mode performs exact", category=UserWarning)
        res = client.query_points(name, query=np.asarray(query, dtype=np.float32).tolist(),
                                  query_filter=X.eligibility_filter(as_of, config), limit=limit,
                                  with_payload=["entry_id"], with_vectors=with_vectors,
                                  search_params=models.SearchParams(exact=True))
    return [(p.payload["entry_id"], float(p.score), p.vector if with_vectors else None)
            for p in res.points]


class DenseSearcher:
    """Qdrant-backed temporal candidate selection followed by exact cached-vector ranking.

    Qdrant applies the date filter and returns the eligible points; each is scored by the
    float64 cosine of its text's cached vector (`TextScores`), so a score is reproducible to the
    bit and identical texts score identically. Order is by that score, ties by stable identity
    (`fusion.group_ranking`). Without cached vectors (synthetic tests only) Qdrant's returned
    vectors are normalised and used instead."""

    def __init__(self, client=None, name=X.COLLECTION, search_fn=None, vectors=None,
                 exhaustive=None):
        self.client = client if client is not None else X.open_local()
        self.name = name
        self.vectors = vectors           # text_hash -> float64 vector, from the cache
        # Exhaustive: one filtered call for the whole eligible set, ranked in float64 from the
        # cache. The default whenever cached vectors are given.
        self.table = TextScores(vectors) if vectors is not None else None
        self.exhaustive = (vectors is not None) if exhaustive is None else exhaustive
        if self.exhaustive and vectors is None:
            raise ValueError("an exhaustive dense search ranks with the cached vectors")
        self._search = search_fn or (lambda q, d, cfg, limit: _engine_search(
            self.client, self.name, q, d, cfg, limit, with_vectors=vectors is None))
        self.calls = []

    def count(self):
        return self.client.count(self.name).count

    def ranked(self, qvec, as_of, config, eligible, text_hash_of, need_groups):
        """(results, exhausted, fetch_log). `results` is [(entry_id, float64 score)];
        `eligible` the ids eligible on `as_of` under `config`, computed independently of Qdrant."""
        if not eligible:
            return [], True, []
        q64 = unit64(qvec)
        limit = len(eligible) if self.exhaustive else min(FIRST_LIMIT, len(eligible))
        log = []
        while True:
            t = time.perf_counter()
            raw = self._search(np.asarray(qvec, dtype=np.float32), as_of, config, limit)
            log.append({"limit": limit, "returned": len(raw), "seconds": time.perf_counter() - t})
            ids = [r[0] for r in raw]
            bad = [i for i in ids if i not in eligible]
            if bad:
                raise FilterViolation(f"{len(bad)} returned entries are not eligible on {as_of} "
                                      f"under {config.value}, e.g. {bad[0]}")
            if len(set(ids)) != len(ids):
                raise FilterViolation(f"the index returned an entry twice on {as_of}")
            if self.table is not None:
                by_text = self.table.for_query(q64)
            else:                             # synthetic stores: Qdrant's returned vectors
                rows = {}
                for i, _, v in raw:
                    rows.setdefault(text_hash_of[i], np.asarray(v, dtype=np.float64))
                by_text = TextScores(rows).for_query(q64)
            res = [(i, by_text[text_hash_of[i]]) for i in ids]
            exhausted = len(raw) < limit or len(raw) >= len(eligible)
            if exhausted:
                if set(ids) != set(eligible):
                    raise FilterViolation(f"the filter admitted {len(raw)} entries, the eligible "
                                          f"set has {len(eligible)} on {as_of}")
                break
            floor = min(r[1] for r in raw) + MARGIN
            above = {text_hash_of[i] for i, s in res if s > floor}
            if len(above) >= need_groups:
                log[-1]["covered_above"] = floor
                break
            limit = min(limit * GROWTH, len(eligible))
        self.calls.append(log)
        return res, exhausted, log
