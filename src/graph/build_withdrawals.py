"""When RBI withdrew each corpus document (data/parsed/withdrawals.jsonl).

Two circulars withdrew them, each "with immediate effect" and each naming its
list as its Annex:

    13170  28 Nov 2025   Department of Regulation, 9,445 circulars
    13663  31 Jul 2026   Department of Supervision, 628 circulars

A withdrawal date is not an `effective_to`, and none is written to any chunk:

  - It is the LAST day RBI could still have meant the document, not proof that
    its rules held until then. 12382 was withdrawn in November 2025 but had
    been replaced in May. `earlier_replacement` keeps that second fact, with
    how its date is known.
  - It applies to the instrument. A clause may have ended earlier, by an
    amendment we may not hold.
  - One page can print two notifications that were withdrawn eight months
    apart. Eleven do. `withdrawn_on` is then null and `events` has both;
    `fully_withdrawn_on` is the later one.

`cannot_apply_from` is the one derived date: nothing on the page can have been
in force on or after it. Before it, the withdrawal says nothing either way.
A date D is covered by a withdrawal when D >= withdrawn_on.

A list row belongs to a document when both name the same page, endpoint and id.
A row that shares only the number is kept in `excluded_list_rows`, never in
`events` (corrections.md C26). `source_warnings` marks a row RBI itself seems to
have linked wrongly.

    python -m src.graph.build_withdrawals
"""
import json
import pathlib
import re
from collections import Counter

import pandas as pd
from bs4 import BeautifulSoup

from src.graph.refs import page_identity

DOCS = pathlib.Path("data/parsed/documents.jsonl")
RELS = pathlib.Path("data/graph/relationships.jsonl")
OUT = pathlib.Path("data/parsed/withdrawals.jsonl")

CIRCULARS = {
    "withdrawn_dor": {
        "circular_id": 13170, "circular_ref": "DOR.RRC.REC.302/33-01-010/2025-26",
        "withdrawn_on": "2025-11-28", "n_listed": 9445,
        "source_url": "https://www.rbi.org.in/Scripts/BS_CircularIndexDisplay.aspx?Id=13170",
        "source_file": "data/raw/live/13170.html",
        "quote": "9445 circulars listed in the Annex , which are either circulars whose instructions have been "
                 "consolidated or circulars which have become obsolete / redundant, are withdrawn by the Reserve "
                 "Bank with immediate effect and are hereby repealed",
    },
    "withdrawn_dos": {
        "circular_id": 13663, "circular_ref": "DoS.CO.PPG.66/11.01.005/2026-27",
        "withdrawn_on": "2026-07-31", "n_listed": 628,
        "source_url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13663&Mode=0",
        "source_file": "data/raw/withdrawal_circulars/13663.html",
        "quote": "the 628 circulars listed in the Annex , comprising those whose instructions have been consolidated "
                 "into these Directions, as well as those which have become obsolete or redundant, are hereby repealed "
                 "by the Reserve Bank with immediate effect",
    },
}
# The November list has grown since: 9,462 rows for 9,445 circulars. Its first 17
# are Directions issued on or after the circular's own date, so it cannot have
# withdrawn them, and when they were withdrawn is not stated. None is in the corpus.
ADDED_LATER = {"withdrawn_dor": 17}
# Read by hand. The link is RBI's own, so the endpoint check cannot see the problem
# and the right target is not known. The row stays; the date does not depend on it.
SOURCE_WARNINGS = {
    ("withdrawn_dor", 635): "The row names DBR.Leg.BC.25./09.07.005/2015-16, 'Opening of Current Accounts by Banks', "
                            "2 July 2015, but its link opens this document, a master circular of 1 July 2015 on NBFC "
                            "prudential norms. Row 577 names this document correctly. No other target is assumed.",
}


def page_text(path):
    soup = BeautifulSoup(pathlib.Path(path).read_text(encoding="utf-8"), "lxml")
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True))


def verify_sources():
    """Each date rests on a sentence and a date printed on a saved RBI page."""
    for name, c in CIRCULARS.items():
        text = page_text(c["source_file"])
        printed = pd.Timestamp(c["withdrawn_on"]).strftime("%B %d, %Y")
        for want in (c["quote"], c["circular_ref"], printed):
            if want not in text:
                raise ValueError(f"{name}: {want[:60]!r} not on {c['source_file']}")


def match_rows(rows, urls):
    """Split list rows into (same page, same number but another page).

    `urls` is {doc_id: the document's own url}. Rows for other ids are left out.
    """
    same, other = [], []
    for r in rows:
        if int(r["doc_id"]) in urls:
            page = page_identity(r["url"])
            ok = page is not None and page == page_identity(urls[int(r["doc_id"])])
            (same if ok else other).append(r)
    return same, other


def load_events(docs):
    """({doc_id: [withdrawal events]}, {doc_id: [excluded rows]}), one entry per list row."""
    out, excluded = {}, {}
    urls = {d["id"]: d["url"] for d in docs}
    for name, c in CIRCULARS.items():
        rows = pd.read_csv(f"data/lists/{name}.csv")
        skip = ADDED_LATER.get(name, 0)
        if len(rows) - skip != c["n_listed"]:
            raise ValueError(f"{name}: {len(rows)} - {skip} rows, but the circular says {c['n_listed']}")
        rows = rows[(rows.sno > skip) & ~rows.late_repeal].dropna(subset=["doc_id"]).to_dict("records")
        same, other = match_rows(rows, urls)
        for r in same:
            out.setdefault(int(r["doc_id"]), []).append({
                "withdrawn_on": c["withdrawn_on"], "date_basis": "stated",
                "instrument_ref": r["circular_number"], "instrument_title": r["title"],
                "list": name, "list_row": int(r["sno"]),
                **{k: c[k] for k in ("circular_id", "circular_ref", "source_url", "source_file", "quote")},
            })
        for r in other:
            excluded.setdefault(int(r["doc_id"]), []).append({
                "list": name, "list_row": int(r["sno"]),
                "instrument_ref": r["circular_number"], "instrument_title": r["title"],
                "listed_url": r["url"], "document_url": urls[int(r["doc_id"])],
                "reason": "same id number on a different RBI endpoint, so a different document",
            })
    return out, excluded


def build(doc_ids, events, excluded, rels):
    replaced = {r["superseded_id"]: r for r in rels if r["closes_superseded"]}
    out = []
    for i in doc_ids:
        ev = sorted(events.get(i, []), key=lambda e: (e["withdrawn_on"], e["list_row"]))
        dates = sorted({e["withdrawn_on"] for e in ev})
        r = replaced.get(i)
        earlier = r and {"superseding_id": r["superseding_id"], "date": r["effective_from"],
                         "date_basis": r["date_basis"]}
        stated = [r["closing_date"]] if r and r["closing_date"] else []
        out.append({
            "document_id": i,
            "withdrawal_status": ("unknown", "single", "multiple")[min(len(dates), 2)],
            "withdrawn_on": dates[0] if len(dates) == 1 else None,
            "fully_withdrawn_on": dates[-1] if dates else None,
            "events": ev,
            "earlier_replacement": earlier or None,
            "cannot_apply_from": min(stated + dates[-1:], default=None),
        })
        # Written only where there is something to say.
        if excluded.get(i):
            out[-1]["excluded_list_rows"] = excluded[i]
        warnings = [{"list": e["list"], "list_row": e["list_row"], "warning": SOURCE_WARNINGS[e["list"], e["list_row"]]}
                    for e in ev if (e.get("list"), e["list_row"]) in SOURCE_WARNINGS]
        if warnings:
            out[-1]["source_warnings"] = warnings
    return out


def main():
    verify_sources()
    docs = [json.loads(l) for l in DOCS.open(encoding="utf-8")]
    rels = [json.loads(l) for l in RELS.open(encoding="utf-8")]
    out = build([d["id"] for d in docs], *load_events(docs), rels)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    shells = {d["id"] for d in docs if d["is_pdf_shell"]}
    print(f"wrote {OUT} ({len(out)})")
    for label, rows in (("all", out), ("with text", [r for r in out if r["document_id"] not in shells])):
        print(label, dict(Counter((r["withdrawal_status"], r["withdrawn_on"]) for r in rows)))
    print("excluded rows:", [(r["document_id"], [x["list_row"] for x in r["excluded_list_rows"]])
                             for r in out if r.get("excluded_list_rows")],
          "| source warnings:", [r["document_id"] for r in out if r.get("source_warnings")])
    print("replaced before withdrawal:", [(r["document_id"], r["earlier_replacement"]["date"],
          r["earlier_replacement"]["date_basis"]) for r in out if r["earlier_replacement"]])


if __name__ == "__main__":
    main()
