"""S8-B r7.3: compound written numbers (`src/generate/claim_check4.py`, `answer_build5.py`), C106. No model is loaded.

    python -m tests.test_claim_check4
"""
import sys

from src.generate import answer_build4 as AB4
from src.generate import answer_build5 as AB5
from src.generate import claim_check as CC1
from src.generate import claim_check3 as C3
from src.generate import claim_check4 as C4
from tests.test_answer_build2 import out
from tests.test_answer_build4 import ask, order

O, D = "ordinal", "day"


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:400]))
        if not ok:
            failures.append(name)
    q = lambda t: C4.quantities(t)
    odd = lambda t: C4.unread(t)

    print("whole expressions")
    for t, want in (("by the twenty-fifth day", {(25, O)}), ("by the twenty fifth day", {(25, O)}), ("by the fifth day", {(5, O)}), ("by the thirty-first day", {(31, O)}), ("by the Twenty-First Day", {(21, O)}), ("by the fortieth day", {(40, O)}),
                    ("by the hundredth day", {(100, O)}), ("by the one hundred and fifth day", {(105, O)}), ("by the hundred and twentieth day", {(120, O)}),
                    ("within twenty-five days", {(25, D)}), ("within twenty five days", {(25, D)}), ("within five days", {(5, D)}), ("within twenty - five days", {(25, D)}), ("within twenty‑five days", {(25, D)}), ("within twenty-five working days", {(25, D)}),
                    ("within twenty five clear working days", {(25, D)}), ("within two hundred days", {(200, D)}), ("within a hundred days", {(100, D)}), ("within one hundred and twenty days", {(120, D)}), ("within one hundred twenty-five days", {(125, D)}),
                    ("within two thousand five hundred days", {(2500, D)}), ("seventy-five per cent", {(75, "%")}), ("twenty-five lakh", {(2500000, "money")}), ("ninety-nine crore", {(990000000, "money")})):
        check(t, (q(t), odd(t)), (want, []))

    print("the same number in figures and in words")
    for a, b in (("by the 25th day", "by the twenty-fifth day"), ("within 25 days", "within twenty-five days"), ("within 120 days", "within one hundred and twenty days"), ("45 per cent", "forty-five per cent"), ("₹35 crore", "thirty-five crore"), ("22 working days", "twenty-two working days")):
        check(f"{a} = {b}", q(a) == q(b) and q(a) != set())

    print("neighbours that are no compound")
    for t, want in (("between five and ten days", {(10, D)}), ("the first five days", {(1, O), (5, D)}), ("the twenty-first twenty-four hours", {(21, O), (24, "hour")}), ("in five days, twenty days later", {(5, D), (20, D)}),
                    ("between one hundred and two hundred days", {(200, D)}), ("one two-year bond", set()), ("someone fifthly often", set())):
        check(t, (q(t), odd(t)), (want, []))

    print("a compound that is not regular gives no figure at all")
    for t in ("one-fifth of the loans", "two-thirds of the loans", "one fifth of the loans", "by the twenty fifteenth day", "within twenty eleven days", "within two dozen days", "within two and a half years", "within a few hundred days", "within 2 hundred days",
              "five–ten days", "one crore twenty-five lakh", "₹1 crore 25 lakh", "by the 1,025th day", "three million days"):
        check(t, (q(t), len(odd(t))), (set(), 1))
    check("the other figures beside it are still read", (q("within twenty eleven days and 40 months"), odd("within twenty eleven days and 40 months")), ({(40, "month")}, ["twenty eleven days"]))

    print("larger numbers, mixed numbers and ranges")
    ones, tens = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), "- - twenty thirty forty fifty sixty seventy eighty ninety".split()

    def words(n, a, h):
        if n < 100:
            return ones[n] if n < 20 else tens[n // 10] + (h + ones[n % 10] if n % 10 else "")
        if n < 1000:
            return ones[n // 100] + " hundred" + (a + words(n % 100, a, h) if n % 100 else "")
        return words(n // 1000, a, h) + " thousand" + ((a if n % 1000 < 100 else " ") + words(n % 1000, a, h) if n % 1000 else "")
    sample = [*range(1, 1300), *range(1300, 1000000, 1237)]
    texts = [(n, f"file it within {words(n, a, h)} days") for n in sample for a in (" and ", " ") for h in ("-", " ")]
    check(f"{len(texts)} regular numbers up to 999,999, each in four spellings", [t for n, t in texts if q(t) != {(n, D)} or odd(t)][:3], [])
    for t, want in (("one to three years", {(1, "year"), (3, "year")}), ("forty to fifty per cent", {(40, "%"), (50, "%")}), ("twenty to twenty-five days", {(20, D), (25, D)}), ("5 to twenty-five days", {(5, D), (25, D)}), ("one to three hundred days", {(300, D)}),
                    ("between one hundred and two thousand days", {(2000, D)}), ("between one hundred and one hundred and fifty days", {(150, D)}), ("one thousand and two hundred days", {(1200, D)}), ("between one thousand and two thousand days", {(2000, D)}),
                    ("one third party audit in 2 days", C3.quantities("one third party audit in 2 days")), ("see paragraph 3/4 and form 1/2", C3.quantities("see paragraph 3/4 and form 1/2"))):
        check(t, (q(t), odd(t)), (want, []))
    for t in ("one and one-half times", "one and one fourth per cent", "two and a quarter per cent", "2 and a half years", "one-and-a-half times", "one hundred and two thirds per cent", "2½ years", "½ per cent", "1/2 per cent", "1 1/2 per cent", "12 3/4 per cent", "half a dozen days", "half a hundred days"):
        check(f"{t}: one expression, not read", (q(t), odd(t)), (set(), [t]))
    check("a range with an end that is not read", (q("one to two dozen days"), odd("one to two dozen days")), (set(), ["two dozen days"]))

    print("dates, amounts and references, as in r7.2")
    for t in ("In 2057, the fee was ₹2,058, and from 4 July 2059, it is 2060 crore.", "circular 2057, which followed", "TST.KL/12/2057-58, which followed", "From 3 May 2057, banks file it.", "a loan of ₹20,57,000, repaid", "kept for 2000 days, then burnt", "7.25% of loans", "4. The bank shall file within 12 days."):
        check(t, (q(t), C4.dates(t), C4.numbers(t), odd(t)), (C3.quantities(t), C3.dates(t), C3.numbers(t), []))
    t = "In 2057, within twenty-five days of 3 May 2058, ₹2,058 is paid under TST/KL/2057-58/9."
    check("all of them in one sentence", (q(t), [d for d, _ in C4.dates(t)]), ({(25, D), (2058, None)}, [(2057, None, None), (2058, 5, 3)]))

    print("claims against their sources")
    # (rule, question, right claims, wrong claims), each on a subject of its own
    CASES = [
        ("The bank shall lodge the orchid ledger by the twenty-fifth day of the following month.", "On 20 May 2061, by when did banks have to lodge the orchid ledger?", "Banks had to lodge the orchid ledger by the {} day of the following month.", ("twenty-fifth", "twenty fifth", "25th"), ("fifth", "5th", "twentieth", "thirty-fifth", "20th")),
        ("The bank shall answer a ferry complaint within 5 days.", "On 20 May 2061, by when did banks have to answer a ferry complaint?", "Banks had to answer a ferry complaint within {} days.", ("5", "five"), ("twenty-five", "twenty five", "25", "one hundred and five")),
        ("The bank shall keep a glacier reserve of not less than thirty-two per cent of its snow loans.", "On 20 May 2061, what glacier reserve did banks have to keep?", "Banks had to keep a glacier reserve of not less than {} per cent of their snow loans.", ("32", "thirty-two", "thirty two"), ("2", "two", "30", "thirty", "forty-two")),
        ("The bank shall store harvest films for one hundred and twenty months.", "On 20 May 2061, how long did banks have to store harvest films?", "Banks had to store harvest films for {} months.", ("120", "one hundred and twenty", "one hundred twenty"), ("20", "twenty", "one hundred", "100")),
        ("The bank shall not lend more than forty-five lakh against a windmill.", "On 20 May 2061, how much could banks lend against a windmill?", "Banks could not lend more than {} lakh against a windmill.", ("45", "forty-five"), ("5", "five", "40")),
    ]
    for rule, question, claim, right, wrong in CASES:
        ev = ask(question, [order(rule)])
        one = lambda x: C4.check_item(ev, "claims", claim.format(x), ["E1.1"])
        check(f"{claim[:44]}...: the right forms", {x: one(x)["outcome"] for x in right}, dict.fromkeys(right, "consistent"))
        check(f"{claim[:44]}...: the wrong figures, as figures", {x: (one(x)["outcome"], "number" in {f["check"] for f in one(x)["findings"]}) for x in wrong}, dict.fromkeys(wrong, ("violation", True)))

    print("expressions that cannot be read")
    ev = ask("On 20 May 2061, what part of their tulip loans did banks have to insure?", [order("The bank shall insure two-thirds of its tulip loans.")])
    say = lambda x, e=ev: C4.check_item(e, "claims", f"Banks had to insure {x} of their tulip loans.", ["E1.1"])
    check("the same whole expression stands in the source", say("two-thirds")["outcome"], "consistent")
    check("the same with other joints", say("two thirds")["outcome"], "consistent")
    part = ask("On 20 May 2061, what part of its tulip loans did banks have to insure?".replace("its", "their"), [order("The bank shall insure one and one fourth per cent of its tulip loans.")])
    check("a fraction is not taken from a mixed number", {x: say(x, part)["outcome"] for x in ("one fourth per cent", "one and one fourth per cent")}, {"one fourth per cent": "unresolved", "one and one fourth per cent": "consistent"})
    half = ask("On 20 May 2061, for how long did banks have to keep a kiwi list?", [order("The bank shall keep a kiwi list for 2 years.")])
    check("nor a whole number from one with a fraction sign", C4.check_item(half, "claims", "Banks had to keep a kiwi list for 2½ years.", ["E1.1"])["outcome"], "unresolved")
    big = ask("On 20 May 2061, how much could banks lend against tulips?", [order("The bank shall not lend more than ₹1000 million against tulips.")])
    check("commas make no other expression", C4.check_item(big, "claims", "Banks could not lend more than ₹1,000 million against tulips.", ["E1.1"])["outcome"], "consistent")
    r = say("one-third")
    check("another one: unresolved, never consistent", (r["outcome"], r["decision"], [f["expression"] for f in r["findings"] if f["check"] == "number_not_read"]), ("unresolved", "unresolved", ["one-third"]))
    ev = ask("On 20 May 2061, by when did banks have to file the lagoon list?", [order("The bank shall file the lagoon list within two dozen days of the year-end.")])
    f = lambda x: C4.check_item(ev, "claims", f"Banks had to file the lagoon list within {x} days of the year-end.", ["E1.1"])["outcome"]
    check("no part of it supports a claim", (f("two"), f("2"), f("two dozen")), ("violation", "violation", "consistent"))
    ev = ask("On 20 May 2061, by when did banks have to file the lagoon list?", [order("The bank shall file the lagoon list within 24 days of the year-end.")])
    a = AB5.build(ev, out(("Banks had to file the lagoon list within two dozen days of the year-end.", "E1.1")), "stop")
    check("the reader sees it only with its condition", (a["status"], a["points"], a["points_to_confirm"][0]["conditions"]), ("partly_answered", [], ["The number \"two dozen days\" could not be compared with the source. Read the source for it."]))

    print("in the answer")
    ev = ask("On 20 May 2061, by when did banks have to lodge the orchid ledger?", [order(CASES[0][0])])
    bad, good = (("Banks had to lodge the orchid ledger by the %s day of the following month." % x, "E1.1") for x in ("fifth", "twenty-fifth"))
    check("r7.2 showed the wrong deadline", AB4.build(ev, out(bad), "stop")["status"], "answered")
    a = AB5.build(ev, out(bad), "stop")
    check("r7.3 does not", (a["status"], a["points"], a["points_to_confirm"], a["withheld"]), ("not_answered", [], [], {"unsupported": 1}))
    check("the right one is shown", (lambda x: (x["status"], len(x["points"])))(AB5.build(ev, out(good), "stop")), ("answered", 1))
    rule = "The bank shall lodge the reef map by the third day of the month. If a storm was reported, the bank may lodge the reef map by the twenty-second day of the month."
    ev = ask("On 20 May 2061, by when did banks have to lodge the reef map, and when did a later deadline apply?", [order(rule)])
    said = out(("Banks had to lodge the reef map by the third day of the month; if a storm was reported, they could lodge the reef map by the twenty-second day of the month.", "E1.1"), not_answered=["later deadline"])
    check("r7.2 took the 22nd for the 2nd, which is not later than the third", AB4.build(ev, said, "stop")["status"], "partly_answered")
    a = AB5.build(ev, said, "stop")
    check("a later deadline in a compound number is known to be later", (a["status"], a["left_open_by_the_output"]), ("answered", []))
    ev = ask("On 20 May 2061, by when did banks have to lodge the reef map?", [order("The bank shall lodge the reef map within 9 days if two-thirds of the reef is mapped.")])
    a = AB5.build(ev, out(("Banks had to lodge the reef map within 9 days if the reef was mapped.", "E1.1"), not_answered=["deadline for the reef map"]), "stop")
    check("an unread expression that the claims lack keeps a part uncertain", a["trace"]["items"][-1]["coverage"], "not_determined")

    print("versions")
    check("r7.3", (C4.CLAIM_CHECK_VERSION, AB5.BUILD5_VERSION, a["claim_check_version"], a["answer_version"]), ("s8-claim-check-4", "s8-answer-5", "s8-claim-check-4", "s8-answer-5"))
    check("r7.2 and r6 read as before", (C3.quantities("by the twenty-fifth day"), C3.CLAIM_CHECK_VERSION, AB4.C3 is C3, CC1.numbers("twenty-five days")), ({(5, O)}, "s8-claim-check-3", True, {(5, D)}))
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
