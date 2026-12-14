"""Refetch documents using the URL the withdrawal list actually gives.

`fetch.py` builds every URL as NotificationUser.aspx?Id=<n>. That is wrong for
rows whose canonical URL is a different endpoint: **the Id spaces are not
shared**. bs_viewcontent.aspx?Id=455 and NotificationUser.aspx?Id=455 are
different documents, so those rows silently fetched the wrong circular.

    python -m src.collect.refetch_by_url
"""
import pathlib
import time

import pandas as pd
import requests

TARGETS = pathlib.Path("data/lists/pilot_targets.csv")
OUTDIR = pathlib.Path("data/raw/circulars")
HEADERS = {"User-Agent": "student-research-project/1.0"}
DELAY = 1.5


def endpoint_of(url):
    import re
    m = re.search(r"(?i)/(?:scripts/)?([a-z_]+)\.aspx", str(url))
    return m.group(1).lower() if m else ""


def fetch_url(url):
    r = requests.get(url, headers=HEADERS, timeout=30)
    if r.status_code != 200:
        return None, f"http_{r.status_code}"
    try:
        text = r.content.decode("utf-8")
    except UnicodeDecodeError:
        text = r.content.decode("cp1252", errors="replace")
    if len(text) < 2000:
        return None, "too_short"
    return text, "ok"


def main():
    t = pd.read_csv(TARGETS)
    t["endpoint"] = t.url.map(endpoint_of)
    wrong = t[t.endpoint != "notificationuser"]
    print(f"rows whose canonical URL is not NotificationUser.aspx: {len(wrong)}")
    for _, row in wrong.iterrows():
        doc_id = int(row.doc_id)
        out = OUTDIR / f"{doc_id}.html"
        text, status = fetch_url(row.url)
        if text is None:
            print(f"  {doc_id}: {status} -- left as is")
        else:
            out.write_text(text, encoding="utf-8")
            print(f"  {doc_id}: refetched from {row.endpoint}.aspx ({len(text)} chars)")
        time.sleep(DELAY)


if __name__ == "__main__":
    main()
