"""Regression tests for the cross-reference date bug (corrections.md C4).

This bug produced confident, well-formed, WRONG dates -- the exact failure the
project exists to prevent. It cannot be allowed to reappear silently.

The correct answer for docs 7 and 229 is **None**. Neither page carries an
issue date of its own; the only dates in their opening paragraphs belong to the
circulars they amend. A null is right; a plausible wrong date is not.

    ./venv/Scripts/python.exe -m tests.test_date_guard
"""
import pathlib
import sys

from bs4 import BeautifulSoup

sys.path.insert(0, ".")
from src.parse.extract_html import extract_issue_date          # noqa: E402
from src.parse.normalize import normalize_text                 # noqa: E402

RAW = pathlib.Path("data/raw/circulars")

# doc_id -> (expected_date, the wrong date it used to return, why)
CASES = {
    7: (None, "1997-04-30",
        "opening sentence cites Notification No.DFC.117/DG(SPT)/98 dated "
        "January 2,1998 -- the circular being AMENDED, not this one"),
    229: (None, "1998-01-31",
          "'Please refer to the Notification No.DFC.119/DG (SPT)-98 dated "
          "January 31, 1998' -- a cross-reference, not this circular's date"),
    # positive controls: these must keep working
    45: ("1999-05-25", None, "date is its own standalone paragraph"),
    5322: ("2009-10-22", None, "header reads 'October 22 , 2009' (space before comma)"),
    12225: ("2022-02-10", None, "header reads 'Febraury 10, 2022' (RBI's typo)"),
    632: ("2002-04-22", None, "uppercase 'NOTIFICATION No. ... dated ...' letterhead"),
    12848: ("2025-05-08", None, "modern right-aligned date"),
}


def paras_and_body(doc_id):
    soup = BeautifulSoup((RAW / f"{doc_id}.html").read_text(encoding="utf-8"), "lxml")
    c = soup.find("table", class_="td") or soup.find("div", id="NotificationUser")
    return c.find_all("p"), normalize_text(c.get_text(" ", strip=True))


def main():
    failures = []
    for doc_id, (expected, old_wrong, why) in CASES.items():
        ps, body = paras_and_body(doc_id)
        got, src = extract_issue_date(ps, body)
        ok = got == expected
        status = "ok  " if ok else "FAIL"
        print(f"  {status} {doc_id:>6}: got={got!s:<12} expected={expected!s:<12} via {src}")
        if not ok:
            failures.append((doc_id, expected, got, why))
        if old_wrong and got == old_wrong:
            failures.append((doc_id, expected, got, f"REGRESSED to the old wrong date: {why}"))

    print()
    if failures:
        for doc_id, exp, got, why in failures:
            print(f"  FAIL {doc_id}: expected {exp}, got {got}")
            print(f"       {why}")
    print("PASS" if not failures else "FAIL")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
