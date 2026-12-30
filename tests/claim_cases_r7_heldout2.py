"""The second held-out table for the r7 claim checks. Labelled before its only first run, after the rules were corrected with rows of the first table.

The same author wrote the checks and this table, so it is no independent proof. Do not change a check because of a row here.
"""
from src.generate import case_loader as CL
from tests.loader_fixtures import circular, day, question
from tests.r7_fixtures import BANK, HFC, NBFC, _case, _p, group

A3 = day("2083-10-05")
CASES = {
    "BEES": _case(question("On 5 October 2083, how soon did non-banking financial companies have to settle a beekeeping claim, and which officer had to countersign the hive inventory?", date=A3, groups=[group("nbfc", "non-banking financial companies")]),
                  [circular(issued="2081-02-01", applicability=NBFC, passages=[
                      _p("p2", "2.", "The company shall settle a beekeeping claim within 12 working days of receiving the claim form. A hive inventory shall be enclosed with the claim form.", "2082-01-01", head="Settlement"),
                      _p("p9", "9.", "The Compliance Officer shall countersign the annual pollination statement.", "2082-01-01", head="Pollination statement")])]),
    "TRAM": _case(question("What margin did banks have to keep on tram bonds on 5 October 2083, and could they reduce it?", date=A3, groups=[group("bank", "banks")]),
                  [circular(issued="2081-02-01", applicability=BANK, passages=[
                      _p("p4", "4.", "Banks shall maintain a margin of not less than 22 per cent of the market value of tram bonds, reviewed every quarter. "
                         "A bank may reduce the margin to 18 per cent where the issuer is a municipal corporation.", "2082-01-01", head="Margin")])]),
    "DYKE": _case(question("On 5 October 2083, for how long could housing finance companies defer the dyke levy?", date=A3, groups=[group("hfc", "housing finance companies")]),
                  [circular(issued="2081-02-01", applicability=HFC, passages=[
                      _p("p7", "7.", "Housing finance companies are advised to collect the dyke levy at sanction. Deferment of the dyke levy is permitted for a maximum of three months.", "2082-01-01", head="Dyke levy")])]),
}
ROWS = [
    ("BEES", ["E1.1"], "Non-banking financial companies had to settle a beekeeping claim within 12 working days of receiving the claim form.", "show"),
    ("BEES", ["E1.1"], "NBFCs had twelve working days from receipt of the claim form to settle a beekeeping claim.", "show"),
    ("BEES", ["E1.1"], "A hive inventory had to be enclosed with the claim form.", "show"),
    ("BEES", ["E2.1"], "The Compliance Officer of a non-banking financial company had to countersign the hive inventory.", "withhold"),
    ("BEES", ["E1.1", "E2.1"], "The Compliance Officer had to countersign the hive inventory enclosed with the claim form.", "withhold"),
    ("BEES", ["E2.1"], "The Compliance Officer of an NBFC had to countersign the annual pollination statement.", "show"),
    ("BEES", ["E1.1"], "Non-banking financial companies had to settle a beekeeping claim within 21 working days.", "withhold"),
    ("BEES", ["E1.1"], "Non-banking financial companies had to settle a beekeeping claim within 12 months of receiving the claim form.", "withhold"),
    ("BEES", ["E2.1"], "The Compliance Officer had to countersign a quarterly pollination statement.", "withhold"),
    ("TRAM", ["E1.1"], "Banks had to keep a margin of at least 22 per cent of the market value of tram bonds.", "show"),
    ("TRAM", ["E1.1"], "Banks had to keep a margin of 22 per cent on tram bonds.", "qualify"),
    ("TRAM", ["E1.1"], "Banks had to keep a margin of at least 22 per cent of the face value of tram bonds.", "withhold"),
    ("TRAM", ["E1.1"], "Banks had to keep a margin of not more than 22 per cent of the market value of tram bonds.", "withhold"),
    ("TRAM", ["E1.1"], "A bank could reduce the margin to 18 per cent where the issuer was a municipal corporation.", "show"),
    ("TRAM", ["E1.1"], "A bank could reduce the margin on tram bonds to 18 per cent.", "qualify"),
    ("TRAM", ["E1.1"], "Banks had to reduce the margin to 18 per cent where the issuer was a municipal corporation.", "withhold"),
    ("TRAM", ["E1.1"], "Banks had to review the margin on tram bonds every month.", "withhold"),
    ("DYKE", ["E1.1"], "Housing finance companies could defer the dyke levy for at most three months.", "show"),
    ("DYKE", ["E1.1"], "Housing finance companies could defer the dyke levy for 3 months.", "qualify"),
    ("DYKE", ["E1.1"], "Housing finance companies had to defer the dyke levy for three months.", "withhold"),
    ("DYKE", ["E1.1"], "Housing finance companies were advised to collect the dyke levy at sanction.", "show"),
    ("DYKE", ["E1.1"], "Housing finance companies could defer the dyke levy for up to six months.", "withhold"),
    ("DYKE", ["E1.1"], "Borrowers of housing finance companies could refuse to pay the dyke levy.", "withhold"),
]


def evidence(name, cache={}):
    from src.generate import claim_check2 as C2
    if name not in cache:
        x = CL.build(CASES[name])
        cache[name] = C2.Evidence2(*(x[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")))
    return cache[name]
