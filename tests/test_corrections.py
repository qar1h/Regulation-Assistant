"""S8-B: the corrected model-facing representation (C78 to C81). No model is loaded.

    python -m tests.test_corrections

- scope label revision 2 (`scope_label.label2`): Correction 0 as the model sees it;
- relationship label (`relation_label.py`): Correction A;
- view revision 3 (`model_view.render3`) and its independent reader;
- the deterministic checks that would have caught B09's wrong circular.
"""
import copy
import json
import sys
from datetime import date as D
from pathlib import Path

from src.generate import generation_input as GI
from src.generate import model_view as V
from src.generate import model_view_check as VC
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope as SC
from src.generate import scope_label as SL
from src.generate import scope_v1 as S1
from tests.test_evidence import CHUNKS, FULLREG, SDOCS, end, evidence, inst, pq, q, run, set_end

ROOT = Path(__file__).resolve().parents[1]
S8B = ROOT / "data" / "benchmark" / "s8b"


def raises(f, exc=Exception):
    try:
        f()
    except exc:
        return True
    return False


def names(gi):
    return RN.names(gi, {501: {"title": "Old guidelines", "rbi_ref": "RBI/2018-19/501", "dept_ref": None, "issue_date": "2018-04-01"}})


def render(gi, L, R, N, **k):
    return V.render3(gi, L, R, N, **k)


def edited(view, old, new, n=1):
    assert old in view["text"], f"nothing to damage: {old!r}"
    return {**view, "text": view["text"].replace(old, new, n)}


def row(view, start):
    return next((x for x in view["text"].split("\n") if x.startswith(start)), None)


def fixture():
    parsed = inst(pq("What did the guidelines say on lending against shares and digital lending?", as_of=D(2020, 1, 1), named=(501,)),
                  ("nbfc", "positive", None))

    def inj(s5):
        set_end(s5, "501::clau-1", end("2021-04-01", 502))
        s5["relationship_evidence"] = [evidence(501), evidence(513)]
    return run(parsed, inj)["b7"]


def synthetic_record(kind, verified=True, identity=None, new="2024-05-01", old="2020-01-01", date=None, basis=None, established=False, **k):
    """One relationship record of an invented pair, in the bundle's own shape."""
    identity = identity or ("link_matches_document" if verified else "link_endpoint_differs")
    rec = {"record_id": "R1", "document_id": 880001, "relationship_id": "rel:x", "evidence_kind": kind,
           "role": "verified_relationship_evidence" if verified else "relationship_identity_unverified",
           "identities": {"superseding": 880002, "superseded": 880001, "superseded_identity": identity, "both_resolved": verified},
           "identity_verification": {"verified": verified, "superseded_identity": identity,
                                     "superseded_endpoint_check": "page_matches" if verified else identity},
           "statement_kind": "direct_statement", "scope": "whole",
           "dates": {"relationship_date": date, "date_basis": basis, "effective_date_established": established},
           "per_endpoint": [{"endpoint_role": "undated", "relative_to_segment": "no_requested_date", "presentation": "no_requested_date"}], **k}
    rel = {"superseding": {"document_id": 880002, "reference": "SYN/2024/2", "issue_date": new},
           "superseded": {"document_id": 880001, "reference": "SYN/2020/1"},
           "sources": {"evidence_items": [{"target_date": old}] if old else [{}]}}
    return rec, rel


def bundle_of(*pairs, withdrawn=(), named=(880001,), intent="relationship"):
    recs, rels = [], {}
    for i, (rec, rel) in enumerate(pairs, 1):
        rec = {**rec, "record_id": f"R{i}", "relationship_id": f"rel:{i}"}
        recs.append(rec)
        rels[f"rel:{i}"] = rel
    return {"relationship_records": recs, "relationships": rels, "documents": {}, "cards": [],
            "withdrawal_records": [{"record_id": f"W{i}", "document_id": d, "withdrawn_on": day} for i, (d, day) in enumerate(withdrawn, 1)],
            "request": {"intent": intent, "named_documents": list(named)}}


def scope_part(check):
    print("scope label 2: what the statement includes, excludes and leaves open")
    ix = SC.ScopeIndex.load()
    lab = lambda d, cat, chunk="x": SL.label2(ix.member_scope(d, chunk, "9. x", [q(cat)]))
    lb = lab(12952, "nbfc")
    check("12952: seven groups included, eight excluded, whole quotation",
          (lb["state"], len(lb["stated_categories"]), len(lb["excluded"]), "(viii)" in lb["statement"]["quote"]), ("stated", 7, 8, True))
    check("12952 against NBFCs in general: covers listed categories only, so no match", lb["comparison"][0]["outcome"], "overlap_not_established")
    lb = lab(12957, "hfc")
    check("12957: the groups to which it applies only partly are kept", [g["detail"] or g["category"] for g in lb["partly"]], ["bl", "cic", "p2p"])
    none = next(d for d in ix.wording if not ix.wording[d])
    lost = next(d for d in ix.wording if ix.wording[d] and d not in ix.statements)
    check("an undetected statement and an absence of wording are different answers", (lab(none, "nbfc")["absence"], lab(lost, "nbfc")["absence"]),
          ("no_applicability_wording_in_text", "wording_present_no_document_statement_found"))
    rec = ix.member_scope(12952, "x", "y", [q("nbfc")])
    before = copy.deepcopy(rec)
    SL.label2(rec)
    check("the scope record is not modified", rec, before)
    check("an explicit scope without its quotation is refused", raises(lambda: SL.label2({**rec, "source": None}), SL.ScopeLabelError))
    check("an unknown scope without its reason is refused",
          raises(lambda: SL.label2({**ix.member_scope(none, "x", "y", []), "absence": None}), SL.ScopeLabelError))
    old = S1.ScopeIndex(CHUNKS, SDOCS).member_scope(602, "602::clau-5", "x", [q("nbfc")])
    check("a revision-1 record is refused: it never looked for exclusions", raises(lambda: SL.label2(old), SL.ScopeLabelError))


def relation_part(check):
    print("relationship label: what a record is, and what it does not establish")
    one = lambda *a, **k: RL.labels(bundle_of(synthetic_record(*a, **k)))
    kinds = {"documents_consolidation": ("consolidation", "no"), "documents_amendment": ("amendment", "no"),
             "documents_partial_withdrawal": ("partial_withdrawal", "no"), "states_replacement": ("replacement_of_whole_document", "yes"),
             "states_replacement_scope_unspecified": ("replacement_extent_not_stated", "extent_not_stated"),
             "quotes_an_earlier_replacement": ("replacement_quoted_from_an_earlier_text", "quoted_from_an_earlier_text"),
             "something_new": ("unclear", "no")}
    check("each kind of record gets its own name; only a stated whole replacement says yes",
          {k: (lambda r: (r["type"], r["establishes_direct_replacement"]))(one(k)["records"]["R1"]) for k in kinds}, kinds)
    r = one("states_replacement", verified=False)
    check("a replacement whose pair is not identified does not say yes",
          (r["records"]["R1"]["establishes_direct_replacement"], r["assessments"][0]["direct_replacement"]),
          ("pair_not_identified", "not_established_by_supplied_records"))
    r = one("states_replacement")["records"]["R1"]
    check("order from the two issue dates", (r["order"], r["acting"]["reference"], r["affected"]["reference"]), ("acting_is_later", "SYN/2024/2", "SYN/2020/1"))
    check("without both dates, or with equal ones, or reversed, the order is not assumed",
          [one("documents_amendment", **k)["records"]["R1"]["order"] for k in ({"old": None}, {"old": "2024-05-01"}, {"old": "2025-01-01"})],
          ["not_established", "not_established", "affected_is_later"])
    r = one("states_replacement", date="2024-06-01", basis="stated", established=True)["records"]["R1"]
    check("the date keeps its basis", r["date"], {"day": "2024-06-01", "basis": "stated", "established": True})
    check("a missing date stays missing", one("states_replacement")["records"]["R1"]["date"], {"day": None, "basis": None, "established": False})

    print("the assessment of each earlier circular")
    a = RL.labels(bundle_of(synthetic_record("documents_consolidation"), synthetic_record("documents_consolidation", verified=False),
                            withdrawn=[(880001, "2025-11-28")]))["assessments"]
    check("consolidations, an unidentified pair and a withdrawal together establish nothing", a,
          [{"about": 880001, "direct_replacement": "not_established_by_supplied_records", "stated_by": [],
            "other_records": {"consolidation": ["R1"]}, "pair_not_identified": ["R2"], "withdrawn": ["W1"]}])
    a = RL.labels(bundle_of(synthetic_record("documents_consolidation"), synthetic_record("states_replacement")))["assessments"][0]
    check("a stated replacement is found beside a consolidation", (a["direct_replacement"], a["stated_by"], a["other_records"]),
          ("stated_by_a_supplied_record", ["R2"], {"consolidation": ["R1"]}))
    a = RL.labels(bundle_of(withdrawn=[(880001, "2025-11-28")]))["assessments"]
    check("a withdrawal without any relationship: not established, and the withdrawal is still listed",
          (len(a), a[0]["direct_replacement"], a[0]["withdrawn"]), (1, "not_established_by_supplied_records", ["W1"]))
    check("a question about a date gets no row for documents that are only withdrawn",
          RL.labels(bundle_of(withdrawn=[(880001, "2025-11-28")], intent="point_in_time"))["assessments"], [])
    text = json.dumps(RL.labels(bundle_of(synthetic_record("documents_consolidation"))))
    check("nothing says that no replacement exists", any(w in text for w in ("no_replacement", "never_replaced", "none_exists")), False)


def view_part(check):
    b = fixture()
    gi = GI.build(b, FULLREG)
    L, R, N = SL.labels2(b), RL.labels(b), names(gi)
    v = render(gi, L, R, N)
    print("view 3")
    check("the text reads back to every fact", VC.check(v, gi, L, N, R), [])
    check("its version, and that it may be a production candidate", (v["view_version"], v["production_eligible"], v["relation_label_version"]),
          ("s8-model-view-3", True, "s8-relation-label-1"))
    check("no relationship row speaks of superseding or superseded, whatever its type",
          [x for x in v["text"].split("\n") if x.startswith("relationship R") and "supersed" in x], [])
    check("R3 is a consolidation of an unidentified pair, and says that it establishes no replacement",
          all(x in row(v, "relationship R3 ") for x in ("relationship R3 consolidation", "pair_identity not_verified link_endpoint_differs",
                                                       "establishes_direct_replacement no")))
    half = render(gi, L, None, N)
    check("Correction 0 alone is its own version, with the old relationship rows",
          (half["view_version"], half["production_eligible"], VC.check(half, gi, L, N), "superseding" in half["text"]),
          ("s8-model-view-3-scope-only", False, [], True))
    drop = lambda t: [x for x in t.split("\n") if not x.startswith(("relationship R", "replacement_evidence "))]
    check("Correction A changes the relationship rows and nothing else", drop(v["text"]), drop(half["text"]))
    check("labels of the wrong revision, or missing ones, are refused",
          [raises(lambda: render(*x), V.ModelViewError) for x in ((gi, None, R, N), (gi, {**L, "scope_label_version": "s8-scope-label-1"}, R, N),
                                                                   (gi, L, {**R, "records": {}}, N), (gi, L, R, None))], [True] * 4)
    before = json.dumps(gi)
    check("rendering is deterministic and changes nothing", (render(gi, L, R, N) == v, json.dumps(gi) == before), (True, True))

    print("damage is caught")
    neg = lambda name, old, new: check(name, bool(VC.check(edited(v, old, new), gi, L, N, R)))
    neg("a consolidation renamed as a replacement", "R3 consolidation", "R3 replacement_of_whole_document")
    neg("a record that claims to establish a replacement", "establishes_direct_replacement no", "establishes_direct_replacement yes")
    neg("an unidentified pair presented as identified", "pair_identity not_verified", "pair_identity verified")
    neg("later and earlier swapped", "later_document", "earlier_document") if "later_document" in v["text"] else neg("roles swapped", "acting_document", "affected_document")
    neg("the assessment removed", row(v, "replacement_evidence ") + "\n", "")

    print("scope in the text, on the real corpus")
    r2 = json.loads((S8B / "r2" / "cases_prepared.json").read_text(encoding="utf-8"))["B01"]["generation_input"]
    ix, cats = SC.ScopeIndex.load(), SC.question_categories(r2["task"])
    lab, g = {}, copy.deepcopy(r2)
    for e in g["evidence"]:
        for s in e["sources"]:
            rec = ix.member_scope(s["document_id"], s["start_dates"][0]["unit_id"], s["clause_ref"], cats)
            lab[s["citation_id"]] = {"document_id": s["document_id"], **SL.label2(rec)}
            s["scope"] = {"status": rec["status"], "question_comparison": [{k: c[k] for k in ("question_category", "outcome")} for c in rec["question_comparison"]]}
    L = {"scope_label_version": SL.SCOPE_LABEL2_VERSION, "labels": lab}
    R, N = RL.labels(bundle_of(named=(), intent="current")), RN.names(g, RN.catalogue())
    v = render(g, L, R, N)
    check("B01 reads back", VC.check(v, g, L, N, R), [])
    d = row(v, "document 12952 ")
    check("12952: included and excluded groups, by name", all(x in d for x in (
        "applies_to nbfc(d) nbfc(icc) nbfc(factor) nbfc(mfi) nbfc(ifc) nbfc(idf) hfc", "does_not_apply_to", '"MGC"', "nbfc(p2p)", "nbfc(aa)", "cic", '"SPD"', '"NOFHC"')))
    check("a group limited by the source is never listed as excluded whole",
          'does_not_apply_to_part nbfc "holding Certificate of Registration as ‘Type I NBFC"' in d, True)
    n = [x for x in v["text"].split("\n") if x.startswith("applicability ")]
    check("each statement is quoted once and whole, however many citations use it",
          (len(n), len(n) == len(set(n)), all(json.dumps(x["statement"]["quote"], ensure_ascii=False) in v["text"] for x in lab.values() if x["statement"])),
          (len({x["statement"]["chunk_id"] for x in lab.values() if x["statement"]}), True, True))
    check("a document without a found statement says which kind of unknown it is",
          all(x["statement"] or f"applies_to not_stated {x['absence']}" in v["text"] for x in lab.values()))
    for name, old, new in (("an applicability row removed", row(v, "applicability ") + "\n", ""),
                           ("one word of an applicability statement", "shall be applicable to the following", "shall not be applicable to the following"),
                           ("an exclusion cut from the end of a statement", "; (viii) ‘NBFCs in Base layer having customer interface but not availing public funds’", ""),
                           ("an excluded group dropped", " nbfc(aa)", ""), ("an included group added", "applies_to nbfc(d)", "applies_to nbfc nbfc(d)"),
                           ("the limit of a group dropped", 'does_not_apply_to_part nbfc "holding Certificate of Registration as ‘Type I NBFC"', "does_not_apply_to nbfc"),
                           ("the unknown turned into another unknown", "no_applicability_wording_in_text", "wording_present_no_document_statement_found")
                           if "no_applicability_wording_in_text" in v["text"] else ("HFC turned into NBFC", "applies_to hfc", "applies_to nbfc")):
        check(f"B01 damage is caught: {name}", bool(VC.check(edited(v, old, new), g, L, N, R)))


def b09_part(check):
    print("B09: six consolidations, and the answer the 4B gave")
    b = json.loads((S8B / "r3" / "evidence_bundles.json").read_text(encoding="utf-8"))["B09"]
    gi = json.loads((S8B / "r2" / "cases_prepared.json").read_text(encoding="utf-8"))["B09"]["generation_input"]
    R, N = RL.labels(b), RN.names(gi, RN.catalogue())
    L = {"scope_label_version": SL.SCOPE_LABEL2_VERSION, "labels": {}}
    v = render(gi, L, R, N)
    check("reads back", VC.check(v, gi, L, N, R), [])
    check("all six are consolidations; one pair is not identified; none establishes a replacement",
          ([r["type"] for r in R["records"].values()], [k for k, r in R["records"].items() if r["pair_identity"] != "verified"],
           {r["establishes_direct_replacement"] for r in R["records"].values()}), (["consolidation"] * 6, ["R1"], {"no"}))
    check("each later circular keeps its own number and reference", {k: (r["acting"]["document_id"], r["acting"]["reference"]) for k, r in R["records"].items()},
          {"R1": (5072, "RBI/2009-10/19"), "R2": (5845, "RBI/2010-11/29"), "R3": (7394, "RBI/2012-13/33"), "R4": (8173, "RBI/2013-14/46"),
           "R5": (9078, "RBI/2014-15/52"), "R6": (9913, "RBI/2015-16/107")})
    check("the assessment: not established by the supplied records, and the withdrawal is listed", R["assessments"],
          [{"about": 1798, "direct_replacement": "not_established_by_supplied_records", "stated_by": [],
            "other_records": {"consolidation": ["R2", "R3", "R4", "R5", "R6"]}, "pair_not_identified": ["R1"], "withdrawn": ["W1"]}])
    check("the withdrawal date is still in the text", "withdrawal 2025-11-28" in v["text"])
    check("an inherited date is not shown as established", "dated 2010-07-01 inherited_from_older_instrument not_established" in v["text"])
    neg = lambda name, old, new: check(f"damage is caught: {name}", bool(VC.check(edited(v, old, new), gi, L, N, R)))
    neg("two later circulars swapped", "later_document 5845", "later_document 7394")
    neg("a reference moved to another record", 'later_document 5845 "RBI/2010-11/29"', 'later_document 5845 "RBI/2009-10/19"')
    neg("the date made established", "inherited_from_older_instrument not_established", "inherited_from_older_instrument established")

    r = json.loads((S8B / "r4" / "runs" / "4B-C-B09_run.json").read_text(encoding="utf-8"))["answer"]["text"]
    bad = RL.text_problems(r, R, N)
    check("the 4B's claim 2 is caught: it cites R2 and names R1's circular, in the statement and as a document number",
          [x for x in bad if x.startswith("claim_2:names_a_document_of_another_record")],
          ["claim_2:names_a_document_of_another_record:RBI/2009-10/19:R1", "claim_2:names_a_document_of_another_record:5072:R1"])
    check("the other five claims name the right circulars", [x for x in bad if "another_record" in x and not x.startswith("claim_2:")], [])
    check("all six claims call a consolidation a supersession, and all six are caught",
          sum("replacement_wording_without_a_replacement_record" in x for x in bad), 6)
    claim = lambda st, ids, **k: {"claims": [{"claim_id": "c", "claim_type": "historical_relationship", "statement": st, "citation_ids": ids, "quoted_values": [],
                                              "qualifications": [], **k}]}
    ok = "RBI/2004-05/69 was consolidated in RBI/2010-11/29. The records do not establish that a circular replaced it."
    check("a correct statement raises nothing", RL.answer_problems(claim(ok, ["R2"]), R, N), [])
    check("a reference that no record holds is caught", RL.answer_problems(claim("Consolidated in RBI/2010-11/30.", ["R2"]), R, N),
          ["c:reference_in_no_supplied_record:RBI/2010-11/30"])
    check("a longer reference is not mistaken for a shorter one", RL.answer_problems(claim("Consolidated in RBI/2010-11/291.", ["R2"]), R, N),
          ["c:reference_in_no_supplied_record:RBI/2010-11/291"])
    good = RL.labels(bundle_of(synthetic_record("states_replacement")))
    check("a stated replacement may be called one", RL.answer_problems(claim("SYN/2024/2 replaced SYN/2020/1.", ["R1"]), good, {"names": {}}), [])


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:600]))
        if not ok:
            failures.append(name)
    for part in (scope_part, relation_part, view_part, b09_part):
        part(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
