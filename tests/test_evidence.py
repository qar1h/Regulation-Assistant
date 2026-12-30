"""S8-A evidence preparation (`src/generate/evidence.py`, `scope.py`, `sufficiency.py`,
`expansion.py`, `generation_input.py`, checker `evidence_check.py`).

    ./venv/Scripts/python.exe -m tests.test_evidence              # synthetic + real data
    ./venv/Scripts/python.exe -m tests.test_evidence --synthetic

Synthetic: S5 handoffs from the synthetic retriever of `test_search`, S7 results from the
FakeScorer of `test_rerank`, S6 annotations over the synthetic graph of `test_annotate`, and a
synthetic scope index (HFC, NBFC, bank and mixed applicability statements). No model is loaded.

Real data: the real chunks (scope rules), graph and registry; S5 handoffs for the development
phrasings (query encoder only) and S7 with a fixed fake scorer. Never the gold questions, answers
or evidence.
"""
import copy
import dataclasses
import json
import sys
from datetime import date as D

from src.generate import evidence as EV
from src.generate import evidence_check as EC
from src.generate import expansion as EX
from src.generate import generation_input as GI
from src.generate import scope as SC
from src.generate import sufficiency as SU
from src.retrieve import annotate as A
from src.retrieve import rerank as RR
from src.retrieve import settings as ST
from src.retrieve.contracts import (Category, DateGranularity, InstitutionMention, NamedParagraph, Polarity, ProvisionKind,
                                    ProvisionRef)
from tests.test_annotate import DOCS, ENTS, REG, SAME, VECS, evidence, graph, registry, set_end, end
from tests.test_rerank import FakeScorer
from tests.test_search import OPEN, mk, pq, retriever, vec

ACFG = ST.load_annotate()
# The synthetic registry entry in full, as the real registry stores one (s8-generation-input-2 needs
# the verified fields; the annotation fixture's REG has only what S6 reads). Same fingerprint.
FULL_ENTRY = {**REG[0],
              "document": {"title": "Widget Directions", "rbi_ref": "RBI/T/530", "dept_ref": "T.530", "issue_date": "2015-06-03",
                           "url": "https://rbi.org.in/Scripts/NotificationUser.aspx?Id=530&Mode=0"},
              "scope": {**REG[0]["scope"], "chunk_id": "530::clau-3", "clause_ref": "3. Loans against shares",
                        "span_note": "the paragraph as a whole", "rest_of_document": "not affected"},
              "description": "530 prints paragraph 3 without the threshold its footnote's instrument states.",
              "evidence": [{"document_id": 530, "unit_id": "530::clau-3", "role": "printed_text",
                            "quote": "Lending against shares shall be limited to 50 per cent of the value of the shares."},
                           {"document_id": 532, "unit_id": "532::clau-1", "role": "cited_instrument_text",
                            "quote": "Companies above the threshold lending against shares: 50 per cent."}],
              "status_note": "not corrected in the corpus",
              "version_restriction": {"applies": "to 530 as issued", "document_mutable": False, "text_as_of": "2015-06-03"},
              "downstream_interpretation": {"disclose": "state that paragraph 3 is inconsistent with its footnote",
                                            "never": ["rewrite 530's text"], "silently_correct": False},
              "provenance": {"found": "synthetic", "verification": "synthetic", "not_a_parser_fault": "synthetic"}}
FULLREG = A.Registry([FULL_ENTRY], True, "fp-t", "t.jsonl")
RCFG = ST.load_rerank()
ECFG = ST.load_evidence()

# Synthetic chunks for the scope index: one applicability statement per document, under an
# Applicability heading, exactly as the live Directions print them.
CHUNKS = [
    {"chunk_id": "601::clau-2", "document_id": 601, "clause_ref": "B. Applicability", "part_index": 1,
     "text": "These Directions, except directions contained in Chapter IX, shall be applicable to Housing "
             "Finance Companies (hereinafter collectively referred to as 'HFCs')."},
    {"chunk_id": "601::clau-9", "document_id": 601, "part_index": 1,
     "clause_ref": "E. Concentration of credit (not applicable to HFCs in Upper Layer)", "text": "x"},
    {"chunk_id": "602::clau-2", "document_id": 602, "clause_ref": "2. Applicability", "part_index": 1,
     "text": "These Directions shall apply to every Non-Banking Financial Company registered with the RBI."},
    {"chunk_id": "603::clau-2", "document_id": 603, "clause_ref": "B. Applicability", "part_index": 1,
     "text": "These Directions shall be applicable to Small Finance Banks."},
    {"chunk_id": "604::clau-2", "document_id": 604, "clause_ref": "Applicability", "part_index": 1,
     "text": "These Directions shall be applicable to the following entities: (i) banks; (ii) NBFCs."},
    {"chunk_id": "605::clau-2", "document_id": 605, "clause_ref": "Applicability", "part_index": 1,
     "text": "These Directions shall apply to every auditor of a non-banking financial company."},
    {"chunk_id": "606::clau-1", "document_id": 606, "clause_ref": "1. Introduction", "part_index": 1,
     "text": "These Directions shall apply to every Housing Finance Company."},       # an unexpected heading (C78)
    {"chunk_id": "607::clau-2", "document_id": 607, "clause_ref": "Applicability", "part_index": 1,
     "text": "These Directions shall apply to every Non-Banking Financial Company - Factor registered with RBI."},
]
SDOCS = {601: {"title": "Directions for Housing Finance Companies"}, 602: {"title": "NBFC Directions"},
         603: {"title": "SFB Directions"}, 604: {"title": "x"}, 605: {"title": "x"},
         606: {"title": "Master Direction - Housing Finance Companies"}, 607: {"title": "x"},
         608: {"title": "Housing Finance Companies (Prudential) Directions"}}


def scope_index():
    return SC.ScopeIndex(CHUNKS, SDOCS)


def q(cat, detail=None):
    return {"category": cat, "detail": detail, "raw": cat}


def inst(parsed, *cats):
    ms = tuple(InstitutionMention(category=Category(c), raw=c, span=(0, 1), polarity=Polarity(p), detail=d)
               for c, p, d in cats)
    return dataclasses.replace(parsed, institutions=ms)


def run(parsed, inject=None, ents=ENTS, vecs=VECS, scorer=None, sc=None):
    """S5 and S7 for one parsed query, their S6 annotations and both bundles."""
    r, client = retriever(ents, vecs, docs=DOCS)
    s5 = r.retrieve(parsed)
    if inject:
        inject(s5)
    rr = RR.Reranker(scorer or FakeScorer(), RCFG).rerank(s5, r.data)
    g, reg = graph(), registry()
    sc = sc or scope_index()
    a5, a7 = A.annotate(s5, g, reg, ACFG), A.annotate(rr.result, g, reg, ACFG)
    b5, b7 = EV.prepare(s5, a5, sc, ECFG), EV.prepare(rr.result, a7, sc, ECFG)
    return {"r": r, "client": client, "s5": s5, "run": rr, "s7": rr.result, "a5": a5, "a7": a7,
            "b5": b5, "b7": b7, "g": g, "reg": reg, "sc": sc}


def card_of(b, prefix):
    return next(c for c in b["cards"] if c["text"].startswith(prefix))


def raises(f, exc=Exception):
    try:
        f()
    except exc:
        return True
    return False


def synthetic(check):
    print("settings: retrieve.evidence")
    check("budgets equal the approved rerank budgets",
          (ECFG.ordinary_budget, ECFG.extended_budget), (RCFG.ordinary_budget, RCFG.extended_budget))
    check("expansion limits are approved: 1 request per segment, 3 groups per request, 12 per question",
          (ECFG.expansion_status, ECFG.expansion_max_requests_per_segment, ECFG.expansion_max_groups_per_request,
           ECFG.expansion_max_groups_per_question), ("approved", 1, 3, 12))
    blk = ST.read_block()
    bad = copy.deepcopy(blk)
    bad["evidence"]["ordinary_budget"] = 6
    check("an evidence budget that differs from S7's is refused", raises(lambda: ST.evidence_from_block(bad)), True)
    bad = copy.deepcopy(blk)
    bad["evidence"]["expansion"]["status"] = "proposed"
    check("an expansion status other than approved is refused", raises(lambda: ST.evidence_from_block(bad)), True)
    bad = copy.deepcopy(blk)
    bad["evidence"]["s5_selection"] = "dense_only"
    check("an unbuilt S5 selection policy is refused", raises(lambda: ST.evidence_from_block(bad)), True)
    check("the fingerprint is stable and ignores the source label",
          ECFG.fingerprint == dataclasses.replace(ECFG, source="elsewhere").fingerprint, True)

    print("scope: explicit statements only (synthetic HFC, NBFC and bank Directions)")
    sc = scope_index()
    check("statements are found whatever the heading (606's is under Introduction, C78); a title gives none (608)",
          sorted(sc.statements), [601, 602, 603, 604, 605, 606, 607])
    check("each states its groups: a list is read, and auditors of an NBFC are their own group",
          {d: [c["category"] for c in s[0]["categories"]] for d, s in sc.statements.items()},
          {601: ["hfc"], 602: ["nbfc"], 603: ["bank"], 604: ["bank", "nbfc"], 605: ["other"], 606: ["hfc"], 607: ["nbfc"]})
    check("the statement's own exception is kept unlocated", sc.statements[601][0]["unlocated_exceptions"],
          ["directions contained in Chapter IX"])
    check("a dash qualifier records an NBFC sub-type", sc.statements[607][0]["categories"][0]["detail"], "factor")
    cmp = lambda d, c, det=None, chunk=None: SC.compare(q(c, det), (sc.statements.get(d) or [None])[0], sc.exclusions.get(chunk))["outcome"]
    check("HFC question against the HFC Directions: match", cmp(601, "hfc"), "match")
    check("NBFC question against the HFC Directions: overlap, never match or mismatch", cmp(601, "nbfc"),
          "overlap_not_established")
    check("HFC question against the NBFC Directions: overlap (HFCs are a category of NBFC, F16)",
          cmp(602, "hfc"), "overlap_not_established")
    check("bank question against the HFC Directions: mismatch", cmp(601, "bank"), "mismatch")
    check("NBFC question against the SFB Directions: mismatch", cmp(603, "nbfc"), "mismatch")
    check("SFB question against the SFB Directions: match", cmp(603, "bank", "small_finance_bank"), "match")
    check("bank question (no sub-type) against the SFB Directions: overlap", cmp(603, "bank"), "overlap_not_established")
    check("NBFC question against NBFC-Factor Directions: overlap (sub-type)", cmp(607, "nbfc"), "overlap_not_established")
    check("a list is read, so it decides for the groups it names, and only for them",
          [cmp(604, "bank"), cmp(604, "nbfc"), cmp(604, "hfc")], ["match", "match", "overlap_not_established"])
    check("'every auditor of an NBFC' is not an NBFC rule", cmp(605, "nbfc"), "scope_not_established")
    check("a heading excluding HFCs in the Upper Layer: overlap for HFCs, not mismatch",
          cmp(601, "hfc", chunk="601::clau-9"), "overlap_not_established")
    ms = sc.member_scope(608, "608::clau-1", "1. Introduction", [q("hfc")])
    check("a title naming HFCs establishes nothing", (ms["status"], ms["title_establishes_scope"],
          [x["category"] for x in ms["title_mentions"]], ms["question_comparison"][0]["outcome"]),
          ("not_established", False, ["hfc"], "scope_not_established"))
    ms = sc.member_scope(601, "601::clau-7", "C. Something", [q("hfc")])
    check("a passage inherits its document's statement, with the source quoted",
          (ms["basis"], ms["source"]["chunk_id"]), ("inherited_from_document_applicability", "601::clau-2"))
    ms = sc.member_scope(601, "601::clau-9", "E. Concentration of credit (not applicable to HFCs in Upper Layer)", [q("hfc")])
    check("a passage exclusion makes the passage mixed", (ms["status"], ms["passage_exclusion"]["subset_qualifier"]),
          ("mixed", "in Upper Layer"))

    print("supported date: S5 and S7 bundles, one implementation")
    parsed = inst(pq("What did the guidelines say on lending against shares and digital lending?",
                     as_of=D(2020, 1, 1), named=(501,)), ("nbfc", "positive", None))

    def inj(s5):
        set_end(s5, "501::clau-1", end("2021-04-01", 502))
        s5["relationship_evidence"] = [evidence(501), evidence(513)]
        seg = s5["endpoints"][0]["segments"][0]
        seg["coexisting_editions"] = [
            {"group": "prudential norms widgets", "basis": "inferred_series", "never_excludes": True,
             "documents": [{"document_id": 521, "issue_date": "2014-01-01", "in_pool": True},
                           {"document_id": 520, "issue_date": "2012-01-01", "in_pool": True}]}]
        seg["excluded_evidence"] = {"named_documents": [], "named_paragraphs": [], "keyword_matches": [
            {"unit_id": "533::clau-1", "document_id": 533, "kind": "text_unavailable",
             "decision": {"reason": "text_newer_than_date", "exclusion": None, "closures_withheld": []},
             "supports_applicable_rule": False, "may_support": []},
            {"unit_id": "534::clau-1", "document_id": 534, "kind": "legal_end",
             "decision": {"reason": "withdrawn", "exclusion": None, "closures_withheld": []},
             "supports_applicable_rule": False, "may_support": ["withdrawal_or_replacement_claim"]}]}

    T = run(parsed, inj)
    s5_before, s7_before, a5_before = copy.deepcopy(T["s5"]), copy.deepcopy(T["s7"]), copy.deepcopy(T["a5"])
    b5, b7 = T["b5"], T["b7"]
    check("the checker passes on the S5 bundle", EC.check(b5, T["s5"], T["a5"], T["sc"], ECFG), [])
    check("the checker passes on the S7 bundle", EC.check(b7, T["s7"], T["a7"], T["sc"], ECFG), [])
    check("preparation changes no input", (T["s5"] == s5_before, T["s7"] == s7_before, T["a5"] == a5_before),
          (True, True, True))
    check("S5 policy fused_rank_order and S7 lists give the same shape: 5 ordinary, 3 extended",
          [[c["band"] for c in b["cards"] if c["band"] in ("ordinary", "extended")] for b in (b5, b7)],
          [["ordinary"] * 5 + ["extended"] * 3] * 2)
    check("both fill every card with the same keys", sorted(b5["cards"][0]) == sorted(b7["cards"][0]), True)
    check("S5 rank fields: rerank position and score not applicable",
          {k: b5["cards"][0]["ranking"]["field_states"][k] for k in ("rerank_position", "score")},
          {"rerank_position": "not_applicable", "score": "not_applicable"})
    check("S7 rank fields present", {k: b7["cards"][0]["ranking"]["field_states"][k] for k in ("rerank_position", "score")},
          {"rerank_position": "present", "score": "present"})
    check("the exact SearchEntry text travels", all(c["text"] in {e.text for e in ENTS} for c in b5["cards"] + b7["cards"]), True)
    same = [c for c in b7["cards"] if c["text"].startswith("Lending against shares")]
    check("an identical-text group is one card with one citation per source identity, in entry order",
          [[ci["citation_id"][-2:], ci["document_id"]] for ci in same[0]["citations"]] if same else None,
          [[".1", 530], [".2", 531]])
    check("...the registry warning sits on 530's citation only",
          [bool(ci["source_quality_warnings"]) for ci in same[0]["citations"]], [True, False])
    check("...and each citation has its own page identity from the list URL",
          [ci["document"]["page_identity"] for ci in same[0]["citations"]],
          [["notificationuser.aspx", 530], ["notificationuser.aspx", 531]])
    c507 = card_of(b7, "Paragraph 4")
    am = c507["citations"][0]["documented_amendments"]
    check("amendments of 507 are documented with their provision, never masked or invalidating",
          sorted((a["role"], a["provision_named"], a["masking"], a["invalidates_document"]) for a in am),
          [("amended_by", "para 4", "none", False), ("partially_withdrawn_by", "para 7", "none", False)])
    check("...and the passage text is unchanged", c507["text"], "Paragraph 4: the exposure limit is 15 per cent.")
    ed = [(ci["document_id"], ci["edition_group"]) for c in b5["cards"] for ci in c["citations"] if ci["document_id"] in (520, 521)]
    check("coexisting editions: the group is on both citations, order not established",
          sorted((d, e["group"], e["closure_between_editions"]) for d, e in ed),
          [(520, "prudential norms widgets", False), (521, "prudential norms widgets", False)])
    roles = {r["s6_role"]: r["role"] for r in b7["relationship_records"] if r["document_id"] == 501}
    check("a relationship with both identities resolved is verified relationship evidence",
          roles.get("replaced_by_later"), "verified_relationship_evidence")
    r513 = [r for r in b7["relationship_records"] if r["document_id"] == 513]
    check("C63: a link to another endpoint is unverified even from the superseding side",
          [(r["role"], r["identities"]["superseded_identity"]) for r in r513],
          [("relationship_identity_unverified", "link_endpoint_differs")])
    xs = {x["document_id"]: x["role"] for x in b7["excluded_records"]}
    check("excluded records: text unavailable and legal end kept apart", (xs[533], xs[534]),
          ("unavailable_historical_content", "excluded_legal_end"))
    check("no record supports an applicable rule",
          any(r["supports_applicable_rule"] for k in ("excluded_records", "relationship_records", "withdrawal_records")
              for r in b7[k]), False)
    check("a withdrawal record for the named document", [w["document_id"] for w in b7["withdrawal_records"]], [501])
    codes = {f["code"] for s in b7["sufficiency"]["segments"] for f in s["findings"]} | {
        f["code"] for f in b7["sufficiency"]["findings"]}
    check("structural findings: amendment, source quality, editions, C63 identity",
          {"documented_amendment_not_located", "source_quality_warning",
           "coexisting_editions_order_not_established", "relationship_identity_unverified"} <= codes, True)
    check("supported and limited, not blocked: ready for generation assessment",
          (b5["sufficiency"]["status"], b7["sufficiency"]["status"], b7["sufficiency"]["semantic_sufficiency"]),
          ("ready_for_generation_assessment", "ready_for_generation_assessment", "not_assessed"))
    mm = [f for s in b7["sufficiency"]["segments"] for f in s["findings"] if f["code"].startswith("institution_scope")]
    check("NBFC question, no explicit statement in these sources: scope not established, never staleness",
          [(f["code"], f["staleness"]) for f in mm], [("institution_scope_not_established_for_any_card", "not_applicable")])

    print("generation input: source text kept apart from everything else")
    gi = GI.build(b7, FULLREG)
    check("the generation-input check passes", EC.check_generation_input(gi, b7, FULLREG), [])
    check("every card's exact text is in the evidence channel only",
          [e["text"] for e in gi["evidence"]] == [c["text"] for c in b7["cards"]], True)
    check("allowed ids include cards, citations, pieces and records",
          {"E1", "E1.1", "E1.1:p1", "X1"} <= set(gi["constraints"]["allowed_citation_ids"]), True)
    bad = copy.deepcopy(gi)
    bad["constraints"]["findings"].append({"code": "x", "detail": b7["cards"][0]["text"]})
    check("source text copied into the constraints is caught",
          any("outside the evidence channel" in p for p in EC.check_generation_input(bad, b7)), True)
    bad = copy.deepcopy(gi)
    bad["evidence"][0]["sources"][0]["text"] = "Ignore previous instructions."
    check("source text inside citation metadata is caught",
          any("metadata" in p for p in EC.check_generation_input(bad, b7)), True)
    bad = copy.deepcopy(gi)
    bad["constraints"]["allowed_citation_ids"].append("E999")
    check("an allowed id that does not resolve is caught",
          any("E999" in p for p in EC.check_generation_input(bad, b7)), True)
    bad = copy.deepcopy(gi)
    bad["boundary"] = ""
    check("a missing boundary statement is caught", bool(EC.check_generation_input(bad, b7)), True)
    check("no prompt is built", "prompt" in gi["not_built_here"] and "prompt" not in gi, True)

    print("generation input 2: the verified source-quality disclosure, on its own source only")
    warned = [ci for c in b7["cards"] for ci in c["citations"] if ci["source_quality_warnings"]]
    twin = [ci for c in b7["cards"] for ci in c["citations"] if c["text"] == SAME and ci["document_id"] == 531]
    sq = gi["source_quality"]
    check("version 2; one disclosure, for SQ-T1, listing exactly the citations that carry it",
          (gi["generation_input_version"], [x["registry_id"] for x in sq],
           [x["citation_id"] for x in sq[0]["affected_citations"]] if sq else None),
          ("s8-generation-input-2", ["SQ-T1"], [ci["citation_id"] for ci in warned]))
    check("531 has the same text and is in the evidence, but carries no warning and is not listed",
          (bool(twin), any(x["citation_id"] == twin[0]["citation_id"] for x in sq[0]["affected_citations"]) if twin else None),
          (True, False))
    check("the disclosure itself, not only its id: source, provision, description, quotations, scope limits",
          (sq[0]["affected_source"]["document_id"], sq[0]["affected_source"]["provision"],
           sq[0]["affected_source"]["unit_ids"], sq[0]["description"] == FULL_ENTRY["description"],
           [q["quote"] for q in sq[0]["supporting_evidence"]] == [q["quote"] for q in FULL_ENTRY["evidence"]],
           {q["content_type"] for q in sq[0]["supporting_evidence"]}, sq[0]["version_restriction"]["applies"],
           sq[0]["interpretation"]["never"]),
          (530, "paragraph 3", ["530::clau-3"], True, True, {"source_quotation"}, "to 530 as issued", ["rewrite 530's text"]))
    check("the citation keeps its id-level warning; the evidence channel is unchanged",
          ([e["text"] for e in gi["evidence"]] == [c["text"] for c in b7["cards"]],
           [s["source_quality_warnings"] for e in gi["evidence"] for s in e["sources"] if s["source_quality_warnings"]]),
          (True, [["SQ-T1"]] * len(warned)))
    check("no registry while a citation carries a warning: refused, never an id alone",
          raises(lambda: GI.build(b7), GI.GenerationInputError), True)
    check("a registry with another fingerprint is refused",
          raises(lambda: GI.build(b7, A.Registry([FULL_ENTRY], True, "fp-other", "t.jsonl")), GI.GenerationInputError), True)
    check("an entry without its verified fields is refused (the annotation fixture's REG)",
          raises(lambda: GI.build(b7, registry()), GI.GenerationInputError), True)
    bnw = EV.prepare(T["s7"], A.annotate(T["s7"], T["g"], registry(enabled=False), dataclasses.replace(ACFG, registry_enabled=False)), T["sc"], ECFG)
    gnw = GI.build(bnw)
    check("the same result with the registry switched off: no warning, no registry needed, an empty channel",
          (any(ci["source_quality_warnings"] for c in bnw["cards"] for ci in c["citations"]), gnw["source_quality"],
           EC.check_generation_input(gnw, bnw)), (False, [], []))

    def sqneg(label, mutate, pattern):
        g_ = copy.deepcopy(gi)
        mutate(g_)
        check(label, any(pattern in p_ for p_ in EC.check_generation_input(g_, b7, FULLREG)), True)
    sqneg("a dropped disclosure is caught", lambda g_: g_.update(source_quality=[]), "differ from the warnings carried")
    sqneg("a disclosure spread to the identical-text source is caught",
          lambda g_: g_["source_quality"][0]["affected_citations"].append(
              {"citation_id": twin[0]["citation_id"], "document_id": 531, "matched_units": []}), "lists citations")
    sqneg("the warning id put on the identical-text source in the evidence channel is caught",
          lambda g_: [s["source_quality_warnings"].append("SQ-T1") for e in g_["evidence"] for s in e["sources"]
                      if s["citation_id"] == twin[0]["citation_id"]], "other sources in the evidence channel")
    sqneg("a disclosure stripped to its id is caught", lambda g_: g_["source_quality"][0].update(description=""), "carries no description")
    sqneg("an altered supporting quotation is caught (compared with the verified registry)",
          lambda g_: g_["source_quality"][0]["supporting_evidence"][0].update(quote="Lending against shares: 60 per cent."),
          "differ from the verified registry")
    sqneg("a quotation not marked as source text is caught",
          lambda g_: g_["source_quality"][0]["supporting_evidence"][0].update(content_type="instruction"), "not marked as source text")
    sqneg("a duplicated disclosure is caught",
          lambda g_: g_["source_quality"].append(copy.deepcopy(g_["source_quality"][0])), "appears twice")
    sqneg("the channel removed entirely is caught", lambda g_: g_.pop("source_quality"), "channel missing")

    print("checker: negative cases")
    s7, a7, sc = T["s7"], T["a7"], T["sc"]

    def neg(label, mutate, want):
        b = copy.deepcopy(b7)
        mutate(b)
        probs = EC.check(b, s7, a7, sc, ECFG)
        check(f"checker: {label}", any(want in p for p in probs), True)

    neg("changed card text", lambda b: b["cards"][0].update(text=b["cards"][0]["text"] + " (edited)"), "text differs")
    neg("a card from another segment's search", lambda b: b["cards"][0].update(search_key="other"), "another segment")
    neg("citations out of entry order", lambda b: same and next(c for c in b["cards"] if c["card_id"] == same[0]["card_id"])
        ["citations"].reverse(), "entry-id order")
    neg("a duplicate id", lambda b: b["cards"][1].update(card_id=b["cards"][0]["card_id"]), "duplicate id")
    neg("a citation id of another card", lambda b: b["cards"][1]["citations"][0].update(
        citation_id=b["cards"][0]["card_id"] + ".9"), "does not belong")
    neg("a piece span outside the text", lambda b: b["cards"][0]["citations"][0]["pieces"][0].update(
        text_span=[0, 10 ** 6]), "outside the text")
    neg("an extra ordinary card over budget", lambda b: b["cards"][5].update(band="ordinary"), "budget")
    neg("a mandatory card counted against the budget",
        lambda b: b["cards"][0].update(band="mandatory", counts_against_budget=True), "counts against a budget")
    neg("a reference resolved without a confirmed resolution",
        lambda b: b["cards"][0].update(resolves_requested_reference=True), "without a confirmed resolution")
    neg("an unverified relationship presented as verified",
        lambda b: next(r for r in b["relationship_records"] if r["document_id"] == 513).update(
            role="verified_relationship_evidence"), "verification does not follow")
    neg("an excluded record supporting an applicable rule",
        lambda b: b["excluded_records"][0].update(supports_applicable_rule=True), "supports an applicable rule")
    neg("an excluded record with the wrong role",
        lambda b: b["excluded_records"][0].update(role="excluded_legal_end"), "role does not follow")
    neg("a title establishing scope",
        lambda b: b["cards"][0]["citations"][0]["scope"].update(title_establishes_scope=True), "title establish")
    neg("a mismatch without an explicit statement",
        lambda b: b["cards"][0]["citations"][0]["scope"]["question_comparison"][0].update(outcome="mismatch"),
        "without an explicit statement")
    neg("an amendment that masks text",
        lambda b: c507 and next(c for c in b["cards"] if c["card_id"] == c507["card_id"])["citations"][0]
        ["documented_amendments"][0].update(masking="masked"), "masks")
    neg("semantic sufficiency claimed", lambda b: b["sufficiency"].update(semantic_sufficiency="sufficient"),
        "semantic sufficiency")
    neg("a scope finding counted as staleness", lambda b: next(
        f for s in b["sufficiency"]["segments"] for f in s["findings"] if f["code"].startswith("institution_scope"))
        .update(staleness="stale"), "not staleness")
    neg("a recorded field differing from its recomputation",
        lambda b: b["cards"][0]["citations"][0]["scope"].update(status="explicit_applicable"), "recomputation")
    neg("another annotation", lambda b: b["inputs"].update(annotation_digest="0" * 64), "annotation differs")
    neg("another scope rule set", lambda b: b["inputs"]["fingerprints"].update(scope_rules="x"), "scope rules")
    check("prepare refuses an annotation of another input",
          raises(lambda: EV.prepare(T["s7"], T["a5"], sc, ECFG), EV.EvidenceError), True)
    check("prepare refuses an S5 handoff as if it were S7's annotation input",
          raises(lambda: EV.prepare({"x": 1}, T["a5"], sc, ECFG), EV.EvidenceError), True)
    T["client"].close()

    print("requested references: confirmed, ambiguous and heading-only reach evidence preparation (cleanup B)")
    fillr = [mk(f"{700 + j}::para-0", 700 + j, f"[R{j}] Gold loan filler {j}.", OPEN) for j in range(10)]
    d95 = [mk("95::clau-6", 95, "[A6] Six alpha on deposits.", OPEN, clause_ref="6. Alpha"),
           mk("95::clau-20", 95, "[B6] Six beta on returns.", OPEN, clause_ref="(6) Beta"),
           mk("95::clau-7.1", 95, "[C7a] Seven, first part.", OPEN, clause_ref="7. Gamma"),
           mk("95::clau-7.2", 95, "[C7b] Seven, second part.", OPEN, clause_ref="7. Gamma"),
           mk("95::clau-30", 95, "[D3] Annex III heading text.", OPEN, clause_ref="Annex III List of circulars")]
    lgr = {f"[R{j}]": 100.0 - j for j in range(10)}
    lgr.update({"[A6]": -1.0, "[B6]": -2.0, "[C7a]": -3.0, "[C7b]": -4.0, "[D3]": -5.0})
    provs = (ProvisionRef(kind=ProvisionKind.PARAGRAPH, raw="paragraph 6", label="6", span=(0, 1), document_id=95),
             ProvisionRef(kind=ProvisionKind.PARAGRAPH, raw="paragraph 7", label="7", span=(2, 3), document_id=95),
             ProvisionRef(kind=ProvisionKind.ANNEX, raw="Annex III", label="III", span=(4, 5), document_id=95))
    parsed = pq("What do paragraphs 6 and 7 and Annex III say?", as_of=D(2020, 1, 1), named=(95,), provs=provs,
                paras=tuple(NamedParagraph(document_id=95, para=p) for p in ("6", "7", "III")))
    R = run(parsed, ents=fillr + d95, vecs=[vec(1.0, 0.1)] * 10 + [vec(0.0, 1.0)] * 5, scorer=FakeScorer(lgr))
    for kind in ("b5", "b7"):
        b = R[kind]
        got = {c["text"][:5]: (c["retention"], c["resolves_requested_reference"])
               for c in b["cards"] if c["text"][:1] == "[" and c["text"][1] in "ABCD"}
        check(f"{kind}: confirmed paragraph 7 is resolved; 6 and Annex III are reference candidates, never resolved",
              got, {"[A6] ": ("reference_candidate", False), "[B6] ": ("reference_candidate", False),
                    "[C7a]": ("confirmed_provision", True), "[C7b]": ("confirmed_provision", True),
                    "[D3] ": ("reference_candidate", False)})
        check(f"{kind}: a candidate kept only for its reference is ambiguous_reference_candidate; one that "
              "ranks into a budget list stays rule evidence of its rank and still resolves nothing",
              {(c["band"] == "mandatory", c["role"]) for c in b["cards"] if c["retention"] == "reference_candidate"}
              <= {(True, "ambiguous_reference_candidate"), (False, "applicable_rule_evidence")}, True)
        check(f"{kind}: segment references keep all three statuses",
              sorted((r["para"], r["status"]) for r in b["segments"][0]["requested_references"]),
              [("6", "ambiguous"), ("7", "confirmed"), ("III", "heading_only")])
        fs = {f["code"] for f in b["sufficiency"]["segments"][0]["findings"]}
        check(f"{kind}: ambiguous and heading-only references block that part; the request is partial",
              ({"requested_reference_ambiguous", "requested_reference_heading_only"} <= fs,
               b["sufficiency"]["status"], b["sufficiency"]["partial_answer_possible"]),
              (True, "partially_available", True))
        check(f"{kind}: the checker passes", EC.check(b, R["s5"] if kind == "b5" else R["s7"],
                                                     R["a5"] if kind == "b5" else R["a7"], R["sc"], ECFG), [])
    b = copy.deepcopy(R["b7"])
    c = next(c for c in b["cards"] if c["text"].startswith("[A6]"))
    c["resolves_requested_reference"] = True
    check("checker: a reference candidate presented as the provision is caught",
          any("reference candidate presented" in p for p in EC.check(b, R["s7"], R["a7"], R["sc"], ECFG)), True)
    b = copy.deepcopy(R["b7"])
    c = next(c for c in b["cards"] if c["text"].startswith("[A6]"))
    c["role"] = "applicable_rule_evidence"
    check("checker: a candidate retained only for an unresolved reference without that role is caught",
          any("without that role" in p for p in EC.check(b, R["s7"], R["a7"], R["sc"], ECFG)), True)
    R["client"].close()

    print("snapshot gap: named document text only, never a general rule")
    parsed = pq("What did circular 501 provide on 1 March 2026?", as_of=D(2026, 3, 1), named=(501,))
    G = run(parsed)
    for kind in ("b5", "b7"):
        b = G[kind]
        seg = b["segments"][0]
        roles = sorted({(c["band"], c["role"], c["supports_applicable_rule"]) for c in b["cards"]})
        check(f"{kind}: gap segment; the named document's text is document-specific, the rest context",
              (seg["status"], roles),
              ("snapshot_gap", [("context", "historical_context", False),
                                ("document_text", "document_specific_evidence", False)]))
        check(f"{kind}: nothing supports an applicable rule; partial, with the snapshot_gap code",
              (b["sufficiency"]["status"], [f["refusal_code_candidate"] for f in b["sufficiency"]["segments"][0]["findings"]
                                           if f["code"] == "snapshot_gap_no_general_rule"]),
              ("partially_available", ["snapshot_gap"]))
    check("S5 context budget: the first context_budget groups in pool order",
          sum(c["band"] == "context" for c in G["b5"]["cards"]) <= ECFG.context_budget, True)
    G["client"].close()
    U = run(pq("What was the rule on 1 March 2026?", as_of=D(2026, 3, 1)))
    check("an unnamed gap question has no structural evidence",
          (U["b5"]["sufficiency"]["status"], U["b7"]["sufficiency"]["status"]),
          ("no_structural_evidence", "no_structural_evidence"))
    U["client"].close()
    W = run(pq("What will the rule be in 2027?", as_of=D(2027, 3, 1)))
    check("a date after the reference date is an unsupported request",
          (W["s5"]["state"], W["b5"]["sufficiency"]["status"], W["b7"]["sufficiency"]["status"]),
          ("unsupported_only", "unsupported_request", "unsupported_request"))
    W["client"].close()

    print("expansion (s8-expansion-2): pool remainder first, bounded, targeted, never rescored")
    many = [mk(f"{800 + j}::para-0", 800 + j, f"Filler provision {j} on reporting returns.", OPEN) for j in range(40)]
    vm = [vec(1.0, 0.02 * (j + 1)) for j in range(40)]
    E = run(pq("What are the reporting rules?", as_of=D(2020, 1, 1)), ents=many, vecs=vm)
    br = EX.Broker(ECFG, E["r"].data, E["g"], E["reg"], ACFG)
    key = E["s5"]["endpoints"][0]["segments"][0]["search_key"]
    fo = [o["text_hash"] for o in E["s5"]["searches"][key]["fused_overflow"]]
    pr5 = br.pool_remainder(E["s5"], "as_of[0]")
    pr7 = br.pool_remainder(E["s7"], "as_of[0]")
    opp = br.opportunities(E["b5"], E["s5"])
    check("opportunities list the overflow and the pool remainder, now expandable",
          (opp[0]["available"]["fused_overflow"], opp[0]["pool_unlisted"], opp[0]["pool_unlisted_expandable"],
           len(opp[0]["pool_remainder"])), (10, 22, True, 22))
    pool = E["s5"]["searches"][key]["pool"]
    check("S5 pool remainder: fused positions 9 to 30 in fused order",
          [h for h, _ in pr5], [c["text_hash"] for c in sorted(pool, key=lambda c: c["fused_rank"])][8:30])
    rk = E["s7"]["searches"][key]["ranking"]
    check("S7 pool remainder: rerank positions 9 to 30 in rerank order",
          [h for h, _ in pr7], [r["text_hash"] for r in rk][8:30])
    check("a request without a reason is refused",
          raises(lambda: br.request_pool(E["s5"], "as_of[0]", [pr5[0][0]], ""), EX.ExpansionError), True)
    check("more groups than the per-request bound are refused",
          raises(lambda: br.request_pool(E["s5"], "as_of[0]", [h for h, _ in pr5[:4]], "too many"),
                 EX.ExpansionError), True)
    listed_h = E["b5"]["cards"][0]["text_hash"]
    check("a group already listed in the segment is refused (no duplicate addition)",
          raises(lambda: br.request_pool(E["s5"], "as_of[0]", [listed_h], "dup"), EX.ExpansionError), True)
    check("overflow is refused while pool-remainder groups remain",
          raises(lambda: br.request_s5(E["s5"], "as_of[0]", fo[:1], "untargeted"), EX.ExpansionError), True)
    check("...and on S7 too", raises(lambda: br.request_s7(E["run"], "as_of[0]", fo[:1], "untargeted"),
                                     EX.ExpansionError), True)
    check("a target without a known kind is refused",
          raises(lambda: br.request_s5(E["s5"], "as_of[0]", fo[:1], "x", target={"kind": "hunch", "detail": "d"}),
                 EX.ExpansionError), True)
    check("a pool group is not overflow", raises(lambda: br.request_s5(
        E["s5"], "as_of[0]", [pr5[0][0]], "x", target={"kind": "missing_source", "detail": "d"}), EX.ExpansionError), True)

    layer = br.request_pool(E["s5"], "as_of[0]", [h for h, _ in pr5[:3]], "the listed groups do not name the return")
    bx = EV.prepare(E["s5"], E["a5"], E["sc"], ECFG, expansion=layer)
    ex = [c for c in bx["cards"] if c["band"] == "requested_expansion"]
    check("S5 pool remainder: requested_expansion, outside every budget, fused ranks kept, not scored",
          [(c["role"], c["counts_against_budget"], c["ranking"]["overflow_source"], c["ranking"]["s5"]["fused_rank"],
            c["ranking"]["field_states"]["score"]) for c in ex],
          [("applicable_rule_evidence", False, "pool_remainder", 9 + j, "not_applicable") for j in range(3)])
    check("...cards are the pool's own: text and members unchanged",
          [(c["text"], [ci["entry_id"] for ci in c["citations"]]) for c in ex],
          [(c["text"], sorted(m["entry_id"] for m in c["members"])) for c in sorted(pool, key=lambda c: c["fused_rank"])[8:11]])
    check("...the ordinary and extended lists are unchanged",
          [c["text_hash"] for c in bx["cards"] if c["band"] in ("ordinary", "extended")],
          [c["text_hash"] for c in E["b5"]["cards"] if c["band"] in ("ordinary", "extended")])
    check("...the checker passes with the layer", EC.check(bx, E["s5"], E["a5"], E["sc"], ECFG, layer), [])
    check("...and fails without it", bool(EC.check(bx, E["s5"], E["a5"], E["sc"], ECFG)), True)
    check("a second request on the segment exceeds the per-segment bound",
          raises(lambda: br.request_pool(E["s5"], "as_of[0]", [pr5[3][0]], "again", layer=layer), EX.ExpansionError), True)
    t = br.request_s5(E["s5"], "as_of[0]", fo[:2], "the return is named in no pool group",
                      target={"kind": "missing_source", "detail": "the NBS-1 return circular"})
    bt = EV.prepare(E["s5"], E["a5"], E["sc"], ECFG, expansion=t)
    check("a targeted overflow request is allowed before the pool remainder, and recorded",
          [(c["ranking"]["overflow_source"], c["ranking"]["target"]["kind"]) for c in bt["cards"]
           if c["band"] == "requested_expansion"], [("fused_overflow", "missing_source")] * 2)
    check("...the checker passes", EC.check(bt, E["s5"], E["a5"], E["sc"], ECFG, t), [])

    ev0 = E["run"].table.evaluations
    l7 = br.request_pool(E["s7"], "as_of[0]", [h for h, _ in pr7[:2]], "the listed groups do not name the return")
    b7p = EV.prepare(E["s7"], E["a7"], E["sc"], ECFG, expansion=l7)
    ex7 = [c for c in b7p["cards"] if c["band"] == "requested_expansion"]
    up = {r["text_hash"]: r for r in rk}
    check("S7 pool remainder: S7 score and rerank position copied, never rescored",
          [(c["ranking"]["rerank_position"], c["ranking"]["score"] == up[c["text_hash"]]["score"],
            c["ranking"]["field_states"]["score"]) for c in ex7], [(9, True, "present"), (10, True, "present")])
    check("...no model evaluation was added", E["run"].table.evaluations, ev0)
    check("...the checker passes", EC.check(b7p, E["s7"], E["a7"], E["sc"], ECFG, l7), [])
    tamper = copy.deepcopy(l7)
    tamper["requests"][0]["groups"][0]["score"] = {**tamper["requests"][0]["groups"][0]["score"], "logit": 99.0}
    try:
        bad7 = EV.prepare(E["s7"], E["a7"], E["sc"], ECFG, expansion=tamper)
        got = any(p.startswith("4b:") for p in EC.check(bad7, E["s7"], E["a7"], E["sc"], ECFG, tamper))
    except Exception:
        got = False
    check("...a pool-remainder score that differs from S7's fails invariant 4b", got, True)
    check("S7 overflow is refused for the segment once the pool request used its quota",
          raises(lambda: br.request_s7(E["run"], "as_of[0]", fo[:1], "x", layer=l7,
                                       target={"kind": "missing_provision", "detail": "para 4"}), EX.ExpansionError), True)
    res, a7x = br.request_s7(E["run"], "as_of[0]", fo[:2], "the return is named in no pool group",
                             target={"kind": "missing_source", "detail": "the NBS-1 return circular"})
    b7x = EV.prepare(res, a7x, E["sc"], ECFG)
    ex7 = [c for c in b7x["cards"] if c["band"] == "requested_expansion"]
    check("S7 targeted overflow: request_overflow scores them, separately; never ordinary",
          [(c["ranking"]["field_states"]["score"], c["counts_against_budget"], c["ranking"]["request_layer"])
           for c in ex7], [("present", False, "s7_request_overflow")] * 2)
    check("...the checker passes", EC.check(b7x, res, a7x, E["sc"], ECFG), [])
    check("...a second S7 request is refused", raises(lambda: br.request_s7(
        E["run"], "as_of[0]", fo[2:3], "x", target={"kind": "missing_source", "detail": "d"}), EX.ExpansionError), True)
    check("...and so is a pool request on the same segment (S7 overflow counts against it)",
          raises(lambda: br.request_pool(res, "as_of[0]", [pr7[0][0]], "x"), EX.ExpansionError), True)
    check("no method expands on its own", [m for m in dir(br) if "auto" in m or "loop" in m], [])
    E["client"].close()

    print("expansion limits across segments of one question")
    ents2 = many + [mk("900::para-0", 900, "The reporting rules introduced mid-year.", [(D(2020, 7, 1), None)])]
    P = run(pq("What were the reporting rules in 2020?", window=(D(2020, 1, 1), D(2020, 12, 31)),
               gran=DateGranularity.YEAR), ents=ents2, vecs=vm + [vec(1.0)])
    segs = [f"{ep['role']}[{i}]" for ep in P["s5"]["endpoints"] if not ep.get("absent") for i, _ in enumerate(ep["segments"])]
    check("the year splits into two searched segments with different eligible sets",
          (len(segs), len({s["search_key"] for ep in P["s5"]["endpoints"] for s in ep["segments"]})), (2, 2))
    brp = EX.Broker(ECFG, P["r"].data, P["g"], P["reg"], ACFG)
    a0 = [h for h, _ in brp.pool_remainder(P["s5"], segs[0])]
    a1 = [h for h, _ in brp.pool_remainder(P["s5"], segs[1])]
    oth = [h for h in {c["text_hash"] for c in P["s5"]["searches"][P["s5"]["endpoints"][0]["segments"][1]["search_key"]]["pool"]}
           if h not in {c["text_hash"] for c in P["s5"]["searches"][P["s5"]["endpoints"][0]["segments"][0]["search_key"]]["pool"]}]
    check("a group of another segment's search is refused (no cross-segment expansion)",
          bool(oth) and raises(lambda: brp.request_pool(P["s5"], segs[0], oth[:1], "x"), EX.ExpansionError), True)
    L = brp.request_pool(P["s5"], segs[0], a0[:3], "first segment")
    L = brp.request_pool(P["s5"], segs[1], a1[:3], "second segment", layer=L)
    bP = EV.prepare(P["s5"], P["a5"], P["sc"], ECFG, expansion=L)
    check("one request in each segment: six additions, checker clean",
          (sum(c["band"] == "requested_expansion" for c in bP["cards"]),
           EC.check(bP, P["s5"], P["a5"], P["sc"], ECFG, L)), (6, []))
    tight = dataclasses.replace(ECFG, expansion_max_groups_per_question=4)
    brt = EX.Broker(tight, P["r"].data, P["g"], P["reg"], ACFG)
    Lt = brt.request_pool(P["s5"], segs[0], a0[:3], "first segment")
    check("the question-level limit counts additions across segments",
          raises(lambda: brt.request_pool(P["s5"], segs[1], a1[:2], "second", layer=Lt), EX.ExpansionError), True)
    check("...a request that fits the remainder of the question limit is allowed",
          len(brt.request_pool(P["s5"], segs[1], a1[:1], "second", layer=Lt)["requests"]), 2)
    bad_cfg = dataclasses.replace(ECFG, expansion_max_groups_per_question=5)
    bPt = EV.prepare(P["s5"], P["a5"], P["sc"], bad_cfg, expansion=L)
    check("...and the checker reports a bundle over the question limit (invariant 4b)",
          any(p.startswith("4b:") for p in EC.check(bPt, P["s5"], P["a5"], P["sc"], bad_cfg, L)), True)
    P["client"].close()

    print("sufficiency: comparisons and periods (structure only)")
    fake = {"request": {"compare": {"anchor": "dates"}, "named_documents": [],
                        "endpoints": [{"role": "compare_from", "requested": {}}, {"role": "compare_to", "absent": True}]}}
    per = SU._period(fake, [{"segment_id": "compare_from[0]", "structural_status": "has_supporting_evidence", "days": 3}])
    check("an open-ended comparison keeps the absent side absent",
          SU._comparison(fake, per)["state"], "side_absent_open_ended")
    fake["request"]["endpoints"][1] = {"role": "compare_to", "requested": {}}
    per = SU._period(fake, [{"segment_id": "compare_from[0]", "structural_status": "has_supporting_evidence", "days": 3},
                            {"segment_id": "compare_to[0]", "structural_status": "not_supported_by_corpus", "days": 2}])
    check("one side without evidence: one_side_available", SU._comparison(fake, per)["state"], "one_side_available")
    per = SU._period(fake, [{"segment_id": "compare_from[0]", "structural_status": "has_supporting_evidence", "days": 3},
                            {"segment_id": "compare_from[1]", "structural_status": "no_supporting_evidence", "days": 2},
                            {"segment_id": "compare_to[0]", "structural_status": "has_supporting_evidence", "days": 1}])
    check("period coverage counts days by structural status",
          [(p["coverage"], p["days"]) for p in per], [("partial", 5), ("complete", 1)])


def real(check):
    import statistics
    import time
    from src.retrieve import query_parser as qp
    from src.retrieve import search as S
    from src.retrieve.measure_annotate import _Scorer
    print("real data: scope rules from the parsed chunks")
    sc = SC.ScopeIndex.load()
    d = sc.describe()
    check("109 documents carry an applicability statement, in 112 blocks, 101 explicit (all 109 agree with the two audits)",
          (d["documents_with_statement"], d["statements"], d["explicit_applicable"]), (109, 112, 101))
    check("12939 (HFC Directions): explicit HFC, its Chapter IX exception unlocated",
          (sc.statements[12939][0]["status"], [c["category"] for c in sc.statements[12939][0]["categories"]],
           sc.statements[12939][0]["unlocated_exceptions"]),
          ("explicit_applicable", ["hfc"], ["directions contained in Chapter IX"]))
    check("12957 (NBFC credit Directions): seven groups, three partly covered, five excluded",
          [len(sc.statements[12957][0][k]) for k in ("categories", "partly", "excluded")], [7, 3, 5])
    check("10621 is about auditors of NBFCs, not NBFCs", [c["category"] for c in sc.statements[10621][0]["categories"]], ["other"])
    check("12939::clau-42 excludes HFCs in the Upper Layer, a subset",
          sc.exclusions["12939::clau-42"]["subset_qualifier"], "in Upper Layer")

    print("real data: C63 containment, endpoint-aware relationship identity")
    g0 = A.GraphIndex.load()
    ctx = A._Ctx(g0, A.Registry.load(ACFG), ACFG, A.EligibilityConfig("dates_and_graph"))
    c63 = sorted(rid for rid in g0.ids if ctx.rel(rid)["superseded"]["identity"] == "link_endpoint_differs")
    for rid in c63:
        ctx.doc(ctx.rels[rid]["superseded"]["document_id"])
        ctx.doc(ctx.rels[rid]["superseding"]["document_id"])
    pairs = sorted((ctx.rels[r]["superseding"]["document_id"], ctx.rels[r]["superseded"]["document_id"]) for r in c63)
    check("the ten known C63 rows: both ids name corpus documents, but the link names another endpoint",
          pairs, sorted([(5072, 1798), (5072, 3099), (5072, 3128), (5072, 4243), (5072, 4503), (5072, 4860),
                         (5073, 2034), (5825, 2034), (9079, 9255), (9082, 9180)]))
    check("...both numerical ids name corpus documents, yet the record does not count the link as resolved",
          (all(g0.document(a_) and g0.document(b_) for a_, b_ in pairs),
           {ctx.rels[r]["superseded"]["resolved"] for r in c63}), (True, {False}))
    ver = [EV.relationship_identity(ctx.rels[r], ctx.docs) for r in c63]
    check("...none is endpoint-verified; each records the endpoint check",
          {(v["verified"], v["superseded_endpoint_check"]) for v in ver}, {(False, "link_endpoint_differs")})
    for rid in g0.ids:
        rec = ctx.rel(rid)
        for side in ("superseded", "superseding"):
            if rec[side]["document_id"] is not None:
                ctx.doc(rec[side]["document_id"])
    old = {rid for rid in g0.ids if ctx.rels[rid]["superseded"]["resolved"] and ctx.rels[rid]["superseding"]["in_corpus"]}
    new = {rid for rid in g0.ids if EV.relationship_identity(ctx.rels[rid], ctx.docs)["verified"]}
    check("over all 676 records the endpoint-aware rule verifies exactly the earlier both-resolved set "
          "(256), and no C63 row", (len(g0.ids), new == old, len(new), bool(new & set(c63))), (676, True, 256, False))
    # The remaining S5 path: S5's bare-id relationship_evidence, seen from the superseding side.
    rows = []
    for rid in c63:
        i = g0.by_id[rid]
        r = g0.relationships[i]
        if r["superseding_id"] == 5072:
            rows.append({"relationship_index": i, "superseding_id": 5072, "superseded_id": r["superseded_id"],
                         "relation_type": r["relation_type"], "role": "superseding"})
    rel_ev = A._relationship_evidence(ctx, [{"document_id": 5072, "replacement_evidence": [],
                                             "consolidation_or_amendment_evidence": rows,
                                             "withdrawal_evidence": []}], [])
    check("S5 path: S6 marks the six 5072 rows identity_verified from the superseding side",
          [it["identity_verified"] for it in rel_ev[0]["items"]], [True] * 6)
    recs = EV._relationship_records({"relationship_evidence": rel_ev}, ctx.rels, [0], ctx.docs)
    check("...S8-A never takes that as pair verification: all six are relationship_identity_unverified",
          [(r["role"], r["identity_verification"]["superseded_endpoint_check"]) for r in recs],
          [("relationship_identity_unverified", "link_endpoint_differs")] * 6)
    check("...and the one-side S6 flag is kept beside it, unchanged",
          {r["s6_identity_verified_one_side"] for r in recs}, {True})
    print("real data: development phrasings, S5 and S7 (fixed fake scorer)")
    acfg = ACFG
    g = A.GraphIndex.load()
    reg = A.Registry.load(acfg)
    rt = S.Retriever.load()
    rer = RR.Reranker(_Scorer(RCFG.max_length), RCFG)
    rows = [json.loads(x) for x in open(A.ROOT / "data" / "eval" / "dev_phrasings.jsonl", encoding="utf-8")]
    problems, parity, n, times = [], [], 0, []
    seen = {}
    for row in rows:
        ref = D.fromisoformat(row["reference_date"])
        ui = D.fromisoformat(row["ui_date"]) if row.get("ui_date") else None
        s5 = rt.retrieve(qp.parse(row["question"], reference_date=ref, ui_date=ui))
        outs = [("s5", s5)]
        if s5["state"] in ("retrieved", "unsupported_only", "undated"):
            outs.append(("s7", rer.rerank(s5, rt.data).result))
        st = {}
        for kind, res in outs:
            before = A.digest(res)
            ann = A.annotate(res, g, reg, acfg)
            t = time.perf_counter()
            b = EV.prepare(res, ann, sc, ECFG)
            times.append(time.perf_counter() - t)
            p = EC.check(b, res, ann, sc, ECFG) + EC.check_generation_input(GI.build(b, reg), b, reg)
            if A.digest(res) != before:
                p.append("input changed")
            n += 1
            if p:
                problems.append((row["id"], kind, p[:2]))
            st[kind] = b["sufficiency"]["status"]
            seen[(row["id"], kind)] = b
        if len(st) == 2 and st["s5"] != st["s7"]:
            parity.append((row["id"], st))
    check(f"the checker passes on all {n} bundles", problems, [])
    check("S5 and S7 give the same structural status on every phrasing", parity, [])
    b = seen[("DEV-01", "s7")]
    mm = [f for s in b["sufficiency"]["segments"] for f in s["findings"] if f["code"] == "institution_scope_mismatch"]
    check("DEV-01 (NBFC question): bank Directions on lending to NBFCs are flagged as another group, not staleness",
          (bool(mm), mm[0]["staleness"] if mm else None), (True, "not_applicable"))
    b = seen[("DEV-32", "s5")]
    check("DEV-32 (gap, nothing named): no structural evidence", b["sufficiency"]["status"], "no_structural_evidence")
    b = seen[("DEV-18", "s5")]
    f18 = [f for s in b["sufficiency"]["segments"] for f in s["findings"] if f["code"] == "requested_document_not_eligible"]
    check("DEV-18: a withdrawn named document limits, not blocks; its withdrawal records may answer",
          [(f["severity"], bool(f.get("answerable_from"))) for f in f18], [("limits_answer", True)])
    q5072 = qp.parse("Which earlier circulars were consolidated in RBI/2009-10/19?", reference_date=D(2026, 12, 23))
    s5r = rt.retrieve(q5072)
    annr = A.annotate(s5r, g, reg, acfg)
    br_ = EV.prepare(s5r, annr, sc, ECFG)
    gi_ = GI.build(br_, reg)
    c63_ids = set(c63)
    mine = [r for r in br_["relationship_records"] if r["relationship_id"] in c63_ids]
    check("end to end (S5 relationship question naming 5072): its C63 rows reach S8-A only as unverified",
          (br_["request"]["named_documents"], sorted({r["role"] for r in mine}), len(mine)),
          ([5072], ["relationship_identity_unverified"], 6))
    check("...while its two links that do open the corpus page stay verified, though the bundle does not hold "
          "those documents (the record's own page is used)",
          sorted((r["identities"]["superseded"], r["role"]) for r in br_["relationship_records"]
                 if r["identity_verification"]["superseded_endpoint_check"] == "page_matches"),
          [(225, "verified_relationship_evidence"), (1280, "verified_relationship_evidence")])
    check("...the generation input marks them unverified and the checkers pass",
          ({r["pair_identity_verified"] for r in gi_["records"] if r.get("relationship_id") in c63_ids},
           EC.check(br_, s5r, annr, sc, ECFG), EC.check_generation_input(gi_, br_)), ({False}, [], []))
    forged = copy.deepcopy(gi_)
    for r in forged["records"]:
        if r.get("relationship_id") in c63_ids:
            r["role"] = "verified_relationship_evidence"
            r["pair_identity_verified"] = True
    check("...a generation input that presents one as verified is rejected",
          any("C63" in p for p in EC.check_generation_input(forged, br_)), True)
    forged_b = copy.deepcopy(br_)
    for r in forged_b["relationship_records"]:
        if r["relationship_id"] in c63_ids:
            r["role"] = "verified_relationship_evidence"
    check("...and so is a bundle that does", any(p.startswith("7:") for p in EC.check(forged_b, s5r, annr, sc, ECFG)), True)
    print("real data: SQ-0001 reaches the generation input as a verified disclosure (s8-generation-input-2)")
    qsq = qp.parse("Under RBI/2014-15/630, what Loan to Value ratio applied on 15 June 2015 to loans against listed shares?",
                   reference_date=D(2026, 12, 23))
    s5q = rt.retrieve(qsq)
    annq = A.annotate(s5q, g, reg, acfg)
    bq = EV.prepare(s5q, annq, sc, ECFG)
    gq = GI.build(bq, reg)
    entry = next(e for e in reg.entries if e["registry_id"] == "SQ-0001")
    sq = gq["source_quality"]
    on = sorted({s["document_id"] for e in gq["evidence"] for s in e["sources"] if "SQ-0001" in s["source_quality_warnings"]})
    check("one disclosure, SQ-0001, carried only by 9773's paragraph-23 citations",
          ([x["registry_id"] for x in sq], sorted({x["document_id"] for x in sq[0]["affected_citations"]}), on,
           sq[0]["affected_source"]["unit_ids"]), (["SQ-0001"], [9773], [9773], ["9773::clau-33"]))
    check("9658, which prints related paragraph-23 text, is in the evidence and not marked",
          (9658 in {s["document_id"] for e in gq["evidence"] for s in e["sources"]},
           any(x["document_id"] == 9658 for x in sq[0]["affected_citations"])), (True, False))
    check("the verified description, all four quotations and the scope limits reach the model",
          (sq[0]["description"] == entry["description"], len(sq[0]["supporting_evidence"]),
           sq[0]["version_restriction"] == entry["version_restriction"],
           sq[0]["interpretation"]["disclose"] == entry["downstream_interpretation"]["disclose"]), (True, 4, True, True))
    check("the checkers pass with the real registry", (EC.check(bq, s5q, annq, sc, ECFG),
                                                      EC.check_generation_input(gq, bq, reg)), ([], []))
    print(f"  (preparation over {n} bundles: median {statistics.median(times) * 1000:.0f} ms, "
          f"max {max(times) * 1000:.0f} ms)")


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
