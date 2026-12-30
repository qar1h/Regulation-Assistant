"""Source URLs must come from evidence, never be rebuilt from the Id.

`bs_viewcontent.aspx?Id=455` and `NotificationUser.aspx?Id=455` are different
documents (corrections.md C6). The pages were refetched correctly, but the
parser still wrote `NotificationUser.aspx?Id=<n>` into every record, so a
citation to these four would have opened somebody else's circular (C15).

Two independent pieces of evidence, which must agree:
  - the URL the official withdrawal list gives
  - the page's own <form action>, i.e. the endpoint that served our copy

    ./venv/Scripts/python.exe -m tests.test_source_urls
"""
import pathlib
import sys

import pandas as pd

sys.path.insert(0, ".")
from src.parse.build_documents import load_targets                 # noqa: E402
from src.parse.extract_html import page_endpoint, parse_document    # noqa: E402

RAW = pathlib.Path("data/raw/circulars")
LIVE = pathlib.Path("data/raw/live")

# doc -> (path in the official list, text that identifies the intended circular)
WRONG_ENDPOINT = {
    455: ("/scripts/bs_viewcontent.aspx?Id=455", "DNBS. 189 / CGM(PK)-2006"),
    456: ("/scripts/bs_viewcontent.aspx?Id=456", "DNBS. 190 / CGM(PK)-2006"),
    1149: ("/scripts/bs_viewcontent.aspx?Id=1149", "No Objection Certificate"),
    1330: ("/Scripts/bs_viewcontent.aspx?Id=1330", "03.05.002 / 2007-2008"),
}


def main():
    failures = []

    def check(label, ok, detail=""):
        print(f"  {'ok  ' if ok else 'FAIL'} {label} {detail if not ok else ''}")
        if not ok:
            failures.append(f"{label} {detail}")

    targets = load_targets()
    for doc_id, (path, marker) in WRONG_ENDPOINT.items():
        t = targets[str(doc_id)]
        rec = parse_document(RAW / f"{doc_id}.html", source_url=t["url"])
        check(f"{doc_id} url is the list's", rec["url"] == "https://www.rbi.org.in" + path,
              rec["url"])
        check(f"{doc_id} confirmed by its own page", rec["url_verified"] is True)
        check(f"{doc_id} page is the intended circular", marker in rec["text"],
              rec["text"][:120])

    # a record built WITHOUT evidence must not invent a URL
    tmp = '<html><body><div id="NotificationUser"><p>text</p></div></body></html>'
    check("no evidence -> no endpoint", page_endpoint(tmp, 455) is None)
    check("page evidence is the form action",
          page_endpoint('<form method="post" action="./bs_viewcontent.aspx?Id=455">', 455)
          == ("bs_viewcontent.aspx", 455))
    # the list URL wins nothing if the page says it is a different document
    rec = parse_document(RAW / "455.html",
                         source_url="https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=455&Mode=0")
    check("a list URL contradicted by the page is not verified",
          rec["url_verified"] is False)

    # every other target: list URL and cached page must name the same endpoint
    bad, n = [], 0
    live = pd.read_csv("data/lists/live_targets.csv")
    rows = [(RAW, i, t["url"]) for i, t in targets.items()]
    rows += [(LIVE, str(r.doc_id), r.url) for r in live.itertuples()]
    for base, i, url in rows:
        ep = page_endpoint((base / f"{i}.html").read_text(encoding="utf-8"), int(i))
        n += 1
        if ep is None or ep[0].lower() not in url.lower() or ep[1] != int(i):
            bad.append((i, ep, url))
    check(f"all {n} cached pages were served by the endpoint their URL names",
          not bad, str(bad[:5]))

    print("\nPASS" if not failures else "\nFAIL")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
