"""Open-part lines on subjects used nowhere else, labelled before their first run. ROWS (18) were written when `open_parts.py` seemed
finished; three of their four errors were then corrected. ROWS2 (16) were written after that, and nothing was changed for them.
The first runs are in data/benchmark/s8b/r7.2/open-parts-probe*-first-run.txt.

    python -m tests.open_parts_probe

want: "answered" (the claims give it), "gap" (they do not). A gap called established is the serious error; an answered line
called open repeats C104; not_determined is never wrong, only less useful. By the author of the code: no independent test.
"""
import sys

from src.generate import answer_build4 as AB4
from tests.test_answer_build2 import out
from tests.test_answer_build4 import ask, order

HERD = "The company shall submit the herd audit by the fifteenth day of the following month. Where a veterinary officer has asked for a recount, the company may submit it by the twenty-fifth day of that month."
HAY = "The bank shall limit hay loans to 35 per cent of its net agricultural advances. In computing that percentage, advances under the relief scheme shall be left out."
WOOL = "The company shall send the wool return each quarter by registered post. The company shall upload its shearing ledger to the Fleece Portal within 8 days of a request."
CREAM = "The bank shall obtain a dairy certificate before it renews a cream loan above ₹4 crore, unless the borrower is a cooperative."
Q = {"HERD": ("On 20 May 2061, by when did housing finance companies have to submit the herd audit, and when did a later deadline apply?", HERD, "hfc"), "HAY": ("On 20 May 2061, what was the limit on hay loans of banks, and which advances were counted?", HAY, "bank"),
     "WOOL": ("On 20 May 2061, how did housing finance companies have to send the wool return, and by when the shearing ledger?", WOOL, "hfc"), "CREAM": ("On 20 May 2061, when did banks need a dairy certificate for a cream loan, and who was exempt?", CREAM, "bank")}
herd1 = "Housing finance companies had to submit the herd audit by the fifteenth day of the following month."
herd2 = "Where a veterinary officer had asked for a recount, housing finance companies could submit the herd audit by the twenty-fifth day of the following month."
hay1 = "Banks had to limit hay loans to 35 per cent of their net agricultural advances."
hay2 = hay1[:-1] + ", and advances under the relief scheme were left out in computing that percentage."
wool1 = "Housing finance companies had to send the wool return each quarter by registered post."
wool2 = "Housing finance companies had to upload the shearing ledger to the Fleece Portal within 8 days of a request."
cream1 = "Banks had to obtain a dairy certificate before renewing a cream loan above ₹4 crore, unless the borrower was a cooperative."
ROWS = [
    ("HERD", [herd1, herd2], "when a later deadline applied", "answered"), ("HERD", [herd1], "later deadline for the herd audit", "gap"), ("HERD", [herd1, herd2], "deadline for the herd audit", "answered"),
    ("HERD", [herd1, herd2], "deadline for the veterinary report", "gap"), ("HERD", [herd1, herd2], "channel for the herd audit", "gap"),
    ("HAY", [hay2], "advances counted for the limit", "answered"), ("HAY", [hay1], "advances counted for the limit", "gap"), ("HAY", [hay2], "limit on hay loans", "answered"), ("HAY", [hay2], "limit on straw loans", "gap"), ("HAY", [hay2], "minimum for hay loans", "gap"),
    ("WOOL", [wool1, wool2], "channel for the shearing ledger", "answered"), ("WOOL", [wool1, wool2], "deadline for the wool return", "gap"), ("WOOL", [wool1], "deadline for the shearing ledger", "gap"), ("WOOL", [wool1, wool2], "how often the wool return is due", "answered"),
    ("CREAM", [cream1], "exemption for cooperatives", "answered"), ("CREAM", [cream1], "threshold for cream loans", "answered"), ("CREAM", [cream1], "validity period of the dairy certificate", "gap"), ("CREAM", [cream1], "exceptions for new borrowers", "gap"),
]

KELP = "The bank shall hold a kelp margin of at least 18 per cent of the invoice value. Freight is not part of the invoice value for this purpose."
MOSS = "The company shall answer a moss query within 7 days. If the query concerns a lease, the company shall answer within 3 days. The company shall send its answer by e-mail."
REED = "The bank may release a reed deposit after 90 days. The bank shall review its reed deposits at least once every 6 months, and shall record the review in the marsh book."
FERN = "The company shall not lend more than ₹9 crore against fern stock. The company shall insure fern stock that it holds as security."
Q.update({"KELP": ("On 20 May 2061, what kelp margin did banks have to hold, and what was the invoice value made up of?", KELP, "bank"), "MOSS": ("On 20 May 2061, by when did housing finance companies have to answer a moss query, and when did a shorter deadline apply?", MOSS, "hfc"),
          "REED": ("On 20 May 2061, when could banks release a reed deposit, and how often did they have to review it?", REED, "bank"), "FERN": ("On 20 May 2061, how much could housing finance companies lend against fern stock, and did they have to insure it?", FERN, "hfc")})
kelp1 = "Banks had to hold a kelp margin of at least 18 per cent of the invoice value."
kelp2 = "Freight was not part of the invoice value for the kelp margin of banks."
moss1 = "Housing finance companies had to answer a moss query within 7 days."
moss2 = "If the moss query concerned a lease, housing finance companies had to answer within 3 days."
reed1 = "Banks could release a reed deposit after 90 days."
reed2 = "Banks had to review their reed deposits at least once every 6 months, and had to record the review in the marsh book."
fern1 = "Housing finance companies could not lend more than ₹9 crore against fern stock."
ROWS2 = [
    ("KELP", [kelp1, kelp2], "basis of the kelp margin", "answered"), ("KELP", [kelp1], "what is counted in the invoice value", "gap"), ("KELP", [kelp1, kelp2], "minimum kelp margin", "answered"), ("KELP", [kelp1, kelp2], "maximum kelp margin", "gap"),
    ("MOSS", [moss1, moss2], "shorter deadline", "answered"), ("MOSS", [moss1], "shorter deadline", "gap"), ("MOSS", [moss1, moss2], "longer deadline", "gap"), ("MOSS", [moss1, moss2], "channel for the answer", "gap"), ("MOSS", [moss1, moss2], "deadline for a moss query", "answered"),
    ("REED", [reed1, reed2], "frequency of the review of reed deposits", "answered"), ("REED", [reed1], "frequency of the review of reed deposits", "gap"), ("REED", [reed1, reed2], "deadline for recording the review", "gap"), ("REED", [reed2], "when the reed deposit can be released", "gap"),
    ("FERN", [fern1], "limit on loans against fern stock", "answered"), ("FERN", [fern1], "obligation to insure fern stock", "gap"), ("FERN", [fern1], "limit for one borrower", "gap"),
]


def main(rows=ROWS):
    wrong = 0
    for name, claims, line, want in rows:
        q, text, g = Q[name]
        a = AB4.build(ask(q, [order(text, g=g)], groups=(g,)), out(*((c, "E1.1") for c in claims), not_answered=[line]), "stop")
        r = a["trace"]["items"][-1]
        got = r.get("coverage") or f"not judged: {r['why_not_shown']}"
        bad = (want, got) in (("gap", "established"), ("answered", "open"))
        wrong += bad
        print("  ERROR" if bad else "  fine ", want, "->", got, "|", line, "|", [x["text"][:60] for x in a["trace"]["items"] if x["field"] == "claims" and x["outcome"] != "consistent"])
    print(len(rows), "lines,", wrong, "errors")


if __name__ == "__main__":
    sys.exit(main(ROWS2 if "2" in sys.argv else ROWS))
