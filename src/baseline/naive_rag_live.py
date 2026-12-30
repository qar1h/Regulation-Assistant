"""The same date-blind baseline, over a corpus that also holds the live Directions.

The Phase 3 index (data/baseline/) holds only withdrawn documents, so every
answer it gives to "what is the rule now?" is stale by construction, and a 100%
staleness rate would say nothing about date-blindness. This builds a SECOND
index, in data/baseline_live/, from the same 281 pages plus the 13 live ones.
The first index and its module are not touched.

Nothing about the method changes: naive_text, flat_chunks, the model and its
settings are the ones in naive_rag.py, and the payload is still
{doc_id, chunk_ix, text}. "Live" is not recorded anywhere, because a date-blind
system would not know. The 281 pages' rows and vectors are copied, not
recomputed; --check re-embeds a sample to confirm they still match the model.

Like naive_rag.py, this imports nothing from src/parse, src/graph, src/retrieve
or src/eval.

    python -m src.baseline.naive_rag_live --build     (about 40 minutes on CPU)
    python -m src.baseline.naive_rag_live --check
    python -m src.baseline.naive_rag_live --ask "What are the digital lending rules?"
"""
import argparse
import csv
import json
import pathlib

import numpy as np

from .naive_rag import MODEL_NAME, STORE as WITHDRAWN_STORE, TOP_K, flat_chunks, naive_text

LIVE_RAW = pathlib.Path("data/raw/live")
# data/raw/live also holds 13170, the circular that withdrew the others. It is
# evidence about the corpus, not a rule in it, so the target list decides.
LIVE_TARGETS = pathlib.Path("data/lists/live_targets.csv")
STORE = pathlib.Path("data/baseline_live")
BATCH = 32


def load_model():
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(MODEL_NAME)
    model.max_seq_length = 512          # as in naive_rag.build
    return model


def encode(model, texts):
    return np.asarray(model.encode(texts, batch_size=BATCH, normalize_embeddings=True,
                                   show_progress_bar=False), dtype=np.float32)


def read_rows(store):
    return [json.loads(l) for l in (store / "chunks.jsonl").open(encoding="utf-8")]


def live_records():
    with LIVE_TARGETS.open(encoding="utf-8") as fh:
        ids = sorted(int(r["doc_id"]) for r in csv.DictReader(fh))
    out = []
    for i in ids:
        text = naive_text((LIVE_RAW / f"{i}.html").read_text(encoding="utf-8", errors="replace"))
        out += [{"doc_id": i, "chunk_ix": j, "text": t} for j, t in enumerate(flat_chunks(text))]
    return out


def build():
    """Embeds in saved shards, so an interrupted build resumes."""
    old, old_vecs = read_rows(WITHDRAWN_STORE), np.load(WITHDRAWN_STORE / "vectors.npy")
    assert len(old) == len(old_vecs)
    new = live_records()
    print(f"{len(old)} rows copied, {len(new)} live rows to embed", flush=True)
    shards = STORE / "_shards"
    shards.mkdir(parents=True, exist_ok=True)
    model, parts, step = None, [], BATCH * 4
    for i in range(0, len(new), step):
        p = shards / f"{i:05d}.npy"
        if not p.exists():
            model = model or load_model()
            np.save(p, encode(model, [r["text"] for r in new[i:i + step]]))
            print(f"{min(i + step, len(new))}/{len(new)}", flush=True)
        parts.append(np.load(p))
    vecs = np.vstack([old_vecs, *parts])
    assert len(vecs) == len(old) + len(new)
    np.save(STORE / "vectors.npy", vecs)
    with (STORE / "chunks.jsonl").open("w", encoding="utf-8") as fh:
        for r in old + new:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    for p in shards.glob("*.npy"):
        p.unlink()
    shards.rmdir()
    print(f"wrote {STORE}: {len(vecs)} rows", flush=True)


def check(n=48):
    """Do stored vectors match what the model gives today? Lowest cosine, by part."""
    rows, vecs = read_rows(STORE), np.load(STORE / "vectors.npy")
    n_old = len(read_rows(WITHDRAWN_STORE))
    out, model = {}, load_model()
    for name, lo, hi in (("copied", 0, n_old), ("live", n_old, len(rows))):
        ix = np.linspace(lo, hi - 1, n // 2).astype(int)
        out[name] = float((encode(model, [rows[i]["text"] for i in ix]) * vecs[ix]).sum(1).min())
        print(f"{name}: lowest cosine over {len(ix)} rows = {out[name]:.6f}")
    return out


def search(question, top_k=TOP_K):
    vecs, rows = np.load(STORE / "vectors.npy"), read_rows(STORE)
    sims = vecs @ encode(load_model(), [question])[0]
    return [(float(sims[i]), rows[i]) for i in np.argsort(-sims)[:top_k]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--ask")
    ap.add_argument("--top-k", type=int, default=TOP_K)
    a = ap.parse_args()
    if a.build:
        build()
    if a.check:
        check()
    if a.ask:
        for score, r in search(a.ask, a.top_k):
            print(f"\n[{score:.3f}] doc {r['doc_id']} chunk {r['chunk_ix']}\n    {r['text'][:220]}")


if __name__ == "__main__":
    main()
