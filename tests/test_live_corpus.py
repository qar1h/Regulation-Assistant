"""The 13 live Directions: chunks for the improved system, and the second,
equally date-blind baseline index that holds the same documents.

    ./venv/Scripts/python.exe -m tests.test_live_corpus
"""
import collections
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, ".")
from src.baseline.naive_rag_live import live_records            # noqa: E402
from src.parse.build_documents import partial_ids               # noqa: E402
from src.parse.build_live_chunks import chunk_live              # noqa: E402
from src.parse.chunk import core_text                           # noqa: E402

OLD, NEW = pathlib.Path("data/baseline"), pathlib.Path("data/baseline_live")


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")]


def squash(s):
    return "".join(s.split())


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:300]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)

    live = {d["id"]: d for d in load("data/parsed/live_documents.jsonl")}
    docs = {d["id"]: d for d in load("data/parsed/documents.jsonl")}
    chunks, coms = load("data/parsed/live_chunks.jsonl"), load("data/parsed/live_commencement.jsonl")

    print("=== chunks of the live Directions ===")
    built = [chunk_live(d) for d in live.values()]
    check("saved files are what the code builds",
          ([c for c, _ in built] == coms, [c for _, cs in built for c in cs] == chunks), (True, True))
    check("13 documents, 1,001 chunks", (len({c["document_id"] for c in chunks}), len(chunks)), (13, 1001))
    by = collections.defaultdict(list)
    for c in chunks:
        by[c["document_id"]].append(c)
    check("chunk text is the whole document", [i for i, d in live.items()
          if squash("".join(core_text(c) for c in by[i])) != squash(d["text"])], [])
    check("ids unique, also against the withdrawn chunks",
          len({c["chunk_id"] for c in chunks + load("data/parsed/chunks.jsonl")}),
          len(chunks) + sum(1 for _ in open("data/parsed/chunks.jsonl", encoding="utf-8")))
    check("identity, URL, fetch date, mutability kept", [c["chunk_id"] for c in chunks if
          (c["source_url"], c["fetched_on"], c["text_as_of"], c["mutable"], c["status"]) !=
          (live[c["document_id"]]["url"], "2026-09-12", live[c["document_id"]]["text_as_of"],
           live[c["document_id"]]["mutable"], "live")], [])
    check("only Part B of the three Directions starts on 1 January 2026",
          sorted(c["doc_id"] for c in coms if c["default_effective_from"] == "2026-01-01"), [])

    print("\n=== documents whose rules are only in a PDF ===")
    check("12030 and 12550 are marked incomplete, and only they",
          ({i for i, d in docs.items() if d.get("content_incomplete")}, set(partial_ids())),
          ({12030, 12550}, {12030, 12550}))
    check("their chunks carry the mark", {c["document_id"] for c in load("data/parsed/chunks.jsonl")
          if c["content_incomplete"]}, {12030, 12550})

    print("\n=== the second baseline index ===")
    old, new = load(OLD / "chunks.jsonl"), load(NEW / "chunks.jsonl")
    ov, nv = np.load(OLD / "vectors.npy"), np.load(NEW / "vectors.npy")
    n = len(old)
    check("rows and vectors match", (len(new), nv.shape), (len(nv), (len(new), ov.shape[1])))
    check("the first 6,270 rows are the first baseline, unchanged",
          (n, new[:n] == old, np.array_equal(nv[:n], ov)), (6270, True, True))
    check("the rest is what the code makes from the live pages", new[n:] == live_records())
    check("every vector has length 1", bool(np.allclose(np.linalg.norm(nv, axis=1), 1, atol=1e-3)))
    check("it knows only id, position and text", {tuple(sorted(r)) for r in new}, {("chunk_ix", "doc_id", "text")})

    print("\n=== both systems hold the same documents ===")
    improved = {c["document_id"] for c in chunks} | {i for i, d in docs.items() if not d["is_pdf_shell"]}
    mine = {r["doc_id"] for r in new}
    check("documents only in the improved system", improved - mine, set())
    check("documents only in the baseline are the 6 PDF shells", mine - improved,
          {i for i, d in docs.items() if d["is_pdf_shell"]})
    base = collections.defaultdict(str)
    for r in new[n:]:
        base[r["doc_id"]] += r["text"] + " "
    # The baseline windows overlap, so compare vocabulary, not length.
    low = {i: len(set(d["text"].split()) & set(base[i].split())) / len(set(d["text"].split())) for i, d in live.items()}
    check("each live document's words are at least 97% in the baseline too",
          {i: round(v, 3) for i, v in low.items() if v < 0.97}, {})

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
