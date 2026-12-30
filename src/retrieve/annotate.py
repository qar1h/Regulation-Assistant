"""S6: read-only graph and source-quality annotation of S5 or S7 results.

Stage S6 of `data/notes/phase5_architecture_plan.md` (built after S7, D-S6a). Contract
`ANNOTATE_VERSION`. Settings: `config.yaml` `retrieve.annotate` (`settings.load_annotate()`).
Checker: `annotate_check.check`.

    graph = GraphIndex.load()                       # relationships, graph, withdrawals, side files
    registry = Registry.load(cfg)                   # source_quality.jsonl, or disabled
    ann = annotate(s5_or_s7_result, graph, registry, cfg)
    annotate_check.check(ann, s5_or_s7_result, graph, registry) == []

**What it is.** A separate JSON layer beside a retrieval result. It reads the result and never
writes to it: the input's digest is recorded and checked. It never changes S5 candidates, S7
scores or positions, eligibility, evidence roles, `supporting_groups`, `SearchEntry` text, piece
boundaries, the graph or the relationship files. It never retrieves, never expands overflow and
never decides legal applicability. There is no second eligibility or pruning engine: closures are
read from the S1 windows the result already carries (`window_end`, `decision`), and the
relationship records are classified with `eligibility.closure_from_relationship`, the function S1
uses.

**One implementation for S5 and S7.** `annotate` detects the input (`handoff_version` or
`rerank_version`), lists its evidence items with their lists and copied fields, and passes every
card through the same `_group` function. Phase 6 can annotate configurations with and without the
cross-encoder identically.

## Relationships (`relationships`, keyed by `relationship_id`)

The authoritative records are `data/graph/relationships.jsonl`, checked edge for edge against the
validated graph `data/graph/supersession.json`. A record has no stored id, so
`relationship_id` is `rel:` + the first 16 hex digits of the SHA-256 of its natural key
(superseding id, superseded id, superseded reference key, type, provision), unique by test;
`relationship_index` is its line. Direction is the file's: the **superseding** document acted on
the **superseded** one. Each record carries type, scope, provision, attribution
(`direct`, or `reprinted`: a Master Circular quoting an older replacement, `statement_kind:
quotation`), sources and evidence items verbatim, official-list agreement and disagreement, and:

- `superseded`: the identity, endpoint-aware (CLAUDE.md §5, C6). `reference_only` when no id
  resolves (71); `document_id_outside_corpus` when the id is named but its text is not held;
  `link_matches_document` when the source's own link names the corpus page (endpoint and id);
  `link_endpoint_differs` when the link names another endpoint with the same number (10 rows,
  `BS_CircularIndexDisplay.aspx`): unverified, never treated as the corpus document;
  `joined_by_official_list` or `joined_by_review` when no link exists. Only
  `link_matches_document`, `joined_by_official_list` and `joined_by_review` count as resolved.
- `dates`: the relationship's own date as recorded (`effective_from`), its `date_basis`, status
  and `closing_date` (stated only), kept apart from any evidence's applicable date. The kind:
  `source_stated`, `assumed_issue_date` (our assumption, labelled), `publication_date_unknown`
  (the date is the earliest possible; sensitivity only), `inherited_from_older_instrument` (the
  date belongs to the older instrument, not to this relationship) or `unknown`.
- `closure`: `closure_capable` and `why_not_closing` from `closure_from_relationship`;
  `closure_on` and `closure_basis`; `admitted_by_configurations`; whether the result's
  configuration admits it; `label` (`headline`, `labelled_assumed_dates`, `sensitivity_only`).
  Consolidation, amendment, partial withdrawal, quotation and unspecified scope never close.

## Temporal position, per segment

`relative_to_segment` for each relationship of an annotated document: `on_or_before_segment`,
`within_segment`, `after_segment` or `timing_unknown` (no date, or a date that is not the
relationship's own). `presentation` then says what may be said on that segment:
`occurred_by_segment_source_stated`, `occurred_by_segment_if_assumed_date_holds`,
`timing_unverified_publication_date_unknown`, `occurs_during_segment`,
`later_known_retrospective_only` (after the requested dates: retrospective context, never
something that had happened) or `timing_unknown_not_assumed_to_have_occurred`. A missing date
never means the relationship had taken effect. An undated request gives `no_requested_date`.

## Per document (`documents`)

Withdrawal events (`documents_withdrawal`), every relationship with the document's `role`
(`replaces_earlier`, `replaced_by_later`, `amends_other`, `amended_by`, `consolidates_other`,
`consolidated_into`, `partially_withdraws_other`, `partially_withdrawn_by`, and the quotation
forms `quotes_replacement_of_earlier`, `quoted_as_replaced`), counts, closure-capable and
unresolved relationships, the external references and unresolved candidates naming it (kept out
of the graph, `in_graph: false`), and bounded replacement chains (`closes_superseded` edges only,
`chain_depth`) with `multi_step_path: true` past one step: a path is never a direct replacement.
A document with no relationship is `no_known_relationship`, with the statement that the graph is
incomplete: never "verified independent".

## Per item (`segments[].items`)

For each listed item (S5: the pool; S7: ordinary, extended, mandatory, document-text, context,
named-document remaining and requested overflow), its list, identity and copied S5/S7 fields
(`supports_applicable_rule`, `evidence_role`, positions; never changed), and per member: the
validity and every unit's `window_end` copied from the card, the closure already applied by
eligibility matched to its relationship (`eligibility_closure`), and `source_quality_warnings`.
Warnings belong to a member, matched by document and unit; a group summary lists the members
that carry one, so identical text from another document is never contaminated.

## Relationship and excluded evidence

`relationship_evidence` (S5 top level) rows are matched to their records and classified:
`states_replacement`, `states_replacement_scope_unspecified`, `quotes_an_earlier_replacement`,
`documents_amendment`, `documents_consolidation`, `documents_partial_withdrawal`, and the
withdrawal events as `documents_withdrawal`. Excluded units keep their decision and statement and
are labelled `explains_unavailable_content` (text unavailable, start unknown, not yet) or
`documents_legal_end`. None supports an applicable-rule claim. Official-relationship requests
(`wants_official_link`) say only what our records hold; absence is never proof (F8).

## Coexisting editions

S5's `coexisting_editions` groups (an inferred series by title, never excluding) get the
relationships between their documents, whether any is closure-capable and admitted, and the
limitation: the graph does not establish which edition replaced which, and the absence of a
relationship does not prove that none occurred.
"""
import copy
import dataclasses
import hashlib
import json
import pathlib
import time
from dataclasses import dataclass
from datetime import date

from src.graph.refs import page_identity
from src.retrieve import eligibility as el
from src.retrieve.contracts import CLOSURE_BASES_ALLOWED, LABELLED_CONFIGS, DateBasis, EligibilityConfig

ANNOTATE_VERSION = "s6-annotate-1"
ROOT = el.ROOT
GRAPH_FILES = ("data/graph/relationships.jsonl", "data/graph/supersession.json",
               "data/graph/reviewed_relationships.jsonl", "data/graph/external_references.jsonl",
               "data/graph/unresolved_candidates.jsonl", "data/parsed/withdrawals.jsonl",
               "data/parsed/documents.jsonl", "data/parsed/live_documents.jsonl")
RESOLVED_IDENTITIES = ("link_matches_document", "joined_by_official_list", "joined_by_review")
S7_LISTS = ("ordinary_evidence", "extended_evidence", "mandatory_evidence", "document_text_evidence",
            "context_evidence")
ROLE = {("replaces", "superseding", "direct"): "replaces_earlier",
        ("replaces", "superseded", "direct"): "replaced_by_later",
        ("replaces", "superseding", "reprinted"): "quotes_replacement_of_earlier",
        ("replaces", "superseded", "reprinted"): "quoted_as_replaced",
        ("amends", "superseding"): "amends_other", ("amends", "superseded"): "amended_by",
        ("consolidates", "superseding"): "consolidates_other",
        ("consolidates", "superseded"): "consolidated_into",
        ("partially_withdraws", "superseding"): "partially_withdraws_other",
        ("partially_withdraws", "superseded"): "partially_withdrawn_by"}
DATE_KIND = {DateBasis.STATED: "source_stated", DateBasis.MULTIPLE_STATED: "source_stated",
             DateBasis.ASSUMED_FROM_ISSUE_DATE: "assumed_issue_date",
             DateBasis.PUBLICATION_DATE_UNAVAILABLE: "publication_date_unknown",
             DateBasis.INHERITED_FROM_OLDER_INSTRUMENT: "inherited_from_older_instrument",
             DateBasis.UNKNOWN: "unknown"}
NO_RELATIONSHIP = ("no relationship is recorded for this document. The graph is incomplete: this "
                   "is not evidence that no replacement, amendment or consolidation occurred, and "
                   "the document is not thereby an independent or current rule")
EDITION_LIMIT = ("these documents share a normalised title and are eligible together. Unless a "
                 "closure-capable relationship admitted by this configuration links them, the "
                 "graph does not establish which edition replaced which, nor which provision "
                 "superseded another; the absence of a relationship does not prove that none "
                 "occurred")


class AnnotateError(RuntimeError):
    """The input or the graph data cannot be annotated soundly."""


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                                     allow_nan=False).encode("utf-8")).hexdigest()


def _sha_file(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


@dataclass(frozen=True)
class AnnotateConfig:
    """`retrieve.annotate`, validated by `settings.py`. No defaults."""
    registry: str
    registry_enabled: bool
    chain_depth: int
    source: str

    def to_dict(self):
        return dataclasses.asdict(self)

    @property
    def fingerprint(self):
        return digest({"version": ANNOTATE_VERSION,
                       **{k: v for k, v in self.to_dict().items() if k != "source"}})


# ---------------------------------------------------------------------------------------------
# Graph data
# ---------------------------------------------------------------------------------------------

def relationship_id(rel):
    key = {k: rel.get(k) for k in ("superseding_id", "superseded_id", "superseded_key",
                                   "relation_type", "provision")}
    return "rel:" + digest(key)[:16]


def _rows(p):
    return [json.loads(x) for x in pathlib.Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


class GraphIndex:
    """A read-only view of the relationship records, the validated graph, withdrawals, documents
    and the graph side files. Nothing is written."""

    def __init__(self, relationships, graph_json, documents, live_documents, withdrawals,
                 reviewed=(), external=(), unresolved=(), files=None):
        from src.graph.build_graph import load_graph
        from src.graph.validate import ends
        self.relationships = list(relationships)
        self.documents = dict(documents)
        self.live_documents = dict(live_documents)
        self.withdrawals = dict(withdrawals)
        self.reviewed, self.external, self.unresolved = list(reviewed), list(external), list(unresolved)
        self.files = dict(files or {})
        self.ids = [relationship_id(r) for r in self.relationships]
        if len(set(self.ids)) != len(self.ids):
            raise AnnotateError("two relationship records share a natural key")
        self.by_id = {i: n for n, i in enumerate(self.ids)}
        self.graph = load_graph(graph_json) if graph_json is not None else None
        self.edge_present = {}
        if self.graph is not None:
            edges = {(a, b, k) for a, b, k in self.graph.edges(keys=True)}
            for rid, r in zip(self.ids, self.relationships):
                a, b = ends(r)
                self.edge_present[rid] = (a, b, r["relation_type"]) in edges
            if self.graph.number_of_edges() != sum(self.edge_present.values()):
                raise AnnotateError("the graph and the relationship records disagree")
        self.by_doc = {}
        for rid, r in zip(self.ids, self.relationships):
            self.by_doc.setdefault(r["superseding_id"], []).append((rid, "superseding"))
            ident = self.superseded_identity(r)
            if ident["document_id"] is not None and ident["identity"] in RESOLVED_IDENTITIES:
                self.by_doc.setdefault(ident["document_id"], []).append((rid, "superseded"))
        self._records = {}

    @classmethod
    def load(cls, root=ROOT):
        root = pathlib.Path(root)
        g = root / "data" / "graph"
        p = root / "data" / "parsed"
        files = {f: _sha_file(root / f) for f in GRAPH_FILES}
        return cls(_rows(g / "relationships.jsonl"),
                   json.loads((g / "supersession.json").read_text(encoding="utf-8")),
                   {d["id"]: d for d in _rows(p / "documents.jsonl")},
                   {d["id"]: d for d in _rows(p / "live_documents.jsonl")},
                   {w["document_id"]: w for w in _rows(p / "withdrawals.jsonl")},
                   _rows(g / "reviewed_relationships.jsonl"), _rows(g / "external_references.jsonl"),
                   _rows(g / "unresolved_candidates.jsonl"), files)

    @property
    def fingerprint(self):
        return digest(self.files)

    def document(self, d):
        return self.documents.get(d) or self.live_documents.get(d)

    def superseded_identity(self, rel):
        sid = rel.get("superseded_id")
        base = {"document_id": sid, "reference": rel.get("superseded_ref"),
                "reference_key": rel.get("superseded_key"), "title": rel.get("superseded_title"),
                "id_source": rel.get("superseded_id_source")}
        if sid is None:
            return {**base, "identity": "reference_only", "resolved": False, "in_corpus": False,
                    "note": "named by reference only; no document id resolves and its text is not held"}
        doc = self.document(sid)
        links = sorted({page_identity(e["target_url"]) for e in rel.get("evidence_items", [])
                        if e.get("target_url") and page_identity(e["target_url"])})
        if doc is None:
            return {**base, "identity": "document_id_outside_corpus", "resolved": False,
                    "in_corpus": False, "links": [list(x) for x in links],
                    "note": "named by id; the document is not in the corpus and its text is not held"}
        mine = page_identity(doc.get("url"))
        if links:
            if mine in links:
                return {**base, "identity": "link_matches_document", "resolved": True, "in_corpus": True,
                        "page": list(mine)}
            return {**base, "identity": "link_endpoint_differs", "resolved": False, "in_corpus": False,
                    "links": [list(x) for x in links], "page_of_same_number": list(mine) if mine else None,
                    "note": "the source links another endpoint with this number; endpoints do not "
                            "share id spaces (CLAUDE.md §5), so it is not taken for the corpus "
                            "document"}
        how = {"official_list": "joined_by_official_list", "reviewed": "joined_by_review"}.get(
            rel.get("superseded_id_source"))
        if how is None:
            return {**base, "identity": "join_basis_unknown", "resolved": False, "in_corpus": True,
                    "note": "no link and no recorded join basis"}
        return {**base, "identity": how, "resolved": True, "in_corpus": True, "page": list(mine) if mine else None}

    def record(self, rid):
        """The normalised relationship record (read from the file, never inferred)."""
        if rid in self._records:
            return self._records[rid]
        r = self.relationships[self.by_id[rid]]
        c, why = el.closure_from_relationship(r)
        basis = DateBasis(r["date_basis"])
        admitted = sorted(cf.value for cf in EligibilityConfig if c is not None and c.basis in CLOSURE_BASES_ALLOWED[cf])
        sup = self.document(r["superseding_id"])
        out = {
            "relationship_id": rid, "relationship_index": self.by_id[rid],
            "relation_type": r["relation_type"],
            "direction": "the superseding document acted on the superseded one (graph edge "
                         "superseded -> superseding)",
            "superseding": {"document_id": r["superseding_id"], "reference": r.get("superseding_ref"),
                            "issue_date": r.get("superseding_issue_date"), "in_corpus": sup is not None,
                            "title": (sup or {}).get("title"), "url": (sup or {}).get("url")},
            "superseded": self.superseded_identity(r),
            "scope": r["scope"], "provision": r.get("provision"), "attribution": r["attribution"],
            "statement_kind": "quotation" if r["attribution"] == "reprinted" else "direct_statement",
            "sources": {"primary": r.get("primary_source"), "all": list(r.get("all_sources") or []),
                        "evidence_items": copy.deepcopy(r.get("evidence_items") or []),
                        "on_official_list": r.get("on_official_list"),
                        "official_list_match": r.get("official_list_match"),
                        "source_disagreement": r.get("source_disagreement") or None,
                        "basis": "RBI's own text, as extracted or read by hand (prose_reviewed); "
                                 "never an inference"},
            "dates": {"relationship_date": r.get("effective_from"), "date_basis": basis.value,
                      "date_kind": DATE_KIND[basis],
                      "effective_from_status": r.get("effective_from_status"),
                      "effective_date_established": r.get("effective_date_established"),
                      "closing_date": r.get("closing_date") if basis is DateBasis.STATED else None,
                      "stated_dates": copy.deepcopy(r.get("stated_dates") or []),
                      "provision_effective_from": r.get("provision_effective_from"),
                      "superseded_issued_later": r.get("superseded_issued_later")},
            "closure": {"closure_capable": c is not None, "why_not_closing": why,
                        "closure_on": c.on.isoformat() if c else None,
                        "closure_basis": c.basis.value if c else None,
                        "admitted_by_configurations": admitted,
                        "label": (None if c is None else "headline" if c.basis is DateBasis.STATED else
                                  "labelled_assumed_dates" if c.basis is DateBasis.ASSUMED_FROM_ISSUE_DATE
                                  else "sensitivity_only")},
            "in_graph": self.edge_present.get(rid),
        }
        self._records[rid] = out
        return out

    def role(self, rid, doc_id):
        r = self.relationships[self.by_id[rid]]
        side = "superseding" if r["superseding_id"] == doc_id else "superseded"
        return ROLE.get((r["relation_type"], side, r["attribution"])) or ROLE[(r["relation_type"], side)]

    def chain(self, doc_id, depth, forward=True):
        """Bounded, deterministic replacement path over closure-capable relationships whose
        superseded identity is resolved. One step is a recorded replacement; more steps are
        context, never a direct replacement."""
        steps, cur, seen = [], doc_id, {doc_id}
        for _ in range(depth):
            nxt = []
            for rid, side in self.by_doc.get(cur, []):
                rec = self.record(rid)
                if not rec["closure"]["closure_capable"]:
                    continue
                if forward and side == "superseded":
                    nxt.append((rec["superseding"]["document_id"], rid))
                if not forward and side == "superseding" and rec["superseded"]["resolved"]:
                    nxt.append((rec["superseded"]["document_id"], rid))
            nxt = sorted(set(nxt))
            if len(nxt) != 1 or nxt[0][0] in seen:
                if len(nxt) > 1:
                    steps.append({"fork": [{"document_id": d, "relationship_id": r} for d, r in nxt]})
                break
            cur = nxt[0][0]
            seen.add(cur)
            steps.append({"document_id": cur, "relationship_id": nxt[0][1]})
        return {"direction": "later" if forward else "earlier", "steps": steps,
                "multi_step_path": sum("document_id" in s for s in steps) > 1,
                "note": "follows closure-capable relationships only, up to the configured depth. "
                        "A path of several steps is context: it is not a direct legal replacement "
                        "and not a provision-level supersession"}


class Registry:
    """The source-quality registry, or a disabled one (no warnings, recorded as such)."""

    def __init__(self, entries, enabled, fingerprint, path):
        self.entries, self.enabled, self.fingerprint, self.path = list(entries), enabled, fingerprint, path
        ids = [e["registry_id"] for e in self.entries]
        if len(set(ids)) != len(ids):
            raise AnnotateError("duplicate registry ids")

    @classmethod
    def load(cls, cfg, root=ROOT):
        p = pathlib.Path(root) / cfg.registry
        if not cfg.registry_enabled:
            return cls([], False, None, cfg.registry)
        return cls(_rows(p), True, _sha_file(p), cfg.registry)

    def describe(self):
        return {"enabled": self.enabled, "path": self.path, "fingerprint": self.fingerprint,
                "entries": len(self.entries),
                "versions": sorted({e.get("registry_version") for e in self.entries}),
                "role": "system knowledge about defects in the sources; switchable and reported "
                        "separately (plan D10); never read from the evaluation data"}

    def warnings_for(self, document_id, unit_ids):
        """The warnings that belong to this member: its own document and an overlapping unit."""
        out = []
        units = set(unit_ids)
        for e in self.entries if self.enabled else ():
            if e["document_id"] != document_id:
                continue
            scope = set(e["scope"]["unit_ids"])
            hit = sorted(u for u in units if u in scope or u.partition("#")[0] in scope)
            if not hit:
                continue
            out.append({"registry_id": e["registry_id"], "issue_type": e["issue_type"],
                        "status": e["status"], "matched_units": hit,
                        "scope": {"kind": e["scope"]["kind"], "unit_ids": list(e["scope"]["unit_ids"]),
                                  "provision": e["scope"].get("provision"),
                                  "span": e["scope"].get("span")},
                        "applies_to": "this source identity only",
                        "interpretation": copy.deepcopy(e["downstream_interpretation"]),
                        "affects": copy.deepcopy(e["affects"])})
        return out


# ---------------------------------------------------------------------------------------------
# Annotation
# ---------------------------------------------------------------------------------------------

def temporal(rec, first, last):
    """Where a relationship's own date falls against a segment, and what may be said there."""
    if first is None:
        return {"relative_to_segment": "no_requested_date", "presentation": "no_requested_date"}
    d, kind = rec["dates"]["relationship_date"], rec["dates"]["date_kind"]
    if d is None or kind in ("inherited_from_older_instrument", "unknown"):
        return {"relative_to_segment": "timing_unknown",
                "presentation": "timing_unknown_not_assumed_to_have_occurred"}
    d = date.fromisoformat(d)
    if d > last:
        return {"relative_to_segment": "after_segment", "presentation": "later_known_retrospective_only"}
    if d > first:
        return {"relative_to_segment": "within_segment", "presentation": "occurs_during_segment"}
    return {"relative_to_segment": "on_or_before_segment", "presentation": {
        "source_stated": "occurred_by_segment_source_stated",
        "assumed_issue_date": "occurred_by_segment_if_assumed_date_holds",
        "publication_date_unknown": "timing_unverified_publication_date_unknown"}[kind]}


def _evidence_kind(rec):
    t, a, s = rec["relation_type"], rec["attribution"], rec["scope"]
    if t == "replaces":
        if a == "reprinted":
            return "quotes_an_earlier_replacement"
        return "states_replacement" if s == "whole" else "states_replacement_scope_unspecified"
    return {"amends": "documents_amendment", "consolidates": "documents_consolidation",
            "partially_withdraws": "documents_partial_withdrawal"}[t]


class _Ctx:
    def __init__(self, graph, registry, cfg, config):
        self.graph, self.registry, self.cfg, self.config = graph, registry, cfg, config
        self.rels, self.docs = {}, {}

    def rel(self, rid):
        rec = self.graph.record(rid)
        out = copy.deepcopy(rec)
        out["closure"]["admitted_by_this_configuration"] = self.config.value in rec["closure"]["admitted_by_configurations"]
        self.rels[rid] = out
        return out

    def doc(self, d):
        if str(d) in self.docs:
            return
        g = self.graph
        meta = g.document(d) or {}
        rels = sorted(g.by_doc.get(d, []))
        for rid, _ in rels:
            self.rel(rid)
        w = g.withdrawals.get(d)
        roles = [{"relationship_id": rid, "role": g.role(rid, d)} for rid, _ in rels]
        cc = [x["relationship_id"] for x in roles if self.rels[x["relationship_id"]]["closure"]["closure_capable"]]
        chains = [g.chain(d, self.cfg.chain_depth, True), g.chain(d, self.cfg.chain_depth, False)]
        for ch in chains:
            for st in ch["steps"]:
                for x in st.get("fork", [st]):
                    self.rel(x["relationship_id"])
        unresolved = [rid for rid, side in rels if side == "superseding"
                      and not self.rels[rid]["superseded"]["resolved"]]
        self.docs[str(d)] = {
            "document_id": d, "in_corpus": bool(meta), "title": meta.get("title"),
            "url": meta.get("url"), "issue_date": meta.get("issue_date"),
            "corpus": "live" if d in g.live_documents else ("withdrawn" if d in g.documents else None),
            "status": meta.get("status"),
            "withdrawal": None if w is None else {
                "evidence_kind": "documents_withdrawal", "withdrawn_on": w.get("withdrawn_on"),
                "fully_withdrawn_on": w.get("fully_withdrawn_on"),
                "events": [{k: e.get(k) for k in ("withdrawn_on", "date_basis", "circular_ref",
                                                  "instrument_ref", "list", "list_row")}
                           for e in sorted(w["events"], key=lambda e: (e["withdrawn_on"], e.get("list_row") or 0))],
                "note": "a withdrawal date is an upper limit for the document, never a rule's end date (F12)"},
            "relationship_status": "documented_relationships" if roles else "no_known_relationship",
            "relationships": roles,
            "counts": {k: sum(x["role"] == k for x in roles) for k in sorted({x["role"] for x in roles})},
            "closure_capable_relationships": cc,
            "unresolved_relationships": unresolved,
            "external_references": [copy.deepcopy(x) for x in g.external if x.get("source_document_id") == d],
            "unresolved_candidates": [copy.deepcopy(x) for x in g.unresolved
                                      if d in (x.get("superseding_id"), x.get("superseded_id"))],
            "chains": chains,
            **({} if roles else {"limitation": NO_RELATIONSHIP}),
        }

    def positions(self, d, first, last):
        out = []
        for rid, _ in sorted(self.graph.by_doc.get(d, [])):
            rec = self.rels[rid]
            out.append({"relationship_id": rid, "role": self.graph.role(rid, d), **temporal(rec, first, last)})
        return out


def _closure_match(ctx, doc_id, end, first=None):
    """The relationship whose closure S1 applied, read from a window end; never recomputed.
    `relative_to_segment` keeps a window that closes later from reading as already closed."""
    if not end or end.get("reason") != "replaced_by":
        return None
    rel = (None if first is None else "closes_after_segment" if date.fromisoformat(end["on"]) > first
           else "closed_on_or_before_segment")
    hits = [rid for rid, side in ctx.graph.by_doc.get(doc_id, []) if side == "superseded"
            and (ctx.rels.get(rid) or ctx.rel(rid))["closure"]["closure_on"] == end.get("on")
            and ctx.rels[rid]["superseding"]["document_id"] == end.get("by_document_id")
            and ctx.rels[rid]["closure"]["closure_basis"] == end.get("basis")]
    return {"window_end": copy.deepcopy(end), "relationship_ids": sorted(hits),
            "relative_to_segment": rel,
            "applied_by": "eligibility (S1 window), preserved as recorded"}


def _member(ctx, m, first, last):
    d = m["document_id"]
    ctx.doc(d)
    units = list(m.get("cited_units", [])) + [m.get("shown_unit_id")]
    ends = [(u.get("unit_id"), u.get("window_end")) for u in m.get("units", [])]
    closures = [x for x in (_closure_match(ctx, d, e, first) for _, e in ends) if x]
    return {"entry_id": m["entry_id"], "document_id": d, "chunk_id": m.get("chunk_id"),
            "corpus": m.get("corpus"), "validity": copy.deepcopy(m.get("validity")),
            "window_ends": [{"unit_id": u, "window_end": copy.deepcopy(e)} for u, e in ends],
            "eligibility_closure": closures,
            "relationships": ctx.positions(d, first, last),
            "source_quality_warnings": ctx.registry.warnings_for(d, [u for u in units if u])}


def _group(ctx, list_name, card, first, last, copied):
    members = [_member(ctx, m, first, last) for m in card["members"]]
    return {"list": list_name, "text_hash": card["text_hash"], **copied,
            "members": members,
            "members_with_source_quality_warnings": [m["entry_id"] for m in members if m["source_quality_warnings"]],
            "source_quality_scope": "per member: a warning on one source identity is never applied "
                                    "to other members of an identical-text group"}


def _editions(ctx, eds, first, last):
    out = []
    for ed in eds or []:
        ids = [x["document_id"] for x in ed["documents"]]
        for d in ids:
            ctx.doc(d)
        links = []
        for d in ids:
            for rid, side in ctx.graph.by_doc.get(d, []):
                rec = ctx.rels[rid]
                other = rec["superseded"]["document_id"] if side == "superseding" else rec["superseding"]["document_id"]
                if other in ids and other != d and side == "superseding" and rec["superseded"]["resolved"]:
                    links.append({"relationship_id": rid, "superseding": d, "superseded": other,
                                  "relation_type": rec["relation_type"],
                                  "closure_capable": rec["closure"]["closure_capable"],
                                  "admitted_by_this_configuration": rec["closure"]["admitted_by_this_configuration"],
                                  **temporal(rec, first, last)})
        links.sort(key=lambda x: x["relationship_id"])
        out.append({"group": ed["group"], "basis": ed.get("basis"), "documents": copy.deepcopy(ed["documents"]),
                    "never_excludes": True, "graph_links_between_editions": links,
                    "closure_between_editions": any(x["closure_capable"] and x["admitted_by_this_configuration"]
                                                    for x in links),
                    "limitation": EDITION_LIMIT})
    return out


def _unit_record(ctx, u, first, last, source):
    d = u["document_id"]
    ctx.doc(d)
    dec = u.get("decision") or {}
    kind = u.get("kind")
    ex = dec.get("exclusion") or {}
    end = {"on": ex.get("reason_date"), "reason": ex.get("reason"), "basis": ex.get("basis"),
           "by_document_id": ex.get("by_document_id")} if dec.get("reason") == "replaced_by" else None
    return {"source": source, "unit_id": u["unit_id"], "document_id": d, "kind": kind,
            "decision_reason": dec.get("reason"),
            "evidence_kind": "documents_legal_end" if kind == "legal_end" else "explains_unavailable_content",
            "supports_applicable_rule": u.get("supports_applicable_rule"),
            "may_support": copy.deepcopy(u.get("may_support")),
            "closures_withheld_by_configuration": copy.deepcopy(dec.get("closures_withheld") or []),
            "eligibility_closure": _closure_match(ctx, d, end, first),
            "relationships": ctx.positions(d, first, last),
            "source_quality_warnings": ctx.registry.warnings_for(d, [u["unit_id"]])}


def _excluded(ctx, ex, first, last):
    if not ex:
        return []
    out = [_unit_record(ctx, u, first, last, "keyword_matches") for u in ex.get("keyword_matches", [])]
    for nd in ex.get("named_documents", []):
        out += [_unit_record(ctx, u, first, last, "named_documents") for u in nd.get("matching_excluded_units", [])]
    for np_ in ex.get("named_paragraphs", []):
        out += [_unit_record(ctx, u, first, last, "named_paragraphs") for u in np_.get("excluded_units", [])]
    return out


def _relationship_evidence(ctx, rows, periods):
    out = []
    for ev in rows or []:
        if ev is None:
            continue
        d = ev["document_id"]
        ctx.doc(d)
        items = []
        for row in ev.get("replacement_evidence", []) + ev.get("consolidation_or_amendment_evidence", []):
            i = row["relationship_index"]
            rid = ctx.graph.ids[i]
            rec = ctx.rel(rid)
            same = (rec["superseding"]["document_id"], rec["relation_type"]) == \
                   (row["superseding_id"], row["relation_type"]) and \
                   ctx.graph.relationships[i].get("superseded_id") == row["superseded_id"]
            if not same:
                raise AnnotateError(f"relationship evidence row {i} does not match its record")
            ident_ok = rec["superseded"]["resolved"] or row["role"] == "superseding"
            items.append({"relationship_id": rid, "relationship_index": i, "s5_role": row["role"],
                          "role": ctx.graph.role(rid, d) if ident_ok else "identity_unverified",
                          "evidence_kind": _evidence_kind(rec),
                          "identity_verified": ident_ok,
                          "official_rbi_text": True, "inferred": False,
                          "supports_applicable_rule": False,
                          "may_support": "a statement about the relationship, as the source states it",
                          "per_endpoint": [{"endpoint_role": r, **temporal(rec, a, b)} for r, a, b in periods]})
        out.append({"document_id": d, "withdrawal_evidence_kind": "documents_withdrawal",
                    "withdrawal_events": len(ev.get("withdrawal_evidence", [])), "items": items,
                    "limitation": None if items else NO_RELATIONSHIP})
    return out


def _s5_items(s5, seg):
    key = seg.get("search_key")
    pool = (s5.get("searches", {}).get(key) or {}).get("pool", []) if key else []
    sup = set(seg.get("supporting_groups") or [])
    for i, card in enumerate(pool):
        yield "pool", card, {"pool_index": i, "origin": card["origin"], "fused_rank": card["fused_rank"],
                             "forced_reasons": copy.deepcopy(card["forced_reasons"]),
                             "supports_applicable_rule": card["text_hash"] in sup}


def _s7_items(s7, s5, seg):
    key = seg.get("search_key")
    if not key:
        return
    cards = {c["text_hash"]: c for c in s5["searches"][key]["pool"]}
    ranking = {r["text_hash"]: r for r in s7["searches"].get(key, {}).get("ranking", [])}
    for name in S7_LISTS:
        for x in seg.get(name, []):
            yield name, x["card"], {k: copy.deepcopy(x.get(k)) for k in (
                "rerank_position", "band", "budget_position", "score", "mandatory", "mandatory_reasons",
                "reference_resolution", "retention",
                "resolves_requested_reference", "supports_applicable_rule", "evidence_role",
                "document_text_support")}
    for d, hs in sorted(seg.get("named_document_remaining", {}).items()):
        for h in hs:
            yield "named_document_remaining", cards[h], {"rerank_position": ranking[h]["rerank_position"],
                                                         "named_document": int(d),
                                                         "supports_applicable_rule": False,
                                                         "evidence_role": "not_listed"}
    for rid in seg.get("requested_overflow", []):
        req = next(r for r in s7["overflow_requests"] if r["request_id"] == rid)
        for g in req["groups"]:
            yield "requested_overflow", g["card"], {"request_id": rid, "request_position": g["request_position"],
                                                    "supports_applicable_rule": g["supports_applicable_rule"],
                                                    "evidence_role": g["evidence_role"], "mandatory": False}


def annotate(result, graph, registry, cfg):
    """The S6 annotation of an S5 handoff or an S7 rerank result. Read-only."""
    t0 = time.perf_counter()
    if "rerank_version" in result:
        kind, s5 = "s7", result["retrieval"]
    elif "handoff_version" in result:
        kind, s5 = "s5", result
    else:
        raise AnnotateError("not an S5 handoff or an S7 result")
    before = digest(result)
    config = EligibilityConfig(s5["config"]["eligibility"]) if s5.get("config") else el.DEFAULT_CONFIG
    if registry.enabled != cfg.registry_enabled:
        raise AnnotateError("the registry's state is not the configured one")
    ctx = _Ctx(graph, registry, cfg, config)
    s5segs = {(ep["role"], i): s for ep in s5.get("endpoints", []) if not ep.get("absent")
              for i, s in enumerate(ep.get("segments", []))}
    segs = []
    seglist = result["segments"] if kind == "s7" else [
        {"endpoint_role": r, "segment_index": i, **s} for (r, i), s in s5segs.items()]
    for seg in seglist:
        s = s5segs[(seg["endpoint_role"], seg["segment_index"])]
        first, last = date.fromisoformat(s["first"]), date.fromisoformat(s["last"])
        items = _s7_items(result, s5, seg) if kind == "s7" else _s5_items(s5, s)
        segs.append({"endpoint_role": seg["endpoint_role"], "segment_index": seg["segment_index"],
                     "first": s["first"], "last": s["last"], "status": s["status"],
                     "search_key": s.get("search_key"),
                     "applicable_rule_support": s.get("applicable_rule_support"),
                     "items": [_group(ctx, n, c, first, last, cp) for n, c, cp in items],
                     "coexisting_editions": _editions(ctx, s.get("coexisting_editions"), first, last),
                     "excluded_evidence": _excluded(ctx, s.get("excluded_evidence"), first, last)})
    periods = [(ep["role"], date.fromisoformat(ep["requested"]["start"]), date.fromisoformat(ep["requested"]["end"]))
               for ep in s5.get("endpoints", []) if not ep.get("absent") and ep.get("requested")]
    if not periods:
        periods = [("undated", None, None)]
    rel_ev = _relationship_evidence(ctx, s5.get("relationship_evidence"), periods)
    cands = []
    for c in ((s5.get("document_candidates") or {}).get("candidates") or []):
        cands.append({"document_id": c["document_id"], "chosen": False,
                      "relationship_evidence": _relationship_evidence(ctx, [c.get("evidence")], periods)})
    plan = s5.get("plan") or {}
    official = None
    if plan.get("wants_official_link"):
        official = {"asked": True, "documents": []}
        for d in s5.get("named_documents", []):
            ctx.doc(d)
            rids = [x["relationship_id"] for x in ctx.docs[str(d)]["relationships"]]
            official["documents"].append({
                "document_id": d, "relationships_in_records": rids,
                "statement": ("the relationships listed are in RBI's own text, as recorded" if rids else
                              "no relationship naming this document is in our records. RBI publishes no "
                              "crosswalk from withdrawn circulars to Master Directions (F8); this is not "
                              "proof that none exists, and no link is invented")})
    lim = [{"code": "graph_incomplete", "detail": NO_RELATIONSHIP.replace("for this document", "for many documents")},
           {"code": "annotation_is_read_only", "detail": "nothing here changes candidates, scores, "
                                                         "rankings, eligibility or evidence roles"}]
    if not registry.enabled:
        lim.append({"code": "source_quality_registry_disabled",
                    "detail": "no source-quality warning is attached in this run; this is not a finding "
                              "that the sources are clean"})
    out = {"annotation_version": ANNOTATE_VERSION, "input": {
               "kind": kind, "version": result.get("rerank_version") or result.get("handoff_version"),
               "digest": before, "s5_digest": digest(s5), "state": s5.get("state"),
               "question": s5.get("question")},
           "config": {**cfg.to_dict(), "fingerprint": cfg.fingerprint},
           "graph": {"fingerprint": graph.fingerprint, "files": dict(graph.files)},
           "registry": registry.describe(), "eligibility_config": config.value,
           "labelled_configuration": config in LABELLED_CONFIGS,
           "segments": segs, "relationship_evidence": rel_ev, "document_candidates": cands,
           "official_relationship_request": official,
           "relationships": dict(sorted(ctx.rels.items())), "documents": dict(sorted(ctx.docs.items())),
           "limitations": lim}
    if digest(result) != before:
        raise AnnotateError("the input result changed during annotation")
    out["timings"] = {"total": time.perf_counter() - t0}
    return out
