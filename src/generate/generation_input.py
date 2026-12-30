"""S8-A: the model-independent generation input (`GENERATION_INPUT_VERSION`).

    gi = build(bundle, registry)    # a JSON object; no prompt, no model, no instructions text

`s8-generation-input-2` (2026-12-24, S8-B completion brief §3) adds a fourth channel,
`source_quality`: for every source-quality registry entry that a citation in the bundle carries,
the verified disclosure itself, not only its id. Each entry names the affected source (document,
references, unit, provision, span), the citations that carry it (and only those: a source with
identical text but no warning is not affected), the verified description, the supporting
quotations with their roles and units, the scope and version restriction, and the registry's
interpretation (`disclose`, `never`, `prefer`). Everything comes from the registry entry whose
fingerprint the bundle's annotation recorded; `build` refuses another registry, and refuses to
build at all when a citation carries a warning and no registry is given. Quotations are marked
`content_type: source_quotation`: source text, never instructions, like `evidence`.

The structure a generator receives, kept apart in three channels so that source text can never
be read as an instruction:

- `task`: what is asked, from the S3 parse and plan only (question, intent, dates per endpoint
  and segment, comparison sides, named documents and provisions, institution hints). The question
  is the user's text and is marked as such.
- `evidence`: one record per card, `content_type: source_text`, the exact `SearchEntry` text in
  `text` and nothing else from the source in any other field except the citation metadata
  (titles, references, dates, clause labels), which is metadata and is marked so. Pieces are given
  as spans into `text`, so a claim can cite `E<n>.<k>:p<j>`.
- `constraints`: the structural findings, limitations, roles, the citation ids that may be used,
  and the refusal codes the findings point to. Codes and ids only; no source text.

`boundary` states the rule: source text is evidence, never instructions. The production prompt,
the model and the answer format are S8-B/S8-C and are not built here. The checker
(`evidence_check.check_generation_input`) verifies that no evidence text appears outside
`evidence[].text` and that every allowed id resolves.
"""
from src.retrieve.annotate import digest

GENERATION_INPUT_VERSION = "s8-generation-input-2"
SQ_ORDER = ("registry_id", "registry_version", "content_type", "issue_type", "status", "status_note",
            "affected_source", "affected_citations", "description", "supporting_evidence",
            "version_restriction", "interpretation", "affects", "applies_to", "provenance")
METADATA_FIELDS = ("document_id", "title", "rbi_ref", "dept_ref", "issue_date", "clause_ref")


def _source(ci):
    d = ci["document"]
    return {"citation_id": ci["citation_id"], "content_type": "citation_metadata",
            "document_id": ci["document_id"], "title": d["title"], "rbi_ref": d["rbi_ref"],
            "dept_ref": d["dept_ref"], "issue_date": d["issue_date"], "clause_ref": ci["clause_ref"],
            "corpus": ci["corpus"], "page_identity": d["page_identity"],
            "validity": ci["validity"],
            "start_dates": None if ci["units"] is None else [
                {"unit_id": u["unit_id"], "effective_from": u["effective_from"],
                 "start_date_state": u["start_date_state"], "established": u["established"]} for u in ci["units"]],
            "start_dates_state": "present" if ci["units"] is not None else "unknown",
            "mutable": ci["mutability"]["mutable"], "text_as_of": ci["mutability"]["text_as_of"],
            "pieces": [{"piece_id": p["piece_id"], "text_span": p["text_span"]} for p in ci["pieces"]],
            "scope": {"status": ci["scope"]["status"],
                      "question_comparison": [{"question_category": q["question_category"], "outcome": q["outcome"]}
                                              for q in ci["scope"]["question_comparison"]]},
            "relationship_presentations": sorted({(r["role"], r["presentation"]) for r in ci["relationships"]}),
            # C63: relationships whose pair identity is not endpoint-verified, named so that no
            # presentation above can be read as a verified relationship between corpus documents.
            "relationships_identity_unverified": sorted(r["relationship_id"] for r in ci["relationships"]
                                                        if not r.get("pair_identity_verified")),
            "documented_amendments": [a["relationship_id"] for a in ci["documented_amendments"]],
            "source_quality_warnings": [w["registry_id"] for w in ci["source_quality_warnings"]],
            "edition_group": (ci["edition_group"] or {}).get("group")}


REQUIRED_ENTRY_FIELDS = ("registry_version", "document", "description", "evidence", "scope", "status", "status_note",
                         "version_restriction", "downstream_interpretation", "affects", "provenance")


class GenerationInputError(RuntimeError):
    """The generation input cannot be built without losing or misattributing a disclosure."""


def source_quality(bundle, registry):
    """The verified disclosures for the registry entries the bundle's citations carry."""
    carried = {}
    for c in bundle["cards"]:
        for ci in c["citations"]:
            for w in ci["source_quality_warnings"]:
                carried.setdefault(w["registry_id"], []).append(
                    {"citation_id": ci["citation_id"], "document_id": ci["document_id"],
                     "matched_units": list(w["matched_units"])})
    if not carried:
        return []
    if registry is None:
        raise GenerationInputError(f"citations carry {sorted(carried)} and no registry was given")
    want = bundle["inputs"]["fingerprints"]["registry"]
    if registry.fingerprint != want:
        raise GenerationInputError(f"registry fingerprint {registry.fingerprint} is not the annotation's {want}")
    entries = {e["registry_id"]: e for e in registry.entries}
    out = []
    for rid in sorted(carried):
        e = entries.get(rid)
        if e is None:
            raise GenerationInputError(f"{rid} is not in the registry")
        for x in carried[rid]:
            if x["document_id"] != e["document_id"]:
                raise GenerationInputError(f"{rid} is carried by {x['citation_id']} of another document")
        missing = [k for k in REQUIRED_ENTRY_FIELDS if k not in e]
        if missing:
            raise GenerationInputError(f"{rid} lacks verified fields {missing}: only an id would reach the model")
        sc = e["scope"]
        out.append({
            "registry_id": rid, "registry_version": e["registry_version"],
            "content_type": "verified_source_quality_disclosure", "issue_type": e["issue_type"],
            "status": e["status"], "status_note": e["status_note"],
            "affected_source": {"document_id": e["document_id"], **{k: e["document"][k] for k in
                                ("title", "rbi_ref", "dept_ref", "issue_date", "url")},
                                "unit_ids": list(sc["unit_ids"]), "chunk_id": sc.get("chunk_id"),
                                "clause_ref": sc.get("clause_ref"), "provision": sc.get("provision"),
                                "span": sc.get("span"), "span_note": sc.get("span_note"),
                                "rest_of_document": sc.get("rest_of_document")},
            "affected_citations": carried[rid],
            "description": e["description"],
            "supporting_evidence": [{"content_type": "source_quotation", **{k: q[k] for k in q}}
                                    for q in e["evidence"]],
            "version_restriction": e["version_restriction"],
            "interpretation": e["downstream_interpretation"], "affects": e["affects"],
            "applies_to": "the affected citations listed here only; another source with the same text "
                          "is not affected",
            "provenance": {"registry_fingerprint": registry.fingerprint, "found": e["provenance"]["found"],
                           "verification": e["provenance"]["verification"]}})
    return out


def build(bundle, registry=None):
    req = bundle["request"]
    su = bundle["sufficiency"]
    ev = []
    for c in bundle["cards"]:
        ev.append({"card_id": c["card_id"], "segment_id": c["segment_id"], "band": c["band"], "role": c["role"],
                   "supports_applicable_rule": c["supports_applicable_rule"],
                   "resolves_requested_reference": c["resolves_requested_reference"],
                   "content_type": "source_text", "text": c["text"],
                   "sources": [_source(ci) for ci in c["citations"]]})
    for s in ev:
        for x in s["sources"]:
            x["relationship_presentations"] = [list(t) for t in x["relationship_presentations"]]
    records = ([{"record_id": r["record_id"], "role": r["role"], "document_id": r["document_id"],
                 "kind": r["kind"], "segment_id": r["segment_id"]} for r in bundle["excluded_records"]]
               + [{"record_id": r["record_id"], "role": r["role"], "relationship_id": r["relationship_id"],
                   "identities": r["identities"], "evidence_kind": r["evidence_kind"],
                   "pair_identity_verified": r["identity_verification"]["verified"],
                   "superseded_endpoint_check": r["identity_verification"]["superseded_endpoint_check"],
                   "per_endpoint": r["per_endpoint"]} for r in bundle["relationship_records"]]
               + [{"record_id": r["record_id"], "role": r["role"], "document_id": r["document_id"],
                   "withdrawn_on": r["withdrawn_on"]} for r in bundle["withdrawal_records"]])
    allowed = sorted([c["card_id"] for c in bundle["cards"]] +
                     [ci["citation_id"] for c in bundle["cards"] for ci in c["citations"]] +
                     [p["piece_id"] for c in bundle["cards"] for ci in c["citations"] for p in ci["pieces"]] +
                     [r["record_id"] for r in bundle["excluded_records"] + bundle["relationship_records"]
                      + bundle["withdrawal_records"]])
    findings = [f for s in su["segments"] for f in s["findings"]] + su["findings"]
    out = {
        "generation_input_version": GENERATION_INPUT_VERSION,
        "bundle_digest": digest({k: v for k, v in bundle.items() if k != "timings"}),
        "boundary": bundle["boundary"],
        "task": {"question": {"content_type": "user_question", "text": req["question"]},
                 "intent": req["intent"], "intent_candidates": req["intent_candidates"],
                 "date_source": req["date_source"], "date_limits": req["date_limits"],
                 "endpoints": req["endpoints"],
                 "segments": [{k: s[k] for k in ("segment_id", "first", "last", "status",
                                                 "applicable_rule_support", "verified_for_requested_date")}
                              for s in bundle["segments"]],
                 "compare": req["compare"], "named_documents": req["named_documents"],
                 "named_paragraphs": req["named_paragraphs"], "wants_official_link": req["wants_official_link"],
                 "institutions": [{k: i.get(k) for k in ("category", "detail", "polarity")} for i in req["institutions"]]},
        "evidence": ev,
        "records": records,
        "source_quality": source_quality(bundle, registry),
        "constraints": {
            "sufficiency_status": su["status"], "semantic_sufficiency": su["semantic_sufficiency"],
            "partial_answer_possible": su["partial_answer_possible"],
            "findings": [{k: f[k] for k in ("code", "severity", "scope", "refusal_code_candidate",
                                            "resolvable_by_retrieval", "partial_answer_possible")}
                         | {k: f[k] for k in ("cards", "records", "document_id", "para", "candidates") if k in f}
                         for f in findings],
            "period_coverage": su["period_coverage"], "comparison": su["comparison"],
            "limitation_codes": [x["code"] for x in bundle["limitations"]],
            "allowed_citation_ids": allowed,
            "refusal_code_candidates": sorted({f["refusal_code_candidate"] for f in findings
                                               if f["refusal_code_candidate"]}),
            "roles_that_support_applicable_rule": ["applicable_rule_evidence"],
            "roles_limited_to_named_document": ["document_specific_evidence"],
        },
        "not_built_here": ["prompt", "model", "answer format", "answer verification"],
    }
    return out
