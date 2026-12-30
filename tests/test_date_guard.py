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
from src.parse.extract_html import (extract_issue_date, extract_refs,  # noqa: E402
                                    parse_date, parse_document)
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
    419: ("2001-06-27", "2000-10-10",
          "paragraph 7 quotes 'vide Circular No. IECD. 3 / 08.15.01 / 2000-2001 "
          "dated October 10, 2000' -- a circular being CITED. This document's own "
          "letterhead reads 'NOTIFICATION NO. DNBS. 148 ... DATED JUNE 27, 2001'. "
          "Broke when C11 widened DEPT_REF (corrections.md C13)"),
    # positive controls: these must keep working
    45: ("1999-05-25", None, "date is its own standalone paragraph"),
    5322: ("2009-10-22", None, "header reads 'October 22 , 2009' (space before comma)"),
    12225: ("2022-02-10", None, "header reads 'Febraury 10, 2022' (RBI's typo)"),
    632: ("2002-04-22", None, "uppercase 'NOTIFICATION No. ... dated ...' letterhead"),
    12848: ("2025-05-08", None, "modern right-aligned date"),
}


# The page states its own date, but outside any <p>, so the paragraph rules
# never saw it (corrections.md C13). Checked through the full parser.
HEADER_OUTSIDE_P = {1281: "2003-07-31", 3543: "2007-05-21",
                    4845: "2009-02-18", 4860: "2009-03-02"}
# No issue date of their own anywhere on the page. Must stay null.
STAYS_NULL = [7, 8, 228, 229, 231, 1330]

# Synthetic pages: these test the RULE, not one cached file.
CITED = ("vide Circular No. IECD. 3 / 08.15.01 / 2000-2001 dated October 10, 2000")
SYNTHETIC = [
    ("cited circular mid-sentence, page has no date of its own -> null",
     f"<p>The Bank hereby amends the Directions.</p><p>issued by the Bank {CITED}.</p>",
     None),
    ("own letterhead beats a cited circular that appears BEFORE it",
     f"<p>As advised {CITED}.</p>"
     "<p>NOTIFICATION No. DNBS. 148 / CGM (RS) - 2001 dated June 27, 2001</p>",
     "2001-06-27"),
    ("date on the document's own reference line is still accepted",
     "<p>DBOD.No.BP.BC. 12/21.04.048/2005-06 October 4, 2005</p><p>Dear Sir,</p>",
     "2005-10-04"),
]

# dateutil reads "30,2013" as the decimal 30.2013 and fills in THIS year.
PARSE = {"June 30,2013": "2013-06-30", "May 25,2015": "2015-05-25",
         "January 2,1998": "1998-01-02", "October 22 , 2009": "2009-10-22",
         "July 1, 2010": "2010-07-01", "Febraury 10, 2022": "2022-02-10"}


def paras_and_body(doc_id):
    soup = BeautifulSoup((RAW / f"{doc_id}.html").read_text(encoding="utf-8"), "lxml")
    c = soup.find("table", class_="td") or soup.find("div", id="NotificationUser")
    return c.find_all("p"), normalize_text(c.get_text(" ", strip=True))


def main():
    failures = []
    for doc_id, (expected, old_wrong, why) in CASES.items():
        ps, body = paras_and_body(doc_id)
        got, src = extract_issue_date(ps, body, own_refs=extract_refs(ps, body))
        ok = got == expected
        status = "ok  " if ok else "FAIL"
        print(f"  {status} {doc_id:>6}: got={got!s:<12} expected={expected!s:<12} via {src}")
        if not ok:
            failures.append((doc_id, expected, got, why))
        if old_wrong and got == old_wrong:
            failures.append((doc_id, expected, got, f"REGRESSED to the old wrong date: {why}"))

    def check(label, got, expected, why):
        ok = got == expected
        print(f"  {'ok  ' if ok else 'FAIL'} {label}: got={got} expected={expected}")
        if not ok:
            failures.append((label, expected, got, why))

    print("\n  -- synthetic pages --")
    for label, html, expected in SYNTHETIC:
        soup = BeautifulSoup(f'<div id="NotificationUser">{html}</div>', "lxml")
        ps = soup.find_all("p")
        body = normalize_text(soup.get_text(" ", strip=True))
        got, _ = extract_issue_date(ps, body, own_refs=extract_refs(ps, body))
        check(label, got, expected, "a cited circular's date is not this document's")

    print("\n  -- full parser: date printed outside <p>, and pages with none --")
    for doc_id, expected in {**HEADER_OUTSIDE_P, **dict.fromkeys(STAYS_NULL)}.items():
        check(doc_id, parse_document(RAW / f"{doc_id}.html")["issue_date"], expected,
              "header date" if expected else "page carries no date of its own")

    print("\n  -- date strings --")
    for raw, expected in PARSE.items():
        check(repr(raw), parse_date(raw), expected, "year must come from the text")
    check("8985 update_history", parse_document(RAW / "8985.html")["update_history"],
          ["2015-05-25"], "page reads '(as amended up to May 25,2015)'")

    print()
    if failures:
        for doc_id, exp, got, why in failures:
            print(f"  FAIL {doc_id}: expected {exp}, got {got}")
            print(f"       {why}")
    print("PASS" if not failures else "FAIL")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
