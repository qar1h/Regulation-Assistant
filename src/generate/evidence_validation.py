"""S8-B: is what a model reads still what the source says? Four layers, checked apart.

| layer | question | function |
|---|---|---|
| A extraction | did we read the source's own statement? | `extraction` |
| B bundle | does the bundle hold what the source and the graph say? | `bundle` |
| C preservation | does the text say everything the input says? | `model_view_check.check` |
| D identity | are these the declared messages, by hash? | `benchmark_r5` |

**Why.** Before this, only C and D were checked. Both passed for B01's r4 input while 12952's applicability
statement was missing (C78): it was lost before the bundle was built, so there was nothing to compare with
(C79). A layer cannot vouch for the one before it.

**Layer A rests on reading** (`scope-audit-1.json`; `scope-audit-2.json` replaces it for the documents it read), by the assistant that built the extractor; no person has
reviewed it. `agrees_with_source_excerpt`: the verdict was typed from excerpts of the source before the extractor
existed. `agrees_with_extractor_reading`: it was typed from the extractor's own shortened output, so it is not
independent. A document outside the audit gets no verdict of correctness, also when a statement was found in it. A
second pattern lists the sentences to read; it proves nothing by itself.

Layer B compares with the files a bundle comes from: parsed chunks and documents, `relationships.jsonl` and
`withdrawals.jsonl`. It never reads evaluation data. It is a check of prepared inputs, not the answer verifier.
"""
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDITS = ROOT / "data" / "benchmark" / "s8b" / "audits"
_squash = lambda t: re.sub(r"\s+", "", t)
_SENTENCE = re.compile(r"[^.;]*\b(?:appl(?:y|ies|icable|icability)|extend(?:s|ed)?|cover(?:s|ed)?)\b[^.;]*", re.I)
_HEADING = re.compile(r"\b(?:Application|Applicability|Scope|Coverage)\b[^.;]{0,30}\b[Tt]o\b[^.;]{0,160}")
_INSTRUMENT = re.compile(r"\b(?:direction|circular|guideline|instruction|framework|regulation|scheme)s?\b", re.I)
_BODY = re.compile(r"\b(?:compan|bank|institution|nbfc|hfc|auditor|entit|lender)\w*", re.I)


class Sources:
    """The files that bundles are made from, read directly."""

    def __init__(self, chunks, documents, relationships, withdrawals, audits):
        self.chunks, self.documents = chunks, documents
        self.relationships, self.withdrawals, self.audits = relationships, withdrawals, audits
        self.text = collections.defaultdict(str)
        for c in chunks.values():
            self.text[c["document_id"]] += " " + c["text"]

    @classmethod
    def load(cls, root=ROOT):
        rows = lambda *p: [json.loads(x) for x in Path(root).joinpath("data", *p).read_text(encoding="utf-8").splitlines() if x.strip()]
        audits = {}
        for f in sorted(AUDITS.glob("scope-audit-*.json")):
            for d, a in json.loads(f.read_text(encoding="utf-8"))["documents"].items():
                audits[int(d)] = {**a, "audit": f.stem}
        return cls({c["chunk_id"]: c for f in ("chunks", "live_chunks") for c in rows("parsed", f"{f}.jsonl")},
                   {d["id"]: d for f in ("documents", "live_documents") for d in rows("parsed", f"{f}.jsonl")},
                   rows("graph", "relationships.jsonl"), {w["document_id"]: w for w in rows("parsed", "withdrawals.jsonl")}, audits)


# ---------------------------------------------------------------- A: extraction

def group_names(entries):
    return [(e["raw"] if e["category"] == "other" else e["category"] + (f"({e['detail']})" if e["detail"] else "")) + ("*" if e.get("narrowed_by") else "")
            for e in entries]


def against_audit(b, a, text):
    """What one extracted block says otherwise than the audit."""
    inc, exc, par = (group_names(b[k]) for k in ("categories", "excluded", "partly"))
    fit = lambda want, got: any((want[6:].rstrip("*").lower() in g.lower()) if want.startswith("other:") else want == g for g in got)
    bad = [f"{name} {w}" for name, ws, got in (("included", a["included"], inc), ("excluded", a["excluded"], exc), ("partly", a["partly"], par))
           for w in ws if not fit(w, got)]
    plain = {x.rstrip("*") for x in inc}
    if a["group"] != "other_wording" and len(plain) != len({x.rstrip("*") for x in a["included"]}):
        bad.append(f"included count {inc}")
    bad += [f"excluded {k} x{v}" for k, v in collections.Counter(a["excluded"]).items() if v > 1 and exc.count(k) != v]
    bad += [f"quote lacks {w!r}" for w in a["must_quote"] if _squash(w) not in _squash(b["quote"])]
    if _squash(b["quote"]) not in _squash(text):
        bad.append("the quotation is not in the source text")
    if a["reach"] in ("document", "instrument", "item") and b.get("reach") != a["reach"]:
        bad.append(f"reach {b.get('reach')}")
    if (b["status"] == "explicit_applicable") == (a["reach"] == "unsettled"):
        bad.append(f"status {b['status']} {b['ambiguity']}")
    return bad


def to_read(text):
    """Sentences that may say whom the document covers. A list for a reader, not a verdict."""
    return [re.sub(r"\s+", " ", m[0]).strip() for m in _SENTENCE.finditer(text) if _INSTRUMENT.search(m[0]) and _BODY.search(m[0])] + \
        [re.sub(r"\s+", " ", m[0]).strip() for m in _HEADING.finditer(text) if _BODY.search(m[0])]


def extraction(document_ids, index, src):
    """{document: verdict}. `missed`, `false_positive` and `differs` are errors; the `..not_read` ones are open."""
    out = {}
    agrees = lambda a: "agrees_with_source_excerpt" if a["basis"] == "source_excerpt" else "agrees_with_extractor_reading"
    for d in document_ids:
        blocks, a = index.statements.get(d, []), src.audits.get(d)
        blocks = blocks if isinstance(blocks, list) else [{**blocks, "excluded": [], "partly": []}]
        if a is None:
            sentences = to_read(src.text[d])
            out[d] = {"verdict": "statement_not_read" if blocks else "no_wording" if not sentences else "not_read", "to_read": sentences,
                      **({"extracted": blocks[0]["quote"]} if blocks else {})}
        elif a["reach"] == "none":
            out[d] = {"verdict": "false_positive" if blocks else agrees(a), "audit": a["audit"], "note": a["note"]}
        elif not blocks:
            out[d] = {"verdict": "missed", "audit": a["audit"], "note": a["note"]}
        else:
            bad = against_audit(blocks[0], a, src.text[d])
            out[d] = {"verdict": "differs" if bad else agrees(a), "audit": a["audit"], "differences": bad}
    return out


# ---------------------------------------------------------------- B: the bundle against its sources

def bundle(b, gi, index, src):
    """Every difference between the bundle and the files it was made from; with `gi`, also the generation input."""
    bad = []
    segs = {s["segment_id"]: (s["first"], s["last"]) for s in b["segments"]}
    asked = [{"category": i["category"], "detail": i.get("detail"), "raw": i.get("raw")} for i in b["request"]["institutions"] if i.get("polarity") == "positive"]
    for c in b["cards"]:
        for ci in c["citations"]:
            cid, d, ch = ci["citation_id"], ci["document_id"], src.chunks.get(ci["chunk_id"])
            doc = src.documents.get(d)
            if ch is None or doc is None or ch["document_id"] != d:
                bad.append(f"{cid}: chunk {ci['chunk_id']} is not of document {d}")
                continue
            at = 0
            for p in ci["pieces"]:
                got, want = c["text"][slice(*p["text_span"])], ch["text"][slice(*p["source_span"])]
                if got != want or not got:
                    bad.append(f"{p['piece_id']}: the passage differs from {ci['chunk_id']}")
                if c["text"][at:p["text_span"][0]].strip():
                    bad.append(f"{p['piece_id']}: text before it belongs to no piece")
                at = p["text_span"][1]
            if c["text"][at:].strip():
                bad.append(f"{cid}: text at the end belongs to no piece")
            bad += [f"{cid}: {k} is {ci['document'][k]!r}, the source has {doc[k]!r}" for k in ("title", "rbi_ref", "dept_ref", "issue_date")
                    if ci["document"][k] != doc[k]]
            if ci["clause_ref"] != ch["clause_ref"]:
                bad.append(f"{cid}: clause {ci['clause_ref']!r}, the source has {ch['clause_ref']!r}")
            want = json.loads(json.dumps(index.member_scope(d, ci["chunk_id"], ci["clause_ref"], [], validity=ci["validity"], segment=segs[c["segment_id"]])))
            have = {k: ci["scope"].get(k, "absent") for k in want if k != "question_comparison"}
            diff = [k for k, v in have.items() if v != want[k]]
            if diff:
                bad.append(f"{cid} (document {d}): scope fields {diff} are not what the source index gives")
            st = ci["scope"]["source"]
            if st and _squash(st["quote"]) not in _squash(src.text[d]):
                bad.append(f"{cid}: the applicability quotation is not in document {d}")
            if [q["question_category"] for q in ci["scope"]["question_comparison"]] != [q["category"] for q in asked]:
                bad.append(f"{cid}: compared with other categories than the question's")
    for rid, r in b["relationships"].items():
        s = src.relationships[r["relationship_index"]]
        pairs = [("relation_type", r["relation_type"], s["relation_type"]), ("scope", r["scope"], s["scope"]), ("attribution", r["attribution"], s["attribution"]),
                 ("later document", r["superseding"]["document_id"], s["superseding_id"]), ("later reference", r["superseding"]["reference"], s["superseding_ref"]),
                 ("later issue date", r["superseding"]["issue_date"], s["superseding_issue_date"]),
                 ("earlier document", r["superseded"]["document_id"], s["superseded_id"]), ("earlier reference", r["superseded"]["reference"], s["superseded_ref"]),
                 ("date basis", r["dates"]["date_basis"], s["date_basis"]), ("closing date", r["dates"]["closing_date"], s["closing_date"]),
                 ("established", r["dates"]["effective_date_established"], s["effective_date_established"]),
                 ("closes", r["closure"]["closure_capable"], s["closes_superseded"])]
        bad += [f"{rid}: {n} is {x!r}, the graph has {y!r}" for n, x, y in pairs if x != y]
    for r in b["relationship_records"]:
        rel = b["relationships"].get(r["relationship_id"])
        if rel is None or (r["identities"]["superseding"], r["identities"]["superseded"]) != (rel["superseding"]["document_id"], rel["superseded"]["document_id"]) \
                or r["dates"] != rel["dates"]:
            bad.append(f"{r['record_id']} is not the relationship it names")
    for r in b["withdrawal_records"]:
        w = src.withdrawals.get(r["document_id"])
        if w is None or r["withdrawn_on"] != w["withdrawn_on"]:
            bad.append(f"{r['record_id']}: withdrawn on {r['withdrawn_on']}, the withdrawal record has {w and w['withdrawn_on']}")
    if gi is not None:
        text = {c["card_id"]: (c["text"], [ci["citation_id"] for ci in c["citations"]]) for c in b["cards"]}
        if text != {e["card_id"]: (e["text"], [s["citation_id"] for s in e["sources"]]) for e in gi["evidence"]}:
            bad.append("the generation input holds other cards than the bundle")
        n = len(b["excluded_records"]) + len(b["relationship_records"]) + len(b["withdrawal_records"])
        if len(gi["records"]) != n:
            bad.append("the generation input holds another number of records than the bundle")
    return bad
