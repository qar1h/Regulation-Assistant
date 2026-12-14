"""Parse the LIVE Master Directions into their own record file.

Kept deliberately separate from `documents.jsonl`. Different provenance,
different reliability:

    data/parsed/documents.jsonl       281 docs, from the official withdrawal
                                      lists. Every one is WITHDRAWN.
    data/parsed/live_documents.jsonl  13 docs, from a hand-supplied ID list of
                                      post-consolidation Master Directions.
                                      Every one is LIVE.

Do not merge the files. The withdrawn corpus has a provenance chain (official
list -> URL -> page) that the live set does not; the live set was assembled by
hand and its "live" status is an assertion to be checked, not a fact inherited
from a source.

Three fields are set by fiat rather than detected:

    mutable     = True   Master Directions are edited in place (CLAUDE.md s3)
    text_as_of  = today  what we hold is today's text, not any earlier version
    status      = "live"

`text_as_of` is the load-bearing one. Under the s3 retrieval rule a mutable
document is eligible only when `as_of_date >= text_as_of`, so these 13 can
answer "what is the rule now" and must be dropped from any point-in-time
question about a date before today.

    python -m src.parse.build_live_documents
"""
import datetime as dt
import json
import pathlib

import pandas as pd

from .extract_html import parse_document

RAW = pathlib.Path("data/raw/live")
OUT = pathlib.Path("data/parsed/live_documents.jsonl")
TARGETS = pathlib.Path("data/lists/live_targets.csv")


def main(as_of=None):
    as_of = as_of or dt.date.today().isoformat()
    tg = pd.read_csv(TARGETS)
    tg["doc_id"] = tg.doc_id.astype(str)
    known = set(tg.doc_id)

    records = []
    for p in sorted(RAW.glob("*.html"), key=lambda q: int(q.stem)):
        if p.stem not in known:
            continue
        rec = parse_document(p, withdrawal_list_date=None, title_hint=None,
                             fetch_date=as_of)

        # Detected values kept alongside the asserted ones, so a disagreement
        # between "we say live" and "the page says withdrawn" stays visible.
        rec["detected_status"] = rec["status"]
        rec["detected_mutable"] = rec["mutable"]

        rec["mutable"] = True
        rec["text_as_of"] = as_of
        rec["status"] = "live"
        rec["mutable_reason"] = rec.get("mutable_reason") or "master_direction_asserted"
        rec["provenance"] = "live_md_2025_consolidation"
        rec["source_file"] = str(p)
        records.append(rec)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({len(records)} records), text_as_of={as_of}")
    return records


if __name__ == "__main__":
    main()
