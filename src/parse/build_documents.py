"""Build data/parsed/documents.jsonl from the fetched HTML.

    python -m src.parse.build_documents
"""
import json
import pathlib

import pandas as pd

from .extract_html import parse_document

RAW = pathlib.Path("data/raw/circulars")
OUT = pathlib.Path("data/parsed/documents.jsonl")
TARGETS = pathlib.Path("data/lists/pilot_targets.csv")
EXCLUDED = pathlib.Path("data/lists/excluded.csv")
# Pages that carry real text (dates, preamble) but whose rules are in a PDF we
# do not hold. Kept in the corpus and marked, unlike the shells in EXCLUDED.
PARTIAL = pathlib.Path("data/lists/partial_documents.csv")


def partial_ids():
    return set(pd.read_csv(PARTIAL).doc_id)


def load_targets():
    """{doc_id: {date_iso, title, url}} as the official lists give them."""
    tg = pd.read_csv(TARGETS)
    tg["doc_id"] = tg.doc_id.astype(str)
    return tg.set_index("doc_id")[["date_iso", "title", "url"]].to_dict("index")


def main():
    meta = load_targets()

    excluded = set()
    if EXCLUDED.exists():
        ex = pd.read_csv(EXCLUDED)
        excluded = set(ex.doc_id.astype(str))

    partial = partial_ids()
    records = []
    for p in sorted(RAW.glob("*.html"), key=lambda q: int(q.stem)):
        m = meta.get(p.stem, {})
        rec = parse_document(p,
                             withdrawal_list_date=m.get("date_iso"),
                             title_hint=m.get("title"),
                             source_url=m.get("url"))
        rec["excluded"] = p.stem in excluded
        rec["content_incomplete"] = rec["id"] in partial
        records.append(rec)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({len(records)} records)")
    unverified = [r["id"] for r in records if r["url_verified"] is not True]
    print(f"source URLs not confirmed by the cached page: {unverified or 'none'}")
    return records


if __name__ == "__main__":
    main()
