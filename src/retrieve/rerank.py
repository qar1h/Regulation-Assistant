"""S7: cross-encoder reranking of the validated S5 pool. Relevance ordering only.

Stage S7 of `data/notes/phase5_architecture_plan.md`, built before S6 (D-S6a). Contract
`RERANK_VERSION`. Settings: `config.yaml` `retrieve.rerank` (`settings.load_rerank()`). The model
is `rerank_model.CrossEncoder`; anything with the same `fingerprint`, `max_length`,
`pair_length(q, p)`, `score(q, p)` and `describe()` can stand in for it (the tests use a fake).

    s5 = retriever.retrieve(parsed)
    run = Reranker(scorer, settings.load_rerank()).rerank(s5, retriever.data)
    run.result                       # JSON-ready; rerank_check.check(run.result, s5, data) == []
    run.request_overflow(...)        # later stages only; never called here

**What it never does.** It never decides legal applicability, eligibility or support. It never
restores excluded text, cut provisions or graph-closed documents, never takes a group from
another segment's search, never reorders by date, never applies a threshold and never drops a
pool group. It never edits the S5 result: `result["retrieval"]` is that object, and its digest is
recorded and checked.

**Input.** The validated S5 handoff, after `handoff.check` passes. Only `retrieved` results are
scored; `needs_clarification`, `invalid_input`, `undated` and `unsupported_only` results are
returned with no scoring at all, and segments that S5 did not search (`after_snapshot`,
`future`) have no evidence.

**Scoring input (D-S6b).** The question exactly as asked (`s5["question"]`, which is S5's search
text) and the group's exact `SearchEntry` text from the pool card. No title, clause label, date,
status or note. Nothing is rebuilt from a chunk.

**Score reuse (D-S6f).** A `ScoreTable` lives for one question. Its key is the SHA-256 of the
scorer fingerprint (model id, revision, weights and tokenizer hashes, device, dtype, threads,
batch size, length limit, truncation, input representation, score type, attention
implementation, library versions), the exact question, the exact passage and whether it is a full
passage or one piece. It holds the number only; every search keeps its own members, reasons,
support and provenance. It is never persisted.

**Over-length (D-S6e).** A pair of at most `max_length` tokens is scored whole. Above it:

- an entry with more than one piece (`provisions_combined`, or `spans_cut` with several
  retained pieces) is scored piece by piece on its existing boundaries; each piece that fits is
  scored, each that does not is flagged; the group's ranking score is the best piece score,
  marked `scored_by_piece`, never described as a full-passage score; no piece fits: unscored;
- a continuous entry is unscored (`continuous_over_length`).

An unscored group keeps its whole text and every member, has no number, and is ranked after
every scored group in S5 pool order. No sliding window. The current corpus needs none of this
(measured maximum 1,430 tokens, F22).

**Order.** Scored groups by raw logit, descending; exact ties by S5 pool order (fused rank, then
forced groups in S5's order), then the smallest member entry id, then text hash. Then unscored
groups, in S5 pool order. `rerank_position` runs 1..n over the whole pool.

**Evidence per segment (D-S6c, D-S6d).**

- `supported`: `ordinary_evidence` = positions 1 to 5, `extended_evidence` = 6 to 8 (threshold
  free; the generation stage decides whether to use 6 to 8).
- `snapshot_gap`: no applicable-rule evidence. `ordinary_evidence` and `extended_evidence` are
  empty. `document_text_evidence` = the first 8 (5 + 3) of S5's `document_text_support` groups
  in reranked order (what that named document provided, never the general position);
  `context_evidence` = the first 8 of the other groups, marked not supporting.
- `before_corpus`: the pool is empty; nothing.
- `mandatory_evidence`: every group forced for a named paragraph or annex/chapter heading that is
  in none of the lists above, plus, for a named document none of whose groups is listed, its best
  ranked group (`named_document_best`). Kept whatever its score or position, scored or not, never
  counted against a budget. `mandatory` is a property of the item, so a requested paragraph at
  position 7 is in `extended_evidence` with `mandatory: true`.
- `named_document_remaining`: the named documents' other pool groups, in reranked order;
  `named_overflow` and `fused_overflow` stay in the S5 search for `request_overflow`.

No group is in two lists of one segment. Every item carries a deep copy of its S5 card, so its
exact text, members, pieces, validity and source-quality fields travel unchanged.

**Gap scoring (C61, `s7-rerank-2`; basis clarified in C64).** A search used only by
`snapshot_gap` segments scores only its named document-specific groups (`scoring_scope`: S5's
`document_text_support`, and groups holding a withdrawn-corpus member of a named document). The
basis is document identity: a mandatory reason or a reference candidate alone never justifies a
score. On every valid S5 handoff this is the same set as before, because a forced provision's
document is always named (`QueryPlan`) and always a member of its group (`handoff.check`). Every other group is kept in
the ranking with `score.status: not_scored` (reason `NOT_SCORED_REASON`, no number), after every
scored group, in S5 pool order, and is listed as context as before. A search used by a supported
segment scores every group.

**Requested references (C62, `s7-rerank-2`).** `reference_resolution` (per search, from the S5
cards and S5's own matcher) labels each requested provision `confirmed`, `ambiguous` or
`heading_only`. Every forced candidate is still retained whatever its position; `retention` says
why: `confirmed_provision` (mandatory, resolved), `reference_candidate` (kept, never presented as
the requested provision: `resolves_requested_reference: false`) or `named_document_best`. Each
segment lists its `requested_references` and where every candidate sits.
"""
import collections
import copy
import hashlib
import json
import math
import time
from datetime import date

from src.retrieve import handoff
from src.retrieve.contracts import EligibilityConfig
from src.retrieve.search import eligible_key

RERANK_VERSION = "s7-rerank-2"
"""`s7-rerank-2` (2026-12-23, S6 brief, C61 and C62) adds to the approved `s7-rerank-1`, changing
nothing else: snapshot-gap context groups are not scored (`not_scored`), and every retained
provision group carries the resolution of its reference (`reference_resolution`, `retention`)."""
MANDATORY_REASONS = ("named_paragraph", "named_container")
SCORED_STATES = ("retrieved",)
SEARCHED_STATUSES = ("supported", "snapshot_gap", "before_corpus")
UNSCORED_REASONS = ("continuous_over_length", "no_piece_within_limit",
                    "piece_boundaries_differ_between_members")
PIECE_UNSCORED_REASONS = ("piece_over_length",)
NOT_SCORED_REASON = "snapshot_gap_not_applicable_rule_evidence"
NOT_SCORED_DETAIL = ("a snapshot-gap group that is neither a named document's own text nor a "
                     "requested provision: it can support no applicable-rule answer, so no score "
                     "was computed. Kept in the ranking and as context, in S5 pool order; no "
                     "number is fabricated")
RESOLUTION_STATUSES = ("confirmed", "ambiguous", "heading_only")
RETENTIONS = ("confirmed_provision", "reference_candidate", "named_document_best")
ORDER_RULE = ("scored groups by raw logit descending; exact ties by S5 pool order (fused rank, then "
              "forced groups in S5 order), then smallest member entry id, then text hash; then "
              "unscored groups in S5 pool order")


class RerankError(RuntimeError):
    """The S5 input is unsound, the scorer misbehaved, or a request breaks the contract."""


def digest(obj):
    """SHA-256 of an object's canonical JSON: the S5 result is checked against it."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                                     allow_nan=False).encode("utf-8")).hexdigest()


def score_key(fingerprint, question, passage, mode):
    """The query-scoped reuse key: every scoring input, exactly."""
    if mode not in ("full", "piece"):
        raise ValueError(f"unknown scoring mode {mode!r}")
    return hashlib.sha256(json.dumps({"scorer": fingerprint, "question": question,
                                      "passage": passage, "mode": mode}, sort_keys=True,
                                     ensure_ascii=False, separators=(",", ":"))
                          .encode("utf-8")).hexdigest()


class ScoreTable:
    """Scores for one question and one scorer, in memory. Holds numbers only."""

    def __init__(self, question, scorer):
        if not isinstance(question, str) or not question:
            raise RerankError("a score table needs the question")
        self.question = question
        self.scorer = scorer
        self.fingerprint = scorer.fingerprint
        self._scores = {}
        self._lengths = {}
        self.users = collections.defaultdict(set)
        self.lookups = self.hits = self.evaluations = self.length_checks = 0
        self.seconds = 0.0

    def length(self, passage):
        n = self._lengths.get(passage)
        if n is None:
            try:
                n = self.scorer.pair_length(self.question, passage)
            except Exception as e:  # noqa: BLE001 - reported, never hidden
                raise RerankError(f"token counting failed: {type(e).__name__}: {e}") from e
            if type(n) is not int or n < 1:
                raise RerankError(f"the scorer gave a token length of {n!r}")
            self._lengths[passage] = n
            self.length_checks += 1
        return n

    def score(self, passage, mode, user):
        k = score_key(self.fingerprint, self.question, passage, mode)
        self.lookups += 1
        self.users[k].add(user)
        if k in self._scores:
            self.hits += 1
            return self._scores[k], k
        t = time.perf_counter()
        try:
            v = self.scorer.score(self.question, passage)
        except Exception as e:      # noqa: BLE001 - every scorer failure is reported, never hidden
            raise RerankError(f"scoring failed: {type(e).__name__}: {e}") from e
        self.seconds += time.perf_counter() - t
        if type(v) is not float or not math.isfinite(v):
            raise RerankError(f"the scorer returned {v!r}, not a finite float")
        self.evaluations += 1
        self._scores[k] = v
        return v, k

    def stats(self):
        return {"lookups": self.lookups, "distinct_scoring_inputs": len(self._scores),
                "model_evaluations": self.evaluations, "cache_hits": self.hits,
                "length_checks": self.length_checks, "scoring_seconds": self.seconds,
                "keys_used_by_several": sum(len(u) > 1 for u in self.users.values()),
                "scope": "one question, in memory; never persisted or shared"}


def _piece_bounds(card):
    """The pieces' text ranges, if every member agrees on them; else None."""
    bounds = {tuple(tuple(pc["text"]) for pc in m["pieces"]) for m in card["members"]}
    return next(iter(bounds)) if len(bounds) == 1 else None


def score_group(table, card, user, max_length):
    """The score record of one pool card (D-S6e)."""
    text = card["text"]
    n = table.length(text)
    if n <= max_length:
        v, k = table.score(text, "full", user)
        return {"status": "scored", "basis": "full_passage", "logit": v, "tokens": n, "key": k}
    counts = {len(m["pieces"]) for m in card["members"]}
    if counts == {1}:
        return {"status": "unscored", "basis": None, "logit": None, "tokens": n,
                "reason": "continuous_over_length",
                "detail": f"a continuous passage of {n} pair tokens exceeds {max_length}; kept whole, "
                          "never truncated, no score fabricated"}
    bounds = _piece_bounds(card)
    if bounds is None:
        return {"status": "unscored", "basis": None, "logit": None, "tokens": n,
                "reason": "piece_boundaries_differ_between_members",
                "detail": "members of this text group disagree on piece boundaries; not split"}
    pieces = []
    for i, (a, b) in enumerate(bounds):
        ptext = text[a:b]
        units = sorted({m["pieces"][i]["unit_id"] for m in card["members"]})
        pn = table.length(ptext)
        if pn <= max_length:
            v, k = table.score(ptext, "piece", user)
            pieces.append({"index": i, "text": [a, b], "unit_ids": units, "tokens": pn,
                           "status": "scored", "logit": v, "key": k})
        else:
            pieces.append({"index": i, "text": [a, b], "unit_ids": units, "tokens": pn,
                           "status": "unscored", "logit": None, "reason": "piece_over_length"})
    got = [p["logit"] for p in pieces if p["status"] == "scored"]
    if not got:
        return {"status": "unscored", "basis": None, "logit": None, "tokens": n, "pieces": pieces,
                "reason": "no_piece_within_limit",
                "detail": f"no piece of this {n}-token entry fits within {max_length}"}
    return {"status": "scored_by_piece", "basis": "max_piece_logit", "logit": max(got), "tokens": n,
            "pieces": pieces, "unscored_pieces": sum(p["status"] == "unscored" for p in pieces),
            "not_equivalent_to_full_passage": True,
            "detail": f"the {n}-token entry exceeds {max_length}; its separate pieces were scored "
                      "on their existing boundaries and the best piece score ranks the group. This "
                      "is not a score of the whole passage"}


def _mandatory_reasons(card):
    return [copy.deepcopy(r) for r in card["forced_reasons"] if r.get("reason") in MANDATORY_REASONS]


def _segments_of(s5, key):
    return [s for ep in s5.get("endpoints", []) if not ep.get("absent")
            for s in ep.get("segments", []) if s.get("search_key") == key and s["status"] in SEARCHED_STATUSES]


def scoring_scope(s5, key):
    """Which groups of a search's pool need a score (C61, clarified in C64). None means all of
    them: some segment using the search is `supported` (or `before_corpus`, whose pool is empty).
    When every segment using it is `snapshot_gap`, only genuinely eligible document-specific
    evidence of an explicitly identified document is scored: S5's `document_text_support` groups,
    and pool groups holding a withdrawn-corpus member of a document the plan names (the pool is
    the segment's eligible set, so such a member is eligible there). The basis is document
    identity alone. A mandatory-retention reason, or a requested-reference candidate, never
    justifies a score by itself: it is scored only when it is such a member, and its retention
    and resolution are never read here. General context in a gap supports nothing, so it is not
    scored."""
    segs = _segments_of(s5, key)
    if not segs or any(s["status"] != "snapshot_gap" for s in segs):
        return None
    named = set(s5.get("named_documents", []))
    need = set()
    for s in segs:
        for hs in ((s.get("document_text_support") or {}).get("documents") or {}).values():
            need |= set(hs)
    for g in s5["searches"][key]["pool"]:
        if any(m["document_id"] in named and m.get("corpus") == "withdrawn" for m in g["members"]):
            need.add(g["text_hash"])
    return need


def _chunk_base(chunk_id):
    """A long clause split into parts has chunk ids `<base>.<n>` and one heading. The heading text
    is compared too, so clause '2.2' and part 2 of clause '2' stay apart."""
    head, dot, tail = chunk_id.rpartition(".")
    return head if dot and tail.isdigit() and "::" in head else chunk_id


def reference_resolution(pool):
    """How each requested provision forced into a pool was matched (C62). Computed from the S5
    cards alone, with S5's own matcher (`excluded.provision_match`, `label_of`): no reparse, no
    parent-section metadata. One record per (document, provision):

    - `confirmed`: every matched place is distinct by label (an S2 provision unit, or one heading
      per label, a long clause's parts counting once). The requested provision is resolved
      among this segment's eligible text, and its groups are mandatory evidence.
    - `ambiguous`: one label sits on several distinct headings (199 has three paragraphs '6'),
      or the provision's kind is unclear (a label asked as both a paragraph and an annex). Every
      candidate is kept, none is chosen, and none counts as a resolution.
    - `heading_only`: an annex, chapter, appendix or schedule matched by its one heading, which
      covers the heading unit only (S5 `extent`). Its contents are not located, so the request
      is not resolved either.
    Candidates of `ambiguous` and `heading_only` records are retained outside the budget as
    `reference_candidate`, never as `confirmed_provision`."""
    from src.retrieve.excluded import CONTAINER_KINDS, label_of, provision_match
    recs = {}
    for card in pool:
        for r in card["forced_reasons"]:
            if r.get("reason") not in MANDATORY_REASONS:
                continue
            d, para, kinds = r["document_id"], r["para"], tuple(r.get("kinds") or ("paragraph",))
            rec = recs.setdefault((d, para), {"document_id": d, "para": para, "kinds": list(kinds),
                                              "groups": [], "places": []})
            rec["groups"].append(card["text_hash"])
            for m in card["members"]:
                if m["document_id"] != d:
                    continue
                provs = [u.partition("#")[2] for u in m["cited_units"] + m["included_provisions"] if "#" in u]
                how = provision_match(m["clause_ref"], provs, para, kinds)
                if how is None:
                    continue
                if how == "provision_unit":
                    unit = next(u for u in m["cited_units"] + m["included_provisions"] if "#" in u
                                and provision_match(None, [u.partition("#")[2]], para, kinds))
                    place = {"matched_by": how, "label": unit.partition("#")[2].lower(), "unit_id": unit}
                else:
                    place = {"matched_by": how, "label": label_of(m["clause_ref"]),
                             "heading": m["clause_ref"], "clause": _chunk_base(m["chunk_id"])}
                place = {**place, "entry_id": m["entry_id"], "text_hash": card["text_hash"]}
                rec["places"].append(place)
    out = []
    for (d, para), rec in sorted(recs.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        ident = {}
        for p in rec["places"]:
            k = (p["matched_by"], p.get("unit_id") or (p.get("heading"), p.get("clause")))
            ident.setdefault(p["label"], set()).add(k)
        hows = {p["matched_by"] for p in rec["places"]}
        mixed = bool(set(rec["kinds"]) & CONTAINER_KINDS) and bool(set(rec["kinds"]) - CONTAINER_KINDS)
        if not rec["places"]:
            status, basis = "ambiguous", "no member of the forced groups matches on re-reading"
        elif "container_heading" in hows:
            heads = {k for ks in ident.values() for k in ks if k[0] == "container_heading"}
            if len(heads) == 1 and hows == {"container_heading"} and not mixed:
                status, basis = "heading_only", "one heading names it; the extent is the heading unit only"
            else:
                status, basis = "ambiguous", "several headings, or heading and paragraph matches, for one request"
        elif mixed:
            status, basis = "ambiguous", "asked as both a paragraph and a container; the kind is unclear"
        elif any(len(v) > 1 for v in ident.values()):
            status, basis = "ambiguous", "one label sits on several distinct headings or units"
        else:
            status, basis = "confirmed", "each label matched one place among this segment's eligible text"
        out.append({"document_id": d, "para": para, "kinds": rec["kinds"], "status": status, "basis": basis,
                    "groups": list(dict.fromkeys(rec["groups"])),
                    "places": sorted(rec["places"], key=lambda p: (p["entry_id"], p["label"] or "")),
                    "resolves_requested_reference": status == "confirmed",
                    "scope": "among the eligible text of this search only; nothing is claimed about "
                             "text outside it"})
    return out


def _resolution_of(card, resolutions):
    by = {(r["document_id"], r["para"]): r["status"] for r in resolutions}
    return [{"document_id": r["document_id"], "para": r["para"], "status": by[(r["document_id"], r["para"])]}
            for r in card["forced_reasons"] if r.get("reason") in MANDATORY_REASONS]


def retention_of(item_reasons, resolution):
    """`confirmed_provision` when one of the group's requested provisions is confirmed;
    `reference_candidate` when it is retained only for unresolved ones; `named_document_best`
    when only that rule keeps it; None when nothing obliges its retention."""
    if any(r["status"] == "confirmed" for r in resolution):
        return "confirmed_provision"
    if resolution:
        return "reference_candidate"
    if any(r.get("reason") == "named_document_best" for r in item_reasons):
        return "named_document_best"
    return None


def rank_pool(table, pool, user, max_length, scope=None):
    """The reranked records of one S5 pool, every group once, positions 1..n. `scope`: the text
    hashes that need a score (`scoring_scope`); None scores every group."""
    resolutions = reference_resolution(pool)
    recs = []
    for i, card in enumerate(pool):
        if scope is not None and card["text_hash"] not in scope:
            score = {"status": "not_scored", "basis": None, "logit": None,
                     "reason": NOT_SCORED_REASON, "detail": NOT_SCORED_DETAIL}
        else:
            score = score_group(table, card, user, max_length)
        recs.append({"text_hash": card["text_hash"], "pool_index": i, "origin": card["origin"],
                     "fused_rank": card["fused_rank"], "rrf_score": card["rrf_score"],
                     "dense_rank": card["dense_rank"], "dense_score": card["dense_score"],
                     "bm25_rank": card["bm25_rank"], "bm25_score": card["bm25_score"],
                     "forced_reasons": copy.deepcopy(card["forced_reasons"]),
                     "mandatory_reasons": _mandatory_reasons(card),
                     "members": [m["entry_id"] for m in card["members"]],
                     "document_ids": sorted({m["document_id"] for m in card["members"]}),
                     "stable_identity": min(m["entry_id"] for m in card["members"]),
                     "reference_resolution": _resolution_of(card, resolutions),
                     "score": score})
    for r in recs:
        r["mandatory"] = bool(r["mandatory_reasons"])
        r["retention"] = retention_of(r["mandatory_reasons"], r["reference_resolution"])
    scored = [r for r in recs if r["score"]["logit"] is not None]
    unscored = [r for r in recs if r["score"]["logit"] is None]
    scored.sort(key=lambda r: (-r["score"]["logit"], r["pool_index"], r["stable_identity"], r["text_hash"]))
    unscored.sort(key=lambda r: r["pool_index"])
    out = scored + unscored
    for p, r in enumerate(out, 1):
        r["rerank_position"] = p
    return out


def _role(status, doc_text):
    if status == "supported":
        return "applicable_rule"
    if status == "snapshot_gap":
        return "named_document_text_only" if doc_text else "not_supporting"
    return "not_supporting"


def overflow_card(data, h, members, cfg, first, last, source, rec):
    """A card for a requested overflow group, from the loaded entries: exact text, every member's
    identity, pieces and the validity interval covering the segment. S5's record is copied."""
    text = data.text_of[members[0]]
    out = []
    for m in members:
        e = data.by_id[m]
        if e.text != text or e.text_hash != h:
            raise RerankError(f"{m}: text differs inside overflow group {h[:12]}")
        iv = [i for i in e.window(cfg).intervals if i.covers(first)]
        if len(iv) != 1 or not iv[0].covers(last):
            raise RerankError(f"{m} is not eligible throughout {first}..{last}")
        doc = data.documents.get(e.document_id, {})
        out.append({"entry_id": m, "document_id": e.document_id, "chunk_id": e.chunk_id,
                    "shown_unit_id": e.shown_unit_id, "cited_units": list(e.cited_units),
                    "variant": e.variant.value, "corpus": e.corpus.value, "clause_ref": e.clause_ref,
                    "source_text_hash": e.source_text_hash,
                    "source_segments": [list(s) for s in e.source_segments],
                    "pieces": [{"unit_id": u, "source": list(a), "text": list(b)} for u, a, b in e.pieces()],
                    "included_provisions": list(e.included_provisions),
                    "cut": [c.to_dict() for c in e.cut],
                    "validity": {"config": cfg.value, "valid_from": iv[0].valid_from.isoformat(),
                                 "valid_until": iv[0].valid_until.isoformat() if iv[0].valid_until else None},
                    "document": {k: doc.get(k) for k in ("title", "rbi_ref", "dept_ref", "issue_date",
                                                         "url", "corpus")}})
    return {"text_hash": h, "text": text, "overflow_source": source, "overflow_record": copy.deepcopy(rec),
            "members": out, "source_quality": [], "source_defects": []}


def _occurrences(result):
    segs = [s for s in result["segments"] if s.get("search_key") and s["status"] in SEARCHED_STATUSES]
    pools = {k: len(v["ranking"]) for k, v in result["searches"].items()}
    return {"candidate_occurrences": sum(pools.get(s["search_key"], 0) for s in segs),
            "search_occurrences": sum(pools.values()),
            "segments_scored": len(segs), "distinct_searches_scored": len(pools),
            "segments_sharing_a_search": len(segs) - len({s["search_key"] for s in segs})}


class RerankRun:
    """One reranked question: the JSON result, its score table and the S5 input it came from."""

    def __init__(self, result, s5, table, data, scorer, config):
        self.result, self.s5, self.table, self.data = result, s5, table, data
        self.scorer, self.config = scorer, config

    def request_overflow(self, endpoint_role, segment_index, text_hashes, reason, scorer=None):
        """Score specific overflow groups of one validated segment, on request of a later stage.

        Only groups in that segment's own search's `named_overflow` or `fused_overflow` are
        accepted; their members are re-read from the loaded entries and checked eligible on the
        segment's first and last day with the existing eligibility rules. They are scored with
        the same scorer and this question's score table, and returned in a separate
        `requested_overflow` record: never given an ordinary rerank position, never added to
        ordinary, extended or mandatory evidence. This stage decides nothing about sufficiency.

        `scorer`: a reloaded scorer when the session released the one that ranked the pool; it
        must have the same fingerprint, so the score table stays valid."""
        if scorer is not None:
            if scorer.fingerprint != self.table.fingerprint:
                raise RerankError("a different scorer cannot extend this question's scores")
            self.table.scorer = self.scorer = scorer
        if getattr(self.table.scorer, "released", False):
            raise RerankError("the reranker was released; load it again and pass it as scorer")
        if not isinstance(reason, str) or not reason.strip():
            raise RerankError("an overflow request needs a reason")
        if self.result["state"] not in SCORED_STATES:
            raise RerankError(f"a {self.result['state']} result has no segment to expand")
        seg = next((s for s in self.result["segments"]
                    if s["endpoint_role"] == endpoint_role and s["segment_index"] == segment_index), None)
        if seg is None:
            raise RerankError(f"no segment {endpoint_role}[{segment_index}]")
        if seg["status"] not in SEARCHED_STATUSES or not seg["search_key"]:
            raise RerankError(f"segment {endpoint_role}[{segment_index}] was not searched")
        key = seg["search_key"]
        search = self.s5["searches"][key]
        allowed = {}
        for o in search["named_overflow"]:
            allowed.setdefault(o["text_hash"], ("named_overflow", o))
        for o in search["fused_overflow"]:
            allowed.setdefault(o["text_hash"], ("fused_overflow", o))
        hashes = list(dict.fromkeys(text_hashes))
        if not hashes:
            raise RerankError("an overflow request names no group")
        bad = [h for h in hashes if h not in allowed]
        if bad:
            raise RerankError(f"not overflow of this segment's search: {[h[:12] for h in bad]}")
        cfg = EligibilityConfig(self.s5["config"]["eligibility"])
        first, last = date.fromisoformat(seg["first"]), date.fromisoformat(seg["last"])
        elig = self.data.eligible(first, cfg)
        if elig != self.data.eligible(last, cfg) or eligible_key(elig) != key:
            raise RerankError("the loaded entries do not give this segment's eligible set")
        status = seg["status"]
        named = set(self.s5.get("named_documents", []))
        items = []
        for h in hashes:
            source, rec = allowed[h]
            members = sorted(e for e in elig if self.data.hash_of[e] == h)
            if not members:
                raise RerankError(f"overflow group {h[:12]} has no eligible member")
            if source == "named_overflow" and members != sorted(rec["members"]):
                raise RerankError(f"overflow group {h[:12]} members differ from S5's record")
            card = overflow_card(self.data, h, members, cfg, first, last, source, rec)
            sc = score_group(self.table, card, f"overflow:{key}", self.config.max_length)
            doc_text = sorted(d for d in {m["document_id"] for m in card["members"]} & named
                              if all(m["corpus"] == "withdrawn" for m in card["members"]
                                     if m["document_id"] == d))
            dt = doc_text if status == "snapshot_gap" else []
            items.append({"text_hash": h, "overflow_source": source, "score": sc,
                          "supports_applicable_rule": status == "supported",
                          "evidence_role": _role(status, bool(dt)), "document_text_support": dt,
                          "mandatory": False, "card": card})
        scored = sorted((i for i in items if i["score"]["logit"] is not None),
                        key=lambda i: (-i["score"]["logit"], hashes.index(i["text_hash"])))
        items = scored + [i for i in items if i["score"]["logit"] is None]
        for p, i in enumerate(items, 1):
            i["request_position"] = p
        req = {"request_id": len(self.result["overflow_requests"]) + 1,
               "endpoint_role": endpoint_role, "segment_index": segment_index, "search_key": key,
               "reason": reason, "requested": hashes, "groups": items,
               "ranking": "separate from the pool ranking; never an ordinary rerank position"}
        self.result["overflow_requests"].append(req)
        seg["requested_overflow"].append(req["request_id"])
        self.result["score_reuse"] = self.table.stats() | _occurrences(self.result)
        return req


class Reranker:
    def __init__(self, scorer, config):
        if scorer.max_length != config.max_length:
            raise RerankError(f"the scorer's max_length {scorer.max_length} is not the "
                              f"configured {config.max_length}")
        self.scorer, self.config = scorer, config

    def rerank(self, s5, data):
        """A `RerankRun` for one validated S5 result. `data` is the `search.SearchData` it came
        from; the S5 handoff check must pass on it first."""
        t0 = time.perf_counter()
        problems = handoff.check(s5, data)
        if problems:
            raise RerankError(f"the S5 handoff fails its check: {problems[:3]}")
        before = digest(s5)
        cfg = self.config
        table = ScoreTable(s5["question"], self.scorer)
        res = {"rerank_version": RERANK_VERSION, "s5_handoff_version": s5.get("handoff_version"),
               "state": s5["state"], "question": s5["question"], "s5_digest": before,
               "rerank_config": cfg.to_dict(), "scorer": self.scorer.describe(),
               "scorer_fingerprint": self.scorer.fingerprint, "order_rule": ORDER_RULE,
               "scoring_input": "exact question and exact SearchEntry text; nothing prepended",
               "score_meaning": "raw logit, relevance only; not a probability of answer "
                                "correctness; no threshold; never a legal-validity decision",
               "searches": {}, "segments": [], "overflow_requests": [], "limitations": [],
               "retrieval": s5}
        timings = {"handoff_check": time.perf_counter() - t0}
        if s5["state"] in SCORED_STATES:
            needed = []
            for ep in s5["endpoints"]:
                for s in ([] if ep.get("absent") else ep.get("segments", [])):
                    if s["status"] in SEARCHED_STATUSES and s.get("search_key") not in needed:
                        needed.append(s["search_key"])
            for key in needed:
                t = time.perf_counter()
                ev0, hit0 = table.evaluations, table.hits
                pool = s5["searches"][key]["pool"]
                scope = scoring_scope(s5, key)
                ranking = rank_pool(table, pool, key, cfg.max_length, scope)
                res["searches"][key] = {
                    "search_date": s5["searches"][key]["search_date"], "ranking": ranking,
                    "scored": sum(r["score"]["status"] == "scored" for r in ranking),
                    "scored_by_piece": sum(r["score"]["status"] == "scored_by_piece" for r in ranking),
                    "unscored": sum(r["score"]["status"] == "unscored" for r in ranking),
                    "not_scored": sum(r["score"]["status"] == "not_scored" for r in ranking),
                    "scoring_scope": ("every_pool_group" if scope is None else
                                      "snapshot_gap_named_document_evidence_only"),
                    "reference_resolution": reference_resolution(pool),
                    "model_evaluations": table.evaluations - ev0, "cache_hits": table.hits - hit0,
                    "seconds": time.perf_counter() - t}
        res["segments"] = self._segments(s5, res)
        if any(r["score"]["status"] in ("scored_by_piece", "unscored")
               for s in res["searches"].values() for r in s["ranking"]):
            res["limitations"].append({"code": "over_length_fallback_used",
                                       "detail": "some groups were scored by piece or left unscored "
                                                 "(see each score record); none was truncated"})
        if any(s["not_scored"] for s in res["searches"].values()):
            res["limitations"].append({"code": "snapshot_gap_context_not_scored",
                                       "detail": "snapshot-gap context groups were kept unscored in "
                                                 "S5 pool order: they support no applicable rule "
                                                 "(C61)"})
        if any(r["status"] != "confirmed" for s in res["searches"].values()
               for r in s["reference_resolution"]):
            res["limitations"].append({"code": "requested_reference_unresolved",
                                       "detail": "a requested provision matched several places, or "
                                                 "only an annex or chapter heading; its candidates "
                                                 "are retained as reference_candidate and none is "
                                                 "taken as the provision (C62)"})
        res["limitations"].append({"code": "source_quality_not_applied_here",
                                   "detail": "source_quality and source_defects are carried from S5 "
                                             "unchanged (empty); S6 annotation (src/retrieve/"
                                             "annotate.py) adds registry warnings in a separate layer"})
        res["score_reuse"] = table.stats() | _occurrences(res)
        timings["scoring"] = table.seconds
        timings["total"] = time.perf_counter() - t0
        res["timings"] = timings
        if digest(s5) != before:
            raise RerankError("the S5 result changed during reranking")
        return RerankRun(res, s5, table, data, self.scorer, cfg)

    def _segments(self, s5, res):
        cfg = self.config
        named = list(s5.get("named_documents", []))
        out = []
        for ep in s5.get("endpoints", []):
            if ep.get("absent"):
                continue
            for i, s in enumerate(ep.get("segments", [])):
                seg = {"endpoint_role": ep["role"], "segment_index": i, "first": s["first"],
                       "last": s["last"], "status": s["status"], "search_key": s.get("search_key"),
                       "reused_search_of": s.get("reused_search_of"),
                       "applicable_rule_support": s.get("applicable_rule_support"),
                       "ordinary_evidence": [], "extended_evidence": [], "mandatory_evidence": [],
                       "document_text_evidence": [], "context_evidence": [],
                       "named_document_remaining": {}, "requested_overflow": []}
                if "requested_date" in s:
                    seg["requested_date"] = s["requested_date"]
                    seg["verified_for_requested_date"] = s.get("verified_for_requested_date")
                key = s.get("search_key")
                if s["status"] not in SEARCHED_STATUSES or key not in res["searches"]:
                    seg["evidence_role"] = "none"
                    out.append(seg)
                    continue
                out.append(self._fill(seg, s, s5, res["searches"][key]["ranking"], named, cfg))
        return out

    @staticmethod
    def _fill(seg, s, s5, ranking, named, cfg):
        key = s["search_key"]
        status = s["status"]
        cards = {g["text_hash"]: g for g in s5["searches"][key]["pool"]}
        supporting = set(s.get("supporting_groups", []))
        doc_text = {}
        for d, hs in ((s.get("document_text_support") or {}).get("documents") or {}).items():
            for h in hs:
                doc_text.setdefault(h, []).append(int(d))
        listed = set()

        def item(r, band, pos, extra=()):
            reasons = copy.deepcopy(r["mandatory_reasons"]) + list(extra)
            dt = sorted(doc_text.get(r["text_hash"], [])) if status == "snapshot_gap" else []
            res_ = copy.deepcopy(r["reference_resolution"])
            ret = retention_of(reasons, res_)
            return {"text_hash": r["text_hash"], "search_key": key,
                    "rerank_position": r["rerank_position"], "band": band, "budget_position": pos,
                    "score": copy.deepcopy(r["score"]), "mandatory": bool(reasons),
                    "mandatory_reasons": reasons, "reference_resolution": res_, "retention": ret,
                    "resolves_requested_reference": ret == "confirmed_provision",
                    "supports_applicable_rule": r["text_hash"] in supporting,
                    "document_text_support": dt, "evidence_role": _role(status, bool(dt)),
                    "card": copy.deepcopy(cards[r["text_hash"]])}

        def budget(seq, ordinary, extended):
            for p, r in enumerate(seq[:cfg.extended_budget], 1):
                band = "ordinary" if p <= cfg.ordinary_budget else "extended"
                (ordinary if p <= cfg.ordinary_budget else extended).append(item(r, band, p))
                listed.add(r["text_hash"])

        if status == "supported":
            seg["evidence_role"] = "applicable_rule"
            budget(ranking, seg["ordinary_evidence"], seg["extended_evidence"])
        elif status == "snapshot_gap":
            seg["evidence_role"] = "named_document_text_only" if doc_text else "not_supporting"
            dt = seg["document_text_evidence"]
            cx = seg["context_evidence"]
            budget([r for r in ranking if r["text_hash"] in doc_text], dt, dt)
            budget([r for r in ranking if r["text_hash"] not in doc_text], cx, cx)
        else:
            seg["evidence_role"] = "not_supporting"
        for r in ranking:
            if r["mandatory"] and r["text_hash"] not in listed:
                seg["mandatory_evidence"].append(item(r, "mandatory", None))
                listed.add(r["text_hash"])
        for d in named:
            groups = [r for r in ranking if d in r["document_ids"]]
            if not groups:
                continue
            if not any(r["text_hash"] in listed for r in groups):
                best = groups[0]
                seg["mandatory_evidence"].append(item(best, "mandatory", None, [
                    {"reason": "named_document_best", "document_id": d,
                     "detail": "no group of this named document is in the budgeted lists; its best "
                               "reranked group is kept"}]))
                listed.add(best["text_hash"])
            rest = [r["text_hash"] for r in groups if r["text_hash"] not in listed]
            if rest:
                seg["named_document_remaining"][str(d)] = rest
        seg["mandatory_evidence"].sort(key=lambda x: x["rerank_position"])
        where = {x["text_hash"]: k for k in ("ordinary_evidence", "extended_evidence", "mandatory_evidence",
                                             "document_text_evidence", "context_evidence") for x in seg[k]}
        seg["requested_references"] = [
            {"document_id": rr["document_id"], "para": rr["para"], "status": rr["status"],
             "resolves_requested_reference": rr["resolves_requested_reference"],
             "candidates": [{"text_hash": h, "listed_in": where.get(h)} for h in rr["groups"]]}
            for rr in reference_resolution(s5["searches"][key]["pool"])]
        seg["overflow_available"] = {"named_overflow": len(s5["searches"][key]["named_overflow"]),
                                     "fused_overflow": len(s5["searches"][key]["fused_overflow"])}
        return seg
