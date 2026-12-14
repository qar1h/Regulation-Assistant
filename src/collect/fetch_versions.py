"""Collect version history for a NARROW pilot of mutable documents.

Deliberately not corpus-wide. The point is to demonstrate that "what changed?"
can be answered at CLAUSE level -- "the threshold went from X to Y on this
date" -- rather than only at document level ("A replaced B"). Eight documents
is enough to show it and to put a row in the results table; the corpus-wide
version goes in the README as future work with the mechanism documented.

### The documents originally chosen are not available

The brief named 12030 (20 update stamps, the richest case) and 12848. Neither
has retrievable history, and nor does any other withdrawn document:

    NotificationPreVersion.aspx?id=12030 -> "No Master Directions - Privious
                                             Version Found."   (RBI's typo)

The archive is **live-documents-only**; withdrawal removes it (corrections.md
C12). 0 of 281 withdrawn documents have one. So the only possible subjects are
the 10 live Directions that carry a Previous Versions link, and those are what
this collects.

    python -m src.collect.fetch_versions
"""
import json
import pathlib
import re
import time

import pandas as pd
import requests
from bs4 import BeautifulSoup

from ..parse.normalize import normalize_text

LIVE = pathlib.Path("data/parsed/live_documents.jsonl")
OUTDIR = pathlib.Path("data/raw/live_versions")
INDEX = pathlib.Path("data/lists/version_index.csv")
HEADERS = {"User-Agent": "student-research-project/1.0"}
DELAY = 1.5
LIST_URL = "https://www.rbi.org.in/Scripts/NotificationPreVersion.aspx?id={}"
VER_URL = "https://www.rbi.org.in/Scripts/NotificationPreVersion.aspx?id={}&Histid={}"
MAX_DOCS = 8


def get(url):
    r = requests.get(url, headers=HEADERS, timeout=60)
    time.sleep(DELAY)
    if r.status_code != 200:
        return None
    return r.content.decode("utf-8", errors="replace")


def list_versions(doc_id):
    """(histid, label) for each archived version, oldest first as listed."""
    html = get(LIST_URL.format(doc_id))
    if not html:
        return []
    soup = BeautifulSoup(html, "lxml")
    out = []
    for a in soup.find_all("a", href=True):
        m = re.search(r"Histid=(\d+)", a["href"], re.I)
        if m:
            out.append((int(m.group(1)),
                        normalize_text(a.get_text(" ", strip=True))))
    return out


def main():
    live = [json.loads(l) for l in LIVE.open(encoding="utf-8")]
    # richest first: most update stamps = most versions to diff
    cands = sorted([r for r in live if r["has_previous_versions"]],
                   key=lambda r: -r["n_updates"])[:MAX_DOCS]
    OUTDIR.mkdir(parents=True, exist_ok=True)

    rows = []
    for rec in cands:
        doc_id = rec["id"]
        vers = list_versions(doc_id)
        print(f"{doc_id}: {len(vers)} archived versions — {rec['title'][:55]}")
        for histid, label in vers:
            path = OUTDIR / f"{doc_id}_{histid}.html"
            if not path.exists():
                html = get(VER_URL.format(doc_id, histid))
                if html is None:
                    print(f"    Histid={histid}: fetch failed")
                    continue
                path.write_text(html, encoding="utf-8")
            rows.append({"doc_id": doc_id, "histid": histid, "label": label,
                         "file": str(path), "title": rec["title"][:90]})
            print(f"    Histid={histid:<5} {label}")

    d = pd.DataFrame(rows)
    d.to_csv(INDEX, index=False)
    print(f"\nwrote {INDEX} ({len(d)} versions across {d.doc_id.nunique()} documents)")
    return d


if __name__ == "__main__":
    main()
