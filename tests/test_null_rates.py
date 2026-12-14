"""Guard against silent parser failures. This should have existed from day one.

Two silent failures reached production before this test existed, both the same
shape -- a field quietly returning null for a whole class of documents because
a format changed, with nothing raising and nothing logged:

  C11  dept_ref null for 12 of 13 live Directions (reference format changed
       from 21.07.001 to 07-01-001, and "No." became optional). The same fix
       recovered 23 documents in the 281 that had been failing since the parser
       was written.
  C6   four documents fetched from the wrong endpoint. Every field looked
       healthy; only a cross-field check caught it.

Two assertions:

  1. **Ceiling** -- no core field may exceed its baseline null rate plus
     tolerance. Baselines are the measured rates, not aspirations.
  2. **No new era clustering** -- a field whose nulls concentrate in one era is
     a parser that only understands some eras. One field legitimately does this
     and is listed with its reason; any *other* field doing it fails.

    ./venv/Scripts/python.exe -m tests.test_null_rates
"""
import sys

sys.path.insert(0, ".")
from src.parse.null_audit import main as audit          # noqa: E402

# Measured 2026-09-12 over 288 non-shell documents (275 withdrawn + 13 live).
# Tolerance is deliberately tight: these are ceilings to notice a regression,
# not budgets to spend.
BASELINE = {
    "rbi_ref": 0.22,             # measured 17.4% -- see KNOWN_ERA_CLUSTERED
    "dept_ref": 0.12,            # measured 6.6%
    "issue_date": 0.08,          # measured 3.5%, 10 pages carry no date at all
    "text_as_of": 0.08,          # follows issue_date for immutable documents
}
DEFAULT_CEILING = 0.02           # every other core field measured 0.0%

# Fields whose nulls legitimately cluster by era, with the reason. Anything
# not on this list that clusters is a suspected format change and fails.
KNOWN_ERA_CLUSTERED = {
    "rbi_ref": ("the RBI/YYYY-YY/N numbering scheme did not exist before ~2004; "
                "100% null in 1998-2003, 35% in 2004-2007, 0% from 2016. "
                "Real absence, not a parsing failure."),
}
CLUSTER_SPREAD = 0.30            # worst-era rate minus best-era rate


def main():
    a = audit()
    core = a[~a.expected_sparse]
    failures = []

    print()
    print("=" * 68)
    print("=== ASSERTION 1: null rate within baseline ===")
    for _, r in core.sort_values("null_rate", ascending=False).iterrows():
        cap = BASELINE.get(r.field, DEFAULT_CEILING)
        ok = r.null_rate <= cap
        if not ok:
            failures.append(
                f"{r.field}: null rate {r.null_rate:.1%} exceeds ceiling {cap:.0%} "
                f"(worst era {r.worst_era} at {r.worst_era_rate:.0%})")
        if r.null_rate > 0 or not ok:
            print(f"  {'ok  ' if ok else 'FAIL'} {r.field:<24} "
                  f"{r.null_rate:6.1%}  ceiling {cap:.0%}")
    print(f"  ({int((core.null_rate == 0).sum())} fields at 0% null, not listed)")

    print()
    print("=== ASSERTION 2: no NEW era clustering ===")
    clustered = core[(core.nulls > 0) &
                     ((core.worst_era_rate - core.best_era_rate) >= CLUSTER_SPREAD)]
    for _, r in clustered.iterrows():
        spread = r.worst_era_rate - r.best_era_rate
        if r.field in KNOWN_ERA_CLUSTERED:
            print(f"  ok   {r.field}: spread {spread:.0%} — known and explained")
            print(f"       {KNOWN_ERA_CLUSTERED[r.field]}")
        else:
            failures.append(
                f"{r.field}: nulls cluster by era (spread {spread:.0%}, "
                f"{r.worst_era_rate:.0%} in {r.worst_era} vs {r.best_era_rate:.0%}). "
                f"This is the signature of an unnoticed format change — "
                f"investigate before adding it to KNOWN_ERA_CLUSTERED.")
            print(f"  FAIL {r.field}: spread {spread:.0%} — NOT explained")
    if len(clustered) == 0:
        print("  none")

    print()
    for f in failures:
        print("  FAIL:", f)
    print("PASS" if not failures else "FAIL")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
