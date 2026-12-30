"""S8-A: preliminary STRUCTURAL sufficiency of an evidence bundle (part of `s8-evidence-1`).

Structure only. It asks whether evidence of the kind a request needs exists for each requested
segment, and records every structural limitation it can see. It never reads an evidence text to
decide whether it answers the question (no entailment engine), applies no score threshold, and
never refuses on its own: `refusal_code_candidate` names the dataset refusal code a finding
would map to, for the answer stage to weigh. `semantic_sufficiency` is always `not_assessed`.

Overall status, first match wins:

| status | when |
|---|---|
| `invalid_input` | S5 state `invalid_input` |
| `clarification_required` | S5 state `needs_clarification` |
| `unsupported_request` | S5 state `unsupported_only`: no requested segment is one the corpus speaks for |
| `relationship_only_undated` | S5 state `undated`: relationship and document evidence only |
| `no_structural_evidence` | no segment holds a card that may support its kind of claim |
| `partially_available` | some requested segment lacks such a card, or a finding limits a part (`blocks_part`) |
| `ready_for_generation_assessment` | every requested segment holds such a card and no finding blocks a part |

`ready_for_generation_assessment` is not "sufficient": it means the generation stage may assess
the evidence. A partial answer stays possible whenever any part is available
(`partial_answer_possible`). Findings carry `severity`: `blocks_part` (one segment or one
requested item cannot be answered from the evidence), `limits_answer` (it can, with a stated
limitation) or `informational`.
"""
import collections

SUFFICIENCY_STATUSES = ("invalid_input", "clarification_required", "unsupported_request",
                        "relationship_only_undated", "no_structural_evidence", "partially_available",
                        "ready_for_generation_assessment")
SEVERITIES = ("blocks_part", "limits_answer", "informational")
SUPPORTING_ROLES = ("applicable_rule_evidence", "document_specific_evidence")
NOTE_FINDINGS = {
    "named_paragraph_not_matched": ("requested_provision_not_matched", None),
    "container_location_unresolved": ("requested_container_location_unresolved", None),
    "named_provision_cut": ("requested_provision_excluded_here", None),
    "named_provision_not_eligible": ("requested_provision_excluded_here", None),
    "named_not_eligible": ("requested_document_not_eligible", None),
}
EXCLUDED_CODE = {"text_unavailable": "earlier_text_not_held", "start_unknown": "effective_date_unknown",
                 "not_yet": None, "legal_end": None}


def _f(code, severity, scope, detail, refusal=None, retrieval=False, partial=True, **extra):
    return {"code": code, "severity": severity, "scope": scope, "detail": detail,
            "refusal_code_candidate": refusal, "resolvable_by_retrieval": retrieval,
            "partial_answer_possible": partial, **extra}


def _segment(seg, cards, excluded, bundle):
    sid = seg["segment_id"]
    mine = [c for c in cards if c["segment_id"] == sid]
    support = [c for c in mine if c["role"] in SUPPORTING_ROLES]
    found = []
    st = seg["status"]
    if st in ("after_snapshot", "future"):
        found.append(_f(f"segment_{st}", "blocks_part", sid,
                        f"{seg['first']}..{seg['last']} is after the {'reference date' if st == 'future' else 'snapshot'}: "
                        "the corpus cannot speak for it", partial=False))
    elif st == "before_corpus":
        found.append(_f("segment_before_corpus", "blocks_part", sid,
                        "before the earliest start held", "earlier_text_not_held", partial=False))
    elif st == "snapshot_gap":
        found.append(_f("snapshot_gap_no_general_rule", "blocks_part", sid,
                        "no general applicable rule is supported in the snapshot gap; only a named "
                        "document's own text may be stated", "snapshot_gap",
                        partial=bool(support)))
    elif not support:
        found.append(_f("no_applicable_rule_evidence", "blocks_part", sid,
                        "the segment was searched and holds no listed applicable-rule group", partial=False,
                        retrieval=bool((seg.get("overflow_available") or {}).get("fused_overflow"))))
    if seg.get("verified_for_requested_date") is False:
        found.append(_f("snapshot_bound_not_verified", "limits_answer", sid,
                        f"asked for {seg.get('requested_date')}; searched at the snapshot, not verified for that day"))
    for rr in seg.get("requested_references", []):
        if rr["status"] == "ambiguous":
            found.append(_f("requested_reference_ambiguous", "blocks_part", sid,
                            f"paragraph {rr['para']} of {rr['document_id']} matches several places; every "
                            "candidate is kept and none is the requested provision", None,
                            document_id=rr["document_id"], para=rr["para"],
                            candidates=[x["card_id"] for x in rr["candidates"]]))
        elif rr["status"] == "heading_only":
            found.append(_f("requested_reference_heading_only", "blocks_part", sid,
                            f"{rr['para']} of {rr['document_id']} matched by its heading only; its contents "
                            "are not located", document_id=rr["document_id"], para=rr["para"],
                            candidates=[x["card_id"] for x in rr["candidates"]]))
    ended = {r["document_id"] for r in bundle["withdrawal_records"]} | {
        x["document_id"] for x in excluded if x["segment_id"] == sid and x["kind"] == "legal_end"}
    for note in seg.get("named_notes", []):
        code = NOTE_FINDINGS.get(note.get("status"))
        if code:
            d = note.get("document_id")
            # A named document that is not eligible because it had ended: its own text cannot state
            # the rule of the date, but its withdrawal or legal-end records may answer whether it
            # still applied. Only that limits the answer instead of blocking the part.
            sev = "limits_answer" if code[0] == "requested_document_not_eligible" and d in ended else "blocks_part"
            extra = {"answerable_from": ["withdrawal_records", "excluded_records(legal_end)"]} if sev == "limits_answer" else {}
            found.append(_f(code[0], sev, sid, note.get("detail", ""), code[1],
                            document_id=d, para=note.get("para"), **extra))
    named = set(bundle["request"]["named_documents"])
    by_doc_kind = collections.defaultdict(set)
    for x in excluded:
        if x["segment_id"] == sid:
            by_doc_kind[x["document_id"]].add(x["kind"])
            if x["decision_reason"] == "content_incomplete":
                by_doc_kind[x["document_id"]].add("content_incomplete")
    for d in sorted(named):
        ks = by_doc_kind.get(d, set())
        if "content_incomplete" in ks:
            found.append(_f("named_document_text_only_in_pdf", "blocks_part", sid,
                            "the named document's rules are only in a PDF; its page text is not the document",
                            "text_only_in_pdf", document_id=d))
        for k in sorted(ks - {"content_incomplete"}):
            if EXCLUDED_CODE.get(k):
                found.append(_f(f"named_document_units_{k}", "limits_answer", sid,
                                "some units of the named document are excluded here: " + k,
                                EXCLUDED_CODE[k], document_id=d))
    cits = [ci for c in support for ci in c["citations"]]
    unest = [c["card_id"] for c in support
             if c["citations"] and all(ci["units"] is not None and ci["units"] and
                                       not any(u["established"] for u in ci["units"]) for ci in c["citations"])]
    if unest:
        found.append(_f("start_dates_not_established", "limits_answer", sid,
                        "the start dates of these cards are assumed, restated or unknown, not stated by the source",
                        cards=unest))
    unknown = [c["card_id"] for c in support if any(ci["units"] is None for ci in c["citations"])]
    if unknown:
        found.append(_f("start_dates_unknown_for_expansion", "limits_answer", sid,
                        "expansion cards carry no unit dates", cards=unknown))
    qc = bundle["request"]["institutions"]
    if qc and support:
        outcomes = collections.Counter(q["outcome"] for ci in cits for q in ci["scope"]["question_comparison"])
        if outcomes and outcomes.get("match", 0) == 0:
            found.append(_f("institution_scope_not_established_for_any_card", "limits_answer", sid,
                            "no supporting card's applicability statement names the question's institution "
                            "category", outcomes=dict(sorted(outcomes.items())), staleness="not_applicable"))
        mm = sorted({c["card_id"] for c in support for ci in c["citations"]
                     if any(q["outcome"] == "mismatch" for q in ci["scope"]["question_comparison"])})
        if mm:
            found.append(_f("institution_scope_mismatch", "limits_answer", sid,
                            "these cards' own applicability statements name other institution categories; a rule "
                            "for another company group is not an earlier rule (F16) and is not staleness",
                            cards=mm, staleness="not_applicable"))
    am = sorted({c["card_id"] for c in mine for ci in c["citations"] if ci["documented_amendments"]})
    if am:
        found.append(_f("documented_amendment_not_located", "limits_answer", sid,
                        "an amendment of the cited document is documented; whether it changed the passage "
                        "is not established (no masking, no pull-in)", cards=am))
    sq = sorted({c["card_id"] for c in mine for ci in c["citations"] if ci["source_quality_warnings"]})
    if sq:
        found.append(_f("source_quality_warning", "limits_answer", sid,
                        "a verified source defect is recorded for a cited source identity (S6 registry)", cards=sq))
    eds = [e for e in seg.get("coexisting_editions", []) if not e["closure_between_editions"]]
    if eds:
        found.append(_f("coexisting_editions_order_not_established", "limits_answer", sid,
                        "eligible documents share a title; which replaced which is not established",
                        groups=[e["group"] for e in eds]))
    cand = [c["card_id"] for c in mine if c["role"] == "ambiguous_reference_candidate"]
    if cand:
        found.append(_f("reference_candidates_retained", "informational", sid,
                        "groups retained for unresolved requested provisions; none presented as the provision",
                        cards=cand))
    ov = seg.get("overflow_available") or {}
    if any(ov.values()):
        found.append(_f("expansion_available", "informational", sid,
                        "further eligible groups exist in this search's overflow or named remainder",
                        retrieval=True, available=dict(ov)))
    if st in ("supported", "snapshot_gap"):
        structural = "has_supporting_evidence" if support else "no_supporting_evidence"
    else:
        structural = "not_supported_by_corpus"
    return {"segment_id": sid, "first": seg["first"], "last": seg["last"], "days": seg.get("days"),
            "status": st, "structural_status": structural, "supporting_cards": [c["card_id"] for c in support],
            "findings": found}


def _period(bundle, segs):
    out = []
    for ep in bundle["request"]["endpoints"]:
        if ep.get("absent"):
            out.append({"endpoint_role": ep["role"], "absent": True, "coverage": "side_absent_open_ended"})
            continue
        mine = [s for s in segs if s["segment_id"].startswith(ep["role"] + "[")]
        days = collections.Counter()
        for s in mine:
            days[s["structural_status"]] += s["days"] or 0
        total = sum(days.values())
        cov = days["has_supporting_evidence"]
        out.append({"endpoint_role": ep["role"], "requested": ep.get("requested"), "segments": len(mine),
                    "days": total, "days_by_structural_status": dict(sorted(days.items())),
                    "coverage": ("complete" if total and cov == total else "partial" if cov else "none"),
                    "note": "days with supporting evidence of the segment's kind; not a claim that the "
                            "evidence answers the question"})
    return out


def _comparison(bundle, periods):
    c = bundle["request"].get("compare")
    if not c:
        return None
    if c.get("anchor") == "documents":
        return {"anchor": "documents", "state": "document_comparison_undated",
                "documents": bundle["request"]["named_documents"],
                "detail": "a comparison of two documents; dates may be unknown and no eligible-rule search is run"}
    sides = {p["endpoint_role"]: p for p in periods if p["endpoint_role"] in ("compare_from", "compare_to")}
    have = [r for r, p in sides.items() if p.get("coverage") in ("complete", "partial")]
    absent = [r for r, p in sides.items() if p.get("absent")]
    state = ("side_absent_open_ended" if absent else "both_sides_available" if len(have) == 2 else
             "one_side_available" if have else "neither_side_available")
    return {"anchor": "dates", "state": state, "sides": {r: p.get("coverage") for r, p in sides.items()},
            "detail": "old and new values must each come from their own side's evidence"}


def assess(bundle, s5):
    state = bundle["request"]["state"]
    if state in ("invalid_input", "needs_clarification"):
        status = "invalid_input" if state == "invalid_input" else "clarification_required"
        return {"status": status, "semantic_sufficiency": "not_assessed", "partial_answer_possible": False,
                "segments": [], "findings": [_f(status, "blocks_part", "request", bundle["request"].get("refusal") or "",
                                                partial=False)],
                "period_coverage": [], "comparison": None}
    segs = [_segment(s, bundle["cards"], bundle["excluded_records"], bundle) for s in bundle["segments"]]
    findings = [f for s in segs for f in s["findings"]]
    req = bundle["request"]
    if req.get("wants_official_link"):
        off = bundle.get("official_relationship_request") or {}
        for d in off.get("documents", []):
            if not d["relationships_in_records"]:
                findings.append(_f("no_official_mapping_in_records", "blocks_part", "request",
                                   d["statement"], "no_official_mapping", document_id=d["document_id"]))
    unv = [r["record_id"] for r in bundle["relationship_records"] if r["role"] == "relationship_identity_unverified"]
    if unv:
        findings.append(_f("relationship_identity_unverified", "limits_answer", "request",
                           "one identity of these relationships is unresolved (C63); they are not stated as "
                           "relationships between corpus documents", "ambiguous_relationship", records=unv))
    tu = [r["record_id"] for r in bundle["relationship_records"]
          if any(p["presentation"] == "timing_unknown_not_assumed_to_have_occurred" for p in r["per_endpoint"])]
    if tu:
        findings.append(_f("relationship_timing_unknown", "limits_answer", "request",
                           "the relationship's own date is unknown; it is not assumed to have occurred",
                           records=tu))
    if req["institutions"] and any(i.get("polarity") != "positive" for i in req["institutions"]):
        findings.append(_f("institution_contrast_or_exclusion_in_question", "informational", "request",
                           "the question excludes or contrasts a category; that is not scope"))
    periods = _period(bundle, segs)
    comp = _comparison(bundle, periods)
    if comp and comp["state"] in ("one_side_available", "neither_side_available", "side_absent_open_ended"):
        findings.append(_f(f"comparison_{comp['state']}", "blocks_part", "request", comp["detail"],
                           partial=comp["state"] != "neither_side_available"))
    any_support = any(s["structural_status"] == "has_supporting_evidence" for s in segs)
    if state == "unsupported_only":
        status = "unsupported_request"
    elif state == "undated":
        status = "relationship_only_undated"
    elif not any_support:
        status = "no_structural_evidence"
    elif any(s["structural_status"] != "has_supporting_evidence" for s in segs) or \
            any(f["severity"] == "blocks_part" for f in findings):
        status = "partially_available"
    else:
        status = "ready_for_generation_assessment"
    partial = any_support or bool(bundle["relationship_records"] or bundle["withdrawal_records"])
    return {"status": status, "semantic_sufficiency": "not_assessed", "partial_answer_possible": partial,
            "segments": segs, "findings": [f for f in findings if f["scope"] == "request"],
            "period_coverage": periods, "comparison": comp,
            "finding_counts": dict(sorted(collections.Counter(f["code"] for f in findings).items())),
            "method": "structural: kinds and presence of evidence per requested segment; no entailment, "
                      "no score threshold"}
