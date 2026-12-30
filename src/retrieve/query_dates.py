"""Temporal expressions in a question (Phase 5, S3).

Two steps, both deterministic, with no model, network or clock. The reference date is always
passed in.

1. `extract` finds every date-like expression and resolves it to a complete `Period`: a day, a
   whole month, a whole year, a financial year, or an explicit range. A month never becomes its
   first day. Expressions that are invalid (30 February) or that this parser does not support
   (a quarter, "end of 2021", "two years ago") are kept as unresolved mentions with the reason,
   so that a year inside them is never mistaken for an as-of date.
2. `interpret` decides what each one is FOR. Most dates in a question are not the date the
   user wants a rule for: "the circular issued in 2022" identifies a document, "the quarter
   ended 31 March 2021" is the subject of the rule, "dated 2 September 2022" belongs to a
   reference. Only the dates that ask for a rule become AS_OF, a comparison endpoint, a range
   end or a bound. The deciding words are recorded on the mention as its `cue`.

What it deliberately does not do:

- it never picks the first day of a month or year for the whole period;
- it never fills a missing end ("since 2019" has no end; "before 2022" has no start);
- it never decides what is in force on a date: that is the eligibility engine's job.

Unsupported on purpose, reported as such: quarters and half years ("Q1 FY23": calendar or
financial?), partial periods ("end of 2021", "mid-2022"), "N months/years ago", two-digit-year
numeric dates ("15.03.21": indistinguishable from a paragraph number), decades, and a date
anchored to a document ("before the 2025 Directions"). A numeric date whose two first parts
are both 12 or under (03/04/2022, 03-04-2022, 03.04.2022) is ambiguous whatever the separator:
the day-first convention belongs to RBI's pages, not to a user's question (S3 review).
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from .contracts import (CORPUS_START, FIRST_ROUND_DATE, SNAPSHOT_DATE, Ambiguity, Bound,
                        BoundOperator, DateGranularity, DateLimit, DateRole, Issue, Period,
                        TemporalMention)

# ---------------------------------------------------------------------------------------------
# Periods
# ---------------------------------------------------------------------------------------------

G = DateGranularity


def day(d):
    return Period(d, d, G.DAY)


def month(y, m):
    return Period(date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1]), G.MONTH)


def year(y):
    return Period(date(y, 1, 1), date(y, 12, 31), G.YEAR)


def financial_year(start_year):
    """1 April of `start_year` to 31 March of the next year."""
    return Period(date(start_year, 4, 1), date(start_year + 1, 3, 31), G.FINANCIAL_YEAR)


def financial_year_of(d):
    return financial_year(d.year if d.month >= 4 else d.year - 1)


def limits_for(p, reference):
    """Where a requested period sits against the corpus (`DateLimit`). `reference` is the
    supplied clock: a date after it is genuinely in the future, a date between the snapshot and
    it is only beyond what we hold."""
    out = []
    if p.end < CORPUS_START:
        out.append(DateLimit.BEFORE_CORPUS)
    if p.start > reference:
        out.append(DateLimit.FUTURE)
    elif p.end > reference:
        out.append(DateLimit.PARTLY_FUTURE)
    if p.start > SNAPSHOT_DATE:
        if p.start <= reference:
            out.append(DateLimit.AFTER_SNAPSHOT)
    elif p.end > SNAPSHOT_DATE:
        out.append(DateLimit.PARTLY_AFTER_SNAPSHOT)
    if p.end >= FIRST_ROUND_DATE and p.start < SNAPSHOT_DATE:
        out.append(DateLimit.SNAPSHOT_GAP)
    return tuple(out)


def segment_period(p, change_dates):
    """Split a period where the eligible collection changes inside it. `change_dates` are the
    days on which some text starts or stops being eligible (the day it first applies).
    Returns closed day ranges, consecutive and gap-free, covering exactly the period."""
    cuts = sorted({d for d in change_dates if p.start < d <= p.end})
    starts = [p.start] + cuts
    return tuple((s, (starts[i + 1] - timedelta(days=1)) if i + 1 < len(starts) else p.end)
                 for i, s in enumerate(starts))


# ---------------------------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------------------------

_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary|raury)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
          r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_MONTH_NO = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_SEP = r"(?:\s*,\s*|\s+)"          # "May 8, 2025", "June 30,2013" and "October 22 , 2009"
_I = re.I


def _month_no(s):
    return _MONTH_NO[s.lower()[:3]]


_FY = r"(?:FY|F\.\s?Y\.?)"
_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
            "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
_N = r"(\d{1,3}|" + "|".join(_NUMBERS) + ")"

# (name, compiled expression). Order is priority when two overlap at the same start.
PATTERNS = [
    ("partial", re.compile(r"\b(?:early|late|mid)[-\s]((?:19|20)\d{2})\b", _I)),
    ("quarter", re.compile(
        r"\b(?:Q[1-4]|[1-4](?:st|nd|rd|th)\s+quarter|(?:first|second|third|fourth)\s+quarter|"
        r"H[12]|(?:first|second|1st|2nd)\s+half)\b(?:\s*(?:of\s+)?(?:" + _FY +
        r"\s*)?\d{2,4}(?:\s*[-–/]\s*\d{2,4})?)?", _I)),
    ("fy_range", re.compile(
        r"\b(?:" + _FY + r"|financial\s+year)\s*[:\-]?\s*'?((?:19|20)\d{2})\s*[-–/]\s*"
        r"((?:19|20)?\d{2})\b", _I)),
    ("fy_short_range", re.compile(
        r"\b" + _FY + r"\s*[:\-]?\s*'?(\d{2})\s*[-–/]\s*(\d{2})\b", _I)),
    ("fy_two_digit", re.compile(r"\b" + _FY + r"\s*[:\-]?\s*'?(\d{2})\b(?!\s*[-–/]\s*\d)", _I)),
    ("fy_ambiguous", re.compile(
        r"\b(?:" + _FY + r"|financial\s+year)\s*[:\-]?\s*((?:19|20)\d{2})\b(?!\s*[-–/]\s*\d)", _I)),
    ("iso", re.compile(r"(?<![\d\-])(\d{4})-(\d{2})-(\d{2})(?![\d\-])")),
    ("numeric", re.compile(r"(?<![\d/.\-])(\d{1,2})([./\-])(\d{1,2})\2(\d{4})(?![\d/])")),
    ("month_pair", re.compile(
        r"\b(" + _MONTH + r")\b\.?\s*(?:and|to|until|till|through|-|–)\s*(" + _MONTH + r")\b\.?"
        + _SEP + r"(\d{4})\b", _I)),
    ("dmy", re.compile(
        r"\b(\d{1,2})(?:st|nd|rd|th)?(?:\s+of)?\s+(" + _MONTH + r")\b\.?" + _SEP + r"(\d{4})\b", _I)),
    ("mdy", re.compile(
        r"\b(" + _MONTH + r")\b\.?\s+(\d{1,2})(?:st|nd|rd|th)?" + _SEP + r"(\d{4})\b", _I)),
    ("month_year", re.compile(r"\b(" + _MONTH + r")\b\.?" + _SEP + r"(\d{4})\b", _I)),
    ("fy_bare", re.compile(
        r"(?<![\w/.\-])((?:19|20)\d{2})\s*[-–/]\s*(\d{2})(?![\d/\-]|\s*[-–/]\s*\d)")),
    ("year_span", re.compile(
        r"(?<![\w/.\-])((?:19|20)\d{2})\s*[-–—]\s*((?:19|20)\d{2})(?![\w/\-])")),
    ("year", re.compile(r"(?<![\w,.\-/₹$€£])((?:19|20)\d{2})(?![\w\-/]|[.,]\d)(?!s\b)")),
    ("today", re.compile(
        r"\b(?:as\s+(?:of|on)\s+(?:date|today)|today(?:['’]s)?)\b", _I)),
    ("current", re.compile(
        r"\b(?:now|currently|presently|at\s+present|at\s+the\s+moment|"
        r"as\s+of\s+now|right\s+now|as\s+it\s+stands)\b", _I)),
    # S3 correction B (2026-12-23): "the current rules" as one side of a two-sided comparison.
    # Read only when the caller asks for it (a what-changed question with two-sided wording), and
    # only before a rule noun, so "current account", "current assets", "current liabilities" and
    # "current ratio" are never a date.
    ("current_side", re.compile(
        r"\b(?:current|present|prevailing)\s+(?:rules?|requirements?|regulations?|norms?|limits?|"
        r"position|regime|framework|instructions?|guidelines?|directions?|provisions?|law|"
        r"ceilings?|caps?|thresholds?|stipulations?|standards?|version|text|policy|criteria)\b", _I)),
    ("relative_period", re.compile(
        r"\b(this|last|previous|next)\s+(year|month|financial\s+year)\b", _I)),
    ("yesterday", re.compile(r"\b(yesterday|tomorrow)\b", _I)),
    ("ago_days", re.compile(r"\b" + _N + r"\s+(day|week)s?\s+ago\b", _I)),
    ("ago_long", re.compile(r"\b" + _N + r"\s+(month|year)s?\s+ago\b", _I)),
    ("vague_past", re.compile(
        r"\b(?:recently|lately|some\s+time\s+ago|a\s+few\s+(?:years|months)\s+ago|"
        r"(?:in\s+the\s+)?(?:past|last)\s+(?:few|several)\s+(?:years|months))\b", _I)),
]

# Words after a four-digit number that make it a quantity, not a year.
_QUANTITY_AFTER = re.compile(
    r"^\s*(?:crore|cr\b|lakh|lac\b|million|billion|thousand|per\s*cent|percent|%|rupees|rs\b|"
    r"inr\b|days?\b|times\b|bps\b|basis\b|/-)", _I)
_QUANTITY_BEFORE = re.compile(r"(?:₹|rs\.?|inr|usd|\$)\s*$", _I)

# A bare year is a date only after one of these (or beside a document noun, or paired).
_YEAR_PREP = re.compile(
    r"\b(?:in|during|since|before|after|until|till|from|by|between|for|dated|issued|on|"
    r"as\s+of|as\s+on|as\s+at|prior\s+to|up\s+to|upto|through|within|throughout|at|"
    r"beginning|starting|effective|year|compare|comparing)\s+(?:the\s+)?(?:(?:calendar\s+|financial\s+)?year\s+)?$", _I)
_DOC_NOUN = (r"(?:circular|circulars|notification|notifications|master\s+(?:direction|circular)s?|"
             r"directions?|guidelines?|framework|policy|order|notice|press\s+release|regulations?|"
             r"amendment)")
_DOC_LEFT = re.compile(
    r"\b" + _DOC_NOUN + r"\s*(?:no\.?\s*[\w./\-]+\s*)?(?:(?:was|were|is|are)\s+)?"
    r"(?:of|from|dated|dt\.?|(?:issued|published|notified|released|introduced|announced)"
    r"(?:\s+(?:on|in|during))?)\s*(?:the\s+)?$", _I)
_ISSUED_LEFT = re.compile(
    r"\b(?:issued|dated|notified|published|released|introduced|announced|promulgated|"
    r"circulated)\s*(?:on|in|during|by)?\s*(?:the\s+)?$", _I)
_DOC_RIGHT = re.compile(
    r"^\s*(?:rbi\s+)?(?:circular|notification|guidelines?|directions?|master\s+(?:direction|circular)|"
    r"framework|amendment|order|notice|press\s+release|version|edition)\b", _I)
_PARTIAL_LEFT = re.compile(
    r"\b(?:early|late|mid|beginning|start|end|middle|close|first\s+half|second\s+half)\W*(?:of\s+)?"
    r"(?:the\s+)?$", _I)

_AS_OF_LEFT = re.compile(
    r"\b(?:as\s+of|as\s+on|as\s+at|on|in|during|at|for|under|within|throughout|applicable|"
    r"effective|valid)\s+(?:the\s+)?(?:(?:date|day|month|year|calendar\s+year|financial\s+year|"
    r"period)\s+(?:of\s+)?)?$", _I)
_BOUND_LEFT = [
    (BoundOperator.BEFORE, re.compile(
        r"\b(before|prior\s+to|earlier\s+than|ahead\s+of|preceding)\s+(?:the\s+)?"
        r"(?:(?:date|start|end)\s+of\s+)?$", _I)),
    (BoundOperator.AFTER, re.compile(
        r"\b(after|post|following|later\s+than|subsequent\s+to|beyond)\s+(?:the\s+)?$", _I)),
    (BoundOperator.SINCE, re.compile(
        r"\b(since|starting(?:\s+from)?|beginning(?:\s+from)?|with\s+effect\s+from|w\.e\.f\.?|"
        r"effective\s+from|from)\s+(?:the\s+)?(?:(?:start|beginning)\s+of\s+)?$", _I)),
    (BoundOperator.UNTIL, re.compile(
        r"\b(until|till|up\s+to|upto|through|thru|by)\s+(?:the\s+)?(?:end\s+of\s+)?$", _I)),
]

_SUBJECT_LEFT = [
    re.compile(r"\b(?:quarter|half[- ]year|half|year|period|month|week|fortnight)\s+"
               r"(?:ended|ending|ends|end)\s*(?:on\s+|in\s+)?$", _I),
    re.compile(r"\b(?:reporting|balance[- ]sheet|cut[- ]?off|record|valuation|measurement)\s+"
               r"(?:date|period|year)?\s*(?:of|is|as\s+of|on|:)?\s*$", _I),
    re.compile(r"\b(?:deadline|due\s+date|due|last\s+date|time\s*limit|timeline|cut[- ]?off\s+date)"
               r"\s*(?:for\s+\w+(?:\s+\w+){0,3}\s*)?(?:is|was|of|on|by|:)?\s*$", _I),
    re.compile(r"\b(?:submit\w*|fil(?:e|ed|ing)|report\w*|compl(?:y|ied|iance)|complete\w*|"
               r"implement\w*|migrat\w+|adopt\w*|achiev\w+|maintain\w*|reach\w*|furnish\w*|"
               r"disclos\w+|publish\w*|upload\w*)\b(?:\s+\w+){0,5}\s+"
               r"(?:by|before|on|until|within|no\s+later\s+than)\s*$", _I),
]
_THE_LEFT = re.compile(r"\bthe\s+$", _I)
_ONE_RIGHT = re.compile(r"^\s*ones?\b", _I)
_EVENT_LEFT = re.compile(r"\bbefore\s+and\s+after\s+(?:the\s+)?$", _I)
_SUBJECT_RIGHT = re.compile(r"^\s*(?:deadline|due\s+date|cut[- ]?off)\b", _I)

_REF_AFTER = re.compile(r"^\s*[,(\[\-–:]?\s*(?:dated|dt\.?|of|issued\s+on|on)?\s*[:,]?\s*$", _I)
_REF_BEFORE = re.compile(r"^\s*[,(\[\-–:]\s*$")

_BETWEEN_LEFT = re.compile(r"\b(between|from)\s+(?:the\s+)?(?:(?:period|dates?|years?|months?)\s+)?$", _I)
_RANGE_CONN = re.compile(
    r"^\s*(?:,\s*)?(and|to|until|till|through|thru|up\s+to|upto|-|–|—)\s*"
    r"(?:(?:the\s+)?(?:end|close)\s+of\s+|in\s+|on\s+)?$", _I)
_VS_CONN = re.compile(
    r"^\s*(?:,\s*)?(?:vs\.?|versus|v/s|compared\s+(?:to|with|against)|as\s+(?:against|compared\s+"
    r"(?:to|with))|against|and|with|and\s+then|and\s+(?:again\s+)?(?:in|on|as\s+of))\s*(?:the\s+)?"
    r"(?:(?:rule|limit|position|norm|requirement|regime)s?\s+(?:in|on|of)\s+)?"
    r"(?:in\s+|on\s+|as\s+of\s+)?$", _I)
_SYMMETRIC = re.compile(r"^(?:and|vs\.?|versus|v/s|against|with|compared|as)\b", _I)


# ---------------------------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------------------------

_RELATIVE = frozenset({"relative_period", "yesterday", "ago_days", "today"})


@dataclass
class Raw:
    """A date-like expression as found: its text, place and what it resolved to."""
    text: str
    start: int
    end: int
    kind: str
    period: Period | None = None
    problem: Issue | None = None
    current: bool = False
    note: str = ""

    @property
    def span(self):
        return (self.start, self.end)


def _make(builder, *args):
    try:
        return builder(*args), None
    except (ValueError, OverflowError):
        return None, Issue.INVALID_CALENDAR_DATE


def _full_date(y, m, d):
    if not 1 <= y <= 9998:
        return None, Issue.INVALID_CALENDAR_DATE
    return _make(lambda: day(date(y, m, d)))


def _year_of(two_or_four):
    return int(two_or_four) if len(two_or_four) == 4 else 2000 + int(two_or_four)


def _consecutive(a, b):
    """Is `b` the year after `a`? `b` may be two digits."""
    return (b % 100) == ((a + 1) % 100) and (b >= 100 and b == a + 1 or b < 100)


def _resolve(name, m, text, reference):
    """(period, problem, current) for one pattern match."""
    g = m.groups()
    if name in ("quarter", "partial"):
        return None, Issue.UNSUPPORTED_DATE_EXPRESSION, False
    if name == "fy_range":
        a, b = int(g[0]), _year_of(g[1]) if len(g[1]) == 4 else int(g[1])
        if _consecutive(a, b):
            return (*_make(financial_year, a), False)
        return None, Issue.UNSUPPORTED_DATE_EXPRESSION, False
    if name == "fy_short_range":
        a, b = 2000 + int(g[0]), int(g[1])
        if _consecutive(a, b):
            return (*_make(financial_year, a), False)
        return None, Issue.UNSUPPORTED_DATE_EXPRESSION, False
    if name == "fy_two_digit":                      # FY22 is 1 April 2021 to 31 March 2022
        return (*_make(financial_year, 2000 + int(g[0]) - 1), False)
    if name == "fy_ambiguous":
        return None, Issue.AMBIGUOUS_FINANCIAL_YEAR, False
    if name == "iso":
        return (*_full_date(int(g[0]), int(g[1]), int(g[2])), False)
    if name == "numeric":
        # A question is not an RBI page: RBI's annex tables print dotted dates day first
        # (CLAUDE.md section 9; read so by src/graph/extract_relations.py), but a user's
        # 03.04.2022 is as open as 03/04/2022, so no separator decides the order.
        a, b, y = int(g[0]), int(g[2]), int(g[3])
        if a > 12 >= b:
            return (*_full_date(y, b, a), False)    # 15/03/2021: only day-first is possible
        if b > 12 >= a:
            return (*_full_date(y, a, b), False)    # 03/15/2021: only month-first is possible
        if a == b:
            return (*_full_date(y, b, a), False)
        if a > 12 and b > 12:
            return None, Issue.INVALID_CALENDAR_DATE, False
        return None, Issue.AMBIGUOUS_NUMERIC_DATE, False   # 03/04/2021: 3 April or 4 March?
    if name == "dmy":
        return (*_full_date(int(g[2]), _month_no(g[1]), int(g[0])), False)
    if name == "mdy":
        return (*_full_date(int(g[2]), _month_no(g[0]), int(g[1])), False)
    if name == "month_year":
        y = int(g[1])
        return (*(_make(month, y, _month_no(g[0])) if 1 <= y <= 9998
                  else (None, Issue.INVALID_CALENDAR_DATE)), False)
    if name == "fy_bare":
        a, b = int(g[0]), int(g[1])
        if _consecutive(a, b):
            return (*_make(financial_year, a), False)
        return None, Issue.UNSUPPORTED_DATE_EXPRESSION, False
    if name == "year_span":
        a, b = int(g[0]), int(g[1])
        if b == a + 1:
            return None, Issue.AMBIGUOUS_FINANCIAL_YEAR, False
        if b < a:
            return None, Issue.DATE_RANGE_REVERSED, False
        return (*_make(lambda: Period(date(a, 1, 1), date(b, 12, 31), G.RANGE)), False)
    if name == "year":
        return (*_make(year, int(g[0])), False)
    if name in ("current", "current_side"):
        return None, None, True
    if name == "today":                            # the present day asked for: the reference day
        return day(reference), None, False
    if name == "relative_period":
        which, unit = g[0].lower(), re.sub(r"\s+", " ", g[1].lower())
        step = {"this": 0, "last": -1, "previous": -1, "next": 1}[which]
        if unit == "year":
            return (*_make(year, reference.year + step), False)
        if unit == "month":
            idx = reference.year * 12 + reference.month - 1 + step
            return (*_make(month, idx // 12, idx % 12 + 1), False)
        fy = financial_year_of(reference)
        return (*_make(financial_year, fy.start.year + step), False)
    if name == "yesterday":
        return day(reference + timedelta(days=-1 if g[0].lower() == "yesterday" else 1)), None, False
    if name == "ago_days":
        n = int(g[0]) if g[0].isdigit() else _NUMBERS[g[0].lower()]
        days = n * (7 if g[1].lower() == "week" else 1)
        return (*_make(lambda: day(reference - timedelta(days=days))), False)
    if name in ("ago_long", "vague_past"):
        return None, Issue.RELATIVE_DATE_UNSUPPORTED, False
    raise AssertionError(name)


def _overlaps(a, b, spans):
    return any(a < e and s < b for s, e in spans)


def extract(text, masked=(), *, reference, change=False):
    """Every date-like expression in `text`, left to right. `masked` are spans (references,
    titles, page addresses) that are not searched, so a year inside `RBI/2022-23/111` is not
    read as a date. `change`: the question is a what-changed question; only then, and only with
    two-sided wording, is "the current rules" read as a comparison side (correction B)."""
    work = list(text)
    for s, e in masked:
        for i in range(max(s, 0), min(e, len(text))):
            work[i] = " "
    work = "".join(work)
    current_sides = change and bool(_TWO_SIDED.search(work))

    cands = []
    for prio, (name, rx) in enumerate(PATTERNS):
        if name == "current_side" and not current_sides:
            continue
        for m in rx.finditer(work):
            cands.append((m.start(), -(m.end() - m.start()), prio, name, m))
    cands.sort(key=lambda c: c[:3])

    chosen, last_end = [], 0
    for start, _, _, name, m in cands:
        if start < last_end:
            continue
        chosen.append((name, m))
        last_end = m.end()

    raws = []
    for name, m in chosen:
        if name == "year" and not _bare_year_ok(work, m, raws):
            continue
        if name in ("month_year", "mdy", "month_pair") and m.group(1) == "may":
            continue                                  # "rules that may 2021 ...": the verb, not May
        if name == "month_pair":                      # "between April and June 2021": one year, two months
            raws += _month_pair(text, m)
            continue
        period, problem, current = _resolve(name, m, work, reference)
        raws.append(Raw(text=text[m.start():m.end()], start=m.start(), end=m.end(), kind=name,
                        period=period, problem=problem, current=current))

    for r in raws:                                    # "end of 2021", "mid-2022": not supported
        if r.period is not None and r.kind in ("year", "month_year", "fy_bare", "fy_two_digit",
                                               "fy_range", "fy_short_range"):
            if _PARTIAL_LEFT.search(work[max(0, r.start - 20):r.start]):
                r.period, r.problem = None, Issue.UNSUPPORTED_DATE_EXPRESSION
                r.note = "partial period"
    return raws


def _month_pair(text, m):
    y, m1, m2 = int(m.group(3)), _month_no(m.group(1)), _month_no(m.group(2))
    first_end = m.end(1) + (1 if text[m.end(1):m.end(1) + 1] == "." else 0)
    out = []
    for (a, b), mo in (((m.start(1), first_end), m1), ((m.start(2), m.end()), m2)):
        per, prob = _make(month, y, mo)
        if m1 > m2:                                   # "November to February 2022": which year?
            per, prob = None, Issue.UNSUPPORTED_DATE_EXPRESSION
        out.append(Raw(text=text[a:b], start=a, end=b, kind="month_pair", period=per,
                       problem=prob, note="year written once for two months"))
    return out


def _bare_year_ok(work, m, previous):
    """A four-digit number is a year only in a date position: after a temporal preposition,
    beside a document noun, or paired with the date before it. `Rs 2000`, `2000 crore` and
    `limit of 2000` are quantities."""
    left, right = work[:m.start()], work[m.end():]
    if _QUANTITY_BEFORE.search(left) or _QUANTITY_AFTER.search(right):
        return False
    if _YEAR_PREP.search(left[-40:]) or _DOC_LEFT.search(left[-80:]) or _ISSUED_LEFT.search(left[-40:]):
        return True
    if _PARTIAL_LEFT.search(left[-20:]):              # "end of 2021": kept, then reported
        return True
    if _DOC_RIGHT.search(right[:40]):
        return True
    if previous:
        between = work[previous[-1].end:m.start()]
        if _RANGE_CONN.match(between) or _VS_CONN.match(between):
            return True
    return False


# ---------------------------------------------------------------------------------------------
# Interpretation
# ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Endpoint:
    period: Period
    is_current: bool
    index: int | None             # into Reading.mentions; None for an implied side
    implied: bool = False         # not written: implied by present-tense "since" wording
    is_today: bool = False        # written as "today": the reference day (correction B)


@dataclass
class Reading:
    mentions: list = field(default_factory=list)       # TemporalMention, in text order
    issues: list = field(default_factory=list)         # Ambiguity
    as_of: Period | None = None                        # the one period a rule is asked for
    as_of_index: int | None = None
    compare_from: Endpoint | None = None
    compare_to: Endpoint | None = None
    open_bound: Bound | None = None                    # one-sided comparison
    open_bound_index: int | None = None
    explicit_current: bool = False                     # "now", "currently" (not "today")
    reordered: bool = False
    as_of_is_today: bool = False                       # the as-of day is "today": the reference day

    @property
    def is_range(self):
        return self.as_of is not None and self.as_of.granularity is G.RANGE

    def role_mentions(self, *roles):
        return [m for m in self.mentions if m.role in roles]


def _classify(text, r, ref_spans):
    """(class, cue, bound operator) from the words around a mention. Classes: reference,
    subject, document, bound, as_of, none, unresolved, current.

    A date that cannot be read (03/04/2022, a quarter) keeps a reference, subject or document
    class when the words give it one: it then identifies something and selects no date, so it
    does not block (S3 review, item 6). Anywhere else it is unresolved, and blocks."""
    if r.current:
        return "current", r.text.lower(), None
    c = _context(text, r, ref_spans)
    if r.problem is not None or r.period is None:
        return c if c[0] in ("reference", "subject", "document") else ("unresolved", None, None)
    return c


def _context(text, r, ref_spans):
    left = text[max(0, r.start - 70):r.start]
    right = text[r.end:r.end + 40]
    for a, b in ref_spans:
        if b <= r.start and _REF_AFTER.match(text[b:r.start]) and r.start - b <= 24:
            return "reference", "after reference", None
        if r.end <= a and _REF_BEFORE.match(text[r.end:a]) and a - r.end <= 6:
            return "reference", "before reference", None
    for rx in _SUBJECT_LEFT:
        m = rx.search(left)
        if m:
            return "subject", m.group(0).strip(), None
    if _SUBJECT_RIGHT.match(right):
        return "subject", "deadline", None
    for rx in (_DOC_LEFT, _ISSUED_LEFT):
        m = rx.search(left)
        if m:
            return "document", m.group(0).strip(), None
    as_of = _AS_OF_LEFT.search(left)
    doc_right = _DOC_RIGHT.match(right) or (_ONE_RIGHT.match(right) if _THE_LEFT.search(left) else None)
    if doc_right and (not as_of or _THE_LEFT.search(left)):
        # "the 2022 guidelines", "under the 2025 Directions", "the 2022 one"
        return "document", "followed by " + doc_right.group(0).strip(), None
    m = _EVENT_LEFT.search(left)
    if m:
        return "as_of", m.group(0).strip(), None
    for op, rx in _BOUND_LEFT:
        m = rx.search(left)
        if m:
            return "bound", m.group(1).lower(), op
    if as_of:
        return "as_of", as_of.group(0).strip(), None
    if r.kind in _RELATIVE:                            # "last year", "yesterday": temporal by itself
        return "as_of", r.text.lower(), None
    return "none", None, None


def _symmetric(connector):
    return bool(_SYMMETRIC.match(connector.strip().lstrip(",").strip()))


def interpret(text, raws, ref_spans=(), *, change, reference):
    """Assign every mention its role and settle which ones ask for a rule.

    `change` is true when the question is a what-changed question (the wording of intent is
    decided by the caller). With it, two paired dates are the two sides of a comparison; without
    it they are the two ends of a range."""
    reading = Reading()
    cls = [_classify(text, r, ref_spans) for r in raws]
    roles = [None] * len(raws)
    pairs = []                                         # (i, j, kind, symmetric)
    issues = reading.issues

    # --- pairing -------------------------------------------------------------------------
    live = [i for i, c in enumerate(cls) if c[0] in ("none", "as_of", "bound", "current")]
    k = 0
    while k + 1 < len(live):
        i, j = live[k], live[k + 1]
        connector = text[raws[i].end:raws[j].start]
        lead = _BETWEEN_LEFT.search(text[max(0, raws[i].start - 40):raws[i].start])
        rng = _RANGE_CONN.match(connector)
        ok_range = bool(rng and lead and (
            (lead.group(1).lower() == "between" and rng.group(1).lower() == "and") or
            (lead.group(1).lower() == "from" and rng.group(1).lower() != "and")))
        ok_vs = bool(_VS_CONN.match(connector)) and change
        if ok_range or ok_vs:
            kind = "range" if (ok_range and not change) else "compare"
            sym = ok_vs and not ok_range or (ok_range and lead.group(1).lower() == "between")
            pairs.append((i, j, kind, sym))
            k += 2
        else:
            k += 1
    paired = {x for p in pairs for x in p[:2]}

    def endpoint(i, role):
        r = raws[i]
        per = day(SNAPSHOT_DATE) if r.current else r.period
        return Endpoint(per, r.current, i, is_today=r.kind == "today")

    for i, j, kind, sym in pairs:
        a, b = endpoint(i, None), endpoint(j, None)
        if kind == "range":
            roles[i], roles[j] = DateRole.RANGE_START, DateRole.RANGE_END
            if b.period.end < a.period.start:
                issues.append(Ambiguity(Issue.DATE_RANGE_REVERSED,
                                        f"the range runs from {raws[i].text!r} to {raws[j].text!r}, "
                                        "which is earlier", span=(raws[i].start, raws[j].end)))
            else:
                reading.as_of = Period(a.period.start, b.period.end, G.RANGE)
                reading.as_of_index = i
        else:
            first, second = (i, j)
            if b.period.start < a.period.start:
                if sym:
                    first, second = j, i
                    a, b = b, a
                    reading.reordered = True
                    issues.append(Ambiguity(Issue.COMPARISON_REORDERED,
                                            "the two sides were written latest first; compared "
                                            "in date order", span=(raws[i].start, raws[j].end)))
                else:
                    issues.append(Ambiguity(Issue.DATE_RANGE_REVERSED,
                                            f"'from {raws[i].text}' to the earlier {raws[j].text!r}",
                                            span=(raws[i].start, raws[j].end)))
                    roles[i], roles[j] = DateRole.COMPARE_FROM, DateRole.COMPARE_TO
                    continue
            if not a.period.end < b.period.start:
                issues.append(Ambiguity(Issue.COMPARISON_PERIODS_OVERLAP,
                                        f"{raws[i].text!r} and {raws[j].text!r} overlap, so they are "
                                        "not two different dates to compare",
                                        span=(raws[i].start, raws[j].end)))
                roles[i], roles[j] = DateRole.COMPARE_FROM, DateRole.COMPARE_TO
                continue
            roles[first], roles[second] = DateRole.COMPARE_FROM, DateRole.COMPARE_TO
            reading.compare_from, reading.compare_to = a, b

    # --- remaining roles -----------------------------------------------------------------
    leftover_as_of, leftover_bound, leftover_current = [], [], []
    for i, (c, cue, op) in enumerate(cls):
        if roles[i] is not None:
            continue
        if c == "reference":
            roles[i] = DateRole.REFERENCE_DATE
        elif c == "subject":
            roles[i] = DateRole.SUBJECT_PERIOD
        elif c == "document":
            roles[i] = DateRole.DOCUMENT_ISSUE
        elif c == "unresolved":
            roles[i] = DateRole.UNRESOLVED
        elif c == "current":
            roles[i] = DateRole.CURRENT
            leftover_current.append(i)
        elif c == "bound":
            roles[i] = DateRole.BOUND
            leftover_bound.append(i)
        else:
            roles[i] = DateRole.AS_OF
            leftover_as_of.append(i)

    # --- structure -------------------------------------------------------------------------
    has_pair = reading.compare_from is not None or reading.as_of is not None
    requested = leftover_as_of + leftover_bound + leftover_current
    if has_pair and requested:
        for i in requested:
            issues.append(Ambiguity(Issue.MULTIPLE_AS_OF_DATES,
                                    f"{raws[i].text!r} is a further requested date next to a "
                                    "comparison or range", span=raws[i].span))
    elif change and len(nowish := leftover_current + [i for i in leftover_as_of if raws[i].kind == "today"]) == 1 \
            and len(others := [i for i in leftover_as_of + leftover_bound if i not in nowish]) == 1:
        # "How does the rule now differ from 2021?": the words name both sides, in any order.
        # "now" is the snapshot (current); "today" stays the reference day and is flagged.
        i, c = others[0], nowish[0]
        a = Endpoint(raws[i].period, False, i)
        b = (Endpoint(day(SNAPSHOT_DATE), True, c) if raws[c].current
             else Endpoint(raws[c].period, False, c, is_today=raws[c].kind == "today"))
        if a.period.end < b.period.start:
            roles[i], roles[c] = DateRole.COMPARE_FROM, DateRole.COMPARE_TO
            reading.compare_from, reading.compare_to = a, b
        else:
            issues.append(Ambiguity(Issue.COMPARISON_PERIODS_OVERLAP,
                                    f"{raws[i].text!r} is not before the current date it is "
                                    "compared with", span=raws[i].span))
    elif change and _present_since(text, raws, cls, leftover_as_of, leftover_bound, leftover_current):
        # C44 refined: "How have the rules changed since 2022?" compares with the present. The
        # present is bounded by the corpus, so the to side is the snapshot, marked as implied.
        i = leftover_bound[0]
        roles[i] = DateRole.COMPARE_FROM
        reading.compare_from = Endpoint(raws[i].period, False, i)
        reading.compare_to = Endpoint(day(SNAPSHOT_DATE), True, None, implied=True)
        issues.append(Ambiguity(Issue.IMPLIED_PRESENT_ENDPOINT,
                                f"{raws[i].text!r} gives the from side; the present-tense wording "
                                f"implies the present as the to side, bounded at the snapshot "
                                f"{SNAPSHOT_DATE}. It was not written in the question",
                                span=raws[i].span))
    elif change:
        _structure_change(text, reading, raws, cls, leftover_as_of, leftover_bound,
                          leftover_current, issues)
    else:
        _structure_rule(reading, raws, cls, leftover_as_of, leftover_bound, leftover_current, issues)

    reading.explicit_current = any(r.current and roles[i] is not DateRole.UNRESOLVED
                                   for i, r in enumerate(raws))

    # --- mentions ------------------------------------------------------------------------------
    for i, r in enumerate(raws):
        role, (c, cue, op) = roles[i], cls[i]
        bound = None
        period = r.period
        if role is DateRole.BOUND:
            bound = _bound(op, r.period)
            period = None
        elif role is DateRole.CURRENT:
            period = None
        elif r.current:                                # "now" as a comparison side or range end
            period = day(SNAPSHOT_DATE)
        problem = r.problem if (role is DateRole.UNRESOLVED or r.period is None) else None
        if problem is not None:
            period = None
        lim = limits_for(period, reference) if period else ()
        reading.mentions.append(TemporalMention(
            text=r.text, span=r.span, role=role, period=period, bound=bound,
            is_current=r.current and role in (DateRole.CURRENT, DateRole.COMPARE_FROM,
                                              DateRole.COMPARE_TO),
            cue=cue, problem=problem, limits=lim))
        if role is DateRole.UNRESOLVED:
            issues.append(Ambiguity(r.problem, _problem_detail(r), span=r.span))
        elif problem is not None:
            issues.append(Ambiguity(Issue.NON_REQUESTED_DATE_UNRESOLVED,
                                    f"{_problem_detail(r)}; it is a {role.value} date, which "
                                    "selects no date, so it is left unread and does not block",
                                    span=r.span, candidates=(problem.value,)))
    if reading.open_bound_index is not None:
        reading.open_bound = reading.mentions[reading.open_bound_index].bound
    reading.as_of_is_today = (reading.as_of_index is not None
                              and raws[reading.as_of_index].kind == "today"
                              and reading.as_of.granularity is G.DAY)
    return reading


def _bound(op, period):
    return Bound(operator=op,
                 anchor=period,
                 start={BoundOperator.AFTER: period.end + timedelta(days=1),
                        BoundOperator.SINCE: period.start}.get(op),
                 end={BoundOperator.BEFORE: period.start - timedelta(days=1),
                      BoundOperator.UNTIL: period.end}.get(op))


def _problem_detail(r):
    return {
        Issue.INVALID_CALENDAR_DATE: f"{r.text!r} is not a real calendar date",
        Issue.AMBIGUOUS_NUMERIC_DATE: f"{r.text!r} reads as day-month or month-day; both are valid",
        Issue.AMBIGUOUS_FINANCIAL_YEAR: f"{r.text!r} could be the financial year ending or "
                                        "starting in that year, or the calendar years",
        Issue.RELATIVE_DATE_UNSUPPORTED: f"{r.text!r} is not a date this parser resolves",
        Issue.DATE_RANGE_REVERSED: f"{r.text!r} runs backwards",
    }.get(r.problem, f"{r.text!r} is not supported" + (f" ({r.note})" if r.note else ""))


# "Since" wording that runs to the present: present or present-perfect, no past marker.
_PRESENT_AUX = re.compile(r"\b(?:has|have|is|are|do|does)\b|\w['’](?:s|ve)\s+(?:changed|been)\b", _I)
# S3 correction A (2026-12-23): the plain simple past of a change verb, with no auxiliary ("What
# changed since 2019?"), also runs to the present. "had", "did", "was" and "were" are past markers
# and keep the later side open.
_SIMPLE_PAST_CHANGE = re.compile(r"\b(?:changed|evolved|altered|shifted)\b", _I)
_PAST_MARK = re.compile(r"\b(?:had|was|were|did|then|used\s+to)\b", _I)
# Wording that names two sides. With only one side written, the other is missing, not implied.
_TWO_SIDED = re.compile(r"\b(?:compar(?:e|ed|ing|ison)|versus|vs\.?|v/s|contrast\w*|differ(?:s|ed)?|"
                        r"differences?\s+between)\b", _I)


def _present_since(text, raws, cls, as_of, bounds, currents):
    """Is this a present-oriented "since" question with one written side? ("What has changed
    since 2019?", "What changed since 2019?", "How have the rules changed since April 2021?").
    Not when the wording is
    past ("What had changed since 2019 ..."), names two sides ("Compare ... since 2019 with"),
    uses another bound word ("from", "after", "w.e.f."), or the side does not end before the
    snapshot (there would be nothing to compare it with)."""
    if as_of or currents or len(bounds) != 1:
        return False
    i = bounds[0]
    if cls[i][1] != "since" or raws[i].period is None or raws[i].period.end >= SNAPSHOT_DATE:
        return False
    return (bool(_PRESENT_AUX.search(text) or _SIMPLE_PAST_CHANGE.search(text))
            and not _PAST_MARK.search(text) and not _TWO_SIDED.search(text))


def _structure_change(text, reading, raws, cls, as_of, bounds, currents, issues):
    """A what-changed question with no paired comparison."""
    if (as_of or bounds) and len(as_of) + len(bounds) == 1 and _TWO_SIDED.search(text):
        # "Compare the 2019 rules with ...": the wording names two sides and only one is
        # written. It is neither a window nor an open bound: ask for the other side.
        i = (as_of + bounds)[0]
        issues.append(Ambiguity(Issue.COMPARISON_ENDPOINT_MISSING,
                                f"{raws[i].text!r} is one side of a comparison "
                                f"({_TWO_SIDED.search(text).group(0)!r}); the other side is not "
                                "written", span=raws[i].span))
        return
    if bounds and not as_of and len(bounds) == 1:
        i = bounds[0]
        reading.open_bound_index = i
        issues.append(Ambiguity(Issue.OPEN_ENDED_COMPARISON,
                                f"{raws[i].text!r} gives one side of the comparison; the other "
                                "is not stated and is not filled in", span=raws[i].span))
        return
    if len(as_of) == 1 and not bounds:
        i = as_of[0]
        reading.as_of, reading.as_of_index = raws[i].period, i
        _inferred(issues, raws, cls, i)
        return
    extra = as_of + bounds
    if len(extra) > 1:
        for i in extra:
            issues.append(Ambiguity(Issue.COMPARISON_ENDPOINT_MISSING,
                                    f"{raws[i].text!r}: the dates do not say which are the two "
                                    "sides of the comparison", span=raws[i].span))


def _structure_rule(reading, raws, cls, as_of, bounds, currents, issues):
    """A question about the rule on a date (current or point in time)."""
    for i in bounds:
        issues.append(Ambiguity(Issue.OPEN_BOUND_WITHOUT_COMPARISON,
                                f"{raws[i].text!r} bounds one side only; it does not name the date "
                                "to answer for", span=raws[i].span))
    if len(as_of) + len(currents) > 1:
        for i in as_of + currents:
            issues.append(Ambiguity(Issue.MULTIPLE_AS_OF_DATES,
                                    f"{raws[i].text!r} is one of several requested dates with no "
                                    "word saying how they relate", span=raws[i].span))
        return
    if len(as_of) == 1 and not bounds:
        i = as_of[0]
        reading.as_of, reading.as_of_index = raws[i].period, i
        _inferred(issues, raws, cls, i)


def _inferred(issues, raws, cls, i):
    if cls[i][0] == "none":
        issues.append(Ambiguity(Issue.DATE_ROLE_INFERRED,
                                f"{raws[i].text!r} has no word saying what it is for; it is the "
                                "only date, so it is read as the date asked about",
                                span=raws[i].span))
