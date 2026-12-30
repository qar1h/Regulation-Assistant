"""S8-A checker: every contract problem in an `s8-evidence-1` bundle, as strings. Empty = sound.

    check(bundle, result, ann, scope, cfg, expansion=None) == []
    check_generation_input(gi, bundle) == []

Invariants are checked one by one (so a negative test names what broke), then the bundle is
recomputed from its inputs with `evidence.prepare` and compared, timings aside.

1. version, input digests (result, annotation, expansion layer) and fingerprints;
2. ids: cards `E<n>`, citations `E<n>.<k>`, pieces `E<n>.<k>:p<j>`, records `X/R/W<n>`, unique;
3. each card's text and members are exactly its source card's (S5 pool, S7 list item or expansion
   card) in the same segment's own search; citations follow members in entry-id order; piece
   spans lie inside the text;
4. bands within budget; no text group twice in one segment; mandatory and expansion cards never
   count against a budget;
   4b. expansion: at most the approved requests per segment, groups per request and groups per
   question; a pool-remainder group keeps its S7 score and rerank position; nothing is rescored;
5. roles: applicable-rule evidence only in a supported segment; nothing in the snapshot gap
   supports an applicable rule; document-specific evidence only for a named document's text;
6. a requested reference is resolved only by a `confirmed` resolution; `reference_candidate`
   never resolves it;
7. a relationship record is `verified_relationship_evidence` only when both identities are
   endpoint-verified (`evidence.relationship_identity`, C63), never on resolving ids alone, and no
   citation presents an unverified pair as verified;
   excluded, relationship and withdrawal records never support an applicable rule;
8. scope: titles never establish scope; a `mismatch` rests on an explicit statement or a
   passage exclusion; scope findings carry `staleness: not_applicable`;
9. amendments: no masking, no pull-in, no document invalidated;
10. sufficiency: known status, `semantic_sufficiency: not_assessed`, not `ready` while a segment
    lacks supporting evidence;
11. full recomputation.
"""
import re

from src.retrieve.annotate import digest

from src.generate import evidence as EV
from src.generate.expansion import POOL_SOURCES
from src.generate import generation_input as GI
from src.generate import sufficiency as SU

CARD_ID = re.compile(r"^E\d+$")
CIT_ID = re.compile(r"^(E\d+)\.\d+$")
PIECE_ID = re.compile(r"^(E\d+\.\d+):p\d+$")


def _strip(b):
    return {k: v for k, v in b.items() if k != "timings"}


def _sources(result, kind, expansion):
    """(segment_id, band-or-list, text_hash) -> source card, for every card a bundle may hold."""
    s5 = result["retrieval"] if kind == "s7" else result
    out, pools = {}, {}
    for ep in s5.get("endpoints", []):
        if ep.get("absent"):
            continue
        for i, s in enumerate(ep.get("segments", [])):
            sid = f"{ep['role']}[{i}]"
            if s.get("search_key") in s5.get("searches", {}):
                pools[sid] = {c["text_hash"]: c for c in s5["searches"][s["search_key"]]["pool"]}
    if kind == "s7":
        for seg in result["segments"]:
            sid = f"{seg['endpoint_role']}[{seg['segment_index']}]"
            for name in ("ordinary_evidence", "extended_evidence", "mandatory_evidence",
                         "document_text_evidence", "context_evidence"):
                for x in seg.get(name, []):
                    out[(sid, x["text_hash"])] = x["card"]
            for rid in seg.get("requested_overflow", []):
                req = next(r for r in result["overflow_requests"] if r["request_id"] == rid)
                for g in req["groups"]:
                    out[(sid, g["text_hash"])] = g["card"]
    else:
        for sid, pool in pools.items():
            for h, c in pool.items():
                out[(sid, h)] = c
    for req in (expansion or {}).get("requests", []):
        sid = f"{req['endpoint_role']}[{req['segment_index']}]"
        for g in req["groups"]:
            out[(sid, g["text_hash"])] = (pools.get(sid, {}).get(g["text_hash"])
                                          if g["overflow_source"] in POOL_SOURCES else g["card"])
    return out


def _limits(bundle, result, kind, cfg, expansion):
    """4b: the approved expansion limits, and pool-remainder groups taken as ranked upstream."""
    bad = []
    reqs = {}
    for c in bundle["cards"]:
        r = c["ranking"]
        if c["band"] != "requested_expansion":
            continue
        reqs.setdefault(c["segment_id"], {}).setdefault((r.get("request_layer"), r["request_id"]), []).append(c)
    total = 0
    for sid, by in reqs.items():
        if len(by) > cfg.expansion_max_requests_per_segment:
            bad.append(f"4b: {sid} holds {len(by)} expansion requests; at most {cfg.expansion_max_requests_per_segment}")
        for k, cs in by.items():
            total += len(cs)
            if len(cs) > cfg.expansion_max_groups_per_request:
                bad.append(f"4b: request {k} of {sid} adds {len(cs)} groups; at most {cfg.expansion_max_groups_per_request}")
    if total > cfg.expansion_max_groups_per_question:
        bad.append(f"4b: {total} expansion groups in the question; at most {cfg.expansion_max_groups_per_question}")
    if kind == "s7":
        rk = {(k, r["text_hash"]): r for k, s in result["searches"].items() for r in s["ranking"]}
        for c in bundle["cards"]:
            r = c["ranking"]
            if c["band"] == "requested_expansion" and r["overflow_source"] in POOL_SOURCES:
                up = rk.get((c["search_key"], c["text_hash"]))
                if up is None or r["score"] != up["score"] or r["rerank_position"] != up["rerank_position"]:
                    bad.append(f"4b: {c['card_id']} pool-remainder score or position differs from S7's")
    for req in (expansion or {}).get("requests", []):
        if any(g.get("rescored") for g in req["groups"]):
            bad.append(f"4b: expansion request {req['request_id']} rescored a group")
    return bad


def check(bundle, result, ann, scope, cfg, expansion=None):
    bad = []
    if bundle.get("evidence_version") != EV.EVIDENCE_VERSION:
        return [f"evidence version {bundle.get('evidence_version')!r} is not {EV.EVIDENCE_VERSION}"]
    inp = bundle["inputs"]
    kind = inp["kind"]
    if inp["digest"] != digest(result):
        bad.append("1: the result differs from the one prepared")
    if inp["annotation_digest"] != digest(ann) or ann["input"]["digest"] != digest(result):
        bad.append("1: the annotation differs, or was made for another input")
    if inp["expansion_digest"] != (digest(expansion) if expansion is not None else None):
        bad.append("1: the expansion layer differs")
    fp = inp["fingerprints"]
    if fp["evidence_config"] != cfg.fingerprint or bundle["config"]["fingerprint"] != cfg.fingerprint:
        bad.append("1: evidence config fingerprint differs")
    if fp["scope_rules"] != scope.fingerprint:
        bad.append("1: scope rules fingerprint differs")
    if fp["graph"] != ann["graph"]["fingerprint"] or fp["registry"] != ann["registry"]["fingerprint"]:
        bad.append("1: graph or registry fingerprint differs from the annotation's")

    # 2 ids
    seen = set()
    for c in bundle["cards"]:
        if not CARD_ID.match(c["card_id"]):
            bad.append(f"2: bad card id {c['card_id']!r}")
        ids = [c["card_id"]] + [ci["citation_id"] for ci in c["citations"]] + \
              [p["piece_id"] for ci in c["citations"] for p in ci["pieces"]]
        for ci in c["citations"]:
            m = CIT_ID.match(ci["citation_id"])
            if not m or m[1] != c["card_id"]:
                bad.append(f"2: citation {ci['citation_id']!r} does not belong to {c['card_id']}")
            for p in ci["pieces"]:
                pm = PIECE_ID.match(p["piece_id"])
                if not pm or pm[1] != ci["citation_id"]:
                    bad.append(f"2: piece {p['piece_id']!r} does not belong to {ci['citation_id']}")
        for x in ids:
            if x in seen:
                bad.append(f"2: duplicate id {x}")
            seen.add(x)
    for name, pre in (("excluded_records", "X"), ("relationship_records", "R"), ("withdrawal_records", "W")):
        for r in bundle[name]:
            if not re.match(rf"^{pre}\d+$", r["record_id"]) or r["record_id"] in seen:
                bad.append(f"2: bad or duplicate record id {r['record_id']!r}")
            seen.add(r["record_id"])

    # 3 text and members
    src = _sources(result, kind, expansion)
    segs = {s["segment_id"]: s for s in bundle["segments"]}
    for c in bundle["cards"]:
        seg = segs.get(c["segment_id"])
        if seg is None:
            bad.append(f"3: {c['card_id']} names no segment of the bundle")
            continue
        if c["search_key"] != seg["search_key"]:
            bad.append(f"3: {c['card_id']} comes from another segment's search")
        s = src.get((c["segment_id"], c["text_hash"]))
        if s is None:
            bad.append(f"3: {c['card_id']} has no source card in its segment")
            continue
        if c["text"] != s["text"]:
            bad.append(f"3: {c['card_id']} text differs from its source card")
        want = sorted(m["entry_id"] for m in s["members"])
        if [ci["entry_id"] for ci in c["citations"]] != want:
            bad.append(f"3: {c['card_id']} citations are not its members in entry-id order")
        for ci in c["citations"]:
            for p in ci["pieces"]:
                a, b = p["text_span"]
                if not (0 <= a <= b <= len(c["text"])):
                    bad.append(f"3: piece {p['piece_id']} span lies outside the text")
            sm = next((m for m in s["members"] if m["entry_id"] == ci["entry_id"]), None)
            if sm is not None and ci["document_id"] != sm["document_id"]:
                bad.append(f"3: {ci['citation_id']} names another document than its member")

    # 4 bands
    for sid, seg in segs.items():
        mine = [c for c in bundle["cards"] if c["segment_id"] == sid]
        hs = [c["text_hash"] for c in mine]
        if len(hs) != len(set(hs)):
            bad.append(f"4: a text group is listed twice in {sid}")
        n = {b: sum(c["band"] == b for c in mine) for b in EV.BANDS}
        if n["ordinary"] > cfg.ordinary_budget or n["extended"] > cfg.extended_budget - cfg.ordinary_budget:
            bad.append(f"4: {sid} exceeds the ordinary or extended budget")
        if n["document_text"] > cfg.extended_budget:
            bad.append(f"4: {sid} exceeds the document-text budget")
        if n["context"] > (cfg.context_budget if kind == "s5" else cfg.extended_budget):
            bad.append(f"4: {sid} exceeds the context budget")
        for c in mine:
            if c["band"] not in EV.BANDS:
                bad.append(f"4: {c['card_id']} unknown band {c['band']!r}")
            if c["band"] in ("mandatory", "requested_expansion") and c["counts_against_budget"]:
                bad.append(f"4: {c['card_id']} is {c['band']} but counts against a budget")

        # 5 roles (4b, the expansion limits, follows the loop)
        for c in mine:
            if c["role"] not in EV.CARD_ROLES:
                bad.append(f"5: {c['card_id']} unknown role {c['role']!r}")
            if c["role"] == "applicable_rule_evidence" and seg["status"] != "supported":
                bad.append(f"5: {c['card_id']} is applicable-rule evidence in a {seg['status']} segment")
            if seg["status"] != "supported" and c["supports_applicable_rule"]:
                bad.append(f"5: {c['card_id']} supports an applicable rule in a {seg['status']} segment")
            if c["role"] == "document_specific_evidence" and (seg["status"] != "snapshot_gap" or not c["document_text_support"]):
                bad.append(f"5: {c['card_id']} is document-specific without a named document's text")
            # 6 references
            if c["resolves_requested_reference"] and not (
                    c["retention"] == "confirmed_provision" and any(r["status"] == "confirmed" for r in c["reference_resolution"])):
                bad.append(f"6: {c['card_id']} resolves a requested reference without a confirmed resolution")
            if c["retention"] == "reference_candidate" and c["resolves_requested_reference"]:
                bad.append(f"6: {c['card_id']} is a reference candidate presented as the provision")
            if c["retention"] == "reference_candidate" and c["band"] == "mandatory" and c["role"] != "ambiguous_reference_candidate":
                bad.append(f"6: {c['card_id']} retained only as a reference candidate without that role")
            # 8, 9
            for ci in c["citations"]:
                sc = ci["scope"]
                if sc["title_establishes_scope"]:
                    bad.append(f"8: {ci['citation_id']} lets a title establish scope")
                for q in sc["question_comparison"]:
                    if q["outcome"] not in SC_OUTCOMES:
                        bad.append(f"8: {ci['citation_id']} unknown scope outcome")
                    if q["outcome"] == "mismatch" and sc["source"] is None and sc["passage_exclusion"] is None:
                        bad.append(f"8: {ci['citation_id']} mismatch without an explicit statement")
                for a in ci["documented_amendments"]:
                    if a["masking"] != "none" or a["pull_in"] != "none" or a["invalidates_document"]:
                        bad.append(f"9: {ci['citation_id']} amendment masks, pulls in or invalidates")

    bad += _limits(bundle, result, kind, cfg, expansion)

    # 7 records
    rels = bundle["relationships"]
    for r in bundle["relationship_records"]:
        rec = rels.get(r["relationship_id"])
        both = bool(rec) and EV.relationship_identity(rec, bundle["documents"])["verified"]
        if (r["role"] == "verified_relationship_evidence") != both:
            bad.append(f"7: {r['record_id']} verification does not follow both endpoint-verified identities")
        if r["role"] == "verified_relationship_evidence" and rec and \
                rec["superseded"].get("identity") not in ("link_matches_document",) + EV.ENDPOINT_JOINED:
            bad.append(f"7: {r['record_id']} verified with superseded identity {rec['superseded'].get('identity')!r}")
    for c in bundle["cards"]:
        for ci in c["citations"]:
            for x in ci["relationships"]:
                rec = rels.get(x["relationship_id"])
                if x.get("pair_identity_verified") and not (rec and EV.relationship_identity(rec, bundle["documents"])["verified"]):
                    bad.append(f"7: {ci['citation_id']} presents {x['relationship_id']} as verified")
    for name in ("excluded_records", "relationship_records", "withdrawal_records"):
        for r in bundle[name]:
            if r["supports_applicable_rule"]:
                bad.append(f"7: {r['record_id']} supports an applicable rule")
    for r in bundle["excluded_records"]:
        if r["role"] != EV.EXCLUDED_ROLES.get(r["kind"]):
            bad.append(f"7: {r['record_id']} role does not follow its kind")

    # 10 sufficiency
    su = bundle["sufficiency"]
    if su["status"] not in SU.SUFFICIENCY_STATUSES:
        bad.append(f"10: unknown sufficiency status {su['status']!r}")
    if su["semantic_sufficiency"] != "not_assessed":
        bad.append("10: semantic sufficiency claimed at S8-A")
    if su["status"] == "ready_for_generation_assessment" and any(
            s["structural_status"] != "has_supporting_evidence" for s in su["segments"]):
        bad.append("10: ready while a segment lacks supporting evidence")
    for s in su["segments"]:
        for f in s["findings"]:
            if f["severity"] not in SU.SEVERITIES:
                bad.append(f"10: unknown severity {f['severity']!r}")
            if f["code"].startswith("institution_scope") and f.get("staleness") != "not_applicable":
                bad.append(f"10: {f['code']} is not marked as not staleness")

    # 11 recompute
    if not bad:
        try:
            again = EV.prepare(result, ann, scope, cfg, expansion)
        except EV.EvidenceError as e:
            return [f"11: recomputation failed: {e}"]
        if digest(_strip(again)) != digest(_strip(bundle)):
            bad.append("11: the bundle differs from its recomputation")
    return bad


SC_OUTCOMES = ("match", "mismatch", "overlap_not_established", "scope_not_established")


def _source_quality(gi, bundle, registry):
    """s8-generation-input-2: each carried warning is disclosed in full, on its own citations only."""
    bad = []
    blocks = gi.get("source_quality")
    if not isinstance(blocks, list):
        return ["source_quality channel missing"]
    carried = {}
    for c in bundle["cards"]:
        for ci in c["citations"]:
            for w in ci["source_quality_warnings"]:
                carried.setdefault(w["registry_id"], set()).add(ci["citation_id"])
    got = {b_["registry_id"]: b_ for b_ in blocks}
    if len(got) != len(blocks):
        bad.append("a source-quality disclosure appears twice")
    if set(got) != set(carried):
        bad.append(f"disclosures {sorted(got)} differ from the warnings carried {sorted(carried)}")
    on_sources = {s["citation_id"]: set(s["source_quality_warnings"]) for e in gi["evidence"] for s in e["sources"]}
    for rid, b_ in got.items():
        listed = {x["citation_id"] for x in b_.get("affected_citations", [])}
        if listed != carried.get(rid, set()):
            bad.append(f"{rid} lists citations {sorted(listed)}, but {sorted(carried.get(rid, set()))} carry it")
        if {c for c, ws in on_sources.items() if rid in ws} != carried.get(rid, set()):
            bad.append(f"{rid} is on other sources in the evidence channel than in the bundle")
        if b_.get("content_type") != "verified_source_quality_disclosure" or tuple(b_) != GI.SQ_ORDER:
            bad.append(f"{rid} is not a complete verified disclosure")
        if any(q.get("content_type") != "source_quotation" for q in b_.get("supporting_evidence", [])):
            bad.append(f"{rid} has a quotation not marked as source text")
        for k in ("description", "supporting_evidence", "interpretation"):
            if not b_.get(k):
                bad.append(f"{rid} carries no {k}: an id alone is not a disclosure")
    if registry is not None and not bad:
        try:
            want = GI.source_quality(bundle, registry)
        except GI.GenerationInputError as e:
            return bad + [f"source quality: {e}"]
        if want != blocks:
            bad.append("source-quality disclosures differ from the verified registry entries")
    return bad


def check_generation_input(gi, bundle, registry=None):
    bad = []
    if gi.get("generation_input_version") != GI.GENERATION_INPUT_VERSION:
        return [f"generation input version {gi.get('generation_input_version')!r}"]
    bad += _source_quality(gi, bundle, registry)
    if gi["bundle_digest"] != digest(_strip(bundle)):
        bad.append("the generation input names another bundle")
    if gi["boundary"] != EV.BOUNDARY:
        bad.append("the boundary statement is missing or changed")
    cards = {c["card_id"]: c for c in bundle["cards"]}
    for e in gi["evidence"]:
        c = cards.get(e["card_id"])
        if c is None or e["text"] != c["text"] or e["content_type"] != "source_text":
            bad.append(f"evidence {e['card_id']} is not its card's exact text")
    ids = set()
    for c in bundle["cards"]:
        ids.add(c["card_id"])
        for ci in c["citations"]:
            ids.add(ci["citation_id"])
            ids.update(p["piece_id"] for p in ci["pieces"])
    for name in ("excluded_records", "relationship_records", "withdrawal_records"):
        ids.update(r["record_id"] for r in bundle[name])
    for x in gi["constraints"]["allowed_citation_ids"]:
        if x not in ids:
            bad.append(f"allowed id {x} does not resolve")
    import json
    other = json.dumps({k: gi[k] for k in ("task", "constraints", "records")}, ensure_ascii=False)
    for e in gi["evidence"]:
        t = e["text"].strip()
        if len(t) >= 40 and t[:200] in other:
            bad.append(f"evidence text of {e['card_id']} appears outside the evidence channel")
    rels = bundle["relationships"]
    for r in gi["records"]:
        if r.get("role") == "verified_relationship_evidence":
            rec = rels.get(r["relationship_id"])
            if not (rec and EV.relationship_identity(rec, bundle["documents"])["verified"]) or not r.get("pair_identity_verified"):
                bad.append(f"{r['record_id']} is a verified relationship without endpoint-verified identities (C63)")
    for e in gi["evidence"]:
        for s in e["sources"]:
            if "text" in s:
                bad.append(f"{s['citation_id']} carries source text in its metadata")
    return bad
