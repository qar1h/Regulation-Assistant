"""S8-B r7.3: revision 4 of the claim check. One change: compound written numbers are read whole or not at all (C106, `CLAIM_CHECK_VERSION`).

    ev = Evidence2(gi, scope_labels2, relation_labels, record_names)
    ans, failure = read_output(text, done_reason, contract)
    items = check_answer(ev, ans, contract)
    unread(text)        # the written numbers that are not read, as they stand

The frozen patterns look for one number word at any word boundary, so "twenty-fifth" was read as 5 and "two hundred days" as 2 and
100. Here the number words that belong together are found first (`_scan`):

| expression | read as |
|---|---|
| regular, up to 999,999, cardinal or ordinal, with hyphens or spaces: "twenty-fifth", "one hundred and twenty" | one number |
| a compound that is not regular: "one-fifth", "two dozen", "two and a half", "one and one fourth", "twenty fifteenth", "five-ten", "2 hundred", "1 crore 25 lakh", "2½", "1/2 per cent" | nothing, and no part of it either |

In a claim or conflict an expression that is not read is a finding, `number_not_read`: `unresolved`, unless the cited text has the same whole
expression. In a source it supports no figure. Years, amounts in digits and references are read as in `claim_check3`.

**How.** A second instance of `claim_check3`, whose own instances of the frozen checks get the names below. **Limits.** A written number without
a unit ("five members") is not compared, as before. "Between five and ten days" gives the ten only, as before.
A written number before "rupees" ("fifty thousand rupees") is not compared either, simple or compound.
"""
import functools
import re

from src.generate import claim_check as CC1
from src.generate import claim_check2 as C21
from src.generate import claim_check3 as C3

CLAIM_CHECK_VERSION = "s8-claim-check-4"

# ---------------------------------------------------------------- words

_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_SCALE = {"hundred": 100, "thousand": 1000}
_NTH = {**{w: i for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth".split(), 1)},
        **{w: 10 * i for i, w in enumerate("twentieth thirtieth fortieth fiftieth sixtieth seventieth eightieth ninetieth".split(), 2)}, "hundredth": 100, "thousandth": 1000}
_LOTS = {"dozen", "dozens", "million", "millions", "billion", "billions", "hundreds", "thousands"}
_PARTS_OF = {"half", "halves", "thirds", "fourths", "fifths", "sixths", "sevenths", "eighths", "ninths", "tenths", "hundredths"}
_ANY = "|".join(sorted({*_ONES, *_TENS, *_SCALE, *_NTH, *_LOTS, *_PARTS_OF}, key=len, reverse=True))
_WORD = re.compile(rf"\b(?:{_ANY})\b", re.I)
_JOINT = re.compile(r"\s*[-\u2010\u2011\u2013]\s*|\s+")
_AND, _BETWEEN_BEFORE, _PARTY = re.compile(r"\s+and\s+", re.I), re.compile(r"\bbetween\s+$", re.I), re.compile(r"[\s-]+part(?:y|ies)\b", re.I)
_UNIT_NEXT = re.compile(r"[\s-]+" + CC1._UNIT + r"\b", re.I)
_DIGITS_BEFORE, _VAGUE_BEFORE = re.compile(r"(?<![\w.,/])\d[\d,.]*[\s-]+$"), re.compile(r"\b(?:few|several|many)\s+$", re.I)
# what makes a mixed number of the number before it: "and a half", "and one fourth"
_AND_PART = r"[\s-]+and[\s-]+(?:an?|" + "|".join(_ONES) + r")[\s-]+(?:half|quarters?|thirds?|fourths?|fifths?|sixths?|sevenths?|eighths?|ninths?|tenths?)\b(?![\s-]+part(?:y|ies)\b)"
_MIXED, _DIGITS_MIXED = re.compile(_AND_PART, re.I), re.compile(r"(?<![\w.,/])\d[\d,.]*" + _AND_PART, re.I)
_FRACTION = re.compile(r"(?<![\w.,/])(?:(?:\d[\d,]*\s?)?[¼½¾⅐-⅞]|(?:\d[\d,]*\s+)?\d{1,2}/\d{1,2}(?=\s+" + CC1._UNIT + r"\b))", re.I)
_BIG_NTH = re.compile(r"\b\d{1,3}(?:,\d{2,3})+(?:st|nd|rd|th)\b(?:\s+" + CC1._UNIT + r"\b)?", re.I)
_BLANK = "¦"                                                    # neither a word nor a space, so nothing is joined across it


def _value(words):
    """(value, is it an ordinal) of a regular expression, or None."""
    *head, last = words
    nth = last in _NTH
    if nth:                                                     # an ordinal is the cardinal with another last word
        v = _NTH[last]
        last = next((w for t in (_ONES, _TENS, _SCALE) for w, x in t.items() if x == v), None)
    ws, total = [*head, last], 0
    if ws.count("thousand") > 1 or ws.count("hundred") > 2:
        return None

    def small(xs):                                              # 0 to 1,999: "twelve hundred", "one hundred five"
        if "hundred" in xs:
            i = xs.index("hundred")
            front, back = xs[:i], small(xs[i + 1:]) if xs[i + 1:] else 0
            many = 1 if not front else _ONES.get(front[0], 0) if len(front) == 1 else 0
            return None if not many or back is None or back >= 100 or "zero" in xs else 100 * many + back
        if len(xs) == 1:
            return _ONES.get(xs[0], _TENS.get(xs[0]))
        return _TENS[xs[0]] + _ONES[xs[1]] if len(xs) == 2 and xs[0] in _TENS and 1 <= _ONES.get(xs[1], 0) <= 9 else None
    if "thousand" in ws:
        i = ws.index("thousand")
        many, back = small(ws[:i]) if i else 1, small(ws[i + 1:]) if ws[i + 1:] else 0
        total = None if not many or many >= 1000 or back is None or back >= 1000 or "zero" in ws else 1000 * many + back
    else:
        total = small(ws)
    return None if total is None else (total, nth)


def _split(expression):
    return [w for w in re.split(r"[\s\u2010\u2011\u2013-]+", expression.lower()) if w not in ("and", "a", "")]


def _runs(text):
    """[(start, end)] of the number words that belong together."""
    ws, out = [(m[0].lower(), *m.span()) for m in _WORD.finditer(text)], []

    def end_of_range(i, prev):                                  # "one hundred and two hundred", "between one hundred and two thousand"
        while ws[i][0] not in _SCALE and i + 1 < len(ws) and _JOINT.fullmatch(text[ws[i][2]:ws[i + 1][1]]):
            i += 1
        start, end = out[-1]
        return ws[i][0] in _SCALE and (bool(_BETWEEN_BEFORE.search(text[:start])) or (prev == "hundred" if ws[i][0] == "hundred" else "thousand" in _split(text[start:end])))

    def joined(i):                                              # does this word belong to the one before it?
        (prev, _, end), (w, a, b) = ws[i - 1], ws[i]
        gap = text[end:a]
        if prev == "half":                                      # "half a dozen"
            return (w in _LOTS or w in _SCALE) and bool(re.fullmatch(r"\s+an?\s+", gap, re.I))
        if prev in _NTH or prev in _PARTS_OF:                   # an ordinal or a fraction ends a number
            return False
        if _JOINT.fullmatch(gap):                               # but not "one first", "two half-years", "one third party"
            return not (prev in _ONES and w in ("first", "second")) and not (w == "half" and re.match(r"[-\s]+year", text[b:], re.I)) and not (w == "third" and _PARTY.match(text, b))
        return bool(_AND.fullmatch(gap)) and prev in _SCALE and w not in _SCALE and w not in _LOTS and not end_of_range(i, prev)
    for i, (_, a, b) in enumerate(ws):
        if i and joined(i):
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


@functools.lru_cache(maxsize=4096)
def _scan(text):
    """([(start, end, value, is it an ordinal)], [(start, end)] of what is not read)."""
    read, odd = [], [m.span() for m in _BIG_NTH.finditer(text)]
    mixed = [m.span() for rx in (_DIGITS_MIXED, _FRACTION) for m in rx.finditer(text)] + [(a, m.end()) for a, b in _runs(text) if _split(text[a:b])[-1] not in _NTH for m in [_MIXED.match(text, b)] if m]
    odd += [(a, unit.end() if unit else b) for a, b in mixed for unit in [_UNIT_NEXT.match(text, b)]]
    for a, b in _runs(text):
        ws, unit = _split(text[a:b]), _UNIT_NEXT.match(text, b)
        end = unit.end() if unit else b
        big = ws[0] in _SCALE or ws[0] in _LOTS
        front = big and (_DIGITS_BEFORE.search(text[:a]) or _VAGUE_BEFORE.search(text[:a]))
        v = _value(ws) if not {*ws} & (_LOTS | _PARTS_OF) else None
        if front:
            odd.append((front.start(), end))
        elif v:
            read.append((a, b, *v))
        elif len(ws) > 1 and ({*ws} & (_LOTS | _PARTS_OF) or ws[-1] in _NTH or unit and unit[0][0] != "-" or re.search(r"\w\s*[-\u2010\u2011\u2013]", text[a:b])):
            odd.append((a, end))
        elif len(ws) > 1:                                       # "one two-year bond": words that only stand side by side
            read += [(a + m.start(), a + m.end(), *_value([m[0].lower()])) for m in _WORD.finditer(text[a:b])]
        elif ws[0] in _LOTS and unit:
            odd.append((a, end))
    # "one crore twenty-five lakh" is one amount; neither part of it is
    marks = "".join("#" if any(a <= i < b for a, b, *_ in [*read, *odd]) else ch for i, ch in enumerate(text)) if re.search(r"\b(?:crore|lakh)", text, re.I) else ""
    for m in re.finditer(r"(?:#+|(?<![\d,.])\d[\d,.]*)\s+(?:crores?|lakhs?)\s+(?P<b>#+|\d[\d,.]*)(?P<l>\s+lakhs?\b)?", marks, re.I):
        if m["l"] or "thousand" in text[m.start("b"):m.end("b")].lower():
            odd.append(m.span())
    odd = [(a, b) for a, b in sorted(set(odd)) if not any((c, d) != (a, b) and c <= a and b <= d for c, d in odd)]
    return tuple(x for x in read if not any(a <= x[0] and x[1] <= b for a, b in odd)), tuple(odd)


def unread(text):
    return [text[a:b] for a, b in _scan(text)[1]]


def _hidden(text):
    for a, b in _scan(text)[1]:
        text = text[:a] + _BLANK * (b - a) + text[b:]
    return text


def _plain(expression):
    return " ".join(_split(re.sub(r"(?<=\d),(?=\d)", "", expression)))


# ---------------------------------------------------------------- in the place of the frozen patterns and lists

class _Values:
    """The value of a written number, simple or compound. `nth`: of ordinals, else of cardinals."""

    def __init__(self, nth):
        self.nth = nth

    def _of(self, raw):
        ws = _split(raw)
        v = _value(ws) if ws and all(_WORD.fullmatch(w) for w in ws) and not {*ws} & (_LOTS | _PARTS_OF) else None
        return v[0] if v and v[1] == self.nth else None

    def __contains__(self, raw):
        return self._of(raw) is not None

    def __getitem__(self, raw):
        return self._of(raw)


class _Pattern:
    """`finditer` is all that the frozen readers use. Each result is a match in the text itself, with its true place."""

    def __init__(self, nth, after, digits=None):
        self.nth, self.after, self.digits = nth, after, digits and re.compile(digits, re.I)

    def finditer(self, text):
        if self.digits:
            yield from self.digits.finditer(_hidden(text))
        for a, b, _, nth in _scan(text)[0]:
            m = re.compile(f"(?P<{'w' if nth else 'n'}>{re.escape(text[a:b])}){self.after}", re.I).match(_hidden(text), a) if nth == self.nth else None
            if m:
                yield m


# up to two words before the unit, or the end of a range: "one to three years"
_BETWEEN = rf"\s+(?:(?:(?!and\b|or\b|per\b|of\b|(?:{_ANY})\b)[a-z][a-z-]*\s+){{1,2}}?|to\s+(?:{'|'.join([*_ONES, *_TENS])})(?:[\s-]+(?:{'|'.join(_ONES)}))?\s+)" + CC1._UNIT + r"\b"
_words = lambda base: lambda text: base(_hidden(text))

_M = C3.revised(C3)                                             # its own instances of the frozen checks, with the r7.2 corrections
CC, C2 = _M.CC, _M.C2
vars(CC).update(_WORDS=_Values(False), _WNUM=_Pattern(False, r"\s+" + CC1._UNIT), numbers=_words(CC.numbers))
vars(C2).update(_ORD=_Values(True), _ORDINAL=_Pattern(True, r"\b", r"(?<![\d,.])(?P<n>\d{1,3})(?:st|nd|rd|th)\b(?P<w>(?!))?"), _SPREAD=_Pattern(False, _BETWEEN, r"\b(?P<n>\d[\d,]*(?:\.\d+)?)" + _BETWEEN),
                quantities=_words(C2.quantities), CLAIM_CHECK_VERSION=CLAIM_CHECK_VERSION)
_check_item = C2.check_item


def check_item(ev, field, text, cites=(), contract=C21.CONTRACT):
    r = _check_item(ev, field, text, cites, contract)
    if field not in ("claims", "conflicts"):
        return r
    own = {_plain(x) for s in CC._own_words(ev, [c for c in r["cites"] if c in ev.sources], [], field) for x in unread(s)}
    found = r["findings"] + [{"check": "number_not_read", "outcome": "unresolved", "why": f"'{x}' cannot be read as one number, and the cited text does not have it", "expression": x} for x in dict.fromkeys(unread(text)) if _plain(x) not in own]
    return {**r, "findings": found, "outcome": "violation" if r["outcome"] == "violation" else "unresolved" if found else "consistent", "decision": C2._decision(found)}


C2.check_item = check_item                                      # `check_answer` of this instance asks this one
CONTRACT, OLD_CONTRACT, BOUNDS = C2.CONTRACT, C2.OLD_CONTRACT, C2.BOUNDS
Evidence2, read_output, check_answer, quantities, dates, numbers = C2.Evidence2, C2.read_output, C2.check_answer, C2.quantities, CC.dates, CC.numbers
