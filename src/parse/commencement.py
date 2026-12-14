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
"""
import re

from .extract_html import DATE_TEXT, parse_date
from .normalize import normalize_text

# Sentences that commence something.
COMMENCE = re.compile(
    r"(?:shall\s+)?(?:come|comes)\s+into\s+(?:force|effect|operation)"
    r"|shall\s+be\s+effective|shall\s+be\s+deemed\s+to\s+have\s+come\s+into\s+force"
    r"|with\s+effect\s+from|w\.e\.f\.?", re.I)

IMMEDIATE = re.compile(
    r"(?:come|comes)\s+into\s+(?:force|effect|operation)\s+immediately"
    r"|with\s+immediate\s+effect"
    r"|(?:come|comes)\s+into\s+(?:force|effect)\s+(?:on\s+)?(?:the\s+)?date\s+of\s+(?:its\s+)?issue",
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
    r"(?:come|comes)\s+into\s+(?:force|effect|operation)\s*(?:from|on)\s*(?:the\s+)?"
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


def find_commencement_sentence(paragraphs):
    """Prefer a sentence under a 'commencement' heading, else the first
    commencing sentence in the document. Returns (sentence, how_found)."""
    # 1. under an explicit heading
    for i, p in enumerate(paragraphs):
        txt = normalize_text(p.get("text", "") if isinstance(p, dict) else p)
        cls = p.get("cls") if isinstance(p, dict) else None
        if cls and "head" in cls and HEADING.search(txt):
            for q in paragraphs[i + 1: i + 8]:
                qt = normalize_text(q.get("text", "") if isinstance(q, dict) else q)
                qc = q.get("cls") if isinstance(q, dict) else None
                if qc and "head" in qc:
                    break
                for s in _split_sentences(qt):
                    if COMMENCE.search(s):
                        return s, "commencement_heading"
    # 2. anywhere
    for p in paragraphs:
        txt = normalize_text(p.get("text", "") if isinstance(p, dict) else p)
        for s in _split_sentences(txt):
            if COMMENCE.search(s):
                return s, "first_commencing_sentence"
    return None, "not_found"


def parse_commencement(paragraphs, issue_date, tier="A"):
    """Return the commencement structure for one document."""
    sentence, how = find_commencement_sentence(paragraphs)

    result = {
        "default": "issue_date",
        "default_effective_from": issue_date,
        "overrides": [],
        "sentence": sentence,
        "source": how,
        "commencement_overrides_unapplied": False,
    }
    if sentence is None:
        # No commencement clause at all: the rule takes effect on issue.
        result["source"] = "default_issue_date"
        return result

    # --- overrides first, so their dates are not mistaken for the default ---
    overrides = []
    for m in OVERRIDE.finditer(sentence):
        d = parse_date(m.group("date"))
        if not d:
            continue
        for n in _expand_paras(m.group("paras")):
            overrides.append({"para": n, "effective_from": d})
    # de-duplicate, keep first date seen for a paragraph
    seen, uniq = set(), []
    for o in overrides:
        if o["para"] in seen:
            continue
        seen.add(o["para"])
        uniq.append(o)
    overrides = sorted(uniq, key=lambda o: o["para"])

    # --- the default ---
    # Remove the override clauses before looking for the document-wide date,
    # otherwise "except for para 6 ... from November 1, 2025" is read as the
    # default for the whole instrument.
    trunk = OVERRIDE.sub(" ", sentence)
    trunk = re.split(r"(?i)\bexcept\b", trunk)[0]

    if IMMEDIATE.search(trunk):
        # HARD RULE: "immediately" resolves to the issue date, never null.
        result["default"] = "issue_date"
        result["default_effective_from"] = issue_date
    else:
        m = DEFAULT_DATED.search(trunk) or WEF_DATED.search(trunk)
        if m:
            d = parse_date(m.group("date"))
            if d:
                result["default"] = d
                result["default_effective_from"] = d

    # A commencement sentence that scopes itself to specific paragraphs but
    # that we could not parse into clean overrides is a KNOWN limitation, not a
    # document without overrides. Doc 229 reads "...norms referred to in
    # paragraphs 2(1) and 2(6) above shall come into effect immediately, those
    # referred to in other paragraphs shall be deemed to have come into force
    # retrospectively with effect from January 31, 1998" -- compound paragraph
    # references like 2(1), and a RETROSPECTIVE date. Flagged, never guessed.
    if not overrides and PARA_SCOPED.search(sentence):
        result["commencement_complex"] = True
        result["complex_reason"] = "paragraph-scoped commencement not parsed to overrides"
    if RETROSPECTIVE.search(sentence):
        result["retrospective"] = True
        # A retrospective clause carries the date the rule reaches BACK to.
        # It must be captured, not merely flagged: this is the
        # effective-before-issue case CLAUDE.md s9 warns about, and without the
        # date there is nothing to answer a point-in-time question with.
        m = WEF_DATED.search(sentence) or DEFAULT_DATED.search(sentence)
        if m:
            d = parse_date(m.group("date"))
            if d:
                result["retrospective_effective_from"] = d
                if result["default_effective_from"] is None:
                    result["default_effective_from"] = d
                    result["default"] = d
                    result["source"] += "+retrospective"

    if tier != "A" and overrides:
        # Cannot attach an override to a paragraph we cannot delimit.
        result["commencement_overrides_unapplied"] = True
        result["overrides_detected"] = overrides
        result["overrides"] = []
    else:
        result["overrides"] = overrides
    return result
