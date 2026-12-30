"""Chunking with three confidence tiers.

Every chunk records how its boundaries were obtained, so downstream metrics can
be reported across all three rather than blending them:

    boundary_confidence
      "structural"  <p class="head"> markup present            (was Tier A)
      "detected"    regex found clause boundaries at STRICT    (68 of Tier B)
      "none"        no boundaries found                        (61 of Tier B)

    chunk_granularity
      "clause"      one chunk per clause      (structural, detected)
      "paragraph"   paragraph windows         (none)
      "document"    the whole document        (short documents, see below)

### The short-document floor

The regex detector scores only 65.3% on Tier A -- documents we KNOW have clause
markup. Checking why: the failures cluster short, monotonically.

    body chars   n   strict pass rate
    <1k          4   0%
    1-2k        15   20%
    2-4k        12   42%
    4-8k        25   56%
    8-16k       35   60%
    >16k        53   96%

Median body length: 17,752 chars for passes, 5,066 for failures.

So a short circular having no detectable clause structure is not a detector
failure -- it genuinely has none. A two-paragraph circular is one instruction,
and splitting it fragments a single rule. Below WHOLE_DOC_FLOOR the document
becomes one chunk, marked `short_document`, and must NOT be counted as a
boundary-detection failure in any metric.

### No text may be lost

Every chunker below works on text_blocks() -- the whole container, in order --
not on find_all("p"), and every block goes into exactly one clause. A clause
longer than MAX_CHARS is SPLIT into parts that share its clause_ref, number and
dates; it is never cut. Each part after the first repeats up to OVERLAP_CHARS
from the end of the previous one, recorded in `overlap_chars`, so that
core_text() of all chunks concatenates back to the document exactly.
tests/test_chunk_coverage.py asserts that for every document.
"""
import json
import pathlib
import re

from bs4 import BeautifulSoup

from .build_documents import partial_ids
from .experiment_tierb import boundaries, longest_ascending_run
from .extract_html import _container, text_blocks
from .normalize import normalize_text

RAW = pathlib.Path("data/raw/circulars")
DOCS = pathlib.Path("data/parsed/documents.jsonl")
COM = pathlib.Path("data/parsed/commencement.jsonl")
OUT = pathlib.Path("data/parsed/chunks.jsonl")

WHOLE_DOC_FLOOR = 2000     # chars; see the table above
PARA_WINDOW = 3            # paragraphs per chunk when there are no boundaries
MAX_CHARS = 4000           # longest chunk; a longer clause is split, never cut
OVERLAP_CHARS = 200        # repeated between parts of ONE split clause, nowhere else

PARTIAL = partial_ids()    # the page is only an opening; the rules are in a PDF

CLAUSE_NUM = re.compile(r"^(\d{1,2})(?:\.(\d{1,2}))?[.\s]")


def strict_ok(bnds, paras):
    if len(bnds) < 3:
        return False
    top = [n for _, k, n in bnds if k == "num_dot"]
    if longest_ascending_run(top) < 3:
        return False
    covered = sum(len(paras[i]) for i, _, _ in bnds)
    total = sum(len(p) for p in paras) or 1
    return covered / total >= 0.25


def _effective_for(para_no, com):
    """Date from the commencement structure. NEVER by proximity."""
    if para_no is not None:
        for ov in com.get("overrides", []):
            if ov["para"] == para_no:
                return ov["effective_from"], "commencement_override"
    return com.get("default_effective_from"), "commencement_default"


def _units(blocks):
    """Break blocks into pieces that each fit, at the gentlest boundary that
    works: whole block, else sentence, else word, else a hard cut."""
    room = MAX_CHARS - OVERLAP_CHARS - 1
    for text in blocks:
        if len(text) <= room:
            yield text
            continue
        for sent in re.split(r"(?<=[.;:])\s+", text):
            while len(sent) > room:
                cut = sent.rfind(" ", 1, room + 1)
                cut = cut if cut > 0 else room
                yield sent[:cut].strip()
                sent = sent[cut:].strip()
            if sent:
                yield sent


def _overlap_tail(text):
    """Last <= OVERLAP_CHARS of a part, starting at a sentence if one starts
    there, else at a word. Empty when there is no clean place to start."""
    if len(text) <= OVERLAP_CHARS:
        return ""
    tail = text[-OVERLAP_CHARS:]
    m = re.search(r"[.;:]\s+(?=\S)", tail) or re.search(r"\s+", tail)
    return tail[m.end():] if m else ""


def split_clause(blocks):
    """[(text, overlap_chars)] covering every block of one clause.

    Parts are balanced rather than filled greedily, so a 4,100-character clause
    becomes two halves and not a full chunk plus a 100-character orphan.
    """
    whole = " ".join(blocks)
    if len(whole) <= MAX_CHARS:
        return [(whole, 0)]
    room = MAX_CHARS - OVERLAP_CHARS - 1
    target = len(whole) / -(-len(whole) // room)
    cores, cur = [], ""
    for u in _units(blocks):
        if cur and (len(cur) + 1 + len(u) > room or len(cur) >= target):
            cores.append(cur)
            cur = u
        else:
            cur = f"{cur} {u}" if cur else u
    cores.append(cur)
    out = [(cores[0], 0)]
    for prev, core in zip(cores, cores[1:]):
        tail = _overlap_tail(prev)
        out.append((f"{tail} {core}", len(tail) + 1) if tail else (core, 0))
    return out


def core_text(chunk):
    """The chunk's own text, without what it repeats from the previous part."""
    return chunk["text"][chunk["overlap_chars"]:]


def _emit(chunks, doc, com, idx, blocks, clause_ref, granularity, confidence,
          para_no=None, short=False):
    """Append one clause, as one chunk or as several parts."""
    if not any(t.strip() for t in blocks):
        return
    eff, eff_src = _effective_for(para_no, com)
    parts = split_clause(blocks)
    base = f"{doc['id']}::{granularity[:4]}-{idx}"
    for n, (text, overlap) in enumerate(parts, 1):
        chunks.append({
            "chunk_id": base if len(parts) == 1 else f"{base}.{n}",
            "document_id": doc["id"],
            "clause_ref": clause_ref,
            "clause_number": para_no,
            "chunk_granularity": granularity,
            "boundary_confidence": confidence,
            "short_document": short,
            "content_incomplete": doc["id"] in PARTIAL,
            "part_index": n,
            "n_parts": len(parts),
            "overlap_chars": overlap,
            "text": text,
            "char_count": len(text),
            "effective_from": eff,
            "effective_from_source": eff_src,
            "effective_from_status": com.get("effective_date_status"),
            "effective_to": None,
            "status": doc["status"],
            "mutable": doc["mutable"],
            "text_as_of": doc["text_as_of"],
            "era": doc["era"],
            "tier": doc["tier"],
            "supersedes": [],
            "superseded_by": None,
        })


def _number(text):
    m = CLAUSE_NUM.match(text)
    return int(m.group(1)) if m else None


def _is_head(block):
    return bool(block["cls"]) and "head" in block["cls"]


def chunk_html(doc, com, html):
    """Chunks for one document record, from its page."""
    container, _ = _container(BeautifulSoup(html, "lxml"))
    chunks = []

    # --- short documents: one chunk, and that is CORRECT, not a failure ---
    if doc["char_count"] < WHOLE_DOC_FLOOR:
        _emit(chunks, doc, com, 0, [doc["text"]], None, "document",
              "structural" if doc["n_p_head"] else "none", short=True)
        return chunks

    blocks = text_blocks(container)

    # --- structural: p.head headings ---
    # Headings open a clause and stay in its text. Stacked headings ("Chapter
    # III", then "A. Definitions") all belong to the clause they introduce;
    # clause_ref is the innermost.
    if doc["n_p_head"] > 0:
        idx, cur, ref, has_body = 0, [], None, False
        for b in blocks:
            if _is_head(b):
                if has_body:
                    _emit(chunks, doc, com, idx, cur, ref, "clause", "structural",
                          _number(ref or ""))
                    idx, cur, has_body = idx + 1, [], False
                ref = b["text"]
            else:
                has_body = True
            cur.append(b["text"])
        _emit(chunks, doc, com, idx, cur, ref, "clause", "structural",
              _number(ref or ""))
        return chunks

    # --- detected: regex boundaries at STRICT ---
    # Detection still runs on paragraphs, exactly as measured in findings F4,
    # so the confidence tiers do not move. Text outside a <p> joins whichever
    # clause it follows; text before the first boundary is a clause with no ref.
    paras = [(i, normalize_text(p.get_text(" ", strip=True)))
             for i, p in enumerate(container.find_all("p"))]
    paras = [(i, t) for i, t in paras if t]
    texts = [t for _, t in paras]
    bnds = boundaries(texts)
    if strict_ok(bnds, texts):
        opens = {paras[i][0] for i, _, _ in bnds}
        idx, cur, ref = 0, [], None
        for b in blocks:
            if b["p_ix"] in opens:
                opens.discard(b["p_ix"])
                _emit(chunks, doc, com, idx, cur, ref and ref[:60], "clause",
                      "detected", _number(ref or ""))
                idx, cur, ref = idx + bool(cur), [], b["text"]
            cur.append(b["text"])
        _emit(chunks, doc, com, idx, cur, ref and ref[:60], "clause", "detected",
              _number(ref or ""))
        return chunks

    # --- none: windows of PARA_WINDOW paragraphs, clause_ref stays null ---
    idx, cur, n_paras = 0, [], 0
    for b in blocks:
        if b["p_ix"] is not None and n_paras == PARA_WINDOW:
            _emit(chunks, doc, com, idx, cur, None, "paragraph", "none")
            idx, cur, n_paras = idx + 1, [], 0
        n_paras += b["p_ix"] is not None
        cur.append(b["text"])
    _emit(chunks, doc, com, idx, cur, None, "paragraph", "none")
    return chunks


def chunk_document(doc, com):
    """Return the chunks for one document record."""
    return chunk_html(doc, com,
                      (RAW / f"{doc['id']}.html").read_text(encoding="utf-8"))


def main():
    docs = [json.loads(l) for l in DOCS.open(encoding="utf-8")]
    coms = {c["doc_id"]: c for c in (json.loads(l) for l in COM.open(encoding="utf-8"))}
    out = []
    for d in docs:
        if d["is_pdf_shell"]:
            continue
        com = coms.get(d["id"], {"default_effective_from": d["issue_date"],
                                 "overrides": []})
        out += chunk_document(d, com)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for c in out:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({len(out)} chunks)")
    return out


if __name__ == "__main__":
    main()
