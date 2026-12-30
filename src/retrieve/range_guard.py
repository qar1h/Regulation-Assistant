"""A guard for one asked interval: if a boundary of it was not read, no date is taken from the question (C114).

The frozen parser knows a day and month only with their year. In "from 1 July to 30 September 2021" the first boundary is no date
for it, so the last day became the whole question and the result was `ok`. Where neither boundary was read ("What is the rule from
07/2021 to 09/2021?") it even became the rule of today. `query_guard` (C109) looks at comparisons only.

`parse` here calls `query_guard.parse`, unchanged, and then looks at what stands beside each date that asks for a rule. The question
is stopped, with `unsupported_date_expression`, no date in the plan and none in the mentions, when

1. a piece of a date that was not read is joined to that date: "1 July to ...", "1 to 30 September 2021", "mid-July to ...";
2. two unread pieces are the ends of an interval with a year: "07/2021 to 09/2021", "July '21 to September '21", "September 1 to 30, 2021";
3. the date is the end of something that is not a date: "from Diwali to 30 September 2021", "between the notice and ...";
4. the date is the start of something open: "1 July 2021 onwards", "1 July 2021 to date", "between 1 July 2021 and the next revision";
5. a length of time runs to or from it: "the three months to 30 September 2021", "30 September 2021 and the three months before".

A guard, not a second parser: it never fills in a year and never makes a period. An interval whose two boundaries were read, a
whole month, a whole year and one day come back as the same object. Several dates that ask nothing (issue dates, returns, deadlines)
are not touched.

**Limits.** Closed lists of words. "Applied to 30 September 2021 balances" passes because no "from", "during", "period" or "between"
stands before it. A dash after a word that is no date ("Diwali – 30 September 2021") is read as punctuation, not as an interval.

    python -m tests.test_range_guard
"""
import re
from dataclasses import replace

from src.retrieve import query_guard as QG
from src.retrieve.contracts import REQUESTED_ROLES, DateRole, Issue

RANGE_GUARD_VERSION = "s3-range-guard-1"
_I = re.I
_YEAR = QG._YEAR
_TO = r"(?:to|until|till|thru|through|up\s?to|-|–|—|~|\.{2,}|…)"
_D = r"(?:3[01]|[12]\d|0?[1-9])(?:st|nd|rd|th)?"
_THE = r"(?:the\s+)?"
# "1 to 30 September 2021", "between 1 and 30 September": a bare day before a full date
_BARE_DAY = re.compile(rf"(?:\b(?:from|between|on|of|during|for|in|dated?|dates?|days?|period)\s+{_THE}|^\s*|[,(:]\s*){_D}\s*(?:and|&|or|/|,)\s*{_THE}$|(?<![\w./-]){_D}\s*{_TO}\s*{_THE}$", _I)
_STARTS_WITH_DAY = re.compile(r"\s*\d{1,2}(?:st|nd|rd|th)?\b(?!\s*[/.-]\s*\d)", _I)
_BARE_DAY_MONTH = re.compile(rf"(?<![\w./-])(?:3[01]|[12]\d|0?[1-9])[/.](?:3[01]|[12]\d|0?[1-9])\s*{_TO}\s*{_THE}$", _I)      # "01/07 - 30/09/2021"
# "September 1 to 30, 2021", "September 1-30, 2021"
_MONTH_DAYS = re.compile(rf"(?<![A-Za-z]){QG._MONTH}(?![a-z])\s*{_D}\s*(?:{_TO}|and|&)\s*{_THE}{_D}\s*(?:,|of)?\s*{_YEAR}\b")
_WITH_YEAR = re.compile(rf"{_YEAR}|['’]\d{{2}}\b")
_END_OF = re.compile(rf"\b(?:from|during|period)\b[^.?!;]{{1,80}}?\s{_TO}\s*{_THE}(?:end\s+of\s+)?$|\bbetween\b[^.?!;]{{1,80}}?\s(?:and|{_TO})\s*{_THE}(?:end\s+of\s+)?$", _I)
_BETWEEN = re.compile(rf"\bbetween\s+{_THE}$", _I)
_OPEN = re.compile(rf"^\s*,?\s*(?:(?:and\s+|or\s+)?(?:onwards?|on\s?wards?|afterwards|thereafter|after|later|earlier|before)\b|{_TO}\s*(?:date\b|now\b|(?:the\s+)?(?:present|current|end|start|beginning|next|following)\b|today\b|mid\b|early\b|late\b|this\b))", _I)
_LENGTH_TO = re.compile(rf"\b(?:{QG._N}[\s-]+(?:days?|weeks?|months?|years?|quarters?)|fortnight|week|month|quarter|half[- ]?year|year|period|days|weeks|months|years)\s+"
                        rf"(?:{_TO}|ended|ending|from|starting|beginning|commencing|leading\s+(?:up\s+)?to|before|after|preceding|following)\s*(?:on\s+|in\s+)?{_THE}$", _I)
_LENGTH_BESIDE = re.compile(rf"^\s*,?\s*(?:and|plus|with|&)\s+(?:for\s+)?the\s+(?:(?:following|next|subsequent|succeeding|previous|preceding|prior|last)\s+)?{QG._N}\s+"
                            rf"(?:(?:following|next|subsequent|succeeding|previous|preceding|prior)\s+)?(?:days?|weeks?|months?|years?|quarters?)\b", _I)
_LABEL = re.compile(r"\b(?:para(?:graph)?s?|clauses?|sections?|annex(?:ure)?|forms?|nos?|numbers?|items?|chapters?|tables?|schedules?|rs)\.?\s*(?:\d+[a-z]?\s*(?:,|and|to|-)\s*)*$", _I)
SAY = "An interval can be asked as two full dates (from 1 July 2021 to 30 September 2021), as two months, or as one month or year"


def unread_range(parsed):
    """[(what is wrong, the words)] for an asked interval of which a boundary was not read."""
    q, out = parsed.question, []
    ps = [p for p in QG._pieces(q, parsed) if p[2] is None or p[2].role not in QG._IDENTIFIES]
    asks = lambda m: m is not None and (m.role in REQUESTED_ROLES or m.role is DateRole.UNRESOLVED) and m.role is not DateRole.CURRENT
    whole = lambda m: m.role in (DateRole.RANGE_START, DateRole.RANGE_END, DateRole.COMPARE_FROM, DateRole.COMPARE_TO)
    for a, b in zip(ps, ps[1:]):
        between, words = q[a[1]:b[0]], q[a[0]:b[1]]
        if a[2] is None and b[2] is None:
            tail = QG._OF_YEAR.match(q[b[1]:])
            if QG._RANGE_JOIN.match(between) and (_WITH_YEAR.search(words) or tail):
                out.append(("neither boundary of an interval could be read", words + (tail[0] if tail else "")))
        elif (a[2] is None or b[2] is None) and (asks(a[2]) or asks(b[2])) and QG._JOIN.match(between):
            out.append(("one boundary of an interval could not be read", words))
    out += [("the days of a month were written as an interval", m[0]) for m in _MONTH_DAYS.finditer(q)]
    for a, b, m in ps:
        if not asks(m):
            continue
        left, right = q[:a], q[b:]
        x = _BARE_DAY.search(left)
        if x and _STARTS_WITH_DAY.match(m.text) and not _LABEL.search(left[:re.search(r"\d", left[x.start():]).start() + x.start()]):
            out.append(("the first day of an interval could not be read", q[x.start():b]))
        if whole(m):
            continue
        for rx, why in ((_BARE_DAY_MONTH, "the first day of an interval has no year"), (_END_OF, "an interval ends here, and its start is no date"), (_BETWEEN, "an interval starts here, and its end is no date"),
                        (_LENGTH_TO, "a length of time is tied to this date")):
            x = rx.search(left)
            if x:
                out.append((why, q[x.start():b]))
        for rx, why in ((_OPEN, "an open interval was asked, or its other end is no date"), (_LENGTH_BESIDE, "a length of time is tied to this date")):
            x = rx.match(right)
            if x:
                out.append((why, q[a:b + x.end()]))
    return [(w, t.strip(" ,(:")) for w, t in dict.fromkeys(out)]


def stopped(parsed):
    """Has one of the two guards stopped it already?"""
    return any(a.issue is Issue.UNSUPPORTED_DATE_EXPRESSION and "No date was taken" in a.detail for a in parsed.ambiguities)


def guard(parsed):
    """Guarding twice changes nothing, so the retriever may guard what a caller already guarded."""
    parsed = parsed if stopped(parsed) else QG.guard(parsed)
    if parsed.plan is None or stopped(parsed):
        return parsed
    found = unread_range(parsed)
    if not found:
        return parsed
    p = QG.stop(parsed, found)
    mine = tuple(replace(a, detail=a.detail.replace(f"A comparison can be asked between {QG._SUPPORTED}", SAY)) if a.issue is Issue.UNSUPPORTED_DATE_EXPRESSION else a for a in p.ambiguities)
    return replace(p, ambiguities=mine, date_basis="none: a boundary of the asked interval could not be read; see ambiguities")


def parse(question, **kw):
    """The only parser that S8-C takes questions from: the frozen parser, the comparison guard, then this one."""
    return guard(QG.parse(question, **kw))
