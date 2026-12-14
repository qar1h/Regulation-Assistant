"""Compare withdrawal_list_date against issue_date.

The two are different things and neither overwrites the other:

    withdrawal_list_date  -- from pilot_targets.csv (built from RBI's official
                             withdrawal lists)
    issue_date            -- from the page header, authoritative

Hypothesis under test: mismatches should concentrate on mutable documents,
where the list carries a later revision date while the page carries the
original issue date. A mismatch on an IMMUTABLE circular has no such
explanation and is a real bug.

    python -m src.parse.check_dates
"""
import json
import pathlib

import pandas as pd

DOCS = pathlib.Path("data/parsed/documents.jsonl")
OUT = pathlib.Path("data/notes/date_check.csv")


def load():
    return pd.DataFrame([json.loads(l) for l in DOCS.open(encoding="utf-8")])


def main():
    d = load()
    d = d[~d.is_pdf_shell]
    cmp = d[d.issue_date.notna() & d.withdrawal_list_date.notna()].copy()
    cmp["match"] = cmp.issue_date == cmp.withdrawal_list_date
    cmp["list_after_issue"] = cmp.withdrawal_list_date > cmp.issue_date
    cmp["delta_days"] = (pd.to_datetime(cmp.withdrawal_list_date)
                         - pd.to_datetime(cmp.issue_date)).dt.days

    print(f"comparable (non-shell, both dates present): {len(cmp)}")
    print(f"  match:    {int(cmp.match.sum())}")
    print(f"  MISMATCH: {int((~cmp.match).sum())}")
    print()

    mm = cmp[~cmp.match]
    print("=== mismatches by mutability ===")
    print(pd.crosstab(mm.mutable, mm.list_after_issue,
                      rownames=["mutable"], colnames=["list date is later"]).to_string())
    print()
    rate_m = (~cmp[cmp.mutable].match).mean() if cmp.mutable.any() else 0
    rate_i = (~cmp[~cmp.mutable].match).mean() if (~cmp.mutable).any() else 0
    print(f"mismatch rate, mutable   : {rate_m:.1%}  ({int((~cmp[cmp.mutable].match).sum())}/{int(cmp.mutable.sum())})")
    print(f"mismatch rate, immutable : {rate_i:.1%}  ({int((~cmp[~cmp.mutable].match).sum())}/{int((~cmp.mutable).sum())})")
    print()

    bugs = mm[~mm.mutable].sort_values("delta_days", key=abs, ascending=False)
    print(f"=== MISMATCHES ON IMMUTABLE CIRCULARS -- {len(bugs)} real bugs ===")
    if len(bugs):
        print(bugs[["id", "issue_date", "withdrawal_list_date", "delta_days",
                    "issue_date_source", "era"]].to_string(index=False))
    cmp.to_csv(OUT, index=False)
    print(f"\nwrote {OUT}")
    return cmp


if __name__ == "__main__":
    main()
