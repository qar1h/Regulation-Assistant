"""Right answers to the ten regression cases, written by hand from the circulars for the r7 contract. No model wrote them.

They test the construction: does a right answer survive, and does it get the accepted status? (case: claims, not_answered)
"""
RIGHT = {
    "N01": ([("Banks that operate shared cash-counting centres have to reconcile the dispatch and receipt logs for each cash cassette by the end of the third business day following receipt.", "E1.1"),
             ("For a cassette dispatched from a staffed service point of the same bank, the centre may instead reconcile the logs by the end of the sixth business day following receipt if the electronic seal is intact on receipt and the dispatch and receipt entries match.", "E1.1")], []),
    "N02": ([("Core investment companies had to retain a key destruction certificate for at least 27 months from the date of the entry closing that batch in the key destruction register.", "E1.1")], []),
    "N03": ([("Housing finance companies had to maintain a home-repair funding buffer of at least 7.25% of aggregate undrawn contractual commitments on open home-repair credit lines, measured at the close of the preceding calendar month.", "E1.1"),
             ("The undrawn share of a co-lender is deducted only to the extent that the co-lender is contractually obliged to fund that share directly.", "E1.1")], []),
    "N04": ([("In May 2066 banks had to send the first follow-up to the registry by the end of the fourth business day following receipt of the rejection.", "E1.1"),
             ("In July 2066 housing finance companies had to send the first follow-up to the registry by the end of the second business day following receipt of the rejection.", "E2.1")], []),
    "N05": ([("Non-banking financial companies that administer dormant escrow balances must file their quarterly dormant escrow balance statement by the end of the twelfth business day following the close of the reporting quarter.", "E1.1"),
             ("An adjustment schedule must accompany the quarterly statement.", "E1.1")], ["The channel for the adjustment schedule"]),
    "N06": ([], []),
    "N07": ([], ["The exact deadline for the notice"]),
    "N08": ([("On 6 November 2077 non-banking financial companies other than housing finance companies had to run a recovery test of the borrower-ledger backup at least once every five calendar months.", "E1.1"),
             ("On 6 November 2077 housing finance companies had to run a recovery test of the borrower-ledger backup at least once every nine calendar months.", "E2.1")], []),
    "B01": ([("The minimum net owned fund for housing finance companies is ₹20 crore; an HFC that held a Certificate of Registration with less could continue if it reached ₹15 crore by March 31, 2022 and ₹20 crore by March 31, 2023.", "E1.1")], ["The minimum for NBFCs in general"]),
    "B09": ([], ["Which circular replaced it"]),
}
STATUS = {"N01": "answered", "N02": "partly_answered", "N03": "answered", "N04": "partly_answered", "N05": "partly_answered", "N06": "partly_answered", "N07": "not_answered", "N08": "answered",
          "B01": "partly_answered", "B09": "not_answered"}
