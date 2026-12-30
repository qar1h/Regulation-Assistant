"""S8-B: revision 4 of the text a generator reads (`VIEW4_VERSION`), correcting C82 and C85.

    v = render(gi, scope_labels2, relation_labels, record_names)
    problems = check(v, gi, scope_labels2, relation_labels, record_names)     # `model_view4_check`

The authority does not change: the same `s8-generation-input-2`, scope labels and relationship labels as r5.
Revisions 1 to 3 stay in `model_view.py`. The passage blocks, the quoting rules, the ledger and the three levels of
a fact (document, document in one period, citation) are those of revision 3. What changes is the wording:

| problem seen in stored answers | now |
|---|---|
| `corpus withdrawn` (where our copy is filed) was read as a withdrawal | not printed. Only a withdrawal record says that a circular was withdrawn, on which date |
| `order not_established` beside a stated replacement was read as "not known which came first" | `replacing_circular` and `replaced_circular`, and `replacement_date not_established` |
| ids were invented (`E1.1:clau-4`) | `can_cite` lists every id that may be cited: citations and records. Card, piece, chunk and link ids are not printed |
| `(12719 para 2, F16)`, program codes and registry ids were copied into answers | a plain sentence for each finding (`NOTES`); a finding without one is refused |
| `overlap nbfc "HFCs are treated as a category of NBFCs"` was read as "applies to NBFCs" | `asked_group nbfc not_shown "The statement names ..., not NBFCs in general. ..."` |

**What is no longer printed, and why nothing is lost.** Statuses, severities and refusal codes only served the fields
that the model no longer writes; the answer is built from the originals (`answer_build.py`). `CHANGES` names each
one. The registry's notes to ourselves are left out of a source warning; its description, quotations and
instructions on how to report it stay.
"""
import re

from src.generate import model_view as V
from src.generate.evidence import BOUNDARY
from src.generate.model_view import _atom, _category, _day, _Ids, _key, _need, _q, _Raw, _row, _statement_ids
from src.generate.record_names import RECORD_NAMES_VERSION, wanted
from src.generate.relation_label import RELATION_LABEL_VERSION
from src.generate.relation_label import check as check_relations
from src.generate.scope_label import SCOPE_LABEL2_VERSION, check2
from src.generate.scope_v1 import OVERLAP
from src.retrieve.annotate import digest

VIEW4_VERSION = "s8-model-view-4"

# Fields of the generation input whose class differs from revision 3, for the reader of the ledger.
CHANGES = {
    "used by the program, not printed": [
        "evidence[].sources[].corpus", "constraints.sufficiency_status", "constraints.partial_answer_possible", "constraints.refusal_code_candidates[]",
        "constraints.limitation_codes[]", "constraints.findings[].severity", "constraints.findings[].refusal_code_candidate", "constraints.period_coverage[].days_by_structural_status.*",
        "evidence[].card_id", "evidence[].sources[].pieces[].piece_id", "source_quality[].registry_id", "source_quality[].interpretation.supplies_no_answer"],
    "printed as a plain sentence": ["constraints.findings[].code", "constraints.comparison.state", "task.date_limits[]"],
    "printed as a count; the id map keeps the ids": ["evidence[].sources[].relationships_identity_unverified[]", "evidence[].sources[].documented_amendments[]"]}

PERIOD = {"as_of": "asked_date", "compare_from": "first_period", "compare_to": "second_period"}
ROLES = {"applicable_rule_evidence": "rule_text_for_this_period", "document_specific_evidence": "text_of_a_named_circular_only",
         "historical_context": "background_only", "ambiguous_reference_candidate": "possible_match_for_the_named_paragraph"}
NAMES = {"hfc": "housing finance companies (HFCs)", "nbfc": "NBFCs", "cic": "core investment companies (CICs)", "bank": "banks"}
UNKNOWN_SCOPE = {
    "no_applicability_wording_in_text": "the_circular_does_not_say_whom_it_covers",
    "wording_present_no_document_statement_found": "no_statement_was_found",
    "statement_is_for_another_instrument_on_the_page": "a_statement_exists_only_for_other_directions_in_the_same_circular",
    "statement_is_for_another_item_of_the_page": "a_statement_exists_only_for_another_item_of_the_circular",
    "statement_not_eligible_for_this_period": "the_statement_is_not_from_this_period"}
STATEMENT_REACH = {"document": None, "instrument": "only_the_directions_reprinted_there", "item": "only_one_item_of_that_circular"}
START = {"assumed_issue_date": "assumed_from_the_issue_date", "restated_from_older_instrument": "the_printed_start_date_belongs_to_an_older_text",
         "multiple_dates_not_resolved": "the_circular_gives_several_dates", "publication_date_unknown": "it_starts_on_publication_and_that_date_is_not_given",
         "unparsed_commencement_clause": "its_start_clause_could_not_be_read", "unknown": "no_date_is_known"}
HISTORY = {"timing_unknown_not_assumed_to_have_occurred": "date_unknown", "occurred_by_segment_if_assumed_date_holds": "before_this_period_if_an_assumed_date_holds",
           "occurred_by_segment_source_stated": "before_this_period_as_stated", "later_known_retrospective_only": "after_this_period",
           "occurs_during_segment": "during_this_period", "no_requested_date": "no_date_was_asked"}
NOT_SUPPLIED = {"excluded_legal_end": "its_text_ended_before_this_period", "excluded_not_yet": "it_starts_after_this_period",
                "excluded_start_unknown": "its_start_date_is_unknown", "unavailable_historical_content": "its_text_of_that_time_is_not_held"}
DATE_LIMITS = {"current_after_snapshot": "'Current' means on the asked date shown here. Later changes are not known.",
               "snapshot_gap": "For the asked date the general rule texts are not held. Only what a named circular itself says can be reported.",
               "before_corpus": "The asked date is before the earliest text held.",
               "after_snapshot": "The asked date is later than the texts held. They cannot show the rule of that date.",
               "partly_after_snapshot": "Part of the asked period is later than the texts held. They cannot show the rule of that part.",
               "future": "The asked date is in the future.",
               "partly_future": "Part of the asked period is in the future."}
NOTES = {
    "segment_after_snapshot": "The asked date is later than the texts held.",
    "segment_future": "The asked date is in the future.",
    "segment_before_corpus": "The asked date is before the earliest text held.",
    "snapshot_gap_no_general_rule": "No general rule text is supplied for this period. The passages are background or a named circular's own words.",
    "no_applicable_rule_evidence": "No rule text is supplied for this period.",
    "snapshot_bound_not_verified": "The texts held were not checked for this exact date.",
    "requested_reference_ambiguous": "The paragraph named in the question matches more than one place.",
    "requested_reference_heading_only": "For the paragraph named in the question only a heading is held.",
    "requested_provision_not_matched": "The paragraph named in the question was not found.",
    "requested_container_location_unresolved": "The place named in the question could not be located exactly.",
    "requested_provision_excluded_here": "The paragraph named in the question has no usable text for this period.",
    "requested_document_not_eligible": "The circular named in the question has no usable text for this period.",
    "named_document_text_only_in_pdf": "The rules of the named circular are only in a PDF that is not held.",
    "named_document_units_text_unavailable": "Part of the named circular's text of that time is not held.",
    "named_document_units_start_unknown": "The start date of part of the named circular is unknown.",
    "named_document_units_not_yet": "Part of the named circular starts after this period.",
    "named_document_units_legal_end": "Part of the named circular ended before this period.",
    "start_dates_not_established": "The start dates of these texts are not established by the circulars themselves.",
    "start_dates_unknown_for_expansion": "The start dates of these texts are not known.",
    "institution_scope_not_established_for_any_card": "None of the statements shows that a supplied rule covers the asked group in general.",
    "institution_scope_mismatch": "These sources are stated for other kinds of institution than the one asked about.",
    "documented_amendment_not_located": "An amendment of these circulars is recorded. Whether it changed the passage is not known.",
    "source_quality_warning": "The printed text of these sources has a known defect. See source_warning.",
    "coexisting_editions_order_not_established": "Circulars with the same edition mark have the same title. Which one took the place of which is not known.",
    "reference_candidates_retained": "These passages may be the named paragraph. None is confirmed to be it.",
    "no_official_mapping_in_records": "The supplied records give no official link from this circular to another.",
    "relationship_identity_unverified": "In these records one of the two circulars is not identified with certainty.",
    "relationship_timing_unknown": "The date of these relationships is not known.",
    "institution_contrast_or_exclusion_in_question": "The question names a group only to set it apart. That does not show whom a rule covers.",
    "comparison_one_side_available": "Rule text is supplied for only one of the two periods.",
    "comparison_neither_side_available": "Rule text is supplied for neither of the two periods.",
    "comparison_side_absent_open_ended": "The question gives only one of the two dates."}
PROGRAM_ONLY = ("expansion_available", "invalid_input", "clarification_required")
TYPES = {"replacement_of_whole_document": "replacement"}
OURS = re.compile(r"\s*\((?:[^()]*(?:\b[FCR]\d{1,3}\b|§)[^()]*)\)")
TO_OURSELVES = re.compile(r"\b(?:retriev|rank|stale|rewrite|demote|corpus)", re.I)


def periods(gi):
    """{segment id: the name printed for it}."""
    out = {}
    ids = [s["segment_id"] for s in gi["task"]["segments"]]
    for i in ids:
        role = i.split("[")[0]
        n = sum(x.startswith(role + "[") for x in ids)
        out[i] = PERIOD.get(role, role) + ("" if n == 1 else f"_part_{int(i.split('[')[1][:-1]) + 1}")
    return out


def can_cite(gi):
    """The only ids an answer may cite: every citation, then every record."""
    return [s["citation_id"] for e in gi["evidence"] for s in e["sources"]] + [r["record_id"] for r in gi["records"]]


def plain(s):
    """A registry sentence without our own references. Never used on a quotation."""
    return OURS.sub("", s).replace("anywhere in the corpus", "in any later text held").replace(", and no narrower span is recorded in the parsed data", "")


def _groups(name, groups):
    atom = lambda g: _q(g["raw"]) if g["category"] == "other" else _category(g)
    whole = [atom(g) for g in groups if not g["narrowed_by"]]
    return ([[name, *whole]] if whole else []) + [[name + "_part", atom(g), _q(g["narrowed_by"])] for g in groups if g["narrowed_by"]]


def scope_cells(lb, sids):
    """What the circular says about whom it covers."""
    if lb["state"] in ("stated", "stated_with_passage_exclusion"):
        cells = _groups("covers", lb["stated_categories"])
    elif lb["state"] == "unsettled":
        cells = [["coverage_unclear", *map(_q, lb["ambiguity"])], *_groups("mentions", lb["mentioned_categories"])]
    else:
        cells = [["coverage_not_stated", *([UNKNOWN_SCOPE[lb["absence"]]] if lb["absence"] else [])]]
    cells += _groups("does_not_cover", lb["excluded"]) + _groups("covers_only_some_paragraphs_for", lb["partly"])
    cells += [["limited_to", _q(lb["limited_to"])]] if lb["limited_to"] else []
    cells += [["exception_not_located", *map(_q, lb["exceptions_not_located"])]] if lb["exceptions_not_located"] else []
    cells += [["whose_words", sids.get((lb["statement"]["chunk_id"], lb["statement"]["quote"]), "S0")]] if lb["statement"] else []
    return cells


def asked_cells(lb):
    """The asked group against that statement. Never "overlap": the 4B and the 8B both read it as "applies"."""
    out = []
    for c in lb["comparison"]:
        who = _category({"category": c["question_category"], "detail": c.get("question_detail")})
        if c["outcome"] == "overlap_not_established" and c["basis"] in OVERLAP.values():
            named = " and ".join(dict.fromkeys(NAMES[g["category"]] for g in lb["stated_categories"] if g["category"] in NAMES))
            out.append(["asked_group", who, "not_shown", _q(f"The statement names {named}, not {NAMES[c['question_category']]} in general. Do not carry the rule over from one to the other.")])
        else:
            out.append(["asked_group", who, {"match": "covered", "mismatch": "not_covered", "overlap_not_established": "covered_only_in_part",
                                             "scope_not_established": "not_known"}[c["outcome"]]])
    return out


def _start(s):
    if s["start_dates"] is None:
        return [["start_date", "not_established", START["unknown"]]]
    out = []
    for u in s["start_dates"]:
        _need(u["established"] == (u["start_date_state"] == "established"), f"{s['citation_id']}: established flag")
        if u["established"]:
            out.append([_day(u["effective_from"], s), "established"])
        else:
            _need(u["start_date_state"] in START, f"start state {u['start_date_state']!r}")
            out.append(["not_established", START[u["start_date_state"]]])
    return [["start_date", *x] for x in ([out[0]] if all(x == out[0] for x in out) else out)]


def _facts(s, lb, ids, editions, sids):
    """name -> cells: the facts of one citation that are printed once for all citations that share them."""
    v, by = s["validity"], {}
    for role, how in s["relationship_presentations"]:
        _need(how in HISTORY, f"relationship presentation {how!r}")
        by.setdefault(HISTORY[how], []).append(role)
    text = [["revised_in_place", s["mutable"]]] if s["mutable"] is not False else []
    if s["text_as_of"] != [s["issue_date"]]:
        text.append(["text_as_of", *(s["text_as_of"] or ["not_recorded"])])
    count = lambda name, xs: [[name, len(xs)]] if xs else []
    return {"used": [["used_from", _day(v["valid_from"], s)]] + ([["used_until", v["valid_until"]]] if v["valid_until"] else [])
            + ([["dates_basis", v["config"]]] if v["config"] != "dates_and_graph" else []),
            "text": text, "start": _start(s), "history": [["history", how, *roles] for how, roles in by.items()],
            "unverified": count("links_to_circulars_not_identified", [ids.of(x) for x in s["relationships_identity_unverified"]]),
            "amendments": count("amendments_recorded_not_located", [ids.of(x) for x in s["documented_amendments"]]),
            "edition": [["edition", editions.of(s["edition_group"])]] if s["edition_group"] is not None else [],
            "scope": scope_cells(lb, sids), "asked": asked_cells(lb)}


def _levels(gi, facts):
    """Where each fact stands: on the document, on the document in one period, or on the citation."""
    docs, on_doc, on_seg, on_cit = {}, {}, {}, {c: [] for c in facts}
    for e in gi["evidence"]:
        for s in e["sources"]:
            docs.setdefault(s["document_id"], []).append((e["segment_id"], s))
    for d, xs in docs.items():
        for name in facts[xs[0][1]["citation_id"]]:
            val = [(seg, s["citation_id"], facts[s["citation_id"]][name]) for seg, s in xs]
            segs = {}
            for seg, _, v in val:
                segs.setdefault(seg, []).append(v)
            if all(v == val[0][2] for _, _, v in val):
                on_doc.setdefault(d, []).extend(val[0][2])
            elif all(v == vs[0] for vs in segs.values() for v in vs):
                for seg, vs in segs.items():
                    on_seg.setdefault((d, seg), []).extend(vs[0])
            else:
                for _, c, v in val:
                    on_cit[c].extend(v)
    return docs, on_doc, on_seg, on_cit


def _head(gi, name):
    t = gi["task"]
    rows = [_row(["question", _q(t["question"]["text"])]), _row(
        ["asked", t["intent"]], ["may_also_mean", *(x for x in t["intent_candidates"] if x != t["intent"])] if set(t["intent_candidates"]) - {t["intent"]} else None,
        ["date_from", t["date_source"]], *(["group", _category(i), i["polarity"]] for i in t["institutions"]),
        ["names_circular", *t["named_documents"]] if t["named_documents"] else None, *(["names_paragraph", p] for p in t["named_paragraphs"]),
        ["wants_official_link", True] if t["wants_official_link"] else None)]
    for e in t["endpoints"]:
        r = e["requested"]
        rows.append(_row(["asked_for", PERIOD.get(e["role"], e["role"])], [r["start"], r["end"], r["granularity"]] if r else [None], ["absent", e["absent"]] if e["absent"] is not None else None,
                         ["date_from", e["provenance"]] if e["provenance"] != {"date_source": t["date_source"]} else None,
                         ["bound", e["snapshot_bound"]] if e["snapshot_bound"] is not False else None, ["detail", _q(e["detail"])] if e["detail"] is not None else None))
    cov = {p["endpoint_role"]: p for p in gi["constraints"]["period_coverage"]}
    for s in t["segments"]:
        _need(s["applicable_rule_support"] in ("all", "none", "partial", "some"), "rule support")
        rows.append(_row(["period", name[s["segment_id"]], s["first"], s["last"]], ["rule_text", {"all": "possible", "none": "not_possible"}.get(s["applicable_rule_support"], s["applicable_rule_support"])],
                         ["checked_for_this_date", s["verified_for_requested_date"]] if s["verified_for_requested_date"] is not None else None))
    for role, p in cov.items():
        rows.append(_row(["rule_text_supplied", PERIOD.get(role, role), "none" if "absent" in p else p["coverage"]], ["days", p["days"]] if "days" in p else None))
    c = t["compare"]
    if c is not None:
        ends = {e["role"]: e["requested"] for e in t["endpoints"]}
        same = {"from_period": ends.get("compare_from"), "to_period": ends.get("compare_to")}
        rows.append(_row(["compare", c["anchor"]], *([k, v] for k, v in c.items() if k != "anchor" and (v != same[k] if k in same else v is not None and v is not False))))
    for x in t["date_limits"]:
        _need(x in DATE_LIMITS, f"date limit {x!r}")
        rows.append(_row(["note", "asked_date", _q(DATE_LIMITS[x])]))
    return rows


def _notes(gi, name):
    cits, rows = {e["card_id"]: [s["citation_id"] for s in e["sources"]] for e in gi["evidence"]}, []
    k = gi["constraints"]["comparison"]
    _need(k is None or k["state"] in ("both_sides_available", "document_comparison_undated") or f"comparison_{k['state']}" in [f["code"] for f in gi["constraints"]["findings"]],
          "a comparison state without its finding")
    for f in gi["constraints"]["findings"]:
        if f["code"] in PROGRAM_ONLY:
            continue
        _need(f["code"] in NOTES, f"no plain sentence for the finding {f['code']!r}")
        rows.append(_row(["note", name.get(f["scope"], "whole_question"), _q(NOTES[f["code"]])],
                         ["sources", *(c for x in f["cards"] for c in cits[x])] if "cards" in f else None, ["records", *f["records"]] if "records" in f else None,
                         ["circular", f["document_id"]] if f.get("document_id") is not None else None, ["paragraph", _q(str(f["para"]))] if f.get("para") is not None else None))
    return rows


def _relations(gi, R):
    rows = []
    for g in gi["records"]:
        if "relationship_id" not in g:
            continue
        x = R["records"][g["record_id"]]
        ok, yes, a, z, d = x["pair_identity"] == "verified", x["establishes_direct_replacement"] == "yes", x["acting"], x["affected"], x["date"]
        new, old = ("replacing_circular", "replaced_circular") if yes else ("later_circular", "earlier_circular") if x["order"] == "acting_is_later" else ("circular", "names_circular")
        periods_ = [["for", PERIOD.get(p["endpoint_role"], p["endpoint_role"]), HISTORY.get(p["presentation"], p["presentation"])] for p in g["per_endpoint"] if p["presentation"] != "no_requested_date"]
        rows.append(_row(
            ["relationship", g["record_id"], TYPES.get(x["type"], x["type"])], [new, a["document_id"], *([_q(a["reference"])] if a["reference"] else []), *(["issued", a["issue_date"]] if a["issue_date"] else [])],
            [old, *([z["document_id"]] if ok else ["not_identified"]), *([_q(z["reference"])] if z["reference"] else []), *(["issued", z["issue_date"]] if z["issue_date"] else [])],
            ["order_of_issue_not_known"] if not yes and x["order"] == "not_established" else ["named_circular_is_later"] if x["order"] == "affected_is_later" else None,
            ["states_direct_replacement", {"yes": "yes", "no": "no"}.get(x["establishes_direct_replacement"], x["establishes_direct_replacement"])],
            [("replacement" if yes else "relationship") + "_date", *([d["day"], "established"] if d["day"] and d["established"] else ["not_established", *(["assumed", d["day"]] if d["day"] else [])])],
            ["statement_kind", x["statement_kind"]] if x["statement_kind"] != "direct_statement" else None, *periods_))
    for x in R["assessments"]:
        yes = x["stated_by"]
        rows.append(_row(["replacement_summary", _q(x["about"]) if isinstance(x["about"], str) else x["about"]],
                         ["direct_replacement_stated_by", *yes] if yes else ["no_direct_replacement_shown_by_these_records"],
                         *([t, *rs] for t, rs in x["other_records"].items()), ["circular_not_identified_in", *x["pair_not_identified"]] if x["pair_not_identified"] else None,
                         ["withdrawal_names_no_replacement", *x["withdrawn"]] if x["withdrawn"] else None))
    return rows


def _other_records(gi, name):
    rows, by = [], {}
    for r in gi["records"]:
        if "withdrawn_on" in r:
            rows.append(_row(["withdrawal", r["record_id"]], ["document", r["document_id"]], ["withdrawn_on", r["withdrawn_on"] or "date_not_settled"], ["names_no_replacement"]))
        elif "relationship_id" not in r:
            _need(r["role"] in NOT_SUPPLIED, f"record role {r['role']!r}")
            by.setdefault((r["segment_id"], r["role"]), []).append(r)
    return rows + [_row(["text_not_supplied", name.get(seg, "whole_question")], [NOT_SUPPLIED[role]], [_Raw(f"{r['record_id']}={r['document_id']}") for r in rs])
                   for (seg, role), rs in by.items()]


def _warnings(gi):
    rows = []
    for q in gi["source_quality"]:
        a, i = q["affected_source"], q["interpretation"]
        rows.append(_row(
            ["source_warning", *(x["citation_id"] for x in q["affected_citations"])], ["document", a["document_id"]], ["place", *(_q(plain(a[k])) for k in ("provision", "span_note", "rest_of_document") if a[k])],
            ["problem", q["issue_type"], _q(plain(q["description"]))], ["status", q["status"], _q(plain(q["status_note"]))],
            *([["how_to_report", _q(plain(i["disclose"]))]] if "disclose" in i else []), *(["never", _q(plain(x))] for x in i.get("never", []) if not TO_OURSELVES.search(x)),
            ["holds_for", _q(plain(q["version_restriction"]["applies"]))],
            *(["printed_words", e["role"], e["document_id"], *([_q(e["instrument"])] if e.get("instrument") else []), _q(e["quote"])] for e in q["supporting_evidence"])))
    return rows


def render(gi, labels, relations, names):
    _need(gi.get("generation_input_version") == V.INPUT_VERSION, f"generation input {gi.get('generation_input_version')!r}")
    _need(isinstance(names, dict) and names.get("record_names_version") == RECORD_NAMES_VERSION and list(names["names"]) == [str(d) for d in wanted(gi)],
          "the record names are not of exactly this input's documents")
    bad = V.unlisted(gi)
    _need(not bad, f"fields the ledger does not know: {bad}")
    bad = check2(labels, gi) + check_relations(relations, gi)
    _need(not bad, f"labels: {bad[:3]}")
    _need(gi["boundary"] == BOUNDARY, "the boundary statement changed")
    key, name, ids, editions, lab = _key(gi), periods(gi), _Ids("L"), _Ids("G"), labels["labels"]
    sids = {k: f"S{n}" for n, k in enumerate(_statement_ids(lab), 1)}
    cits = [(e, s) for e in gi["evidence"] for s in e["sources"]]
    docs, on_doc, on_seg, on_cit = _levels(gi, {s["citation_id"]: _facts(s, lab[s["citation_id"]], ids, editions, sids) for _, s in cits})
    cite = can_cite(gi)
    rows = _head(gi, name) + _notes(gi, name) + [_row(["can_cite", *cite])]
    for d, xs in docs.items():
        s = xs[0][1]
        meta = [[x[k] for k in ("title", "rbi_ref", "dept_ref", "issue_date", "corpus", "page_identity")] for _, x in xs]
        _need(all(m == meta[0] for m in meta), f"document {d} has different metadata on two citations")
        rows.append(_row(["document", d], ["title", _q(s["title"])], ["refs", _q(s["rbi_ref"]), _q(s["dept_ref"])], ["issued", s["issue_date"]], *on_doc.get(d, [])))
        rows += [_row(["document", d, "in", name[seg]], *cells) for (x, seg), cells in on_seg.items() if x == d and cells]
    reach = {sids[(st["chunk_id"], st["quote"])]: st["reach"] for lb in lab.values() for st in [lb["statement"]] if st}
    rows += [_row(["whom_it_covers", i], ["speaks_for", STATEMENT_REACH[reach[i]]] if STATEMENT_REACH[reach[i]] else None, [_q(quote)]) for (_, quote), i in sids.items()]
    passages, cmap = {}, {}
    for e in gi["evidence"]:
        _need(e["content_type"] == "source_text" and e["role"] in ROLES, f"{e['card_id']}: content type or role")
        _need(e["supports_applicable_rule"] == (e["role"] == "applicable_rule_evidence"), f"{e['card_id']}: support does not follow from role")
        new = e["text"] not in passages
        p = passages.setdefault(e["text"], f"P{len(passages) + 1}")
        rows.append(_row(["passage", p, name[e["segment_id"]]], [ROLES[e["role"]]], None if new else ["printed_above"], ["is_the_paragraph_asked_for"] if e["resolves_requested_reference"] else None))
        for s in e["sources"]:
            c, spans = s["citation_id"], [x["text_span"] for x in s["pieces"]]
            ex = lab[c]["passage_exclusion"]
            rows.append(_row([c, "document", s["document_id"]], ["clause", _q(s["clause_ref"])], *on_cit[c],
                             *([["heading_excludes", _q(ex["quote"]), *(_category(g) for g in ex["categories"])]] if ex else []),
                             *([["excludes_only_part", _q(ex["subset_qualifier"])]] if ex and ex["subset_qualifier"] else []),
                             ["has_source_warning"] if s["source_quality_warnings"] else None,
                             *(["only_characters", *x] for x in (spans if spans != [[0, len(e["text"])]] else []))))
            cmap[c] = {"document_id": s["document_id"], "segment_id": e["segment_id"], "card_id": e["card_id"], "passage": p, "page_identity": s["page_identity"]}
        if new:
            rows.append(f"<<<{p} {key}\n{e['text']}\n{p} {key}>>>")
    rows += [_row(["other_circular", int(d)], *([["title", _q(n["title"])], ["refs", _q(n["rbi_ref"]), _q(n["dept_ref"])], ["issued", n["issue_date"]]] if n["state"] == "held" else
                                               [["not_identified" if n["state"] == "identity_not_verified" else "text_not_held"]])) for d, n in names["names"].items()]
    rows += _relations(gi, relations) + _other_records(gi, name) + _warnings(gi)
    return {"view_version": VIEW4_VERSION, "production_eligible": False, "purpose": "development input; the production decision is open",
            "scope_label_version": SCOPE_LABEL2_VERSION, "record_names_version": RECORD_NAMES_VERSION, "relation_label_version": RELATION_LABEL_VERSION,
            "key": key, "text": "\n".join(rows), "can_cite": cite,
            "id_map": {"links": {v: k for k, v in ids.items()}, "editions": {v: k for k, v in editions.items()}, "citations": cmap, "periods": {v: k for k, v in name.items()},
                       "statements": {sids[(st["chunk_id"], st["quote"])]: dict(st) for lb in lab.values() for st in [lb["statement"]] if st}},
            "generation_input_digest": digest(gi), "bundle_digest": gi["bundle_digest"]}


def program_text(text):
    """The text without passages and without quoted strings: only what this program wrote itself, and its own sentences."""
    text = re.sub(r"(?ms)^<<<(P\d+ \S+)$.*?^\1>>>$", "", text)
    own = {_atom(_q(x)) for x in [*NOTES.values(), *DATE_LIMITS.values()]}
    return re.sub(r'"(?:[^"\\]|\\.)*"', lambda m: m[0] if m[0] in own or "The statement names" in m[0] else '""', text)


def check(view, gi, labels, relations, names):
    from src.generate import model_view4_check
    return model_view4_check.check(view, gi, labels, relations, names)
