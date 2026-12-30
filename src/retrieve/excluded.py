"""Excluded-evidence lookup for S5: why a text is NOT presented as in force on a date.

Stage S5 of `data/notes/phase5_architecture_plan.md` (§6.3 "Nothing pruned is lost", and the S4
decision "excluded-unit lookup stays a separate keyword or metadata mechanism").

**Structurally separate.** This module never touches the search entries, the Qdrant index, BM25 or
fusion. It reads the original retrieval units (`data/index/units.jsonl`), the eligibility engine
(`src.retrieve.eligibility`, the one implementation of the temporal rules: reasons come from
`eligibility.decide`), the withdrawal records and the relationship file. Its results are returned
in their own field of the S5 result and are never added to a candidate pool. No document
embedding is made.

**What it finds, for one date and one configuration:**

- `named_documents`: for each document the question names, how many of its units are eligible and
  excluded, by reason, a few of its excluded units that match the question's words, and its
  document-level evidence, kept in three separate kinds:
  - `withdrawal_evidence`: the withdrawal events (`withdrawals.jsonl`), with list, circular,
    quotation and date basis;
  - `replacement_evidence`: `replaces` relationships naming the document as replaced or replacing,
    with scope, attribution, whether the row may close a document at all
    (`eligibility.closure_from_relationship`) and whether this configuration admits that closure;
  - `consolidation_or_amendment_evidence`: `consolidates`, `amends` and `partially_withdraws`
    rows. These never close a document.
  Rows come only from the files: nothing is inferred, no RBI link is invented.
- `named_paragraphs`: each provision the question names, with the kind(s) the question used
  (`requested_provisions`, from `ParsedQuery.provisions`), and three outcomes kept apart:
  - temporal ineligibility: `excluded` or `partly_excluded`, each excluded unit with its reason;
  - `no_heading_match` (a paragraph-like label no heading or provision unit carries) or
    `location_unresolved` (an annex, chapter, appendix or schedule no heading names): the
    location is unresolved. Neither is a claim that the provision is absent;
  - confirmed absence is never reported: the units cannot establish it.
  An annex or chapter is matched only by a heading that names it (`container_of`), never by a
  paragraph label, and such a match covers the heading unit only (`extent`). Several headings
  with the same label are all kept (`ambiguous_heading`). A missing provision is never
  fabricated.
- `keyword_matches`: the excluded units that best match the question's tokens (the S5 tokenizer;
  a static IDF over all units, which never influences eligible ranking).

**Kinds of exclusion**, kept apart so the answer stage cannot confuse them:

| kind | reasons | what may be said |
|---|---|---|
| `legal_end` | withdrawn, replaced_by, partially_withdrawn_uncertain | the source ended on the date given, on the basis given |
| `not_yet` | not_yet_in_force, provision_not_yet, provision_date_unlocated | not in force until the date given |
| `text_unavailable` | text_newer_than_date, content_incomplete, excluded_pdf_shell | we do not hold the text as of the date. Nothing follows about whether a rule was in force |
| `start_unknown` | start_date_unknown, provision_start_unknown | the start date is unknown, so the text is never presented as in force |

Every record says `supports_applicable_rule: false`. A `legal_end` record may support a
relationship or withdrawal claim the source establishes; it never supports a claim about the
rule in force on a date on which the unit is not eligible.
"""
import collections
import math

from src.index import build_search_entries as bse
from src.retrieve import eligibility as el
from src.retrieve.bm25 import STOPWORDS, tokenize
from src.retrieve.contracts import CLOSURE_BASES_ALLOWED, ExclusionReason as R, UnitKind

KIND = {
    R.WITHDRAWN: "legal_end", R.REPLACED_BY: "legal_end",
    R.PARTIALLY_WITHDRAWN_UNCERTAIN: "legal_end",
    R.NOT_YET_IN_FORCE: "not_yet", R.PROVISION_NOT_YET: "not_yet",
    R.PROVISION_DATE_UNLOCATED: "not_yet",
    R.TEXT_NEWER_THAN_DATE: "text_unavailable", R.CONTENT_INCOMPLETE: "text_unavailable",
    R.EXCLUDED_PDF_SHELL: "text_unavailable",
    R.START_DATE_UNKNOWN: "start_unknown", R.PROVISION_START_UNKNOWN: "start_unknown",
}
STATEMENT = {
    "legal_end": "this source had ended on this date; it may support a statement about its "
                 "withdrawal or replacement, never about the rule in force on this date",
    "not_yet": "not in force yet on this date",
    "text_unavailable": "the text held is not the text of this date (or no text is held); this "
                        "says nothing about whether a rule was in force",
    "start_unknown": "its start date is unknown, so it is never presented as in force",
}
CLOSING_RELATIONS = {"replaces"}
OTHER_RELATIONS = {"consolidates", "amends", "partially_withdraws"}


def label_of(clause_ref):
    """The leading number or letter label of a heading: '6. RE-LSP ...' -> '6',
    'B.2 Types ...' -> 'b.2', '(ix) loss asset' -> 'ix'. None when there is none."""
    import re
    if not clause_ref:
        return None
    m = re.match(r"^\s*(?:para(?:graph)?\s+|clause\s+|section\s+)?\(?([0-9]+[A-Z]?(?:\.[0-9A-Z]+)*"
                 r"(?:\([a-z0-9]{1,5}\))*|[A-Z](?:\.[0-9]+)*|[ivxlc]{1,6})[.)]?(?:\s|$)",
                 clause_ref, re.I)
    return m[1].lower() if m else None


def para_matches(label, para):
    """A requested paragraph `para` covers a label equal to it or one of its sub-paragraphs."""
    if not label:
        return False
    p = para.lower().strip()
    return label == p or label.startswith(p + ".") or label.startswith(p + "(")


CONTAINER_KINDS = frozenset({"annex", "appendix", "chapter", "schedule"})
"""Provision kinds that name a part of a document holding other provisions. Their labels ("III",
"A", "4") are not paragraph numbers, and a paragraph label is never matched for them."""

_CONTAINER = __import__("re").compile(
    r"^\s*(annex(?:ure)?|appendix|chapter|schedule)\b[\s\-\u2013\u2014:.]*(?:no\.?\s*)?"
    r"([ivxlcdm]+|\d+|[a-z])\b", __import__("re").I)


def container_of(clause_ref):
    """('annex', 'iii') for a heading that begins 'Annex III ...', else None. Direct only: the
    heading itself must name the kind and the label; nothing is inferred from position."""
    m = _CONTAINER.match(clause_ref or "")
    if not m:
        return None
    k = m[1].lower()
    return ("annex" if k.startswith("annex") else k, m[2].lower())


def requested_provisions(parsed, plan):
    """[(NamedParagraph, kinds)]: each provision the plan names, with the kind(s) the question used
    for it, read from `parsed.provisions` (a `NamedParagraph` carries only the label). A label
    written as two kinds keeps both. Without a recorded kind it is treated as a paragraph."""
    out = []
    for p in plan.named_paragraphs:
        kinds = sorted({pr.kind.value for pr in parsed.provisions
                        if pr.document_id == p.document_id and pr.label.lower() == p.para.lower()})
        out.append((p, tuple(kinds) or ("paragraph",)))
    return out


def provision_match(clause_ref, provision_labels, para, kinds):
    """How a unit or entry matches a requested provision, or None:
    `heading_label` (its heading's leading label, or a sub-paragraph of it), `provision_unit`
    (an S2 provision span), or `container_heading` (its heading names the requested annex,
    chapter, appendix or schedule). A container match covers the heading unit only: where the
    rest of that annex or chapter sits is not recorded in the units."""
    if any(k not in CONTAINER_KINDS for k in kinds):
        if para_matches(label_of(clause_ref), para):
            return "heading_label"
        if any(para_matches(x.lower(), para) for x in provision_labels):
            return "provision_unit"
    cont = [k for k in kinds if k in CONTAINER_KINDS]
    if cont:
        c = container_of(clause_ref)
        if c and c[0] in cont and c[1] == para.lower().strip():
            return "container_heading"
    return None


LOCATION_UNRESOLVED = (
    "no heading of this document names this annex, chapter, appendix or schedule, and the units "
    "record no parent section, so its location is unresolved. That is not a finding that it does "
    "not exist, nor that it is out of force: the document's eligible evidence is still retrieved "
    "by ordinary ranking (its forced minimum and named_overflow)")


class ExcludedLookup:
    def __init__(self, units, facts, sources):
        self.units = units
        self.by_id = {u.unit_id: u for u in units}
        self.facts = facts
        self.sources = sources
        self.by_doc = collections.defaultdict(list)
        for u in units:
            self.by_doc[u.document_id].append(u)
        self._postings = None
        self._idf = None

    @classmethod
    def load(cls, root=el.ROOT, sources=None, units=None, build_index=True):
        """`units`: the parsed `units.jsonl` rows in file order, if already loaded."""
        sources = sources or el.Sources(root)
        units = list(units) if units is not None else bse.load_units(root)
        facts = {}
        for _, parent, spans in bse.groups(units, sources, root):
            for u, f in ([parent] if parent else []) + list(spans):
                facts[u.unit_id] = f
        missing = [u.unit_id for u in units if u.unit_id not in facts]
        if missing:
            raise el.EligibilityError(f"{len(missing)} units have no facts, e.g. {missing[0]}")
        out = cls(units, facts, sources)
        if build_index:
            out._index()
        return out

    # -- keyword index over every unit (static; separate from eligible ranking) ---------------
    def _index(self):
        if self._postings is None:
            post = collections.defaultdict(set)
            seen = {}
            for u in self.units:
                toks = seen.get(u.text)
                if toks is None:
                    toks = seen[u.text] = set(tokenize(u.text))
                for t in toks:
                    post[t].add(u.unit_id)
            n = len(self.units)
            self._idf = {t: math.log((n + 1) / (len(s) + 0.5)) for t, s in post.items()}
            self._postings = post
        return self._postings

    def _keyword(self, qtokens, as_of, config, limit, docs=None):
        post = self._index()
        toks = [t for t in qtokens if t not in STOPWORDS and t in post]
        hits = collections.defaultdict(list)
        for t in toks:
            for uid in post[t]:
                hits[uid].append(t)
        rows = []
        for uid, matched in hits.items():
            u = self.by_id[uid]
            if docs is not None and u.document_id not in docs:
                continue
            if u.window(config).covers(as_of):
                continue                                  # eligible: not this lookup's business
            rows.append((-sum(self._idf[t] for t in matched), uid, matched))
        rows.sort()
        return [(uid, -s, m) for s, uid, m in rows[:limit]]

    # -- records ---------------------------------------------------------------------------------
    def unit_record(self, unit_id, as_of, config, score=None, matched=(), with_text=True):
        u = self.by_id[unit_id]
        dec = el.decide(self.facts[unit_id], as_of, config)
        if dec.eligible:
            raise el.EligibilityError(f"{unit_id} is eligible on {as_of}; it is not excluded")
        kind = KIND[dec.reason]
        rec = {"unit_id": u.unit_id, "unit_kind": u.unit_kind.value, "document_id": u.document_id,
               "chunk_id": u.chunk_id, "provision": u.provision,
               "span": list(u.span) if u.span else None, "clause_ref": u.clause_ref,
               "corpus": u.corpus.value, "kind": kind, "statement": STATEMENT[kind],
               "decision": dec.to_dict(), "supports_applicable_rule": False,
               "may_support": (["withdrawal_or_replacement_claim"] if kind == "legal_end" else []),
               "score": score, "matched_tokens": list(matched)}
        rec["date_provenance"] = {
            "effective_from": u.effective_from.isoformat() if u.effective_from else None,
            "effective_from_status": u.effective_from_status.value,
            "effective_from_source": u.effective_from_source.value}
        if u.unit_kind is UnitKind.PROVISION_SPAN:
            # The provision alone is excluded. Its chunk is judged on its own: when eligible, its
            # text less this span is retrievable as the cut entry, and is NOT made ineligible here.
            parent = self.by_id.get(u.chunk_id)
            rec["parent"] = {
                "unit_id": u.chunk_id,
                "eligible": bool(parent and parent.window(config).covers(as_of)),
                "note": "only this provision is excluded; the rest of the chunk stands on its own "
                        "dates and, when eligible, is retrieved with this span cut out"}
        if with_text:
            rec["text"] = u.text
        return rec

    def document_evidence(self, doc_id, config):
        s = self.sources
        doc = s.documents.get(doc_id) or s.live_documents.get(doc_id)
        if doc is None:
            return None
        w = s.withdrawals.get(doc_id)
        withdrawal = [] if w is None else [
            {k: e.get(k) for k in ("withdrawn_on", "date_basis", "instrument_ref", "list", "list_row",
                                   "circular_id", "circular_ref", "source_url", "quote")}
            for e in sorted(w["events"], key=lambda e: e["withdrawn_on"])]
        repl, other = [], []
        for i, r in enumerate(s.relationships):
            if doc_id not in (r.get("superseded_id"), r.get("superseding_id")):
                continue
            row = {"relationship_index": i, "relation_type": r.get("relation_type"),
                   "role": "superseded" if r.get("superseded_id") == doc_id else "superseding",
                   "superseded_id": r.get("superseded_id"), "superseded_ref": r.get("superseded_ref"),
                   "superseding_id": r.get("superseding_id"), "superseding_ref": r.get("superseding_ref"),
                   "scope": r.get("scope"), "attribution": r.get("attribution"),
                   "closes_superseded": r.get("closes_superseded"),
                   "closing_date": r.get("closing_date"), "date_basis": r.get("date_basis"),
                   "effective_from_status": r.get("effective_from_status"),
                   "primary_source": r.get("primary_source"), "all_sources": r.get("all_sources"),
                   "source_disagreement": r.get("source_disagreement"),
                   "evidence": r.get("evidence")}
            if r.get("relation_type") in CLOSING_RELATIONS:
                c, why = el.closure_from_relationship(r)
                row["may_close_a_document"] = c is not None
                row["why_not_closing"] = why
                row["closure_admitted_by_config"] = bool(
                    c is not None and c.basis in CLOSURE_BASES_ALLOWED[config])
                repl.append(row)
            else:
                other.append(row)
        return {"document_id": doc_id, "title": doc.get("title"), "rbi_ref": doc.get("rbi_ref"),
                "dept_ref": doc.get("dept_ref"), "issue_date": doc.get("issue_date"),
                "url": doc.get("url"), "corpus": "live" if doc_id in s.live_documents else "withdrawn",
                "withdrawal_evidence": withdrawal, "replacement_evidence": repl,
                "consolidation_or_amendment_evidence": other}

    def document_candidates(self, qtokens, config, limit=5):
        """Documents whose titles share the question's words, for a question that names no
        resolvable document (an undated relationship question). Candidates only: none is chosen,
        and each carries its own withdrawal and relationship evidence."""
        if not hasattr(self, "_titles"):
            docs = {**self.sources.documents, **self.sources.live_documents}
            self._titles = {d: set(tokenize(m.get("title") or "")) for d, m in docs.items()}
            df = collections.Counter(t for ts in self._titles.values() for t in ts)
            n = len(self._titles)
            self._title_idf = {t: math.log((n + 1) / (c + 0.5)) for t, c in df.items()}
        toks = [t for t in qtokens if t not in STOPWORDS]
        rows = []
        for d, ts in self._titles.items():
            m = [t for t in toks if t in ts]
            if m:
                rows.append((-sum(self._title_idf[t] for t in m), d, m))
        rows.sort()
        return {"chosen": None, "note": "keyword candidates by title; the question names no "
                                        "resolvable document, so none is chosen",
                "candidates": [{"document_id": d, "score": -sc, "matched_tokens": m,
                                "evidence": self.document_evidence(d, config)}
                               for sc, d, m in rows[:limit]]}

    def lookup(self, as_of, config, qtokens, named_documents=(), named_paragraphs=(),
               limit=10, per_document=5):
        named = []
        for d in named_documents:
            us = self.by_doc.get(d, [])
            counts = collections.Counter()
            eligible = 0
            for u in us:
                if u.window(config).covers(as_of):
                    eligible += 1
                else:
                    counts[el.decide(self.facts[u.unit_id], as_of, config).reason.value] += 1
            top = self._keyword(qtokens, as_of, config, per_document, docs={d})
            named.append({"document": self.document_evidence(d, config), "units": len(us),
                          "eligible_units": eligible, "excluded_by_reason": dict(sorted(counts.items())),
                          "matching_excluded_units": [self.unit_record(uid, as_of, config, s, m)
                                                      for uid, s, m in top]})
        paras = []
        for item in named_paragraphs:
            p, kinds = item if isinstance(item, tuple) else (item, ("paragraph",))
            container_only = all(k in CONTAINER_KINDS for k in kinds)
            matched = [(u, provision_match(u.clause_ref, [u.provision] if u.provision else [],
                                           p.para, kinds))
                       for u in self.by_doc.get(p.document_id, [])]
            matched = [(u, how) for u, how in matched if how]
            base = {"document_id": p.document_id, "para": p.para, "kinds": list(kinds)}
            if len(kinds) > 1:
                base["kind_ambiguous"] = True
            if not matched:
                if container_only:
                    paras.append({**base, "status": "location_unresolved",
                                  "detail": LOCATION_UNRESOLVED})
                else:
                    paras.append({**base, "status": "no_heading_match",
                                  "detail": "no unit heading or provision unit carries this label; "
                                            "the text may still hold it under no heading of its own. "
                                            "Not a finding that it does not exist"})
                continue
            hits = [u for u, _ in matched]
            headings = sorted({u.clause_ref for u, how in matched if how == "container_heading"})
            if len(headings) > 1:
                base["ambiguous_heading"] = headings
            if any(how == "container_heading" for _, how in matched):
                base["extent"] = "heading_unit_only"
            excl = [u for u in hits if not u.window(config).covers(as_of)]
            paras.append({**base, "matched_by": sorted({how for _, how in matched}),
                          "status": "excluded" if len(excl) == len(hits) else
                          ("partly_excluded" if excl else "eligible"),
                          "excluded_units": [self.unit_record(u.unit_id, as_of, config, with_text=False)
                                             for u in excl]})
        kw = [self.unit_record(uid, as_of, config, s, m)
              for uid, s, m in self._keyword(qtokens, as_of, config, limit)]
        return {"as_of": as_of.isoformat(), "config": config.value, "named_documents": named,
                "named_paragraphs": paras, "keyword_matches": kw}
