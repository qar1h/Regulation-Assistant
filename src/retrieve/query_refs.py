"""Regulatory references, provisions and institution categories in a question (Phase 5, S3).

Deterministic and read-only. Every finding keeps the text as written (`raw`) apart from the
form used for comparison (`normalised` or `label`).

- **Document ids** only in an explicit form: `Id=12848`, `document 12848`, `doc id 12848`, or an
  RBI page address. A bare number is never a document id: `12,848 crore`, `RBI/2025-26/36`,
  `12848 per cent` and a year are not. A page address is resolved by endpoint and id together
  (CLAUDE.md section 5): `bs_viewcontent.aspx?Id=455` and `NotificationUser.aspx?Id=455` are
  different documents.
- **RBI references** (`RBI/2025-26/36`, `RBI/DOR/2025-26/365`), **department references**
  (`DOR.STR.REC.19/21.07.001/2025-26`, `DNBS(PD).CC.NO.410/03.10.001/2014-15`) and **notification
  numbers** (`DFC.117/DG(SPT)/98`). Department and notification numbers are compared with
  `src.graph.refs.instrument_key`, never as strings (C19). Any letter case is read (S3 review):
  `raw` keeps what was typed, `normalised` is the same key as for capitals. A match not in
  capitals needs structural evidence that its letters are a department code (see `_code_like`).
- **Titles**, only as a complete title of a corpus document, and only resolved when exactly one
  document carries it. 27 titles are shared, and a shared title names nobody.
- **Provisions**: paragraph, clause, annex, chapter and similar, with their labels (`3.1(d)`,
  `III`, `2C(a)`). A provision is attached to a document only when the question names exactly
  one document.
- **Institution categories** (bank, NBFC, HFC, CIC) with whether the question is about them,
  excludes them ("other than HFCs") or contrasts them ("unlike banks"). These are hints: naming
  a category does not show that a rule applies to it, and nothing is filtered on them.

`ReferenceIndex` is built from the parsed document records and passed in, so the extractor can
be tested on synthetic records. `ReferenceIndex.load()` reads `data/parsed/documents.jsonl` and
`live_documents.jsonl`, and nothing else.
"""
from __future__ import annotations

import json
import pathlib
import re
from collections import defaultdict
from functools import lru_cache

from ..graph.refs import instrument_key, page_identity
from ..parse.normalize import normalize_ref
from .contracts import (Category, InstitutionMention, Polarity, ProvisionKind, ProvisionRef,
                        Reference, ReferenceKind)

# ---------------------------------------------------------------------------------------------
# The corpus side
# ---------------------------------------------------------------------------------------------

_RBI_KEY = re.compile(r"^(?:NO\.?)?RBI/(?:([A-Z]{2,6})/)?(\d{4})-\d{2,4}/(\d+)")


def rbi_key(ref):
    """`RBI/2025-26/36` -> `RBI:2025/36`; `RBI/DOR/2025-26/365` -> `RBI:DOR:2025/365`. The
    series (`DOR`) is kept: it is a separate numbering."""
    if not ref:
        return None
    m = _RBI_KEY.match(normalize_ref(str(ref)))
    if not m:
        return None
    series = f"{m[1]}:" if m[1] else ""
    return f"RBI:{series}{m[2]}/{int(m[3])}"


_UPDATED = re.compile(r"\(\s*updated\s+as\s+on[^)]*\)", re.I)


def title_tokens(title):
    """Lower-case word tokens, with "Reserve Bank of India" read as "rbi" and the live pages'
    "(Updated as on ...)" stamp removed: it is not part of the title."""
    s = _UPDATED.sub(" ", title or "")
    toks = re.findall(r"[a-z0-9]+", s.lower())
    out, i = [], 0
    while i < len(toks):
        if toks[i:i + 4] == ["reserve", "bank", "of", "india"]:
            out.append("rbi")
            i += 4
        else:
            out.append(toks[i])
            i += 1
    return tuple(out)


MIN_TITLE_TOKENS = 4


class ReferenceIndex:
    """Lookups from what a question may say to corpus document ids."""

    def __init__(self, documents):
        self.ids = set()
        self.by_page = {}
        self.by_rbi = defaultdict(set)
        self.by_instrument = defaultdict(set)
        self.by_title = defaultdict(set)
        self.codes = set()                   # department codes the corpus's references begin with
        for d in documents:
            i = int(d["id"])
            self.ids.add(i)
            pid = page_identity(d.get("url"))
            if pid:
                self.by_page[pid] = i
            k = rbi_key(d.get("rbi_ref"))
            if k:
                self.by_rbi[k].add(i)
            k = instrument_key(d.get("dept_ref"))
            if k:
                self.by_instrument[k].add(i)
                lead = _PREFIX.match(normalize_ref(str(d.get("dept_ref"))))
                if lead:
                    self.codes.add(lead.group(0).upper())
            t = title_tokens(d.get("title"))
            is_reference = t[:1] == ("rbi",) and len(t) > 1 and t[1].isdigit()  # "RBI/2014-15/243 ..."
            if len(t) >= MIN_TITLE_TOKENS and not is_reference:
                self.by_title[t].add(i)
        self.codes = frozenset(self.codes)

    @classmethod
    def load(cls, root="."):
        docs = []
        for name in ("documents.jsonl", "live_documents.jsonl"):
            p = pathlib.Path(root, "data/parsed", name)
            with p.open(encoding="utf-8") as fh:
                for line in fh:
                    d = json.loads(line)
                    docs.append({k: d.get(k) for k in ("id", "url", "rbi_ref", "dept_ref", "title")})
        return cls(docs)


@lru_cache(maxsize=1)
def default_index():
    return ReferenceIndex.load()


# ---------------------------------------------------------------------------------------------
# References in the question
# ---------------------------------------------------------------------------------------------

_URL = re.compile(r"(?:https?://)?(?:www\.)?(?:website\.)?rbi\.org\.in/\S+|\b[A-Za-z_]+\.aspx\?\S+", re.I)
_DOC_ID = re.compile(
    r"\b(?:(?:document|doc)\s*(?:id|no\.?|number|#)?|id)\s*[:#=]?\s*(\d{1,6})(?![\d,.]\d|\s*(?:%|per\s*cent|crore|lakh))\b",
    re.I)
_RBI_REF = re.compile(r"\bRBI\s*/\s*(?:[A-Z]{2,6}\s*/\s*)?\d{4}\s*-\s*\d{2,4}\s*/\s*\d{1,4}\b", re.I)
_DEPT_REF = re.compile(
    r"\b[A-Z]{2,6}(?:\s?\(\s?[A-Z]{1,4}\s?\))?"
    r"(?:\s?\.\s?(?:[A-Z]{1,6}|\([A-Z]{1,4}\))|\([A-Z]{1,4}\)|[A-Z]{1,6})*"
    r"\s?\.?\s?(?:NO\.?\s?)?\d{1,4}\.?\s?/\s?\d{1,3}(?:\s?[.\-]\s?\d{1,4}){1,4}\s?/\s?"
    r"(?:\d{4}(?:\s?-\s?\d{2,4})?|\d{2})(?![\w/])", re.I)
_NOTIFICATION = re.compile(
    r"\b[A-Z]{2,5}\s?\.?\s?\d{1,4}\s?/\s?(?:P?CGM|GM|DG|ED)\s?\(?\s?[A-Z]{1,5}\s?\)?\s?[/\-]\s?"
    r"(?:19|20)?\d{2}(?![\w/])", re.I)
# S3 review, item 5: a complete reference may be typed in any case. One not written in capitals
# is accepted only with structural evidence that its letters are a department code: they are
# followed by "." or "(" ("dor.str.rec.19/..."), or they are a code the corpus's own references
# use ("dbod no. bp.bc.12/..."). An ordinary word in front of the numbers never is.
_PREFIX = re.compile(r"[A-Za-z]{2,6}")
_NOT_A_CODE = frozenset({"NO", "THE", "OF", "VIDE", "DATED", "DT", "AND", "OR", "UNDER", "IN",
                         "ON", "AS", "PER", "SEE", "CIRCULAR", "NOTE", "PARA", "IS", "WAS"})
_NEXT_WORD = re.compile(r"(?<![A-Za-z])[A-Za-z]")


def _scan(rx, text, codes):
    """Matches of `rx` whose leading word is a department code. When the leading word is not
    ("no. dor.str.rec.19/..."), the search resumes at the next word inside the rejected match,
    so the reference itself is still found."""
    pos = 0
    while (m := rx.search(text, pos)) is not None:
        if _code_like(m.group(0), codes):
            yield m
            pos = m.end()
            continue
        nxt = _NEXT_WORD.search(text, m.start() + 1)
        pos = nxt.start() if nxt is not None and nxt.start() < m.end() else m.end()


def _code_like(raw, codes=frozenset()):
    """Is the leading word of a department or notification match a department code? Always for
    capitals as written (the S3 behaviour, unchanged). Otherwise only with structural evidence:
    the word is followed by "." or "(", or it is a code the corpus's own references use."""
    if raw.upper() == raw:
        return True
    prefix = _PREFIX.match(raw)
    if prefix is None:
        return False
    code = prefix.group(0).upper()
    if code in _NOT_A_CODE:
        return False
    return raw[prefix.end():][:1] in (".", "(") or code in codes


def _free(spans, a, b):
    return not any(a < e and s < b for s, e in spans)


def extract_references(text, index=None):
    """(references, spans taken). Spans are in text order and do not overlap."""
    found, taken = [], []

    def add(kind, a, b, raw, normalised, ids):
        found.append(Reference(kind=kind, raw=raw, normalised=normalised, span=(a, b),
                               document_ids=tuple(sorted(ids))))
        taken.append((a, b))

    for m in _URL.finditer(text):
        raw = m.group(0).rstrip(".,;:)?!'\"")
        a, b = m.start(), m.start() + len(raw)
        pid = page_identity(raw)
        if pid is None:
            continue
        doc = index.by_page.get(pid) if index else None
        kind = ReferenceKind.DOCUMENT_ID if pid[0] == "notificationuser.aspx" else ReferenceKind.URL
        add(kind, a, b, raw, f"{pid[0]}?Id={pid[1]}", [doc] if doc else [])

    for rx, kind in ((_RBI_REF, ReferenceKind.RBI_REFERENCE),
                     (_NOTIFICATION, ReferenceKind.NOTIFICATION_REFERENCE),
                     (_DEPT_REF, ReferenceKind.DEPARTMENT_REFERENCE)):
        matches = (rx.finditer(text) if kind is ReferenceKind.RBI_REFERENCE
                   else _scan(rx, text, index.codes if index else frozenset()))
        for m in matches:
            a, b = m.span()
            if not _free(taken, a, b):
                continue
            raw = m.group(0)
            if kind is ReferenceKind.RBI_REFERENCE:
                key = rbi_key(raw)
                ids = index.by_rbi.get(key, ()) if index else ()
            else:
                key = instrument_key(raw)
                if key is None:
                    continue
                ids = index.by_instrument.get(key, ()) if index else ()
            add(kind, a, b, raw, key, ids)

    for m in _DOC_ID.finditer(text):
        a, b = m.span()
        if not _free(taken, a, b):
            continue
        n = int(m.group(1))
        if n <= 0:
            continue
        ids = [n] if (index is None or n in index.ids) else []
        add(ReferenceKind.DOCUMENT_ID, a, b, m.group(0), str(n), ids)

    if index is not None:
        for (a, b), t in _find_titles(text, index):
            if _free(taken, a, b):
                add(ReferenceKind.TITLE, a, b, text[a:b], " ".join(t), index.by_title[t])

    order = sorted(range(len(found)), key=lambda k: found[k].span)
    return [found[k] for k in order], sorted(taken)


def _find_titles(text, index):
    """Complete corpus titles in the text, longest first, never overlapping. Returns
    ((start, end), title tokens)."""
    toks = [(m.group(0).lower(), m.start(), m.end()) for m in re.finditer(r"[A-Za-z0-9]+", text)]
    words, starts, ends = [], [], []
    i = 0
    while i < len(toks):                     # read "Reserve Bank of India" as "rbi", as titles are
        if [t[0] for t in toks[i:i + 4]] == ["reserve", "bank", "of", "india"]:
            words.append("rbi"), starts.append(toks[i][1]), ends.append(toks[i + 3][2])
            i += 4
        else:
            words.append(toks[i][0]), starts.append(toks[i][1]), ends.append(toks[i][2])
            i += 1
    hits = []
    by_len = sorted(index.by_title, key=len, reverse=True)
    used = [False] * len(words)
    for t in by_len:
        n = len(t)
        for s in range(len(words) - n + 1):
            if tuple(words[s:s + n]) == t and not any(used[s:s + n]):
                for k in range(s, s + n):
                    used[k] = True
                hits.append(((starts[s], ends[s + n - 1]), t))
    return sorted(hits)


# ---------------------------------------------------------------------------------------------
# Provisions
# ---------------------------------------------------------------------------------------------

_PROV_KIND = [
    (ProvisionKind.SUB_CLAUSE, r"sub-?clauses?"),
    (ProvisionKind.PARAGRAPH, r"paragraphs?|paras?|para\."),
    (ProvisionKind.CLAUSE, r"clauses?"),
    (ProvisionKind.ANNEX, r"annex(?:ure)?s?"),
    (ProvisionKind.APPENDIX, r"appendix|appendices"),
    (ProvisionKind.CHAPTER, r"chapters?"),
    (ProvisionKind.SECTION, r"sections?"),
    (ProvisionKind.REGULATION, r"regulations?"),
    (ProvisionKind.SCHEDULE, r"schedules?"),
    (ProvisionKind.ITEM, r"items?"),
]
_LABEL = (r"(?:\d+[A-Z]?(?:\.\d+[A-Z]?)*(?:\s?\([a-zA-Z0-9]{1,5}\))*"
          r"|[IVXL]+\b(?:\s?\([a-zA-Z0-9]{1,5}\))*"
          r"|[A-Z]\b(?:\s?\([a-zA-Z0-9]{1,5}\))*"
          r"|\([a-z0-9]{1,5}\)(?:\([a-z0-9]{1,5}\))*)")
_PROVISION = re.compile(
    r"\b(?P<kw>(?i:" + "|".join(f"(?P<k{n}>{rx})" for n, (_, rx) in enumerate(_PROV_KIND)) + r"))"
    r"\s*(?i:no\.?\s*)?(?P<labels>" + _LABEL + r"(?:\s*(?:,|(?i:and)|&|(?i:or))\s*" + _LABEL + r")*)")
_ONE_LABEL = re.compile(_LABEL)
_YEAR_LABEL = re.compile(r"^(?:19|20)\d{2}$")


def extract_provisions(text, taken=()):
    out = []
    for m in _PROVISION.finditer(text):
        if not _free(taken, m.start(), m.end()):
            continue
        kind = next(_PROV_KIND[n][0] for n in range(len(_PROV_KIND)) if m.group(f"k{n}"))
        base, first = m.start("labels"), True
        for lm in _ONE_LABEL.finditer(m.group("labels")):
            label = re.sub(r"\s+", "", lm.group(0))
            if _YEAR_LABEL.match(label):
                continue                              # "Regulations 2016": a year, not a number
            a, b = base + lm.start(), base + lm.end()
            if first:                                 # "paragraphs 5.3": keyword and first label
                a, first = m.start(), False
            out.append(ProvisionRef(kind=kind, raw=text[a:b], label=label, span=(a, b)))
    return out


# ---------------------------------------------------------------------------------------------
# Institution categories
# ---------------------------------------------------------------------------------------------

_INSTITUTIONS = [
    (Category.HFC, None, r"housing\s+finance\s+compan(?:y|ies)|\bHFCs?\b"),
    (Category.CIC, None, r"core\s+investment\s+compan(?:y|ies)|\bCICs?\b(?:-[A-Z\-]+)?"),
    (Category.NBFC, None, r"non[-\s]?banking\s+financial\s+compan(?:y|ies)|\bNBFCs?\b(?:-[A-Z0-9]+)?"),
    (Category.BANK, "small_finance_bank", r"small\s+finance\s+banks?|\bSFBs?\b"),
    (Category.BANK, "payments_bank", r"payments?\s+banks?"),
    (Category.BANK, "urban_cooperative_bank", r"urban\s+co-?operative\s+banks?|\bUCBs?\b"),
    (Category.BANK, "cooperative_bank", r"(?:rural|state|district\s+central)?\s*co-?operative\s+banks?"),
    (Category.BANK, "regional_rural_bank", r"regional\s+rural\s+banks?|\bRRBs?\b"),
    (Category.BANK, "local_area_bank", r"local\s+area\s+banks?"),
    (Category.BANK, "commercial_bank", r"(?:scheduled\s+)?commercial\s+banks?|\bSCBs?\b"),
    (Category.BANK, None, r"\bbanks?\b"),
]
_RBI_NAME = re.compile(r"reserve\s+bank(?:\s+of\s+india)?|\bRBI\b", re.I)
_EXCLUDED = re.compile(
    r"\b(?:other\s+than|excluding|except(?:\s+for)?|apart\s+from|besides|not\s+(?:for|to|"
    r"applicable\s+to|including)|but\s+not|and\s+not|not|without|exempt(?:ing)?|excluded)\s+"
    r"(?:(?:the|all|any)\s+)?$", re.I)
_CONTRAST = re.compile(
    r"\b(?:versus|vs\.?|v/s|unlike|compared\s+(?:to|with)|as\s+opposed\s+to|rather\s+than|"
    r"instead\s+of|in\s+contrast\s+to|than)\s+(?:(?:for|to|the|with)\s+)?$", re.I)
_LIST_JOIN = re.compile(r"^\s*(?:,|and|or|nor|&|,\s*and|,\s*or)\s*(?:the\s+)?$", re.I)


def extract_institutions(text):
    blocked = [m.span() for m in _RBI_NAME.finditer(text)]
    found = []
    for cat, detail, rx in _INSTITUTIONS:
        for m in re.finditer(rx, text, re.I):
            a, b = m.span()
            # Abbreviations must be written in capitals; words may be in any case.
            if re.fullmatch(r"[a-z]{2,5}s?(?:-[a-z0-9\-]+)?", m.group(0)) and m.group(0).lower() in {
                    "hfc", "hfcs", "cic", "cics", "nbfc", "nbfcs", "sfb", "sfbs", "ucb", "ucbs",
                    "rrb", "rrbs", "scb", "scbs"}:
                continue
            if not _free(blocked, a, b) or not m.group(0).strip():
                continue
            while a < b and text[a].isspace():
                a += 1
            raw = text[a:b]
            d = detail
            if cat is Category.NBFC and re.match(r"nbfcs?-", raw, re.I):   # NBFC-MFI, not non-banking
                d = raw.split("-", 1)[1].lower()
            found.append(InstitutionMention(category=cat, raw=raw, span=(a, b), detail=d))
            blocked.append((a, b))
    found.sort(key=lambda x: x.span)
    out = []
    for k, f in enumerate(found):
        left = text[max(0, f.span[0] - 40):f.span[0]]
        pol = Polarity.POSITIVE
        if _EXCLUDED.search(left):
            pol = Polarity.EXCLUDED
        elif _CONTRAST.search(left):
            pol = Polarity.CONTRAST
        elif out and _LIST_JOIN.match(text[out[-1].span[1]:f.span[0]]):
            pol = out[-1].polarity                    # "other than HFCs and CICs"
        out.append(InstitutionMention(category=f.category, raw=f.raw, span=f.span,
                                      polarity=pol, detail=f.detail))
    return out
