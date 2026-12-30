"""Embeds the two approved texts, once, into the supplement cache `data/index/v3/embeddings/`. The first cache is only read.

    bash data/index/v3/embedding-run/run.sh probe    # what the guard must refuse; loads the encoder's class, not its weights
    bash data/index/v3/embedding-run/run.sh run      # the run; refuses if the supplement exists
"""
import hashlib, json, os, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
import sitecustomize as G
from src.index import build_index_v2 as I2
from src.index import embed
from src.retrieve import validity as V

OK = json.loads((HERE / "approval.json").read_text(encoding="utf-8"))
OUT = HERE.parent / "embeddings"
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def probe():
    from sentence_transformers import CrossEncoder, SentenceTransformer
    import socket
    fake = SentenceTransformer.__new__(SentenceTransformer)
    out = {}
    for name, f in (("another model", lambda: SentenceTransformer("BAAI/bge-reranker-v2-m3")), ("reranker", lambda: CrossEncoder("BAAI/bge-reranker-v2-m3")),
                    ("another text", lambda: fake.encode(["a text that nobody approved"])), ("Ollama", lambda: socket.create_connection(("127.0.0.1", 11434), 2)),
                    ("outside address", lambda: socket.create_connection(("1.1.1.1", 443), 2))):
        try:
            f()
            out[name] = "NOT REFUSED"
        except RuntimeError as e:
            out[name] = "refused" if str(e).startswith("guard:") else f"?? {e}"
    print(json.dumps(out))
    return any(v != "refused" for v in out.values())


def run():
    if OUT.exists():
        raise SystemExit("the supplement cache exists: the run is never repeated")
    config = embed.EmbeddingConfig.local()
    if config.fingerprint != OK["embedding_fingerprint"]:
        raise SystemExit("the encoder configuration is not the approved one")
    cache, has = I2.cached_hashes()
    cache.require_compatible()
    pending = [x for x in I2.pending(V.Sources(), has) if not x["has_vector"]]
    got = sorted((x["row_id"], x["entry_id"], x["text_hash"], x["characters"], x["from"]) for x in pending)
    want = sorted((t["row_id"], t["entry_id"], t["text_sha256"], t["characters"], t["from"]) for t in OK["texts"])
    if got != want:
        raise SystemExit(f"the texts that need a vector are not the two approved ones: {got}")
    texts = [x["text"] for x in pending]
    if [embed.text_sha256(t) for t in texts] != [x["text_hash"] for x in pending]:
        raise SystemExit("a text does not have its hash")
    before = {p.name: sha(p) for p in sorted(embed.CACHE_DIR.rglob("*")) if p.is_file()}
    t0 = time.perf_counter()
    e = embed.Embedder(config)
    t1 = time.perf_counter()
    lens = e.token_lengths(texts)
    v = e.encode(texts, batch_size=1)
    t2 = time.perf_counter()
    new = embed.EmbeddingCache.open(OUT, config)
    name = new.add_shard([config.cache_key(x["text_hash"]) for x in pending], v)
    back = embed.EmbeddingCache.open(OUT, config, create=False)
    rec = {"approval": {"id": OK["approval_id"], "sha256": sha(HERE / "approval.json")}, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "guard_sha256": sha(G.__file__), "runner_sha256": sha(__file__), "embedding": {"fingerprint": config.fingerprint, **config.key_fields()}, "library_versions": embed.library_versions(),
           "same_environment_as_the_first_cache": cache.versions == cache.recorded_versions,
           "model_loads": len(G._loads), "texts_encoded": len(texts), "load_seconds": round(t1 - t0, 2), "encode_seconds": round(t2 - t1, 2), "threads": __import__("torch").get_num_threads(),
           "vectors": [{"entry_id": x["entry_id"], "row_id": x["row_id"], "text_sha256": x["text_hash"], "cache_key": config.cache_key(x["text_hash"]), "tokens": n, "shard": name, "row": i,
                        "vector_sha256": hashlib.sha256(back.get(config.cache_key(x["text_hash"])).tobytes()).hexdigest(), "read_back_identical": bool((back.get(config.cache_key(x["text_hash"])) == v[i]).all())}
                       for i, (x, n) in enumerate(zip(pending, lens))],
           "first_cache_unchanged": before == {p.name: sha(p) for p in sorted(embed.CACHE_DIR.rglob("*")) if p.is_file()}, "first_cache_files": len(before)}
    (HERE / "record.json").write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(rec, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit({"probe": probe, "run": run}[sys.argv[1]]())
