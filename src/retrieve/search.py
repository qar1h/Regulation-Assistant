"""S5: hybrid retrieval over the eligible searchable entries. Retrieval only: no reranker, no
evidence cards, no language model.

Stage S5 of `data/notes/phase5_architecture_plan.md`. The ordering is not optional: filter FIRST,
rank second (CLAUDE.md §7 and §15).

    parsed = query_parser.parse(question, reference_date=..., ui_date=...)
    result = Retriever.load().retrieve(parsed)        # a JSON-ready dict; see handoff.py

**Entry.** `ParsedQuery.retrieval_plan()` is the only way in. It raises for a question that needs
clarification or is invalid; the result is then `needs_clarification` (or `invalid_input`) with
the parser's ambiguities and **no search of any kind**: such a question is never retrieved on a
default date. Nothing S3 decided is rebuilt here: intent, dates, periods, comparison sides, their
provenance, limits, references and institution hints are read from the plan and the parse.

**Endpoints and segments.** A day is one endpoint with one segment. A month, a year, an explicit
range or a comparison side that is a period keeps its whole span and is split with the existing
`query_dates.segment_period` at every day the eligible collection changes under the configuration
(the same rule as `query_parser.load_change_dates`, computed from the loaded entries), plus the
corpus's support limits: the start of the snapshot gap (28 November 2025), the snapshot day,
the day after the snapshot, the day after the reference date and the corpus start. Every segment is kept, searched
or explained; none is skipped, shortened or collapsed to one day. Within a segment the eligible
set is the same on its first and last day (checked).

Segment status, from where the segment lies:

| status | when | supporting evidence |
|---|---|---|
| `supported` | on or before the snapshot, outside the gap | every eligible group |
| `snapshot_gap` | 28 Nov 2025 to 11 Sep 2026 | only groups of documents the question names (D17's narrow exception); the rest is searched and kept, marked not supporting: a few surviving historical documents are not the applicable rule |
| `after_snapshot`, `future` | after 12 Sep 2026; after the reference date | none: not searched, kept whole with its limit. Snapshot text never verifies a later day |
| `before_corpus` | before 31 Jan 1998 | none can exist; searched (the eligible set is empty) |

A snapshot-bound endpoint ("today" asked after the snapshot) is searched at the snapshot and
carries `requested_date` and `verified_for_requested_date: false`.

**Search, per distinct eligible set** (identical sets are searched once; segments point to the
search by `search_key`, the SHA-256 of the sorted eligible entry ids):

1. one query embedding for the whole question (reused for every segment and side);
2. dense: exact filtered Qdrant search (`dense.py`), grouped by exact text (`fusion.py`), 50
   groups;
3. BM25 over exactly the eligible entries (`bm25.py`), grouped the same way, 50 groups;
4. RRF (k=60, equal weights), 30 fused groups;
5. forced inclusion of named documents and named paragraphs (below);
6. a pool of groups for S6, each with its exact `SearchEntry` text and every member's identity.

**Forced inclusion.** For each document the plan names, if it has eligible entries, at least
`forced_per_document` (5) of its groups are in the pool. Five is a minimum, not a maximum: every
group of the document that qualifies through ordinary retrieval (the fused 30) stays, however many,
and only the shortfall is forced. The document's groups are ordered by relevance, never by source
order: the RRF rule (k=60, equal weights) applied to each method's full ranking of the eligible
set (`named_order`, basis `rrf_over_full_rankings`; an ordering value, not a fused-list score),
then the better single rank, then stable identity for exact ties. A relevant provision late in a
long document is therefore forced ahead of its early paragraphs. The forced ones carry reason
`named_document`; every other eligible group of the document is kept in `named_overflow`, in the
same order and with the same ranks and members, for S6 and for any later evidence-sufficiency
check to request; nothing is silently lost. Every eligible group carrying a named paragraph (its
heading label, or a provision unit) is added with reason `named_paragraph`. A forced group has
no fused score: `rrf_score` stays null, and its own dense and BM25 ranks are reported if it had
them. An explicit reference never overrides eligibility: a named document that is not eligible is
reported (`named_not_eligible`) and explained by the excluded lookup. An ambiguous reference
forces nothing. Institution hints are carried and never exclude anything.

**Graph and editions.** No graph pruning happens here: the only closures are the approved ones
already inside the entries' windows (S1), so consolidations, amendments and partial withdrawals
never end a document. Documents sharing a normalised title (`same_title_group`, basis
`inferred_series`: editions, or a series of amendments to one instrument) that are eligible in the
segment are listed newest first. They never exclude anything; one left outside the pool is a
recorded limitation. The source-quality registry is S6's (not built): the field is present and
empty, with a limitation.

**Excluded evidence** (`excluded.py`) is looked up per segment date and returned in its own field.
It never enters dense, BM25, fusion or the pool.
"""
import collections
import hashlib
import json
import time
from dataclasses import dataclass
from datetime import date, timedelta

from src.index import build_search_entries as bse
from src.retrieve import query_dates as qd
from src.retrieve.bm25 import BM25Params, EligibleBM25, query_tokens, tokenize
from src.retrieve.contracts import (CORPUS_START, FIRST_ROUND_DATE, LABELLED_CONFIGS, SNAPSHOT_DATE,
                                    CompareAnchor, ContractError, DateGranularity, DateSource,
                                    ParseStatus, Period, RetrievalUnit)
from src.retrieve.eligibility import ROOT
from src.retrieve.excluded import (CONTAINER_KINDS, LOCATION_UNRESOLVED, provision_match,
                                    requested_provisions)
from src.retrieve.fusion import FusionParams, group_ranking, rrf
from src.retrieve.query_refs import title_tokens

HANDOFF_VERSION = "s5-handoff-1"
DAY = timedelta(days=1)
_YEARISH = __import__("re").compile(
    r"^(?:january|february|march|april|may|june|july|august|september|october|november|december|"
    r"\d{4}|\d{1,2})$")


@dataclass(frozen=True)
class RetrievalConfig:
    """Every retrieval setting. No default values: `settings.load()` builds the approved one from
    `config.yaml`; tests derive variants with `dataclasses.replace`. `fingerprint` is computed
    from the values in use, so a changed value is visible in every result."""
    eligibility: object
    fusion: FusionParams
    bm25: BM25Params
    excluded_limit: int
    excluded_per_document: int
    source: str

    def values(self):
        return {"eligibility": self.eligibility.value, "fusion": self.fusion.to_dict(),
                "bm25": self.bm25.to_dict(), "excluded_limit": self.excluded_limit,
                "excluded_per_document": self.excluded_per_document}

    @property
    def fingerprint(self):
        return hashlib.sha256(json.dumps(self.values(), sort_keys=True).encode("utf-8")).hexdigest()

    def to_dict(self):
        return {**self.values(), "eligibility_labelled": self.eligibility in LABELLED_CONFIGS,
                "source": self.source, "fingerprint": self.fingerprint}


def _iso(d):
    return d.isoformat() if d else None


class SearchData:
    """The searchable entries, their units and document metadata, loaded once. Read only."""

    def __init__(self, entries, units=(), documents=None):
        self.entries = list(entries)
        self.by_id = {e.entry_id: e for e in self.entries}
        if len(self.by_id) != len(self.entries):
            raise ValueError("duplicate entry ids")
        self.text_of = {e.entry_id: e.text for e in self.entries}
        self.hash_of = {e.entry_id: e.text_hash for e in self.entries}
        self._by_doc = collections.defaultdict(list)
        for e in self.entries:
            self._by_doc[e.document_id].append(e)
        self.units = list(units)
        self.units_by_id = {u.unit_id: u for u in self.units}
        self.documents = documents or {}
        self._tokens = {}
        self._eligible = {}
        self._change = {}
        self.title_key, self.title_groups = {}, collections.defaultdict(list)
        for d, meta in self.documents.items():
            k = tuple(t for t in title_tokens(meta.get("title")) if not _YEARISH.match(t))
            if len(k) >= 4:
                self.title_key[d] = k
                self.title_groups[k].append(d)

    @classmethod
    def load(cls, root=ROOT):
        entries = bse.load(root / "data" / "index" / "search_entries.jsonl")
        units = [RetrievalUnit.from_dict(json.loads(x)) for x in
                 (root / "data" / "index" / "units.jsonl").read_text(encoding="utf-8").splitlines()
                 if x.strip()]
        docs = {}
        for name, corpus in (("documents", "withdrawn"), ("live_documents", "live")):
            for x in (root / "data" / "parsed" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
                if x.strip():
                    d = json.loads(x)
                    docs[d["id"]] = {"title": d.get("title"), "rbi_ref": d.get("rbi_ref"),
                                     "dept_ref": d.get("dept_ref"), "issue_date": d.get("issue_date"),
                                     "url": d.get("url"), "corpus": corpus, "status": d.get("status")}
        return cls(entries, units, docs)

    def entries_of(self, document_id):
        """Every entry of a document, eligible or not (used only to tell an ineligible provision
        from an unresolved one; never to retrieve)."""
        return self._by_doc.get(document_id, [])

    def tokens(self, entry_id):
        h = self.hash_of[entry_id]
        t = self._tokens.get(h)
        if t is None:
            t = self._tokens[h] = tuple(tokenize(self.text_of[entry_id]))
        return t

    def eligible(self, d, config):
        key = (d, config)
        if key not in self._eligible:
            self._eligible[key] = frozenset(e.entry_id for e in self.entries if e.covers(d, config))
        return self._eligible[key]

    def change_dates(self, config):
        """Every day an entry starts or stops being shown under `config` (the rule of
        `query_parser.load_change_dates`, from the loaded entries)."""
        if config not in self._change:
            out = set()
            for e in self.entries:
                for iv in e.window(config).intervals:
                    out.add(iv.valid_from)
                    if iv.valid_until:
                        out.add(iv.valid_until)
            self._change[config] = frozenset(out)
        return self._change[config]


def eligible_key(ids):
    return hashlib.sha256("\n".join(sorted(ids)).encode("utf-8")).hexdigest()


def segment_status(first, reference_date):
    if first > reference_date:
        return "future"
    if first > SNAPSHOT_DATE:
        return "after_snapshot"
    if FIRST_ROUND_DATE <= first < SNAPSHOT_DATE:
        return "snapshot_gap"
    if first < CORPUS_START:
        return "before_corpus"
    return "supported"


class Retriever:
    def __init__(self, data, dense, encoder, excluded=None, config=None):
        self.data = data
        self.dense = dense
        self.encoder = encoder
        self.excluded = excluded
        if config is None:
            from src.retrieve import settings
            config = settings.load()
        self.config = config
        self.counters = collections.Counter()

    @classmethod
    def load(cls, root=ROOT, config=None):
        from src.retrieve.dense import DenseSearcher, QueryEncoder, cached_vectors
        from src.retrieve.excluded import ExcludedLookup
        data = SearchData.load(root)
        encoder = QueryEncoder()
        dense = DenseSearcher(vectors=cached_vectors(data.entries, encoder.config))
        if dense.count() != len(data.entries):
            raise ContractError(f"the index holds {dense.count()} points, the entries file "
                                f"{len(data.entries)}: rebuild the index (build_index --build)")
        return cls(data, dense, encoder, ExcludedLookup.load(root, units=data.units), config)

    # ------------------------------------------------------------------------------------------
    def retrieve(self, parsed):
        timings = collections.defaultdict(float)
        t0 = time.perf_counter()
        base = {"handoff_version": HANDOFF_VERSION, "question": parsed.question,
                "reference_date": _iso(parsed.reference_date), "ui_date": _iso(parsed.ui_date),
                "ui_conflict": parsed.ui_conflict, "config": self.config.to_dict(),
                "parse": {"status": parsed.status.value,
                          "intent_candidates": [i.value for i in parsed.intent_candidates],
                          "date_basis": parsed.date_basis,
                          "temporal": [t.to_dict() for t in parsed.temporal],
                          "date_limits": [l.value for l in parsed.date_limits],
                          "references": [r.to_dict() for r in parsed.references],
                          "provisions": [p.to_dict() for p in parsed.provisions],
                          "institutions": [i.to_dict() for i in parsed.institutions],
                          "ambiguities": [a.to_dict() for a in parsed.ambiguities],
                          "segmentation_s3": [s.to_dict() for s in parsed.segmentation]}}
        try:
            plan = parsed.retrieval_plan()
        except ContractError as e:
            self.counters["refused_unretrievable"] += 1
            state = ("invalid_input" if parsed.status is ParseStatus.INVALID_INPUT
                     else "needs_clarification")
            return {**base, "state": state, "plan": None, "refusal": str(e), "endpoints": [],
                    "searches": {}, "relationship_evidence": [], "limitations": [],
                    "timings": {"total": time.perf_counter() - t0}}
        cfg = self.config.eligibility
        qtoks = query_tokens(parsed.search_text)
        res = {**base, "state": None, "plan": plan.to_dict(), "query_tokens": qtoks,
               "embedding": self.encoder.describe() if self.encoder else None,
               "institution_hints": base["parse"]["institutions"],
               "explicit_references": base["parse"]["references"],
               "named_documents": list(plan.named_documents),
               "named_paragraphs": [p.to_dict() for p in plan.named_paragraphs],
               "endpoints": [], "searches": {}, "limitations": [],
               "relationship_evidence": []}
        if self.excluded is not None:
            t = time.perf_counter()
            res["relationship_evidence"] = [self.excluded.document_evidence(d, cfg)
                                            for d in plan.named_documents]
            timings["excluded_lookup"] += time.perf_counter() - t

        endpoints = self._endpoints(parsed, plan)
        if not any(not ep.get("absent") for ep in endpoints):
            res["state"] = "undated"
            if self.excluded is not None:
                t = time.perf_counter()
                res["document_candidates"] = self.excluded.document_candidates(qtoks, cfg)
                timings["excluded_lookup"] += time.perf_counter() - t
            res["limitations"].append({
                "code": "no_date_to_filter_on",
                "detail": "the plan carries no date (relationship, timeline or undated document "
                          "comparison): no eligible-rule search is run; relationship and document "
                          "evidence only. A timeline search over every change date is not built at S5"})
            res["endpoints"] = endpoints
            res["timings"] = {**timings, "total": time.perf_counter() - t0}
            return res

        qvec_holder = {}
        cache_owner = {}
        any_supported = False
        for ep in endpoints:
            if ep.get("absent"):
                continue
            p = Period(date.fromisoformat(ep["requested"]["start"]),
                       date.fromisoformat(ep["requested"]["end"]),
                       DateGranularity(ep["requested"]["granularity"]))
            cuts = set(self.data.change_dates(cfg)) | {
                FIRST_ROUND_DATE, SNAPSHOT_DATE, SNAPSHOT_DATE + DAY, parsed.reference_date + DAY,
                CORPUS_START}
            segs = qd.segment_period(p, cuts)
            ep["segments"] = []
            for first, last in segs:
                seg = self._segment(first, last, parsed, plan, qtoks, cfg, qvec_holder, cache_owner,
                                    res, timings)
                if ep.get("snapshot_bound"):
                    seg["requested_date"] = ep["provenance"].get("requested_date")
                    seg["verified_for_requested_date"] = False
                any_supported |= seg["status"] in ("supported", "snapshot_gap", "before_corpus")
                ep["segments"].append(seg)
        res["endpoints"] = endpoints
        res["state"] = "retrieved" if any_supported else "unsupported_only"
        res["limitations"].append({"code": "source_quality_registry_not_built",
                                   "detail": "the source-quality registry is built at S6; "
                                             "source_quality fields are empty, not clean"})
        res["timings"] = {**timings, "total": time.perf_counter() - t0}
        res["counters"] = dict(self.counters)
        return res

    # ------------------------------------------------------------------------------------------
    def _endpoints(self, parsed, plan):
        eps = []

        def ep(role, start, end, gran, prov):
            return {"role": role, "requested": {"start": _iso(start), "end": _iso(end),
                                                "granularity": gran.value},
                    "provenance": prov, "snapshot_bound": bool(prov.get("snapshot_bound"))}

        src = plan.date_source.value
        if plan.as_of is not None:
            prov = {"date_source": src}
            if plan.date_source is DateSource.SNAPSHOT_BOUND:
                prov.update(snapshot_bound=True, requested_date=_iso(parsed.reference_date),
                            note="'today' asked after the snapshot: searched at the snapshot, not "
                                 "verified for the day asked")
            eps.append(ep("as_of", plan.as_of, plan.as_of, DateGranularity.DAY, prov))
        elif plan.as_of_window is not None:
            eps.append(ep("as_of", plan.as_of_window[0], plan.as_of_window[1],
                          plan.date_granularity, {"date_source": src}))
        c = plan.compare
        if c is not None and c.anchor is CompareAnchor.DATES:
            for side, role in (("from", "compare_from"), ("to", "compare_to")):
                span = c.span(side)
                if span is None:
                    eps.append({"role": role, "absent": True,
                                "detail": "open-ended comparison: this side was not given and is "
                                          "not filled"})
                    continue
                per = getattr(c, f"{side}_period")
                prov = {"date_source": src}
                if side == "to" and c.to_implied_present:
                    prov.update(implied_present=True,
                                note="the later side was implied by the wording; bounded at the "
                                     "snapshot")
                if side == "to" and c.to_snapshot_bound:
                    prov.update(snapshot_bound=True, requested_date=_iso(c.to_requested_date),
                                note="'today' after the snapshot: searched at the snapshot, not "
                                     "verified for the day asked")
                eps.append(ep(role, span[0], span[1],
                              per.granularity if per else DateGranularity.DAY, prov))
        return eps

    # ------------------------------------------------------------------------------------------
    def _segment(self, first, last, parsed, plan, qtoks, cfg, qvec_holder, cache_owner, res, timings):
        status = segment_status(first, parsed.reference_date)
        seg = {"first": _iso(first), "last": _iso(last), "days": (last - first).days + 1,
               "status": status, "search_date": _iso(first), "limitations": []}
        if status in ("after_snapshot", "future"):
            seg.update(searched=False, search_key=None, applicable_rule_support="none")
            seg["limitations"].append({
                "code": f"unsupported_{status}",
                "detail": f"{first}..{last} is after the {'reference date' if status == 'future' else 'snapshot'}"
                          f"; the corpus cannot speak for it. Kept whole; nothing is retrieved for it"})
            self.counters["segments_unsupported"] += 1
            return seg
        elig = self.data.eligible(first, cfg)
        if elig != self.data.eligible(last, cfg):
            raise ContractError(f"the eligible set changes inside segment {first}..{last}")
        key = eligible_key(elig)
        seg.update(searched=True, search_key=key, eligible_entries=len(elig))
        if key in res["searches"]:
            seg["reused_search_of"] = cache_owner[key]
            self.counters["searches_reused"] += 1
        else:
            cache_owner[key] = f"{first}..{last}"
            res["searches"][key] = self._search(elig, first, last, plan, qtoks, cfg, parsed,
                                                qvec_holder, timings)
            self.counters["searches_run"] += 1
        search = res["searches"][key]
        pool_docs = {m["document_id"] for g in search["pool"] for m in g["members"]}
        if status == "snapshot_gap":
            # D17, narrowly: no general rule is supported in the gap. A document the question
            # names explicitly, and that is itself eligible here (a July-round leftover: the
            # withdrawn corpus only, never live text), may support a statement of what that
            # document provided on the date, and nothing more. Its groups are listed apart from
            # `supporting_groups`, which stays empty, so a surviving document is never taken for
            # the general or complete position.
            named = set(plan.named_documents)
            per_doc = {}
            for g in search["pool"]:
                docs = {m["document_id"] for m in g["members"]}
                for d in sorted(docs & named):
                    if all(m["corpus"] == "withdrawn" for m in g["members"] if m["document_id"] == d):
                        per_doc.setdefault(d, []).append(g["text_hash"])
            seg["applicable_rule_support"] = "none"
            seg["supporting_groups"] = []
            seg["document_text_support"] = {
                "scope": "named_document_text_only",
                "documents": {str(d): hs for d, hs in sorted(per_doc.items())},
                "may_support": "what that named document itself provided on this date",
                "never_supports": "the general applicable rule, or the complete position on the date",
                "request_scope": "not_determined",
                "more_groups": "named_overflow of this search"}
            seg["limitations"].append({
                "code": "snapshot_gap",
                "detail": "28 Nov 2025 to 11 Sep 2026: the November round had withdrawn most "
                          "documents and the live text held is as of the snapshot. No general "
                          "applicable rule is supported. Only a document the question names, and "
                          "that is eligible here, may support what that document itself provided"})
            if named:
                seg["limitations"].append({
                    "code": "request_scope_undetermined",
                    "detail": "the parse does not record whether the question asks about the named "
                              "document itself or about the general rule while mentioning it; both "
                              "are handled alike: the general position unsupported, the document's "
                              "own text available only as what that document provided"})
        elif status == "before_corpus":
            seg["applicable_rule_support"] = "none"
            seg["supporting_groups"] = []
            seg["limitations"].append({"code": "before_corpus",
                                       "detail": f"before {CORPUS_START}, the earliest start held"})
        else:
            seg["applicable_rule_support"] = "all"
            seg["supporting_groups"] = [g["text_hash"] for g in search["pool"]]
        seg["coexisting_editions"] = self._editions(elig, pool_docs)
        outside = {ed["group"]: [d["document_id"] for d in ed["documents"] if not d["in_pool"]]
                   for ed in seg["coexisting_editions"]}
        outside = {k: v for k, v in outside.items() if v}
        if outside:
            seg["limitations"].append({
                "code": "coexisting_edition_outside_budget",
                "detail": "eligible documents share a normalised title with a pooled document but "
                          "have no group in the pool; nothing was dropped by recency or similarity, "
                          "they did not rank within the budget",
                "groups": outside})
        if self.excluded is not None:
            t = time.perf_counter()
            seg["excluded_evidence"] = self.excluded.lookup(
                first, cfg, qtoks, plan.named_documents, requested_provisions(parsed, plan),
                limit=self.config.excluded_limit, per_document=self.config.excluded_per_document)
            timings["excluded_lookup"] += time.perf_counter() - t
        return seg

    def _editions(self, elig, pool_docs):
        elig_docs = {self.data.by_id[e].document_id for e in elig}
        out, seen = [], set()
        for d in sorted(pool_docs):
            k = self.data.title_key.get(d)
            if k is None or k in seen:
                continue
            seen.add(k)
            members = [x for x in self.data.title_groups[k] if x in elig_docs]
            if len(members) < 2:
                continue
            members.sort(key=lambda x: (self.data.documents[x].get("issue_date") or "", x), reverse=True)
            members.sort(key=lambda x: self.data.documents[x].get("issue_date") is None)
            out.append({"group": " ".join(k), "basis": "inferred_series", "never_excludes": True,
                        "order": "newest issue date first; unknown dates last",
                        "documents": [{"document_id": x,
                                       "issue_date": self.data.documents[x].get("issue_date"),
                                       "title": self.data.documents[x].get("title"),
                                       "in_pool": x in pool_docs} for x in members]})
        return out

    # ------------------------------------------------------------------------------------------
    def _search(self, elig, first, last, plan, qtoks, cfg, parsed, qvec_holder, timings):
        fp = self.config.fusion
        by_hash = collections.defaultdict(list)
        for e in elig:
            by_hash[self.data.hash_of[e]].append(e)

        # dense
        if "v" not in qvec_holder:
            t = time.perf_counter()
            qvec_holder["v"] = self.encoder.encode(parsed.search_text)
            timings["query_embedding"] += time.perf_counter() - t
            self.counters["query_embeddings"] += 1
        t = time.perf_counter()
        scored, exhausted, log = self.dense.ranked(qvec_holder["v"], first, cfg, elig,
                                                   self.data.hash_of, fp.dense_budget)
        timings["dense_search"] += time.perf_counter() - t
        t = time.perf_counter()
        covered = log[-1].get("covered_above") if log else None
        dense = group_ranking("dense", scored, by_hash, self.data.text_of, self.data.hash_of,
                              fp.dense_budget, exhausted, fp.group_score_tolerance, covered)
        timings["grouping_fusion"] += time.perf_counter() - t

        # BM25 over exactly the eligible entries
        t = time.perf_counter()
        keys = sorted(elig)
        index = EligibleBM25(keys, [self.data.tokens(k) for k in keys], self.config.bm25)
        timings["bm25_build"] += time.perf_counter() - t
        t = time.perf_counter()
        bscored = index.score(qtoks)
        timings["bm25_search"] += time.perf_counter() - t
        t = time.perf_counter()
        bm25 = group_ranking("bm25", bscored, by_hash, self.data.text_of, self.data.hash_of,
                             fp.bm25_budget, True, fp.group_score_tolerance)
        fused = rrf(dense, bm25, fp)
        selected = fused[:fp.fused_budget]
        sel = {f.text_hash for f in selected}

        stable = {h: min(ms) for h, ms in by_hash.items()}

        # Named documents are ordered by the fusion rule applied to each method's FULL ranking
        # (every eligible group has a dense rank once the dense ranking is exhausted; BM25 ranks
        # every group holding a query token). Stable identity only breaks exact ties.
        dense_full = dense
        if plan.named_documents and not exhausted:
            t2 = time.perf_counter()
            fscored, fex, _ = self.dense.ranked(qvec_holder["v"], first, cfg, elig, self.data.hash_of,
                                                len(by_hash) + 1)
            dense_full = group_ranking("dense", fscored, by_hash, self.data.text_of,
                                       self.data.hash_of, fp.dense_budget, fex,
                                       fp.group_score_tolerance)
            timings["dense_search"] += time.perf_counter() - t2

        def named_order(h):
            dr, br = dense_full.all_ranks.get(h), bm25.all_ranks.get(h)
            value = ((fp.dense_weight / (fp.rrf_k + dr[0]) if dr else 0.0)
                     + (fp.bm25_weight / (fp.rrf_k + br[0]) if br else 0.0))
            return {"basis": "rrf_over_full_rankings", "value": value,
                    "dense_rank": dr[0] if dr else None, "bm25_rank": br[0] if br else None}

        forced, reasons, named_overflow, named_notes = [], collections.defaultdict(list), [], []
        for p, kinds in requested_provisions(parsed, plan):
            container_only = all(k in CONTAINER_KINDS for k in kinds)
            how_of = {}
            for e in elig:
                en = self.data.by_id[e]
                if en.document_id != p.document_id:
                    continue
                provs = [u.partition("#")[2] for u in en.cited_units + en.included_provisions
                         if "#" in u]
                how = provision_match(en.clause_ref, provs, p.para, kinds)
                if how:
                    how_of.setdefault(self.data.hash_of[e], how)
            hs = sorted(how_of, key=lambda h: stable[h])
            base = {"document_id": p.document_id, "para": p.para, "kinds": list(kinds)}
            # A provision cut out of an eligible text: the parent stays eligible and retrievable
            # (as the cut entry); the provision itself is never forced in.
            cut_from = sorted({self.data.hash_of[e] for e in elig
                               if self.data.by_id[e].document_id == p.document_id
                               and any(provision_match(None, [c.provision], p.para, kinds)
                                       for c in self.data.by_id[e].cut)})
            if not hs and cut_from:
                named_notes.append({**base, "status": "named_provision_cut",
                                    "parent_groups": cut_from,
                                    "detail": "the provision is excluded here and cut out of its "
                                              "eligible parent text, which stays retrievable; the "
                                              "reason is in excluded_evidence.named_paragraphs. "
                                              "Never forced in"})
                continue
            if not hs and any(
                    provision_match(en.clause_ref, [u.partition("#")[2] for u in
                                                    en.cited_units + en.included_provisions if "#" in u]
                                    + [c.provision for c in en.cut], p.para, kinds)
                    for en in self.data.entries_of(p.document_id)):
                named_notes.append({**base, "status": "named_provision_not_eligible",
                                    "detail": "the document has entries carrying this provision, "
                                              "none eligible here; the reasons are in "
                                              "excluded_evidence.named_paragraphs. Never forced in"})
                continue
            if not hs:
                named_notes.append({**base, "status": ("container_location_unresolved" if container_only
                                                       else "named_paragraph_not_matched"),
                                    "detail": (LOCATION_UNRESOLVED if container_only else
                                               "no eligible entry carries this label in its heading "
                                               "or as a provision unit; see "
                                               "excluded_evidence.named_paragraphs. Nothing is "
                                               "fabricated or claimed absent")})
                continue
            for h in hs:
                r = {"reason": "named_container" if how_of[h] == "container_heading" else "named_paragraph",
                     "document_id": p.document_id, "para": p.para, "kinds": list(kinds),
                     "matched_by": how_of[h]}
                if how_of[h] == "container_heading":
                    r["extent"] = "heading_unit_only"
                if h in sel:
                    r["already_in_fused"] = True
                reasons[h].append(r)
                if h not in sel and h not in forced:
                    forced.append(h)
            heads = sorted({self.data.by_id[min(by_hash[h])].clause_ref for h in hs
                            if how_of[h] == "container_heading"})
            named_notes.append({**base, "status": "eligible", "groups": len(hs),
                                **({"extent": "heading_unit_only"} if heads else {}),
                                **({"ambiguous_heading": heads} if len(heads) > 1 else {})})

        for d in plan.named_documents:
            hs = {self.data.hash_of[e] for e in elig if self.data.by_id[e].document_id == d}
            orders = {h: named_order(h) for h in hs}
            if any(o["dense_rank"] is None for o in orders.values()):
                raise RuntimeError("a named document's group has no dense rank: its order would "
                                   "fall back to source order")
            hs = sorted(hs, key=lambda h: (-orders[h]["value"],
                                           min(r for r in (orders[h]["dense_rank"], orders[h]["bm25_rank"])
                                               if r is not None), stable[h]))
            if not hs:
                named_notes.append({"document_id": d, "status": "named_not_eligible",
                                    "detail": "no entry of this document is eligible here; see "
                                              "excluded_evidence"})
                continue
            present = sel | set(forced)       # fused, or forced for a named provision
            already = [h for h in hs if h in present]
            need = max(0, min(fp.forced_per_document, len(hs)) - len(already))
            add = [h for h in hs if h not in present][:need]
            for h in add:
                reasons[h].append({"reason": "named_document", "document_id": d,
                                   "named_order": orders[h],
                                   "position_in_document": hs.index(h) + 1})
                if h not in forced:
                    forced.append(h)
            for h in already:
                reasons[h].append({"reason": "named_document", "document_id": d,
                                   **({"already_in_fused": True} if h in sel else
                                      {"already_forced_for_provision": True}),
                                   "named_order": orders[h],
                                   "position_in_document": hs.index(h) + 1})
            rest = [h for h in hs if h not in present and h not in add]
            named_overflow += [{"text_hash": h, "document_id": d, "named_order": orders[h],
                                "position_in_document": hs.index(h) + 1,
                                "dense_rank": orders[h]["dense_rank"],
                                "bm25_rank": orders[h]["bm25_rank"],
                                "members": sorted(by_hash[h])}
                               for h in rest]
            named_notes.append({"document_id": d, "status": "eligible", "groups": len(hs),
                                "in_fused": sum(h in sel for h in already),
                                "forced_for_provision": sum(h not in sel for h in already),
                                "forced": len(add), "overflow": len(rest),
                                "minimum": fp.forced_per_document,
                                "order": "rrf_over_full_rankings"})
        fused_by = {f.text_hash: f for f in fused}
        pool = []
        for f in selected:
            pool.append(self._card(f.text_hash, by_hash, cfg, first, last, f, reasons.get(f.text_hash, []),
                                   dense, bm25, "fused"))
        for h in forced:
            pool.append(self._card(h, by_hash, cfg, first, last, None, reasons[h], dense, bm25, "forced"))
        timings["grouping_fusion"] += time.perf_counter() - t
        return {
            "search_date": _iso(first), "eligible_entries": len(elig), "eligible_texts": len(by_hash),
            "dense": {**dense.to_dict(), "fetch_log": log},
            "bm25": {**bm25.to_dict(), "stats": index.stats(), "query_tokens_used": qtoks,
                     "no_match": not bscored},
            "fused": [f.to_dict() for f in selected],
            # Fused groups beyond the budget that are not already pooled (a forced group is in
            # the pool, with its own dense and BM25 ranks on its card), so S6 never takes one twice.
            "fused_overflow": [f.to_dict() for f in fused[fp.fused_budget:] if f.text_hash not in set(forced)],
            "forced": [{"text_hash": h, "reasons": reasons[h]} for h in forced],
            "named": named_notes, "named_overflow": named_overflow,
            "pool": pool,
        }

    def _card(self, h, by_hash, cfg, first, last, fused, reasons, dense, bm25, origin):
        members = sorted(by_hash[h])
        text = self.data.text_of[members[0]]
        out = []
        for m in members:
            e = self.data.by_id[m]
            if e.text != text:
                raise ContractError(f"{m}: text differs inside group {h[:12]}")
            iv = [i for i in e.window(cfg).intervals if i.covers(first)]
            if len(iv) != 1 or not iv[0].covers(last):
                raise ContractError(f"{m} is not eligible throughout {first}..{last}")
            units = []
            for uid in e.cited_units:
                u = self.data.units_by_id.get(uid)
                if u is None:
                    units.append({"unit_id": uid})
                    continue
                w = u.window(cfg)
                units.append({"unit_id": uid, "unit_kind": u.unit_kind.value,
                              "effective_from": _iso(u.effective_from),
                              "effective_from_status": u.effective_from_status.value,
                              "effective_from_source": u.effective_from_source.value,
                              "mutable": u.mutable, "text_as_of": _iso(u.text_as_of),
                              "boundary_confidence": u.boundary_confidence.value,
                              "chunk_granularity": u.chunk_granularity.value,
                              "provision": u.provision, "flags": list(u.flags),
                              "window_end": w.end.to_dict() if (w and w.end) else None})
            doc = self.data.documents.get(e.document_id, {})
            out.append({"entry_id": m, "document_id": e.document_id, "chunk_id": e.chunk_id,
                        "shown_unit_id": e.shown_unit_id, "cited_units": list(e.cited_units),
                        "variant": e.variant.value, "corpus": e.corpus.value,
                        "clause_ref": e.clause_ref, "source_text_hash": e.source_text_hash,
                        "source_segments": [list(s) for s in e.source_segments],
                        "pieces": [{"unit_id": u, "source": list(a), "text": list(b)}
                                   for u, a, b in e.pieces()],
                        "included_provisions": list(e.included_provisions),
                        "cut": [c.to_dict() for c in e.cut],
                        "validity": {"config": cfg.value, "valid_from": _iso(iv[0].valid_from),
                                     "valid_until": _iso(iv[0].valid_until)},
                        "units": units,
                        "document": {k: doc.get(k) for k in ("title", "rbi_ref", "dept_ref",
                                                             "issue_date", "url", "corpus")}})
        return {"text_hash": h, "text": text, "origin": origin, "members": out,
                "fused_rank": fused.fused_rank if fused else None,
                "rrf_score": fused.rrf_score if fused else None,
                "dense_rank": dense.rank_of(h), "dense_score": (dense.all_ranks.get(h) or (None, None))[1],
                "dense_contribution": fused.dense_contribution if fused else None,
                "bm25_rank": bm25.rank_of(h), "bm25_score": (bm25.all_ranks.get(h) or (None, None))[1],
                "bm25_contribution": fused.bm25_contribution if fused else None,
                "forced_reasons": reasons,
                "dense_rank_exact": dense.rank_exact(h), "bm25_rank_exact": bm25.rank_exact(h),
                "recovered_members": {"dense": dense.recovered(h), "bm25": bm25.recovered(h)},
                "source_quality": [], "source_defects": []}
