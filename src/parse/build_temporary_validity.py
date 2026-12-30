"""Build data/parsed/temporary_validity.jsonl: provisions that the source gives for a limited time (C92).

A companion of `provision_spans.jsonl`. That overlay holds provisions with their own **start**; this one holds provisions
with their own **end**. Before it, only a withdrawal or a replacement could end a text, so a relaxation "for six months" was
shown as a rule until the circular was withdrawn seven years later.

Every row is written by hand from the source and checked here. No end date is worked out where the source gives none.

| `end_state` | meaning | effect once applied |
|---|---|---|
| `stated` | the source states the last day, or a later circular states the extended one | not eligible after `last_day`, reason `temporary_period_ended` |
| `not_established` | the source gives a last day and says that it may be changed | not eligible after that day, reason `temporary_end_not_established`: no source supports it later, and none says that it ended |
| `no_date_in_source` | called temporary, with no date | none; `valid_until` stays null |

| `applied` | meaning |
|---|---|
| `chunk_end` | the whole chunk is temporary; its window ends |
| `provision_unit` | one span is temporary: it becomes a provision unit with its own end, and is cut from the chunk afterwards |
| `pending_embedding` | as `provision_unit`, but the text of the chunk without the span is new searchable text and has no vector yet. **It changes nothing until it is approved.** |
| `not_applied` | recorded only |

An expiry is not a withdrawal, a replacement or the end of the document: `end_kind` is always `temporary_period`, and nothing
is written to `effective_to`, to the withdrawal records or to the graph. An extension is found by its own words and by the
number of the circular that it extends. The end is about **new** use of the provision: what was done within the period stays
governed by it, which the reader must be told where it matters.

    python -m src.parse.build_temporary_validity            # verify and write
    python -m src.parse.build_temporary_validity --check    # verify and compare
"""
import hashlib
import html
import json
import pathlib
import re
import sys
from datetime import date, timedelta

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "parsed" / "temporary_validity.jsonl"
OVERLAY_VERSION = "temporary-validity-1"
END_STATES = ("stated", "not_established", "no_date_in_source")
APPLIED = ("chunk_end", "provision_unit", "pending_embedding", "not_applied")
_FALLCR_EXT = {"document_id": 11442, "names": "circular dated October 19, 2018 on the captioned subject",
               "quote": "it has been decided to extend the aforesaid facilities upto March 31, 2019", "last_day": "2019-03-31"}

ENTRIES = [
    {"row_id": "11422::docu-0", "scope": "chunk", "last_day": "2020-06-30", "end_state": "stated", "date_basis": "stated",
     "applied": "chunk_end",
     "stated_period": {"wording": "a period of six months from the date of issuance of this circular", "from": "2018-11-29",
                       "months": 6, "basis": "computed_from_a_stated_duration",
                       "note": "whether 28 or 29 May 2019 was the last day does not matter: the extension was issued on 29 May 2019"},
     "evidence": [{"document_id": 11422, "quote": "The above dispensation shall be applicable to securitisation/assignment transactions "
                   "carried out during a period of six months from the date of issuance of this circular."}],
     "extensions": [
         {"document_id": 11567, "names": "DNBR (PD) CC.No.95/03.10.001/2018-19 dated November 29, 2018",
          "quote": "it has been decided to extend the dispensation provided therein till December 31, 2019", "last_day": "2019-12-31"},
         {"document_id": 11775, "names": "CC.No.95/03.10.001/2018-19 dated November 29, 2018",
          "quote": "it has been decided to extend the relaxation provided therein till June 30, 2020", "last_day": "2020-06-30"}],
     "note": "No later extension was found in the corpus or under this title in the official list. The circular's own text still says "
             "six months, so on dates from June 2019 the extension must be cited beside it."},
    {"row_id": "11567::docu-0", "scope": "chunk", "last_day": "2019-12-31", "end_state": "stated", "date_basis": "stated", "applied": "chunk_end",
     "evidence": [{"document_id": 11567, "quote": "extend the dispensation provided therein till December 31, 2019"}],
     "note": "Its own extension ended on this day. The relaxation went on under 11775, which sets another date."},
    {"row_id": "11775::docu-0", "scope": "chunk", "last_day": "2020-06-30", "end_state": "stated", "date_basis": "stated", "applied": "chunk_end",
     "evidence": [{"document_id": 11775, "quote": "extend the relaxation provided therein till June 30, 2020"}],
     "note": "Its last sentence, that all other instructions remain unchanged, sets no rule of its own."},
    {"row_id": "11396::docu-0", "scope": "chunk", "last_day": "2019-03-31", "end_state": "stated", "date_basis": "stated", "applied": "chunk_end",
     "stated_period": {"wording": "up to December 31, 2018", "to": "2018-12-31", "basis": "stated"},
     "evidence": [{"document_id": 11396, "quote": "The above additional FALLCR will be available up to December 31, 2018."},
                  {"document_id": 11396, "quote": "stands increased from 10 percent to 15 percent of capital funds, up to December 31, 2018"}],
     "extensions": [_FALLCR_EXT],
     "note": "Both of its measures have the same end and the same extension. 11624 (5 July 2019) has the same title and extends neither: "
             "it is about a further 1 per cent under another circular."},
    {"row_id": "11442::docu-0#2-3", "scope": "provision", "provision": "2-3", "last_day": "2019-03-31", "end_state": "stated",
     "date_basis": "stated", "applied": "pending_embedding",
     "span_starts_with": "2. The banks have been permitted", "span_ends_with": "extend the aforesaid facilities upto March 31, 2019.",
     "evidence": [{"document_id": 11442, "quote": "it has been decided to extend the aforesaid facilities upto March 31, 2019"}],
     "note": "Paragraph 4, the limit of 15 per cent of Tier-1 capital from 1 April 2019, stands and is not touched."},
    {"row_id": "11949::clau-2#2.2-last-sentence", "scope": "provision", "provision": "2.2-last-sentence", "last_day": "2023-03-31",
     "end_state": "stated", "date_basis": "stated", "applied": "pending_embedding",
     "span_starts_with": "In cases where the investment by a CIC", "span_ends_with": "computation of its ANW till March 31, 2023.",
     "evidence": [{"document_id": 11949, "quote": "the CIC need not deduct the excess investment as on the date of this circular from owned "
                   "funds for computation of its ANW till March 31, 2023"}],
     "note": "A concession inside a standing clause. The deduction itself stands."},
    {"row_id": "4845::docu-0", "scope": "chunk", "last_day": "2009-09-30", "end_state": "stated", "date_basis": "multiple_stated", "applied": "chunk_end",
     "evidence": [{"document_id": 4845, "quote": "The facility would not be available for any paper issued after March 31, 2009 and the SPV would "
                   "cease to make fresh purchases after June 30, 2009 and would recover all dues by September 30, 2009"}],
     "note": "Three steps with three dates. The last one is used: until then some part of the scheme was running. New paper was already "
             "outside the facility from 1 April 2009, and the text says so itself."},
    *({"row_id": f"11925::clau-{i}", "scope": "chunk", "last_day": "2020-12-31", "end_state": "not_established", "date_basis": "unknown",
       "applied": "chunk_end",
       "evidence": [{"document_id": 11925, "chunk_id": "11925::clau-1", "quote": "the SPV would cease to make fresh purchases after September 30, 2020 and "
                     "would recover all dues by December 31, 2020; or as may be modified subsequently under the scheme"}],
       "note": "The dates may have been changed under the scheme and no source here says so. The last stated day is the last one that the "
               "source supports. It is not given as the end." + (" This chunk is the letterhead of the same circular." if i == 0 else "")}
      for i in (0, 1)),
    {"row_id": "4716::docu-0", "scope": "chunk", "last_day": None, "end_state": "no_date_in_source", "date_basis": "unknown", "applied": "not_applied",
     "evidence": [{"document_id": 4716, "quote": "have been permitted, as a temporary measure, to raise foreign currency short term borrowings"}],
     "note": "The permission is in a press release that is not held. This circular sets a monthly return for it and gives no end."},
]


def _ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _written(d):
    d = date.fromisoformat(d)
    return f"{d.strftime('%B')} {d.day}, {d.year}"


class Context:
    def __init__(self, documents, chunks, root=ROOT):
        self.documents, self.chunks, self.root, self._pages = documents, chunks, pathlib.Path(root), {}

    @classmethod
    def load(cls, root=ROOT):
        def rows(name):
            return [json.loads(x) for x in (pathlib.Path(root) / "data/parsed" / name).read_text(encoding="utf-8").splitlines() if x.strip()]
        return cls({d["id"]: d for d in rows("documents.jsonl")}, {c["chunk_id"]: c for c in rows("chunks.jsonl")}, root)

    def page(self, d):
        if d not in self._pages:
            raw = (self.root / f"data/raw/circulars/{d}.html").read_bytes()
            s = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw.decode("utf-8", errors="replace"))
            self._pages[d] = (hashlib.sha256(raw).hexdigest(), _ws(html.unescape(re.sub(r"<[^>]+>", " ", s))))
        return self._pages[d]


def _in_source(ctx, d, quote, chunk_id=None):
    q = _ws(quote)
    text = ctx.chunks[chunk_id]["text"] if chunk_id else (ctx.documents.get(d) or {}).get("text")
    return bool(q) and d in ctx.documents and q in _ws(text) and q in ctx.page(d)[1]


def _span(e, text):
    """(start, end) of the provision in the chunk's text, or None if its two ends are not each there once."""
    a, b = e["span_starts_with"], e["span_ends_with"]
    if text.count(a) != 1 or text.count(b) != 1 or text.index(b) + len(b) <= text.index(a):
        return None
    return text.index(a), text.index(b) + len(b)


def verify(e, ctx):
    """Every problem with one entry. Empty means that the source says all of it."""
    rid = e["row_id"]
    cid = rid.partition("#")[0]
    chunk = ctx.chunks.get(cid)
    if chunk is None:
        return [f"{rid}: no such chunk"]
    d, doc, bad = chunk["document_id"], ctx.documents[chunk["document_id"]], []
    if e["end_state"] not in END_STATES or e["applied"] not in APPLIED:
        bad.append(f"{rid}: unknown end_state or applied")
    if (e["scope"] == "provision") != ("#" in rid) or (e["scope"] == "provision") != (e["applied"] in ("provision_unit", "pending_embedding")):
        bad.append(f"{rid}: scope, id and applied do not agree")
    for x in e["evidence"]:
        if x["document_id"] != d or not _in_source(ctx, d, x["quote"], x.get("chunk_id", cid)):
            bad.append(f"{rid}: not found word for word in {x['document_id']}: {x['quote'][:60]!r}")
    if (e["last_day"] is None) != (e["end_state"] == "no_date_in_source") or (e["last_day"] is None) != (e["applied"] == "not_applied"):
        bad.append(f"{rid}: a last day and its end_state or applied do not agree")
    if e["scope"] == "provision" and _span(e, chunk["text"]) is None:
        bad.append(f"{rid}: the span cannot be located")
    ext = e.get("extensions", [])
    before = doc["issue_date"]
    for x in ext:
        o = ctx.documents.get(x["document_id"])
        if o is None or not _in_source(ctx, x["document_id"], x["quote"]) or not _in_source(ctx, x["document_id"], x["names"]):
            bad.append(f"{rid}: the extension in {x['document_id']} is not found word for word")
            continue
        if _written(x["last_day"]) not in _ws(x["quote"]):
            bad.append(f"{rid}: the extension's words do not give {x['last_day']}")
        if _written(doc["issue_date"]) not in _ws(x["names"]):
            bad.append(f"{rid}: the extension does not name this circular's date")
        ref = re.search(r"\bNo\.\s?\d+/[\d.]+/\d{4}-\d{2}", x["names"])
        if ref and re.sub(r"\s", "", ref[0]) not in re.sub(r"\s", "", ctx.documents[d]["text"][:400]):
            bad.append(f"{rid}: the extension names another circular")
        if not before < o["issue_date"] <= x["last_day"]:
            bad.append(f"{rid}: the extensions are not in order")
        before = o["issue_date"]
    if e["last_day"] is not None:
        words = _ws(ext[-1]["quote"]) if ext else " ".join(_ws(x["quote"]) for x in e["evidence"])
        if _written(e["last_day"]) not in words:
            bad.append(f"{rid}: no source gives the last day {e['last_day']}")
        if chunk["effective_from"] is None or e["last_day"] < chunk["effective_from"]:
            bad.append(f"{rid}: it ends before it starts")
    return bad


def build(ctx=None, entries=None):
    ctx, entries = ctx or Context.load(), ENTRIES if entries is None else entries
    bad = [b for e in entries for b in verify(e, ctx)]
    ids = [e["row_id"] for e in entries]
    if len(set(ids)) != len(ids):
        bad.append("a row is given twice")
    if bad:
        raise ValueError("; ".join(bad))
    out = []
    for e in entries:
        cid, d = e["row_id"].partition("#")[0], ctx.chunks[e["row_id"].partition("#")[0]]["document_id"]
        text = ctx.chunks[cid]["text"]
        a, b = _span(e, text) if e["scope"] == "provision" else (None, None)
        by = (e.get("extensions") or [{"document_id": d}])[-1]["document_id"]
        sources = [d] + [x["document_id"] for x in e.get("extensions", [])]
        out.append({
            "overlay_version": OVERLAY_VERSION, "row_id": e["row_id"], "document_id": d, "chunk_id": cid, "scope": e["scope"],
            "provision": e.get("provision"), "start_char": a, "end_char": b, "text": None if a is None else text[a:b],
            "end_kind": "temporary_period", "end_state": e["end_state"], "last_day": e["last_day"],
            "valid_until": None if e["last_day"] is None else (date.fromisoformat(e["last_day"]) + timedelta(days=1)).isoformat(),
            "date_basis": e["date_basis"], "end_stated_in": None if e["last_day"] is None else by,
            "end_reference": None if e["last_day"] is None else ctx.documents[by]["dept_ref"] or ctx.documents[by]["rbi_ref"],
            "stated_period": e.get("stated_period"), "evidence": e["evidence"], "extensions": e.get("extensions", []),
            "applied": e["applied"], "note": e["note"],
            "raw_pages": [{"path": f"data/raw/circulars/{s}.html", "sha256": ctx.page(s)[0]} for s in sources],
            "verification": "each quotation was compared with the parsed text and the saved page; read by an agent, not confirmed by a person"})
    return out


def render(rows):
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)


def main():
    rows = build()
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == render(rows)
        print("the file is current" if same else "the file differs from its builder")
        return 0 if same else 1
    OUT.write_text(render(rows), encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
