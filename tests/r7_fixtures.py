"""Invented cases for the r7 tests, on subjects that no earlier case uses. NOT acceptance cases.

    ev = evidence("TWO")        # claim_check2.Evidence2 of one case, built by the production loader
"""
from src.generate import case_loader as CL
from tests.loader_fixtures import circular, day, passage, question, relation, use

A1 = day("2061-05-20")


def scope(text, *covers, **k):
    return {"text": text, "covers": [{"group": g, "words": w, "condition": c} for g, w, c in covers], "does_not_cover": [], "covers_in_part": [], "limited_to": None, "unclear": False, **k}


def group(g, words, use_="asked"):
    return {"group": g, "words": words, "use": use_}


HFC = scope("This Order applies to housing finance companies.", ("hfc", "housing finance companies", None))
NBFC = scope("This Order applies to non-banking financial companies.", ("nbfc", "non-banking financial companies", None))
BANK = scope("This Order applies to banks.", ("bank", "banks", None))
RAFT = scope("This Order applies to banks that finance river ferries.", ("bank", "banks", "that finance river ferries"))


def _p(i, clause, text, start="2060-01-01", known="established", **k):
    return passage(i, f"{clause} {text}", start, known, clause=f"{clause} {k.pop('head', 'Requirement')}", **k)


def _case(q, circulars, **k):
    rec = {"relationships": [], "withdrawals": [], "texts_not_supplied": [], **k}
    return {"format": "s8b-case-format-1", "case_id": "T01", "question": q, "circulars": circulars, "records": rec}


CASES = {
    # one duty and its channel stand in two clauses about different filings
    "TWO": _case(question("On 20 May 2061, within how many days did housing finance companies have to lodge the vendor attestation, and through which gateway did they have to lodge the signed inventory?",
                          date=A1, groups=[group("hfc", "housing finance companies")]),
                 [circular(issued="2059-11-02", applicability=HFC, passages=[
                     _p("p4", "4.", "The company shall lodge its half-yearly vendor attestation within 45 days of the end of the half-year. A signed inventory shall accompany the attestation.", head="Vendor attestation"),
                     _p("p7", "7.", "The company shall lodge the annual Locker Census through the Harbour Gateway.", head="Locker Census")])]),
    # a percentage with its basis, a frequency, a minimum and an exception
    "BUF": _case(question("What liquid buffer did non-banking financial companies have to hold on 20 May 2061?", date=A1, groups=[group("nbfc", "non-banking financial companies")]),
                 [circular(issued="2059-11-02", applicability=NBFC, passages=[
                     _p("p4", "4.", "The company shall hold a liquid buffer of not less than 6.5 per cent of its outstanding seed loans at the close of each month, except for seed loans guaranteed by a State. "
                        "The company shall report a shortfall by the end of the ninth business day after the close of the month.", head="Liquid buffer")])]),
    # permission only, with a condition
    "MAY": _case(question("On 20 May 2061, by how long could banks postpone the second mooring instalment?", date=A1, groups=[group("bank", "banks")]),
                 [circular(issued="2059-11-02", applicability=BANK, passages=[
                     _p("p6", "6.", "A bank may postpone the second mooring instalment by up to 20 days if the borrower has given written notice.", head="Postponement")])]),
    # duty only
    "PAD": _case(question("On 20 May 2061, how long could a harbour advance of non-banking financial companies run?", date=A1, groups=[group("nbfc", "non-banking financial companies")]),
                 [circular(issued="2059-11-02", applicability=NBFC, passages=[
                     _p("p3", "3.", "A harbour advance shall not run for more than 130 days. The company shall test its ledger copies at least once every seven calendar months.", head="Tenor")])]),
    # the group in the question has the condition of the circular
    "RAFT": _case(question("As of 20 May 2061, what is the current rust inspection interval for banks that finance river ferries?", "current_rule", date=A1, groups=[group("bank", "banks")]),
                  [circular(issued="2059-11-02", applicability=RAFT, passages=[
                      _p("p5", "5.", "The bank shall have each ferry inspected for rust at least once every 14 months.", head="Rust inspection")])]),
    # the same circular, but the question is about all banks
    "ALLB": _case(question("As of 20 May 2061, what is the current rust inspection interval for banks?", "current_rule", date=A1, groups=[group("bank", "banks")]),
                  [circular(issued="2059-11-02", applicability=RAFT, passages=[
                      _p("p5", "5.", "The bank shall have each ferry inspected for rust at least once every 14 months.", head="Rust inspection")])]),
    # a defect in the printed text
    "DEF": _case(question("On 20 May 2061, what ceiling applied to orchard loans of banks?", date=A1, groups=[group("bank", "banks")]),
                 [circular(issued="2059-11-02", applicability=BANK, passages=[
                     _p("p8", "8.", "Orchard loans shall not exceed 12 (twenty) per cent of the bank's owned funds. The bank shall list its orchard loans in the plantation register.", head="Orchard loans",
                        defect={"what_is_wrong": "The figure and the words of the ceiling differ.", "disclose": "Clause 8 prints two different ceilings.",
                                "words": [{"circular": "c1", "kind": "printed_text", "quote": "12 (twenty) per cent"}]})])]),
    # two groups in two periods, each covered once
    "GRID": _case(question("What was the tide log interval for banks and housing finance companies in March 2061 and in September 2061?", "comparison", None,
                           {"first": "2061-03-01", "last": "2061-03-31"}, {"first": "2061-09-01", "last": "2061-09-30"}, [group("bank", "banks"), group("hfc", "housing finance companies")]),
                  [circular(issued="2059-11-02", applicability=BANK, passages=[_p("p1", "2.", "The bank shall close its tide log every 6 days.", end="2061-07-01", uses=[use("first_period")], head="Tide log")]),
                   circular("c2", 910002, "2061-06-02", HFC, [_p("p2", "9.", "The company shall close its tide log every 11 days.", "2061-07-01", uses=[use("second_period")], head="Tide log")])]),
    # rule text for another group only
    "OTHER": _case(question("What liquid buffer did non-banking financial companies have to hold on 20 May 2061?", date=A1, groups=[group("nbfc", "non-banking financial companies")]),
                   [circular(issued="2059-11-02", applicability=HFC, passages=[_p("p4", "4.", "The company shall hold a liquid buffer of not less than 8.5 per cent of its deposits.", head="Liquid buffer")])]),
    # only an ended text
    "OLD": _case(question("As of 20 May 2061, what is the current rust inspection interval for banks?", "current_rule", date=A1, groups=[group("bank", "banks")]),
                 [circular(issued="2055-11-02", applicability=BANK, passages=[
                     _p("p5", "5.", "The bank shall have each ferry inspected for rust at least once every 14 months.", "2056-01-01", end="2060-01-01", uses=[use(role="background")], head="Rust inspection")])]),
    # an assumed start date
    "ASSUMED": _case(question("On 20 May 2061, what ceiling applied to orchard loans of banks?", date=A1, groups=[group("bank", "banks")]),
                     [circular(issued="2059-11-02", applicability=BANK, passages=[
                         _p("p8", "8.", "Orchard loans shall not exceed 12 per cent of the bank's owned funds.", "2059-11-02", "assumed_from_issue_date", head="Orchard loans")])]),
    # the same sentence with two figures
    "PAIR": _case(question("On 20 May 2061, what ceiling applied to orchard loans of banks?", date=A1, groups=[group("bank", "banks")]),
                  [circular(issued="2059-11-02", applicability=BANK, passages=[_p("p8", "8.", "Orchard loans shall not exceed 12 per cent of the bank's owned funds.", head="Orchard loans")]),
                   circular("c2", 910002, "2059-11-03", BANK, [_p("p9", "8.", "Orchard loans shall not exceed 17 per cent of the bank's owned funds.", head="Orchard loans")])]),
    # the question names no group, the circular names none either
    "OPEN": _case(question("On 20 May 2061, what ceiling applied to orchard loans?", date=A1, groups=[]),
                  [circular(issued="2059-11-02", applicability=None, passages=[_p("p8", "8.", "Orchard loans shall not exceed 12 per cent of owned funds.", head="Orchard loans")])]),
    # one circular for both groups, a clause that sets one of them apart
    "LAMP": _case(question("On 20 May 2061, how often did housing finance companies and non-banking financial companies other than housing finance companies have to renew the lantern permit?", date=A1,
                           groups=[group("hfc", "housing finance companies"), group("nbfc", "non-banking financial companies other than housing finance companies")]),
                  [circular(issued="2059-11-02", applicability=scope("This Order applies to non-banking financial companies, including housing finance companies.", ("nbfc", "non-banking financial companies", None), ("hfc", "housing finance companies", None)), passages=[
                      _p("p2", "2.", "A non-banking financial company, except a housing finance company, shall renew its lantern permit every 4 weeks.", head="Lantern permit"),
                      _p("p3", "3.", "A housing finance company shall renew its lantern permit every 9 weeks.", head="Lantern permit of housing finance companies")])]),
    # relationships: one stated with a date, one without, one consolidation, one withdrawal
    "REL": _case(question("Which circulars replaced TST/KL/1, TST/KL/2 and TST/KL/4?", "relationship", None, groups=[], names=["c1", "c2", "c4"]),
                 [circular(issued="2050-01-10"), circular("c2", 910002, "2052-01-10"), circular("c3", 910003, "2054-01-10"), circular("c4", 910004, "2049-01-10"), circular("c5", 910005, "2055-01-10")],
                 relationships=[relation("r1", "replacement", "c2", {"circular": "c1"}, "2052-03-01"), relation("r2", "replacement", "c3", {"circular": "c2"}, None, "unknown"),
                                relation("r3", "consolidation", "c5", {"circular": "c4"}, "2055-02-01")],
                 withdrawals=[{"id": "w1", "circular": "c4", "day": "2057-08-09"}]),
}


def loaded(name, cache={}):
    if name not in cache:
        cache[name] = CL.build(CASES[name])
    return cache[name]


def evidence(name, cache={}):
    from src.generate import claim_check2 as C2
    if name not in cache:
        x = loaded(name)
        cache[name] = C2.Evidence2(*(x[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")))
    return cache[name]
