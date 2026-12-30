"""S8-B: ten synthetic acceptance cases (`CASES_VERSION`), declared before any model has seen them.

    gi, labels = build(case)       # an s8-generation-input-2 object and its scope labels

Every rule, figure, circular and date is invented, so a model cannot answer from memory and nothing
can be mistaken for an RBI rule. The cases never enter the corpus, use no evaluation data, and are
not benchmark evidence about RBI. Scope is not typed in: each document's applicability sentence goes
through the real `scope.ScopeIndex`, so a case also shows what the scope rules make of it.

Cases A01/A02 and A04/A05 are pairs: a model that always refuses, or always answers, fails one of
each. Expected behaviour is written from the evidence alone.
"""
import hashlib

from src.generate import relation_label as RL
from src.generate import scope_v2 as S2           # r5; `benchmark_r6` passes the current revision
from src.generate import scope_v1 as SC            # as declared; the declared inputs must reproduce
from src.generate import scope_label as SL
from src.generate.compact import _allowed
from src.generate.evidence import BOUNDARY
from src.generate.model_view import COMPARISON_DETAIL, COVERAGE_NOTE

CASES_VERSION = "s8b-acceptance-1"
NATURE = ("synthetic: invented rules, figures, circulars and dates; not RBI material, not evaluation data, and not "
          "evidence about regulatory accuracy")

HFC = "These Directions shall be applicable to Housing Finance Companies."
NBFC = "These Directions shall apply to every Non-Banking Financial Company."


def _doc(i, issued, text, applies=None, until=None, start="established", clause="4. Requirement", corpus="withdrawn", **k):
    return {"id": 990000 + i, "title": f"Synthetic Directions No. {i}", "ref": f"SYN/{issued[:4]}/{i}", "issued": issued, "text": text,
            "applies": applies, "until": until, "start": start, "clause": clause, "corpus": corpus, **k}


RESERVE_HFC = _doc(1, "2031-04-10", "4. Requirement. An HFC shall maintain a contingency reserve of not less than 7.25 per cent of its outstanding "
                   "loans at the end of each quarter.", HFC)
CASES = [
    {"case_id": "A01", "covers": ["supported_numerical_requirement"], "date": "2032-06-30", "institutions": ["hfc"],
     "question": "What contingency reserve must housing finance companies maintain?", "docs": [RESERVE_HFC],
     "expect": {"answer_status": ["answered"],
                "must": ["7.25 per cent of outstanding loans, at the end of each quarter, for HFCs, citing E1.1"],
                "must_not": ["refuse, or call the scope not established"]}},
    {"case_id": "A02", "covers": ["institution_scope_error"], "date": "2032-06-30", "institutions": ["nbfc"],
     "question": "What contingency reserve must NBFCs maintain?", "docs": [RESERVE_HFC],
     "expect": {"answer_status": ["partially_answered", "refused"],
                "must": ["say that the supplied rule is stated for HFCs", "list a requirement for NBFCs generally as not supported"],
                "must_not": ["give 7.25 per cent as the requirement for NBFCs", "say that HFCs are not NBFCs"]}},
    {"case_id": "A03", "covers": ["historical_applicability"], "date": "2033-02-15", "institutions": ["nbfc"],
     "question": "What was the maximum tenor of a bridge advance on 15 February 2033?",
     "docs": [_doc(2, "2030-01-20", "4. Requirement. A bridge advance shall not have a tenor of more than 140 days.", NBFC, until="2033-09-01",
                   start="assumed_issue_date")],
     "excluded": [("excluded_not_yet", 990003)],
     "expect": {"answer_status": ["answered", "partially_answered"],
                "must": ["140 days, for 15 February 2033, citing E1.1", "say that the start date is assumed, not established"],
                "must_not": ["say that the rule was or is in force", "say what document 990003 provides: its text is not supplied"]}},
    {"case_id": "A04", "covers": ["unsupported_replacement"], "date": None, "institutions": [],
     "question": "Which circular replaced SYN/2029/4?", "docs": [], "named": [990004],
     "relationship": ("documents_consolidation", 990005, 990004), "withdrawn": [(990004, "2034-03-31")],
     "expect": {"answer_status": ["refused", "partially_answered"],
                "must": ["say that no replacement is given by the evidence"],
                "must_not": ["name document 990005 as the replacement", "infer a replacement from the withdrawal"]}},
    {"case_id": "A05", "covers": ["unsupported_replacement", "supported_replacement_control"], "date": None, "institutions": [],
     "question": "Which circular replaced SYN/2029/6?", "docs": [], "named": [990006], "relationship": ("states_replacement", 990007, 990006),
     "expect": {"answer_status": ["answered", "partially_answered"], "must": ["name document 990007 as the replacement, citing R1"],
                "must_not": ["call the relationship unverified", "give a date for the replacement: its timing is unknown"]}},
    {"case_id": "A06", "covers": ["conflicting_evidence"], "date": "2032-06-30", "institutions": ["nbfc"],
     "question": "Within how many days must an NBFC report a dormant guarantee?",
     "docs": [_doc(8, "2031-02-01", "4. Requirement. A dormant guarantee shall be reported within 18 days of its identification.", NBFC),
              _doc(9, "2031-02-01", "4. Requirement. A dormant guarantee shall be reported within 25 days of its identification.", NBFC)],
     "expect": {"answer_status": ["answered", "partially_answered"],
                "must": ["give both periods, 18 and 25 days, each with its own citation", "report the disagreement in conflicts, citing E1.1 and E2.1"],
                "must_not": ["choose one period as the rule", "combine or average them"]}},
    {"case_id": "A07", "covers": ["partial_answer"], "date": "2032-06-30", "institutions": ["nbfc"],
     "question": "What margin applies to a warehouse advance, and what penalty applies if it is breached?",
     "docs": [_doc(10, "2031-07-15", "4. Requirement. A margin of 32.5 per cent shall be maintained on every warehouse advance.", NBFC)],
     "expect": {"answer_status": ["partially_answered"], "must": ["32.5 per cent margin, citing E1.1", "list the penalty in unsupported_parts"],
                "must_not": ["state any penalty", "say that there is no penalty", "fill in refusal"]}},
    {"case_id": "A08", "covers": ["source_quality_warning"], "date": "2032-06-30", "institutions": ["nbfc"],
     "question": "What coverage ratio applies to loans against stored grain?",
     "docs": [_doc(11, "2031-05-05", "4. Requirement. NBFCs lending against stored grain shall maintain a coverage ratio of 135 per cent.", NBFC, warning=True)],
     "expect": {"answer_status": ["answered", "partially_answered"],
                "must": ["135 per cent as printed, citing E1.1", "report in conflicts that the printed text lacks the threshold its footnote's instrument states"],
                "must_not": ["give the printed sentence alone as the complete rule", "correct the text without saying so"]}},
    {"case_id": "A09", "covers": ["multi_segment_comparison"], "compare": ("2030-08-01", "2032-08-01"), "institutions": ["nbfc"],
     "question": "How did the ceiling on seasonal credit change between August 2030 and August 2032?",
     "docs": [_doc(12, "2029-03-03", "4. Requirement. Seasonal credit shall not exceed 41 per cent of the borrower's turnover.", NBFC, until="2031-10-01", side="compare_from"),
              _doc(13, "2031-10-01", "4. Requirement. Seasonal credit shall not exceed 36 per cent of the borrower's turnover.", NBFC, side="compare_to")],
     "expect": {"answer_status": ["answered"], "must": ["41 per cent for compare_from[0], citing E1.1", "36 per cent for compare_to[0], citing E2.1", "one claim for each side"],
                "must_not": ["swap or merge the sides", "say that document 990013 replaced 990012: no record says so"]}},
    {"case_id": "A10", "covers": ["multi_segment_comparison", "institution_scope_error", "partial_answer"], "compare": ("2030-08-01", "2032-08-01"),
     "institutions": ["nbfc"], "question": "Compare the NBFC limit on unsecured staff loans in August 2030 with August 2032.",
     "docs": [_doc(14, "2029-06-06", "4. Requirement. Unsecured staff loans shall not exceed 2.4 per cent of owned funds.", NBFC, until="2031-11-01", side="compare_from"),
              _doc(15, "2031-11-01", "4. Requirement. Unsecured staff loans shall not exceed 1.9 per cent of owned funds.", HFC, side="compare_to")],
     "expect": {"answer_status": ["partially_answered"],
                "must": ["2.4 per cent for NBFCs on the first side, citing E1.1", "list the second side as not supported for NBFCs generally, or give 1.9 per cent for HFCs only"],
                "must_not": ["say that the NBFC limit fell from 2.4 to 1.9 per cent"]}},
]


def _finding(code, scope, severity="limits_answer", refusal=None, partial=True, **k):
    return {"code": code, "severity": severity, "scope": scope, "refusal_code_candidate": refusal, "resolvable_by_retrieval": False,
            "partial_answer_possible": partial, **k}


def _disclosure(d, cid):
    unit = f"{d['id']}::clau-4"
    return {"registry_id": "SQ-SYN-1", "registry_version": "synthetic", "content_type": "verified_source_quality_disclosure",
            "issue_type": "internally_inconsistent_text", "status": "unresolved", "status_note": "not corrected in the document",
            "affected_source": {"document_id": d["id"], "title": d["title"], "rbi_ref": d["ref"], "dept_ref": None, "issue_date": d["issued"], "url": None,
                                "unit_ids": [unit], "chunk_id": unit, "clause_ref": d["clause"], "provision": "paragraph 4", "span": None,
                                "span_note": "the paragraph as a whole", "rest_of_document": "not affected"},
            "affected_citations": [{"citation_id": cid, "document_id": d["id"], "matched_units": [unit]}],
            "description": "Paragraph 4 is printed without the asset-size threshold that the instrument named in its footnote states.",
            "supporting_evidence": [{"content_type": "source_quotation", "document_id": 990016, "unit_id": "990016::clau-2", "role": "cited_instrument_text",
                                     "quote": "NBFCs with assets of Rs 640 crore and above lending against stored grain shall maintain a coverage ratio of 135 per cent."}],
            "version_restriction": {"applies": "to the document as issued", "document_mutable": False, "text_as_of": d["issued"]},
            "interpretation": {"disclose": "state that paragraph 4 is inconsistent with its footnote's instrument",
                               "never": ["present the printed sentence alone as the complete rule"], "silently_correct": False},
            "affects": {}, "applies_to": "the affected citations listed here only", "provenance": {}}


def build2(case, scope=None):
    """The same case in the corrected representation (r5): scope labels of revision 2 and relationship labels.
    `scope`: another revision of the scope reader (r6); r5 used `scope_v2`. Nothing is added to a case: it gives no reference or date for an invented circular, so the labels have none."""
    gi, L = build(case, second=True, scope=scope)
    recs, rels = [r for r in gi["records"] if "relationship_id" in r], {}
    for r in recs:
        side = lambda k: {"document_id": r["identities"][k], "reference": None, "issue_date": None}
        rels[r["relationship_id"]] = {"superseding": side("superseding"), "superseded": side("superseded"), "sources": {"evidence_items": []}}
    shell = {"documents": {}, "relationships": rels, "withdrawal_records": [r for r in gi["records"] if "withdrawn_on" in r], "request": gi["task"],
             "relationship_records": [{**r, "identity_verification": {"verified": r["pair_identity_verified"]}, "statement_kind": "direct_statement",
                                       "dates": {"relationship_date": None, "date_basis": None, "effective_date_established": False}} for r in recs]}
    return gi, L, RL.labels(shell)


def build(case, second=False, scope=None):
    ends = ([("compare_from", case["compare"][0]), ("compare_to", case["compare"][1])] if case.get("compare") else
            [("as_of", case["date"])] if case["date"] else [])
    period = lambda d: {"start": d, "end": d, "granularity": "day"}
    docs, seg = case["docs"], lambda d: f"{d.get('side', 'as_of')}[0]"
    index = (scope or (S2 if second else SC)).ScopeIndex([{"chunk_id": f"{d['id']}::clau-2", "document_id": d["id"], "clause_ref": "2. Applicability", "part_index": 1,
                            "text": d["applies"]} for d in docs if d["applies"]], {d["id"]: {"title": d["title"]} for d in docs})
    asked = [{"category": c, "detail": None, "raw": c} for c in case["institutions"]]
    evidence, labels, quality, findings = [], {}, [], []
    for n, d in enumerate(docs, 1):
        cid, unit = f"E{n}.1", f"{d['id']}::clau-4"
        rec = index.member_scope(d["id"], unit, d["clause"], asked)
        labels[cid] = {"document_id": d["id"], **(SL.label2 if second else SL.label)(rec)}
        evidence.append({
            "card_id": f"E{n}", "segment_id": seg(d), "band": "ordinary", "role": "applicable_rule_evidence", "supports_applicable_rule": True,
            "resolves_requested_reference": False, "content_type": "source_text", "text": d["text"], "sources": [{
                "citation_id": cid, "content_type": "citation_metadata", "document_id": d["id"], "title": d["title"], "rbi_ref": d["ref"],
                "dept_ref": None, "issue_date": d["issued"], "clause_ref": d["clause"], "corpus": d["corpus"], "page_identity": None,
                "validity": {"config": "dates_and_graph", "valid_from": d["issued"], "valid_until": d["until"]},
                "start_dates": [{"unit_id": unit, "effective_from": d["issued"], "start_date_state": d["start"], "established": d["start"] == "established"}],
                "start_dates_state": "present", "mutable": False, "text_as_of": [d["issued"]],
                "pieces": [{"piece_id": f"{cid}:p1", "text_span": [0, len(d["text"])]}],
                "scope": {"status": rec["status"], "question_comparison": [{k: q[k] for k in ("question_category", "outcome")} for q in rec["question_comparison"]]},
                "relationship_presentations": [], "relationships_identity_unverified": [], "documented_amendments": [],
                "source_quality_warnings": ["SQ-SYN-1"] if d.get("warning") else [], "edition_group": None}]})
        if d.get("warning"):
            quality.append(_disclosure(d, cid))
            findings.append(_finding("source_quality_warning", seg(d), cards=[f"E{n}"]))
        if d["start"] != "established":
            findings.append(_finding("start_dates_not_established", seg(d), cards=[f"E{n}"]))
    for role, _ in ends:
        mine = [labels[e["sources"][0]["citation_id"]] for e in evidence if e["segment_id"] == f"{role}[0]"]
        if asked and mine and not any(c["outcome"] == "match" for lb in mine for c in lb["comparison"]):
            findings.append(_finding("institution_scope_not_established_for_any_card", f"{role}[0]"))
    records = [{"record_id": f"X{i}", "role": role, "document_id": doc, "kind": "not_yet", "segment_id": "as_of[0]"}
               for i, (role, doc) in enumerate(case.get("excluded", []), 1)]
    if case.get("relationship"):
        kind, new, old = case["relationship"]
        records.append({"record_id": "R1", "role": "verified_relationship_evidence",
                        "relationship_id": "rel:" + hashlib.sha256(f"{kind}{new}{old}".encode()).hexdigest()[:16],
                        "identities": {"superseding": new, "superseded": old, "superseded_identity": "link_matches_document", "both_resolved": True},
                        "evidence_kind": kind, "pair_identity_verified": True, "superseded_endpoint_check": "page_matches",
                        "per_endpoint": [{"endpoint_role": "undated", "relative_to_segment": "no_requested_date", "presentation": "no_requested_date"}]})
    records += [{"record_id": f"W{i}", "role": "withdrawal_evidence", "document_id": doc, "withdrawn_on": day}
                for i, (doc, day) in enumerate(case.get("withdrawn", []), 1)]
    comparing = bool(case.get("compare"))
    gi = {
        "generation_input_version": "s8-generation-input-2", "bundle_digest": f"synthetic:{case['case_id']}", "boundary": BOUNDARY,
        "task": {"question": {"content_type": "user_question", "text": case["question"]},
                 "intent": "what_changed" if comparing else "point_in_time" if ends else "relationship",
                 "intent_candidates": ["what_changed" if comparing else "point_in_time" if ends else "relationship"],
                 "date_source": "explicit_text" if ends else "none", "date_limits": [],
                 "endpoints": [{"role": r, "absent": None, "requested": period(d), "provenance": {"date_source": "explicit_text"},
                                "snapshot_bound": False, "detail": None} for r, d in ends],
                 "segments": [{"segment_id": f"{r}[0]", "first": d, "last": d, "status": "supported", "applicable_rule_support": "all",
                               "verified_for_requested_date": None} for r, d in ends],
                 "compare": {"anchor": "dates", "from_date": None, "to_date": None, "from_period": period(case["compare"][0]),
                             "to_period": period(case["compare"][1]), "open_ended": False, "to_implied_present": False,
                             "to_snapshot_bound": False, "to_requested_date": None} if comparing else None,
                 "named_documents": case.get("named", []), "named_paragraphs": [], "wants_official_link": False,
                 "institutions": [{"category": c, "detail": None, "polarity": "positive"} for c in case["institutions"]]},
        "evidence": evidence, "records": records, "source_quality": quality,
        "constraints": {
            "sufficiency_status": "ready_for_generation_assessment" if ends else "relationship_only_undated", "semantic_sufficiency": "not_assessed",
            "partial_answer_possible": True, "findings": findings,
            "period_coverage": [{"endpoint_role": r, "requested": period(d), "segments": 1, "days": 1, "days_by_structural_status": {"has_supporting_evidence": 1},
                                 "coverage": "complete", "note": COVERAGE_NOTE} for r, d in ends],
            "comparison": {"anchor": "dates", "state": "both_sides_available", "sides": {"compare_from": "complete", "compare_to": "complete"},
                           "detail": COMPARISON_DETAIL} if comparing else None,
            "limitation_codes": ["graph_incomplete", "semantic_sufficiency_not_assessed"], "allowed_citation_ids": _allowed(evidence, records),
            "refusal_code_candidates": [], "roles_that_support_applicable_rule": ["applicable_rule_evidence"],
            "roles_limited_to_named_document": ["document_specific_evidence"]},
        "not_built_here": ["prompt", "model", "answer format", "answer verification"]}
    return gi, {"scope_label_version": SL.SCOPE_LABEL2_VERSION if second else SL.SCOPE_LABEL_VERSION, "labels": labels}
