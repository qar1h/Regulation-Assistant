"""Commencement parser -- its own component, deliberately.

Effective dates in RBI Directions are POINTERS, not dates sitting near the text
they govern. 12848 states all three of its effective dates in one sentence
under "2. Short title and commencement":

    "ii. These Directions shall come into force immediately except for para 6,
     which shall come into effect from November 1, 2025, and para 17, which
     shall come into effect from June 15, 2025."

para 6's date sits 23 paragraphs away from para 6. Attaching dates by
proximity gets this wrong, so proximity is never used: only the commencement
sentence assigns dates.

Output:
    {
      "default": "issue_date",              # or an ISO date
      "default_effective_from": "2025-05-08",
      "overrides": [
        {"para": 6,  "effective_from": "2025-11-01"},
        {"para": 17, "effective_from": "2025-06-15"}
      ],
      "sentence": "...",
      "source": "commencement_clause"
    }

Two hard rules:
  - "come into force immediately" / "with immediate effect" resolves to
    issue_date. NEVER null.
  - Tier B documents (no clause boundaries) get the default only, plus
    commencement_overrides_unapplied=True, because there is no reliable way to
    attach an override to a paragraph we cannot delimit.

### Only the instrument's OWN commencement counts

"With effect from <date>" is everywhere in these documents and is usually about
one provision, another law, or history. Taking the first one found gave doc
9913 a commencement of 2007-09-01, from a sentence on corporate-bond reporting
(corrections.md C16). A sentence now has to be about the instrument itself --
"These Directions shall come into force ...", "... stand amended with immediate
effect". Everything else dated is kept in `dated_mentions`, as evidence that
was NOT applied.

`effective_date_status` says how default_effective_from is known:

    stated                    the instrument says so
    assumed_issue_date        it says nothing; the issue date is OUR default
    restated                  a Master Circular reprinting older Directions.
                              The commencement printed in it belongs to those
                              (-> restated_effective_from), not to the circular
    multiple                  it states more than one date (-> stated_dates)
    unparsed_clause           it has a commencement clause we cannot resolve
    publication_date_unknown  effective on website publication; that date is
                              not on the page
    issue_date_unknown        resolves to the issue date, which the page lacks

Only `stated` establishes the date. For every other status
default_effective_from is the issue date as a working default, or null.
"""
import re

from .extract_html import DATE_TEXT, parse_date
from .normalize import normalize_text

# Sentences that commence something.
COMMENCE = re.compile(
    r"(?:shall\s+)?(?:come|comes)\s+into\s+(?:force|effect|operation)"
    r"|shall\s+be\s+effective|shall\s+be\s+deemed\s+to\s+have\s+come\s+into\s+force"
    r"|with\s+effect\s+from|w\.e\.f\.?", re.I)

# The sentence is about this instrument as a whole.
_SUBJECT = (r"(?:these|this|the\s+(?:above|said|revised|amended|aforesaid|pca))\s+"
            r"(?:[\w\-]+\s+){0,3}?"
            r"(?:directions?|instructions?|guidelines|circular|notification|regulations"
            r"|framework|provisions|norms|changes?|modifications?)\b")
# "the instructions contained in this circular shall be applicable to the
# 'existing customers availing fresh loans' and to 'new customers getting
# onboarded', from the date of this circular" (12382, corrections.md C31). The
# words between "applicable to" and "from" name WHO it applies to, so the
# adjacent form below never matched it. The date of the circular is the issue
# date, so it resolves as "immediate".
_APPLIES_FROM_ISSUE = (r"(?:be|is|are)\s+applicable\s+to\s+[^;.]{0,120}?,?\s+from\s+the\s+"
                       r"date\s+of\s+(?:(?:its\s+)?issue|this\s+circular)")
_IN_FORCE = (r"(?:(?:come|comes|came)\s+into\s+(?:force|effect|operation)"
             r"|(?:be|is|are)\s+(?:effective|applicable|operative)\s+"
             r"(?:from|on|with|retrospectively|immediately)"
             r"|" + _APPLIES_FROM_ISSUE + ")")
INSTRUMENT = re.compile(
    rf"\b{_SUBJECT}[^;]{{0,160}}?\b{_IN_FORCE}"
    r"|\bthey\s+shall\s+come\s+into\s+force"
    r"|\bdirections\s+contained\s+above\s+are\s+applicable\s+with"
    r"|\b(?:stands?|be)\s+amended\s*,?\s+with\s+(?:immediate\s+effect|effect\s+from)"
    r"|\bshall\s*,\s+with\s+immediate\s+effect\s*,\s+be\s+amended"
    r"|\bthe\s+guidelines\s+shall\s+come\s+into\s+(?:force|effect)"
    r"|\bcomply\s+with\s+all\s+elements\s+of\s+the\s+revised\s+framework\s+with\s+effect"
    r"|\bit\s+has\s+(?:now\s+)?been\s+decided\b[^;]{0,160}?with\s+immediate\s+effect"
    r"|\bmakes\s+the\s+following\s+amendments\b[^;]{0,60}with\s+immediate\s+effect",
    re.I)
ON_PUBLICATION = re.compile(r"(?i)\bplaced\s+on\s+the\s+(?:official\s+)?website")

IMMEDIATE = re.compile(
    r"(?:come|comes)\s+into\s+(?:force|effect|operation)\s+immediately"
    r"|with\s+immediate\s+effect"
    r"|(?:(?:come|comes)\s+into\s+(?:force|effect)|(?:be|is|are)\s+(?:effective|applicable))"
    r"\s+(?:(?:on|from)\s+)?(?:the\s+)?date\s+of\s+(?:(?:its\s+)?issue|this\s+circular)"
    r"|" + _APPLIES_FROM_ISSUE,
    re.I)

# "except for para 6, which shall come into effect from November 1, 2025"
# "and para 17, which shall come into effect from June 15, 2025"
OVERRIDE = re.compile(
    r"(?:para(?:graph)?s?\.?\s*)(?P<paras>\d{1,3}(?:\s*(?:,|and|&|to|-)\s*\d{1,3})*)"
    r"[^.;]{0,120}?"
    r"(?:come\s+into\s+(?:force|effect)|shall\s+be\s+effective|effective)"
    r"\s*(?:from|on)?\s*"
    r"(?P<date>" + DATE_TEXT.pattern.strip("()") + r")", re.I)

# "These Directions shall come into force on April 1, 2022"
DEFAULT_DATED = re.compile(
    r"(?:(?:come|comes)\s+into\s+(?:force|effect|operation)"
    r"|(?:be|is|are)\s+(?:effective|applicable|operative))\s*(?:from|on)\s*(?:the\s+)?"
    r"(?P<date>" + DATE_TEXT.pattern.strip("()") + r")", re.I)

WEF_DATED = re.compile(
    r"with\s+effect\s+from\s+(?:the\s+)?(?P<date>" + DATE_TEXT.pattern.strip("()") + r")",
    re.I)

HEADING = re.compile(r"(?i)commencement|short\s+title")

# A commencement sentence that scopes itself to particular paragraphs, in any
# notation -- "para 6", "paragraphs 2(1) and 2(6)", "other paragraphs".
PARA_SCOPED = re.compile(r"(?i)\bpara(?:graph)?s?\b")
RETROSPECTIVE = re.compile(r"(?i)retrospectiv|deemed\s+to\s+have\s+come\s+into\s+force")


def _split_sentences(text):
    return re.split(r"(?<=[.;])\s+", text)


def _expand_paras(spec):
    """'6', '6 and 17', '6, 7 and 8', '6 to 8' -> [6], [6,17], [6,7,8]."""
    spec = spec.strip()
    m = re.fullmatch(r"(\d{1,3})\s*(?:to|-)\s*(\d{1,3})", spec)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return list(range(a, b + 1)) if a <= b else [a, b]
    return [int(n) for n in re.findall(r"\d{1,3}", spec)]


def _scan(paragraphs):
    """Sort every effect-related sentence into (statements, mentions).

    statements  [(sentence, how)] about this instrument; those under a
                "commencement" heading first
    mentions    [{date, sentence}] dated, but about something else
    """
    headed, general, mentions, left = [], [], [], 0
    for p in paragraphs:
        is_dict = isinstance(p, dict)
        txt = normalize_text(p.get("text", "") if is_dict else p)
        cls = p.get("cls") if is_dict else None
        if cls and "head" in cls:
            left = 7 if HEADING.search(txt) else 0      # paragraphs still "under" it
            continue
        for s in _split_sentences(txt):
            if left and COMMENCE.search(s):
                headed.append((s, "commencement_heading"))
            elif INSTRUMENT.search(s) or RETROSPECTIVE.search(s) and COMMENCE.search(s):
                general.append((s, "instrument_sentence"))
            else:
                for m in (*WEF_DATED.finditer(s), *DEFAULT_DATED.finditer(s)):
                    d = parse_date(m.group("date"))
                    if d:
                        mentions.append({"date": d, "sentence": s[:300]})
        left = max(0, left - 1)
    return headed, general, mentions


def _trunk(sentence):
    """The sentence without its override clauses, so "except for para 6 ...
    from November 1, 2025" is not read as the whole instrument's date."""
    return re.split(r"(?i)\bexcept\s+for\b", OVERRIDE.sub(" ", sentence))[0]


def _resolve(sentence):
    """"immediate", an ISO date, "publication", or None if it cannot be read."""
    trunk = _trunk(sentence)
    if IMMEDIATE.search(trunk):
        return "immediate"
    if ON_PUBLICATION.search(trunk):
        return "publication"
    m = DEFAULT_DATED.search(trunk) or WEF_DATED.search(trunk)
    return parse_date(m.group("date")) if m else None


def parse_commencement(paragraphs, issue_date, tier="A", restates=False):
    """Return the commencement structure for one document.

    `restates`: the document is a consolidation reprinting other instruments.
    """
    headed, general, mentions = _scan(paragraphs)
    statements = headed or general
    sentence, how = statements[0] if statements else (None, "default_issue_date")

    result = {
        "default": "issue_date",
        "default_effective_from": issue_date,
        "effective_date_status": "assumed_issue_date",
        "overrides": [],
        "sentence": sentence,
        "source": how,
        "commencement_overrides_unapplied": False,
        "dated_mentions": mentions,
    }
    if sentence is None:
        # No commencement clause of its own: the issue date is our default,
        # and the status says that it is only that.
        if issue_date is None:
            result["effective_date_status"] = "issue_date_unknown"
        return result

    if restates:
        dates = sorted({d for d in (_resolve(s) for s, _ in statements)
                        if d and d[0].isdigit()})
        result["effective_date_status"] = "restated"
        result["restated_effective_from"] = dates[0] if len(dates) == 1 else None
        if len(dates) > 1:
            result["stated_dates"] = dates
        return result

    # --- overrides first, so their dates are not mistaken for the default ---
    overrides = {}
    for m in OVERRIDE.finditer(sentence):
        d = parse_date(m.group("date"))
        for n in _expand_paras(m.group("paras")) if d else ():
            overrides.setdefault(n, d)
    overrides = [{"para": n, "effective_from": d} for n, d in sorted(overrides.items())]

    # --- the default ---
    # HARD RULE: "immediately" resolves to the issue date.
    resolved = [_resolve(s) for s, _ in statements]
    dates = {issue_date or "issue_date" if r == "immediate" else r
             for r in resolved if r}
    first = resolved[0]
    if len(dates) > 1:
        # Several instrument-level dates: different changes in one circular
        # commence separately. Picking one would misstate the others.
        result["effective_date_status"] = "multiple"
        result["stated_dates"] = sorted(dates)
    elif not dates:
        result["effective_date_status"] = "unparsed_clause"
    elif "publication" in dates:
        result["effective_date_status"] = "publication_date_unknown"
    elif "immediate" in resolved:
        result["effective_date_status"] = "stated" if issue_date else "issue_date_unknown"
    else:
        result["default"] = result["default_effective_from"] = dates.pop()
        result["effective_date_status"] = "stated"

    # A commencement sentence that scopes itself to specific paragraphs but
    # that we could not parse into clean overrides is a KNOWN limitation, not a
    # document without overrides. Doc 229 reads "...norms referred to in
    # paragraphs 2(1) and 2(6) above shall come into effect immediately, those
    # referred to in other paragraphs shall be deemed to have come into force
    # retrospectively with effect from January 31, 1998" -- compound paragraph
    # references like 2(1), and a RETROSPECTIVE date. Flagged, never guessed.
    # Also flagged: a separate sentence giving one paragraph its own start date
    # (12179: "... given vide para 3.1(d) of the Annex shall come into effect
    # from April 01, 2022").
    own = re.split(r"(?i)\bas\s+follows\b", sentence)[0]   # not what it amends
    scoped = (re.search(r"(?i)\b(?:except|other\s+than|subject\s+to)\b", own)
              or PARA_SCOPED.search(own)
              or any(PARA_SCOPED.search(m["sentence"]) and DEFAULT_DATED.search(m["sentence"])
                     for m in mentions))
    if scoped and not overrides:
        result["commencement_complex"] = True
        result["complex_reason"] = "scoped commencement not parsed to overrides"
    if RETROSPECTIVE.search(sentence):
        result["retrospective"] = True
        # A retrospective clause carries the date the rule reaches BACK to.
        # It must be captured, not merely flagged: this is the
        # effective-before-issue case CLAUDE.md s9 warns about, and without the
        # date there is nothing to answer a point-in-time question with.
        m = WEF_DATED.search(sentence) or DEFAULT_DATED.search(sentence)
        d = parse_date(m.group("date")) if m else None
        if d:
            result["retrospective_effective_from"] = d
            if first == "immediate" and d not in dates:
                # One sentence, two dates (doc 229): both are real.
                result["effective_date_status"] = "multiple"
                result["stated_dates"] = sorted({issue_date or "issue_date", d})
            if result["default_effective_from"] is None:
                result["default"] = result["default_effective_from"] = d
                result["source"] += "+retrospective"

    if tier != "A" and overrides:
        # Cannot attach an override to a paragraph we cannot delimit.
        result["commencement_overrides_unapplied"] = True
        result["overrides_detected"] = overrides
    else:
        result["overrides"] = overrides
    return result
