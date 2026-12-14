"""The parser must pass on all 40 pilot documents before touching the 281.

    ./venv/Scripts/python.exe -m tests.test_pilot_40
"""
import json
import pathlib

import pandas as pd

DOCS = pathlib.Path("data/parsed/documents.jsonl")
PILOT = pathlib.Path("data/lists/pilot_40.csv")
COM = pathlib.Path("data/parsed/commencement.jsonl")


def main():
    docs = {d["id"]: d for d in (json.loads(l) for l in DOCS.open(encoding="utf-8"))}
    com = {c["doc_id"]: c for c in (json.loads(l) for l in COM.open(encoding="utf-8"))}
    pilot = pd.read_csv(PILOT)

    failures, warnings = [], []
    for _, row in pilot.iterrows():
        i = int(row.doc_id)
        d = docs.get(i)
        if d is None:
            failures.append((i, "no document record"))
            continue

        if row.role == "pdf_shell_must_reject":
            if not d["is_pdf_shell"]:
                failures.append((i, "PDF shell NOT rejected"))
            continue

        # every non-shell doc must yield usable text and a tier
        if d["char_count"] < 200:
            failures.append((i, f"body too short: {d['char_count']} chars"))
        if d["tier"] not in ("A", "B"):
            failures.append((i, f"bad tier {d['tier']!r}"))
        if d["title"] in (None, ""):
            failures.append((i, "no title"))

        # mutable docs must carry a text_as_of that is not the issue date
        if d["mutable"] and d["text_as_of"] is None:
            failures.append((i, "mutable but text_as_of is null"))
        if not d["mutable"] and d["issue_date"] and d["text_as_of"] != d["issue_date"]:
            failures.append((i, "immutable but text_as_of != issue_date"))

        # commencement must never be null-by-omission
        c = com.get(i)
        if c is None:
            failures.append((i, "no commencement record"))
        elif c["default"] == "issue_date" and c["default_effective_from"] is None:
            # only acceptable when the page genuinely has no date
            if d["issue_date"] is not None:
                failures.append((i, "commencement default null despite issue_date"))
            else:
                warnings.append((i, "no issue_date on page, so no effective date"))

        if d["issue_date"] is None:
            warnings.append((i, "no issue_date found on page"))

    print(f"pilot documents: {len(pilot)}")
    print(f"FAILURES: {len(failures)}")
    for i, why in failures:
        print(f"   FAIL {i}: {why}")
    print(f"warnings (expected/known): {len(warnings)}")
    for i, why in warnings:
        print(f"   warn {i}: {why}")
    print()
    print("PASS" if not failures else "FAIL")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
