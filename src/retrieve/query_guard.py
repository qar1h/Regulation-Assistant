"""A guard round the question parser: a comparison period that was not read whole selects no date (C109).

`query_parser.parse` reads two days, months, years or financial years, and one range. It has no plan for "July to September 2021
against July to September 2023". Most such questions already came back as `needs_clarification`, but some came back `ok` with a
date that nobody asked for: "1 July to 30 September 2021" lost its first half and became 30 September; "July, August and
September 2021" compared August with September; "July to September of 2021 and May 2023" became May 2023 alone.

`parse` here calls the parser, which is frozen and unchanged, and then asks one question of a comparison: **is every period in it
accounted for?** If not, the result is `needs_clarification` with `unsupported_date_expression`, the plan has no date, and no
mention keeps a period, so `retrieval_plan()` refuses it. Nothing is guessed, and no support for several ranges is added.

A comparison is stopped when

1. one side was given to two different dates (the parser keeps the last one);
2. a piece of a date was left unread and is joined to another date: "1 July to ...", "July/...", "07/2021", "July to September of 2021";
3. a length of time is tied to a date: "the three months from July 2021", "July 2021 plus the two following months";
4. a quarter, a half year or a season stands on one side;
5. the parser stopped it already, for another stated reason, and it holds a range beside another date: the reason is corrected.

Everything else is returned exactly as the parser made it, the same object. Questions that compare nothing are not looked at.

    python -m tests.test_query_guard
"""
import re
from dataclasses import replace

from src.retrieve import query_dates as qd
from src.retrieve import query_parser as qp
from src.retrieve.contracts import (REQUESTED_ROLES, Ambiguity, DateGranularity, DateRole, DateSource, Intent, Issue, ParseStatus,
                                    TemporalMention)

GUARD_VERSION = "s3-comparison-guard-1"
_I = re.I
_YEAR = r"(?:19|20)\d{2}"
_FULL = r"(?:January|February|April|June|July|August|September|October|November|December)"
_SHORT = r"(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\b\.?"
# "may" and "march" are also verbs: only with a capital letter, and never as the first word.
_MONTH = rf"(?:(?i:{_FULL}|{_SHORT})|(?<=[\w,(\-–/] )(?:May|March)|(?<=[\-–/(])(?:May|March))"
_LEFT = re.compile(rf"(?:\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?)?(?<![A-Za-z]){_MONTH}(?![a-z])(?:\s+\d{{1,2}}(?:st|nd|rd|th)?\b(?!\s*(?:per|%)))?(?:\s?['’]\d{{2}}\b)?")
_NUMERIC = re.compile(rf"(?<![\w/.\-])(?:0?[1-9]|1[0-2])/{_YEAR}(?![\w/\-])|(?<![\w/.\-]){_YEAR}-(?:0[1-9]|1[0-2])(?![\w/\-])")
_NUMBERED = re.compile(r"\b(?:no|nos|number|circular|notification)\.?\s*$", _I)
_N = r"(?:\d{1,2}|two|three|four|five|six|seven|eight|nine|ten|eleven|few|several)"
_TAIL = r"(?:the\s+)?(?:(?:end|start|beginning|month|months|period|quarter|half[- ]year)\s+(?:of|from|ended|ending)\s+)?(?:the\s+)?(?:in\s+|on\s+|of\s+|from\s+)?"
_RANGE = r"(?:to|until|till|thru|through|up\s?to(?:\s+and\s+including)?|-|–|—|~|/|\.{2,}|…)"
_JOIN = re.compile(rf"^\s*[,(]?\s*(?:{_RANGE}|,|and|&|or|plus|vs\.?|versus|v/s|with|against|as\s+against|compared\s+(?:to|with|against))\s*{_TAIL}$", _I)
_RANGE_JOIN = re.compile(rf"^\s*[,(]?\s*{_RANGE}\s*{_TAIL}$", _I)
_VERSUS = re.compile(rf"^\s*,?\s*(?:and|to|vs\.?|versus|v/s|with|against|as\s+against|compared\s+(?:to|with|against)|from)\s*(?:that\s+)?(?:of\s+|in\s+|for\s+)?"
                     rf"(?:the\s+)?(?:(?:quarter|half[- ]year|{_N}\s+months|period)\s+(?:ended|ending)\s+)?(?:in\s+|on\s+)?$", _I)
_OF_YEAR = re.compile(rf"^\s*(?:quarter\s+|period\s+|months\s+)?(?:of|in|,)?\s*(?:the\s+year\s+)?{_YEAR}\b", _I)
_LENGTH_BEFORE = re.compile(rf"\b(?:{_N}[\s-]+months?|quarter|half[- ]year)\s+(?:from|to|until|till|up\s?to|ended|ending|starting|beginning|commencing|after|before|"
                            rf"following|preceding|since|through)\s+(?:the\s+)?(?:(?:end|start|beginning|month)\s+of\s+)?$", _I)
_LENGTH_AFTER = re.compile(rf"^\s*,?\s*(?:plus|and|with|&)\s+the\s+(?:(?:following|next|subsequent|succeeding|previous|preceding)\s+)?{_N}\s+"
                           rf"(?:(?:following|next|subsequent|succeeding|previous|preceding)\s+)?months?\b", _I)
_SEASON = re.compile(rf"\b(?:spring|summer|autumn|winter|monsoon|JFM|AMJ|JAS|OND)\s+(?:months\s+|season\s+)?(?:of\s+|in\s+)?(?:the\s+year\s+)?{_YEAR}\b", _I)
_PERIOD_ENDED = re.compile(rf"\b(?:quarter|half[- ]year|half|{_N}[\s-]+months?)\s+(?:ended|ending|ends|end)\s*(?:on\s+|in\s+)?$", _I)
_SUPPORTED = "two days, two months, two calendar years or two financial years"
_WRONG_REASONS = frozenset({Issue.MULTIPLE_AS_OF_DATES, Issue.COMPARISON_ENDPOINT_MISSING, Issue.COMPARISON_PERIODS_OVERLAP, Issue.DATE_RANGE_REVERSED})
_IDENTIFIES = frozenset({DateRole.DOCUMENT_ISSUE, DateRole.REFERENCE_DATE})


def is_comparison(parsed):
    return (Intent.WHAT_CHANGED in parsed.intent_candidates or bool(qd._TWO_SIDED.search(parsed.question))
            or any(m.role in (DateRole.COMPARE_FROM, DateRole.COMPARE_TO) for m in parsed.temporal))


def _pieces(q, parsed):
    """[(start, end, mention or None)]: what the parser read, and the pieces of a date that it left."""
    read = [(*m.span, m) for m in parsed.temporal]
    blank = qp._blank(q, [m.span for m in parsed.temporal] + [r.span for r in parsed.references] + [p.span for p in parsed.provisions])
    left = [(m.start(), m.end(), None) for m in _LEFT.finditer(blank)]
    left += [(m.start(), m.end(), None) for m in _NUMERIC.finditer(blank) if not _NUMBERED.search(blank[:m.start()])]
    return sorted(read + left, key=lambda x: (x[0], x[1]))


def unread(parsed):
    """[(what is wrong, the words)] for a comparison whose periods are not all accounted for."""
    q, out = parsed.question, []
    ps = [p for p in _pieces(q, parsed) if p[2] is None or p[2].role not in _IDENTIFIES]
    asked = [p for p in ps if p[2] is None or p[2].role in REQUESTED_ROLES or p[2].role is DateRole.UNRESOLVED]
    for role in (DateRole.COMPARE_FROM, DateRole.COMPARE_TO, DateRole.RANGE_START, DateRole.RANGE_END):
        of = [p for p in ps if p[2] is not None and p[2].role is role]
        if len(of) > 1:
            out.append(("one side was read as several dates", q[of[0][0]:of[-1][1]]))
    for a, b in zip(ps, ps[1:]):
        between = q[a[1]:b[0]]
        if (a[2] is None or b[2] is None) and _JOIN.match(between):
            out.append(("a part of a period could not be read", q[a[0]:b[1]]))
        ended = [x for x in (a, b) if x[2] is not None and x[2].role is DateRole.SUBJECT_PERIOD and _PERIOD_ENDED.search(q[:x[0]])]
        if ended and _VERSUS.match(between):
            out.append(("a quarter, half year or number of months is one side", q[a[0]:b[1]]))
    for a, b, m in ps:
        if m is None and (_NUMERIC.fullmatch(q[a:b]) or _OF_YEAR.match(q[b:]) or re.search(r"['’]\d{2}$", q[a:b])):
            out.append(("a part of a period could not be read", q[a:b]))
    for a, b, m in asked:
        x, y = _LENGTH_BEFORE.search(q[:a]), _LENGTH_AFTER.match(q[b:])
        if x or y:
            out.append(("a length of time is tied to a date", q[x.start() if x else a:b + (y.end() if y else 0)]))
    out += [("a season is no fixed period", m[0]) for m in _SEASON.finditer(q)]
    if parsed.status is not ParseStatus.OK and not out:
        dated = [p for p in asked if p[2] is not None and p[2].role is not DateRole.CURRENT]
        ranges = [(a, b) for a, b in zip(dated, dated[1:]) if _RANGE_JOIN.match(q[a[1]:b[0]])]
        wide = [p for p in dated if p[2].period is not None and p[2].period.granularity is DateGranularity.RANGE]
        if (ranges and len(dated) > 2) or (wide and len(dated) > 1):
            a, b = ranges[0] if ranges else (wide[0], wide[0])
            out.append(("a range of months or days is one side", q[a[0]:b[1]]))
    return list(dict.fromkeys(out))


def stop(parsed, found):
    """The same question as a request for clarification: no date in the plan, and none in the mentions."""
    q = parsed.question
    issues = [a for a in parsed.ambiguities if a.issue not in _WRONG_REASONS and a.issue not in (
        Issue.DATE_ROLE_INFERRED, Issue.IMPLIED_PRESENT_ENDPOINT, Issue.COMPARISON_REORDERED, Issue.OPEN_ENDED_COMPARISON, Issue.UI_DATE_CONFLICT)]
    for why, words in found:
        at = q.find(words)
        issues.append(Ambiguity(Issue.UNSUPPORTED_DATE_EXPRESSION,
                                f"{why}: {words.strip()!r}. No date was taken from the question. A comparison can be asked between {_SUPPORTED}",
                                span=(at, at + len(words))))
    mentions = tuple(TemporalMention(text=m.text, span=m.span, role=DateRole.UNRESOLVED, cue=m.cue, problem=Issue.UNSUPPORTED_DATE_EXPRESSION)
                     if m.role in REQUESTED_ROLES and m.role is not DateRole.CURRENT else m for m in parsed.temporal)
    plan = replace(parsed.plan, date_source=DateSource.NONE, as_of=None, as_of_window=None, date_granularity=None, compare=None, date_limits=(),
                   plan_issues=tuple(dict.fromkeys(a.issue.value for a in issues)))
    return replace(parsed, status=ParseStatus.NEEDS_CLARIFICATION, plan=plan, ambiguities=tuple(issues), temporal=mentions, date_limits=(),
                   segmentation=(), ui_conflict=False, date_basis="none: a period of the comparison could not be read whole; see ambiguities")


def guard(parsed):
    if parsed.plan is None or not is_comparison(parsed):
        return parsed
    found = unread(parsed)
    return stop(parsed, found) if found else parsed


def parse(question, **kw):
    """`query_parser.parse`, guarded. The only parser that the revision-2 retriever takes questions from."""
    return guard(qp.parse(question, **kw))
