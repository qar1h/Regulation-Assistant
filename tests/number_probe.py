"""Written numbers on subjects used nowhere else, labelled before their first run and after `claim_check4.py` was finished. The
first run is in data/benchmark/s8b/r7.3/number-probe-first-run.txt. After it one thing was corrected: "half a dozen" was read as "dozen".
"Fifty thousand rupees" stays: a written number before "rupees" was never compared. By the author of the code: no independent test.

    python -m tests.number_probe

(the source's words, the claim's words, is the claim right?) A wrong claim that is `consistent` is the serious error. A right claim that is
a `violation` is an unnecessary rejection. `unresolved` is never wrong, only less useful.
"""
import sys

from src.generate import claim_check3 as C3
from src.generate import claim_check4 as C4
from tests.test_answer_build4 import ask, order

RULE, CLAIM, Q = "The bank shall {} its copper register.", "Banks had to {} their copper register.", "On 20 May 2061, what did banks have to do with their copper register?"
ROWS = [
    ("close within thirty-six hours", "close within 36 hours", True), ("close within thirty-six hours", "close within six hours", False), ("close within six hours", "close within thirty-six hours", False), ("close within thirty six hours", "close within thirty hours", False),
    ("review, by the nineteenth day of the month,", "review, by the ninth day of the month,", False), ("review, by the twenty-ninth day of the month,", "review, by the 29th day of the month,", True), ("review, by the twenty-ninth day of the month,", "review, by the ninth day of the month,", False),
    ("cover sixty-six per cent of", "cover 66 per cent of", True), ("cover sixty-six per cent of", "cover six per cent of", False), ("cover 60 per cent of", "cover sixty-six per cent of", False), ("cover seventy to eighty-five per cent of", "cover at least seventy per cent of", True),
    ("keep for three hundred and sixty-five days", "keep for 365 days", True), ("keep for three hundred and sixty-five days", "keep for sixty-five days", False), ("keep for three hundred and sixty-five days", "keep for three hundred days", False), ("keep for one thousand eight hundred days", "keep for eight hundred days", False),
    ("insure for twelve lakh fifty thousand rupees", "insure for fifty thousand rupees", False), ("insure for eighty-eight crore", "insure for ₹88 crore", True), ("insure for eighty-eight crore", "insure for ₹8 crore", False),
    ("audit three-fourths of", "audit one-fourth of", False), ("audit three-fourths of", "audit three-fourths of", True), ("copy within one and a half months", "copy within one month", False), ("copy within one month", "copy within one and a half months", False), ("copy within 3¾ months", "copy within 3 months", False),
    ("send within half a dozen days", "send within a dozen days", False), ("send within half a dozen days", "send within half a dozen days", True), ("send within forty-second-long calls for 7 days", "send within 7 days", True), ("list, in the hundred and tenth week,", "list, in the tenth week,", False),
]


def main():
    n = {"r7.2": [0, 0], "r7.3": [0, 0]}
    for a, b, right in ROWS:
        got = {}
        for v, m in (("r7.2", C3), ("r7.3", C4)):
            got[v] = m.C2.check_item(ask(Q, [order(RULE.format(a))]), "claims", CLAIM.format(b), ["E1.1"])["outcome"]
            n[v][0] += not right and got[v] == "consistent"
            n[v][1] += right and got[v] == "violation"
        print("  right" if right else "  wrong", f"{got['r7.2']:<11}->", f"{got['r7.3']:<11}|", a, "|", b)
    print(len(ROWS), "rows. (wrong claims accepted, right claims rejected):", {k: tuple(v) for k, v in n.items()})


if __name__ == "__main__":
    sys.exit(main())
