"""Phase 3: the deliberately naive, date-blind RAG baseline.

This produces the bad number the whole ablation table is measured against, so
it has to be honest. If it accidentally benefits from any of the temporal work,
the headline staleness figure is fake and the project is worthless.

### Isolation rule

This module imports NOTHING from src/parse/, src/graph/, src/retrieve/ or
src/eval/. The few lines of HTML handling below are duplicated on purpose
rather than imported. That duplication is the point: it guarantees the
baseline cannot inherit a fix.

Specifically, the baseline does NOT get:
  - clause-level or confidence-tiered chunking   (flat 1000-char windows)
  - the mutable / immutable split                (no text_as_of, no eligibility)
  - issue_date, effective_date, commencement     (no dates in the payload AT ALL)
  - the supersession graph                       (no pruning, no superseded_by)
  - the withdrawal watermark / repeal status     (no status field)
  - BM25 or hybrid search                        (dense embeddings only)
  - reranking, query parsing, as-of filtering    (top-k straight through)
  - the PDF-shell exclusion list                 (every fetched page is indexed)

It also does not skip the 4 wrong-endpoint documents or any other corpus
hygiene, because a naive pipeline would not have known to.

    python -m src.baseline.naive_rag --build
    python -m src.baseline.naive_rag --ask "What are the digital lending rules?"
"""
import argparse
import json
import pathlib
import re

import numpy as np
from bs4 import BeautifulSoup

RAW = pathlib.Path("data/raw/circulars")
STORE = pathlib.Path("data/baseline")
CHUNK_CHARS = 1000          # flat fixed size. no clause boundaries.
CHUNK_OVERLAP = 100
TOP_K = 5
MODEL_NAME = "BAAI/bge-m3"


def naive_text(html):
    """Minimal text extraction. Deliberately duplicated, not imported.

    No normalisation, no mojibake repair, no reference cleaning -- a naive
    pipeline would not have those either.
    """
    soup = BeautifulSoup(html, "lxml")
    node = soup.find("table", class_="td") or soup.find("div", id="NotificationUser")
    if node is None:
        node = soup
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def flat_chunks(text, size=CHUNK_CHARS, overlap=CHUNK_OVERLAP):
    """Fixed-size character windows. No clause awareness whatsoever."""
    out, i = [], 0
    step = max(1, size - overlap)
    while i < len(text):
        piece = text[i:i + size]
        if piece.strip():
            out.append(piece)
        i += step
    return out


def build():
    from sentence_transformers import SentenceTransformer

    STORE.mkdir(parents=True, exist_ok=True)
    records = []
    for p in sorted(RAW.glob("*.html"), key=lambda q: int(q.stem)):
        text = naive_text(p.read_text(encoding="utf-8", errors="replace"))
        for j, piece in enumerate(flat_chunks(text)):
            # PAYLOAD: id and text only. No dates, no status, no supersession.
            records.append({"doc_id": int(p.stem), "chunk_ix": j, "text": piece})

    print(f"chunks: {len(records)} from {len(list(RAW.glob('*.html')))} documents")
    model = SentenceTransformer(MODEL_NAME)
    # Chunks are 1,000 chars (~250 tokens). bge-m3's default 8,192-token window
    # just pads them out; capping it is a CPU-time fix, not a retrieval change.
    model.max_seq_length = 512
    vecs = model.encode([r["text"] for r in records], batch_size=32,
                        show_progress_bar=True, normalize_embeddings=True)
    np.save(STORE / "vectors.npy", np.asarray(vecs, dtype=np.float32))
    with (STORE / "chunks.jsonl").open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {STORE}/vectors.npy and chunks.jsonl")


def search(question, top_k=TOP_K):
    from sentence_transformers import SentenceTransformer

    vecs = np.load(STORE / "vectors.npy")
    recs = [json.loads(l) for l in (STORE / "chunks.jsonl").open(encoding="utf-8")]
    model = SentenceTransformer(MODEL_NAME)
    model.max_seq_length = 512
    q = model.encode([question], normalize_embeddings=True)[0]
    # dense cosine only. no BM25, no filter, no rerank.
    sims = vecs @ q
    idx = np.argsort(-sims)[:top_k]
    return [(float(sims[i]), recs[i]) for i in idx]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--ask")
    ap.add_argument("--top-k", type=int, default=TOP_K)
    a = ap.parse_args()
    if a.build:
        build()
    if a.ask:
        for score, r in search(a.ask, a.top_k):
            print(f"\n[{score:.3f}] doc {r['doc_id']} chunk {r['chunk_ix']}")
            print("   ", r["text"][:220])


if __name__ == "__main__":
    main()
