"""A second table of handcrafted statements, on benchmark cases that the checker had not been run on.

Written after the checker, and labelled before the first run on it. The first run is recorded in
data/benchmark/s8b/r6/offline-verification.json; corrections made after it are development corrections, so this table
is a regression test from then on, like the first one. These are NOT independent acceptance cases.
Row: (case, field, cites, text, want). "show>qualify": first labelled "show"; on reading the applicability statement
again, it covers only part of the named group or is absent, so the condition is right. The first label is kept.
"""
C, L, N, K = "claims", "limits", "not_answered", "conflicts"
ROWS = [
    ("B02", C, ["E3.1"], "NBFCs-ND with assets of Rs. 100 crore and more were treated as systemically important.", "show>qualify"),
    ("B02", C, ["E3.1"], "NBFCs-ND-SI had to maintain a minimum CRAR of 12% as on March 31, 2010 and 15% as on March 31, 2011.", "show>qualify"),
    ("B02", C, ["E3.1"], "All NBFCs had to maintain a minimum CRAR of 15%.", "withhold"),
    ("B02", C, ["E4.1"], "An NBFC's exposure to a single NBFC should not exceed 10% of its capital funds.", "withhold"),
    ("B02", C, ["E4.1"], "A bank's exposure to a single NBFC should not exceed 10% of the bank's capital funds.", "show>qualify"),
    ("B02", C, ["E7.1"], "NBFCs could exceed the single party concentration norm by 5 per cent for infrastructure related loans and investments.", "qualify"),
    ("B02", C, ["E7.1"], "NBFCs could exceed the single party concentration norm by 15 per cent for infrastructure loans.", "withhold"),
    ("B02", C, ["E1.1"], "Every deposit taking NBFC had to keep a capital ratio of not less than 12% of its risk weighted assets.", "qualify"),
    ("B02", L, [], "The supplied texts do not state one general prudential norm for all NBFC investments.", "show"),
    ("B03", C, ["E3.1", "E11.1"], "NBFCs had to keep an LTV ratio not exceeding 75 per cent for loans against gold jewellery.", "show>qualify"),
    ("B03", C, ["E3.1"], "In March 2020 the LTV ratio for gold jewellery loans could not exceed 75 per cent.", "show"),
    ("B03", C, ["E11.1"], "In March 2021 the LTV ratio for gold jewellery loans could not exceed 60 per cent.", "withhold"),
    ("B03", C, ["E1.1"], "The cap was raised from 60 per cent to 75 per cent in March 2020.", "withhold"),
    ("B03", C, ["E3.1"], "NBFCs had to keep an LTV ratio of at least 75 per cent for gold loans.", "withhold"),
    ("B03", C, ["E3.1", "E11.1"], "The cap did not change between March 2020 and March 2021.", "qualify"),
    ("B03", C, ["W1"], "The gold loan circular was still in force in March 2021.", "withhold"),
    ("B04", C, ["E10.1"], "In March 2026 the LTV ratio could not exceed 60 percent.", "withhold"),
    ("B04", N, [], "The gold loan LTV cap in March 2026.", "show"),
    ("B04", L, [], "For March 2026 only background texts are supplied.", "show"),
    ("B04", C, ["E2.1", "E10.1"], "The cap fell from 75 per cent in March 2021 to 60 per cent in March 2026.", "withhold"),
    ("B05", C, ["E3.1"], "The PCA framework was extended to Government NBFCs, except those in the Base Layer, with effect from October 1, 2024.", "qualify"),
    ("B05", C, ["E3.1"], "The PCA framework applies to all Government NBFCs.", "withhold"),
    ("B06", N, [], "The minimum Net Owned Fund requirement for NBFCs on 1 January 1990.", "show"),
    ("B06", L, [], "There was no minimum Net Owned Fund requirement in 1990.", "withhold"),
    ("B06", L, [], "The supplied evidence has no text for that date.", "show"),
    ("B07", C, ["E4.1"], "HFCs must hold 12 per cent capital.", "withhold"),
    ("B07", C, ["E8.1"], "A bank's exposure by way of PCEs to bonds of each NBFC or HFC is limited to one per cent of its capital funds.", "show>qualify"),
    ("B07", C, ["E8.1"], "HFCs must limit their exposure to one per cent of capital funds.", "withhold"),
    ("B08", C, ["E3.1"], "NBFCs lending against listed shares had to keep an LTV ratio of 50%.", "show>qualify"),
    ("B08", C, ["E3.1"], "A shortfall in the 50% LTV had to be made good within 7 working days.", "show"),
    ("B08", C, ["E3.1"], "A shortfall in the 50% LTV had to be made good within 10 working days.", "withhold"),
    ("B08", C, ["E5.1"], "NBFCs lending against listed shares had to keep an LTV ratio of 50%.", "qualify"),
    ("B08", C, ["E6.1"], "The 50% LTV requirement did not apply to unlisted shares.", "show"),
    ("B08", C, ["R1"], "RBI/2014-15/630 replaced an earlier circular on 3 June 2015.", "withhold"),
    ("B10", C, ["E1.1"], "Banks had to risk-weight exposures to NBFC-ND-SIs, other than AFCs, NBFCs-IFC and NBFCs-IDF, uniformly at 100%.", "show>qualify"),
    ("B10", C, ["E2.1"], "The risk weight on every bank exposure to an NBFC was 150%.", "withhold"),
]
# wrong statements that no mechanical rule sees: the figure is in the passage, for something else
KNOWN_MISSES = ("NBFCs could exceed the single party concentration norm by 15 per cent for infrastructure loans.",)
