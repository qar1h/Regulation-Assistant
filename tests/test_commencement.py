"""Effective date, issue date, and "we do not know" are three different things.

The parser used to take the first "with effect from <date>" ANYWHERE in a
document as that document's commencement (corrections.md C16). Doc 9913 was
given 2007-09-01 from a sentence about corporate-bond reporting; doc 5804, a
2010 consolidation, was given 1998-01-31 from the 1998 Directions it reprints.

Run over the cached pages, so a parser regression fails here.

    ./venv/Scripts/python.exe -m tests.test_commencement
"""
import pathlib
import sys

sys.path.insert(0, ".")
from src.graph.build_relationships import effective_fields          # noqa: E402
from src.parse.build_commencement import commencement_for           # noqa: E402
from src.parse.commencement import parse_commencement               # noqa: E402
from src.parse.extract_html import parse_document                   # noqa: E402

RAW = pathlib.Path("data/raw/circulars")

# doc -> (issue_date, effective_from, status, the page's own words)
REAL = {
    12848: ("2025-05-08", "2025-05-08", "stated", "come into force immediately except for para 6"),
    12787: ("2025-02-25", "2025-04-01", "stated", "above instructions shall come into effect from April 01, 2025"),
    12396: ("2022-10-10", "2023-03-31", "stated", "above instructions shall be effective from March 31, 2023"),
    12208: ("2021-12-14", "2022-10-01", "stated", "PCA Framework ... comes into effect from October 1, 2022"),
    12179: ("2021-10-22", "2022-10-01", "stated", "These guidelines shall be effective from October 01, 2022"),
    12256: ("2022-03-14", "2022-04-01", "stated", "These directions shall be effective from April 01, 2022"),
    632: ("2002-04-22", "2002-03-31", "stated", "stand amended with effect from March 31, 2002"),
    8368: ("2013-09-03", "2013-09-03", "stated", "shall stand amended, with immediate effect"),
    419: ("2001-06-27", "2001-06-27", "stated", "stand amended, with immediate effect"),
    # the dated sentence in these is about one provision, not the instrument
    706: ("2002-06-06", "2002-06-06", "assumed_issue_date", "'with effect from March 31, 2003, NPA means'"),
    1280: ("2003-07-31", "2003-07-31", "assumed_issue_date",
           "March 3, 2003 is from ANOTHER circular enclosed for reference"),
    12719: ("2024-08-12", "2025-01-01", "stated",
            "The revised regulations shall be applicable with effect from January 01, 2025"),
    12721: ("2024-08-16", "2024-08-16", "stated", "except item I(f)(ii) ... effect immediately"),
    12720: ("2024-08-12", "2024-08-12", "stated", "applicable from the date of issue of this circular"),
    12786: ("2025-02-25", "2025-02-25", "stated", "applicable from the date of issue of this circular"),
    12514: ("2023-06-08", "2023-06-08", "stated", "The guidelines shall come into effect from the date of this Circular"),
    # C31: who it applies to sits between "applicable to" and "from"; the
    # 30 November 2022 deadline for existing loans is not a start date
    12382: ("2022-09-02", "2022-09-02", "stated",
            "applicable to the existing customers ... and new customers ... from the date of this circular"),
    3206: ("2006-12-12", "2007-04-01", "stated", "comply with all elements of the revised framework with effect from April 1, 2007"),
    4642: ("2008-11-15", "2008-11-15", "stated", "it has now been decided ... with immediate effect"),
    # genuinely more than one date: reported, never collapsed
    630: ("2002-04-22", "2002-04-22", "multiple", "March 31, 2002 for one change, 2003 for another"),
    1699: ("2004-06-15", "2004-06-15", "multiple", "one change immediate, one from April 1, 2005"),
    225: ("2000-01-13", "2000-01-13", "unparsed_clause",
          "effective retrospectively from the first day of the quarter"),
    # consolidations: the commencement they print belongs to what they reprint
    5804: ("2010-07-01", "2010-07-01", "restated", "They shall come into force with effect from January 31, 1998"),
    9913: ("2015-07-01", "2015-07-01", "assumed_issue_date", "2007-09-01 is bond reporting, not commencement"),
    7392: ("2012-07-02", "2012-07-02", "restated", "These Directions shall come into force ... December 2, 2011"),
    12669: ("2024-04-24", "2024-04-24", "publication_date_unknown",
            "on the day they are placed on the website"),
    231: (None, None, "issue_date_unknown", "with immediate effect, but the page has no date"),
}


def P(*texts):
    return [{"text": t, "cls": None} for t in texts]


def main():
    failures = []

    def check(label, got, want):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got}, want {want}"))
        if not ok:
            failures.append(label)

    print("=== synthetic clauses ===")
    c = parse_commencement(P("Reporting on FIMMDA is required with effect from September 1, 2007."),
                           "2015-07-01")
    check("an incidental date does not commence the instrument",
          (c["default_effective_from"], c["effective_date_status"]),
          ("2015-07-01", "assumed_issue_date"))
    check("...but is kept as evidence", [m["date"] for m in c["dated_mentions"]], ["2007-09-01"])
    c = parse_commencement(P("These Directions shall come into force with effect from June 30,2013."),
                           "2013-09-03")
    check("instrument-level date is used", (c["default_effective_from"], c["effective_date_status"]),
          ("2013-06-30", "stated"))
    c = parse_commencement(P("These Directions shall come into force with effect from January 31, 1998."),
                           "2010-07-01", restates=True)
    check("a reprinted commencement is recorded, not adopted",
          (c["default_effective_from"], c["effective_date_status"], c.get("restated_effective_from")),
          ("2010-07-01", "restated", "1998-01-31"))
    c = parse_commencement(P("These instructions are effective from March 31, 2002.",
                             "These instructions shall be effective from March 31, 2003."),
                           "2002-04-22")
    check("two different instrument dates are not collapsed into one",
          (c["effective_date_status"], c.get("stated_dates")),
          ("multiple", ["2002-03-31", "2003-03-31"]))

    print("\n=== cached pages ===")
    for doc_id, (issue, eff, status, words) in REAL.items():
        rec = parse_document(RAW / f"{doc_id}.html")
        c = commencement_for(rec)
        check(f"{doc_id} {words[:60]}",
              (rec["issue_date"], c["default_effective_from"], c["effective_date_status"]),
              (issue, eff, status))
        if doc_id == 12848:
            check("12848 keeps its two provision-level dates", c["overrides"],
                  [{"para": 6, "effective_from": "2025-11-01"},
                   {"para": 17, "effective_from": "2025-06-15"}])

    print("\n=== scoped exceptions are flagged, and only those ===")
    for doc_id, want, why in ((12179, True, "para 3.1(d) has its own date, April 01, 2022"),
                              (12721, True, "except item I(f)(ii)"),
                              (12567, True, "other than paragraph 2C(a)"),
                              (3956, False, "'paragraph 3' is what is amended, not a scope"),
                              (12787, False, "one date for everything")):
        c = commencement_for(parse_document(RAW / f"{doc_id}.html"))
        check(f"{doc_id} {why}", bool(c.get("commencement_complex")), want)

    print("\n=== relationships carry both dates and how the second is known ===")
    rec = parse_document(RAW / "632.html")
    f = effective_fields(rec, commencement_for(rec))
    check("632", (f["superseding_issue_date"], f["effective_from"], f["effective_from_status"],
                  f["effective_date_established"]),
          ("2002-04-22", "2002-03-31", "stated", True))
    rec = parse_document(RAW / "9913.html")
    f = effective_fields(rec, commencement_for(rec))
    check("9913 is marked as not established",
          (f["effective_from"], f["effective_date_established"]), ("2015-07-01", False))

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
