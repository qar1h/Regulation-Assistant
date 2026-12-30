"""S8-B r7.2: is a part that the model calls unanswered really open? (C104, `OPEN_PARTS_VERSION`)

    result, why = judge(ev, line, items, cells, facts)     # ESTABLISHED, OPEN or NOT_DETERMINED

The model may name open parts. r7 dropped such a line only when one claim had all its words, so an answer in other words was
called open, and a real gap with familiar words could be dropped. Here a line is first read for the *kind* of information it
asks for (`KINDS`); what is left are the words for the thing it is about.

**ESTABLISHED** needs all of this, for every asked period and group that the line can mean:

- a shown claim without a condition, for that group and the whole of that period, cites a passage;
- the same information of that kind (the same figure, the same portal, the same basis, the same event from which a period runs) stands in the claim and in the passage;
- the part of the sentence that holds it speaks of the thing the line is about, in the claim and in the passage;
- a line with no word for the thing counts only as "the later deadline" of a question with one such request;
- "later", "higher" and the like: a second figure of the same unit, marked in the passage as an alternative for the same thing;
- no exception, condition, permission or deduction of the passage is missing from the claims. For a calculation or for conditions, no
  sentence of the passage at all may be missing.

For a question about records, a record has to state the replacement or the withdrawal, and its date if the date is asked for.

**OPEN**: no shown claim gives that kind of information about that thing. **NOT_DETERMINED**: everything else.

A quoted passage never counts. Shared words or figures alone never establish anything. **Limits.** The kinds are lists of words, and
"about the same thing" is a comparison of words. A line in unusual words ends as `not_determined`, which is the careful side.
"""
import re

from src.generate import answer_build as AB
from src.generate import claim_check3 as C3
from src.retrieve.query_refs import extract_institutions

OPEN_PARTS_VERSION = "s8-open-parts-1"
ESTABLISHED, OPEN, NOT_DETERMINED = "established", "open", "not_determined"
C2, CC = C3.C2, C3.CC
_i = lambda p: re.compile(p, re.I)

# kind: the words of a line that ask for it. The order matters: "time limit" is no limit of an amount
KINDS = {
    "runs_from": _i(r"\b(?:start(?:ing|s|ed)?|begin(?:s|ning)?|beg[au]n)\b[^.;,]{0,40}?\bperiods?\b|\bperiods?\b[^.;,]{0,25}?\b(?:start(?:s|ed)?|begins?|beg[au]n|runs?|ran)\b"),
    "start": _i(r"\b(?:start(?:ing)?|commencement|effective)\s+dates?\b|\bdates?\s+of\s+(?:commencement|effect)\b|\b(?:into\s+force|take\s+effect)\b"),
    "time": _i(r"\b(?:deadlines?|time[- ]limits?|time[- ]frames?|due\s+dates?|by\s+when|how\s+(?:soon|long)|periods?)\b"),
    "frequency": _i(r"\b(?:frequency|how\s+often|intervals?|periodicity)\b"),
    "basis": _i(r"\b(?:calculat\w*|comput\w*|basis|measured|counted|counts?|denominator|numerator)\b"),
    "amount": _i(r"\b(?:amounts?|limits?|ceilings?|caps?|minimum|maximum|floors?|thresholds?|percentages?|ratios?|rates?|how\s+(?:much|many)|figures?|levels?)\b"),
    "channel": _i(r"\b(?:channels?|portals?|gateways?|mode\s+of|medium|platforms?|route)\b"),
    "condition": _i(r"\b(?:conditions?|exceptions?|exempt\w*|circumstances|exclusions?|provisos?|eligib\w+)\b"),
    "duty": _i(r"\b(?:duty|duties|obligations?|obliged)\b"),
    "permission": _i(r"\b(?:permissions?|permitted|allowed)\b"),
}
_LESS_MORE = _i(r"\b(?:(?P<more>later|longer|extended|higher|increased|larger)|(?P<less>shorter|earlier|lower|reduced|smaller)|(?P<other>alternative|different|special|relaxed))\b")
_SMALL = set("""the and for with from that this these those any all each its their them they whom who what which when where whether how why was were are has have had did does can could may might must shall should will would been being
 into onto upon under over than then there here such same not nor but also only per via about regarding concerning during within after before between
 use usage used using apply applies applied applicable application availability available detail details information rule rules requirement requirements provision provisions part parts question answer specific exact precise relevant
 current currently existing asked given stated company companies institution institutions entity entities
 day days week weeks month months year years hour hours quarter quarters business working calendar""".split())
_BASIS_WORDS = {"balances", "balance", "items", "item", "included", "includes"}
_TIME = {"day", "week", "month", "year", "hour", "quarter", "ordinal"}
_CHANNEL = _i(r"\b(?:through|via|using|on|by|in|to|at)\s+(?:the\s+|an?\s+|its\s+)?((?:[\w-]+\s+){0,4}?(?:portal|gateway|platform|system|website|e-?mail|post|channel|interface|terminal|facility))\b")
_ADJUSTS = _i(r"\b(?:deduct\w*|exclud\w*|includ\w*|reduc\w*|net\s+of|disregard\w*|count(?:s|ed)?)\b")
_ALTERNATIVE = _i(r"\b(?:instead|in\s+lieu|alternativ\w*|extended|except\w*|provided|however|unless|if|where|may)\b")
_RUNS_FROM = _i(r"\b(?:days?|weeks?|months?|years?|hours?|quarters?),?\s+(?:(?:counted|calculated|starting|running)\s+)?(?:from|after|following|since|of)\s+([^;,.]+)")
# two duties in one sentence are two parts
_PARTS = _i(r";\s+|,?\s+(?:and|but|while|whereas)\s+(?=(?:(?:the|an?|it|they)\s+)?(?:[\w-]+\s+){0,3}?(?:must|shall|may|can|could|ha[sd]|have|is|are|was|were)\b)")
_UPPER, _LOWER = _i(r"\b(?:maximum|ceilings?|caps?|upper)\b"), _i(r"\b(?:minimum|floors?)\b")
MOST = 0.6


def _stem(w):
    """Without a plural s. The frozen one makes "shar" of "shares" and leaves "share"."""
    return re.sub(r"(?<=[a-z]{3})(?<!s)s$", "", re.sub(r"ies$", "y", w))[:7]


def _stems(text):
    return {_stem(w) for w in re.findall(r"[a-z]{3,}", text.lower())}


def _terms(text):
    return {_stem(w) for w in C2.terms(text)}


def _all_in(words, text):
    own = _stems(text)
    return all(C2._near(w, own, 5) for w in words)


def _any_in(words, text):
    own = _stems(text)
    return any(C2._near(w, own, 5) for w in words)


def read_line(line):
    """(kinds, "later" or the like, the words for the thing)."""
    rest = line
    for _, (a, b) in C3.dates(line):
        rest = rest[:a] + " " * (b - a) + rest[b:]
    for m in extract_institutions(line):
        rest = rest[:m.span[0]] + " " * (m.span[1] - m.span[0]) + rest[m.span[1]:]
    kinds = []
    for k, rx in KINDS.items():
        if rx.search(rest):
            kinds.append(k)
            rest = rx.sub(lambda m: " " * len(m[0]), rest)
    turn = _LESS_MORE.search(rest) if {"time", "amount", "frequency"} & set(kinds) else None
    if turn:
        rest = rest[:turn.start()] + " " * len(turn[0]) + rest[turn.end():]
    drop = _SMALL | (_BASIS_WORDS if "basis" in kinds else set())
    return kinds, turn and turn.lastgroup, [_stem(w) for w in re.findall(r"[a-z]{3,}", rest.lower()) if w not in drop]


# ---------------------------------------------------------------- information of one kind

def _basis(text):
    return {(m["n"].replace(",", ""), frozenset(_terms(C2._BASIS_ENDS.split(m["x"])[0]))) for m in C2._BASIS.finditer(text)}


def _values(kind, text):
    """What a text gives of this kind, in a form that can be compared."""
    q = C3.quantities(text)
    if kind == "time":
        return {x for x in q if x[1] in _TIME} | {("date", d) for d, _ in C3.dates(text) if d[2]}
    if kind == "frequency":
        return {x for x in q if x[1] in _TIME} | {("every", u) for u in C2._intervals(text)}
    if kind == "amount":
        return {x for x in q if x[1] not in _TIME}
    if kind == "channel":
        return {CC._flat(m[1]).lower() for m in _CHANNEL.finditer(text)}
    if kind == "basis":
        return _basis(text)
    if kind == "start":
        return {d for d, (a, _) in C3.dates(text) if CC._BEGIN.search(text[max(0, a - 45):a])}
    return {kind} if {"condition": C2._TOLD, "duty": C2._DUTY, "permission": C2._PERMIT}[kind].search(text) else set()


def _parts(text):
    return [p for s in C2.sentences(text) for p in _PARTS.split(s) if p.strip()]


def _given(kind, claims, source, words, need, bound=None):
    """Does a part of a claim and a part of its passage give the same information of this kind, about these words?"""
    fits = _all_in if need else _any_in
    told = [p for t in claims for p in _parts(t)]
    if kind == "basis":                                         # what is counted can stand in the sentences on deductions too
        held = " ".join(p for p in _parts(source) if _basis(p) or _ADJUSTS.search(p))
        return bool(_basis(" ".join(claims)) & _basis(source)) and (not words or (fits(words, held) and fits(words, " ".join(claims))))
    if kind == "runs_from":                                     # only where the passage has one such period, so that it is clear which one is meant
        theirs = {CC._flat(m[1]) for m in _RUNS_FROM.finditer(source)}
        mine = [(p, _terms(m[1])) for p in told for m in _RUNS_FROM.finditer(p)]
        return bool(mine) and (not need or (len(theirs) == 1 and (lambda ts: any(ts and sum(C2._near(t, xs, 5) for t in ts) >= MOST * len(ts) and fits(words, p) for p, xs in mine))(_terms(next(iter(theirs)))) and fits(words, source)))
    if kind == "amount" and bound:                              # a stated minimum does not answer what the maximum is
        want, other = (C2.CC._HIGH, C2.CC._LOW) if bound == "high" else (C2.CC._LOW, C2.CC._HIGH)
        told = [p for p in told if want.search(p) or not (need or other.search(p))]
    return any(_values(kind, p) & _values(kind, s) and (not words or (fits(words, p) and fits(words, s))) for p in told for s in _parts(source))


def _turned(kind, turn, claims, source):
    """A second value, marked in the passage as an alternative for the same thing, and both stated by the claims."""
    said = set().union(*(_values(kind, t) for t in claims), set())
    rows = [(p, _values(kind, p) & said) for p in _parts(source)]
    for i, (p, xs) in enumerate(rows):
        for q, ys in rows[i:]:
            marked = _ALTERNATIVE.search(q) and (q is p or len([1 for t in _terms(q) if C2._near(t, _terms(p), 5)]) >= 2)
            told = any(ys & _values(kind, t) and (C2._TOLD.search(t) or C2._PERMIT.search(t)) for t in claims)
            if marked and told and any(x[1] == y[1] and x != y and "date" not in (x[0], y[0]) and (turn == "other" or (y[0] > x[0]) == (turn == "more")) for x in xs for y in ys):
                return True
    return False


def _left_out(claims, source, whole):
    """A sentence of the passage with an exception, a condition, a permission or a deduction that the claims do not repeat.
    `whole`: any sentence. What counts in a calculation, or which conditions hold, can be said in words that no list has."""
    said, own = set().union(*(C3.quantities(t) for t in claims), set()), _stems(" ".join(claims))
    share = lambda text: (lambda ts: not ts or sum(C2._near(t, own, 5) for t in ts) >= MOST * len(ts))(_terms(text))
    for s in C2.sentences(source):
        if whole or C2._MARK.search(s) or C2._PERMIT.search(s) or _ADJUSTS.search(s):
            tails = [re.split(r"[;,.](?:\s|$)", s[m.end():])[0] for m in C2._MARK.finditer(s)]
            if not C3.quantities(s) <= said or not all(share(x) for x in (s, *tails)):
                return True
    return False


# ---------------------------------------------------------------- periods, groups, records

def _cells(ev, line, groups):
    """[(group, segments)] that the line can mean; None: it names a group or a time that the question does not ask about."""
    asked, out = [a for a in ev.asked_groups if not groups or a["category"] in groups], []
    if groups and {a["category"] for a in asked} != set(groups):
        return None
    when = [CC._range(d) for d, _ in C3.dates(line)]
    for _, segs in AB._periods(ev).values():
        if not when or any(lo <= ev.segments[i]["last"] and ev.segments[i]["first"] <= hi for lo, hi in when for i in segs):
            out += [(a, set(segs)) for a in asked or [None]]
    return out or None


def _speaks_for(ev, r, group, segs):
    if not segs <= AB._segments_of(ev, r):
        return False
    return group is None or ((not r["groups"] or group["category"] in r["groups"]) and any(ev.asked_outcome(c, group)["outcome"] == "match" for c in r["cites"] if c in ev.sources))


def _by_records(ev, line, facts):
    """Do the records state what the line asks for? None: the line does not ask about a relationship."""
    kind = "replacement" if CC._REPLACE.search(line) else "withdrawal" if CC._WITHDRAWN.search(line) else None
    if kind is None:
        return None
    named = {d for _, d in ev.named(line)} or {a["about"] for a in ev.relations["assessments"]}
    dated = re.search(r"\b(?:dates?|when|timing|day)\b", line, re.I)
    told = {p["affected"] for f in facts if f["kind"] == kind for p in f["provenance"] if p["date_established"] or (not dated and kind == "replacement")}
    return bool(named) and named <= told


def judge(ev, line, items, facts=()):
    """`items` are the checked texts of the output, `facts` what the program told from records."""
    if ev.gi["task"]["intent"] == "relationship" or facts:
        yes = _by_records(ev, line, facts)
        return (ESTABLISHED, "a record states this, and the answer tells it") if yes else (OPEN, "no record states this")
    claims = [r for r in items if r["field"] == "claims" and r["shown"]]
    kinds, turn, words = read_line(line)
    bound = "high" if _UPPER.search(line) and not _LOWER.search(line) else "low" if _LOWER.search(line) and not _UPPER.search(line) else None
    text = {c: ev.sources[c]["text"] for r in claims for c in r["cites"] if c in ev.sources}

    def of(rs):
        return {c: [r["text"] for r in rs if c in r["cites"]] for c in text if any(c in r["cites"] for r in rs)}
    if not kinds:
        touched = words and any(_any_in(words, r["text"]) for r in claims)
        return (NOT_DETERMINED, "a shown statement has words of it, and which kind of information is meant is not clear") if touched else (OPEN, "no shown statement speaks of it")
    for k in kinds:
        have = {c: ts for c, ts in of(claims).items() if _given(k, ts, text[c], words, False, bound)}
        if not have or (turn and k in ("time", "amount", "frequency") and not any(_turned(k, turn, ts, text[c]) for c, ts in have.items())):
            return OPEN, f"no shown statement gives this information ({k})"
    if not words and (not turn or len(_LESS_MORE.findall(ev.question)) != 1):
        return NOT_DETERMINED, "it does not say which one it means"
    cells = _cells(ev, line, CC.check_item(ev, "not_answered", line)["groups"])
    if cells is None:
        return NOT_DETERMINED, "it names a group or a time that the question does not ask about"
    for group, segs in cells:
        mine = of([r for r in claims if r["outcome"] == "consistent" and _speaks_for(ev, r, group, segs)])
        for k in kinds:
            if not any(_given(k, ts, text[c], words, True, bound) and not (turn and k in ("time", "amount", "frequency") and not _turned(k, turn, ts, text[c])) and not _left_out(ts, text[c], k in ("basis", "condition")) for c, ts in mine.items()):
                return NOT_DETERMINED, f"not every condition for a complete statement is met ({k})"
    return ESTABLISHED, "shown statements give this information, as their sources do"
