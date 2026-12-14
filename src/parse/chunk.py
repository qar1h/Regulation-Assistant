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
"""
import json
import pathlib
import re

from bs4 import BeautifulSoup

from .commencement import parse_commencement
from .experiment_tierb import boundaries, longest_ascending_run
from .normalize import normalize_text

RAW = pathlib.Path("data/raw/circulars")
DOCS = pathlib.Path("data/parsed/documents.jsonl")
COM = pathlib.Path("data/parsed/commencement.jsonl")
OUT = pathlib.Path("data/parsed/chunks.jsonl")

WHOLE_DOC_FLOOR = 2000     # chars; see the table above
PARA_WINDOW = 3            # paragraphs per chunk when there are no boundaries
MAX_CHARS = 4000           # hard cap so one giant clause cannot dominate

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


def paras_of(doc_id):
    soup = BeautifulSoup((RAW / f"{doc_id}.html").read_text(encoding="utf-8"), "lxml")
    c = soup.find("table", class_="td") or soup.find("div", id="NotificationUser")
    if c is None:
        return []
    return [{"text": normalize_text(p.get_text(" ", strip=True)), "cls": p.get("class")}
            for p in c.find_all("p")]


def _effective_for(para_no, com):
    """Date from the commencement structure. NEVER by proximity."""
    if para_no is not None:
        for ov in com.get("overrides", []):
            if ov["para"] == para_no:
                return ov["effective_from"], "commencement_override"
    return com.get("default_effective_from"), "commencement_default"


def _emit(chunks, doc, com, idx, text, clause_ref, granularity, confidence,
          para_no=None, short=False):
    if not text.strip():
        return
    eff, eff_src = _effective_for(para_no, com)
    chunks.append({
        "chunk_id": f"{doc['id']}::{granularity[:4]}-{idx}",
        "document_id": doc["id"],
        "clause_ref": clause_ref,
        "clause_number": para_no,
        "chunk_granularity": granularity,
        "boundary_confidence": confidence,
        "short_document": short,
        "text": text[:MAX_CHARS],
        "char_count": len(text),
        "effective_from": eff,
        "effective_from_source": eff_src,
        "effective_to": None,
        "status": doc["status"],
        "mutable": doc["mutable"],
        "text_as_of": doc["text_as_of"],
        "era": doc["era"],
        "tier": doc["tier"],
        "supersedes": [],
        "superseded_by": None,
    })


def chunk_document(doc, com):
    """Return the chunks for one document record."""
    paras = paras_of(doc["id"])
    texts = [p["text"] for p in paras if p["text"]]
    chunks = []

    # --- short documents: one chunk, and that is CORRECT, not a failure ---
    if doc["char_count"] < WHOLE_DOC_FLOOR:
        _emit(chunks, doc, com, 0, doc["text"], None, "document",
              "structural" if doc["n_p_head"] else "none", short=True)
        return chunks

    # --- structural: p.head headings ---
    if doc["n_p_head"] > 0:
        idx, cur, ref, num = 0, [], None, None
        for p in paras:
            is_head = p["cls"] and "head" in p["cls"]
            if is_head:
                if cur:
                    _emit(chunks, doc, com, idx, " ".join(cur), ref, "clause",
                          "structural", num)
                    idx += 1
                cur, ref = [], p["text"]
                m = CLAUSE_NUM.match(p["text"])
                num = int(m.group(1)) if m else None
            elif p["text"]:
                cur.append(p["text"])
        if cur:
            _emit(chunks, doc, com, idx, " ".join(cur), ref, "clause",
                  "structural", num)
        if chunks:
            return chunks

    # --- detected: regex boundaries at STRICT ---
    bnds = boundaries(texts)
    if strict_ok(bnds, texts):
        starts = [i for i, _, _ in bnds]
        for idx, s in enumerate(starts):
            e = starts[idx + 1] if idx + 1 < len(starts) else len(texts)
            body = " ".join(texts[s:e])
            m = CLAUSE_NUM.match(texts[s])
            num = int(m.group(1)) if m else None
            ref = texts[s][:60]
            _emit(chunks, doc, com, idx, body, ref, "clause", "detected", num)
        return chunks

    # --- none: paragraph windows, clause_ref stays null ---
    for idx, i in enumerate(range(0, len(texts), PARA_WINDOW)):
        _emit(chunks, doc, com, idx, " ".join(texts[i:i + PARA_WINDOW]),
              None, "paragraph", "none")
    return chunks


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
