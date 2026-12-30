"""S4 embedding cache: identity, deduplication, resumption, corruption, library changes and the
token limit.

Runs with a fake embedder (no model is loaded), in a temporary directory: the project cache
`data/index/embeddings/` and both baseline stores are never touched. One section reads the real
local model's configuration from the Hugging Face cache (offline) without loading weights.

    ./venv/Scripts/python.exe -m tests.test_embed_cache
"""
import dataclasses
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile

import numpy as np

sys.path.insert(0, ".")
from src.index import build_search_entries as B                            # noqa: E402
from src.index import embed as M                                            # noqa: E402

DIM = 8


def sha_tree(path):
    p = pathlib.Path(path)
    files = sorted(x for x in p.rglob("*") if x.is_file()) if p.exists() else []
    return {str(x): hashlib.sha256(x.read_bytes()).hexdigest() for x in files}


class FakeEmbedder:
    """Deterministic unit vectors from the text; counts what it was asked to embed."""

    def __init__(self, config, max_tokens=None):
        self.config = config
        self.calls = []
        self.max_tokens = max_tokens

    def token_lengths(self, texts):
        return [len(t.split()) + 2 for t in texts]

    def encode(self, texts, batch_size=8):
        self.calls.append(list(texts))
        rows = []
        for t in texts:
            seed = int(hashlib.sha256(t.encode()).hexdigest()[:8], 16)
            v = np.random.default_rng(seed).standard_normal(self.config.dimension)
            rows.append(v / np.linalg.norm(v))
        return np.asarray(rows, dtype=np.float32)


class DriftedEmbedder(FakeEmbedder):
    """The same texts under a library change that moves every vector by `shift`."""

    def __init__(self, config, shift):
        super().__init__(config)
        self.shift = shift

    def encode(self, texts, batch_size=8):
        v = super().encode(texts, batch_size).astype(np.float64)
        v[:, 0] += self.shift
        return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)


V = {"test": "1"}                     # the library versions a test cache is made under
V2 = {"test": "2"}                    # a changed environment


@dataclasses.dataclass
class FakeEntry:
    entry_id: str
    text: str
    text_hash: str


def entries_for(texts):
    return [FakeEntry(f"e{i}", t, M.text_sha256(t)) for i, t in enumerate(texts)]


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    def raises(fn, exc=M.CacheError):
        try:
            fn()
        except exc:
            return True
        return False

    guarded = ["data/baseline", "data/baseline_live", "data/index/embeddings"]
    before = {g: sha_tree(g) for g in guarded}
    base = M.EmbeddingConfig(model_id="BAAI/bge-m3", revision="rev", weights_file="pytorch_model.bin",
                             weights_sha256="0" * 64, dimension=DIM)

    print("=== cache identity ===")
    for field, value in [("model_id", "other/model"), ("revision", "rev2"), ("weights_sha256", "1" * 64),
                         ("weights_file", "model.safetensors"), ("max_seq_length", 512),
                         ("pooling", "mean"), ("normalize", False), ("dtype", "float16"), ("dimension", 16),
                         ("preprocessing", "lowercase"), ("document_prefix", "passage: ")]:
        other = dataclasses.replace(base, **{field: value})
        check(f"changing {field} changes the fingerprint and every key",
              (other.fingerprint != base.fingerprint, other.cache_key("a" * 64) != base.cache_key("a" * 64)),
              (True, True))
    check("the key depends on the exact text: one changed space changes it",
          base.cache_key(M.text_sha256("a  b")) != base.cache_key(M.text_sha256("a b")))
    check("the same text under the same configuration has one key",
          base.cache_key(M.text_sha256("x")), base.cache_key(M.text_sha256("x")))
    # By field name: the weights file name `pytorch_model.bin` contains "torch" as a substring.
    check("library versions are recorded, not keyed",
          set(base.key_fields()) & set(M.library_versions()), set())

    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        texts = [f"text number {i} " + "word " * (i % 7) for i in range(25)]
        ents = entries_for(texts + texts[:5])            # five texts appear twice
        print("\n=== each distinct text embedded once; resumable ===")
        d1 = tmp / "c1"
        cache = M.EmbeddingCache.open(d1, base, versions=V)
        emb = FakeEmbedder(base)
        n = M.embed_missing(ents, cache, emb, shard_size=10, max_shards=1, log=lambda *_: None)
        check("an interrupted run keeps its completed shard", (n, len(cache.vectors)), (1, 10))
        cache = M.EmbeddingCache.open(d1, base, versions=V)
        emb2 = FakeEmbedder(base)
        M.embed_missing(ents, cache, emb2, shard_size=10, log=lambda *_: None)
        done = [t for c in emb.calls + emb2.calls for t in c]
        check("resumption embeds only what is missing; each of the 25 distinct texts once",
              (len(done), len(set(done)), len(cache.vectors)), (25, 25, 25))
        check("a third run embeds nothing", (M.embed_missing(ents, M.EmbeddingCache.open(d1, base, versions=V),
                                                             FakeEmbedder(base), log=lambda *_: None)), 0)
        ids, mat = M.vectors_for(ents, M.EmbeddingCache.open(d1, base, versions=V))
        check("shared texts give identical rows to distinct entries", (len(ids), len(set(ids)),
              bool(np.array_equal(mat[0], mat[25]))), (30, 30, True))
        check("vectors_for refuses an entry with no vector",
              raises(lambda: M.vectors_for(ents + entries_for(["never embedded"]), M.EmbeddingCache.open(d1, base, versions=V))))
        check("a text whose hash does not match is refused",
              raises(lambda: M.distinct_texts([FakeEntry("x", "a", M.text_sha256("b"))])))

        print("\n=== incomplete writes are never treated as complete ===")
        d2 = tmp / "c2"
        shutil.copytree(d1, d2)
        np.save(d2 / "shards" / "shard-00099.npy", np.ones((1, DIM), np.float32))
        c = M.EmbeddingCache.open(d2, base, versions=V)
        check("a shard file with no record is an orphan, not cached data", (c.orphans, len(c.vectors)),
              (["shard-00099"], 25))
        with open(d2 / "shards.jsonl", "a", encoding="utf-8") as fh:
            fh.write('{"name": "shard-00100", "n"')                  # crash mid-record
        c = M.EmbeddingCache.open(d2, base, versions=V)
        check("a truncated last record line is ignored", (c.ignored_tail is not None, len(c.vectors)), (True, 25))
        M.embed_missing(entries_for(["one more text"]), c, FakeEmbedder(base), log=lambda *_: None)
        c = M.EmbeddingCache.open(d2, base, versions=V)
        check("the next write repairs the record file and the cache reopens cleanly",
              (c.ignored_tail, len(c.vectors)), (None, 26))

        print("\n=== corruption and incompatibility are detected ===")
        d3 = tmp / "c3"
        shutil.copytree(d1, d3)
        rec = json.loads((d3 / "shards.jsonl").read_text().splitlines()[0])
        p = d3 / "shards" / f"{rec['name']}.npy"
        v = np.load(p)
        v[0, 0] += 0.5
        np.save(p, v)
        check("an altered shard is refused by name", raises(lambda: M.EmbeddingCache.open(d3, base, versions=V)))
        c = M.EmbeddingCache.open(d3, base, versions=V, repair=True)
        check("repair drops it and its texts become missing again", (len(c.dropped), len(c.vectors)), (1, 15))
        emb3 = FakeEmbedder(base)
        M.embed_missing(ents, c, emb3, log=lambda *_: None)
        check("... and are embedded again", (sum(len(x) for x in emb3.calls),
                                             len(M.EmbeddingCache.open(d3, base, versions=V).vectors)), (10, 25))
        d4 = tmp / "c4"
        shutil.copytree(d1, d4)
        (d4 / "shards" / f"{rec['name']}.keys.json").unlink()
        check("a recorded shard with a missing file is refused", raises(lambda: M.EmbeddingCache.open(d4, base, versions=V)))
        check("a cache made under another configuration is refused",
              raises(lambda: M.EmbeddingCache.open(d1, dataclasses.replace(base, max_seq_length=512), versions=V)))
        c = M.EmbeddingCache.open(tmp / "c5", base, versions=V)
        bad = np.ones((1, DIM), np.float32)
        check("a non-unit vector is refused", raises(lambda: c.add_shard(["k1"], bad)))
        nan = np.full((1, DIM), np.nan, np.float32)
        check("a NaN vector is refused", raises(lambda: c.add_shard(["k1"], nan)))
        check("a wrong dimension is refused", raises(lambda: c.add_shard(["k1"], np.ones((1, DIM + 1)) / 3)))
        check("one key per row", raises(lambda: c.add_shard(["k1", "k2"], bad / np.linalg.norm(bad))))
        check("nothing was written by refused shards", (tmp / "c5" / "shards.jsonl").exists(), False)

        print("\n=== a library change cannot silently mix vectors ===")
        d7 = tmp / "c7"
        shutil.copytree(d1, d7)
        before7 = sha_tree(d7)
        c = M.EmbeddingCache.open(d7, base, versions=V2)
        check("the creating versions are recorded in the manifest, apart from the key",
              (c.recorded_versions, c.compatible, json.loads((d7 / "manifest.json").read_text())["library_versions"]),
              (V, False, V))
        check("under changed versions, resuming is refused", raises(
            lambda: M.embed_missing(ents + entries_for(["a new text"]), c, FakeEmbedder(base), log=lambda *_: None),
            M.IncompatibleCacheError))
        check("... and so is reading vectors for an index", raises(lambda: M.vectors_for(ents, c), M.IncompatibleCacheError))
        check("... and nothing was written", sha_tree(d7), before7)
        check("a check whose vectors disagree rejects the cache and writes nothing",
              (raises(lambda: M.check_compatibility(ents, c, DriftedEmbedder(base, 0.05), log=lambda *_: None),
                      M.IncompatibleCacheError), c.compatible, sha_tree(d7) == before7), (True, False, True))
        c = M.EmbeddingCache.open(d7, base, versions=V2)
        check("... and the rejection holds when the cache is opened again", c.compatible, False)
        drift = DriftedEmbedder(base, 1e-6)
        rec = M.check_compatibility(ents, c, drift, log=lambda *_: None)
        check("a check that agrees within the tolerance accepts the environment and records it",
              (c.compatible, rec["library_versions"], rec["max_abs_diff"] <= M.COMPAT_TOLERANCE, rec["sample"] > 0,
               json.loads((d7 / "manifest.json").read_text())["accepted_environments"][0]["library_versions"]),
              (True, V2, True, True, V2))
        check("... it re-embedded the deterministic verification sample",
              sorted(t for call in drift.calls for t in call) == sorted(
                  {e.text_hash: e.text for e in ents}[h] for _, h in M.verification_sample(
                      ents, {e.text_hash: len(e.text.split()) + 2 for e in ents})))
        c = M.EmbeddingCache.open(d7, base, versions=V2)
        check("reopened under the accepted versions: resuming and reading are allowed",
              (c.compatible, M.embed_missing(ents + entries_for(["a new text"]), c, FakeEmbedder(base),
                                             log=lambda *_: None), len(M.vectors_for(ents, c)[0])), (True, 1, 30))
        check("the original versions stay accepted; a third set does not",
              (M.EmbeddingCache.open(d7, base, versions=V).compatible,
               M.EmbeddingCache.open(d7, base, versions={"test": "3"}).compatible), (True, False))
        check("a cache with nothing cached for these entries cannot be accepted",
              raises(lambda: M.check_compatibility(entries_for(["unseen"]), M.EmbeddingCache.open(
                  d7, base, versions={"test": "3"}), FakeEmbedder(base), log=lambda *_: None), M.IncompatibleCacheError))

        print("\n=== the token limit: refuse, never truncate ===")
        long = entries_for(["word " * (base.max_seq_length + 5)])
        c = M.EmbeddingCache.open(tmp / "c6", base, versions=V)
        emb4 = FakeEmbedder(base)
        check("a text over the maximum length stops the run before anything is embedded",
              (raises(lambda: M.embed_missing(long, c, emb4, log=lambda *_: None), M.TokenLimitError),
               emb4.calls, (tmp / "c6").exists()), (True, [], False))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n=== the real configuration (offline, weights not loaded) ===")
    real = M.EmbeddingConfig.local()
    path, rev, wfile, wsha = M.local_model()
    main_ref = (path.parents[1] / "refs" / "main").read_text().strip()
    check("model, revision = the cache's refs/main, weights LFS hash, 1,536 tokens, CLS, normalised, float32, 1,024",
          (real.model_id, real.revision == main_ref, real.weights_file, len(real.weights_sha256 or ""),
           real.max_seq_length, real.pooling, real.normalize, real.dtype, real.dimension, real.preprocessing),
          ("BAAI/bge-m3", True, "pytorch_model.bin", 64, 1536, "cls", True, "float32", 1024, "none"))
    ents = B.load()
    texts = M.distinct_texts(ents)
    lens = M.token_lengths(list(texts.values()), M.tokenizer())
    check("every distinct searchable text fits the approved 1,536 tokens (special tokens included)",
          (len(texts), max(lens) <= real.max_seq_length, max(lens)), (4441, True, 1402))
    check("the project cache, data/baseline and data/baseline_live are unchanged",
          {g: sha_tree(g) for g in guarded}, before)

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    for f_ in failures:
        print("  -", f_)
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
