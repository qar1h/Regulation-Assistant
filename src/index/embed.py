"""Dense embeddings for search entries, with a resumable cache keyed by text hash and configuration.

Stage S4 of `data/notes/phase5_architecture_plan.md` (decision D-S3a: embed only the distinct
searchable texts of `data/index/search_entries.jsonl`). Everything runs locally on `BAAI/bge-m3`
from the Hugging Face cache; nothing is downloaded (`local_files_only`).

**What is embedded.** Each distinct `SearchEntry.text`, exactly as written: no lower-casing,
whitespace change, prefix, instruction or truncation. A text longer than `MAX_SEQ_LENGTH` tokens
(special tokens included) is refused, never cut.

**Cache key.** `sha256(fingerprint + ":" + text_hash)`, where `text_hash` is the SHA-256 of the
text's UTF-8 bytes and `fingerprint` is the SHA-256 of the canonical JSON of every setting that
changes a vector (`EmbeddingConfig.key_fields`): model id, snapshot revision, the weights file's
LFS SHA-256, pooling, normalisation, maximum length, dtype, dimension and preprocessing. Identical
texts share one key and one vector; their entries keep separate identities.

**Library versions** (sentence-transformers, transformers, torch, NumPy) are recorded in the manifest,
not keyed. They are still enforced: a cache opened under versions that are neither the creating
environment's nor an accepted one is *unverified*, and then `add_shard` (resuming) and `vectors_for`
(building the index) both refuse. `check_compatibility` re-embeds the deterministic verification
sample under the new versions. Within `COMPAT_TOLERANCE` it records the environment in the manifest
as accepted; otherwise it raises and changes nothing, and the cache is rejected for that environment.
Vectors from two environments that disagree are never mixed, and a cache is never overwritten.

**Layout,** `data/index/embeddings/`:

| file | holds |
|---|---|
| `manifest.json` | format, the key fields, the fingerprint, the creating library versions, accepted environments |
| `shards.jsonl` | one line per COMPLETED shard: name, count, SHA-256 of its two files |
| `shards/<name>.npy` | float32 `(n, 1024)` vectors |
| `shards/<name>.keys.json` | the n cache keys, in row order |

**Crash safety.** A shard's files are written to temporary names, flushed, renamed, and only then
recorded in `shards.jsonl`. A shard not recorded there is incomplete and is ignored (reported as an
orphan). A recorded shard whose files are missing, altered, mis-shaped, not finite or not unit
length is corrupt: loading fails and names it, unless `repair=True` drops it so its texts are
embedded again. A truncated final line of `shards.jsonl` (a crash while recording) is ignored.

**The baseline is untouched.** `data/baseline/` and `data/baseline_live/` are never read or
written here: their vectors are for other texts and a 512-token window.

    ./venv/Scripts/python.exe -m src.index.embed --stats
    ./venv/Scripts/python.exe -m src.index.embed --run --approved-bulk-run   # approved 2026-12-22
    ./venv/Scripts/python.exe -m src.index.embed --verify                     # completeness + re-embed sample
"""
import argparse
import dataclasses
import hashlib
import json
import os
import pathlib
import sys
import time

import numpy as np

from src.retrieve.contracts import text_sha256

ROOT = pathlib.Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / "data" / "index" / "embeddings"
MODEL_ID = "BAAI/bge-m3"
MAX_SEQ_LENGTH = 1536
DIMENSION = 1024
NORM_TOLERANCE = 1e-3
CACHE_FORMAT = 1
# Re-embedding agreement accepted as "the same vectors". Measured float32 noise is far below it:
# batch size 1 against 4, 8 and 16 differed by at most 3.8e-7 (S4 benchmark). A changed model,
# tokenizer or pooling moves vectors by orders of magnitude more.
COMPAT_TOLERANCE = 1e-4
# The verification sample: per token-length bin (as in the benchmark), a seeded choice, plus every
# text of an entry with more than one source segment (the cut variants).
VERIFY_BINS = (("short", 0, 128), ("medium", 129, 512), ("long", 513, 10**9))
VERIFY_PER_BIN = 10
VERIFY_SEED = 20261222


class CacheError(ValueError):
    """The cache is incomplete, corrupt or was made under another configuration."""


class IncompatibleCacheError(CacheError):
    """The cache was made under other library versions and has not been shown to agree."""


class TokenLimitError(ValueError):
    """A text is longer than the approved maximum input length; it is never truncated."""


# ---------------------------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------------------------

def local_model(model_id=MODEL_ID):
    """(snapshot path, revision, weights file name, weights LFS sha256) of the cached model.
    Reads the local Hugging Face cache only."""
    from huggingface_hub import snapshot_download
    path = pathlib.Path(snapshot_download(model_id, local_files_only=True))
    for name in ("model.safetensors", "pytorch_model.bin"):
        p = path / name
        if p.exists():
            blob = pathlib.Path(os.path.realpath(p)).name
            sha = blob if len(blob) == 64 and all(c in "0123456789abcdef" for c in blob) else None
            return path, path.name, name, sha
    raise CacheError(f"{model_id}: no weights file in {path}")


@dataclasses.dataclass(frozen=True)
class EmbeddingConfig:
    model_id: str
    revision: str
    weights_file: str
    weights_sha256: str | None
    max_seq_length: int = MAX_SEQ_LENGTH
    pooling: str = "cls"
    normalize: bool = True
    dtype: str = "float32"
    dimension: int = DIMENSION
    preprocessing: str = "none"           # the exact SearchEntry text
    document_prefix: str = ""             # bge-m3 dense retrieval uses no instruction

    def key_fields(self):
        return dataclasses.asdict(self)

    @property
    def fingerprint(self):
        blob = json.dumps(self.key_fields(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def cache_key(self, text_hash):
        return hashlib.sha256(f"{self.fingerprint}:{text_hash}".encode("ascii")).hexdigest()

    @classmethod
    def local(cls, model_id=MODEL_ID, **overrides):
        _, rev, wfile, wsha = local_model(model_id)
        return cls(model_id=model_id, revision=rev, weights_file=wfile, weights_sha256=wsha,
                   **overrides)


def library_versions():
    import sentence_transformers
    import torch
    import transformers
    return {"sentence_transformers": sentence_transformers.__version__,
            "transformers": transformers.__version__, "torch": torch.__version__,
            "numpy": np.__version__}


# ---------------------------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------------------------

class Embedder:
    """bge-m3 through sentence-transformers, checked against the configuration it claims."""

    def __init__(self, config, threads=None):
        import torch
        from sentence_transformers import SentenceTransformer
        if threads:
            torch.set_num_threads(threads)
        path, rev, _, _ = local_model(config.model_id)
        if rev != config.revision:
            raise CacheError(f"cached model revision {rev} is not the configured {config.revision}")
        self.config = config
        self.model = SentenceTransformer(str(path), device="cpu", local_files_only=True)
        self.model.max_seq_length = config.max_seq_length
        pool = self.model[1]
        pooling = getattr(pool, "pooling_mode", None) or pool.get_pooling_mode_str()
        if pooling != config.pooling:
            raise CacheError(f"model pooling is {pooling!r}, configured {config.pooling!r}")
        dim = (self.model.get_embedding_dimension() if hasattr(self.model, "get_embedding_dimension")
               else self.model.get_sentence_embedding_dimension())
        if dim != config.dimension:
            raise CacheError("model dimension differs from the configuration")
        if not any(type(m).__name__ == "Normalize" for m in self.model) and config.normalize:
            raise CacheError("the model has no Normalize module; vectors would rely on encode() alone")
        self.tokenizer = self.model.tokenizer

    def token_lengths(self, texts):
        return token_lengths(texts, self.tokenizer)

    def encode(self, texts, batch_size=1):
        """Unit-length float32 vectors, one row per text, in input order. Refuses any text over
        the maximum length rather than truncating it."""
        lens = self.token_lengths(texts)
        over = [(i, n) for i, n in enumerate(lens) if n > self.config.max_seq_length]
        if over:
            raise TokenLimitError(f"{len(over)} texts exceed {self.config.max_seq_length} tokens, "
                                  f"e.g. index {over[0][0]} with {over[0][1]}")
        v = self.model.encode(list(texts), batch_size=batch_size, convert_to_numpy=True,
                              normalize_embeddings=self.config.normalize, show_progress_bar=False)
        v = np.asarray(v, dtype=np.float32)
        check_vectors(v, self.config, len(texts))
        return v

    def encode_query(self, text):
        return self.encode([text], batch_size=1)[0]


def tokenizer(model_id=MODEL_ID):
    from transformers import AutoTokenizer
    path, _, _, _ = local_model(model_id)
    return AutoTokenizer.from_pretrained(str(path), local_files_only=True)


def token_lengths(texts, tok):
    """Token counts as the model sees them: special tokens included, nothing truncated."""
    return [len(tok(t, add_special_tokens=True, truncation=False)["input_ids"]) for t in texts]


def check_vectors(v, config, n):
    if v.dtype != np.float32 or v.shape != (n, config.dimension):
        raise CacheError(f"vectors have shape {v.shape} and dtype {v.dtype}, "
                         f"want ({n}, {config.dimension}) float32")
    if not np.isfinite(v).all():
        raise CacheError("vectors contain NaN or infinity")
    if config.normalize and n:
        norms = np.linalg.norm(v.astype(np.float64), axis=1)
        if np.abs(norms - 1).max() > NORM_TOLERANCE:
            raise CacheError(f"vectors are not unit length (worst norm {norms[np.abs(norms - 1).argmax()]})")


# ---------------------------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------------------------

def _sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _write_atomic(path, data):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class EmbeddingCache:
    """Vectors by cache key. `load` validates every completed shard before anything is used."""

    def __init__(self, directory, config, versions=None):
        self.dir = pathlib.Path(directory)
        self.config = config
        self.versions = versions          # the environment using the cache now
        self.recorded_versions = None     # the environment that created it
        self.accepted = []                # environments accepted by check_compatibility
        self.vectors = {}             # key -> row view
        self.shards = []              # recorded shard lines
        self.orphans = []             # shard files with no record (incomplete writes)
        self.dropped = []             # corrupt shards dropped by repair
        self.ignored_tail = None      # a truncated final record line

    # -- reading ------------------------------------------------------------------------------
    @classmethod
    def open(cls, directory, config, repair=False, create=True, versions=None):
        """`versions`: the library versions in use now (default: this process's)."""
        c = cls(directory, config, versions if versions is not None else library_versions())
        manifest = c.dir / "manifest.json"
        if not manifest.exists():
            if not create:
                raise CacheError(f"no cache at {c.dir}")
            if (c.dir / "shards.jsonl").exists():
                raise CacheError(f"{c.dir} has shard records but no manifest")
            return c
        m = json.loads(manifest.read_text(encoding="utf-8"))
        if m.get("format") != CACHE_FORMAT:
            raise CacheError(f"cache format {m.get('format')} is not {CACHE_FORMAT}")
        if m.get("fingerprint") != config.fingerprint or m.get("config") != config.key_fields():
            raise CacheError("the cache was made under another embedding configuration: "
                             f"{m.get('config')} != {config.key_fields()}")
        c.recorded_versions = m.get("library_versions")
        c.accepted = m.get("accepted_environments", [])
        c._load_shards(repair)
        return c

    @property
    def compatible(self):
        """True for a new cache, under the creating versions, or under an accepted environment."""
        if self.recorded_versions is None:
            return True
        return self.versions == self.recorded_versions or any(
            a["library_versions"] == self.versions for a in self.accepted)

    def require_compatible(self):
        if not self.compatible:
            raise IncompatibleCacheError(
                f"{self.dir} was made under {self.recorded_versions}; this environment is "
                f"{self.versions} and has not passed check_compatibility. Nothing is read for "
                "indexing or written until it does.")

    def accept_environment(self, record):
        """Record a passed compatibility check in the manifest (atomic rewrite)."""
        manifest = self.dir / "manifest.json"
        m = json.loads(manifest.read_text(encoding="utf-8"))
        m.setdefault("accepted_environments", []).append(record)
        _write_atomic(manifest, (json.dumps(m, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        self.accepted = m["accepted_environments"]

    def _load_shards(self, repair):
        idx = self.dir / "shards.jsonl"
        raw = idx.read_text(encoding="utf-8") if idx.exists() else ""
        lines = raw.split("\n")
        tail = lines.pop()                 # "" when the file ends with a newline
        if tail.strip():
            self.ignored_tail = tail       # crash while recording: the shard is not complete
        good = []
        for line in (x for x in lines if x.strip()):
            rec = json.loads(line)
            try:
                keys, vecs = self._read_shard(rec)
            except CacheError as e:
                if not repair:
                    raise
                self.dropped.append((rec.get("name"), str(e)))
                continue
            for k, row in zip(keys, vecs):
                if k in self.vectors:
                    raise CacheError(f"key {k} is in two shards")
                self.vectors[k] = row
            good.append(rec)
        self.shards = good
        recorded = {r["name"] for r in good} | {n for n, _ in self.dropped}
        sdir = self.dir / "shards"
        if sdir.exists():
            self.orphans = sorted({p.name.split(".")[0] for p in sdir.iterdir()} - recorded)
        if repair and (self.dropped or self.ignored_tail):
            self._rewrite_index()

    def _read_shard(self, rec):
        name = rec.get("name")
        npy = self.dir / "shards" / f"{name}.npy"
        kjs = self.dir / "shards" / f"{name}.keys.json"
        if not (npy.exists() and kjs.exists()):
            raise CacheError(f"shard {name}: a recorded file is missing")
        if _sha_file(npy) != rec["npy_sha256"] or _sha_file(kjs) != rec["keys_sha256"]:
            raise CacheError(f"shard {name}: file contents differ from the record")
        keys = json.loads(kjs.read_text(encoding="utf-8"))
        vecs = np.load(npy, allow_pickle=False)
        if len(keys) != rec["n"] or len(set(keys)) != len(keys):
            raise CacheError(f"shard {name}: key list does not match its record")
        try:
            check_vectors(vecs, self.config, len(keys))
        except CacheError as e:
            raise CacheError(f"shard {name}: {e}") from None
        return keys, vecs

    def _rewrite_index(self):
        body = "".join(json.dumps(r, sort_keys=True) + "\n" for r in self.shards)
        _write_atomic(self.dir / "shards.jsonl", body.encode("utf-8"))
        self.ignored_tail = None

    # -- writing ------------------------------------------------------------------------------
    def _ensure_manifest(self):
        manifest = self.dir / "manifest.json"
        if manifest.exists():
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        m = {"format": CACHE_FORMAT, "fingerprint": self.config.fingerprint,
             "config": self.config.key_fields(),
             "library_versions": self.versions, "accepted_environments": []}
        _write_atomic(manifest, (json.dumps(m, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        self.recorded_versions = self.versions

    def add_shard(self, keys, vectors):
        """Persist one completed shard. Nothing is recorded until both files are in place."""
        self.require_compatible()
        keys = list(keys)
        vectors = np.ascontiguousarray(vectors, dtype=np.float32)
        check_vectors(vectors, self.config, len(keys))
        dup = [k for k in keys if k in self.vectors]
        if dup or len(set(keys)) != len(keys):
            raise CacheError(f"shard repeats cached keys, e.g. {dup[:1]}")
        self._ensure_manifest()
        sdir = self.dir / "shards"
        sdir.mkdir(parents=True, exist_ok=True)
        n = len(self.shards) + len(self.dropped)
        name = f"shard-{n:05d}"
        while (sdir / f"{name}.npy").exists() or (sdir / f"{name}.keys.json").exists():
            n += 1
            name = f"shard-{n:05d}"
        import io
        buf = io.BytesIO()
        np.save(buf, vectors, allow_pickle=False)
        _write_atomic(sdir / f"{name}.npy", buf.getvalue())
        _write_atomic(sdir / f"{name}.keys.json", (json.dumps(keys) + "\n").encode("utf-8"))
        rec = {"name": name, "n": len(keys), "npy_sha256": _sha_file(sdir / f"{name}.npy"),
               "keys_sha256": _sha_file(sdir / f"{name}.keys.json")}
        idx = self.dir / "shards.jsonl"
        if self.ignored_tail:
            self._rewrite_index()
        with open(idx, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        self.shards.append(rec)
        for k, row in zip(keys, vectors):
            self.vectors[k] = row
        return name

    # -- use ----------------------------------------------------------------------------------
    def __contains__(self, key):
        return key in self.vectors

    def get(self, key):
        return self.vectors[key]

    def size_bytes(self):
        return sum(p.stat().st_size for p in self.dir.rglob("*") if p.is_file()) if self.dir.exists() else 0


# ---------------------------------------------------------------------------------------------
# Work
# ---------------------------------------------------------------------------------------------

def distinct_texts(entries):
    """{text_hash: text} over the entries, checking each hash."""
    out = {}
    for e in entries:
        if text_sha256(e.text) != e.text_hash:
            raise CacheError(f"{e.entry_id}: text_hash does not match its text")
        out.setdefault(e.text_hash, e.text)
    return out


def plan_work(entries, cache, lengths=None):
    """[(cache key, text_hash, text)] still to embed, shortest first, each text once."""
    texts = distinct_texts(entries)
    todo = [(cache.config.cache_key(h), h, t) for h, t in texts.items()
            if cache.config.cache_key(h) not in cache]
    if lengths is not None:
        todo.sort(key=lambda x: (lengths[x[1]], x[1]))
    else:
        todo.sort(key=lambda x: (len(x[2]), x[1]))
    return todo


def embed_missing(entries, cache, embedder, batch_size=1, shard_size=256, max_shards=None,
                  log=print):
    """Embed every distinct text not yet in the cache, one shard at a time. Safe to interrupt:
    completed shards are kept, the shard in progress is lost and redone."""
    texts = distinct_texts(entries)
    hashes = list(texts)
    lens = dict(zip(hashes, embedder.token_lengths([texts[h] for h in hashes])))
    over = {h: n for h, n in lens.items() if n > cache.config.max_seq_length}
    if over:
        raise TokenLimitError(f"{len(over)} searchable texts exceed {cache.config.max_seq_length} "
                              "tokens; stop for a decision, never truncate")
    todo = plan_work(entries, cache, lens)
    log(f"{len(texts)} distinct texts, {len(texts) - len(todo)} cached, {len(todo)} to embed")
    done = 0
    for i in range(0, len(todo), shard_size):
        if max_shards is not None and done >= max_shards:
            break
        part = todo[i:i + shard_size]
        t0 = time.perf_counter()
        v = embedder.encode([t for _, _, t in part], batch_size=batch_size)
        name = cache.add_shard([k for k, _, _ in part], v)
        done += 1
        log(f"  {name}: {len(part)} texts, {sum(lens[h] for _, h, _ in part)} tokens, "
            f"{time.perf_counter() - t0:.1f}s ({i + len(part)}/{len(todo)})")
    return done


def vectors_for(entries, cache):
    """(entry ids, matrix): one row per entry, shared rows for shared texts. Fails on any miss,
    and on a cache this environment has not been shown to agree with."""
    cache.require_compatible()
    missing = [e.entry_id for e in entries if cache.config.cache_key(e.text_hash) not in cache]
    if missing:
        raise CacheError(f"{len(missing)} entries have no cached vector, e.g. {missing[:3]}")
    return ([e.entry_id for e in entries],
            np.stack([cache.get(cache.config.cache_key(e.text_hash)) for e in entries]))


def verification_sample(entries, lengths):
    """Deterministic text hashes to re-embed: VERIFY_PER_BIN per token-length bin (seeded choice
    over the hashes sorted), plus the text of every entry with more than one source segment.
    `lengths` is {text_hash: tokens}. Returns [(bin, text_hash)] in a fixed order."""
    texts = distinct_texts(entries)
    rng = np.random.default_rng(VERIFY_SEED)
    out = []
    for name, lo, hi in VERIFY_BINS:
        pool = sorted(h for h in texts if lo <= lengths[h] <= hi)
        pick = sorted(rng.choice(len(pool), size=min(VERIFY_PER_BIN, len(pool)), replace=False)) if pool else []
        out += [(name, pool[i]) for i in pick]
    chosen = {h for _, h in out}
    for e in entries:
        if len(getattr(e, "source_segments", ())) > 1 and e.text_hash not in chosen:
            out.append(("multi_segment", e.text_hash))
            chosen.add(e.text_hash)
    return out


def compare_sample(cache, embedder, texts, hashes):
    """Re-embed `hashes` and compare with their cached vectors."""
    fresh = embedder.encode([texts[h] for h in hashes], batch_size=1)
    old = np.stack([cache.get(cache.config.cache_key(h)) for h in hashes])
    d = np.abs(fresh.astype(np.float64) - old.astype(np.float64)).max(axis=1)
    cos = (fresh.astype(np.float64) * old.astype(np.float64)).sum(axis=1)
    return {"n": len(hashes), "max_abs_diff": float(d.max()), "min_cosine": float(cos.min()),
            "per_text": {h: float(x) for h, x in zip(hashes, d)}}


def verify_sample(entries, cache, embedder, n=16, tolerance=COMPAT_TOLERANCE):
    """Re-embed n cached texts and compare: (max absolute difference, min cosine, within)."""
    texts = distinct_texts(entries)
    hashes = sorted(h for h in texts if cache.config.cache_key(h) in cache)[:n]
    r = compare_sample(cache, embedder, texts, hashes)
    return r["max_abs_diff"], r["min_cosine"], r["max_abs_diff"] <= tolerance


def check_compatibility(entries, cache, embedder, tolerance=COMPAT_TOLERANCE, log=print):
    """Accept this environment for the cache, or reject the cache for it. Re-embeds the cached
    texts of the verification sample under the current libraries. Passing records the environment
    in the manifest; failing raises IncompatibleCacheError and writes nothing."""
    if cache.compatible:
        return None
    texts = distinct_texts(entries)
    cached = {h: t for h, t in texts.items() if cache.config.cache_key(h) in cache}
    if not cached:
        raise IncompatibleCacheError("no cached text of these entries to compare: cannot establish "
                                     "compatibility")
    lens = dict(zip(cached, embedder.token_lengths(list(cached.values()))))
    sample = [h for _, h in verification_sample([e for e in entries if e.text_hash in cached], lens)]
    r = compare_sample(cache, embedder, cached, sample)
    record = {"library_versions": cache.versions, "sample": r["n"],
              "max_abs_diff": r["max_abs_diff"], "min_cosine": r["min_cosine"], "tolerance": tolerance}
    if not r["max_abs_diff"] <= tolerance:
        raise IncompatibleCacheError(
            f"cache rejected for {cache.versions}: re-embedded vectors differ by up to "
            f"{r['max_abs_diff']:.3g} (> {tolerance}). Use a new cache directory; this one is unchanged.")
    cache.accept_environment(record)
    log(f"environment accepted for the cache: {record}")
    return record


def stats(entries, tok, config):
    texts = distinct_texts(entries)
    lens = np.array(token_lengths(list(texts.values()), tok))
    n = len(texts)
    return {
        "entries": len(entries), "distinct_texts": n,
        "characters_distinct": sum(len(t) for t in texts.values()),
        "tokens_total": int(lens.sum()),
        "tokens_percentiles": {p: int(np.percentile(lens, p)) for p in (50, 90, 95, 99, 100)},
        "over_512": int((lens > 512).sum()), "over_1024": int((lens > 1024).sum()),
        "over_limit": int((lens > config.max_seq_length).sum()),
        "max_tokens": int(lens.max()),
        "vector_bytes": n * config.dimension * 4,
    }


def main():
    from src.index import build_search_entries as bse
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--approved-bulk-run", action="store_true",
                    help="required with --run: the bulk embedding needs explicit approval")
    ap.add_argument("--batch-size", type=int, default=1,
                    help="1 was fastest on the S4 CPU benchmark (bs 4, 8 and 16 were 20-50%% slower)")
    ap.add_argument("--shard-size", type=int, default=256)
    ap.add_argument("--threads", type=int)
    ap.add_argument("--verify", action="store_true",
                    help="check the completed cache and re-embed the verification sample")
    a = ap.parse_args()
    entries = bse.load()
    config = EmbeddingConfig.local()
    if a.stats:
        print(json.dumps({"fingerprint": config.fingerprint, "config": config.key_fields(),
                          **stats(entries, tokenizer(), config)}, indent=2))
    if a.run:
        if not a.approved_bulk_run:
            print("refusing: the bulk embedding needs --approved-bulk-run (S4 approval checkpoint)")
            return 2
        cache = EmbeddingCache.open(CACHE_DIR, config)
        embedder = Embedder(config, a.threads)
        if not cache.compatible:
            check_compatibility(entries, cache, embedder)      # raises, writing nothing, on failure
        t0 = time.perf_counter()
        embed_missing(entries, cache, embedder, a.batch_size, a.shard_size)
        print(f"embedding finished in {time.perf_counter() - t0:.1f}s")
    if a.verify:
        report = verify_complete(entries, EmbeddingCache.open(CACHE_DIR, config, create=False),
                                 Embedder(config, a.threads))
        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1
    return 0


def verify_complete(entries, cache, embedder):
    """The S4 post-run checks: every distinct text has a valid vector under this configuration,
    every shard is intact (checked on open), nothing extra or orphaned, and the verification
    sample re-embeds within COMPAT_TOLERANCE."""
    cache.require_compatible()
    texts = distinct_texts(entries)
    want = {cache.config.cache_key(h): h for h in texts}
    missing = [h for k, h in want.items() if k not in cache]
    extra = sorted(set(cache.vectors) - set(want))
    mat = np.stack([cache.get(k) for k in want if k in cache])
    norms = np.linalg.norm(mat.astype(np.float64), axis=1)
    lens = dict(zip(texts, embedder.token_lengths(list(texts.values()))))
    sample = verification_sample(entries, lens)
    r = compare_sample(cache, embedder, texts, [h for _, h in sample])
    by_bin = {}
    for b, h in sample:
        by_bin.setdefault(b, []).append(r["per_text"][h])
    report = {
        "distinct_texts": len(texts), "cached_vectors": len(cache.vectors), "missing": len(missing),
        "extra_keys": len(extra), "orphan_shards": cache.orphans, "dropped_shards": cache.dropped,
        "ignored_tail": cache.ignored_tail is not None, "shards": len(cache.shards),
        "dimension": int(mat.shape[1]), "dtype": str(mat.dtype), "all_finite": bool(np.isfinite(mat).all()),
        "max_norm_error": float(np.abs(norms - 1).max()), "fingerprint": cache.config.fingerprint,
        "sample": {"n": r["n"], "by_bin": {b: {"n": len(v), "max_abs_diff": max(v)} for b, v in by_bin.items()},
                   "max_abs_diff": r["max_abs_diff"], "min_cosine": r["min_cosine"],
                   "tolerance": COMPAT_TOLERANCE},
        "size_bytes": cache.size_bytes(),
    }
    report["ok"] = (not missing and not extra and not cache.orphans and not cache.dropped
                    and report["all_finite"] and report["dimension"] == cache.config.dimension
                    and report["max_norm_error"] <= NORM_TOLERANCE
                    and r["max_abs_diff"] <= COMPAT_TOLERANCE)
    return report


if __name__ == "__main__":
    sys.exit(main())
