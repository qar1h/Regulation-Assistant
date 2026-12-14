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


def main():
    tg = pd.read_csv(TARGETS)
    tg["doc_id"] = tg.doc_id.astype(str)
    meta = tg.set_index("doc_id")[["date_iso", "title"]].to_dict("index")

    excluded = set()
    if EXCLUDED.exists():
        ex = pd.read_csv(EXCLUDED)
        excluded = set(ex.doc_id.astype(str))

    records = []
    for p in sorted(RAW.glob("*.html"), key=lambda q: int(q.stem)):
        m = meta.get(p.stem, {})
        rec = parse_document(p,
                             withdrawal_list_date=m.get("date_iso"),
                             title_hint=m.get("title"))
        rec["excluded"] = p.stem in excluded
        records.append(rec)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({len(records)} records)")
    return records


if __name__ == "__main__":
    main()
