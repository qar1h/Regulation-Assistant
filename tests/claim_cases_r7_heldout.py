"""Held-out statements for the r7 claim checks: labelled before their first run, when the rules were already fixed, and run once.

The same author wrote the checks and this table, so it is no independent proof. **Do not change a check because of a row here**;
move such a row to the development table first and write a new held-out one. Row: (case, cites, text, want).
"""
from src.generate import case_loader as CL
from tests.loader_fixtures import circular, day, question
from tests.r7_fixtures import BANK, HFC, NBFC, _case, _p, group, scope

A2 = day("2071-03-10")
CASES = {
    # two filings, one deadline, one channel, one retention rule
    "KITE": _case(question("On 10 March 2071, by when did banks have to deliver the glider return, and in what form did they have to deliver the pilot roster?", date=A2, groups=[group("bank", "banks")]),
                  [circular(issued="2069-04-01", applicability=BANK, passages=[
                      _p("p2", "2.", "Every bank shall deliver a glider return to the Regional Office not later than the fifteenth day of the following month. The glider return shall be accompanied by a pilot roster.", "2070-01-01", head="Glider return"),
                      _p("p6", "6.", "Every bank shall deliver the wind-tunnel certificate in electronic form only and preserve a copy for eight years.", "2070-01-01", head="Wind-tunnel certificate")])]),
    # a cap with a basis, a permission above it, an exception
    "SALT": _case(question("What was the exposure cap of housing finance companies to salt warehouses on 10 March 2071?", date=A2, groups=[group("hfc", "housing finance companies")]),
                  [circular(issued="2069-04-01", applicability=HFC, passages=[
                      _p("p3", "3.", "The exposure of a housing finance company to salt warehouses shall not exceed 9 per cent of its Tier 1 capital. "
                         "The Board may approve an additional exposure of up to 2 per cent of Tier 1 capital, provided that the warehouse is insured.", "2070-01-01", head="Salt warehouses")])]),
    # a circular for a part of the group, no figure in one sentence
    "WOOL": _case(question("On 10 March 2071, how often did non-banking financial companies have to value pledged wool?", date=A2, groups=[group("nbfc", "non-banking financial companies")]),
                  [circular(issued="2069-04-01", applicability=scope("These instructions apply to non-banking financial companies accepting public deposits.", ("nbfc", "non-banking financial companies", "accepting public deposits")), passages=[
                      _p("p5", "5.", "The company shall value pledged wool at least once in every fortnight. Pledged wool shall not be stored with the borrower.", "2070-01-01", head="Valuation")])]),
}
ROWS = [
    ("KITE", ["E1.1"], "Banks had to deliver the glider return to the Regional Office not later than the fifteenth day of the following month.", "show"),
    ("KITE", ["E1.1"], "Banks had to deliver the glider return by the 15th day of the following month.", "show"),
    ("KITE", ["E1.1"], "The pilot roster had to accompany the glider return that banks delivered.", "show"),
    ("KITE", ["E2.1"], "Banks had to deliver the wind-tunnel certificate in electronic form only.", "show"),
    ("KITE", ["E2.1"], "Banks had to deliver the pilot roster in electronic form.", "withhold"),
    ("KITE", ["E2.1"], "The glider return of a bank must be delivered electronically.", "withhold"),
    ("KITE", ["E1.1", "E2.1"], "Banks had to deliver the pilot roster in electronic form.", "withhold"),
    ("KITE", ["E1.1"], "Banks had to preserve a copy of the glider return for eight years.", "withhold"),
    ("KITE", ["E1.1"], "Banks had to deliver the glider return not later than the fifth day of the following month.", "withhold"),
    ("KITE", ["E2.1"], "Banks had to keep a copy of the wind-tunnel certificate for eight years.", "show"),
    ("KITE", ["E2.1"], "Banks were allowed to deliver the wind-tunnel certificate on paper.", "withhold"),
    ("SALT", ["E1.1"], "The exposure of an HFC to salt warehouses could not exceed 9 per cent of its Tier 1 capital.", "show"),
    ("SALT", ["E1.1"], "Housing finance companies could lend at most 9% of Tier 1 capital against salt warehouses.", "show"),
    ("SALT", ["E1.1"], "The exposure of a housing finance company to salt warehouses could not exceed 9 per cent of its total assets.", "withhold"),
    ("SALT", ["E1.1"], "Housing finance companies had an exposure cap of 11 per cent of Tier 1 capital for salt warehouses.", "withhold"),
    ("SALT", ["E1.1"], "The Board of a housing finance company could approve up to 2 per cent of Tier 1 capital more, provided that the warehouse was insured.", "show"),
    ("SALT", ["E1.1"], "The Board of a housing finance company could approve a further exposure of up to 2 per cent of Tier 1 capital.", "qualify"),
    ("SALT", ["E1.1"], "The Board of a housing finance company must approve an additional 2 per cent of Tier 1 capital if the warehouse is insured.", "withhold"),
    ("SALT", ["E1.1"], "A housing finance company needed exposure of at least 9 per cent of Tier 1 capital to salt warehouses.", "withhold"),
    ("SALT", ["E1.1"], "Banks could not expose more than 9 per cent of Tier 1 capital to salt warehouses.", "withhold"),
    ("WOOL", ["E1.1"], "Non-banking financial companies accepting public deposits had to value pledged wool at least once in every fortnight.", "show"),
    ("WOOL", ["E1.1"], "Non-banking financial companies had to value pledged wool at least once in every fortnight.", "qualify"),
    ("WOOL", ["E1.1"], "Non-banking financial companies accepting public deposits had to value pledged wool every month.", "withhold"),
    ("WOOL", ["E1.1"], "Pledged wool could be stored with the borrower.", "withhold"),
    ("WOOL", ["E1.1"], "Pledged wool could not be stored with the borrower of a non-banking financial company accepting public deposits.", "show"),
]


def evidence(name, cache={}):
    from src.generate import claim_check2 as C2
    if name not in cache:
        x = CL.build(CASES[name])
        cache[name] = C2.Evidence2(*(x[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")))
    return cache[name]
