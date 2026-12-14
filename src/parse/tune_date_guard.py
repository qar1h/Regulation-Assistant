"""Tune N for the cross-reference date guard, and measure its blast radius.

Question: beyond docs 7 and 229 (the two that motivated it), how many other
documents were being assigned a date that belongs to a different circular?

Method. For each N, re-extract every document's issue date with the guard on
and with it off, and compare. A date the guard removes is scored against the
withdrawal-list date, which is an independent signal:

    rescued   guard removed a date that DISAGREED with the list  -> good
    harmed    guard removed a date that AGREED with the list     -> bad
    neutral   no list date to compare against

    python -m src.parse.tune_date_guard
"""
import json
import pathlib

import pandas as pd
from bs4 import BeautifulSoup

from .extract_html import extract_issue_date
from .normalize import normalize_text

RAW = pathlib.Path("data/raw/circulars")
DOCS = pathlib.Path("data/parsed/documents.jsonl")


def load():
    out = []
    for rec in (json.loads(l) for l in DOCS.open(encoding="utf-8")):
        if rec["is_pdf_shell"]:
            continue
        soup = BeautifulSoup((RAW / f"{rec['id']}.html").read_text(encoding="utf-8"), "lxml")
        c = soup.find("table", class_="td") or soup.find("div", id="NotificationUser")
        if c is None:
            continue
        out.append((rec, c.find_all("p"),
                    normalize_text(c.get_text(" ", strip=True))))
    return out


def main():
    docs = load()
    print(f"documents: {len(docs)}\n")
    rows = []
    for n in [0, 4, 8, 12, 20, 30, 50]:
        rescued = harmed = neutral = changed = 0
        details = []
        for rec, ps, body in docs:
            own = (rec["rbi_ref"], rec["dept_ref"])
            off, _ = extract_issue_date(ps, body, own_refs=own, guard=False)
            on, src = extract_issue_date(ps, body, own_refs=own, guard=True,
                                         n_tokens=n)
            if off == on:
                continue
            changed += 1
            wl = rec["withdrawal_list_date"]
            if not wl:
                neutral += 1
            elif off == wl:
                harmed += 1
                details.append(("harmed", rec["id"], off, on, wl))
            else:
                rescued += 1
                details.append(("rescued", rec["id"], off, on, wl))
        rows.append({"N": n, "changed": changed, "rescued": rescued,
                     "harmed": harmed, "neutral": neutral})
        if n == 12:
            kept = details
    d = pd.DataFrame(rows)
    print("=== guard effect by N (tokens between date and a foreign reference) ===")
    print(d.to_string(index=False))
    print()
    print("=== documents changed at N=12 ===")
    if kept:
        for kind, i, off, on, wl in kept:
            print(f"  {kind:<8} {i:>6}: guard-off={off}  guard-on={on}  list={wl}")
    else:
        print("  none beyond those already fixed by the anchored letterhead rule")
    print()
    print("NOTE: docs 7 and 229 do not appear here. The anchored-paragraph fix")
    print("(corrections.md C4) already removed their wrong dates, so the general")
    print("guard has nothing left to remove on them. It is a second line of")
    print("defence for the same failure class, not a duplicate of the first.")


if __name__ == "__main__":
    main()
