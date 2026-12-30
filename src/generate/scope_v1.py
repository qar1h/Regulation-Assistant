"""S8-A: conservative institution-scope annotation of evidence (contract `SCOPE_VERSION`).

Stage S8, work package S8-A, of `data/notes/phase5_architecture_plan.md`. Read-only: it changes no
candidate, ranking, eligibility or role, and adds no retrieval filter. It never reads the
evaluation data (`data/eval/`): scope comes from the corpus's own words only.

**The one source of document-level scope** is an explicit applicability statement in the
document's own text, found by structure, not by topic:

- the chunk's heading (`clause_ref`) names *Applicability* (`APPLICABILITY_HEADING`), and
- inside that chunk a sentence says "These [Master] Directions ... shall be applicable to / shall
  apply to <subject>" (`STATEMENT`).

The subject phrase runs to "(hereinafter", the end of the sentence or a colon. Institution
categories are read from that phrase with the query parser's own extractor
(`query_refs.extract_institutions`), so there is one vocabulary. A statement is recorded with its
exact quotation, chunk and heading. It is:

| status | when |
|---|---|
| `explicit_applicable` | the subject phrase begins with a recognised category (`every`, `all`, `the` allowed before it) |
| `ambiguous_or_mixed` | the subject is a list introduced by "following" or a colon, a part-applicability list follows, the category is not the head of the phrase ("every auditor of an NBFC", 10621), or no recognised category is named (All India Financial Institutions) |

An exception the statement itself states ("except directions contained in Chapter IX", 12939) is
kept as `unlocated_exceptions`: its location is not resolved, so no provision is excluded by it.

A clause heading that says "(not applicable to <category>)" is an explicit **provision-level**
exclusion for that passage; it is the only provision-level rule. When the heading excludes only part
of the category ("not applicable to HFCs in Upper Layer", 12939::clau-42) it is kept with its
`subset_qualifier` and gives `overlap_not_established`, never `mismatch`.

**What is never done.** A document title, a passage that merely mentions an institution, the
dataset notes and the gold questions never establish scope. Title mentions are recorded as
`title_mentions` with `establishes_scope: false`. No statement is inherited from another document.

**Inheritance.** Every passage of a document with a statement carries it as
`inherited_from_document_applicability` (or `own_passage` for the statement's own chunk), with the
statement's chunk, heading and quotation as its source. A passage-level exclusion overrides the
inherited status to `mixed`.

**Comparison with the question.** Only POSITIVE question mentions are scope (S3: excluded and
contrasted categories are not). Per member and per question category:

| outcome | when |
|---|---|
| `match` | an explicit category equals the question's, sub-type included (both name none, or the same one: small finance bank, NBFC-Factor) |
| `mismatch` | explicit categories, all of other top-level categories with no recorded overlap (bank vs NBFC, bank vs HFC); or a passage-level exclusion names the question's whole category |
| `overlap_not_established` | a recorded overlap only: HFCs and CICs are categories of NBFCs (`OVERLAP`), or the sub-types differ or only one side names one. Neither applicability nor its absence is established |
| `scope_not_established` | the member has no explicit statement, or an ambiguous or mixed one |

A `mismatch` is a known institution-scope limitation. It is **not** staleness (F16, R1): a rule
for another company group is not an earlier version of the rule.
"""
import hashlib
import json
import pathlib
import re

from src.retrieve.contracts import Category, Polarity
from src.retrieve.query_refs import extract_institutions

SCOPE_VERSION = "s8-scope-1"
ROOT = pathlib.Path(__file__).resolve().parents[2]
APPLICABILITY_HEADING = re.compile(r"\bapplicab", re.I)
STATEMENT = re.compile(
    r"\b(?:These|The)\s+(?:Master\s+)?Directions?"
    r"(?P<except>\s*,\s*except\s+(?P<exc>[^,]{1,160}),)?"
    r"\s+shall\s+(?:be\s+applicable|apply)\s+to\s+"
    r"(?P<subject>.{2,400}?)(?=\s*\(hereinafter|\.\s|\.$|;|:|$)", re.I | re.S)
PART_APPLICABLE = re.compile(r"\bshall\s+be\s+partly\s+applicable\b", re.I)
HEAD_PREFIX = re.compile(r"^(?:(?:every|all|any|the|such)\s+)*", re.I)
HEADING_EXCLUSION = re.compile(r"\bnot\s+applicable\s+to\s+(?P<what>[^)]{2,120})", re.I)
# Recorded overlaps between top-level categories. HFCs: "various regulations have been issued
# treating HFCs as a category of NBFCs" (12719 para 2, quoted in F16). CICs are NBFCs by
# definition (NBFC-CIC). An overlap never establishes applicability: it only prevents a mismatch.
OVERLAP = {frozenset({"hfc", "nbfc"}): "HFCs are treated as a category of NBFCs (12719 para 2, F16)",
           frozenset({"cic", "nbfc"}): "CICs are a category of NBFC (NBFC-CIC)"}
OUTCOMES = ("match", "mismatch", "overlap_not_established", "scope_not_established")
STATUSES = ("explicit_applicable", "explicit_exclusion", "mixed", "ambiguous_or_mixed",
            "not_established")


def _cats(text):
    return [{"category": m.category.value, "detail": m.detail, "raw": m.raw, "span": list(m.span)}
            for m in extract_institutions(text) if m.polarity is Polarity.POSITIVE]


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


QUALIFIER = re.compile(r"^\s*[-\u2013\u2014]\s*(?P<q>[A-Za-z][A-Za-z ]{1,40}?)(?=\s*(?:\(|registered|as\s+defined|,|$))")


def _qualify(subject, cats):
    """A category directly followed by a dash and a qualifier names a sub-type the extractor does
    not know ("Non-Banking Financial Company - Factor", 7462): record it as the detail, so a
    question about the category in general is not a match."""
    out = []
    for c in cats:
        m = QUALIFIER.match(subject[c["span"][1]:])
        if m and c["detail"] is None:
            c = {**c, "detail": "qualified:" + m.group("q").strip().lower()}
        out.append(c)
    return out


def read_statement(chunk):
    """The applicability statement of one chunk, or None. Pure: chunk fields only."""
    if not APPLICABILITY_HEADING.search(chunk.get("clause_ref") or ""):
        return None
    if chunk.get("part_index", 1) != 1:
        return None
    text = chunk["text"]
    m = STATEMENT.search(text)
    if m is None:
        return None
    subject = m.group("subject").strip()
    end = m.end("subject")
    tail = text[end:end + 2]
    sentence_end = text.find(". ", end)
    quote = text[m.start(): (sentence_end + 1) if sentence_end != -1 else len(text)].strip()
    cats = _qualify(subject, _cats(subject))
    head = HEAD_PREFIX.sub("", subject)
    reasons = []
    if re.match(r"(?:the\s+)?following\b", subject, re.I) or tail.lstrip().startswith(":") or \
            re.search(r"\bfollowing\b", subject[:40], re.I):
        reasons.append("the subject is an enumerated list, which is not parsed")
    if PART_APPLICABLE.search(text):
        reasons.append("the same clause makes the directions partly applicable to further categories")
    if not cats:
        reasons.append("no recognised institution category is named in the subject")
    elif cats[0]["span"][0] != len(subject) - len(head):
        reasons.append("the recognised category is not the head of the subject phrase")
    return {"document_id": chunk["document_id"], "chunk_id": chunk["chunk_id"],
            "clause_ref": chunk.get("clause_ref"), "quote": quote, "subject": subject,
            "categories": [{k: c[k] for k in ("category", "detail", "raw")} for c in cats],
            "unlocated_exceptions": [m.group("exc").strip()] if m.group("exc") else [],
            "qualifiers": (["unless specified otherwise"] if re.search(r"unless\s+specified\s+otherwise",
                                                                         text[m.start():m.start() + 600], re.I)
                           else []),
            "status": "ambiguous_or_mixed" if reasons else "explicit_applicable",
            "ambiguity": reasons,
            "boundary_confidence": chunk.get("boundary_confidence")}


def heading_exclusion(clause_ref):
    """A passage-level exclusion from the passage's own heading, or None."""
    m = HEADING_EXCLUSION.search(clause_ref or "")
    if m is None:
        return None
    what = m.group("what").strip()
    cats = _cats(what)
    if not cats:
        return None
    rest = what[cats[-1]["span"][1]:].strip(" .,;")
    return {"heading": clause_ref, "quote": m.group(0),
            "categories": [{k: c[k] for k in ("category", "detail", "raw")} for c in cats],
            "subset_qualifier": rest or None}


class ScopeIndex:
    """Document-level applicability statements and per-chunk heading exclusions, built once from
    the parsed chunks (read only). `statements[d]` holds the first statement of document d in
    chunk order; later ones are kept in `other_statements` and make the document mixed."""

    def __init__(self, chunks, documents):
        self.statements, self.other_statements, self.exclusions, self.titles = {}, {}, {}, {}
        for c in chunks:
            st = read_statement(c)
            if st is not None:
                if c["document_id"] in self.statements:
                    self.other_statements.setdefault(c["document_id"], []).append(st)
                else:
                    self.statements[c["document_id"]] = st
            ex = heading_exclusion(c.get("clause_ref"))
            if ex is not None:
                self.exclusions[c["chunk_id"]] = ex
        for d, meta in documents.items():
            self.titles[d] = [{k: x[k] for k in ("category", "detail", "raw")} for x in _cats(meta.get("title") or "")]
        for d, more in self.other_statements.items():
            self.statements[d] = {**self.statements[d], "status": "ambiguous_or_mixed",
                                  "ambiguity": self.statements[d]["ambiguity"] +
                                  [f"{len(more)} further applicability statement(s) in the document"]}
        self.fingerprint = _digest({"version": SCOPE_VERSION, "statements": self.statements,
                                    "exclusions": self.exclusions})

    @classmethod
    def load(cls, root=ROOT):
        root = pathlib.Path(root)
        rows = []
        for f in ("chunks", "live_chunks"):
            rows += [json.loads(x) for x in (root / "data" / "parsed" / f"{f}.jsonl").read_text(
                encoding="utf-8").splitlines() if x.strip()]
        docs = {}
        for f in ("documents", "live_documents"):
            for x in (root / "data" / "parsed" / f"{f}.jsonl").read_text(encoding="utf-8").splitlines():
                if x.strip():
                    d = json.loads(x)
                    docs[d["id"]] = d
        return cls(rows, docs)

    def describe(self):
        st = list(self.statements.values())
        return {"version": SCOPE_VERSION, "fingerprint": self.fingerprint,
                "documents_with_statement": len(st),
                "explicit_applicable": sum(s["status"] == "explicit_applicable" for s in st),
                "ambiguous_or_mixed": sum(s["status"] == "ambiguous_or_mixed" for s in st),
                "passages_with_heading_exclusion": len(self.exclusions),
                "source": "explicit applicability statements under an Applicability heading, and "
                          "'not applicable to' clause headings; never titles, mentions or "
                          "evaluation data"}

    def member_scope(self, document_id, chunk_id, clause_ref, question_categories):
        """The scope record of one source identity, compared with the question's POSITIVE
        categories (`question_categories`: dicts with category, detail, raw)."""
        st = self.statements.get(document_id)
        ex = self.exclusions.get(chunk_id) or heading_exclusion(clause_ref)
        title = self.titles.get(document_id, [])
        if st is None:
            status, basis, source = "not_established", None, None
        else:
            own = st["chunk_id"] == chunk_id or (chunk_id or "").startswith(st["chunk_id"] + ".")
            basis = "own_passage" if own else "inherited_from_document_applicability"
            source = {k: st[k] for k in ("chunk_id", "clause_ref", "quote")}
            status = st["status"]
        if ex is not None:
            status = "mixed" if status == "explicit_applicable" else (
                "explicit_exclusion" if status == "not_established" else status)
        rec = {"status": status, "basis": basis, "source": source,
               "categories": list(st["categories"]) if st else [],
               "unlocated_exceptions": list(st["unlocated_exceptions"]) if st else [],
               "qualifiers": list(st["qualifiers"]) if st else [],
               "ambiguity": list(st["ambiguity"]) if st else [],
               "passage_exclusion": ex,
               "title_mentions": title, "title_establishes_scope": False,
               "question_comparison": [compare(q, st, ex) for q in question_categories]}
        return rec


def compare(q, st, ex):
    """One question category against one member's statement and exclusion."""
    out = {"question_category": q["category"], "question_detail": q.get("detail"), "question_raw": q.get("raw")}
    if ex is not None and any(c["category"] == q["category"] for c in ex["categories"]):
        if ex["subset_qualifier"]:
            return {**out, "outcome": "overlap_not_established",
                    "basis": "the passage's own heading excludes part of this category: " + ex["subset_qualifier"],
                    "quote": ex["quote"]}
        return {**out, "outcome": "mismatch", "basis": "the passage's own heading excludes this category",
                "quote": ex["quote"]}
    if st is None or st["status"] != "explicit_applicable":
        return {**out, "outcome": "scope_not_established",
                "basis": "no explicit applicability statement" if st is None else
                         "the applicability statement is ambiguous or mixed"}
    same = [c for c in st["categories"] if c["category"] == q["category"]]
    if same:
        if not any(c["detail"] == q.get("detail") for c in same):
            return {**out, "outcome": "overlap_not_established",
                    "basis": "same category, but the sub-types differ or only one side names one: "
                             "statement " + ", ".join(str(c["detail"]) for c in same) +
                             "; question " + str(q.get("detail"))}
        return {**out, "outcome": "match", "basis": "the applicability statement names this category",
                **({"caveat": "the statement's own exceptions are not located: " +
                   "; ".join(st["unlocated_exceptions"])} if st["unlocated_exceptions"] else {})}
    for c in st["categories"]:
        why = OVERLAP.get(frozenset({c["category"], q["category"]}))
        if why:
            return {**out, "outcome": "overlap_not_established", "basis": why}
    return {**out, "outcome": "mismatch",
            "basis": "the applicability statement names only other categories: " +
                     ", ".join(sorted({c["category"] for c in st["categories"]}))}


def question_categories(parse):
    """The question's positive institution categories, from the S3 parse carried by S5."""
    return [{"category": i["category"], "detail": i.get("detail"), "raw": i.get("raw")}
            for i in (parse or {}).get("institutions", []) if i.get("polarity", "positive") == "positive"]
