"""Rule-based query understanding (Phase 5, S3; plan section 4.A).

    parse(question, reference_date=..., ui_date=None) -> ParsedQuery

No language model, network or system clock is involved. The same question, reference date, UI
date and corpus give the same result every time. The parser prepares a retrieval request; it
does not decide what is in force. The eligibility engine and the later stages do that.

**Intents** (`contracts.Intent`, the names already in the contract):

| intent | asked when |
|---|---|
| `relationship` | "which circular replaced X", "superseded by", "what replaced ..." |
| `what_changed` | "what changed", "difference between", "compare", "vs", "how has ... changed" |
| `point_in_time` | a requested date that is not the snapshot, or past tense with a UI date |
| `current` | "current", "now", "today", or a present-tense question with no date |

Two dates do not make a comparison: only wording does. "Under the circular issued in 2022,
what is the limit in 2024?" is a point-in-time question about 2024 that identifies a document by
its 2022 issue date. If the wording supports both `relationship` and `what_changed` strongly,
there is no plan: `intent_conflict` asks for clarification rather than choosing.

**Date precedence** (plan 4.A, as approved):

1. A requested date written in the question wins. If the UI date differs (lies outside the
   requested day or period), `ui_date_conflict` records both.
2. With no requested date, the UI date is used, except where the question explicitly asks for
   the current rule ("current", "now"): the text wins and the conflict is recorded.
   "today" is a requested day, the reference day (S3 review): read after the snapshot it is
   answered at the snapshot as `snapshot_bound`, with the `after_snapshot` limit attached.
3. Otherwise a current-rule question uses the snapshot, 12 September 2026. If the reference date
   is later, `current_after_snapshot` says that rules published after the snapshot are not held.
4. A past-tense question with no date and no UI date is not given one: `past_tense_without_date`.

A requested date after the snapshot is kept as written and flagged (`after_snapshot`, or
`future` when it is also after the reference date). It is never moved to the snapshot.

A question that needs clarification produces a plan with no date at all (S3 review): later
stages call `ParsedQuery.retrieval_plan()`, which refuses it.
"""
from __future__ import annotations

import json
import pathlib
import re
from datetime import date

from .contracts import (SNAPSHOT_DATE, Ambiguity, CompareAnchor, Comparison, ContractError,
                        DateGranularity, DateLimit, DateRole, DateSource, EndpointSegments,
                        EligibilityConfig, Intent, Issue, NamedParagraph, ParsedQuery,
                        ParseStatus, Period, Polarity, QueryPlan, ReferenceKind)
from . import query_dates as qd
from . import query_refs as qr

MAX_QUESTION_CHARS = 4000
_DEFAULT = object()

# ---------------------------------------------------------------------------------------------
# Intent wording
# ---------------------------------------------------------------------------------------------

_I = re.I
_REL_STRONG = [
    re.compile(r"\b(?:which|what)\b(?:\s+\w+){0,4}?\s+(?:replaced|superseded|supersedes|supersede|"
               r"repealed|substituted|withdrew|consolidated)\b", _I),
    re.compile(r"\b(?:replaced|superseded|superceded|repealed|substituted|withdrawn|consolidated)"
               r"\s+(?:by|into|in)\b", _I),
    re.compile(r"\b(?:successor|predecessor|replacement)\s+(?:of|to|for)\b", _I),
    re.compile(r"\bin\s+supers?[cs]ession\s+of\b", _I),
    re.compile(r"\bwhich\s+(?:circular|direction|directions|guideline|guidelines|notification|"
               r"master\s+\w+|document|instrument)\b.{0,80}?\b(?:replac|supers|repeal|withdr|"
               r"amend|modif|consolidat|substitut)\w*", _I),
]
_REL_WEAK = re.compile(r"\b(?:replace[sd]?|supers(?:ede|edes|eded|eding)|superceded|repeal(?:s|ed)?|"
                       r"supers?[cs]ession|withdrawn?)\b", _I)
_CHANGE_STRONG = [
    re.compile(r"\bwhat\s+(?:has\s+|have\s+|had\s+)?changed\b", _I),
    re.compile(r"\bhow\s+(?:has|have|did|does|do|is|are|was|were)\b.{0,80}?\b(?:chang\w*|differ\w*|"
               r"evolv\w*|compar\w*)", _I),
    re.compile(r"\b(?:differences?|differ(?:s|ed)?|compar(?:e|ed|ing|ison)|versus|vs\.?|v/s|contrast)\b", _I),
    re.compile(r"\bchanges?\b(?!\s+(?:in|of)\s+(?:control|name|ownership|management|registered|"
               r"auditors?|address|status|shareholding))", _I),
    re.compile(r"\b(?:then\s+and\s+now|before\s+and\s+after|timeline|history|evolution|"
               r"over\s+time|over\s+the\s+years)\b", _I),
]
_CHANGE_WEAK = [
    re.compile(r"\b(?:has|have|had|was|were|did|been)\b(?:\s+\w+){0,6}?\s+(?:amended|revised|modified|"
               r"updated|tightened|relaxed|raised|lowered|increased|reduced|changed)\b", _I),
    re.compile(r"\bwhen\s+(?:was|were|did|has|have)\b.{0,80}?\b(?:chang|rais|lower|increas|reduc|"
               r"amend|revis|tighten|relax|modif)\w*", _I),    re.compile(r"\b(?:go|goes|went|gone|going)\s+(?:up|down)\b|\b(?:rose|risen|fell|fallen)\b|"
               r"\bhow\s+much\b.{0,60}?\b(?:increas|decreas|rais|lower|reduc|chang)\w*", _I),
]
_PAST = re.compile(r"\b(?:was|were|had|used\s+to|did|earlier|previously|formerly|originally|"
                   r"back\s+then|at\s+that\s+time|at\s+the\s+time|then|in\s+the\s+past)\b", _I)
_CURRENT_WORD = re.compile(r"\b(?:current(?:ly)?|now|today(?:['’]s)?|present(?:ly)?|latest|"
                           r"at\s+present|as\s+it\s+stands|right\s+now)\b"
                           # S3 correction B: a financial term is not a time word.
                           r"(?!\s+(?:accounts?|assets?|liabilit(?:y|ies)|investments?|ratios?|"
                           r"deposits?|maturit(?:y|ies)|portion|tax(?:es)?|expenditure|income|"
                           r"value|market\s+price))", _I)
# S3 review, item 7. Three different requests, kept apart (see QueryPlan's docstring):
# identifying a replacement is the relationship intent and sets neither flag; asking whether RBI
# itself documented it sets `wants_official_link`; asking for a link or page sets
# `wants_source_link`. "replaced by" alone is the first kind.
_OFFICIAL = re.compile(
    r"\bofficially\b|"
    r"\bofficial\s+(?:replacement|successor|mapping|record|confirmation|position)\b|"
    r"\b(?:did|does|has|have)\s+(?:the\s+)?(?:rbi|reserve\s+bank(?:\s+of\s+india)?)\s+"
    r"(?:\w+\s+)?(?:name|state|say|list|document|declare|designate|specify|confirm|identify|"
    r"mention)\b|"
    r"\b(?:rbi|reserve\s+bank(?:\s+of\s+india)?)\s+(?:itself\s+)?(?:named|names|states|stated|"
    r"listed|lists|declared|designated|specified|confirmed|documented)\b|"
    r"\baccording\s+to\s+(?:the\s+)?(?:rbi|reserve\s+bank)\b|"
    r"\bexplicitly\s+(?:named|stated|listed|documented|mentioned|confirmed|designated|said)\b|"
    r"\brbi['’]s\s+own\b|\bwithdrawal\s+list\b", _I)
_SOURCE_LINK = re.compile(
    r"\b(?:links?|urls?|hyperlinks?|web\s*pages?|websites?)\b|"
    r"\bofficial\s+(?:source|page|document|text|website|copy)\b|"
    r"\bsource\s+(?:document|page|text|link)\b|"
    r"\bwhere\s+(?:can|do)\s+i\s+(?:find|read|see|get|download)\b", _I)


def _any(rxs, text):
    return next((m.group(0) for rx in rxs if (m := rx.search(text))), None)


# ---------------------------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------------------------

def parse(question, *, reference_date, ui_date=None, index=_DEFAULT, change_dates=None):
    """Read one question.

    - `reference_date` (required): the clock for "today", "last year" and for telling a date
      beyond the snapshot from a future one. Pass it; the parser never reads the system clock.
    - `ui_date`: the date selected in the interface, if any.
    - `index`: a `query_refs.ReferenceIndex`; by default the corpus's. `None` turns off
      resolution: references are still found, but none is matched to a document.
    - `change_dates`: days on which the eligible collection changes (see `load_change_dates`).
      When given, every requested multi-day period is split at them in `segmentation`.
    """
    for name, d in (("reference_date", reference_date), ("ui_date", ui_date)):
        if d is not None and type(d) is not date:
            raise ContractError(f"{name} must be a datetime.date, got {d!r}")
    if reference_date is None:
        raise ContractError("reference_date is required: the parser has no clock of its own")
    if index is _DEFAULT:
        index = qr.default_index()

    bad = _invalid(question)
    if bad:
        return ParsedQuery(question=question if isinstance(question, str) else "",
                           reference_date=reference_date, status=ParseStatus.INVALID_INPUT,
                           intent_candidates=(), ui_date=ui_date,
                           ambiguities=(Ambiguity(Issue.INVALID_INPUT, bad),))
    q = question
    issues = []

    # --- references, provisions, institutions -------------------------------------------------
    references, taken = qr.extract_references(q, index)
    provisions = qr.extract_provisions(q, taken)
    institutions = qr.extract_institutions(q)
    masked = taken + [p.span for p in provisions]

    named = []
    for r in references:
        if r.resolved and r.document_ids[0] not in named:
            named.append(r.document_ids[0])
        elif len(r.document_ids) > 1:
            issues.append(Ambiguity(Issue.TITLE_AMBIGUOUS if r.kind is ReferenceKind.TITLE
                                    else Issue.REFERENCE_AMBIGUOUS,
                                    f"{r.raw!r} matches {len(r.document_ids)} documents; none is chosen",
                                    span=r.span, candidates=tuple(map(str, r.document_ids))))
        elif index is not None and not r.document_ids:
            issues.append(Ambiguity(Issue.REFERENCE_NOT_IN_CORPUS,
                                    f"{r.raw!r} matches no document in the corpus", span=r.span))
    attach = named[0] if len(named) == 1 else None
    provisions = [type(p)(kind=p.kind, raw=p.raw, label=p.label, span=p.span, document_id=attach)
                  for p in provisions]
    if provisions and not named:
        issues.append(Ambiguity(Issue.PROVISION_WITHOUT_DOCUMENT,
                                "a provision is named but no document is identified, so it is "
                                "not attached to one", span=provisions[0].span))
    elif provisions and len(named) > 1:
        issues.append(Ambiguity(Issue.PROVISION_DOCUMENT_AMBIGUOUS,
                                "a provision is named with several documents; it is not attached "
                                "to any", span=provisions[0].span,
                                candidates=tuple(map(str, named))))

    # --- intent wording ---------------------------------------------------------------------
    rel = _any(_REL_STRONG, q)
    rel_weak = _REL_WEAK.search(q) if (references or re.search(
        r"\b(?:circular|directions?|guidelines?|notification|master)\b", q, _I)) else None
    chg = _any(_CHANGE_STRONG, q)
    chg_weak = _any(_CHANGE_WEAK, q)
    candidates = []
    if rel or rel_weak:
        candidates.append(Intent.RELATIONSHIP)
    if chg or (chg_weak and not (rel or rel_weak)):
        candidates.append(Intent.WHAT_CHANGED)
    conflict = bool(rel and chg)
    if conflict:
        issues.append(Ambiguity(Issue.INTENT_CONFLICT,
                                f"asks both which document replaced another ({rel!r}) and what "
                                f"changed ({chg!r})", candidates=("relationship", "what_changed")))
    elif Intent.RELATIONSHIP in candidates and Intent.WHAT_CHANGED in candidates:
        candidates.remove(Intent.WHAT_CHANGED if rel else Intent.RELATIONSHIP)
    change = candidates == [Intent.WHAT_CHANGED]

    # --- dates ----------------------------------------------------------------------------------
    raws = qd.extract(q, masked, reference=reference_date, change=change)
    reading = qd.interpret(q, raws, taken, change=change, reference=reference_date)
    issues += reading.issues

    if conflict:
        return _finish(q, reference_date, ui_date, None, (Intent.RELATIONSHIP, Intent.WHAT_CHANGED),
                       reading, references, provisions, institutions, issues, "", (), change_dates)

    current_word = bool(_CURRENT_WORD.search(_blank(q, masked))) or reading.explicit_current
    past = bool(_PAST.search(_blank(q, masked)))
    blocking_date = any(i.blocking for i in reading.issues)
    requested = [m for m in reading.mentions if m.role in (
        DateRole.AS_OF, DateRole.RANGE_START, DateRole.RANGE_END, DateRole.COMPARE_FROM,
        DateRole.COMPARE_TO, DateRole.BOUND)]
    unresolved_request = any(m.role is DateRole.UNRESOLVED for m in reading.mentions)

    plan_kw = dict(named_documents=tuple(named),
                   named_paragraphs=tuple(NamedParagraph(document_id=attach, para=p.label)
                                          for p in provisions if attach is not None),
                   references=tuple(r.normalised for r in references
                                    if r.kind in (ReferenceKind.RBI_REFERENCE,
                                                  ReferenceKind.DEPARTMENT_REFERENCE,
                                                  ReferenceKind.NOTIFICATION_REFERENCE)),
                   entity_types=tuple(dict.fromkeys(i.category.value for i in institutions
                                                    if i.polarity is Polarity.POSITIVE)),
                   wants_official_link=bool(_OFFICIAL.search(_blank(q, taken))),
                   wants_source_link=bool(_SOURCE_LINK.search(_blank(q, taken))))
    plan_kw["named_paragraphs"] = tuple(dict.fromkeys(plan_kw["named_paragraphs"]))

    limits, basis, ui_conflict, date_kw = [], "", False, {}

    # --- what changed -------------------------------------------------------------------------
    if change:
        intent = Intent.WHAT_CHANGED
        if reading.compare_from and reading.compare_to:
            cmp = _comparison(reading.compare_from, reading.compare_to)
            date_kw = dict(date_source=DateSource.EXPLICIT_TEXT, compare=cmp)
            for e in (reading.compare_from, reading.compare_to):
                limits += (_current_limits(reference_date) if e.is_current
                           else qd.limits_for(e.period, reference_date))
            basis = (f"explicit_text: compare {_describe(reading.compare_from)} with "
                     f"{_describe(reading.compare_to)}")
            if reading.compare_to.implied:
                basis = (f"explicit_text: from {_period_text(reading.compare_from.period)}; the to "
                         f"side is implied by present-tense 'since' wording and bounded at the "
                         f"snapshot {SNAPSHOT_DATE}, not supplied by the user")
            if cmp.to_snapshot_bound:
                basis += (f"; the to side 'today' is {cmp.to_requested_date}, after the snapshot: "
                          f"it is retrieved at {SNAPSHOT_DATE}, the latest text held, and is not "
                          f"verified for {cmp.to_requested_date}")
            ui_conflict = ui_date is not None and not any(
                e.period.start <= ui_date <= e.period.end
                for e in (reading.compare_from, reading.compare_to))
        elif reading.open_bound is not None:
            b = reading.open_bound
            side = _open_side(b)
            date_kw = dict(date_source=DateSource.EXPLICIT_TEXT,
                           compare=Comparison(anchor=CompareAnchor.DATES, open_ended=True, **side))
            limits += qd.limits_for(b.anchor, reference_date)
            basis = (f"explicit_text: one side only, {b.operator.value} {b.anchor.start}..{b.anchor.end} "
                     f"({'included' if b.inclusive else 'excluded'}); the other side is not stated")
            ui_conflict = ui_date is not None and not (
                (b.start is None or ui_date >= b.start) and (b.end is None or ui_date <= b.end))
        elif reading.as_of is not None:
            date_kw = _as_of_kw(reading.as_of, DateSource.EXPLICIT_TEXT)
            limits += qd.limits_for(reading.as_of, reference_date)
            basis = f"explicit_text: changes within {_period_text(reading.as_of)}"
            ui_conflict = ui_date is not None and not (
                reading.as_of.start <= ui_date <= reading.as_of.end)
        else:
            date_kw = dict(date_source=DateSource.NONE)
            doc_dates = [m for m in reading.mentions if m.role is DateRole.DOCUMENT_ISSUE]
            if len(named) >= 2 and not requested:
                date_kw["compare"] = Comparison(anchor=CompareAnchor.DOCUMENTS)
                basis = f"documents: compare {named[0]} with {named[1]}"
            elif blocking_date:
                basis = "none: the sides of the comparison cannot be settled; see ambiguities"
            else:
                basis = "none: no dates or documents to compare; timeline"
                if len(doc_dates) >= 2:
                    issues.append(Ambiguity(Issue.COMPARISON_DOCUMENTS_UNRESOLVED,
                                            "the two sides are documents named by their issue "
                                            "dates, which do not identify them",
                                            candidates=tuple(m.text for m in doc_dates)))
            if ui_date is not None and not blocking_date:
                issues.append(Ambiguity(Issue.UI_DATE_NOT_APPLICABLE,
                                        f"the UI date {ui_date} is one day; a what-changed question "
                                        "needs two sides, so it is not used"))

    # --- relationship ---------------------------------------------------------------------
    elif candidates == [Intent.RELATIONSHIP]:
        intent = Intent.RELATIONSHIP
        if reading.as_of is not None:
            _, date_kw, lim, basis = _requested_date(reading, reference_date)
            limits += lim
        else:
            date_kw = dict(date_source=DateSource.NONE)
            basis = "none: a relationship question needs no date"
            if ui_date is not None:
                issues.append(Ambiguity(Issue.UI_DATE_NOT_APPLICABLE,
                                        f"the UI date {ui_date} is not used: the relationship "
                                        "is looked up in the graph, not on a date"))

    # --- a rule on a date ----------------------------------------------------------------------
    else:
        if reading.as_of is not None:
            p = reading.as_of
            intent, date_kw, lim, basis = _requested_date(reading, reference_date)
            limits += lim
            ui_conflict = ui_date is not None and not p.start <= ui_date <= p.end
        elif requested or unresolved_request or blocking_date:
            intent = Intent.CURRENT if (current_word and not past and not requested) else Intent.POINT_IN_TIME
            date_kw = dict(date_source=DateSource.NONE)
            basis = "none: the question gives a date that cannot be used; see ambiguities"
        elif current_word:
            intent = Intent.CURRENT
            date_kw = dict(date_source=DateSource.DEFAULT_SNAPSHOT, as_of=SNAPSHOT_DATE,
                           date_granularity=DateGranularity.DAY)
            limits += _current_limits(reference_date)
            basis = f"default_snapshot: the question asks for the current rule; current means {SNAPSHOT_DATE}"
            ui_conflict = ui_date is not None and ui_date != SNAPSHOT_DATE
        elif ui_date is not None:
            intent = Intent.CURRENT if ui_date == SNAPSHOT_DATE else Intent.POINT_IN_TIME
            date_kw = dict(date_source=DateSource.UI, as_of=ui_date,
                           date_granularity=DateGranularity.DAY)
            limits += qd.limits_for(qd.day(ui_date), reference_date)
            basis = f"ui: the question gives no date; the UI date {ui_date} is used"
        elif past:
            intent = Intent.POINT_IN_TIME
            date_kw = dict(date_source=DateSource.NONE)
            issues.append(Ambiguity(Issue.PAST_TENSE_WITHOUT_DATE,
                                    "asks about an earlier rule without saying when; no date is "
                                    "assumed"))
            basis = "none: past tense with no date"
        else:
            intent = Intent.CURRENT
            date_kw = dict(date_source=DateSource.DEFAULT_SNAPSHOT, as_of=SNAPSHOT_DATE,
                           date_granularity=DateGranularity.DAY)
            limits += _current_limits(reference_date)
            basis = f"default_snapshot: no date in the question; current means {SNAPSHOT_DATE}"

    if any(a.blocking for a in issues) and (date_kw.get("date_source") not in (None, DateSource.NONE)
                                            or (date_kw.get("compare") and date_kw["compare"].has_dates)):
        # A question that needs clarification is not retrieved on any date (S3 review, item 1).
        # What was read stays in `temporal` and `date_basis`; the plan carries no date.
        basis = f"none: needs clarification; read but not used: {basis}"
        date_kw = dict(date_source=DateSource.NONE)
    if ui_conflict:
        issues.append(Ambiguity(Issue.UI_DATE_CONFLICT,
                                f"the UI date {ui_date} differs from the question's own date; the "
                                "question's date is used", candidates=(str(ui_date),)))
    plan = QueryPlan(intent=intent, plan_issues=tuple(dict.fromkeys(a.issue.value for a in issues)),
                     date_limits=tuple(dict.fromkeys(limits)), **date_kw, **plan_kw)
    return _finish(q, reference_date, ui_date, plan, (intent,), reading, references, provisions,
                   institutions, issues, basis, tuple(dict.fromkeys(limits)), change_dates,
                   ui_conflict)


def _finish(q, reference_date, ui_date, plan, candidates, reading, references, provisions,
            institutions, issues, basis, limits, change_dates, ui_conflict=False):
    issues = _dedupe(issues)
    if plan is not None and set(plan.plan_issues) != {a.issue.value for a in issues}:
        plan = QueryPlan(**{**{f: getattr(plan, f) for f in plan.__dataclass_fields__},
                            "plan_issues": tuple(dict.fromkeys(a.issue.value for a in issues))})
    status = ParseStatus.NEEDS_CLARIFICATION if any(a.blocking for a in issues) else ParseStatus.OK
    segs = _segments(plan, change_dates) if (plan is not None and change_dates is not None) else ()
    return ParsedQuery(question=q, reference_date=reference_date, status=status,
                       intent_candidates=tuple(candidates), plan=plan, ui_date=ui_date,
                       ui_conflict=ui_conflict, date_basis=basis or "none",
                       temporal=tuple(reading.mentions), date_limits=tuple(limits),
                       references=tuple(references), provisions=tuple(provisions),
                       institutions=tuple(institutions), ambiguities=tuple(issues),
                       segmentation=segs)


def _dedupe(issues):
    seen, out = set(), []
    for a in issues:
        key = (a.issue, a.span, a.detail)
        if key not in seen:
            seen.add(key)
            out.append(a)
    return out


def _invalid(question):
    if not isinstance(question, str):
        return f"the question must be text, got {type(question).__name__}"
    if not question.strip():
        return "the question is empty"
    if len(question) > MAX_QUESTION_CHARS:
        return f"the question is longer than {MAX_QUESTION_CHARS} characters"
    if not re.search(r"[A-Za-z]{2}", question):
        return "the question has no words"
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", question):
        return "the question holds control characters"
    return None


def _blank(text, spans):
    chars = list(text)
    for a, b in spans:
        for i in range(a, b):
            chars[i] = " "
    return "".join(chars)


def _as_of_kw(p, source):
    if p.granularity is DateGranularity.DAY:
        return dict(date_source=source, as_of=p.start, date_granularity=DateGranularity.DAY)
    return dict(date_source=source, as_of_window=(p.start, p.end), date_granularity=p.granularity)


def _comparison(a, b):
    def side(e, name):
        if e.period.granularity is DateGranularity.DAY:
            return {f"{name}_date": e.period.start}
        return {f"{name}_period": e.period}
    if b.is_today and b.period.start > SNAPSHOT_DATE:
        # Correction B: "today" as the later side, read after the snapshot, follows the
        # standalone "today" policy: retrieved at the snapshot, the requested day kept.
        return Comparison(anchor=CompareAnchor.DATES, **side(a, "from"), to_date=SNAPSHOT_DATE,
                          to_snapshot_bound=True, to_requested_date=b.period.start)
    return Comparison(anchor=CompareAnchor.DATES, **side(a, "from"), **side(b, "to"),
                      to_implied_present=b.implied)


def _requested_date(reading, reference_date):
    """(intent, plan date fields, limits, basis) for the one as-of date a question gives.

    - the snapshot day itself is `current`, from the text;
    - "today" read after the snapshot is `current` answered at the snapshot, with
      `snapshot_bound` and the requested day's `after_snapshot` (or `future`) limit attached:
      the evidence is the latest held, never verified for the day asked about;
    - any other date, including an explicit date after the snapshot, is kept as written."""
    p = reading.as_of
    said = reading.mentions[reading.as_of_index].text
    limits = list(qd.limits_for(p, reference_date))
    if reading.as_of_is_today and p.start > SNAPSHOT_DATE:
        return (Intent.CURRENT,
                dict(date_source=DateSource.SNAPSHOT_BOUND, as_of=SNAPSHOT_DATE,
                     date_granularity=DateGranularity.DAY),
                limits,
                f"snapshot_bound: {said!r} is {p.start}, after the snapshot {SNAPSHOT_DATE}; the "
                f"latest text held is used and is not verified for {p.start}")
    intent = (Intent.CURRENT if p.granularity is DateGranularity.DAY and p.start == SNAPSHOT_DATE
              else Intent.POINT_IN_TIME)
    return intent, _as_of_kw(p, DateSource.EXPLICIT_TEXT), limits, \
        f"explicit_text: {_period_text(p)} from {said!r}"


def _open_side(b):
    from .contracts import BoundOperator as Op
    if b.operator is Op.SINCE:
        return {"from_period" if b.anchor.granularity is not DateGranularity.DAY else "from_date":
                b.anchor if b.anchor.granularity is not DateGranularity.DAY else b.anchor.start}
    if b.operator is Op.UNTIL:
        return {"to_period" if b.anchor.granularity is not DateGranularity.DAY else "to_date":
                b.anchor if b.anchor.granularity is not DateGranularity.DAY else b.anchor.end}
    if b.operator is Op.AFTER:
        return {"from_date": b.start}
    return {"to_date": b.end}


def _current_limits(reference_date):
    return [DateLimit.CURRENT_AFTER_SNAPSHOT] if reference_date > SNAPSHOT_DATE else []


def _period_text(p):
    if p.granularity is DateGranularity.DAY:
        return f"day {p.start}"
    return f"{p.granularity.value} {p.start}..{p.end} (whole period)"


def _describe(e):
    return f"current ({SNAPSHOT_DATE})" if e.is_current else _period_text(e.period)


# ---------------------------------------------------------------------------------------------
# Segments (plan 4.A: "if the eligible set changes inside the window, the answer is split")
# ---------------------------------------------------------------------------------------------

def _segments(plan, change_dates):
    out = []
    if plan.as_of_window is not None:
        p = Period(*plan.as_of_window, plan.date_granularity)
        out.append(EndpointSegments(role=DateRole.AS_OF, segments=qd.segment_period(p, change_dates)))
    c = plan.compare
    if c is not None:
        for side, role in (("from", DateRole.COMPARE_FROM), ("to", DateRole.COMPARE_TO)):
            p = getattr(c, f"{side}_period")
            if p is not None:
                out.append(EndpointSegments(role=role, segments=qd.segment_period(p, change_dates)))
    return tuple(out)


def load_change_dates(config=EligibilityConfig.DATES_ONLY, root="."):
    """Every day on which a searchable entry starts or stops being eligible under `config`, read
    from `data/index/search_entries.jsonl`. Read only; used to mark periods the answer must
    split. The parser does not need it to run."""
    out = set()
    with pathlib.Path(root, "data/index/search_entries.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            for w in json.loads(line)["windows"]:
                if w["config"] != config.value:
                    continue
                for iv in w["intervals"]:
                    out.add(iv["valid_from"])
                    if iv.get("valid_until"):
                        out.add(iv["valid_until"])
    return frozenset(date.fromisoformat(d) for d in out)
