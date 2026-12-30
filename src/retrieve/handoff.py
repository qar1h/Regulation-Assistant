"""The S5 to S6 handoff: what `search.Retriever.retrieve` returns, and the checks it must pass.

Stage S5 of `data/notes/phase5_architecture_plan.md`. Version `search.HANDOFF_VERSION`. The result
is a JSON-ready dict, so it can be traced and stored as is (plan §8).

## Top level

| field | meaning |
|---|---|
| `state` | `retrieved`, `unsupported_only` (every segment is after the snapshot or in the future), `undated` (no date to filter on), `needs_clarification`, `invalid_input` |
| `question`, `reference_date`, `ui_date`, `ui_conflict` | as asked |
| `parse` | the S3 parse, unchanged: intent candidates, date basis, temporal mentions with roles, date limits, references, provisions, institutions, ambiguities, S3's own segmentation |
| `plan` | `QueryPlan.to_dict()`: intent, date source, as_of or window, comparison with its provenance (`to_implied_present`, `to_snapshot_bound`, `to_requested_date`), limits, issues, named documents and paragraphs |
| `config` | eligibility configuration (and whether it is a labelled sensitivity one), fusion and BM25 parameters |
| `embedding` | the query embedding configuration and its fingerprint |
| `query_tokens` | the BM25 query tokens |
| `institution_hints`, `explicit_references` | carried; hints never exclude |
| `endpoints` | one per requested date, period or comparison side (below) |
| `searches` | one per distinct eligible set, keyed by `search_key` |
| `relationship_evidence` | per named document: withdrawal, replacement, and consolidation or amendment evidence, kept apart |
| `document_candidates` | `undated` only: title keyword candidates, none chosen |
| `limitations` | result-wide limitations |
| `refusal` | why nothing was retrieved (`needs_clarification`, `invalid_input`) |

## Endpoint

`role` (`as_of`, `compare_from`, `compare_to`), `requested` (`start`, `end`, `granularity`: the
whole period, never collapsed), `provenance` (`date_source`, and `implied_present`,
`snapshot_bound` with `requested_date`, with a note), or `absent: true` for the side an open-ended
comparison did not give. `segments` cover `requested` exactly, consecutive and gap-free.

## Segment

`first`, `last`, `days`, `status` (`supported`, `snapshot_gap`, `after_snapshot`, `future`,
`before_corpus`), `searched`, `search_key`, `eligible_entries`, `reused_search_of`,
`applicable_rule_support` (`all` for `supported`, else `none`), `supporting_groups` (text hashes
of pool groups that may support an applicable-rule claim in this segment: the whole pool when
`supported`, always empty otherwise), for `snapshot_gap` `document_text_support` (a named,
eligible, withdrawn-corpus document's own groups: what that document provided, never the
general or complete position; D17 as narrowed in C55), `coexisting_editions`,
`limitations`, `excluded_evidence` (separate; see `excluded.py`), and for a snapshot-bound side
`requested_date` with `verified_for_requested_date: false`.

## Search (`searches[search_key]`)

- `dense`, `bm25`: the selected groups (rank, score, stable key, every eligible member, the members
  the method returned and those recovered), total groups, candidates, whether exhausted, the
  boundary tie set, and the dense fetch log or the BM25 statistics. `bm25.no_match` is true when
  no eligible entry holds a query token.
- `fused`: the 30 fused groups with dense and BM25 ranks, scores and RRF contributions.
  `fused_overflow`: fused groups beyond 30, kept.
- `forced`: groups added for a named document, paragraph or annex heading, with reasons
  (`named_document` with `named_order` and `position_in_document`; `named_paragraph`;
  `named_container` with `extent: heading_unit_only`). `named`: what happened to each named
  document and provision: `eligible`, `named_not_eligible`, `named_provision_not_eligible`,
  `named_provision_cut` (the parent text stays, the span never), `named_paragraph_not_matched`
  or `container_location_unresolved` (unresolved, never a finding of absence).
  `named_overflow`: a named document's other eligible groups, in relevance order, with ranks and
  members.
- `pool`: what S6 reranks. One card per group: the exact `SearchEntry` text (never rebuilt from a
  chunk), `origin` (`fused` or `forced`), ranks, scores, contributions (null for a forced group:
  no score is invented), `forced_reasons`, `recovered_members`, `source_quality` and
  `source_defects` (empty until S6 builds the registry), and every member: entry, document,
  chunk, shown and cited units, variant, corpus, clause reference, source hash, source segments
  and `pieces` (combined-provision boundaries kept), included and cut provisions with reasons,
  the validity interval that covers the segment, each cited unit's start date, status, source,
  mutability, boundary confidence and window end, and the document's identity.

S6 receives the pool per segment; it may ask for `named_overflow` or `fused_overflow` groups by
text hash, which are eligible for the segment and never already pooled. It must never take a
group from another segment's search for this one. A cross-encoder score may be reused for an
identical (question, text) pair across segments only with the same model and inputs, and never
carries eligibility, provenance, members or support status across (plan, S6 item 5).
"""
from datetime import date, timedelta

from src.retrieve.contracts import EligibilityConfig
from src.retrieve.search import eligible_key

STATES = {"retrieved", "unsupported_only", "undated", "needs_clarification", "invalid_input"}
STATUSES = {"supported", "snapshot_gap", "after_snapshot", "future", "before_corpus"}


def check(result, data, rrf_k=None):
    """Every contract problem in `result`, as strings. Empty means the result is sound.
    `data` is the `search.SearchData` the result was made from."""
    bad = []
    st = result.get("state")
    if st not in STATES:
        return [f"unknown state {st!r}"]
    if st in ("needs_clarification", "invalid_input"):
        if result.get("searches") or result.get("endpoints"):
            bad.append("an unretrievable question was searched")
        return bad
    if st in ("unsupported_only", "undated") and result.get("searches"):
        bad.append(f"a {st} result carries a candidate pool")
    cfg = EligibilityConfig(result["config"]["eligibility"])
    fusion = result["config"]["fusion"]
    k = rrf_k or fusion["rrf_k"]
    excluded_units = set()
    for ep in result["endpoints"]:
        if ep.get("absent"):
            continue
        req = ep["requested"]
        segs = ep.get("segments", [])
        if not segs:
            bad.append(f"{ep['role']}: no segments")
            continue
        if segs[0]["first"] != req["start"] or segs[-1]["last"] != req["end"]:
            bad.append(f"{ep['role']}: segments do not cover {req['start']}..{req['end']}")
        for a, b in zip(segs, segs[1:]):
            if date.fromisoformat(b["first"]) != date.fromisoformat(a["last"]) + timedelta(days=1):
                bad.append(f"{ep['role']}: gap or overlap between {a['last']} and {b['first']}")
        for s in segs:
            if s["status"] not in STATUSES:
                bad.append(f"unknown segment status {s['status']}")
            if s["status"] in ("after_snapshot", "future"):
                if s.get("searched") or s.get("search_key") or s.get("supporting_groups"):
                    bad.append(f"{s['first']}: an unsupported segment was searched or supports")
                continue
            first, last = date.fromisoformat(s["first"]), date.fromisoformat(s["last"])
            elig = data.eligible(first, cfg)
            if elig != data.eligible(last, cfg):
                bad.append(f"{s['first']}..{s['last']}: eligible set changes inside the segment")
            if s.get("search_key") != eligible_key(elig):
                bad.append(f"{s['first']}: search_key is not this segment's eligible set")
                continue
            search = result["searches"].get(s["search_key"])
            if search is None:
                bad.append(f"{s['first']}: missing search")
                continue
            bad += _check_search(search, elig, data, k, fusion, s["first"], result)
            pool = {g["text_hash"]: g for g in search["pool"]}
            for h in s.get("supporting_groups", []):
                if h not in pool:
                    bad.append(f"{s['first']}: supporting group {h[:12]} is not in the pool")
            if ep.get("snapshot_bound") and s.get("requested_date") is None:
                bad.append(f"{s['first']}: a snapshot-bound segment lost its requested date")
            want = {"supported": "all", "snapshot_gap": "none", "before_corpus": "none"}[s["status"]]
            if s.get("applicable_rule_support") != want:
                bad.append(f"{s['first']}: {s['status']} segment has applicable_rule_support "
                           f"{s.get('applicable_rule_support')!r}, not {want!r}")
            if s["status"] == "supported" and set(s.get("supporting_groups", [])) != set(pool):
                bad.append(f"{s['first']}: a supported segment's supporting groups are not its pool")
            if s["status"] == "snapshot_gap":
                if s.get("supporting_groups"):
                    bad.append(f"{s['first']}: a gap segment supports a general rule")
                named = set(result.get("named_documents", []))
                dts = (s.get("document_text_support") or {}).get("documents", {})
                for d, hs in dts.items():
                    if int(d) not in named:
                        bad.append(f"{s['first']}: gap document support for unnamed document {d}")
                    for h in hs:
                        g = pool.get(h)
                        if g is None:
                            bad.append(f"{s['first']}: gap document group {h[:12]} not in the pool")
                            continue
                        if not any(m["document_id"] == int(d) and m["corpus"] == "withdrawn"
                                   for m in g["members"]):
                            bad.append(f"{s['first']}: gap document group {h[:12]} is not that "
                                       "withdrawn-corpus document's text")
            if s["status"] == "before_corpus" and s.get("supporting_groups"):
                bad.append(f"{s['first']}: before the corpus nothing supports")
            ex = s.get("excluded_evidence") or {}
            ids = {u["unit_id"] for u in ex.get("keyword_matches", [])}
            for nd in ex.get("named_documents", []):
                ids |= {u["unit_id"] for u in nd.get("matching_excluded_units", [])}
            for npar in ex.get("named_paragraphs", []):
                ids |= {u["unit_id"] for u in npar.get("excluded_units", [])}
            for u in list(ex.get("keyword_matches", [])):
                if u.get("supports_applicable_rule") is not False:
                    bad.append(f"{u['unit_id']}: excluded evidence claims applicable-rule support")
            cited = {c for g in search["pool"] for m in g["members"] for c in m["cited_units"]}
            shown = {m["shown_unit_id"] for g in search["pool"] for m in g["members"]}
            leaked = ids & (cited | shown)
            if leaked:
                bad.append(f"{s['first']}: excluded units in the pool: {sorted(leaked)[:3]}")
            # An excluded provision span must be cut out of any pooled text of its chunk.
            spans = [u for npar in ex.get("named_paragraphs", []) for u in npar.get("excluded_units", [])
                     if u.get("unit_kind") == "provision_span"]
            for u in spans:
                for g in search["pool"]:
                    for m in g["members"]:
                        if u["chunk_id"] in m["cited_units"] and u["unit_id"] not in {
                                c["unit_id"] for c in m["cut"]}:
                            bad.append(f"{s['first']}: excluded span {u['unit_id']} is inside pooled "
                                       f"text {m['entry_id']}")
            excluded_units |= ids
    return bad


REASONS = {"named_document", "named_paragraph", "named_container"}


def _check_search(search, elig, data, k, fusion, where, result=None):
    bad = []
    named_docs = set((result or {}).get("named_documents", []))
    named_paras = {(p["document_id"], p["para"]) for p in (result or {}).get("named_paragraphs", [])}
    by_hash = {}
    for e in elig:
        by_hash.setdefault(data.hash_of[e], set()).add(e)
    for method in ("dense", "bm25"):
        for g in search[method]["selected"]:
            if set(g["members"]) != by_hash.get(g["text_hash"], set()):
                bad.append(f"{where} {method}: group {g['text_hash'][:12]} does not hold exactly "
                           "its eligible members")
            for m in g["members"]:
                if m not in elig:
                    bad.append(f"{where} {method}: {m} is not eligible")
    for f in search["fused"]:
        want = 0.0
        if f["dense_rank"] is not None:
            want += fusion["dense_weight"] / (k + f["dense_rank"])
        if f["bm25_rank"] is not None:
            want += fusion["bm25_weight"] / (k + f["bm25_rank"])
        if abs(want - f["rrf_score"]) > 1e-12:
            bad.append(f"{where}: fused score of {f['text_hash'][:12]} is not its RRF")
    ranks = [f["fused_rank"] for f in search["fused"]]
    if ranks != list(range(1, len(ranks) + 1)):
        bad.append(f"{where}: fused ranks are not 1..n")
    for g in search["pool"]:
        members = {m["entry_id"] for m in g["members"]}
        if members != by_hash.get(g["text_hash"], set()):
            bad.append(f"{where}: pool group {g['text_hash'][:12]} lacks eligible members")
        for m in g["members"]:
            eid = m["entry_id"]
            if eid not in elig:
                bad.append(f"{where}: pool member {eid} is not eligible")
            if data.text_of.get(eid) != g["text"]:
                bad.append(f"{where}: pool text differs from entry {eid}'s SearchEntry text")
        if any(m.get("entry_id") and data.hash_of.get(m["entry_id"]) != g["text_hash"]
               for m in g["members"]):
            bad.append(f"{where}: pool group {g['text_hash'][:12]} holds a member of another text")
        if g["origin"] == "forced" and g["rrf_score"] is not None:
            bad.append(f"{where}: a forced group carries a fused score")
        if g["origin"] == "forced" and not g["forced_reasons"]:
            bad.append(f"{where}: a forced group without a reason")
        docs = {m["document_id"] for m in g["members"]}
        for r in g["forced_reasons"]:
            if r.get("reason") not in REASONS:
                bad.append(f"{where}: unknown forced reason {r.get('reason')!r}")
            if r.get("document_id") not in docs:
                bad.append(f"{where}: forced reason names document {r.get('document_id')} that the "
                           "group does not hold")
            if result is not None and r.get("reason") == "named_document" and r["document_id"] not in named_docs:
                bad.append(f"{where}: forced for document {r['document_id']}, which the plan does not name")
            if result is not None and r.get("reason") in ("named_paragraph", "named_container") and \
                    (r["document_id"], r.get("para")) not in named_paras:
                bad.append(f"{where}: forced for a provision the plan does not name")
        for m in g["members"]:
            n = len(g["text"])
            last_end = 0
            for pc in m.get("pieces", []):
                a, b = pc["text"]
                if not (last_end <= a < b <= n):
                    bad.append(f"{where}: {m['entry_id']} piece boundaries are not ordered and inside the text")
                last_end = b
                if pc["unit_id"] not in m["cited_units"]:
                    bad.append(f"{where}: {m['entry_id']} piece of uncited unit {pc['unit_id']}")
            v = m.get("validity") or {}
            sd = search.get("search_date")
            if sd and not (v.get("valid_from") and v["valid_from"] <= sd
                           and (v.get("valid_until") is None or sd < v["valid_until"])):
                bad.append(f"{where}: {m['entry_id']} validity does not cover the search date")
        if not (isinstance(g.get("source_quality"), list) and isinstance(g.get("source_defects"), list)):
            bad.append(f"{where}: pool group cannot take source-quality annotations")
    pooled = {g["text_hash"] for g in search["pool"]}
    for name in ("named_overflow", "fused_overflow"):
        for o in search.get(name, []):
            h = o["text_hash"]
            if h in pooled:
                bad.append(f"{where}: {name} group {h[:12]} is also in the pool")
            if h not in by_hash:
                bad.append(f"{where}: {name} group {h[:12]} has no eligible member")
            elif name == "named_overflow" and set(o["members"]) != by_hash[h]:
                bad.append(f"{where}: {name} group {h[:12]} does not hold exactly its eligible members")
            if name == "named_overflow" and not any(data.by_id[x].document_id == o["document_id"]
                                                    for x in by_hash.get(h, ())):
                bad.append(f"{where}: named_overflow group {h[:12]} is not of document {o['document_id']}")
    return bad
