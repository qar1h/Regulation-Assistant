"""S6 graph and source-quality annotation (`src/retrieve/annotate.py`, checker `annotate_check.py`).

    ./venv/Scripts/python.exe -m tests.test_annotate              # synthetic + real data
    ./venv/Scripts/python.exe -m tests.test_annotate --synthetic

Synthetic: a small graph whose every relationship is one case of the S6 brief (whole replacement
with a stated, an assumed and an unavailable date; an amendment that does not close;
consolidation; a reference-only, an outside-corpus and an other-endpoint identity; a quotation; a
multi-step chain; a partial withdrawal), S5 handoffs from the synthetic retriever of
`test_search`, and S7 results from the FakeScorer of `test_rerank`. No model is loaded.

Real data: the real graph, relationship files and registry; S5 handoffs for the development
phrasings (query encoder only, as `test_search` does) and S7 with the FakeScorer. Never the gold
questions, answers or evidence.
"""
import copy
import dataclasses
import json
import sys
import types
from datetime import date as D

from src.retrieve import annotate as A
from src.retrieve import annotate_check as AC
from src.retrieve import rerank as RR
from src.retrieve import settings as ST
from src.retrieve.contracts import DateSource, EligibilityConfig, Intent
from src.retrieve.excluded import ExcludedLookup
from tests.test_rerank import FakeScorer
from tests.test_search import OPEN, mk, pq, retriever, vec

CFG = ST.load_annotate()
RCFG = ST.load_rerank()
GCFG = EligibilityConfig.DATES_AND_GRAPH


def url(n, ep="NotificationUser.aspx"):
    return f"https://rbi.org.in/Scripts/{ep}?Id={n}&Mode=0"


def doc(n, title=None, issue="2010-01-01"):
    return {"id": n, "title": title or f"Circular {n}", "url": url(n), "issue_date": issue,
            "status": "withdrawn"}


DOCS = {n: doc(n) for n in list(range(501, 522)) + [530, 531, 532, 533, 534]}
DOCS[520] = doc(520, "Prudential norms for widgets", "2012-01-01")
DOCS[521] = doc(521, "Prudential norms for widgets", "2014-01-01")


def rel(superseding, superseded, rtype="replaces", scope="whole", attribution="direct", closes=False,
        basis="assumed_from_issue_date", eff=None, closing=None, sup_issue=None, provision=None,
        key=None, link=None, id_source="hyperlink"):
    items = [{"evidence": "quoted text", "heading": "Annex", "source": "annex_link", "target_date": None,
              "target_ref": key, "target_url": link}] if link else []
    return {"superseding_id": superseding, "superseded_id": superseded, "superseded_key": key,
            "superseded_ref": key, "superseded_refs": [key] if key else [], "superseded_title": None,
            "superseded_id_source": id_source if superseded is not None else None,
            "superseding_ref": f"REF/{superseding}", "relation_type": rtype, "scope": scope,
            "provision": provision, "provision_effective_from": None, "attribution": attribution,
            "superseding_issue_date": sup_issue, "effective_from": eff, "effective_from_status": "x",
            "effective_date_established": basis == "stated", "stated_dates": [],
            "provision_overrides": [], "commencement_complex": False, "date_basis": basis,
            "superseded_issued_later": False, "closes_superseded": closes, "closing_date": closing,
            "era": "x", "primary_source": "annex_link" if link else "prose",
            "all_sources": ["annex_link" if link else "prose"], "signal_type": "edge",
            "phrase": None, "on_official_list": False, "official_list_match": None,
            "reference_names_id": None, "source_disagreement": "", "n_superseding_candidates": 1,
            "superseding_candidates": [], "evidence": "quoted text", "evidence_items": items}


RELS = [
    rel(502, 501, closes=True, basis="stated", eff="2021-04-01", closing="2021-04-01",
        sup_issue="2021-03-01", link=url(501)),                                         # 0 stated
    rel(504, 503, closes=True, basis="assumed_from_issue_date", eff="2019-06-01",
        sup_issue="2019-06-01", link=url(503)),                                         # 1 assumed
    rel(506, 505, closes=True, basis="publication_date_unavailable", eff="2018-01-01",
        sup_issue="2018-01-01", link=url(505)),                                         # 2 unavailable
    rel(508, 507, "amends", "part", basis="stated", eff="2017-01-01", provision="para 4",
        link=url(507)),                                                                  # 3 amendment
    rel(510, 509, "consolidates", "unspecified", basis="inherited_from_older_instrument",
        eff="2010-01-01", link=url(509)),                                                # 4 consolidation
    rel(511, None, closes=True, basis="stated", eff="2015-03-27", closing="2015-03-27",
        sup_issue="2015-03-01", key="dbod.no.1/2000"),                                   # 5 reference only
    rel(512, 99999, "replaces", "unspecified", basis="unknown", link=url(99999)),        # 6 outside corpus
    rel(513, 514, "consolidates", "unspecified", basis="assumed_from_issue_date", eff="2012-01-01",
        link=url(514, "BS_CircularIndexDisplay.aspx")),                                  # 7 other endpoint
    rel(515, 501, attribution="reprinted", closes=True, basis="stated", eff="2021-04-01",
        closing="2021-04-01", link=url(501)),                                            # 8 quotation
    rel(516, 517, "replaces", "whole", basis="assumed_from_issue_date", eff="2016-01-01",
        sup_issue="2016-01-01", id_source="official_list"),                              # 9 official list
    rel(518, 502, closes=True, basis="stated", eff="2023-01-01", closing="2023-01-01",
        sup_issue="2022-12-01", link=url(502)),                                          # 10 chain step 2
    rel(519, 507, "partially_withdraws", "part", basis="stated", eff="2018-06-01",
        provision="para 7", link=url(507)),                                              # 11 partial withdrawal
]
WD = {501: {"document_id": 501, "withdrawn_on": "2025-11-28", "fully_withdrawn_on": "2025-11-28",
            "events": [{"withdrawn_on": "2025-11-28", "date_basis": "stated", "circular_ref": "RBI/2025-26/100",
                        "instrument_ref": None, "list": "t", "list_row": 1}]}}
REG = [{"registry_id": "SQ-T1", "registry_version": "t", "document_id": 530,
        "scope": {"kind": "unit", "unit_ids": ["530::clau-3"], "provision": "paragraph 3", "span": None},
        "issue_type": "internally_inconsistent_text", "status": "unresolved",
        "downstream_interpretation": {"disclose": True, "silently_correct": False},
        "affects": {"eligibility": False, "ranking": False, "refusal": False, "text": False}}]


def graph(rels=RELS):
    return A.GraphIndex(rels, None, DOCS, {}, WD, files={"synthetic": "1"})


def registry(entries=REG, enabled=True):
    return A.Registry(entries, enabled, "fp-t" if enabled else None, "t.jsonl")


def evidence(d, cfg=GCFG, rels=RELS):
    fake = types.SimpleNamespace(sources=types.SimpleNamespace(documents=DOCS, live_documents={},
                                                              withdrawals=WD, relationships=rels))
    return ExcludedLookup.document_evidence(fake, d, cfg)


def end(on, by, basis="stated"):
    return {"on": on, "reason": "replaced_by", "basis": basis, "by_document_id": by, "reference": None,
            "uncertain_until": None}


def set_end(s5, entry_id, we):
    for s in s5["searches"].values():
        for c in s["pool"]:
            for m in c["members"]:
                if m["entry_id"] == entry_id:
                    m["units"] = [{"unit_id": u, "window_end": we} for u in m["cited_units"]]


SAME = "Lending against shares shall be limited to 50 per cent of the value of the shares."
ENTS = [mk("501::clau-1", 501, "Digital lending guidelines: loans shall be disbursed to the borrower.", OPEN),
        mk("503::clau-1", 503, "Fair practices code for widget lenders.", OPEN),
        mk("505::clau-1", 505, "Gold loans: loan to value shall not exceed 75 per cent.", OPEN),
        mk("507::clau-4", 507, "Paragraph 4: the exposure limit is 15 per cent.", OPEN, clause_ref="4. Exposure"),
        mk("509::clau-1", 509, "Reporting returns shall be filed quarterly.", OPEN),
        mk("520::clau-1", 520, "Widget prudential norm edition one.", OPEN),
        mk("521::clau-1", 521, "Widget prudential norm edition two.", OPEN),
        mk("530::clau-3", 530, SAME, OPEN, clause_ref="3. Loans against shares"),
        mk("531::clau-3", 531, SAME, OPEN, clause_ref="3. Loans against shares"),
        mk("532::clau-1", 532, "Unrelated text on deposits.", OPEN),
        mk("511::clau-1", 511, "These directions supersede the earlier circular on deposits.", OPEN),
        mk("513::clau-1", 513, "Master circular consolidating earlier instructions.", OPEN)]
VECS = [vec(1.0, 0.05 * (i + 1)) for i in range(len(ENTS))]


def build(parsed, inject=None, ents=ENTS, vecs=VECS):
    r, client = retriever(ents, vecs)
    s5 = r.retrieve(parsed)
    if inject:
        inject(s5)
    s7 = RR.Reranker(FakeScorer(), RCFG).rerank(s5, r.data).result
    client.close()
    return s5, s7


def raises(f, exc=Exception):
    try:
        f()
    except exc:
        return True
    return False


def items(ann, doc_id=None):
    return [(it, m) for s in ann["segments"] for it in s["items"] for m in it["members"]
            if doc_id is None or m["document_id"] == doc_id]


def synthetic(check):
    g, reg = graph(), registry()
    print("relationship records: identity, direction, closure and dates")
    ids = g.ids
    check("every relationship gets a distinct derived id", len(set(ids)), len(RELS))
    r0 = g.record(ids[0])
    check("whole stated replacement: direction, closure on its stated date, headline",
          (r0["superseding"]["document_id"], r0["superseded"]["document_id"], r0["superseded"]["identity"],
           r0["closure"]["closure_capable"], r0["closure"]["closure_on"], r0["closure"]["label"],
           r0["dates"]["date_kind"], r0["closure"]["admitted_by_configurations"]),
          (502, 501, "link_matches_document", True, "2021-04-01", "headline", "source_stated",
           ["dates_and_graph", "dates_and_graph_assumed_dates", "sensitivity_unverified_closures"]))
    r1, r2 = g.record(ids[1]), g.record(ids[2])
    check("assumed date: closure labelled, admitted only by the labelled configurations",
          (r1["closure"]["label"], r1["dates"]["date_kind"], r1["dates"]["closing_date"],
           r1["closure"]["admitted_by_configurations"]),
          ("labelled_assumed_dates", "assumed_issue_date", None,
           ["dates_and_graph_assumed_dates", "sensitivity_unverified_closures"]))
    check("unavailable date: sensitivity only",
          (r2["closure"]["label"], r2["dates"]["date_kind"], r2["closure"]["admitted_by_configurations"]),
          ("sensitivity_only", "publication_date_unknown", ["sensitivity_unverified_closures"]))
    r3, r4 = g.record(ids[3]), g.record(ids[4])
    check("amendment of a part: never closes; its provision and stated date kept",
          (r3["closure"]["closure_capable"], r3["closure"]["why_not_closing"], r3["provision"],
           r3["dates"]["relationship_date"], r3["scope"]), (False, "does_not_close", "para 4", "2017-01-01", "part"))
    check("consolidation: never closes, and its date is the older instrument's",
          (r4["closure"]["closure_capable"], r4["relation_type"], r4["dates"]["date_kind"]),
          (False, "consolidates", "inherited_from_older_instrument"))
    r5, r6, r7 = g.record(ids[5]), g.record(ids[6]), g.record(ids[7])
    check("reference only: unresolved, out of the corpus, never joined to a document",
          (r5["superseded"]["identity"], r5["superseded"]["resolved"], r5["superseded"]["document_id"],
           r5["closure"]["closure_capable"]), ("reference_only", False, None, True))
    check("an id outside the corpus stays unresolved",
          (r6["superseded"]["identity"], r6["superseded"]["resolved"]), ("document_id_outside_corpus", False))
    check("a link to another endpoint with the same number is not taken for the corpus page",
          (r7["superseded"]["identity"], r7["superseded"]["resolved"]), ("link_endpoint_differs", False))
    check("...and is not indexed under that document", [x for x in g.by_doc.get(514, [])], [])
    r8, r9 = g.record(ids[8]), g.record(ids[9])
    check("a quotation of an earlier replacement: never closes", (r8["statement_kind"],
          r8["closure"]["why_not_closing"], g.role(ids[8], 515), g.role(ids[8], 501)),
          ("quotation", "attribution_reprinted", "quotes_replacement_of_earlier", "quoted_as_replaced"))
    check("joined by the official list without a link: resolved, basis recorded",
          (r9["superseded"]["identity"], r9["superseded"]["resolved"], r9["closure"]["closure_capable"]),
          ("joined_by_official_list", True, False))
    check("roles by direction", [g.role(ids[i], d) for i, d in ((0, 502), (0, 501), (3, 508), (3, 507),
                                                                 (4, 510), (4, 509), (11, 519), (11, 507))],
          ["replaces_earlier", "replaced_by_later", "amends_other", "amended_by", "consolidates_other",
           "consolidated_into", "partially_withdraws_other", "partially_withdrawn_by"])
    ch = g.chain(501, 6)
    check("a two-step chain over closure-capable relationships is flagged multi-step",
          ([s["document_id"] for s in ch["steps"]], ch["multi_step_path"]), ([502, 518], True))
    check("...bounded by depth", [s["document_id"] for s in g.chain(501, 1)["steps"]], [502])
    check("a partial withdrawal and an amendment are not chain steps", g.chain(507, 6)["steps"], [])
    dup = RELS + [copy.deepcopy(RELS[0])]
    check("two records with one natural key are refused", raises(lambda: graph(dup), A.AnnotateError), True)

    print("temporal position: boundaries and unknown dates")
    T = A.temporal
    check("a date on the segment's first day has occurred by it",
          T(r0, D(2021, 4, 1), D(2021, 4, 30))["presentation"], "occurred_by_segment_source_stated")
    check("a date on its last day falls within it",
          T(r0, D(2021, 3, 1), D(2021, 4, 1))["relative_to_segment"], "within_segment")
    check("the day after the segment is later: retrospective context only",
          T(r0, D(2021, 3, 1), D(2021, 3, 31)), {"relative_to_segment": "after_segment",
                                                  "presentation": "later_known_retrospective_only"})
    check("an assumed date is said to have occurred only if the assumption holds",
          T(r1, D(2020, 1, 1), D(2020, 1, 1))["presentation"], "occurred_by_segment_if_assumed_date_holds")
    check("an unavailable date is unverified", T(r2, D(2020, 1, 1), D(2020, 1, 1))["presentation"],
          "timing_unverified_publication_date_unknown")
    check("an inherited date is not the relationship's: timing unknown",
          T(r4, D(2020, 1, 1), D(2020, 1, 1))["presentation"], "timing_unknown_not_assumed_to_have_occurred")
    check("no date at all: never assumed to have occurred", T(r6, D(2020, 1, 1), D(2020, 1, 1))["presentation"],
          "timing_unknown_not_assumed_to_have_occurred")
    check("an undated request places nothing in time", T(r0, None, None)["presentation"], "no_requested_date")

    print("S5 and S7 annotation of one supported date")
    parsed = pq("What did the guidelines say on lending against shares and digital lending?",
                as_of=D(2020, 1, 1), named=(501,))

    def inj(s5):
        set_end(s5, "501::clau-1", end("2021-04-01", 502))
        s5["relationship_evidence"] = [evidence(501)]
        seg = s5["endpoints"][0]["segments"][0]
        seg["coexisting_editions"] = [
            {"group": "prudential norms widgets", "basis": "inferred_series", "never_excludes": True,
             "documents": [{"document_id": 521, "issue_date": "2014-01-01", "in_pool": True},
                           {"document_id": 520, "issue_date": "2012-01-01", "in_pool": True}]},
            {"group": "exposure", "basis": "inferred_series", "never_excludes": True,
             "documents": [{"document_id": 508, "issue_date": None, "in_pool": False},
                           {"document_id": 507, "issue_date": "2010-01-01", "in_pool": True}]}]
        seg["excluded_evidence"] = {"named_documents": [], "named_paragraphs": [], "keyword_matches": [
            {"unit_id": "533::clau-1", "document_id": 533, "kind": "text_unavailable",
             "decision": {"reason": "text_newer_than_date", "exclusion": None, "closures_withheld": []},
             "supports_applicable_rule": False, "may_support": []}]}

    s5, s7 = build(parsed, inj)
    s5_before, s7_before = copy.deepcopy(s5), copy.deepcopy(s7)
    a5, a7 = A.annotate(s5, g, reg, CFG), A.annotate(s7, g, reg, CFG)
    check("the checker passes on the S5 annotation", AC.check(a5, s5, g, reg, CFG), [])
    check("the checker passes on the S7 annotation", AC.check(a7, s7, g, reg, CFG), [])
    check("annotation changes neither input", (s5 == s5_before, s7 == s7_before), (True, True))
    check("one implementation: S7 annotates a subset of the S5 pool's documents, each identically",
          (set(a7["documents"]) <= set(a5["documents"]),
           all(a5["documents"][d] == v for d, v in a7["documents"].items()),
           all(a5["relationships"][i] == v for i, v in a7["relationships"].items())), (True, True, True))
    m5 = {(m["entry_id"]): m for _, m in items(a5)}
    check("...and every member S7 lists carries the S5 annotation of that member",
          all(m == m5[m["entry_id"]] for _, m in items(a7)), True)
    check("S5 items are the pool, in pool order",
          [it["text_hash"] for it in a5["segments"][0]["items"]],
          [c["text_hash"] for c in s5["searches"][s5["endpoints"][0]["segments"][0]["search_key"]]["pool"]])
    s7seg = s7["segments"][0]
    check("S7 items are its lists, in order", [(it["list"], it["text_hash"]) for it in a7["segments"][0]["items"]],
          [(n, x["text_hash"]) for n in A.S7_LISTS for x in s7seg[n]]
          + [("named_document_remaining", h) for _, hs in sorted(s7seg["named_document_remaining"].items()) for h in hs])
    m501 = [m for _, m in items(a5, 501)][0]
    check("an eligibility closure is linked to its relationship and marked later than the segment",
          [(c["relationship_ids"], c["relative_to_segment"]) for c in m501["eligibility_closure"]],
          [([ids[0]], "closes_after_segment")])
    pos = {p["relationship_id"]: p["presentation"] for p in m501["relationships"]}
    check("on 2020-01-01 the 2021 replacement is retrospective only; the quotation and chain kept apart",
          (pos[ids[0]], pos[ids[8]]), ("later_known_retrospective_only", "later_known_retrospective_only"))
    m505 = [m for _, m in items(a5, 505)][0]
    check("the unavailable-date replacement is unverified, not occurred",
          [p["presentation"] for p in m505["relationships"]], ["timing_unverified_publication_date_unknown"])
    m507 = [m for _, m in items(a5, 507)][0]
    check("amendment and partial withdrawal of 507: roles kept, it is not closed",
          (sorted(p["role"] for p in m507["relationships"]), m507["eligibility_closure"]),
          (["amended_by", "partially_withdrawn_by"], []))
    m509 = [m for _, m in items(a5, 509)][0]
    check("consolidation: consolidated_into, timing unknown, no closure",
          ([(p["role"], p["presentation"]) for p in m509["relationships"]], m509["eligibility_closure"]),
          ([("consolidated_into", "timing_unknown_not_assumed_to_have_occurred")], []))
    check("a reference-only and an other-endpoint target are listed as unresolved on the acting document",
          (a5["documents"]["511"]["unresolved_relationships"], a5["documents"]["513"]["unresolved_relationships"]),
          ([ids[5]], [ids[7]]))
    d532 = a5["documents"]["532"]
    check("no known relationship: said so, with the incompleteness limitation",
          (d532["relationship_status"], d532["limitation"] == A.NO_RELATIONSHIP), ("no_known_relationship", True))
    eds = a5["segments"][0]["coexisting_editions"]
    check("editions with no relationship: kept, the graph does not settle which replaced which",
          (eds[0]["graph_links_between_editions"], eds[0]["closure_between_editions"], eds[0]["never_excludes"],
           eds[0]["limitation"] == A.EDITION_LIMIT), ([], False, True, True))
    check("editions linked by an amendment: the link is shown and is not a closure",
          [(l["relation_type"], l["closure_capable"]) for l in eds[1]["graph_links_between_editions"]],
          [("amends", False)])
    grp = [it for it, m in items(a5, 530)][0]
    check("identical text: the warning is on 530 only, never on 531",
          ({m["entry_id"]: [w["registry_id"] for w in m["source_quality_warnings"]] for m in grp["members"]},
           grp["members_with_source_quality_warnings"]),
          ({"530::clau-3": ["SQ-T1"], "531::clau-3": []}, ["530::clau-3"]))
    check("the warning keeps its unit scope and affects nothing",
          (grp["members"][0]["source_quality_warnings"][0]["scope"]["unit_ids"],
           grp["members"][0]["source_quality_warnings"][0]["affects"]),
          (["530::clau-3"], {"eligibility": False, "ranking": False, "refusal": False, "text": False}))
    ev = a5["relationship_evidence"][0]
    check("relationship evidence for 501: replacement and quotation, never an applicable rule",
          sorted((it["evidence_kind"], it["role"], it["supports_applicable_rule"], it["inferred"]) for it in ev["items"]),
          [("quotes_an_earlier_replacement", "quoted_as_replaced", False, False),
           ("states_replacement", "replaced_by_later", False, False)])
    check("its withdrawal event is kept as withdrawal evidence",
          (a5["documents"]["501"]["withdrawal"]["evidence_kind"], ev["withdrawal_events"]),
          ("documents_withdrawal", 1))
    ex = a5["segments"][0]["excluded_evidence"]
    check("unavailable content is labelled so and supports nothing",
          [(x["unit_id"], x["evidence_kind"], x["supports_applicable_rule"]) for x in ex],
          [("533::clau-1", "explains_unavailable_content", False)])
    check("the registry fingerprint and graph fingerprint are recorded",
          (a5["registry"]["fingerprint"], a5["graph"]["fingerprint"] == g.fingerprint), ("fp-t", True))

    print("a requested date after the closure: excluded evidence keeps the applied closure")
    parsed2 = pq("What did the digital lending guidelines say?", as_of=D(2022, 1, 1), named=(501,))
    ents2 = [mk("501::clau-1", 501, ENTS[0].text, [(D(2010, 1, 1), D(2021, 4, 1))])] + ENTS[1:]

    def inj2(s5):
        s5["endpoints"][0]["segments"][0]["excluded_evidence"] = {
            "named_documents": [], "named_paragraphs": [], "keyword_matches": [
                {"unit_id": "501::clau-1", "document_id": 501, "kind": "legal_end",
                 "decision": {"reason": "replaced_by", "closures_withheld": [],
                              "exclusion": {"reason": "replaced_by", "reason_date": "2021-04-01",
                                            "basis": "stated", "by_document_id": 502}},
                 "supports_applicable_rule": False, "may_support": ["withdrawal_or_replacement_claim"]}]}
        s5["relationship_evidence"] = [evidence(501)]
    s5b, s7b = build(parsed2, inj2, ents=ents2)
    b7 = A.annotate(s7b, g, reg, CFG)
    x = b7["segments"][0]["excluded_evidence"][0]
    check("the closure eligibility applied is preserved with its relationship, already closed",
          (x["evidence_kind"], x["eligibility_closure"]["relationship_ids"],
           x["eligibility_closure"]["relative_to_segment"], x["supports_applicable_rule"]),
          ("documents_legal_end", [ids[0]], "closed_on_or_before_segment", False))
    pos = {p["relationship_id"]: p["presentation"] for p in x["relationships"]}
    check("...on 2022-01-01 the stated replacement and its quotation have occurred",
          (pos[ids[0]], pos[ids[8]]), ("occurred_by_segment_source_stated", "occurred_by_segment_source_stated"))
    m502 = [m for _, m in items(b7, 502)]
    check("...while 502's own 2023 replacement (the chain's second step) is later context only",
          {p["presentation"] for m in m502 for p in m["relationships"] if p["relationship_id"] == ids[10]},
          {"later_known_retrospective_only"} if m502 else set())
    check("the checker passes", AC.check(b7, s7b, g, reg, CFG), [])
    b7a = A.annotate(s7b, g, reg, CFG)
    s7c = copy.deepcopy(s7b)
    s7c["retrieval"]["config"]["eligibility"] = "dates_only"
    c7 = A.annotate(s7c, g, reg, CFG)
    check("whether the configuration admits a closure follows CLOSURE_BASES_ALLOWED",
          (b7a["relationships"][ids[0]]["closure"]["admitted_by_this_configuration"],
           c7["relationships"][ids[0]]["closure"]["admitted_by_this_configuration"],
           b7a["relationships"][ids[1]]["closure"]["admitted_by_this_configuration"]), (True, False, False))

    print("snapshot gap: named-document evidence keeps its role; nothing is promoted")
    gents = [mk("533::clau-1", 533, "Named document text for the gap.", OPEN),
             mk("534::clau-1", 534, "Other withdrawn text in the gap.", OPEN)]
    s5g, s7g = build(pq("What did circular 533 provide?", as_of=D(2026, 1, 15), named=(533,)),
                     ents=gents, vecs=[vec(1.0, 0.1), vec(1.0, 0.2)])
    g7 = A.annotate(s7g, g, reg, CFG)
    gs = g7["segments"][0]
    check("gap segment: document-text evidence and context in their own lists, none supporting",
          (gs["status"], sorted((it["list"], it["supports_applicable_rule"], it["evidence_role"]) for it in gs["items"])),
          ("snapshot_gap", [("context_evidence", False, "not_supporting"),
                            ("document_text_evidence", False, "named_document_text_only")]))
    check("the unscored context keeps its not_scored record",
          [it["score"]["status"] for it in gs["items"] if it["list"] == "context_evidence"], ["not_scored"])
    check("the checker passes on the gap", AC.check(g7, s7g, g, reg, CFG), [])
    bad = copy.deepcopy(g7)
    [it for it in bad["segments"][0]["items"] if it["list"] == "context_evidence"][0]["supports_applicable_rule"] = True
    check("negative: gap context promoted to applicable-rule support is caught",
          any("promoted" in p or "gap evidence supports" in p for p in AC.check(bad, s7g, g, reg, CFG)), True)

    print("undated relationship and official-link requests")
    up = pq("Which circular replaced circular 501, and did RBI officially say so?", intent=Intent.RELATIONSHIP,
            source=DateSource.NONE, named=(501,))
    up = dataclasses.replace(up, plan=dataclasses.replace(up.plan, wants_official_link=True))

    def inj3(s5):
        s5["relationship_evidence"] = [evidence(501)]
        s5["document_candidates"] = {"chosen": None, "candidates": [
            {"document_id": 502, "score": 1.0, "matched_tokens": [], "evidence": evidence(502)},
            {"document_id": 532, "score": 0.5, "matched_tokens": [], "evidence": evidence(532)}]}
    s5u, s7u = build(up, inj3)
    for kind, res in (("S5", s5u), ("S7", s7u)):
        au = A.annotate(res, g, reg, CFG)
        check(f"{kind} undated: no segment; relationship evidence undated; candidates never chosen",
              (au["segments"], [p["presentation"] for it in au["relationship_evidence"][0]["items"]
                                for p in it["per_endpoint"]],
               [c["chosen"] for c in au["document_candidates"]]),
              ([], ["no_requested_date", "no_requested_date"], [False, False]))
        check(f"{kind} official-link request: what our records hold, no invented link",
              [(d["document_id"], len(d["relationships_in_records"])) for d in
               au["official_relationship_request"]["documents"]], [(501, 2)])
        check(f"{kind} checker passes", AC.check(au, res, g, reg, CFG), [])
    au = A.annotate(s5u, g, reg, CFG)
    check("a candidate with no relationship says so",
          au["document_candidates"][1]["relationship_evidence"][0]["limitation"], A.NO_RELATIONSHIP)

    print("S5 joined by bare id: an identity the graph does not resolve stays unverified")
    def inj4(s5):
        s5["relationship_evidence"] = [evidence(514)]
    s5e, _ = build(pq("What did circular 514 say?", as_of=D(2020, 1, 1), named=(514,)), inj4)
    ae = A.annotate(s5e, g, reg, CFG)
    check("the other-endpoint row is identity_unverified",
          [(it["role"], it["identity_verified"]) for it in ae["relationship_evidence"][0]["items"]],
          [("identity_unverified", False)])
    check("...and 514 has no relationship of its own", ae["documents"]["514"]["relationship_status"],
          "no_known_relationship")
    check("checker passes", AC.check(ae, s5e, g, reg, CFG), [])

    print("registry disabled")
    off = registry([], enabled=False)
    cfg_off = dataclasses.replace(CFG, registry_enabled=False)
    ao = A.annotate(s5, g, off, cfg_off)
    check("no warning anywhere, and the run says the registry was off",
          (sum(len(m["source_quality_warnings"]) for _, m in items(ao)),
           "source_quality_registry_disabled" in [l["code"] for l in ao["limitations"]]), (0, True))
    check("checker passes", AC.check(ao, s5, g, off, cfg_off), [])
    check("a registry state that is not the configured one is refused",
          raises(lambda: A.annotate(s5, g, off, CFG), A.AnnotateError), True)
    check("duplicate registry ids are refused", raises(lambda: registry(REG + REG), A.AnnotateError), True)
    check("input that is neither S5 nor S7 is refused", raises(lambda: A.annotate({}, g, reg, CFG), A.AnnotateError), True)

    print("checker negatives")
    def neg(label, mutate, want, ann=a7, res=s7):
        bad = copy.deepcopy(ann)
        r = copy.deepcopy(res)
        mutate(bad, r)
        got = AC.check(bad, r, g, reg, CFG)
        check(f"negative: {label}", any(want in p for p in got), True)

    def first_item(a, doc_id):
        return [(it, m) for s in a["segments"] for it in s["items"] for m in it["members"] if m["document_id"] == doc_id][0]

    neg("the input is changed", lambda a, r: r["segments"][0].update(status="x"), "input result changed")
    neg("a relationship id that is not in the records",
        lambda a, r: first_item(a, 501)[1]["relationships"].append({"relationship_id": "rel:0000", "role": "x",
                                                                    "relative_to_segment": "x", "presentation": "x"}),
        "not in the records")
    neg("direction reversed", lambda a, r: a["relationships"][ids[0]].update(
        superseding={**a["relationships"][ids[0]]["superseding"], "document_id": 501}), "direction or endpoints")
    neg("an invented closure", lambda a, r: a["relationships"][ids[3]]["closure"].update(closure_capable=True),
        "closure was invented")
    neg("an invented closing date", lambda a, r: a["relationships"][ids[1]]["dates"].update(closing_date="2019-06-01"),
        "closing date differs")
    neg("an invented relationship date", lambda a, r: a["relationships"][ids[4]]["dates"].update(
        relationship_date="2011-01-01"), "date or date kind")
    neg("an unresolved identity presented as resolved",
        lambda a, r: a["relationships"][ids[5]]["superseded"].update(resolved=True), "unresolved identity")
    neg("a provenance field changed", lambda a, r: a["relationships"][ids[0]]["sources"].update(primary="list"),
        "differs from its record")
    neg("a later relationship shown as occurred",
        lambda a, r: [p.update(presentation="occurred_by_segment_source_stated", relative_to_segment="on_or_before_segment")
                      for p in first_item(a, 501)[1]["relationships"] if p["relationship_id"] == ids[0]],
        "later relationship is shown as having occurred")
    neg("an undated relationship placed in time",
        lambda a, r: [p.update(presentation="occurred_by_segment_source_stated") for p in first_item(a, 509)[1]["relationships"]],
        "no date of its own")
    neg("a warning copied to the other member of an identical-text group",
        lambda a, r: [m.update(source_quality_warnings=copy.deepcopy(first_item(a, 530)[1]["source_quality_warnings"]))
                      for it, m in [first_item(a, 531)]], "another member of an identical-text group")
    neg("a warning dropped", lambda a, r: first_item(a, 530)[1].update(source_quality_warnings=[]),
        "differ from the registry")
    neg("an item dropped", lambda a, r: a["segments"][0]["items"].pop(), "added or dropped")
    neg("items reordered", lambda a, r: a["segments"][0]["items"].reverse(), "reordered")
    neg("an extended item promoted to ordinary",
        lambda a, r: [it.update(list="ordinary_evidence") for it in a["segments"][0]["items"]
                      if it["list"] == "extended_evidence"][:1], "moved to another list")
    neg("a score changed", lambda a, r: a["segments"][0]["items"][0]["score"].update(logit=99.0), "copied field score")
    neg("a rerank position changed", lambda a, r: a["segments"][0]["items"][0].update(rerank_position=99),
        "copied field rerank_position")
    neg("a member added", lambda a, r: a["segments"][0]["items"][0]["members"].append(
        copy.deepcopy(a["segments"][0]["items"][0]["members"][0])), "membership changed")
    neg("validity changed", lambda a, r: first_item(a, 501)[1].update(validity={"x": 1}), "identity or validity")
    neg("a window end invented", lambda a, r: first_item(a, 503)[1]["eligibility_closure"].append(
        {"window_end": end("2019-06-01", 504, "assumed_from_issue_date"), "relationship_ids": [ids[1]],
         "relative_to_segment": "closed_on_or_before_segment"}), "not the card's window end")
    neg("a future window end shown as closed", lambda a, r: first_item(a, 501)[1]["eligibility_closure"][0].update(
        relative_to_segment="closed_on_or_before_segment"), "later window end is shown as already closed")
    neg("excluded evidence presented as supporting", lambda a, r: a["segments"][0]["excluded_evidence"][0].update(
        supports_applicable_rule=True), "supports an applicable rule", ann=a5, res=s5)
    neg("relationship evidence marked inferred", lambda a, r: a["relationship_evidence"][0]["items"][0].update(
        inferred=True), "supports a rule or is inferred")
    neg("an unverified S5 join presented as verified", lambda a, r: a["relationship_evidence"][0]["items"][0].update(
        identity_verified=True, role="consolidated_into"), "unverified identity", ann=ae, res=s5e)
    neg("a document candidate chosen", lambda a, r: a["document_candidates"][0].update(chosen=True),
        "candidate was chosen", ann=A.annotate(s5u, g, reg, CFG), res=s5u)
    neg("no-relationship status without its limitation", lambda a, r: a["documents"]["532"].pop("limitation"),
        "incompleteness limitation")
    neg("independence claimed", lambda a, r: a["documents"]["532"].update(note="verified independent"),
        "claims")
    neg("a multi-step path not flagged", lambda a, r: a["documents"]["501"]["chains"][0].update(multi_step_path=False),
        "multi-step path is not flagged")
    neg("an edition lost its limitation", lambda a, r: a["segments"][0]["coexisting_editions"][0].update(limitation=""),
        "limitation", ann=a5, res=s5)
    neg("an edition link that is not a recorded relationship",
        lambda a, r: a["segments"][0]["coexisting_editions"][0]["graph_links_between_editions"].append(
            {"relationship_id": ids[0], "superseding": 521, "superseded": 520}), "not a recorded relationship",
        ann=a5, res=s5)
    neg("a role relabelled", lambda a, r: a["documents"]["507"]["relationships"][0].update(role="replaced_by_later"),
        "roles differ")
    neg("a field no targeted check names (caught by recomputation)",
        lambda a, r: a.update(limitations=[]), "differs from a recomputation")


def real(check):
    print("\nreal graph, relationship files and registry")
    import time
    import tracemalloc
    from src.graph import build_source_quality as BSQ
    g = A.GraphIndex.load()
    reg = A.Registry.load(CFG)
    check("graph and relationship records agree edge for edge (676)", (len(g.ids), sum(g.edge_present.values())), (676, 676))
    rows, problems = BSQ.build()
    check("the registry file is exactly the builder's output, every entry verified",
          (problems, (A.ROOT / CFG.registry).read_text(encoding="utf-8") == BSQ.render(rows),
           [e["registry_id"] for e in reg.entries]), ([], True, ["SQ-0001"]))
    chunks, docs = BSQ.load_chunks(), BSQ.load_documents()
    bad_q = copy.deepcopy(BSQ.ENTRIES[0])
    bad_q["evidence"][0]["quote"] = bad_q["evidence"][0]["quote"] + " (altered)"
    check("negative: a tampered quotation fails registry verification", bool(BSQ.verify(bad_q, chunks, docs)), True)
    bad_u = copy.deepcopy(BSQ.ENTRIES[0])
    bad_u["evidence"][1]["raw_link"]["href"] = "NotificationUser.aspx?Id=9659&Mode=0#A"
    check("negative: a footnote link that is not in the raw page fails verification",
          bool(BSQ.verify(bad_u, chunks, docs)), True)
    rid = [i for i, r in zip(g.ids, g.relationships) if (r["superseded_id"], r["superseding_id"]) == (12382, 12848)]
    r = g.record(rid[0])
    check("12382 -> 12848: whole stated replacement, closing 2025-05-08, admitted by the default config",
          (r["relation_type"], r["scope"], r["closure"]["closure_on"], r["closure"]["label"],
           "dates_and_graph" in r["closure"]["admitted_by_configurations"]),
          ("replaces", "whole", "2025-05-08", "headline", True))
    diff = [g.record(i) for i in g.ids if g.record(i)["superseded"]["identity"] == "link_endpoint_differs"]
    check("the ten other-endpoint consolidation identities stay unresolved",
          (len(diff), {x["relation_type"] for x in diff}, any(x["superseded"]["resolved"] for x in diff)),
          (10, {"consolidates"}, False))
    from src.retrieve import eligibility as el
    check("closure capability is exactly closure_from_relationship's, never closes_superseded alone",
          [g.record(i)["closure"]["closure_capable"] for i in g.ids],
          [el.closure_from_relationship(r)[0] is not None for r in g.relationships])
    print(f"  (closure-capable: {sum(g.record(i)['closure']['closure_capable'] for i in g.ids)} of "
          f"{sum(bool(r['closes_superseded']) for r in g.relationships)} with closes_superseded)")
    from src.retrieve import query_parser as qp
    from src.retrieve import search as S
    rt = S.Retriever.load()
    rer = RR.Reranker(FakeScorer(), RCFG)
    rows = [json.loads(x) for x in open("data/eval/dev_phrasings.jsonl", encoding="utf-8")]
    n, fails, warned, t_total = 0, [], 0, 0.0
    for row in rows:
        ref = D.fromisoformat(row["reference_date"])
        ui = D.fromisoformat(row["ui_date"]) if row.get("ui_date") else None
        s5 = rt.retrieve(qp.parse(row["question"], reference_date=ref, ui_date=ui))
        outs = [s5]
        if s5["state"] in ("retrieved", "unsupported_only", "undated"):
            outs.append(rer.rerank(s5, rt.data).result)
        for res in outs:
            before = A.digest(res)
            t = time.perf_counter()
            a = A.annotate(res, g, reg, CFG)
            t_total += time.perf_counter() - t
            p = AC.check(a, res, g, reg, CFG)
            n += 1
            if p or A.digest(res) != before:
                fails.append((row["id"], p[:2]))
            warned += sum(bool(m["source_quality_warnings"]) for _, m in items(a))
    check("every development phrasing annotates soundly, as S5 and as S7, input unchanged", fails, [])
    check("...annotations checked", n >= 44, True)
    q = "What did paragraph 23 of the NBFC Master Direction 9773 on loans against shares say in 2018?"
    s5 = rt.retrieve(qp.parse(q, reference_date=D(2026, 12, 23)))
    a = A.annotate(s5, g, reg, CFG)
    w = {(m["entry_id"], tuple(x["registry_id"] for x in m["source_quality_warnings"])) for _, m in items(a)
         if m["document_id"] in (9773, 9774, 9658, 12957)}
    check("9773 paragraph 23 carries SQ-0001; the similar paragraphs of 9774, 9658 and 12957 carry none",
          sorted(x for x in w if x[1]) == [("9773::clau-33", ("SQ-0001",))] and
          all(not x[1] for x in w if x[0] != "9773::clau-33"), True)
    check("checker passes", AC.check(a, s5, g, reg, CFG), [])
    tracemalloc.start()
    A.annotate(s5, g, reg, CFG)
    peak = tracemalloc.get_traced_memory()[1] / 2 ** 20
    tracemalloc.stop()
    print(f"  (annotation time over {n} results: {t_total:.2f}s; peak traced memory of one: {peak:.1f} MiB)")


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    synthetic(check)
    if "--synthetic" not in sys.argv:
        real(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
