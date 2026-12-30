"""One asked interval of which a boundary cannot be read (C114). No model, no network, no evaluation question.

The main check has an oracle: each invented wording is made from a known first and last day. Whatever the parser says, it may
search only that exact interval, or nothing.

    python -m tests.test_range_guard
"""
import itertools
import json
import pathlib
from datetime import date

from src.retrieve import contracts as C
from src.retrieve import query_guard as QG
from src.retrieve import query_parser as qp
from src.retrieve import range_guard as RG

REF = date(2026, 9, 12)
FULL = "January February March April May June July August September October November December".split()
FRAMES = ("What was the rule on provisioning {}?", "Which limit applied to NBFCs {}?", "What is the exposure limit {}?", "{}, what was the minimum holding period?",
          "What changed in the limit {}?", "Were banks exempt {} under the scheme?")
ENDS = ((date(2021, 7, 1), date(2021, 9, 30)), (date(2021, 9, 1), date(2021, 9, 30)), (date(2020, 12, 15), date(2021, 1, 15)), (date(2019, 4, 1), date(2021, 3, 31)), (date(2021, 5, 3), date(2021, 5, 28)))


def _th(n):
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def wordings(a, b):
    """{wording: may it be read?} for the days a to b. A shared part is left out only where the interval has it in common."""
    m = lambda d, s=False: FULL[d.month - 1][:3] if s else FULL[d.month - 1]
    whole = {f"{a.day} {m(a)} {a.year}": f"{b.day} {m(b)} {b.year}", f"{m(a)} {a.day}, {a.year}": f"{m(b)} {b.day}, {b.year}", a.isoformat(): b.isoformat()}
    parts = {f"{a.day:02}.{a.month:02}.{a.year}": f"{b.day:02}.{b.month:02}.{b.year}", f"mid-{m(a)} {a.year}": f"{b.day} {m(b)} {b.year}", "Diwali": f"{b.day} {m(b)} {b.year}",
             "the start of the year": f"{b.day} {m(b)} {b.year}", "the last review": f"{m(b)} {b.day}, {b.year}"}
    if a.year == b.year:
        parts |= {f"{a.day} {m(a)}": f"{b.day} {m(b)} {b.year}", f"{m(a)} {a.day}": f"{m(b)} {b.day}, {b.year}", f"{a.day} {m(a, 1)}": f"{b.day} {m(b, 1)} {b.year}",
                  f"the {_th(a.day)} of {m(a)}": f"the {_th(b.day)} of {m(b)} {b.year}", f"{a.day:02}/{a.month:02}": f"{b.day:02}/{b.month:02}/{b.year}"}
        if a.month == b.month:
            parts |= {str(a.day): f"{b.day} {m(b)} {b.year}", _th(a.day): f"{_th(b.day)} {m(b)} {b.year}", f"{m(a)} {a.day}": f"{b.day}, {b.year}", f"the {_th(a.day)}": f"the {_th(b.day)} {m(b)}, {b.year}"}
    out = {}
    for ok, xs in ((True, whole), (False, parts)):
        for x, y in xs.items():
            dash = ok or any(ch.isdigit() for ch in x)              # after a word, a dash is punctuation
            out |= {t.format(x, y): ok for t in ("from {} to {}", "between {} and {}", "from {} until {}", "from {} through {}", "during {} to {}", "from {} - {}", "for the period {} to {}", "{} – {}")[:None if dash else -1]}
    return out


def main():
    bad = 0

    def check(label, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))

    def read(q, f=RG.parse, **kw):
        return f(q, **{"reference_date": REF, "index": None, **kw})

    def dates(p):
        """What retrieval would search: None when the question is stopped."""
        try:
            plan = p.retrieval_plan()
        except C.ContractError:
            return None
        if plan.compare is not None:
            c = plan.compare
            return tuple((x.start, x.end) if x else (d, d) for x, d in ((c.from_period, c.from_date), (c.to_period, c.to_date)))
        return plan.as_of_window or (plan.as_of and (plan.as_of, plan.as_of))

    def stopped(q, **kw):
        p = read(q, **kw)
        roles = [m for m in p.temporal if m.role in C.REQUESTED_ROLES and m.role is not C.DateRole.CURRENT]
        return p.status is C.ParseStatus.NEEDS_CLARIFICATION and dates(p) is None and not roles and p.plan.as_of is p.plan.as_of_window is p.plan.compare is None \
            and C.Issue.UNSUPPORTED_DATE_EXPRESSION in {a.issue for a in p.ambiguities}

    # 1 the oracle: the exact interval, or no search
    n = passed_before = 0
    substituted, lost = [], []
    for (a, b), frame in itertools.product(ENDS, FRAMES):
        for w, supported in wordings(a, b).items():
            q = frame.format(w)
            n += 1
            days, old = dates(read(q)), dates(read(q, QG.parse))
            comparison = ((a, a), (b, b))                       # "what changed from A to B" compares the two days
            exact = days in (None, (a, b), comparison)
            if not exact:
                substituted.append((q, days))
            passed_before += old not in (None, (a, b), comparison)
            if supported and days != old:
                lost.append(q)
    check(f"{n} wordings of a known interval: none is searched with other dates", substituted[:6], [])
    check("... and every interval that was read before is still read", lost[:6], [])
    check(f"... the parser with the comparison guard alone let some through ({passed_before})", passed_before > 100)

    # 2 the forms named in the task
    for w in ("from 1 July to 30 September 2021", "from 1 to 30 September 2021", "between 1st and 30th September 2021", "September 1 to 30, 2021", "1-30 September 2021", "from July 1 to September 30, 2021",
              "from 07/2021 to 09/2021", "from July '21 to September '21", "from 1 July 2021 to date", "1 July 2021 onwards", "between 1 July 2021 and the next revision", "on 30 September 2021 and the three months before",
              "in the three months to 30 September 2021", "from the notification to 30 September 2021", "from 15 December to 15 January 2021"):
        check(f"stopped before retrieval: {w}", (stopped(f"What was the rule on provisioning {w}?"), stopped(f"What is the rule on provisioning {w}?")), (True, True))
    p = read("What was the rule from 1 July to 30 September 2021?")
    d = next(a.detail for a in p.ambiguities if a.issue is C.Issue.UNSUPPORTED_DATE_EXPRESSION)
    check("the clarification quotes the words and says how to ask", ("1 July to 30 September 2021" in d, "from 1 July 2021 to 30 September 2021" in d), (True, True))
    check("a UI date does not fill the gap", stopped("What was the rule from 1 July to 30 September 2021?", ui_date=date(2022, 1, 1)))
    check("the result survives a round trip", C.ParsedQuery.from_dict(json.loads(json.dumps(p.to_dict()))), p)

    # 3 supported questions: the same object, and the period they name
    D = date
    for w, want in (("from 1 July 2021 to 30 September 2021", (D(2021, 7, 1), D(2021, 9, 30))), ("from July to September 2021", (D(2021, 7, 1), D(2021, 9, 30))),
                    ("between July 2021 and September 2021", (D(2021, 7, 1), D(2021, 9, 30))), ("from 15 December 2020 to 15 January 2021", (D(2020, 12, 15), D(2021, 1, 15))),
                    ("from December 2020 to January 2021", (D(2020, 12, 1), D(2021, 1, 31))), ("from 2019 to 2021", (D(2019, 1, 1), D(2021, 12, 31))), ("in September 2021", (D(2021, 9, 1), D(2021, 9, 30))),
                    ("in 2021", (D(2021, 1, 1), D(2021, 12, 31))), ("in FY 2020-21", (D(2020, 4, 1), D(2021, 3, 31))), ("on 30 September 2021", (D(2021, 9, 30),) * 2), ("as on March 31, 2020", (D(2020, 3, 31),) * 2)):
        q = f"What was the rule on provisioning {w}?"
        check(f"unchanged: {w}", (read(q) == read(q, qp.parse), dates(read(q))), (True, want))

    # 4 several dates or numbers that are no interval
    for q in ("What was the limit in March 2021 under the circular dated September 2, 2019?", "Which circular of 29 November 2018 was extended on 29 May 2019?",
              "What was the limit on 1 July 2021 for the quarter ended June 30, 2021?", "Is a return for July, August and September due by 15 October 2021?", "What is the due date of the return for July to September?",
              "What was the limit in paragraphs 1 to 30 on 30 September 2021?", "What was the rule for loans overdue by 90 days on 30 September 2021?", "On 30 September 2021, what limit applied between a bank and an NBFC?",
              "What was the moratorium of three to six months on 30 September 2021?", "Which exposures of 15 to 25 per cent were allowed on 1 April 2019?", "What applied to 30 September 2021 balances?",
              "What did circular No. 7 of 2021 say on 5 May 2021?", "What is the rule today?", "Compare the limit in July 2021 with the limit in September 2021.", "How has the limit changed since 2019?"):
        check(f"untouched: {q}", read(q) == read(q, QG.parse))

    x = read("What was the rule from 1 July to 30 September 2021?")
    check("guarding twice changes nothing", RG.guard(x) == x)

    # 5 C109 is kept, and the questions used in development
    for q in ("Compare the limit in 1 July to 30 September 2021 with May 2023.", "How did the limit differ between July to September of 2021 and May 2023?"):
        check(f"stopped by the comparison guard as before: {q}", (stopped(q), read(q) == read(q, QG.parse)), (True, True))
    rows = [json.loads(x) for x in pathlib.Path("data/eval/dev_phrasings.jsonl").open(encoding="utf-8")]
    kw = lambda r: {"reference_date": date.fromisoformat(r["reference_date"]), "ui_date": r["ui_date"] and date.fromisoformat(r["ui_date"]), "index": qp._DEFAULT}
    check(f"all {len(rows)} development questions are read as before", [r["id"] for r in rows if qp.parse(r["question"], **kw(r)) != RG.parse(r["question"], **kw(r))], [])
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
