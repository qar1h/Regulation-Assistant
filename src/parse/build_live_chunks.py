"""Chunk the 13 live Master Directions, with the rules used for everything else.

    data/parsed/live_chunks.jsonl        same fields as chunks.jsonl, plus
                                         source_url, fetched_on, last_updated_on
    data/parsed/live_commencement.jsonl  same fields as commencement.jsonl

Separate files for the reason live_documents.jsonl is separate: these came from
a hand-supplied list, not from the official withdrawal lists.

`effective_from` here is when the Direction started. It is NOT a claim that
today's wording applied then. These pages are edited in place, so `mutable` is
true and a chunk may answer only for dates on or after `text_as_of`, the day we
downloaded it (CLAUDE.md s3).

    python -m src.parse.build_live_chunks
"""
import json
import pathlib

from bs4 import BeautifulSoup

from .build_live_documents import OUT as DOCS, RAW
from .chunk import chunk_html
from .commencement import parse_commencement
from .extract_html import _container, text_blocks

COM = pathlib.Path("data/parsed/live_commencement.jsonl")
OUT = pathlib.Path("data/parsed/live_chunks.jsonl")


def chunk_live(doc):
    """(commencement record, chunks) for one live document."""
    html = (RAW / f"{doc['id']}.html").read_text(encoding="utf-8")
    com = parse_commencement(text_blocks(_container(BeautifulSoup(html, "lxml"))[0]),
                             doc["issue_date"], tier=doc["tier"])
    com.update(doc_id=doc["id"], tier=doc["tier"], era=doc["era"])
    extra = {"source_url": doc["url"], "fetched_on": doc["text_as_of"],
             "last_updated_on": (doc["update_history"] or [None])[0]}
    return com, [{**c, **extra} for c in chunk_html(doc, com, html)]


def write(path, rows):
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {path} ({len(rows)})")


def main():
    docs = [json.loads(l) for l in DOCS.open(encoding="utf-8")]
    built = [chunk_live(d) for d in docs]
    write(COM, [com for com, _ in built])
    write(OUT, [c for _, chunks in built for c in chunks])


if __name__ == "__main__":
    main()
