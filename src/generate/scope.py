"""S8-A: conservative institution-scope annotation of evidence (contract `SCOPE_VERSION`).

    ix = ScopeIndex.load()
    rec = ix.member_scope(document_id, chunk_id, clause_ref, asked, validity=..., segment=(first, last))

Read-only: it changes no candidate, ranking, eligibility or role, and adds no retrieval filter. Scope
comes from the corpus's own words, never from a title, a mention, an addressee line or evaluation data.

**Revision 2 (C78).** Revision 1 read one sentence of one chunk, and only under an "Applicability"
heading, so 12952's whole statement was lost. It is kept unchanged as `scope_v1.py`, to reproduce r2 to r4.

**Revision 3 (C86)**, from `scope-audit-2.json`. Revision 2 is kept as `scope_v2.py`, to reproduce r5. Four defects:
"it has been decided to extend the same to Government NBFCs" was not read (12543); nor was "the instructions,
contained in the master circular, are applicable" (8168); an item of a compilation that says "this circular" gave
its scope to the whole page (5073, 5825, 8160, 9005, 9835); and "NBFC being a Core Investment Company ..., which is
not systemically important" was also recorded without its condition (6585, 7409, 9082, 9773, 9830).

**The applicability block.** The text of a document is joined over its parts and chunks. A *document
statement* says that "These Directions" (or this circular, or the provisions of these Directions) apply,
or do not apply, or partly apply, to somebody. The block starts there and runs over its lists, the further
statements, provisos, notes and definitions that follow it directly. "Application To all Scheduled Commercial
Banks (except ...)", a heading with its groups and no verb, is such a statement too. `quote` is that text, whole and
unchanged; the groups below are read from it and never replace it.

| field | meaning |
|---|---|
| `categories` | groups the statement includes: `{category, detail, raw, narrowed_by}` |
| `excluded` | groups it says it does not apply to, by a statement, an "except" or a definition |
| `partly` | groups to which only some provisions apply |
| `narrowed_by` | the source's words that limit a group to part of the category ("having an asset size of ..."), else null |
| `reach` | `document`; `instrument` when the page reprints Directions under a letter: earlier passages get no scope from it; `item` when it stands in one item of a compilation: only that item's passages get it |

A group outside the query parser's four categories is recorded as `other` in its own words (All India
Financial Institutions, auditors of an NBFC). There is no ontology.

**Never promoted.** A sentence about "this Chapter", "Part A" or "paragraphs 16 and 18", one about loans or
exposures, one quoted because it is being inserted into another Direction, and one that stands in a later
Part or Chapter (except "these directions shall not apply to ...": it only excludes, so it leaves the scope unsettled). They are only counted (`other_statements`).

**Eligibility.** A statement supplies scope only if its own text is valid wherever the passage is valid
in the period asked about, and is not inside a masked provision. Statements never cross documents, and
one page is one version (`document_version`).

**Unknown** (`absence`):

| value | meaning |
|---|---|
| `no_applicability_wording_in_text` | our copy has no form of "apply", "applicable", "scope of" or "extent of": the page does not say |
| `wording_present_no_document_statement_found` | such words exist, and these rules read no document statement in them. It may still say so |
| `statement_is_for_another_instrument_on_the_page` | see `reach` |
| `statement_is_for_another_item_of_the_page` | see `reach` |
| `statement_not_eligible_for_this_period` | see eligibility |

**Comparison** (`compare`), per positive category of the question:

| outcome | when |
|---|---|
| `match` | the statement includes exactly this category, not narrowed. Its exceptions and exclusions stand in `caveat` |
| `mismatch` | it excludes the whole category, or names only other, known categories |
| `overlap_not_established` | it covers a part, a sub-type, an overlapping category (HFC and NBFC, CIC and NBFC), or applies only partly |
| `scope_not_established` | no usable statement, an unsettled one, or a group outside the vocabulary |

A `mismatch` is not staleness (F16). HFCs and NBFCs are never treated as exclusive.
"""
import collections
import json
import pathlib
import re

from src.generate import scope_v1
from src.generate.scope_v1 import (OUTCOMES, OVERLAP, STATUSES, _digest, heading_exclusion,  # noqa: F401
                                   question_categories)
from src.parse.chunk import core_text
from src.retrieve.query_refs import extract_institutions

SCOPE_VERSION = "s8-scope-3"
ROOT = pathlib.Path(__file__).resolve().parents[2]
ABSENCE = ("no_applicability_wording_in_text", "wording_present_no_document_statement_found",
           "statement_is_for_another_instrument_on_the_page", "statement_not_eligible_for_this_period",
           "statement_is_for_another_item_of_the_page")
MAX_BLOCK = 6000

_THING = r"(?:directions?|guidelines|instructions|circular|regulations)"
_VERB = (r"(?:shall|will|would|are|is|do|does)\s*(?:,\s*unless\s+otherwise\s+provided\s*,\s*)?\s+(?P<neg{n}>not\s+)?(?:also\s+|equally\s+|only\s+)?"
         r"(?:be\s+)?(?P<part{n}>partly\s+)?(?:applicable|apply)\s+(?:only\s+)?(?:to|for)\b(?!\s+(?:or\s+in\s+relation|registration|them\b))")
_ASIDE = r"(?:\s*,?\s*(?P<exc>(?:except|save|other\s+than)\b[^.;:]{1,160}?)\s*,?)?"
_DOC = re.compile(
    r"(?P<head>\b(?-i:(?:Scope\s+of\s+)?Appli(?:cation|cability))\s*:?\s+(?-i:To)(?=\s+all\b))"        # a heading with its groups and no verb
    r"|(?P<what>(?:All\s+)?(?:The\s+)?provisions\s+(?:contained\s+in|of)\s+(?:these|this)\s+" + _THING + r"(?:\s*/\s*" + _THING + r")?"
    r"|(?:The\s+)?(?:guidelines|instructions)\s*,?\s+contained\s+in\s+(?:this|the\s+master)\s+circular"
    r"|\bThe\s+(?:Master\s+)?Directions"
    r"|\b(?-i:The(?:\s+[A-Z]\w+){1,3})\s+Framework"
    r"|\b(?:These|This)\s+(?:Master\s+)?" + _THING + r")" + _ASIDE + r"\s*,?\s+" + _VERB.format(n="") +
    r"|\bit\s+has\s+been\s+decided\s+to\s+extend\s+the\s+same\s+to\b", re.I)                                   # 12543
_LOCAL = re.compile(
    r"\b(?:(?:The|All)\s+)?(?:(?:prudential|conduct[- ]related)\s+)?(?:directions?|instructions?|provisions?|requirements?|regulations?|norms)\s+(?:of\s+these\s+directions\s+)?"
    r"(?:contained\s+|prescribed\s+|made\s+)?(?:in|under|of)\s+(?:this|the\s+)?\s*(?:Part|Chapter|sub-?paragraphs?|paragraphs?|paras?|clauses?|sections?)\b[^.;:]{0,120}?\s" + _VERB.format(n="2") +
    r"|\bNothing\s+contained\s+in\s+(?:paragraphs?|paras?|clauses?)\b[^.;:]{0,80}?\sshall\s+(?:be\s+applicable|apply)\s+to\b"
    r"|\b(?:paragraphs?|paras?)\s+\d[^.;:]{0,120}?\s" + _VERB.format(n="3"), re.I)
_NOTE = re.compile(r"[\"“‘(\[]?\s*(?:Provided\s+(?:further\s+)?that|However|Note\s*:|Explanation\b|The\s+entities\s+mentioned)", re.I)
_DEFINES = re.compile(r"(?:For\s+the\s+purposes?\s+of\s+these\s+\w+\s*,\s*[‘'\"“][^’'\"”]{2,80}[’'\"”]\s+means?\b|In\s+this\s+context\s*,[^.;:]{2,120}?\s(?:shall\s+)?means?\b)", re.I)
_OPENING = re.compile(r"\bThese\s+directions\s*,?\s*(?:shall|may)\s+be\s+(?:known\s+as|called)\b|\bRESERVE\s+BANK\s+OF\s+INDIA\s+DEPARTMENT\s+OF\b", re.I)
_LETTER = re.compile(r"\bDear\s+(?:Sir|Madam)", re.I)
_DIVISION = re.compile(r"\b(?:PART|Part|CHAPTER|Chapter)\s*[-–—]?\s*(?P<n>[IVX]+|[A-H]|\d+)\b(?=\s*(?:[-–—:.]|\s[A-Z]))")
_SCOPE_HEAD = re.compile(r"(?:applicab|scope|extent)\w*[^.;]{0,60}[:.]?\s*(?:\(?\d+(?:\.\d+)*[).]?\s*){0,3}$", re.I)
_INSERTED = re.compile(r"(?:insert|substitut|added|amended|read\s+as|namely)", re.I)
_WORDING = re.compile(r"\bappl(?:y|ies|icab\w*)\b|\b(?:scope|extent)\s+of\b", re.I)
_SELF = re.compile(r"(?:guidelines|instructions)\s+contained\s+in\s+this\s+circular", re.I)
_COMPILES = re.compile(r"\bmaster\s+circulars?\b|\bconsolidat(?:es?|ed|ion)\b", re.I)
_NUMBERED = re.compile(r"\d{1,2}\.\s+\S")
_END = re.compile(r"(?<!\bviz)(?<!\bNo)(?<!\bNos)(?<!\bRs)(?<!\bi\.e)(?<!\be\.g)(?<!\bpara)(?<!\bparas)(?<!\bStat)\.(?=[\s\"”’')\]]|$)|;(?!\s*(?:but\s*)?\[)|\n"
                  r"|(?=,?\s+Definitions\b)|(?=\s*\([ivx]+\)\s*(?:The\s+provisions|These\s+Directions)\b)|\](?=\s+[A-Z]\.\s)")
_SKIP = re.compile(r"(?:[\s;,.*\"”’'\])]|\d{1,2}\s*\[|\[|\((?:[ivxl]+|[a-z]|\d{1,2})\)|\d{1,2}(?:\.\d{1,2})*\.?\s|(?:and|but)\s)*", re.I)
_ITEM = re.compile(r"\s*(?:\((?P<p>[ivxl]+|[a-z]|\d{1,2})\)\.?|(?P<q>[ivxl]+|[a-z])\s?\)\.?|(?P<d>[ivxl]+|[a-z])\.(?=\s)|(?P<n>\d+(?:\.\d+)+)\.?(?=\s))\s*", re.I)
_MEMBER = re.compile(r",|;|/|&|\band\b|\bor\b", re.I)
_WHERE = re.compile(r"\b(?:where|that|who|whose)\b", re.I)
_BODY = re.compile(r"\b(?:compan(?:y|ies)|banks?|institutions?|auditors?|entit(?:y|ies)|dealers?|funds?|co-?operatives?|(?-i:[A-Z]{3,}s?))\b", re.I)
_BLANK = [re.compile(x, re.I) for x in (
    r"\(\s*(?:hereinafter|henceforth|hereafter|referred\s+to)[^)]*\)", r",?\s*\b(?:hereinafter|henceforth|hereafter)\b.*$", r",?\s*that\s+is\s+to\s+say\b.*$",
    r"\bregistered\s+(?:with|under)\b[^;]*?(?=,\s+(?:which|having)\b|\s+(?:which|having|not\s+availing)\b|\s*;|\s*$)",
    r"\b(?:as\s+)?defined\s+(?:in|under|at)\b.*?(?=\s+(?:and\s+(?:accepting|not|having)|which\b|having\b|whose\b)|;|\]?\s*$)",
    r"\bwhether\s+accepting\s+deposits\s+or\s+not\b", r",?\s*for\s+all\s+layers\s+unless\s+specified\s+otherwise", r",?\s*as\s+per\s+(?:its|the)\s+last\s+audited\s+balance\s+sheet",
    r"\bin\s+India\b", r",?\s*\b(?:for\s+(?:the\s+)?financial\s+year|in\s+respect\s+of|with\s+effect\s+from|w\.e\.f)\b.*$")]
_EXCEPT = re.compile(r"(?:,\s*)?(?:;\s*)?(?:\bbut\s*)?(?:"
                     r"\[\s*(?:except|excluding|other\s+than)\b\s*(?P<a>[^\]]*)\]"
                     r"|\(\s*(?:except|excluding|other\s+than)\b\s*(?P<b>(?:[^()]|\([^()]*\))*)\)"
                     r"|\b(?:except(?:\s+for)?|excluding|other\s+than)\b\s*(?P<c>.*?)(?=\s+and\s+(?:accepting|having|not|which)\b|;|$))", re.I | re.S)
_INCLUDING = re.compile(r"\(\s*including\b(?P<x>[^()]*(?:\([^()]*\)[^()]*)*)\)", re.I)
_LINK = re.compile(r"\b(?:of|as|by|under|with|holding|being|in|to|from|which|having|not|for)\b", re.I)
_FILLER = re.compile(r"\b(?:every|all|any|the|such|an?|and|or|including|both|also|following|mentioned|below|viz)\b|[\s,;:.()\[\]‘’“”'\"/&*–—-]|\b\d{1,2}\b", re.I)
_QUALIFIER = re.compile(r"unless\s+specified\s+otherwise|unless\s+otherwise\s+provided|as\s+specified\s+in\s+the\s+relevant\s+paragraphs", re.I)


# ---------------------------------------------------------------- groups in a phrase

def _blank(s, rx):
    return rx.sub(lambda m: " " * len(m[0]), s)


def _alias(s):
    """Blank "(NBFC-MFI)" after a name, and give the sub-type it states: [(position, detail)]."""
    out = []

    def one(m):
        got = extract_institutions(m[1])
        part = re.fullmatch(r"([A-Z]{2,})-NBFCs?", m[1].strip())
        if part:
            out.append((m.start(), part[1].lower()))
            return " " * len(m[0])
        if len(got) == 1 and not _LINK.search(m[1]) and not re.search(r"\b(?:including|excluding|except)\b", m[1], re.I):
            out.append((m.start(), got[0].detail))
            return " " * len(m[0])
        return m[0]
    return re.sub(r"\(([^()]{2,40})\)", one, s), out


def _short(s, n=140):
    s = re.sub(r"\]\s*\d{0,2}\s*$", "", re.sub(r"\s+", " ", s).strip()).strip(" ,;:.-–—[]*‘’“”'\"")
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " ..."


def _other(text):
    """The words of a group our four categories do not hold, or None when no body is named."""
    head = re.split(r"\s\(|\(|\bregistered\b|\bdefined\b|\bas\s+defined\b|\bwhich\b|\bviz\b|\bunder\b|,", text, maxsplit=1)[0]
    head = re.sub(r"^(?:[\s‘“'\"\[]*(?:\d{1,2}\s*\[)?\s*(?:every|all(?!\s+India\b)|any|the|such|an?|to)\s+)+", "", " " + head + " ", flags=re.I)
    head = _short(head)
    m = _BODY.search(head)
    if not m or _LINK.search(head[:m.start()]) or _WHERE.search(head[:m.start()]):
        return None
    return {"category": "other", "detail": None, "raw": head, "narrowed_by": None}


def groups(text):
    """(included, excluded) groups of one phrase or list item."""
    excluded = []
    v = re.search(r"\bviz\b", text, re.I)
    if v and not extract_institutions(text[:v.start()]):
        text = text[:v.start()]                             # "All India Financial Institutions viz. EXIM Bank, ...": members, not groups

    def cut(m):
        inner = _blank(m["a"] or m["b"] or m["c"] or "", _BLANK[4])
        for part in re.split(r"\s*(?:,|;|\band\b|\bor\b|\([ivx]+\))\s*", inner):
            got = groups(part)[0] if part.strip(" ‘’\"'[]–-") else []
            those, before = re.match(r"\s*those\s+(.+)", part, re.I), extract_institutions(text[:m.start()])
            if those and not got and len({c.category for c in before}) == 1:     # "Government NBFCs (except those in Base Layer)"
                got = [{"category": before[-1].category.value, "detail": before[-1].detail, "raw": before[-1].raw, "narrowed_by": _short(those[1])}]
            excluded.extend(got or ([{"category": "other", "detail": None, "raw": _short(part), "narrowed_by": None}] if re.search(r"[A-Za-z]{3}", part) else []))
        return " " * len(m[0])
    s = _EXCEPT.sub(cut, text)
    inside = []

    def within(m):
        inside.append((m.start(), groups(m["x"])[0]))
        return " " * len(m[0])
    s = _INCLUDING.sub(within, s)
    for rx in _BLANK:
        s = _blank(s, rx)
    s, alias = _alias(s)
    cats = [m for m in extract_institutions(s)]
    if not cats:
        o = _other(s)
        return ([o] if o else []), excluded
    if _LINK.search(s[:cats[0].span[0]]) and not re.search(r"\bfollowing\b[^,;:]*$", s[:cats[0].span[0]], re.I):
        o = _other(s)
        return ([o] if o else []), excluded
    start = 0
    if len(cats) > 1 and cats[0].detail is None and re.fullmatch(r"\s+being\s+an?\s+", s[cats[0].span[1]:cats[1].span[0]], re.I):
        cats, start = cats[1:], cats[1].span[0]             # "an NBFC being a Core Investment Company": one group, the narrower one
    heads, at = [cats[0]], start
    for c in cats[1:]:
        between = s[heads[-1].span[1]:c.span[0]]
        if c.category == heads[-1].category and re.search(r",\s*which\s+(?:is|are)\s+(?:not\s+)?(?:an?\s+)?[\w\s-]*$", between, re.I):
            continue                                        # "..., which is not a systemically important CIC": a condition of the same group
        if _LINK.search(re.sub(r"\bin\s+respect\b.*", "", between)) and not re.search(r"(?:,|\band\b)\s*(?:all|every|the)?\s*[\w\s-]*$", between, re.I):
            continue                                        # "NBFC holding ... as 'Type I NBFC'": still the first group
        heads.append(c)
    out = []
    for i, c in enumerate(heads):
        pre = s[at:c.span[0]]
        end = heads[i + 1].span[0] if i + 1 < len(heads) else len(s)
        post = s[c.span[1]:end]
        if i + 1 < len(heads):                              # words after the last separator describe the next group
            k = max([m.start() for m in re.finditer(r",|;|/|&|\band\b|\bor\b|\(including\b|\bincluding\b", post, re.I)] or [len(post)])
            post, at = post[:k], c.span[1] + k
            post = re.split(r"\bincluding\b", post, flags=re.I)[0]
        detail = c.detail
        m = re.search(r"([A-Za-z][A-Za-z ]*)-\s*$", pre)
        if m and detail is None:                            # "IDF-NBFC", "Infrastructure Debt Fund-Non-Banking Financial Company"
            detail, pre = re.sub(r"^(?:(?:every|all|any|the|an?)\s+)+", "", m[1].strip().lower()), pre[:m.start()]
        m = re.match(r"\s*[-–—]\s*([A-Za-z][A-Za-z ]{1,40}?)(?=\s*(?:$|[,;(.]|\s{2}|registered\b))", post)
        if m and detail is None:                            # "Non-Banking Financial Company - Factor"
            detail, post = m[1].strip().lower(), post[m.end():]
        named = [d for p, d in alias if c.span[1] <= p < end and d]
        if c.category.value == "nbfc" and named:
            detail = named[0]
        listed = []
        if i == 0:                                          # "(including Microfinance Institutions and HFCs)": a member before the first known name
            cutat = max([m.start() for m in re.finditer(r",|;|/|&|\band\b|\bor\b", pre, re.I)] or [0])
            listed = [o for o in map(_other, _MEMBER.split(pre[:cutat])) if o] if cutat else []
            pre = pre[cutat:] if listed else pre
        if i + 1 == len(heads) and re.match(r"\s*(?:,|/|&|and\b|or\b)", post, re.I):
            more = [o for o in map(_other, _MEMBER.split(post)) if o]
            listed, post = listed + more, "" if more else post
        limits = [_short(x) for x in (pre, post) if re.search(r"[A-Za-z]{2}", _FILLER.sub("", x))]
        out.append({"category": c.category.value, "detail": detail, "raw": _short(text[c.span[0]:c.span[1]]), "narrowed_by": "; ".join(limits) or None})
        for p, gs in inside:                                # "NBFCs (including HFCs) in the Upper Layer": the limit holds for both
            if c.span[1] <= p < end:
                own = out[-1]["narrowed_by"]
                out += [{**g, "narrowed_by": "; ".join(x for x in (g["narrowed_by"], own) if x) or None} for g in gs]
        out += listed
    return out, excluded


# ---------------------------------------------------------------- the block

def _sentence_end(t, i):
    j = i
    while True:
        m = _END.search(t, j)
        if not m:
            return len(t)
        o = t.rfind("[", i, m.end())                        # a "[Excluding - (i) ...; (ii) ...]" is one phrase
        c = t.find("]", o) if o != -1 else -1
        if m[0] == ";" and o != -1 and t.find("]", o, m.end()) == -1 and c != -1 and c - o < 600:
            j = c
            continue
        return m.end()


def _reach(t, i):
    """The end of a sentence whose list runs on over semicolons, dashes and lines."""
    e = _sentence_end(t, i)
    while e < len(t) and e - i < 2500 and re.search(r"(?:[;:,–-]|\bit\s+is|\bto|\bin|\band|\bexcept)\s*$", t[i:e]):
        e = _sentence_end(t, e + 1)
    return e


def _document_statement_in(t, a, b):
    return any(not _part_of_a_phrase(t, m.start()) for m in _DOC.finditer(t, a, b))


ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx"]


def _next_label(style, label):
    if style == "n":
        a, b = label.rsplit(".", 1)
        return f"{a}.{int(b) + 1}"
    if label.isdigit():
        return str(int(label) + 1)
    if label in ROMAN and style_is_roman(label):
        return ROMAN[ROMAN.index(label) + 1] if ROMAN.index(label) + 1 < len(ROMAN) else None
    return chr(ord(label) + 1) if len(label) == 1 and label < "z" else None


def style_is_roman(label):
    return label in ROMAN and label not in ("c", "d")


def _first_item(t, i):
    m = _ITEM.match(t, i)
    first = m and next(((k, m[k]) for k in "pqdn" if m[k]), None)
    return (m, first) if first and (first[1] in ("i", "a", "1") or (first[0] == "n" and first[1].endswith(".1"))) else (None, None)


def _items(t, i):
    """The items of a list that starts at `i`: ([(start, end)], end of the list)."""
    m, first = _first_item(t, i)
    if not first:
        j = i                                               # no numbers: items end with ";", the list with "."
        while j < len(t) and t[j].isspace():
            j += 1
        out = []
        while j < len(t):
            k = _sentence_end(t, j)
            while t[k - 1] == "\n" and not t[j:k].strip():
                j, k = k, _sentence_end(t, k)
            out.append((j, k))
            j = k
            if t[k - 1] != ";":
                break
            while j < len(t) and t[j].isspace():
                j += 1
        return out, j
    kind, label = first
    out, start = [], m.end()
    while True:
        nxt = _next_label(kind, label)
        k = None
        if nxt:
            shape = {"p": rf"\({nxt}\)", "q": rf"{nxt}\s?\)", "d": rf"{nxt}\.(?=\s)", "n": rf"{re.escape(nxt)}\.?(?=\s)"}[kind]
            k = re.compile(rf"(?:(?<=[\s;,.])|(?<=and)){shape}\.?\s*").search(t, start, min(len(t), start + 1500))
        if k is None or _document_statement_in(t, start, k.start()):
            e = _sentence_end(t, start)
            if re.search(r"(?:\bexcept|[:–-])\s*$", t[start:e]):
                e = _reach(t, start)
            return out + [(start, e)], e
        out.append((start, k.start()))
        start, label = k.end(), nxt


def _statement(t, m):
    """One document statement: its end, its polarity and its groups."""
    i, j = m.end(), m.end()
    kind = "partly" if m["part"] else "excluded" if m["neg"] else "included"
    out = {"included": [], "excluded": [], "partly": [], "limits": [], "reasons": []}
    k = _sentence_end(t, j)                                 # the subject: to a full stop, or to the ":" that opens a list
    c = re.compile(r":|\s[-–]\s*\n|\s[-–]\s(?=every\b|an?\s)").search(t, j, k)
    if c:
        subject, listed = t[i:c.start()], c.end()
        if listed < len(t) and re.match(r"\s*-", t[listed:]):
            listed += re.match(r"\s*-", t[listed:]).end()
    else:
        subject, listed = t[i:k], None
    follows = re.search(r"\bfollowing\b(?!\s+conditions)|\bmentioned\s+below\b|\b(?:extended|undertaken)\s+by\s*$", subject, re.I)
    if listed is None and follows and _first_item(t, k)[1]:    # "for the following (i) ..."
        listed = k
    if listed is not None and not follows and subject.strip(" -\n"):
                                                            # conditions of a group already named: quoted, not read as groups
        spans, end = _items(t, listed)
        inc, exc = groups(subject)
        out[kind] += inc
        out["excluded"] += exc
        return end, out
    if listed is None:
        inc, exc = groups(subject)
        out[kind] += inc
        if kind != "excluded":
            out["excluded"] += exc
        return k, out
    spans, end = _items(t, listed)
    before = re.sub(r"\([^)]*\)", " ", re.split(r"\bfollowing\b", subject, flags=re.I)[0])
    if re.search(r"\bcategories\s+mentioned\s+below\b", subject, re.I):
        inc, _ = groups(re.sub(r"\bexcept\s+the\s+categories\s+mentioned\s+below\b", "", subject, flags=re.I))
        out[kind] += inc
        for a, b in spans:
            first = re.split(r"\bas\s+they\b|\bare\b|\bas\s+defined\b|,", t[a:b], maxsplit=1)[0]
            for part in re.split(r"\band\b", first):
                o = groups(part)[0] or [_other(part)]
                out["excluded"] += [x for x in o if x]
        return end, out
    if re.search(r"[A-Za-z]{3}", _FILLER.sub("", before)):
        out["limits"].append(_short(before))
    for a, b in spans:
        if re.match(r"\s*(?:These|The\s+entities)\b", t[a:b]):
            continue
        if kind == "partly":
            seen = {}
            for g in extract_institutions(t[a:b]):
                tail = _short(re.split(r"[’;.]", t[a:b][g.span[1]:])[0])
                keep = re.match(r"having\b|which\b|not\b", tail)
                seen.setdefault((g.category.value, g.detail), {"category": g.category.value, "detail": g.detail, "raw": g.raw, "narrowed_by": tail if keep else None})
            out["partly"] += list(seen.values())
            continue
        inc, exc = groups(t[a:b])
        out[kind] += inc
        if kind != "excluded":
            out["excluded"] += exc
        if not inc:
            out["reasons"].append(f"a list item names no group that could be read: {_short(t[a:b], 60)}")
    return end, out


def _institutional(st):
    return any(st[k] for k in ("included", "excluded", "partly"))


def _quoted(t, i):
    """Is this sentence the text of a clause being inserted into another instrument?"""
    before = t[max(0, i - 400):i]
    return bool(re.search(r"[\"“‘']\s*(?:\(\w{1,4}\)\s*)?$", before) and _INSERTED.search(before[-260:]))


def _part_of_a_phrase(t, i):
    return bool(re.search(r"\b(?:of|in|under|by|with|from|to|and)\s+$", t[max(0, i - 12):i], re.I))


def _block(t, m):
    """Read forward from the first document statement."""
    end, st = _statement(t, m)
    acc = {k: list(v) for k, v in st.items()}
    exceptions = [m["exc"].strip()] if m["exc"] else []
    exceptions = [re.sub(r"^(?:except|save|other\s+than)\s+", "", x, flags=re.I) for x in exceptions]
    while end - m.start() < MAX_BLOCK:
        p = _SKIP.match(t, end).end()
        d = _DOC.match(t, p)
        if d:
            end, st = _statement(t, d)
            for k, v in st.items():
                acc[k] += v
            if d["exc"]:
                for g in st["excluded"]:                    # "except paragraph 19 shall not apply": the group keeps those provisions
                    g["narrowed_by"] = "; ".join(x for x in (g["narrowed_by"], "not for " + re.sub(r"^except\s+", "", d["exc"], flags=re.I)) if x)
            continue
        if _LOCAL.match(t, p) or _NOTE.match(t, p):
            end = _reach(t, p)
            continue
        if _DEFINES.match(t, p):
            end = _sentence_end(t, p)
            acc["excluded"] += groups(t[p:end])[1]
            continue
        break
    q = t[m.start():end].rstrip(" \n;,")
    quals = list(dict.fromkeys(x.lower() for x in (re.sub(r"\s+", " ", y[0]) for y in _QUALIFIER.finditer(q))))
    if end - m.start() >= MAX_BLOCK:
        acc["reasons"].append("the applicability block was not read to its end")
    return {"start": m.start(), "end": m.start() + len(q), "quote": q, "exceptions": exceptions, "qualifiers": quals, **acc}


def _document_text(chunks):
    t, marks, last = "", [], None
    for c in chunks:
        same = c.get("part_index", 1) != 1 and last is not None
        t += "" if not t else " " if same else "\n"
        marks.append((len(t), c["chunk_id"], c.get("clause_ref")))
        t += core_text(c) if "overlap_chars" in c else c["text"]
        last = c
    return t, marks


_LOOSE = re.compile(r"These\s+guidelines\b", re.I)


def _same_groups(a, b):
    key = lambda x: [sorted((g["category"], g["detail"] or "", g["narrowed_by"] or "") for g in x[k]) for k in ("included", "excluded", "partly")] + [x["limits"]]
    return key(a) == key(b)


def _item_of(chunks, marks, ch):
    """The chunks of the numbered item in which the chunks `ch` stand; without numbered headings, `ch` alone."""
    ids = [x[1] for x in marks]
    numbered = [i for i, c in enumerate(chunks) if _NUMBERED.match(c.get("clause_ref") or "")]
    a, z = ids.index(ch[0]), ids.index(ch[-1])
    start, stop = max([i for i in numbered if i <= a], default=None), min([i for i in numbered if i > z], default=None)
    return list(ch) if start is None or stop is None else ids[start:stop]


def read_document(chunks, version=None):
    """(blocks, number of other statements, wording present?) of one document. Pure."""
    t, marks = _document_text(chunks)
    where = lambda i: next(x for x in reversed(marks) if x[0] <= i)
    openings, blocks, other = [m.start() for m in _OPENING.finditer(t)], [], 0
    for m in _DOC.finditer(t):
        if blocks and m.start() < blocks[-1]["end"]:
            continue
        if m["what"] is not None and _part_of_a_phrase(t, m.start()):
            continue
        end, st = _statement(t, m)
        if _quoted(t, m.start()) or not _institutional(st):
            other += 1
            continue
        start = max([o for o in openings if o < m.start()], default=0)
        since = blocks[-1]["end"] if blocks and blocks[-1]["start"] >= start else start
        div = [d["n"] for d in _DIVISION.finditer(t, since, m.start())]
        # In a later Part only an exclusion from "these directions" themselves is read, and only if nothing was found before.
        # It names nobody who is covered, so its status is always unsettled: it can narrow what we say, never widen it.
        exclusion = m["neg"] and not blocks and re.search(r"\bth(?:ese|is)\s+(?:master\s+)?directions?\b", m["what"] or "", re.I)
        if exclusion:
            pass
        elif (div and blocks and blocks[-1]["start"] >= start) or (div and div[-1] not in ("I", "A", "1") and not _SCOPE_HEAD.search(t[max(0, m.start() - 160):m.start()])):
            other += 1                                      # it stands inside a later Part or Chapter
            continue
        b = _block(t, m)
        b["opening"] = start
        what = (m["what"] or "this circular").lower()
        named = "direction" in what or "this circular" in what or "master circular" in what or "framework" in what
        if not named and not _SCOPE_HEAD.search(t[max(0, m.start() - 160):m.start()]):
            b["reasons"].append("it is not clear what \"" + m["what"] + "\" covers")
        blocks.append(b)
    other += sum(not any(b["start"] <= m.start() < b["end"] for b in blocks) for m in _LOCAL.finditer(t))
    out = []
    for i, b in enumerate(blocks):
        if i and _same_groups(blocks[0], b) and not blocks[0]["reasons"] and _LOOSE.match(b["quote"]):
            other += 1                                      # "These guidelines are equally applicable to NBFCs" repeats the statement read before
            continue
        letter = _LETTER.search(t, 0, b["start"]) or re.compile(r"\bTo,?\s+All\b").search(t, 0, min(600, b["start"]))
        prior = [x for x in blocks[:i] if x["opening"] == b["opening"]]
        reach = "instrument" if letter and "circular" not in b["quote"][:60].lower() and (b["opening"] > letter.start() or i or len(blocks) > 1) else "document"
        ch = [x[1] for k, x in enumerate(marks) if x[0] < b["end"] and (marks[k + 1][0] if k + 1 < len(marks) else len(t) + 1) > b["start"]]
        w = where(b["start"])
        item = None
        if reach == "document" and _SELF.match(re.sub(r"^The\s+", "", b["quote"])) and len(chunks) > 1 and _COMPILES.search(t[:2500]):
            reach, item = "item", _item_of(chunks, marks, ch)
        spans = {}
        for k, x in enumerate(marks):
            if x[1] in ch:
                stop = marks[k + 1][0] if k + 1 < len(marks) else len(t)
                spans[x[1]] = [max(b["start"], x[0]) - x[0], min(b["end"], stop) - x[0]]
        reasons = list(dict.fromkeys(b["reasons"]))
        if not b["included"]:
            reasons.append("it only says whom the document does not cover" if b["excluded"] else "it names no group that could be read")
        limit = "; ".join(b["limits"]) or None
        out.append({"chunk_id": w[1], "clause_ref": w[2], "quote": b["quote"], "reach": reach, "document_version": version,
                    "statement_chunks": spans, "categories": b["included"], "excluded": b["excluded"], "partly": b["partly"],
                    "limited_to": limit, "unlocated_exceptions": b["exceptions"], "qualifiers": b["qualifiers"], "ambiguity": reasons,
                    "status": "ambiguous_or_mixed" if reasons else "explicit_applicable",
                    "from": b["opening"] if b["opening"] and reach == "instrument" else b["start"] if reach == "instrument" else 0, "item": item})
        if prior and reach == "document":
            for x in out:
                x["status"] = "ambiguous_or_mixed"
                x["ambiguity"] = list(dict.fromkeys(x["ambiguity"] + ["the page holds more than one statement for the whole document"]))
    for i, b in enumerate(out):                             # an instrument ends where the next one starts
        later = [x["from"] for x in out[i + 1:] if x["from"] > b["from"]] + [o for o in openings if o > blocks[i]["end"]]
        stop = min(later, default=len(t) + 1) if b["reach"] == "instrument" else len(t) + 1
        b["covers"] = [x[1] for k, x in enumerate(marks) if (marks[k + 1][0] if k + 1 < len(marks) else len(t) + 1) > b["from"] and x[0] < stop] \
            if b["reach"] == "instrument" else b["item"]
        del b["from"], b["item"]
    return out, other, bool(_WORDING.search(t))


# ---------------------------------------------------------------- the index

class Revision1Index(scope_v1.ScopeIndex):
    """`s8-scope-1`, unchanged, for `evidence.prepare`: only to reproduce r2 to r4. It has no eligibility rule."""

    def member_scope(self, document_id, chunk_id, clause_ref, question_categories, validity=None, segment=None):
        return super().member_scope(document_id, chunk_id, clause_ref, question_categories)


class ScopeIndex:
    """`statements[d]` is the list of applicability blocks of document d. Built once from the parsed chunks."""

    def __init__(self, chunks, documents, windows=None, spans=None):
        self.statements, self.other, self.wording, self.exclusions, self.titles = {}, {}, {}, {}, {}
        self.windows, self.spans = windows or {}, spans or {}
        by = collections.OrderedDict()
        for c in chunks:
            by.setdefault(c["document_id"], []).append(c)
            ex = heading_exclusion(c.get("clause_ref"))
            if ex is not None:
                self.exclusions[c["chunk_id"]] = ex
        for d, cs in by.items():
            meta = documents.get(d, {})
            blocks, other, word = read_document(cs, {"document_id": d, "text_as_of": meta.get("text_as_of"), "issue_date": meta.get("issue_date")})
            if blocks:
                self.statements[d] = blocks
            self.other[d], self.wording[d] = other, word
        for d, meta in documents.items():
            self.titles[d] = [{"category": x.category.value, "detail": x.detail, "raw": x.raw} for x in extract_institutions(meta.get("title") or "")]
        self.fingerprint = _digest({"version": SCOPE_VERSION, "statements": self.statements, "exclusions": self.exclusions,
                                    "other": self.other, "windows": {c: self.windows.get(c) for b in self._blocks() for c in b["statement_chunks"]}})

    def _blocks(self):
        return [b for bs in self.statements.values() for b in bs]

    @classmethod
    def load(cls, root=ROOT):
        root = pathlib.Path(root)

        def rows(*p):
            return [json.loads(x) for x in root.joinpath("data", *p).read_text(encoding="utf-8").splitlines() if x.strip()]
        docs = {d["id"]: d for f in ("documents", "live_documents") for d in rows("parsed", f"{f}.jsonl")}
        windows, spans = {}, {}
        for e in rows("index", "search_entries.jsonl"):
            w = next((x["intervals"] for x in e["windows"] if x["config"] == "dates_and_graph"), [])
            windows.setdefault(e["chunk_id"], []).extend(x for x in w if x not in windows.get(e["chunk_id"], []))
        for s in rows("parsed", "provision_spans.jsonl"):
            if s["applied"] != "not_applied" and s["start_char"] is not None:
                spans.setdefault(s["chunk_id"], []).append((s["start_char"], s["end_char"], s["effective_from"]))
        return cls(rows("parsed", "chunks.jsonl") + rows("parsed", "live_chunks.jsonl"), docs, windows, spans)

    def describe(self):
        st = [b for bs in self.statements.values() for b in bs]
        return {"version": SCOPE_VERSION, "fingerprint": self.fingerprint, "documents_with_statement": len(self.statements), "statements": len(st),
                "explicit_applicable": sum(s["status"] == "explicit_applicable" for s in st),
                "ambiguous_or_mixed": sum(s["status"] == "ambiguous_or_mixed" for s in st),
                "documents_without_applicability_wording": sum(not w for w in self.wording.values()),
                "other_statements_not_promoted": sum(self.other.values()),
                "passages_with_heading_exclusion": len(self.exclusions),
                "source": "the document's own applicability block, and 'not applicable to' clause headings; never titles, mentions or evaluation data"}

    def _eligible(self, b, validity, segment):
        """Is the statement's own text valid wherever this passage is valid in the period?"""
        if not validity or not validity.get("valid_from") or not segment or not all(segment):
            return True                                     # the passage itself has no window to compare with
        a, z = validity["valid_from"], validity["valid_until"]
        first, last = segment
        if a <= first and (z is None or last < z):
            a, z = first, last
            inside = lambda w: w["valid_from"] <= a and (w["valid_until"] is None or z < w["valid_until"])
        else:                                               # a named document shown outside its period: its own period decides
            inside = lambda w: w["valid_from"] <= a and (w["valid_until"] is None or (z is not None and z <= w["valid_until"]))
        for c, (s, e) in b["statement_chunks"].items():
            if c in self.windows and not any(inside(w) for w in self.windows[c]):
                return False
            if any(s < y and x < e and (start is None or start > a) for x, y, start in self.spans.get(c, [])):
                return False
        return True

    def member_scope(self, document_id, chunk_id, clause_ref, question_categories, validity=None, segment=None):
        """The scope record of one source identity, compared with the question's POSITIVE categories."""
        blocks, st, absence = self.statements.get(document_id, []), None, None
        if not blocks:
            absence = ABSENCE[1] if self.wording.get(document_id) else ABSENCE[0]
        else:
            mine = [b for b in blocks if b["covers"] is None or chunk_id in b["covers"]]
            if not mine:
                absence = ABSENCE[4] if all(b["reach"] == "item" for b in blocks) else ABSENCE[2]
            elif not self._eligible(mine[0], validity, segment):
                absence = ABSENCE[3]
            else:
                st = mine[0]
        ex = self.exclusions.get(chunk_id) or heading_exclusion(clause_ref)
        status = st["status"] if st else "not_established"
        if ex is not None:
            status = "mixed" if status == "explicit_applicable" else "explicit_exclusion" if status == "not_established" else status
        g = lambda k: [dict(x) for x in st[k]] if st else []
        return {"status": status,
                "basis": None if st is None else "own_passage" if chunk_id in st["statement_chunks"] else "inherited_from_document_applicability",
                "source": {k: st[k] for k in ("chunk_id", "clause_ref", "quote", "reach", "document_version")} if st else None,
                "categories": g("categories"), "excluded": g("excluded"), "partly": g("partly"), "limited_to": st["limited_to"] if st else None,
                "unlocated_exceptions": list(st["unlocated_exceptions"]) if st else [], "qualifiers": list(st["qualifiers"]) if st else [],
                "ambiguity": list(st["ambiguity"]) if st else [], "absence": absence, "other_statements": self.other.get(document_id, 0),
                "passage_exclusion": ex, "title_mentions": self.titles.get(document_id, []), "title_establishes_scope": False,
                "question_comparison": [compare(q, st, ex) for q in question_categories]}


def _name(g):
    return g["raw"] if g["category"] == "other" or g["detail"] is None else f"{g['category']}({g['detail']})"


def compare(q, st, ex):
    """One question category against one statement and the passage's own exclusion."""
    out = {"question_category": q["category"], "question_detail": q.get("detail"), "question_raw": q.get("raw")}

    def say(outcome, basis, **k):
        return {**out, "outcome": outcome, "basis": basis, **k}
    if ex is not None and any(c["category"] == q["category"] for c in ex["categories"]):
        if ex["subset_qualifier"]:
            return say("overlap_not_established", "the passage's own heading excludes part of this category: " + ex["subset_qualifier"], quote=ex["quote"])
        return say("mismatch", "the passage's own heading excludes this category", quote=ex["quote"])
    if st is None:
        return say("scope_not_established", "no usable applicability statement")
    same = lambda g: g["category"] == q["category"] and g["detail"] == q.get("detail")
    kind = lambda k: [g for g in st[k] if g["category"] == q["category"]]
    whole = [g for g in st["categories"] if same(g) and not g["narrowed_by"]]
    if not whole and any(same(g) and not g["narrowed_by"] for g in st["excluded"]):
        return say("mismatch", "the statement excludes this category")
    if st["status"] != "explicit_applicable":
        return say("scope_not_established", "the applicability statement does not settle the scope")
    if whole:
        why = [f"except {x}" for x in st["unlocated_exceptions"]] + [f"not {_name(g)}" + (f" {g['narrowed_by']}" if g["narrowed_by"] else "") for g in st["excluded"]
                                                                     if g["category"] in (q["category"], "other") or OVERLAP.get(frozenset({g["category"], q["category"]}))]
        why += [f"limited to {st['limited_to']}"] if st["limited_to"] else []
        return say("match", "the applicability statement names this category", **({"caveat": "; ".join(why)} if why else {}))
    if kind("categories"):
        lim = [g["narrowed_by"] for g in kind("categories") if same(g)]
        return say("overlap_not_established", "the statement covers only part of this category: " + (lim[0] if lim else ", ".join(_name(g) for g in kind("categories"))))
    if kind("partly"):
        return say("overlap_not_established", "the directions are only partly applicable to this category")
    if kind("excluded"):
        return say("scope_not_established", "the statement excludes part of this category and does not name the rest")
    for g in st["categories"]:
        why = OVERLAP.get(frozenset({g["category"], q["category"]}))
        if why:
            return say("overlap_not_established", why)
    if any(g["category"] == "other" for g in st["categories"]):
        return say("scope_not_established", "the statement names a group outside the categories compared: " +
                   ", ".join(_name(g) for g in st["categories"] if g["category"] == "other"))
    return say("mismatch", "the applicability statement names only other categories: " + ", ".join(sorted({g["category"] for g in st["categories"]})))
