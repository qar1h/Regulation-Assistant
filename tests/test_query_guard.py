"""Comparison periods that cannot be read whole (C109). No model, no network, no evaluation question.

    python -m tests.test_query_guard
"""
import json
import pathlib
from datetime import date

from src.retrieve import contracts as C
from src.retrieve import query_guard as QG
from src.retrieve import query_parser as qp

REF = date(2026, 9, 12)
FRAMES = ("Compare the limit in {a} with {b}.", "How did the limit differ between {a} and {b}?", "What changed in the limit between {a} and {b}?",
          "How has the limit changed from {a} to {b}?", "What was the limit in {a} compared with {b}?", "Compare the limit for {a} versus {b}.")
WHOLE = (("April 2021", "June 2023"), ("1 April 2021", "30 June 2023"), ("2021", "2023"), ("FY 2020-21", "FY 2022-23"), ("March 31, 2020", "May 2021"),
         ("15 May 2019", "12 March 2022"), ("2019", "March 2021"))
RANGES = ("July to September {y}", "July {y} to September {y}", "July-September {y}", "July through September {y}", "July to September of {y}",
          "1 July to 30 September {y}", "July 1 to September 30, {y}", "1 July {y} to 30 September {y}", "{y}-07 to {y}-09", "07/{y} to 09/{y}",
          "July, August and September {y}", "July/August/September {y}", "July/September {y}", "July...September {y}", "July up to and including September {y}",
          "the quarter from July to September {y}", "the three months from July {y}", "the three months ended September {y}", "the quarter ended September {y}",
          "the July-September quarter of {y}", "July {y} plus the two following months", "the summer of {y}", "March to May {y}")


def main():
    bad = 0

    def check(label, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))

    def both(q, **kw):
        kw = {"reference_date": REF, "index": None, **kw}
        return qp.parse(q, **kw), QG.parse(q, **kw)

    def refused(p):
        try:
            p.retrieval_plan()
        except C.ContractError:
            return True
        return False

    def stopped(q, **kw):
        """Stopped before retrieval, with the right reason, and no period anywhere that a later stage could take."""
        p = both(q, **kw)[1]
        codes = {a.issue for a in p.ambiguities}
        clean = p.plan.as_of is None and p.plan.as_of_window is None and p.plan.compare is None and p.plan.date_source is C.DateSource.NONE
        roles = [m for m in p.temporal if m.role in C.REQUESTED_ROLES and m.role is not C.DateRole.CURRENT]
        return p.status is C.ParseStatus.NEEDS_CLARIFICATION and refused(p) and clean and not roles and C.Issue.UNSUPPORTED_DATE_EXPRESSION in codes \
            and C.Issue.MULTIPLE_AS_OF_DATES not in codes

    # 1 two multi-month ranges; one range beside one supported period
    for r in RANGES:
        a, b = r.format(y=2021), r.format(y=2023)
        miss = [q for f in FRAMES for x, y in ((a, b), (a, "May 2023"), ("May 2019", b), (a, "2023"), (a, "1 May 2023")) for q in [f.format(a=x, b=y)] if not stopped(q)]
        check(f"stopped as either side, in every frame: {a}", miss, [])
    p = both("Compare the limit in 1 July to 30 September 2021 with May 2023.")
    check("the frozen parser took 30 September for the range", (p[0].status.value, str(p[0].plan.compare.from_date)), ("ok", "2021-09-30"))
    check("the clarification quotes the words and says what can be asked", any("1 July to 30 September 2021" in a.detail and "two months" in a.detail for a in p[1].ambiguities))

    # 2 separators that can be read in two ways
    for q in ("Compare the limit between July 2021 and September 2021 and July 2023 and September 2023.", "Compare July - September 2021 - July - September 2023 for the limit.",
              "What changed in the limit: July/September 2021 to July/September 2023?", "Compare the limit for July 2021, August 2021 and September 2021."):
        check(f"no date is taken from: {q}", (refused(both(q)[1]), both(q)[1].plan.compare, both(q)[1].plan.as_of_window), (True, None, None))

    # 3 supported comparisons come back as the same object
    changed = [(x, y) for f in FRAMES for x, y in WHOLE for a, b in [both(f.format(a=x, b=y))] if a != b]
    check("days, months, years and financial years are untouched", changed, [])
    check("... and most of them can be retrieved", sum(both(f.format(a=x, b=y))[1].status is C.ParseStatus.OK for f in FRAMES for x, y in WHOLE) >= 38)
    m = both("Compare the limit in July 2021 with the limit in September 2021.")[1]
    check("two single months stay a comparison of two months", (m.status.value, str(m.plan.compare.from_period.start), str(m.plan.compare.to_period.end)), ("ok", "2021-07-01", "2021-09-30"))
    for q in ("How do the norms for the quarter ended March 2021 compare between 2021 and 2023?", "How did the limit for returns filed by 30 June differ between 2021 and 2023?",
              "How did the minimum holding period of six months change between 2018 and 2021?", "What changed from April 2021 to June 2021?",
              "May an NBFC compare the rule of 2019 with the rule of 2021?", "How has the provisioning norm for loans overdue by three months changed between March 2015 and March 2018?",
              "Compare paragraph 5/2019 limits of 2019 with those of 2022.", "How did the rules for small banks in March differ between 2019 and 2021?",
              "Compare the limit now with the limit in May 2019.", "How has the limit changed since 2019?", "How did circular No. 7/2021 change the limit between 2020 and 2022?",
              "Compare the 15 per cent limit of 2019 with the 20 per cent limit of 2021."):
        a, b = both(q)
        check(f"untouched: {q}", a == b)

    # 4 several dates, nothing compared
    for q in ("What was the rule between July 2021 and September 2021?", "What was the limit in March 2021 under the circular dated September 2, 2019?",
              "Which circular of 29 November 2018 was extended on 29 May 2019?", "What was the limit on 1 July 2021 for the quarter ended June 30, 2021?",
              "Is a return for July, August and September due by 15 October 2021?"):
        a, b = both(q)
        check(f"not a comparison, untouched: {q}", a == b)
    for name, q in (("empty", " "), ("two intents", "Which circular replaced the 2016 Directions and what changed between 2016 and 2018?")):
        check(f"{name}: untouched", both(q)[0] == both(q)[1])

    # 5 development questions of the parser (not the evaluation set)
    rows = [json.loads(x) for x in pathlib.Path("data/eval/dev_phrasings.jsonl").open(encoding="utf-8")]
    diff = [r["id"] for r in rows for a, b in [both(r["question"], reference_date=date.fromisoformat(r["reference_date"]),
                                                    ui_date=r["ui_date"] and date.fromisoformat(r["ui_date"]), index=qp._DEFAULT)] if a != b]
    check(f"all {len(rows)} development questions are read as before", diff, [])

    # 6 with a UI date and change dates
    q = "How did the limit differ between July to September of 2021 and May 2023?"
    check("a UI date does not fill the gap", stopped(q, ui_date=date(2022, 1, 1)))
    check("no segments are left", both(q, change_dates=frozenset({date(2021, 8, 1), date(2023, 5, 5)}))[1].segmentation, ())
    check("the result survives a round trip", C.ParsedQuery.from_dict(json.loads(json.dumps(both(q)[1].to_dict()))), both(q)[1])
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
