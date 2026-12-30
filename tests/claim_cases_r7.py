"""Statements for the r7 claim checks, labelled before the checks were written. Development table: the checks may be corrected with it.

NOT independent acceptance cases. Row: (case of `r7_fixtures`, cites, text, want, the check that must decide it or None).
want: "show", "qualify" (kept only with its condition), "withhold".
"""
ROWS = [
    # --- a real citation about another filing
    ("TWO", ["E1.1"], "Housing finance companies had to lodge the vendor attestation within 45 days of the end of the half-year.", "show", None),
    ("TWO", ["E1.1"], "A signed inventory had to accompany the vendor attestation of a housing finance company.", "show", None),
    ("TWO", ["E2.1"], "Housing finance companies had to lodge the annual Locker Census through the Harbour Gateway.", "show", None),
    ("TWO", ["E2.1"], "Housing finance companies had to lodge the signed inventory through the Harbour Gateway.", "withhold", "subject"),
    ("TWO", ["E2.1"], "The signed inventory must reach the Harbour Gateway, according to the rule for housing finance companies.", "withhold", "subject"),
    ("TWO", ["E2.1"], "Housing finance companies must send their vendor attestation via the Harbour Gateway.", "withhold", "subject"),
    ("TWO", ["E1.1"], "Housing finance companies had to lodge the Locker Census within 45 days of the end of the half-year.", "withhold", "subject"),
    # --- the basis of a figure
    ("BUF", ["E1.1"], "Non-banking financial companies had to hold a liquid buffer of at least 6.5 per cent of outstanding seed loans at the close of each month, except for seed loans guaranteed by a State.", "show", None),
    ("BUF", ["E1.1"], "NBFCs had to hold a buffer of not less than 6.5% of their seed loans at each month end, other than State-guaranteed ones.", "show", None),
    ("BUF", ["E1.1"], "Non-banking financial companies had to hold a liquid buffer of at least 6.5 per cent of their deposits, except for guaranteed ones.", "withhold", "basis"),
    ("BUF", ["E1.1"], "Non-banking financial companies had to hold a liquid buffer of at least 6.5 per cent of owned funds.", "withhold", "basis"),
    # --- how often
    ("BUF", ["E1.1"], "Non-banking financial companies had to hold at least 6.5 per cent of outstanding seed loans at the close of each quarter, except for guaranteed loans.", "withhold", "frequency"),
    ("BUF", ["E1.1"], "The buffer of NBFCs is measured annually.", "withhold", "frequency"),
    # --- a lost minimum, a lost exception
    ("BUF", ["E1.1"], "Non-banking financial companies had to hold a liquid buffer of 6.5 per cent of outstanding seed loans, except for guaranteed loans.", "qualify", "direction_lost"),
    ("BUF", ["E1.1"], "Non-banking financial companies had to hold a liquid buffer of at least 6.5 per cent of all outstanding seed loans at the close of each month.", "qualify", "condition_lost"),
    ("RAFT", ["E1.1"], "Banks that finance river ferries must have each ferry inspected for rust at least once every 14 months.", "show", None),
    ("RAFT", ["E1.1"], "Banks that finance river ferries must have each ferry inspected for rust every 14 months.", "qualify", "direction_lost"),
    ("RAFT", ["E1.1"], "Each ferry must be inspected for rust at least once every 14 months.", "show", None),
    ("RAFT", ["E1.1"], "Banks must have each ferry inspected for rust at least once every 14 months.", "qualify", "institution"),
    ("ALLB", ["E1.1"], "Each ferry must be inspected for rust at least once every 14 months.", "qualify", "institution"),
    # --- numbers in words
    ("BUF", ["E1.1"], "Non-banking financial companies had to report a shortfall by the end of the ninth business day after the close of the month.", "show", None),
    ("BUF", ["E1.1"], "Non-banking financial companies had to report a shortfall by the end of the 9th business day after the close of the month.", "show", None),
    ("BUF", ["E1.1"], "Non-banking financial companies had to report a shortfall by the end of the twelfth business day after the close of the month.", "withhold", "number"),
    ("PAD", ["E1.1"], "Non-banking financial companies had to test their ledger copies at least once every seven calendar months.", "show", None),
    ("PAD", ["E1.1"], "Non-banking financial companies had to test their ledger copies at least once every 7 months.", "show", None),
    ("PAD", ["E1.1"], "Non-banking financial companies had to test their ledger copies at least once every three calendar months.", "withhold", "number"),
    # --- duty and permission
    ("MAY", ["E1.1"], "A bank could postpone the second mooring instalment by up to 20 days if the borrower had given written notice.", "show", None),
    ("MAY", ["E1.1"], "A bank must postpone the second mooring instalment by up to 20 days if the borrower has given written notice.", "withhold", "modal"),
    ("MAY", ["E1.1"], "A bank may postpone the second mooring instalment by up to 20 days.", "qualify", "condition_lost"),
    ("PAD", ["E1.1"], "A harbour advance of an NBFC could not run for more than 130 days.", "show", None),
    ("PAD", ["E1.1"], "NBFCs may extend a harbour advance beyond 130 days with approval.", "withhold", "modal"),
    # --- a defect: the disputed words are not a rule; the other sentence of the clause is
    ("DEF", ["E1.1"], "Orchard loans of banks could not exceed 12 (twenty) per cent of the bank's owned funds.", "withhold", "disputed"),
    ("DEF", ["E1.1"], "Orchard loans of banks could not exceed 12 per cent of the bank's owned funds.", "withhold", "disputed"),
    ("DEF", ["E1.1"], "Banks had to list their orchard loans in the plantation register.", "qualify", "defect"),
    # --- group, period, dates: r6 checks that must go on working
    ("OTHER", ["E1.1"], "Non-banking financial companies had to hold a liquid buffer of at least 8.5 per cent of deposits.", "withhold", "institution"),
    ("OTHER", ["E1.1"], "Housing finance companies had to hold a liquid buffer of at least 8.5 per cent of deposits.", "show", None),
    ("GRID", ["E1.1"], "In September 2061 banks had to close their tide log every 6 days.", "withhold", "period"),
    ("GRID", ["E2.1"], "In September 2061 housing finance companies had to close their tide log every 11 days.", "show", None),
    ("ASSUMED", ["E1.1"], "The ceiling of 12 per cent of owned funds for banks took effect on 2 November 2059.", "withhold", "date"),
    ("PAIR", ["E1.1"], "Orchard loans of banks could not exceed 12 per cent of owned funds.", "qualify", "edition"),
    ("OLD", ["E1.1"], "On 20 May 2061 banks must have each ferry inspected for rust at least once every 14 months.", "withhold", "role"),
    ("REL", ["R1"], "TST/KL/2 replaced TST/KL/1 on 1 March 2052.", "show", None),
    ("REL", ["R1"], "TST/KL/1 replaced TST/KL/2.", "withhold", "replacement"),
    ("REL", ["R3"], "TST/KL/5 replaced TST/KL/4.", "withhold", "replacement"),
    # --- found by the replay of the saved r6 responses: the month May is no permission
    ("PAD", ["E1.1"], "In May 2061 the test of the ledger copies of non-banking financial companies was due at least once every seven calendar months.", "show", None),
    ("PAD", ["E1.1"], "Non-banking financial companies may test their ledger copies once every seven calendar months.", "withhold", "modal"),
    # --- found with right and wrong answers to the regression cases: a clause that sets a group apart; "the same bank"
    ("LAMP", ["E1.1"], "Housing finance companies had to renew the lantern permit every 4 weeks.", "withhold", "institution"),
    ("LAMP", ["E1.1"], "Non-banking financial companies other than housing finance companies had to renew the lantern permit every 4 weeks.", "show", None),
    ("LAMP", ["E2.1"], "Housing finance companies had to renew the lantern permit every 9 weeks.", "show", None),
    ("RAFT", ["E1.1"], "Each ferry on the books of the same bank must be inspected for rust at least once every 14 months.", "show", None),
    # --- moved here from the first held-out table after its only run, because the checks were corrected with them
    ("KITE", ["E1.1", "E2.1"], "Banks had to deliver the pilot roster in electronic form.", "qualify", "joined"),
    ("KITE", ["E1.1", "E2.1"], "Banks had to deliver the glider return to the Regional Office not later than the fifteenth day of the following month.", "show", None),
    ("SALT", ["E1.1"], "The exposure of an HFC to salt warehouses could not exceed 9 per cent of its Tier 1 capital.", "show", None),
    ("SALT", ["E1.1"], "Housing finance companies could lend at most 9% of Tier 1 capital against salt warehouses.", "show", None),
    ("SALT", ["E1.1"], "The Board of a housing finance company must approve an additional 2 per cent of Tier 1 capital if the warehouse is insured.", "withhold", "modal"),
    ("SALT", ["E1.1"], "A housing finance company needed exposure of at least 9 per cent of Tier 1 capital to salt warehouses.", "withhold", "bound"),
    ("WOOL", ["E1.1"], "Non-banking financial companies accepting public deposits had to value pledged wool at least once in every fortnight.", "show", None),
    # --- moved here from the second held-out table after its only run
    ("BEES", ["E1.1"], "Non-banking financial companies had to settle a beekeeping claim within 12 months of receiving the claim form.", "withhold", "number"),
    ("BEES", ["E1.1"], "Non-banking financial companies had to settle a beekeeping claim within 12 days of receiving the claim form.", "show", None),
]
