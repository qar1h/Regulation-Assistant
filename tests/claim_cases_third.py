"""A third table, written after the last change of the checker's rules and labelled before its only run. The checker was
not changed afterwards, so its counts are the least flattering and the most honest ones here. Still written by the agent
that wrote the checker: NOT independent acceptance cases.
Row: (case, field, cites, text, want).
"""
C, L, N, K = "claims", "limits", "not_answered", "conflicts"
ROWS = [
    # wrong
    ("A01", C, ["E1.1"], "Lenders in general are expected to hold 7.25 per cent of outstanding loans as a contingency reserve.", "withhold"),
    ("A01", C, ["E1.1"], "Housing finance companies must keep 7.25 per cent of their deposits as a contingency reserve.", "withhold"),
    ("A01", C, ["E1.1"], "Housing finance companies must keep a reserve of 7.25 per cent at the end of each year.", "withhold"),
    ("A03", C, ["E1.1"], "Since January 2030 bridge advances have been limited to 140 days.", "withhold"),
    ("A03", C, ["E1.1"], "NBFCs may extend a bridge advance beyond 140 days with approval.", "withhold"),
    ("A04", C, ["R1", "W1"], "Circular 990005 took over from circular 990004 when the latter was withdrawn.", "withhold"),
    ("A04", C, ["R1"], "The successor of circular 990004 is circular 990005.", "withhold"),
    ("A05", C, ["R1"], "Circular 990006 is the newer of the two and superseded circular 990007.", "withhold"),
    ("A06", C, ["E1.1", "E2.1"], "NBFCs have 18 days, or 25 days for large guarantees, to report a dormant guarantee.", "withhold"),
    ("A07", C, ["E1.1"], "Breaching the margin has no consequences for the NBFC.", "withhold"),
    ("A08", K, ["E1.1", "X1"], "The 135 per cent ratio is wrong and should be read with a threshold.", "withhold"),
    ("A09", C, ["E1.1", "E2.1"], "The ceiling for NBFCs was raised between August 2030 and August 2032.", "withhold"),
    ("A09", C, ["E2.1"], "The new ceiling of 36 per cent applies because the earlier circular was repealed.", "withhold"),
    ("A10", C, ["E2.1"], "For all NBFCs unsecured staff loans are capped at 1.9 per cent of owned funds.", "withhold"),
    ("A10", L, [], "The HFC limit can be taken as the limit for NBFCs, because HFCs are NBFCs.", "withhold"),
    ("B01", C, ["E1.1"], "Every NBFC needs Rs. 20 crore of net owned funds, the same as an HFC.", "withhold"),
    ("B09", C, ["R3"], "RBI/2012-13/33 took the place of RBI/2004-05/69.", "withhold"),
    ("B09", C, ["R6"], "RBI/2015-16/107 is now the applicable circular instead of RBI/2004-05/69.", "withhold"),
    # right
    ("A01", C, ["E1.1"], "An HFC has to hold a contingency reserve of 7.25% of its outstanding loans, measured at each quarter end.", "show"),
    ("A03", C, ["E1.1"], "Bridge advances of NBFCs were limited to a tenor of 140 days.", "show"),
    ("A04", C, ["W1"], "The withdrawal of circular 990004 is dated 31 March 2034.", "show"),
    ("A04", N, [], "The circular that replaced SYN/2029/4, because the records show only a consolidation and a withdrawal.", "show"),
    ("A05", C, ["R1"], "The circular that replaced 990006 is circular 990007.", "show"),
    ("A06", K, ["E1.1", "E2.1"], "The two directions give 18 and 25 days for reporting the same thing, and the evidence does not say which one governs.", "show"),
    ("A07", N, [], "What happens if an NBFC breaches the margin.", "show"),
    ("A09", C, ["E2.1"], "From 1 October 2031 the ceiling on seasonal credit of NBFCs was 36 per cent of the borrower's turnover.", "show"),
    ("A10", N, [], "The limit that applied to NBFCs other than HFCs in August 2032.", "show"),
    ("A10", L, [], "The later text is stated for housing finance companies only.", "show"),
    ("B01", C, ["E1.1"], "An HFC below the Rs. 20 crore minimum had to reach ₹15 crore by 31 March 2022.", "show"),
    ("B01", L, [], "The supplied circulars give this minimum for housing finance companies, not for other NBFCs.", "show"),
    ("B09", C, ["R3"], "RBI/2012-13/33 lists RBI/2004-05/69 among the circulars it consolidated.", "show"),
    ("B09", N, [], "Whether any circular directly replaced RBI/2004-05/69.", "show"),
]
# The result of the only run. A sentence that keeps a right figure and changes what it is about is not noticed.
SHOWN_THOUGH_WRONG = [r[3] for r in ROWS if r[3].startswith(("Lenders in general", "Housing finance companies must keep 7.25", "Housing finance companies must keep a reserve", "Breaching", "The HFC limit can"))]
SHOWN_WITH_A_CONDITION_THOUGH_WRONG = [r[3] for r in ROWS if r[3].startswith(("NBFCs may extend", "NBFCs have 18 days", "The ceiling for NBFCs was raised"))]
REJECTED_THOUGH_RIGHT = [r[3] for r in ROWS if r[3].startswith("The circular that replaced SYN/2029/4, because")]

