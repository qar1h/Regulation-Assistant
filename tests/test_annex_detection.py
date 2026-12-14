"""Regression tests for annex detection (corrections.md C5).

Doc 9913's **Table of Contents** was being read as a repeal annex, producing 64
false edges from one document. Tables of contents also carry Id= hyperlinks, so
link presence alone proves nothing. This class will recur as the corpus widens
-- every Master Circular has a contents table.

    ./venv/Scripts/python.exe -m tests.test_annex_detection
"""
import pathlib
import sys

from bs4 import BeautifulSoup

sys.path.insert(0, ".")
from src.graph.extract_relations import from_annex_links   # noqa: E402

RAW = pathlib.Path("data/raw/circulars")

TOC_HTML = """
<div id="NotificationUser"><table class="td">
  <p class="head">Table of Contents</p>
  <table class="tablebg">
    <tr><td>Para No</td><td>Particulars</td></tr>
    <tr><td>1.</td><td><a href="/Scripts/NotificationUser.aspx?Id=9999&Mode=0">
        Nomination rules for NBFC Deposits</a></td></tr>
    <tr><td>2.</td><td><a href="/Scripts/NotificationUser.aspx?Id=8888&Mode=0">
        Something else entirely</a></td></tr>
  </table>
</table></div>
"""

ANNEX_HTML = """
<div id="NotificationUser"><table class="td">
  <p class="head">Annex III: List of circulars to be repealed</p>
  <table class="tablebg">
    <tr><td>S.No.</td><td>Circular No.</td><td>Date</td></tr>
    <tr><td>1.</td><td><a href="/Scripts/NotificationUser.aspx?Id=7777&Mode=0">
        DNBS.CC.PD.No.250/03.10.01/2011-12</a></td><td>02.12.2011</td></tr>
  </table>
</table></div>
"""


def main():
    failures = []

    # 1. a Table of Contents must yield NOTHING, despite carrying Id= links
    toc = from_annex_links(1, BeautifulSoup(TOC_HTML, "lxml"))
    if toc:
        failures.append(f"Table of Contents produced {len(toc)} edges, expected 0")
    print(f"  {'ok  ' if not toc else 'FAIL'} synthetic Table of Contents -> {len(toc)} edges (expect 0)")

    # 2. a genuine repeal annex must still be picked up
    annex = from_annex_links(2, BeautifulSoup(ANNEX_HTML, "lxml"))
    if len(annex) != 1 or annex[0]["superseded_id"] != 7777:
        failures.append(f"genuine annex produced {annex}, expected one edge to 7777")
    print(f"  {'ok  ' if len(annex) == 1 else 'FAIL'} synthetic repeal annex -> {len(annex)} edges (expect 1)")

    # 3. the real worked example must be exact
    soup = BeautifulSoup((RAW / "12848.html").read_text(encoding="utf-8"), "lxml")
    got = sorted(e["superseded_id"] for e in from_annex_links(12848, soup))
    expected = [11920, 12382, 12514]
    if got != expected:
        failures.append(f"12848 annex: got {got}, expected {expected}")
    print(f"  {'ok  ' if got == expected else 'FAIL'} 12848 Annex III -> {got} (expect {expected})")

    # 4. 9913's edges must all come from its 'List of Circulars' annex, and the
    #    contents table must contribute none. Its contents entries are headed
    #    'Para No | Particulars'; the annex is headed 'Sr. No. | Circular No.'
    soup = BeautifulSoup((RAW / "9913.html").read_text(encoding="utf-8"), "lxml")
    edges = from_annex_links(9913, soup)
    n = len(edges)
    ok = n <= 62          # the genuine annex; the ToC added ~4 more on top
    if not ok:
        failures.append(f"9913 produced {n} edges -- Table of Contents leaking again")
    print(f"  {'ok  ' if ok else 'FAIL'} 9913 -> {n} edges (genuine annex only, was 64 with ToC leak)")

    print()
    for f in failures:
        print("  FAIL:", f)
    print("PASS" if not failures else "FAIL")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
