"""Supersession extraction from four sources, measured separately.

Priority order, from the HTML investigation:

  1. annex_link   Id= hyperlinks inside a repeal annex table on the SUPERSEDING
                  document. Structured, id-linked, near-100% precision, but
                  only exists on modern consolidating instruments.
  2. banner_link  the repeal banner on the SUPERSEDED document links forward to
                  its replacement. Also id-linked.
  3. prose        regex over supersession phrasings. Precision to be measured.
  4. list         the official withdrawal list. Status only -- it says a
                  circular was withdrawn, never what replaced it, so it
                  produces NO edges, only a withdrawn/not flag.

Sources 1 and 2 give a document id directly. Source 3 gives a reference string
that has to be resolved, and a match that cannot be resolved to a circular
reference or a document id is NOT an edge -- it is logged as
`unresolved_target` and counted. "NBS-5 stands withdrawn" refers to a return
form, not a circular; without this filter it becomes a false edge.
"""
import json
import pathlib
import re

from bs4 import BeautifulSoup

from ..parse.extract_html import parse_date
from ..parse.normalize import normalize_text, normalize_ref
from .refs import instrument_key

RAW = pathlib.Path("data/raw/circulars")

# --- phrasings ------------------------------------------------------------
# Includes RBI's own misspellings, found in the corpus (11 files combined).
# Phrasings split by what they can STRUCTURALLY yield.
#
# An EDGE signal is transitive: the sentence names another instrument, so a
# target exists to resolve. A STATUS signal is intransitive: the document being
# read is the one being repealed, so there is no target in the sentence and
# never was. Measuring them together makes the prose extractor look far worse
# than it is -- the STATUS phrasings resolve at 0% by construction, not by
# failure, and they were dragging the blended number down.
EDGE_PHRASES = {
    "in_supersession":         r"in\s+supersession\s+of",
    "in_supercession_sic":     r"in\s+supercession\s+of",          # misspelling
    "stands_superseded":       r"stands?\s+supersed(?:ed|es)",
    "stands_superceded_sic":   r"stands?\s+supercede[ds]?",        # misspelling
    "stands_amended":          r"(?:shall\s+)?stands?\s+amended",
    "in_partial_modification": r"in\s+partial\s+modification\s+of",
    "modified_accordingly":    r"is\s+being\s+modified\s+accordingly",
    "previous_guidelines":     r"previous\s+guidelines\s+super[cs]eded",
}
STATUS_PHRASES = {
    "stands_repealed":         r"(?:shall\s+)?stands?\s+repealed",
    "hereby_repealed":         r"hereby\s+(?:repeal|rescind)(?:ed|s)?",
    "shall_stand_withdrawn":   r"shall\s+stand\s+withdrawn",
    "stands_withdrawn":        r"stands?\s+withdrawn",
}
# Kept separately: a surgical clause edit. It names the words being replaced,
# not an instrument, so it is an amendment marker rather than an edge source.
AMEND_PHRASES = {
    "shall_be_substituted":    r"shall\s+be\s+substituted",
}

PHRASES = {**EDGE_PHRASES, **STATUS_PHRASES, **AMEND_PHRASES}
PHRASE_RE = {k: re.compile(v, re.I) for k, v in PHRASES.items()}
SIGNAL_TYPE = ({k: "edge" for k in EDGE_PHRASES} |
               {k: "status" for k in STATUS_PHRASES} |
               {k: "amendment" for k in AMEND_PHRASES})

# What each phrase says happened to its target: (relation_type, scope). An
# amendment is not a replacement (corrections.md C18). STATUS phrases have none.
RELATION = {
    **{k: ("replaces", "whole") for k in EDGE_PHRASES},
    **{k: ("amends", "part") for k in
       ("stands_amended", "in_partial_modification", "modified_accordingly", *AMEND_PHRASES)},
}

# A circular/notification reference: DOR.STR.REC.19/21.07.001/2025-26,
# DNBS(PD).CC.No.112/03.10.001/2019-20, DFC.114/DG(SPT)-98, RBI/2022-23/111
REF_PATTERNS = [
    re.compile(r"\bRBI\s*/\s*\d{4}-\d{2,4}\s*/\s*\d+", re.I),
    re.compile(r"\b[A-Z][A-Za-z]{1,8}(?:\s*\([A-Za-z]{1,8}\))?[.\s]*"
               r"(?:[A-Za-z]{1,6}[.\s]*){0,4}No?\.?\s*\d[\w.\-]*\s*/\s*[\d.]+\s*/\s*\d{2,4}-?\d{0,4}", re.I),
    re.compile(r"\b[A-Z]{2,6}\.?\s*\d{1,4}\s*/\s*[A-Z]{1,4}\s*\([A-Za-z]{1,6}\)\s*-?\s*\d{2,4}", re.I),
    re.compile(r"\bNotification\s+No\.?\s*[A-Z][\w.()\-/\s]{4,40}", re.I),
]
ID_IN_HREF = re.compile(r"[?&]Id=(\d+)", re.I)
ANNEX_HINT = re.compile(r"(?i)annex|repeal|withdraw|supersed|"
                        r"list\s+of\s+(?:the\s+)?circulars|circulars\s+consolidated")
# A repeal annex names a circular column; a table of contents does not.
TABLE_HEADER = re.compile(r"(?i)circular\s*(no|number)|notification\s*(no|number)"
                          r"|ref(erence)?\s*(no|number)")

# Only a heading that says so makes an annex a repeal. "List of Circulars" and
# "Circulars Consolidated in the Master Circular" list sources, not casualties.
REPEAL_HEADING = re.compile(r"(?i)repeal|withdrawn|supersed")
PART_ONLY = re.compile(r"(?i)part\s+thereof")

# The letterhead of a notification printed on this page. (A full stop, not a
# comma, separates it from "The Reserve Bank": "...dated February 22, 2007, the
# Reserve Bank hereby" is a citation.)
OWN_NOTIFICATION = re.compile(
    r"Notification\s+No\.?\s*([^,;]{3,45}?)\s+dated\s+[A-Z][a-z]+\s+\d{1,2}\s*,\s*\d{4}"
    r"\s*\.?\s*(?:The\s+Reserve\s+Bank|In\s+exercise)")

WINDOW = 320   # chars around a phrase match to look for the target reference

# Which side of the phrase the target sits on. Getting this wrong silently
# costs recall: "stands amended" is preceded by its target ("the directions
# contained in Notification No.DFC.117/DG(SPT)/98 dated January 2,1998 stand
# amended"), so a forward-only window resolved it at 2.1%.
DIRECTION = {
    "in_supersession":         "after",
    "in_supercession_sic":     "after",
    "in_partial_modification": "after",
    "stands_amended":          "before",
    "stands_superseded":       "before",
    "stands_superceded_sic":   "before",
    "modified_accordingly":    "before",
    "shall_be_substituted":    "after",
    "previous_guidelines":     "after",
}


def _container(soup):
    return soup.find("table", class_="td") or soup.find("div", id="NotificationUser")


# --- source 1: annex hyperlinks -------------------------------------------

def _row_date(tr, head_cells):
    """The date in this row's Date column, or None."""
    col = next((i for i, h in enumerate(head_cells) if "date" in h and not TABLE_HEADER.search(h)), None)
    cells = tr.find_all("td")
    return parse_date(normalize_text(cells[col].get_text(" ", strip=True)), dayfirst=True) \
        if col is not None and len(cells) > col else None


def from_annex_links(doc_id, soup):
    """Rows of a table of circulars that sits under a repeal/annex heading.

    A row is normally an Id= link. Repeal annexes also have rows without one
    (all of 10621's and 12704's); those are kept by reference, as `annex_row`.
    """
    out = []
    c = _container(soup)
    if c is None:
        return out
    for table in c.find_all("table"):
        # The table must LOOK like a list of circulars: a header row naming a
        # circular/notification column. Without this, a Master Circular's
        # "Table of Contents" (headed 'Para No | Particulars') was matching and
        # contributing 64 false edges from doc 9913 alone.
        first_row = table.find("tr")
        if first_row is None:
            continue
        head_cells = [normalize_text(x.get_text(" ", strip=True)).lower()
                      for x in first_row.find_all(["td", "th"])]
        if not any(TABLE_HEADER.search(h) for h in head_cells):
            continue

        # Nearest preceding headings only -- checked individually, not as one
        # concatenated blob, which previously let unrelated text 6 paragraphs
        # away satisfy the hint.
        heading = None
        prev = table.find_previous(["p", "h1", "h2", "h3"])
        for _ in range(4):
            if prev is None:
                break
            t = normalize_text(prev.get_text(" ", strip=True))
            if t and ANNEX_HINT.search(t):
                heading = t
                break
            prev = prev.find_previous(["p", "h1", "h2", "h3"])
        if heading is None:
            continue
        repeals = bool(REPEAL_HEADING.search(heading))
        common = {
            "superseding_id": doc_id,
            "relation_type": "replaces" if repeals else "consolidates",
            "scope": "whole" if repeals and not PART_ONLY.search(heading) else "unspecified",
            "heading": heading[:160],
        }
        for a in table.find_all("a", href=True):
            m = ID_IN_HREF.search(a["href"])
            if not m or not a.get_text(strip=True):     # RBI leaves empty <a> tags behind
                continue
            target = int(m.group(1))
            if target == doc_id:
                continue
            out.append({
                "source": "annex_link",
                **common,
                "superseded_id": target,
                "target_url": a["href"],
                "target_date": _row_date(a.find_parent("tr"), head_cells),
                "evidence": normalize_text(a.get_text(" ", strip=True))[:160],
                "target_ref": normalize_ref(a.get_text(" ", strip=True)),
                "resolved": True,
            })
        if repeals:
            col = next(i for i, h in enumerate(head_cells) if TABLE_HEADER.search(h))
            for tr in table.find_all("tr")[1:]:
                cells = [normalize_text(x.get_text(" ", strip=True)) for x in tr.find_all("td")]
                if len(cells) <= col or any(ID_IN_HREF.search(a["href"])
                                            for a in tr.find_all("a", href=True)):
                    continue
                known = instrument_key(cells[col]) is not None
                out.append({
                    "source": "annex_row",
                    **common,
                    "superseded_id": None,
                    "target_date": _row_date(tr, head_cells),
                    "evidence": " | ".join(cells)[:240],
                    "target_ref": normalize_ref(cells[col]),
                    "resolved": known,
                    **({} if known else {"reject_reason": "unresolved_target"}),
                })
    return out


# --- source 2: banner forward link ----------------------------------------

def from_banner(doc_id, rec):
    if not rec.get("banner_target_id"):
        return []
    return [{
        "source": "banner_link",
        "relation_type": "replaces",
        "scope": "whole",
        "superseded_id": doc_id,
        "superseding_id": int(rec["banner_target_id"]),
        "evidence": (rec.get("repeal_banner") or "")[:200],
        "target_ref": None,
        "resolved": True,
    }]


# --- source 3: prose ------------------------------------------------------

def find_target_ref(text):
    """First reference-shaped string in the window, or None."""
    best = None
    for pat in REF_PATTERNS:
        m = pat.search(text)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), m.group(0))
    return best[1] if best else None


def find_target_ref_before(text):
    """Last reference-shaped string in the window (the nearest one)."""
    best = None
    for pat in REF_PATTERNS:
        for m in pat.finditer(text):
            if best is None or m.end() > best[0]:
                best = (m.end(), m.group(0))
    return best[1] if best else None


def from_prose(doc_id, body, own_refs=()):
    """Regex phrasings, with the target-resolution filter applied.

    `own_refs` are this document's own reference strings. A "target" that is
    the document's own reference is not a target -- same failure mode as the
    date guard, where a document was assigned its predecessor's date.
    """
    own = {r for r in own_refs if r}
    own_keys = {instrument_key(m.group(1)) for m in OWN_NOTIFICATION.finditer(body)} - {None}
    out = []
    for name, pat in PHRASE_RE.items():
        for m in pat.finditer(body):
            if DIRECTION.get(name, "after") == "before":
                window = body[max(0, m.start() - WINDOW): m.start()]
                ref = find_target_ref_before(window)
            else:
                window = body[m.end(): m.end() + WINDOW]
                if name == "previous_guidelines":
                    # "No. RBI/2007-08/52 DBOD.BP.BC.No.13/...": the lists use
                    # the second reference.
                    window = REF_PATTERNS[0].sub("", window, count=1)
                ref = find_target_ref(window)
            if ref and (normalize_ref(ref) in own or instrument_key(ref) in own_keys):
                ref = None
            rtype, scope = RELATION.get(name, (None, None))
            rec = {
                "source": "prose",
                "relation_type": rtype,
                "scope": scope,
                "phrase": name,
                "signal_type": SIGNAL_TYPE[name],
                "superseded_id": None,
                "superseding_id": doc_id,
                "evidence": normalize_text(
                    body[max(0, m.start() - 90): m.end() + 160])[:300],
                "target_ref": normalize_ref(ref) if ref else None,
                "resolved": ref is not None,
            }
            if SIGNAL_TYPE[name] == "status":
                # Intransitive: this document is the one being repealed. There
                # is no target to resolve, so it is a status flag, not a
                # rejected edge.
                rec["resolved"] = False
                rec["reject_reason"] = "status_signal_no_target_expected"
            elif ref is None:
                rec["reject_reason"] = "unresolved_target"
            out.append(rec)
    return out


def extract_all(documents):
    """documents: list of document records. Returns list of candidate edges."""
    edges = []
    for rec in documents:
        doc_id = rec["id"]
        path = RAW / f"{doc_id}.html"
        if not path.exists():
            continue
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "lxml")
        body = rec["text"]
        edges += from_annex_links(doc_id, soup)
        edges += from_banner(doc_id, rec)
        edges += from_prose(doc_id, body,
                            own_refs=(rec.get("rbi_ref"), rec.get("dept_ref")))
    return edges


def main():
    docs = [json.loads(l) for l in
            pathlib.Path("data/parsed/documents.jsonl").open(encoding="utf-8")]
    edges = extract_all(docs)
    out = pathlib.Path("data/graph/candidate_edges.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for e in edges:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(f"wrote {out} ({len(edges)} candidates)")


if __name__ == "__main__":
    main()
