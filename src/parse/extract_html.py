"""Circular HTML -> document record.

Anchors on div#NotificationUser, not table.td: 11 of 281 pages have no
table.td (they are PDF-linked pages), but every page has the div.

Produces the record described in CLAUDE.md section 8, plus the fields added in
the mutable/immutable split:

    mutable          bool   -- text is edited in place, so the HTML we hold is
                              today's text, not the text as of issue_date
    text_as_of       date   -- fetch date if mutable, issue_date if immutable
    update_history   list   -- every "Updated as on <date>" stamp, newest first
    withdrawal_list_date    -- from pilot_targets.csv, NEVER overwritten
    issue_date              -- from the page header, authoritative
"""
import datetime as dt
import pathlib
import re

from bs4 import BeautifulSoup
from dateutil import parser as dateparser

from .normalize import normalize_text, normalize_ref

# --- patterns -------------------------------------------------------------

RBI_REF = re.compile(r"\bRBI\s*/\s*[A-Za-z]*\s*/?\s*\d{4}-\d{2,4}\s*/\s*\d+", re.I)
# Departmental refs: DOR.STR.REC.19/21.07.001/2025-26, DNBS(PD).CC.No 344./03.02.001/2013-14
# The middle segment may use dots OR hyphens. The Nov-2025 consolidation
# changed the departmental reference format from 21.07.001 to 07-01-001, e.g.
#   old  DOR.STR.REC.19/21.07.001/2025-26
#   new  DOR.CRE.REC.73/07-01-001/2025-26
# A dots-only pattern silently returned null for 12 of the 13 new Directions.
DEPT_REF = re.compile(
    r"\b[A-Z][A-Za-z]{1,6}(?:\s*\([A-Za-z]{1,6}\))?[.\s]*[A-Za-z.()\s]{0,40}?"
    r"(?:No\.?\s*)?\d[\w./\-]*\s*/\s*[\d.\-]+\s*/\s*\d{4}-\d{2,4}", re.I)
NOTIF_REF = re.compile(r"Notification\s+No\.?\s*[\w.()\-/\s]{3,60}?(?=\s+dated|\s*,|\s*\))", re.I)

UPDATED_AS_ON = re.compile(r"Updated\s+as\s+on\s+([A-Za-z]+\s+\d{1,2},?\s*\d{4})", re.I)
AS_AMENDED_UPTO = re.compile(r"as\s+amended\s+up\s?to\s+([A-Za-z]+\s+\d{1,2},?\s*\d{4})", re.I)

# Evidence that a page carries a version archive. Structural, not a heuristic.
PREV_VERSIONS = re.compile(r"NotificationPreVersion\.aspx", re.I)

WATERMARK = re.compile(r"(?i)images/(Withdrawn[A-Za-z0-9_\-]*\.(?:png|jpg|jpeg|gif))")
BANNER_WORDS = re.compile(r"(?i)repeal|withdraw|supersed")
ID_IN_HREF = re.compile(r"[?&]Id=(\d+)", re.I)

# Space before the comma is real: doc 5322 header reads "October 22 , 2009".
DATE_TEXT = re.compile(r"\b([A-Z][a-z]{2,8}\.?\s+\d{1,2}\s*(?:st|nd|rd|th)?\s*,?\s*\d{4})\b")
DATE_ONLY = re.compile(r"^[A-Z][a-z]{2,8}\.?\s+\d{1,2}\s*(?:st|nd|rd|th)?\s*,?\s*\d{4}\.?$")
DATE_DOTTED = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")

# Body is title-only when the page just links a PDF.
PDF_LINK = re.compile(r"(?i)^\s*Notifications\s*\(\s*[\d.,]+\s*kb\s*\)")

# Signals that a body is a real circular rather than a title-only PDF stub.
# Length is NOT one of them: doc 455 is a complete circular in 819 chars and a
# body-length threshold wrongly excluded it, while doc 1149 is 11,455 chars and
# also carries a PDF link. What separates them is circular apparatus.
APPARATUS = [
    re.compile(r"(?i)\bdear\s+(sir|madam|sirs)|madam\s*/|sir\s*/\s*madam"),
    re.compile(r"(?i)yours\s+(faithfully|sincerely|truly)"),
    re.compile(r"(?i)\bsd/-|chief\s+general\s+manager|general\s+manager"
               r"|executive\s+director|principal\s+chief"),
    re.compile(r"(?i)\b(?:it\s+has\s+been\s+decided|please\s+refer|in\s+exercise\s+of"
               r"|a\s+reference\s+is\s+invited|as\s+you\s+are\s+aware)"),
]
SENTENCE = re.compile(r"\.(?:\s|$)")


def is_pdf_shell(body):
    """True when the page is only a PDF link plus a title.

    Returns (bool, reason) so the decision is auditable rather than a bare flag.
    """
    if not PDF_LINK.match(body or ""):
        return False, None
    rest = PDF_LINK.sub("", body).strip()
    if any(p.search(rest) for p in APPARATUS):
        return False, "pdf_link_but_has_apparatus"
    if len(SENTENCE.findall(rest)) >= 2:
        return False, "pdf_link_but_has_prose"
    return True, "pdf_link_title_only"

ERA_BANDS = [(1998, 2003), (2004, 2007), (2008, 2011),
             (2012, 2015), (2016, 2019), (2020, 2026)]


def era_of(iso_date):
    if not iso_date:
        return ""
    y = int(str(iso_date)[:4])
    for a, b in ERA_BANDS:
        if a <= y <= b:
            return f"{a}-{b}"
    return ""


# RBI's own month misspellings. Found by scanning every month-like token in
# all 281 bodies against the real month names -- exactly one hit corpus-wide,
# in 12225 whose header reads "Febraury 10, 2022".
MONTH_TYPOS = {"febraury": "February"}


def parse_date(s, dayfirst=False):
    """Parse one date string to ISO. Returns None rather than guessing."""
    if not s:
        return None
    s = s.strip().rstrip(".")
    # "June 30,2013": dateutil reads "30,2013" as the decimal 30.2013 and then
    # fills in the CURRENT year, so a 2013 circular came back as 2026.
    s = re.sub(r"(\d)\s*,\s*(?=\d{4}\b)", r"\1, ", s)
    for wrong, right in MONTH_TYPOS.items():
        s = re.sub(wrong, right, s, flags=re.I)
    try:
        return dateparser.parse(s, dayfirst=dayfirst).date().isoformat()
    except (ValueError, OverflowError, TypeError):
        return None


def _container(soup):
    """table.td when present, else div#NotificationUser."""
    t = soup.find("table", class_="td")
    if t is not None:
        return t, "table.td"
    d = soup.find("div", id="NotificationUser")
    return d, ("div#NotificationUser" if d is not None else "none")


def _paragraphs(container):
    return container.find_all("p") if container is not None else []


BLOCK_TAGS = {"p", "li", "tr", "div", "dir", "ul", "ol", "dl", "dt", "dd",
              "blockquote", "center", "pre", "table",
              "h1", "h2", "h3", "h4", "h5", "h6"}


def text_blocks(container):
    """All text of the container, in order, each string exactly once.

    `container.find_all("p")` is NOT the document: about 7% of the words sit in
    table cells, list items or bare text outside any <p>, and were silently
    dropped by everything built on paragraphs alone.

    Returns [{"text", "cls", "p_ix"}]; p_ix indexes container.find_all("p"),
    None for text outside a <p>. cls is the paragraph's class on its FIRST
    block only, so a heading interrupted by a nested tag is one heading.
    """
    if container is None:
        return []
    p_ix = {id(p): i for i, p in enumerate(container.find_all("p"))}
    blocks, last = [], None
    for string in container.strings:
        piece = string.strip()
        if not piece:
            continue
        node = string.parent
        while node is not container and node.name not in BLOCK_TAGS:
            node = node.parent
        if blocks and node is last:
            blocks[-1]["parts"].append(piece)
        else:
            blocks.append({"node": node, "parts": [piece]})
            last = node
    out, seen = [], set()
    for b in blocks:
        ix = p_ix.get(id(b["node"]))
        first = ix is not None and ix not in seen
        seen.add(ix)
        text = normalize_text(" ".join(b["parts"]))
        if text:
            out.append({"text": text, "p_ix": ix,
                        "cls": b["node"].get("class") if first else None})
    return out


FORM_ACTION = re.compile(r'<form[^>]*\baction="([^"]+)"', re.I)


def page_endpoint(raw, doc_id):
    """(endpoint, id) the cached page was served from, read off the page.

    ASP.NET writes the request path into the page's own <form action>, e.g.
    "./bs_viewcontent.aspx?Id=455". Evidence carried by our copy itself, so it
    can confirm or contradict the URL a list gives us. None if absent.
    """
    for action in FORM_ACTION.findall(raw):
        m = re.search(r"([A-Za-z_]+\.aspx)\?(?:.*&(?:amp;)?)?Id=(\d+)", action, re.I)
        if m and int(m.group(2)) == int(doc_id):
            return m.group(1), int(m.group(2))
    return None


def url_matches_page(url, raw, doc_id):
    """True / False when both sides are known, None when either is missing."""
    ep = page_endpoint(raw, doc_id)
    if not url or ep is None:
        return None
    m = re.search(r"([A-Za-z_]+\.aspx)\?(?:.*&)?Id=(\d+)", url, re.I)
    return bool(m) and (m.group(1).lower(), int(m.group(2))) == (ep[0].lower(), ep[1])


def header_lines(container, limit=25):
    """The page's opening lines up to the salutation or first long paragraph.

    Line by line, whatever tag they sit in: several 2003-2009 pages print the
    date as bare text between two <p>s.
    """
    out = []
    for string in (container.strings if container is not None else []):
        line = normalize_text(string)
        if not line:
            continue
        if len(line) > 160 or re.match(r"(?i)dear\b|madam\b", line) or len(out) >= limit:
            break
        out.append(line)
    return out


def extract_refs(paragraphs, body):
    """RBI ref and departmental ref.

    They share one <p> separated by <br/>, so split the paragraph on the break
    before matching -- get_text() alone runs them together.
    """
    rbi_ref = dept_ref = None
    for p in paragraphs[:6]:
        # Split on <br> to keep the two references apart.
        parts = [normalize_text(x) for x in p.get_text("\n", strip=True).split("\n")]
        for part in parts:
            if rbi_ref is None:
                m = RBI_REF.search(part)
                if m:
                    rbi_ref = normalize_ref(m.group(0))
                    continue
            if dept_ref is None and not RBI_REF.search(part):
                m = DEPT_REF.search(part)
                if m:
                    dept_ref = normalize_ref(m.group(0))
        if rbi_ref and dept_ref:
            break
    if dept_ref is None:                       # pre-2004 pages: notification number only
        m = NOTIF_REF.search(body[:1200])
        if m:
            dept_ref = normalize_ref(m.group(0))
    return rbi_ref, dept_ref


# --- the general cross-reference date guard ------------------------------
#
# Generalised from corrections.md C4. A date that sits close to a circular
# reference which is NOT this document's own belongs to that other circular.
# The specific fix (anchor the letterhead rule to a paragraph start) handled
# docs 7 and 229; this handles the whole class.
#
# N is in TOKENS, measured between the reference and the date. Tuned in
# src/parse/tune_date_guard.py -- see data/notes/findings.md.
GUARD_TOKENS = 12

# Any circular/notification reference shape.
FOREIGN_REF = re.compile(
    r"\bRBI\s*/\s*\d{4}-\d{2,4}\s*/\s*\d+"
    r"|\bNotification\s+No\.?\s*[A-Z][\w.()\-/\s]{3,40}"
    r"|\b[A-Z]{2,6}(?:\s*\([A-Za-z]{1,6}\))?[.\s]*(?:[A-Za-z]{1,6}[.\s]*){0,4}"
    r"No?\.?\s*\d[\w.\-]*\s*/\s*[\d.]+\s*/\s*\d{2,4}", re.I)


def date_is_foreign(text, date_span, own_refs, n_tokens=GUARD_TOKENS):
    """True if a reference other than this document's own sits within
    n_tokens of the date, i.e. the date belongs to a different circular."""
    start, end = date_span
    before = text[:start].split()[-n_tokens:]
    after = text[end:].split()[:n_tokens]
    window = " ".join(before) + " ~DATE~ " + " ".join(after)
    own = {normalize_ref(r) for r in own_refs if r}
    for m in FOREIGN_REF.finditer(window):
        if normalize_ref(m.group(0)) not in own:
            return True, m.group(0)
    return False, None


LETTERHEAD = re.compile(
    r"Notification\s+No\.?\s*[\w.()\-/\s]{3,50}?[,\s]*[Dd]ated\s+"
    + DATE_TEXT.pattern, re.I)


def _starts_with_reference(txt):
    """The paragraph OPENS with a reference, i.e. it is a header line.

    A reference found mid-sentence is a circular being cited, and the date
    beside it is that circular's date. Doc 419 took 2000-10-10 this way.
    """
    if RBI_REF.match(txt) or re.match(r"(?i)ref\.", txt):
        return True
    # DEPT_REF is case-insensitive and allows 40 letters before the number, so
    # "issued by the Bank vide Circular No. IECD. 3 / ..." matches from its
    # first word. A real reference has no ordinary words before its number.
    m = DEPT_REF.match(txt)
    return bool(m) and not re.search(r"\b[a-z]{3,}\b", re.split(r"\d", m.group(0))[0])


def extract_issue_date(paragraphs, body, own_refs=(), guard=True,
                       n_tokens=GUARD_TOKENS, header=()):
    """Issue date from the page. <p align="right"> first, then the header text.

    The document's OWN date lines (1, 2, 3) are tried before any rule that
    reads a date beside a reference (4), because only the latter can pick up
    somebody else's date. `header` is header_lines(); used last, only when no
    paragraph carried a date.

    Returns (iso_date, how_found).
    """
    texts = [normalize_text(p.get_text(" ", strip=True)) for p in paragraphs[:10]]

    # 1. The modern form: a right-aligned date paragraph.
    for p, txt in zip(paragraphs[:8], texts):
        if p.get("align") and p.get("align").lower() == "right":
            m = DATE_TEXT.search(txt)
            if m:
                d = parse_date(m.group(1))
                if d:
                    return d, "p[align=right]"

    # 2. A standalone header paragraph that is nothing but a date (doc 45:
    #    'May 25, 1999' as its own align=JUSTIFY paragraph).
    for txt in texts:
        if txt and DATE_ONLY.match(txt):
            d = parse_date(txt)
            if d:
                return d, "date-only-paragraph"   # whole paragraph IS the date

    # 3. Pre-2004 letterhead, and ONLY that shape:
    #    "Notification No. DFC.119/DG(SPT)-98 Dated January 31, 1998."
    #    A bare "dated <date>" anywhere else in the opening paragraph is a
    #    cross-reference to a DIFFERENT circular -- doc 8 opens "In exercise of
    #    the powers conferred ..." and cites a 1997 notification, which this
    #    rule previously mistook for its own issue date. A null is correct
    #    here; a plausible wrong date is the failure mode CLAUDE.md s9 warns
    #    about, so require the notification number immediately before.
    #    Anchored at the START of a paragraph. Un-anchored, this matched
    #    cross-references embedded mid-sentence -- doc 7 ("...hereby directs
    #    that the directions contained in Notification No.DFC.117/DG(SPT)/98
    #    dated January 2,1998 stand amended...") and doc 229 ("Please refer to
    #    the Notification No.DFC.119/DG (SPT)-98 dated January 31, 1998...")
    #    both took the date of the circular being AMENDED as their own.
    for txt in texts:
        m = LETTERHEAD.match(txt)
        if m:
            d = parse_date(m.group(1))
            if d:
                # No guard here on purpose: this rule is anchored to the START
                # of a paragraph matching "Notification No. <ref> dated <date>",
                # which IS this document's own letterhead. The reference beside
                # the date is the document's own by construction, so applying
                # the foreign-reference guard would reject every valid
                # letterhead (it rejected doc 632).
                return d, "letterhead-dated"

    # 4. A date on the document's own reference line. The line must START with
    #    the reference: mid-sentence it is a citation (corrections.md C13).
    for txt in texts:
        if not txt or len(txt) > 200:
            continue
        if _starts_with_reference(txt):
            m = DATE_TEXT.search(txt)
            if m:
                d = parse_date(m.group(1))
                if d:
                    if guard:
                        foreign, which = date_is_foreign(txt, m.span(1), own_refs,
                                                         n_tokens)
                        if foreign:
                            continue
                    return d, "date-beside-ref"

    # 5. Same two own-date shapes, but printed outside any <p> (docs 1281, 3543,
    #    4845, 4860). Header lines only, so body citations are out of reach.
    for line in header:
        m = LETTERHEAD.match(line)
        d = parse_date(m.group(1) if m else line if DATE_ONLY.match(line) else None)
        if d:
            return d, "header-line"

    return None, "not-found"


def extract_update_history(body):
    """All 'Updated as on' / 'as amended upto' stamps, ISO, newest first."""
    stamps = set()
    for pat in (UPDATED_AS_ON, AS_AMENDED_UPTO):
        for raw in pat.findall(body):
            d = parse_date(raw)
            if d:
                stamps.add(d)
    return sorted(stamps, reverse=True)


def extract_repeal(container, raw_html):
    """Watermark image and, when present, the red banner and its target Id."""
    wm = WATERMARK.search(raw_html)
    watermark = wm.group(1) if wm else None

    banner_text = banner_target = None
    if container is not None:
        for el in container.find_all(["span", "font"], limit=40):
            style = (el.get("style") or "") + " " + str(el.get("color") or "")
            if not re.search(r"(?i)color:\s*red|red", style):
                continue
            txt = normalize_text(el.get_text(" ", strip=True))
            if not BANNER_WORDS.search(txt):
                continue
            holder = el.find_parent("p") or el
            banner_text = normalize_text(holder.get_text(" ", strip=True))
            a = holder.find("a", href=True)
            if a:
                m = ID_IN_HREF.search(a["href"])
                if m:
                    banner_target = int(m.group(1))
            break
    return watermark, banner_text, banner_target


def parse_document(path, withdrawal_list_date=None, title_hint=None, fetch_date=None,
                   source_url=None):
    """One cached page -> one document record.

    `source_url` is the URL the source list gives. It is never rebuilt from the
    Id: Id spaces are not shared between endpoints (CLAUDE.md s5). Without it
    `url` stays null.
    """
    path = pathlib.Path(path)
    doc_id = int(path.stem)
    raw = path.read_text(encoding="utf-8")
    soup = BeautifulSoup(raw, "lxml")
    container, anchor = _container(soup)
    ps = _paragraphs(container)

    body = normalize_text(container.get_text(" ", strip=True)) if container is not None else ""
    heads = [normalize_text(p.get_text(" ", strip=True))
             for p in ps if p.get("class") and "head" in p.get("class")]

    rbi_ref, dept_ref = extract_refs(ps, body)
    issue_date, issue_date_src = extract_issue_date(
        ps, body, own_refs=(rbi_ref, dept_ref), header=header_lines(container))
    update_history = extract_update_history(body)
    watermark, banner_text, banner_target = extract_repeal(container, raw)

    title = None
    for p in ps[:12]:
        if p.get("class") and "head" in p.get("class"):
            title = normalize_text(p.get_text(" ", strip=True))
            break
    if title is None:
        title = (title_hint or "").strip() or None

    shell, shell_reason = is_pdf_shell(body)

    # --- mutable / immutable -------------------------------------------------
    # mutable = the page shows the text has been revised since issue.
    #
    # Two pieces of EVIDENCE, no heuristics:
    #   1. "Updated as on <date>" stamps in the header
    #   2. a Previous Versions link (NotificationPreVersion.aspx)
    #
    # The old rule also counted any title matching "Master Direction/Circular".
    # That stood in for evidence we did not have, and it was wrong in both
    # directions: the Nov-2025 consolidation renamed Master Directions to
    # "Reserve Bank of India (X) Directions, YYYY", so the test matched 0 of
    # the 13 live ones, while it also marked never-revised Master Circulars
    # mutable when their pages genuinely do carry their issue-date text.
    #
    # A document never revised really does have its issue-date text on the
    # page, so classifying it immutable is correct, not merely convenient.
    has_prev_versions = bool(PREV_VERSIONS.search(raw))
    mutable = bool(update_history) or has_prev_versions

    if fetch_date is None:
        fetch_date = dt.date.fromtimestamp(path.stat().st_mtime).isoformat()
    text_as_of = fetch_date if mutable else issue_date

    return {
        "id": doc_id,
        "url": source_url,
        "url_verified": url_matches_page(source_url, raw, doc_id),
        "rbi_ref": rbi_ref,
        "dept_ref": dept_ref,
        "title": title,
        "issue_date": issue_date,
        "issue_date_source": issue_date_src,
        "withdrawal_list_date": withdrawal_list_date,
        "era": era_of(issue_date),
        "status": "withdrawn" if watermark else "unknown",
        "watermark": watermark,
        "repeal_banner": banner_text,
        "banner_target_id": banner_target,
        "mutable": mutable,
        "mutable_reason": ("update_stamps" if update_history else
                           ("previous_versions_link" if has_prev_versions else None)),
        "has_previous_versions": has_prev_versions,
        "text_as_of": text_as_of,
        "update_history": update_history,
        "n_updates": len(update_history),
        "anchor": anchor,
        "has_p_head": len(heads) > 0,
        "n_p": len(ps),
        "n_p_head": len(heads),
        "tier": "A" if heads else "B",
        "is_pdf_shell": shell,
        "pdf_shell_reason": shell_reason,
        "text": body,
        "char_count": len(body),
    }
