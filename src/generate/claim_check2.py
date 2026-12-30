"""S8-B: revision 2 of the claim check (`CLAIM_CHECK_VERSION`): the frozen r6 checks, and what they overlooked (C94 to C98).

    ev = Evidence2(gi, scope_labels2, relation_labels, record_names)
    ans, failure = read_output(text, done_reason, contract)    # failure: {"kind", "why"}, or None
    items = check_answer(ev, ans, contract)

`claim_check.py` is frozen and unchanged. It is called for every text; this module then replaces its length and number
checks and adds others. `outcome` is the worst finding, as before. `decision` says what kind of result it is:

| decision | meaning |
|---|---|
| `mechanical` | the text is longer than the defensive limit, or an older output format cut it. Says nothing about the evidence |
| `form` | an id or a word of this program, or a figure where none may stand. Says nothing about the evidence |
| `contradicted` | the evidence says something else |
| `unsupported` | the cited source does not carry it |
| `unresolved` | the evidence or these checks leave it open: only with its condition |
| `consistent` | no check found anything. **Not** a finding that the source supports the sentence |

| check | finds | outcome |
|---|---|---|
| `length`, `cut` | a text over its limit; a text closed by an older format | violation (mechanical) |
| `subject` | words of the claim that the cited text lacks and another supplied text has: a rule about something else | violation; unresolved if no supplied text has the words |
| `number` | also numbers in words and ordinals: "ninth business day", "seven calendar months" | violation |
| `basis` | "6.5 per cent of deposits" where the sentence with that figure does not speak of deposits | violation |
| `frequency` | "each quarter" where the source has only another interval | violation |
| `modal` | a duty where the source only permits, a permission where it only obliges | violation |
| `disputed` | figures or words that a known defect concerns | violation: shown as a defect, never as a rule |
| `direction_lost` | a figure without the "at least" or "not more than" that the source gives it | unresolved |
| `joined` | words of two cited clauses, and no single clause has them all | unresolved |
| `condition_lost` | the sentence with the figure has an exception or a condition, the claim has none | unresolved |

**Limits.** These are still comparisons of words. A synonym can look like another subject (then a right claim is withheld
or qualified), and a wrong claim made of the right words passes. `semantic_support` is always `not_assessed`.
"""
import json
import re

from src.generate import claim_check as CC
from src.retrieve.query_refs import extract_institutions

CLAIM_CHECK_VERSION = "s8-claim-check-2"
CONTRACT, OLD_CONTRACT = "s8b-answer-schema-3", "s8b-answer-schema-2"
FIELDS = CC.FIELDS
# Characters. 97 of 100 sentences of the corpus fit into 1,000; one such text takes about a fifth of the 1,024 output tokens.
BOUNDS = {**CC.BOUNDS, "claim_text": 1000, "conflict_text": 1000, "note_text": 400}
FORMAT_CUTS = {OLD_CONTRACT: CC.BOUNDS, CONTRACT: None}         # what the output format itself cut
SIZE = {"claims": "claim_text", "conflicts": "conflict_text", "limits": "note_text", "not_answered": "note_text"}

CONTRADICTED = {"bound", "denial", "record", "modal", "frequency"}
FORM = {"wording"}
MECHANICAL = {"length", "cut"}


# ---------------------------------------------------------------- reading

def read_output(text, done_reason, contract=CONTRACT):
    """(answer, None), or (None, failure). A text that is too long fails alone, later; everything here fails the output as a whole."""
    fail = lambda kind, *why: (None, {"kind": kind, "why": list(why)})
    if contract not in FORMAT_CUTS:
        raise ValueError(f"unknown contract {contract!r}")
    if done_reason != "stop":
        return fail("output_truncated" if done_reason == "length" else "output_interrupted", f"the output did not end by itself ({done_reason})")
    try:
        a = json.loads(text, object_pairs_hook=CC._pairs)
    except (ValueError, TypeError) as e:
        return fail("invalid_json", f"not one complete JSON object: {e}")
    if not isinstance(a, dict) or set(a) != set(FIELDS) or not all(isinstance(v, list) for v in a.values()):
        return fail("schema_violation", "the fields are not exactly " + ", ".join(FIELDS))
    bad = [f"more than {BOUNDS[f]} {f}" for f in FIELDS if len(a[f]) > BOUNDS[f]]
    words = lambda s: isinstance(s, str) and s.strip() != ""
    for f, high in (("claims", BOUNDS["cites"]), ("conflicts", BOUNDS["conflict_cites"])):
        bad += [f"{f}[{i}] does not fit the contract" for i, c in enumerate(a[f]) if not (
            isinstance(c, dict) and set(c) == {"cites", "text"} and words(c["text"]) and isinstance(c["cites"], list) and 1 <= len(c["cites"]) <= high and all(isinstance(x, str) for x in c["cites"]))]
    bad += [f"{f}[{i}] does not fit the contract" for f in ("limits", "not_answered") for i, s in enumerate(a[f]) if not words(s)]
    return fail("schema_violation", *bad) if bad else (a, None)


# ---------------------------------------------------------------- words

_ORD = {w: i for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split(), 1)}
_ORD["thirtieth"] = 30
_ORDINAL = re.compile(r"\b(?P<w>" + "|".join(_ORD) + r")\b|\b(?P<n>\d{1,3})(?:st|nd|rd|th)\b", re.I)
_SPREAD = re.compile(r"\b(?P<n>" + "|".join(CC._WORDS) + r"|\d[\d,]*(?:\.\d+)?)\s+(?:(?!and\b|or\b|per\b|of\b)[a-z][a-z-]*\s+){1,2}?" + CC._UNIT + r"\b", re.I)
# words that texts about different things share, or that one rule may use in place of another
_COMMON = set("""submit submits submitted lodge lodged file filed filing furnish send sent provide provided give given make made keep kept maintain maintained hold held ensure report reported reach receive received carry
 deadline date dates time period periods days month months quarter quarters year years annual annually monthly quarterly half rule rules requirement requirements required require limit limits limited amount amounts value current currently
 minimum maximum ceiling floor threshold least most more than must shall should will would could cannot have been being were when where which what whether that this these those with within without into onto from upon through until after before
 under over above below between during each every some such same other another only also once times percent cent crore lakh applied applies apply applicable application asked question following follow followed according
 prescribed specified stated allowed permitted allow permit order circular circulars direction directions notification company companies institution institutions entity entities lender lenders
 start starts started begin begins began ends ended close closed closing beginning effect effective place long many much there their them they then done does regarding respect relation concerning about case cases
 january february march april june july august september october november december business calendar working part whole full general using used uses
 calculate calculated calculation compute computed computation count counted counts include included includes""".split())


_CLAUSE = re.compile(r"(?m)(?:^|(?<=[.;:]\s))\s*\d{1,3}[A-Z]?\.\s+(?=[A-Z(\[])")


def _stem(w):
    return re.sub(r"(?:es|s)$", "", re.sub(r"ies$", "y", w))[:7] if len(w) > 4 else w


def terms(text):
    """{word: its short form} of the words that say what a text is about."""
    return {w: _stem(w) for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in _COMMON}


def _near(t, own, n):
    """Is there a word that begins like this one? n = 5 for "probably the same word", 4 for "possibly"."""
    return any(o[:n] == t[:n] for o in own)


def quantities(text):
    """The r6 numbers, and numbers in words, also with an adjective before the unit, and ordinals. The number of a clause is no figure."""
    clean = text = _CLAUSE.sub(lambda m: " " * len(m[0]), text)
    out = CC.numbers(re.sub(r"\b\d{1,3}(?:st|nd|rd|th)\b", " ", text))
    for _, (a, b) in CC.dates(text):
        clean = clean[:a] + " " * (b - a) + clean[b:]
    for rx in (CC._REF, CC._LABEL):
        clean = rx.sub(lambda m: " " * len(m[0]), clean)
    for m in _SPREAD.finditer(clean):
        raw = m["n"].lower()
        v = float(CC._WORDS[raw]) if raw in CC._WORDS else float(raw.replace(",", ""))
        out = out - {(v, None)} | {(v, CC._unit(m["u"]))}       # "12 working days" is 12 days, not also a bare 12
    return out | {(float(_ORD[m["w"].lower()] if m["w"] else m["n"]), "ordinal") for m in _ORDINAL.finditer(clean)}


_BREAK = re.compile(r"(?<=[a-z)\]”’%\d]\.)\s+(?=[A-Z(\[])|(?<=;)\s+|\n+")
_AND_THEN = re.compile(r"^\s*(?:provided|however|except|notwithstanding|unless|but)\b", re.I)


def sentences(text):
    """Sentences with a proviso kept beside the sentence that it limits."""
    out = []
    for s in filter(str.strip, _BREAK.split(re.sub(r"^\s*\d+[A-Z]?\.\s+", "", text))):
        if out and _AND_THEN.match(s):
            out[-1] += " " + s
        else:
            out.append(s)
    return out


def _shares(a, b):
    """Do two texts hold the same figure? A bare number ("Tier 1") counts only where the first text has no figure with a unit."""
    a = {n for n in a if n[1]} or a
    return any(CC._has(n, b) if n[1] != "ordinal" else n in b for n in a)


_APART = re.compile(r"\b(?:except(?:ing|\s+for)?|other\s+than|excluding|not\s+being)\s+(?:(?:an?|the|any)\s+)?$", re.I)


def set_apart(text, category):
    """The words for the group if the text names it only to leave it out ("a company other than a housing finance company")."""
    own = [m for m in extract_institutions(text) if m.category.value == category]
    return own[0].raw if own and all(_APART.search(text[:m.span[0]]) for m in own) else None


# ---------------------------------------------------------------- the evidence

class Evidence2(CC.Evidence):
    """The same objects. New: the asked group with the condition that the question gives it."""

    def __init__(self, *a):
        super().__init__(*a)
        self.question = self.gi["task"]["question"]["text"]
        named = [m for m in extract_institutions(self.question) if m.polarity.value == "positive"]
        about = {m.category.value for m in named if not CC._OBJECT.search(self.question[:m.span[0]])}
        # "loans to HFCs" names a borrower; it is left out only when another group is the one asked about
        self.asked_groups = [a for a in self.asked if a["category"] in about or not about]
        self.after = {}
        for m in named:
            self.after.setdefault(m.category.value, []).append(CC._flat(self.question[m.span[1]:]).strip().lower())
        self.defects = {}
        for q in self.gi["source_quality"]:
            for x in q["affected_citations"]:
                if x["citation_id"] in self.sources:
                    self.defects.setdefault(x["citation_id"], []).append(q)

    def asks_with(self, category, condition):
        """Does the question itself give the group this condition, word for word, and nothing wider?"""
        c = CC._flat(condition).strip().lower()
        return any(rest.startswith(c) and not re.match(r"\w|\s*,?\s*(?:and\s*/\s*)?or\b", rest[len(c):]) for rest in self.after.get(category, []))

    def asked_outcome(self, c, a):
        """The scope reader's comparison for an asked group; `match` also when the question has the statement's own condition."""
        r = self.compare(c, a["category"], a["detail"])
        lb = self.labels[c]
        if set_apart(f"{self.sources[c]['clause_ref'] or ''}\n{self.sources[c]['text']}", a["category"]):
            return {**r, "outcome": "mismatch", "basis": "the passage names this group only to set it apart"}
        if r["outcome"] == "overlap_not_established" and lb["state"] == "stated" and not (lb["passage_exclusion"] or lb["limited_to"] or lb["exceptions_not_located"] or lb["partly"]) \
                and not any(g["category"] == a["category"] for g in lb["excluded"]):
            own = [g for g in lb["stated_categories"] if g["category"] == a["category"] and g["detail"] == a["detail"] and g["narrowed_by"]]
            if any(self.asks_with(a["category"], g["narrowed_by"]) for g in own):
                return {**r, "outcome": "match", "basis": "the question names the same part of this category as the statement"}
        return r

    def words_of(self, c):
        """Everything that a source itself says about its subject."""
        s, lb = self.sources[c], self.labels[c]
        return " \n ".join(filter(None, (s["text"], s["clause_ref"], s["title"], (lb["statement"] or {}).get("quote"))))


# ---------------------------------------------------------------- the new checks

_MARK = re.compile(r"\b(?:except\w*|unless|provided\s+that|other\s+than|excluding|exclud\w+|subject\s+to|only\s+(?:if|where|when)|if|in\s+case)\b", re.I)
_TOLD = re.compile(r"\b(?:except\w*|unless|provided|other\s+than|exclud\w+|subject\s+to|only|if|when|where|in\s+case|conditions?|not\s+(?:for|to))\b", re.I)
_PERMIT = re.compile(r"\b(?:(?-i:may)|can|could)\b(?!\s*(?:not|never|no)\b)|\b(?:permitted|allowed|free|entitled|at\s+liberty|option(?:al|ally)?)\b", re.I)
_DUTY = re.compile(r"\b(?:must|shall|should|(?:is|are|was|were|be)\s+(?:required|obliged|advised|to)|ha(?:s|ve|d)\s+to|need(?:s|ed)?\s+to|(?:may|can|could)\s+not|cannot|requir\w+|not\s+(?:permitted|allowed)|incumbent|prohibit\w*)\b", re.I)
_BASIS = re.compile(r"(?P<n>\d[\d,.]*\d|\d)\s*(?:per\s?cent|percent|%)\s+of\s+(?P<x>[^,.;:()]{3,90})", re.I)
_BASIS_ENDS = re.compile(r"\b(?:at|on|in|by|for|as|measured|when|if|except|unless|within|from|to|and|or|with|held|outstanding\s+at)\b", re.I)
_EVERY = re.compile(r"\b(?:each|every|per|end\s+of\s+(?:the|a)|once\s+(?:a|in\s+a))\s+(?:(?:calendar|financial|business|working|reporting)\s+)?(?P<u>day|week|fortnight|month|quarter|half[- ]year|year)\b"
                    r"|\b(?P<a>daily|weekly|fortnightly|monthly|quarterly|half[- ]yearly|yearly|annual(?:ly)?)\b|\b(?P<e>month|quarter|year)[- ]end\b", re.I)
_UNITS = {"daily": "day", "weekly": "week", "fortnightly": "fortnight", "monthly": "month", "quarterly": "quarter", "yearly": "year", "annual": "year", "annually": "year", "halfyearly": "halfyear"}


def _intervals(text):
    out = set()
    for m in _EVERY.finditer(text):
        u = re.sub(r"[- ]", "", (m["u"] or m["a"] or m["e"]).lower())
        out.add(_UNITS.get(u, u))
    return out


def _subject(ev, text, cites, say):
    """The root cause of C95: r6 left the words of the question out of the comparison, and those are what a claim is about."""
    own = set(terms(" ".join(ev.words_of(c) for c in cites)).values())
    groups = {t for m in extract_institutions(text) for t in terms(m.raw)}
    mine = terms(text)
    asked = set(terms(ev.question).values())
    docs = {ev.sources[c]["document_id"] for c in cites}
    absent = lambda n: [w for w, t in mine.items() if w not in groups and not _near(t, own, n)]
    others = {c: set(terms(f"{s['text']} {s['clause_ref'] or ''}").values()) for c, s in ev.sources.items() if c not in cites and s["text"] not in [ev.sources[x]["text"] for x in cites]}
    gone = absent(4)
    for c, words in others.items():
        there = [w for w in gone if _near(mine[w], words, 5)]
        borrowed = [w for w in there if _near(mine[w], asked, 5)]
        pair = [f"{a} {b}" for a in there for b in there if re.search(rf"\b{a}\s+{b}\b", text, re.I)]
        if borrowed or pair:
            where = "another clause of this circular" if ev.sources[c]["document_id"] in docs else "another circular"
            say("subject", "violation", f"the cited text does not speak of {', '.join(pair or borrowed)}; {where} does ({c})", words=pair or borrowed, other=c)
            return
    open_ = [w for w in absent(5) if _near(mine[w], asked, 5)]
    if open_:
        say("subject", "unresolved", f"the cited text does not use these words of the question: {', '.join(open_)}", words=open_)


def _figures(ev, field, text, cites, say):
    pool = set().union(*(quantities(x) for x in CC._own_words(ev, cites, [], field)), set())
    ids = {str(d) for d in ev.terms}
    asked = quantities(ev.question)
    for n in sorted(quantities(text), key=str):
        if n[1] is None and str(int(n[0])) in ids:
            continue
        if n[1] == "ordinal":
            if n not in pool and n not in asked:
                say("number", "violation", f"the {n[0]:g}. of something is not in the cited evidence")
        elif not CC._has(n, {p for p in pool if p[1] != "ordinal"}):
            say("number", "violation", f"{n[0]:g}{' ' + n[1] if n[1] else ''} is not in the cited evidence")


def _of_the_same_figure(ev, text, cites):
    """The source sentences that hold a figure of the claim. With no figure there is no safe way to tell which sentence is meant."""
    q = quantities(text)
    return [s for c in cites for s in sentences(ev.sources[c]["text"]) if q and _shares(q, quantities(s))]


def _basis(ev, text, cites, say):
    for m in _BASIS.finditer(text):
        mine = terms(_BASIS_ENDS.split(m["x"])[0])
        n = CC.numbers(m["n"] + "%")
        theirs = [s for c in cites for s in sentences(ev.sources[c]["text"]) if any(CC._has(k, CC.numbers(s)) for k in n)]
        if mine and theirs and not any(_near(t, terms(s).values(), 5) for t in mine.values() for s in theirs):
            say("basis", "violation", f"the source gives {m['n']} per cent of something else than {' '.join(mine)}")


def _frequency(ev, text, cites, say):
    mine, theirs = _intervals(text), set().union(*(_intervals(ev.words_of(c)) for c in cites))
    lost = [u for u in mine - theirs if not any(re.search(rf"\b{u[:4]}", ev.words_of(c), re.I) for c in cites)]
    if lost and theirs:
        say("frequency", "violation", f"the source has the interval {', '.join(sorted(theirs))}, not {', '.join(sorted(lost))}")


def _modal(ev, text, cites, say):
    own = " ".join(ev.sources[c]["text"] for c in cites)
    same = " ".join(_of_the_same_figure(ev, text, cites)) or own
    duty, permit = _DUTY.search(text), _PERMIT.search(text)
    if duty and not permit and _PERMIT.search(same) and not _DUTY.search(same):
        say("modal", "violation", "the source permits this; it does not require it")
    if permit and not duty and _DUTY.search(own) and not _PERMIT.search(own):
        say("modal", "violation", "the source holds a duty or a ban; it permits nothing")


def _direction(text, a, b):
    """"low", "high" or None. As in r6, but the window ends at a word (r6 read "Tier 1 capital" as "cap"), and "limited to 140 days", "a 140-day limit"."""
    start = max(0, a - 60)
    w = text[start + (re.match(r"\w*", text[start:]).end() if start else 0):b + 14] + re.match(r"\w*", text[b + 14:])[0]
    lo, hi = CC._LOW.search(w), CC._HIGH.search(w)
    d = "low" if lo and not hi else "high" if hi and not lo else None
    if d is None and (re.search(r"\b(?:limited|restricted|capped)\s+to\b[^.;]{0,30}$", text[max(0, a - 60):a], re.I) or re.match(r"\W*(?:\w+\W+)?(?:limit|ceiling|cap|maximum)\b", text[b:], re.I)):
        return "high"
    return "low" if d is None and re.match(r"\W*(?:\w+\W+)?(?:floor|minimum)\b", text[b:], re.I) else d


def _direction_lost(ev, text, cites, say):
    for rx in (CC._NUM, CC._WNUM, _SPREAD):
        for m in rx.finditer(text):
            n = {x for x in quantities(m[0]) if x[1] and x[1] != "ordinal"}
            mine = _direction(text, *m.span())
            if not n:
                continue
            for c in cites:
                src = ev.sources[c]["text"]
                theirs = {_direction(src, *x.span()) for r in (CC._NUM, CC._WNUM, _SPREAD) for x in r.finditer(src) if n & quantities(x[0])}
                if mine and theirs and None not in theirs and mine not in theirs:
                    say("bound", "violation", f"{m[0]}: the claim gives it as a {'minimum' if mine == 'low' else 'maximum'}, {c} as the opposite", source=c)
                elif not mine and theirs in ({"low"}, {"high"}):
                    say("direction_lost", "unresolved", f"the source gives {m[0]} as a {'minimum' if theirs == {'low'} else 'maximum'}", source=c, figure=m[0], bound=next(iter(theirs)))


def _condition_lost(ev, text, cites, say):
    if not _TOLD.search(text) and any(_MARK.search(s) for s in _of_the_same_figure(ev, text, cites)):
        say("condition_lost", "unresolved", "the source sentence has a condition or an exception that the claim does not give")


def _joined(ev, text, cites, say):
    """Two cited clauses, and no single one speaks of everything: the words fit together only in the claim."""
    lacks = {c: [w for w, t in terms(text).items() if not _near(t, set(terms(ev.words_of(c)).values()), 5)] for c in cites}
    all_ = set.intersection(*(set(v) for v in lacks.values()))
    if len(cites) > 1 and all(set(v) - all_ for v in lacks.values()):
        say("joined", "unresolved", "it joins words of different clauses, and no single one of them says all of it")


def _disputed(ev, text, cites, say):
    """A claim that repeats what a known defect concerns. The defect is told from the registry; the claim is no rule."""
    q = quantities(text)
    for c in cites:
        for d in ev.defects.get(c, []):
            printed = [e["quote"] for e in d["supporting_evidence"] if e["role"] == "printed_text" and e["document_id"] == ev.sources[c]["document_id"]]
            if any(_shares(q, quantities(p)) or CC._flat(p).lower() in CC._flat(text).lower() for p in printed):
                say("disputed", "violation", f"{c}: it repeats printed words that have a known defect", source=c)


# ---------------------------------------------------------------- one text

def _decision(found):
    bad = [f for f in found if f["outcome"] == "violation"]
    if not bad:
        return "unresolved" if found else "consistent"
    kinds = {"mechanical" if f["check"] in MECHANICAL else "form" if f["check"] in FORM or "a figure needs a claim" in f["why"] else
             "contradicted" if f["check"] in CONTRADICTED or "other direction" in f["why"] else "unsupported" for f in bad}
    # a cut text may look wrong only because its end is missing, so the mechanical reason comes first
    return next(k for k in ("mechanical", "contradicted", "unsupported", "form") if k in kinds)


def check_item(ev, field, text, cites=(), contract=CONTRACT):
    r = CC.check_item(ev, field, text, cites)
    found = [f for f in r["findings"] if f["check"] not in ("cut", *(("number",) if field in ("claims", "conflicts") else ()))]
    src = [c for c in r["cites"] if c in ev.sources]

    def say(check, outcome, why, **k):
        f = {"check": check, "outcome": outcome, "why": why, **k}
        if f not in found:
            found.append(f)
    size, cut = BOUNDS[SIZE[field]], (FORMAT_CUTS[contract] or {}).get(SIZE[field])
    if len(text) > size:
        say("length", "violation", f"{len(text)} characters; the limit is {size}")
    if cut and len(text) >= cut:
        say("cut", "violation", f"the output format of {contract} closes a text at {cut} characters; this one may have lost its end")
    if field == "claims":                                       # words of the applicability statement are words of the source
        own = [set(CC._stems(ev.words_of(c))) for c in src]
        found = [f for f in found if not (f["check"] == "wording" and f["outcome"] == "unresolved" and own and any(len(CC._stems(text) & o) * 2 > len(CC._stems(text)) for o in own))]
    if field in ("claims", "conflicts"):
        _figures(ev, field, text, src, say)
    if field == "claims" and src:
        if (not r["groups"] and ev.asked and not _of_another_group(ev, src)) or _refers_back(ev, text, src):
            found = [f for f in found if not (f["check"] == "institution" and f["outcome"] == "unresolved")]
        relation = CC._REPLACE.search(text) or CC._WITHDRAWN.search(text)
        if not relation:
            for f in (_subject, _basis, _frequency, _modal, _direction_lost, _condition_lost, _joined):
                f(ev, text, src, say)
        _set_apart(ev, text, src, say)
        _disputed(ev, text, src, say)
    rank = {f["outcome"] for f in found}
    return {**r, "findings": found, "outcome": "violation" if "violation" in rank else "unresolved" if "unresolved" in rank else "consistent", "decision": _decision(found)}


_BACK = re.compile(r"\b(?:the\s+same|the|such|that|this|its\s+own)\s+$", re.I)


def _set_apart(ev, text, cites, say):
    """The passage names the group of the claim only to leave it out: "a company other than a housing finance company"."""
    for g in dict.fromkeys(m.category.value for m in CC._groups_in(text) if not CC._OBJECT.search(text[:m.span[0]])):
        for c in cites:
            raw = set_apart("\n".join(_of_the_same_figure(ev, text, [c]) or [ev.sources[c]["text"]]), g)
            if raw:
                say("institution", "violation", f"{c}: the sentence of the source sets this group apart: {raw}", source=c)


def _refers_back(ev, text, src):
    """"The same bank", "the company": the group of the question again, with the condition that the question gives it."""
    ms = CC._groups_in(text)
    return bool(ms) and all(_BACK.search(text[:m.span[0]]) for m in ms) and {m.category.value for m in ms} <= {a["category"] for a in ev.asked_groups} and not _of_another_group(ev, src)


def _of_another_group(ev, src):
    return any(ev.asked_outcome(c, a)["outcome"] != "match" for c in src for a in ev.asked)


def check_answer(ev, ans, contract=CONTRACT):
    """Results in the order of the output. `repeats` is the number of the earlier text of the same list that says the same."""
    out = []
    for f in FIELDS:
        for n, x in enumerate(ans[f], 1):
            r = check_item(ev, f, x["text"], x["cites"], contract) if isinstance(x, dict) else check_item(ev, f, x, (), contract)
            r["n"] = n
            r["repeats"] = next((o["n"] for o in out if o["repeats"] is None and o["decision"] != "mechanical" and CC._same_fact(o, r)), None)
            out.append(r)
    return out
