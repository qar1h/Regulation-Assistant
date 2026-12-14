"""EXPERIMENT (not the chunker): can regex recover clause boundaries in Tier B?

Tier A documents carry <p class="head"> clause headings. Tier B (no p.head)
is 47% of the corpus. If a regex boundary detector recovers a usable share of
Tier B, Tier B shrinks and the reportable limitation gets smaller.

Detector: a paragraph whose text STARTS with a clause marker --
    ^\\d+\\.            1.  2.  3.
    ^\\d+\\.\\d+         1.1  2.3
    ^\\(\\w+\\)          (a) (i) (1)
    ^[ivxl]+\\.         i. ii. iii.
    ^[a-z]\\)           a) b)

"Recovered" is deliberately strict, because a detector that fires on random
numbers is worse than none. A document counts as recovered only if:
    1. it has >= 3 boundary paragraphs, AND
    2. the top-level numbers form an ascending run of >= 3 starting at 1 or 2
       -- sequentiality is what separates real clause numbering from stray
       matches like "2. It has been decided..." mid-prose, AND
    3. boundaries cover >= 25% of the body, so we are not calling a document
       structured on the strength of three markers in a 40-page text.

Reported at several strictness levels so the number is interpretable rather
than a single figure that hides its own definition.

    python -m src.parse.experiment_tierb
"""
import json
import pathlib
import re

import pandas as pd
from bs4 import BeautifulSoup

from .normalize import normalize_text

DOCS = pathlib.Path("data/parsed/documents.jsonl")
RAW = pathlib.Path("data/raw/circulars")
OUT = pathlib.Path("data/notes/tierb_experiment.csv")

NUM_DOT = re.compile(r"^(\d{1,2})\.(?!\d)\s*")            # 1.  12.
NUM_SUB = re.compile(r"^(\d{1,2})\.(\d{1,2})[.\s]")       # 1.1  2.3
PAREN = re.compile(r"^\(\s*([0-9a-zA-Z]{1,4})\s*\)\s*")   # (a) (i) (1)
ROMAN = re.compile(r"^((?:x{0,3})(?:ix|iv|v?i{0,3}))[.)]\s+", re.I)
ALPHA = re.compile(r"^([a-z])\)\s+")


def boundaries(paras):
    """Return (index, kind, number) for each paragraph that opens a clause."""
    out = []
    for i, t in enumerate(paras):
        if not t:
            continue
        if NUM_SUB.match(t):
            out.append((i, "num_sub", NUM_SUB.match(t).group(1)))
        elif NUM_DOT.match(t):
            out.append((i, "num_dot", NUM_DOT.match(t).group(1)))
        elif PAREN.match(t):
            out.append((i, "paren", PAREN.match(t).group(1)))
        elif ROMAN.match(t) and len(t) > 6:
            out.append((i, "roman", ROMAN.match(t).group(1)))
        elif ALPHA.match(t):
            out.append((i, "alpha", ALPHA.match(t).group(1)))
    return out


def longest_ascending_run(nums):
    """Longest run of consecutive integers (1,2,3...) in order of appearance."""
    ints = [int(n) for n in nums if str(n).isdigit()]
    best = cur = 0
    prev = None
    for n in ints:
        if prev is not None and n == prev + 1:
            cur += 1
        else:
            cur = 1
        best = max(best, cur)
        prev = n
    return best


def main():
    docs = [json.loads(l) for l in DOCS.open(encoding="utf-8")]
    rows = []
    for rec in docs:
        if rec["is_pdf_shell"]:
            continue
        soup = BeautifulSoup((RAW / f"{rec['id']}.html").read_text(encoding="utf-8"), "lxml")
        c = soup.find("table", class_="td") or soup.find("div", id="NotificationUser")
        paras = [normalize_text(p.get_text(" ", strip=True)) for p in c.find_all("p")]
        paras = [p for p in paras if p]
        b = boundaries(paras)
        top = [n for i, k, n in b if k == "num_dot"]
        run = longest_ascending_run(top)
        covered = sum(len(paras[i]) for i, _, _ in b)
        total = sum(len(p) for p in paras) or 1
        rows.append({
            "id": rec["id"], "tier": rec["tier"], "era": rec["era"],
            "mutable": rec["mutable"], "n_paras": len(paras),
            "n_boundaries": len(b), "n_top_level": len(top),
            "longest_run": run,
            "coverage": covered / total,
            "kinds": ";".join(sorted({k for _, k, _ in b})),
        })
    d = pd.DataFrame(rows)
    d.to_csv(OUT, index=False)

    b = d[d.tier == "B"]
    a = d[d.tier == "A"]
    print(f"non-shell docs: {len(d)}   Tier A: {len(a)}   Tier B: {len(b)}")
    print()

    levels = [
        ("loose   (>=3 boundaries)",
         lambda x: x.n_boundaries >= 3),
        ("medium  (>=3 boundaries, ascending run >=3)",
         lambda x: (x.n_boundaries >= 3) & (x.longest_run >= 3)),
        ("STRICT  (>=3 boundaries, run >=3, coverage >=25%)",
         lambda x: (x.n_boundaries >= 3) & (x.longest_run >= 3) & (x.coverage >= 0.25)),
    ]
    print("=== Tier B recovery ===")
    for name, fn in levels:
        m = fn(b)
        print(f"  {name:<52} {m.sum():>3}/{len(b)}  = {m.mean():6.1%}")
    print()
    print("=== same detector on Tier A (sanity: should be high) ===")
    for name, fn in levels:
        m = fn(a)
        print(f"  {name:<52} {m.sum():>3}/{len(a)}  = {m.mean():6.1%}")
    print()
    strict = (b.n_boundaries >= 3) & (b.longest_run >= 3) & (b.coverage >= 0.25)
    print("=== STRICT recovery by era (Tier B only) ===")
    t = b.assign(rec=strict).groupby("era").agg(n=("id", "count"), recovered=("rec", "sum"))
    t["rate"] = (t.recovered / t.n).map("{:.1%}".format)
    print(t.to_string())
    print()
    print(f"If STRICT holds, Tier B shrinks from {len(b)} to {len(b) - int(strict.sum())} documents.")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
