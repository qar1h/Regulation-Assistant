"""Provision-level start dates and where each provision sits inside a chunk (Phase 5, S2).

Three things, all deterministic and read-only:

1. `PROVISION_START`, `provision_starts` and `provision_ref`, moved here unchanged from
   `src/eval/build_questions.py` (C35). The question builder imports them from here, so the
   retriever and the examiner share the parse rule without the retriever importing `src/eval`.
   The expression, the "dated" guard and their meaning are byte-for-byte those of C35.
2. `ON_AND_FROM_START`: the commencement wording "paragraph N shall come into effect on and from
   <date>". It is a separate, narrow expression. `PROVISION_START` is not widened. It needs all
   three of a paragraph as the subject, a commencement verb, and "on and from" directly before a
   date. An ordinary "on and from <date>" in rule text ("(7) On and from March 4, 2003 no
   non-banking financial company shall ...") is not a commencement sentence, and is not matched.
   It matches no sentence in the 294 documents (S2 measurement, findings F17).
3. A span locator. It finds the exact characters of a provision inside one chunk, or declines.
   It never guesses: every marker must occur exactly once in its bounds, the chunk must have
   structural (`p.head`) boundaries (CLAUDE.md §9: overrides only in Tier A), and a span that runs
   to the end of a chunk is accepted only in the chunk's last part.

Offsets are into the chunk's own `text`, as `data/parsed/chunks.jsonl` stores it. A span must lie
inside the chunk's core text (after `overlap_chars`), so it is inside the retrieval unit's text
too, at `start - overlap_chars`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .extract_html import DATE_TEXT, parse_date

# --------------------------------------------------------------------------------------------
# C35, moved unchanged from src/eval/build_questions.py
# --------------------------------------------------------------------------------------------

# A start date for one provision that the parser kept in `dated_mentions`, not in `overrides`,
# because it names a paragraph of an annex rather than of the instrument itself. 12179: "The
# instructions relating to ceiling on IPO funding given vide para 3.1(d) of the Annex shall come
# into effect from April 01, 2022." (TRAP-21). The paragraph must be the subject of "shall come
# into effect / force", "shall be(come) effective" or "shall take effect". A paragraph named near
# "with effect from" or "applicable" is not enough: in the corpus those sentences date something
# else, such as a penalty for breaching the paragraphs (9078, 9913) or a return that the named
# paragraphs' companies are excused from (6727). A mention is never applied as a date by this; it
# only makes the builder refuse a passage inside that provision that lacks the provision's date.
PROVISION_START = re.compile(
    r"\bpara(?:graph)?s?\.?\s*(?P<num>\d+(?:\.\d+)*)(?P<items>(?:\s*\([a-z]{1,4}\))*)"
    r"(?P<annex>\s+of\s+the\s+(?:Annex(?:ure)?|Appendix|Schedule)\b)?"
    r"[^.;]{0,40}?\b(?:shall|will)\s+(?:come\s+into\s+(?:effect|force)|(?:be|become)\s+effective|take\s+effect)"
    r"\s+(?:from|on|with\s+effect\s+from)\b", re.I)


def provision_starts(commencement: dict) -> list[dict]:
    """Provision-specific start dates in a document's `dated_mentions` (see PROVISION_START)."""
    out = []
    for m in commencement.get("dated_mentions", []):
        for x in PROVISION_START.finditer(m["sentence"]):
            if "dated" in x.group(0).lower():       # a cross-reference to another circular (§9)
                continue
            p = {"number": x["num"], "items": re.findall(r"\(([a-z]{1,4})\)", x["items"] or ""),
                 "in_annex": bool(x["annex"]), "date": m["date"], "sentence": m["sentence"]}
            if p not in out:
                out.append(p)
    return out


def provision_ref(p: dict) -> str:
    return p["number"] + "".join(f"({i})" for i in p["items"])


# --------------------------------------------------------------------------------------------
# "on and from": a narrow addition, separate from C35
# --------------------------------------------------------------------------------------------

# The subject and verb parts are PROVISION_START's. Only the tail differs: "on and from", then
# the date itself, with nothing between. "on and from" is a single preposition meaning "from".
# C35's "\s+(?:from|on|...)\b" would accept "on" here and then stop before the date; this one
# carries the date in its own match, so it can be read from the sentence directly, without a
# `dated_mentions` record (the commencement parser's dated-mention rule needs "from" or "on"
# immediately before the date, so it never records an "on and from" sentence).
ON_AND_FROM_START = re.compile(
    r"\bpara(?:graph)?s?\.?\s*(?P<num>\d+(?:\.\d+)*)(?P<items>(?:\s*\([a-z]{1,4}\))*)"
    r"(?P<annex>\s+of\s+the\s+(?:Annex(?:ure)?|Appendix|Schedule)\b)?"
    r"[^.;]{0,40}?\b(?:shall|will)\s+(?:come\s+into\s+(?:effect|force)|(?:be|become)\s+effective|take\s+effect)"
    r"\s+on\s+and\s+from\s+(?:the\s+)?(?P<date>" + DATE_TEXT.pattern + r")", re.I)


def on_and_from_starts(sentences) -> list[dict]:
    """Provision start dates stated as "paragraph N shall come into effect on and from <date>".

    `sentences` is any iterable of text: commencement sentences, or the sentences of a document.
    The "dated" guard of C35 applies unchanged: "paragraph 3 of the circular dated ... shall come
    into effect on and from" names another circular. A date that does not parse is dropped, never
    guessed. Returns records shaped as `provision_starts` returns them.
    """
    out = []
    for s in sentences:
        for x in ON_AND_FROM_START.finditer(s or ""):
            head = x.group(0)[: x.start("date") - x.start()]
            if "dated" in head.lower():
                continue
            d = parse_date(x["date"])
            if d is None:
                continue
            p = {"number": x["num"], "items": re.findall(r"\(([a-z]{1,4})\)", x["items"] or ""),
                 "in_annex": bool(x["annex"]), "date": d, "sentence": s}
            if p not in out:
                out.append(p)
    return out


def sentences(text: str) -> list[str]:
    """A plain split for scanning a document with `on_and_from_starts`: a full stop followed by
    whitespace and a capital, digit, quotation mark or opening bracket. Good enough for a scan
    whose every hit is then read by a person; never used to cut text for retrieval."""
    return [s for s in re.split(r"(?<=\.)\s+(?=[A-Z0-9(\"\u201c'])", text or "") if s.strip()]


# --------------------------------------------------------------------------------------------
# Span location
# --------------------------------------------------------------------------------------------

ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv",
         "xv", "xvi", "xvii", "xviii", "xix", "xx"]


def successor(label: str) -> str | None:
    """The next label of the same series: d -> e, ii -> iii. A single letter that is also a
    roman numeral (i, v, x) is read as a letter; a caller with a roman (i) gives "i" and the
    series is told apart by the following marker's actual form, which is checked by the caller."""
    if len(label) > 1 or label not in "abcdefghijklmnopqrstuvwxyz":
        return ROMAN[ROMAN.index(label) + 1] if label in ROMAN[:-1] else None
    return chr(ord(label) + 1) if label != "z" else None


def item_marker(label: str) -> re.Pattern:
    """An item marker "(d) " or "d) " at the start of a word, as `in_provision` reads them."""
    return re.compile(r"(?<!\S)\(?%s\) " % re.escape(label))


def row_marker(label: str) -> re.Pattern:
    """A row marker of an amendment table: "f. 9 Fund transfer ..." (letter, full stop, then the
    paragraph number of the Direction being amended)."""
    return re.compile(r"(?<!\S)%s\. (?=\d)" % re.escape(label))


@dataclass(frozen=True)
class Located:
    start: int        # into chunk["text"]
    end: int          # exclusive; trailing whitespace removed
    text: str
    how: str          # the markers that bound it, for the record


@dataclass(frozen=True)
class Declined:
    why: str


def _once(pattern: re.Pattern, text: str, lo: int, hi: int):
    hits = [m for m in pattern.finditer(text, lo, hi)]
    return hits[0] if len(hits) == 1 else (None if not hits else len(hits))


def clause_number(clause_ref: str | None) -> str | None:
    """The leading number or letter of a clause heading: "3.1 Regulatory ..." -> "3.1",
    "C. Strengthening ..." -> "C", "I. Amendment ..." -> "I", "(1) Income ..." -> "(1)"."""
    m = re.match(r"\s*(?:para(?:graph)?\s+)?(\d+(?:\.\d+)*|[A-Z]{1,4}(?=\.)|\(\d+\))", clause_ref or "",
                 re.I)
    return m[1] if m else None


def sub_marker(number: str) -> re.Pattern:
    """A numbered sub-paragraph heading "5.3 Existing loans ..." at the start of a word."""
    return re.compile(r"(?<!\S)%s\.? (?=[A-Z\u2018'\"(])" % re.escape(number))


def next_number(number: str) -> str:
    """5.3 -> 5.4"""
    head, _, last = number.rpartition(".")
    return f"{head}.{int(last) + 1}" if head else str(int(last) + 1)


def locate(chunk: dict, *, clause: str, sub: str | None = None, row: str | None = None,
           item: str | None = None, whole_chunk: bool = False) -> Located | Declined:
    """The characters of one provision inside `chunk`, or the reason they cannot be fixed.

    - `clause` must equal the chunk's clause number (`clause_number(clause_ref)`).
    - `sub`, if given, is a numbered sub-paragraph of the clause ("5.3" in clause "5"): its
      heading must occur exactly once in the core text, and it runs to the next sibling's heading
      ("5.4") or, in the last part only, to the chunk's end.
    - `row`, if given, is a table-row label ("f"): its marker must occur exactly once in the
      chunk's core text, and the row runs to the next row's marker or, in the last part only, to
      the chunk's end.
    - `item`, if given, is an item label ("d", "a", "ii"): its marker must occur exactly once in
      the clause or row, and it runs to its successor's marker or to the end of the clause or row.
    - `whole_chunk` accepts the chunk's entire core text as the provision. It is for a chunk that
      the boundary detector already cut at exactly this provision (229's paragraphs 2(1) and
      2(6)); the caller must have checked that by reading the chunk and its neighbours, and it is
      the only placement allowed below Tier A.
    """
    text, lo = chunk["text"], chunk.get("overlap_chars") or 0
    hi = len(text)
    last_part = chunk.get("part_index", 1) == chunk.get("n_parts", 1)
    if clause_number(chunk.get("clause_ref")) != clause:
        return Declined(f"clause number {clause_number(chunk.get('clause_ref'))!r} is not {clause!r}")
    if whole_chunk:
        if row or item:
            return Declined("whole_chunk takes no row or item")
        if not last_part or lo:
            return Declined("a whole-chunk provision must be a single part")
        end = len(text.rstrip())
        return Located(lo, end, text[lo:end], "whole chunk")
    if chunk.get("boundary_confidence") != "structural":
        return Declined("no structural boundaries (Tier B): spans are located only in Tier A")
    how = [f"clause {clause}"]
    if sub:
        if not sub.startswith(clause + "."):
            return Declined(f"sub-paragraph {sub} is not in clause {clause}")
        m = _once(sub_marker(sub), text, lo, hi)
        if not hasattr(m, "start"):
            return Declined(f"sub-paragraph {sub} occurs {m or 0} times in the core text")
        nxt = next_number(sub)
        n = sub_marker(nxt).search(text, m.end())
        if n is None and not last_part:
            return Declined(f"sub-paragraph {sub} runs past the end of part {chunk.get('part_index')}")
        lo, hi = m.start(), (n.start() if n else hi)
        how.append(f"sub-paragraph {sub} to " + (f"{nxt}" if n else "end of chunk"))
    if row:
        m = _once(row_marker(row), text, lo, hi)
        if not hasattr(m, "start"):
            return Declined(f"row marker {row}. occurs {m or 0} times in the core text")
        nxt = successor(row)
        n = row_marker(nxt).search(text, m.end()) if nxt else None
        if n is None and not last_part:
            return Declined(f"row {row} runs past the end of part {chunk.get('part_index')}")
        lo, hi = m.start(), (n.start() if n else hi)
        how.append(f"row {row}. to " + (f"row {nxt}." if n else "end of chunk"))
    if item:
        m = _once(item_marker(item), text, lo, hi)
        if not hasattr(m, "start"):
            return Declined(f"item marker ({item}) occurs {m or 0} times in its bounds")
        nxt = successor(item)
        n = item_marker(nxt).search(text, m.end(), hi) if nxt else None
        if n is None and hi == len(text) and not last_part:
            return Declined(f"item ({item}) runs past the end of part {chunk.get('part_index')}")
        lo, hi = m.start(), (n.start() if n else hi)
        bound = "end of row" if row else ("end of sub-paragraph" if sub else "end of chunk")
        how.append(f"item ({item}) to " + (f"item ({nxt})" if n else bound))
    end = lo + len(text[lo:hi].rstrip())
    if end <= lo:
        return Declined("empty span")
    return Located(lo, end, text[lo:end], ", ".join(how))
