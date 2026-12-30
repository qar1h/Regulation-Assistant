"""S8-B r7.2: years before punctuation, and claims on a relationship that is not identified (`src/generate/claim_check3.py`). No model.

    python -m tests.test_claim_check3
"""
import sys

from src.generate import benchmark_runner as BR
from src.generate import case_loader as CL
from src.generate import claim_check as CC1
from src.generate import claim_check2 as C21
from src.generate import claim_check3 as C3
from tests import r7_fixtures as F
from tests.loader_fixtures import circular, question, relation

RUNS = BR.S8B / "r7.1/runs"
NAMES = ("generation_input", "scope_labels", "relation_labels", "record_names")


def linked():
    """One consolidation that is identified, and one whose older circular is known by a reference only."""
    x = CL.build(F._case(question("Which circular replaced TST/KL/1?", "relationship", None, groups=[], names=["c1"]), [circular(issued="2050-01-10"), circular("c2", 910002, "2052-01-10"), circular("c3", 910003, "2054-01-10")],
                         relationships=[relation("r1", "consolidation", "c2", {"circular": "c1"}, "2052-01-10"), relation("r2", "consolidation", "c3", {"reference_only": "TST/KL/0-A"}, "2054-01-10")]))
    ev = C3.Evidence2(*(x[k] for k in NAMES))
    ids = {r["pair_identity"]: i for i, r in ev.relations["records"].items()}
    return ev, ids["verified"], next(i for k, i in ids.items() if k != "verified")


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:400]))
        if not ok:
            failures.append(name)
    years = lambda t: [d[0] for d, _ in C3.dates(t) if d[1:] == (None, None)]
    days = lambda t: [d for d, _ in C3.dates(t)]

    print("a year with punctuation")
    for t in ("It changed in 2057, but not later.", "It changed in 2057.", "It changed in 2057; nothing followed.", "It changed in 2057: twice.", "It changed (in 2057), then ended.", "Did it change in 2057?", "In \"2057\", it changed.",
              "It changed in 2057 - and ended.", "It changed in 2057,and ended.", "The mid-2057, text."):
        check(t, (years(t), C3.numbers(t)), ([2057], set()))
    check("a list of years", years("In 2051, 2053, and 2055, it changed."), [2051, 2053, 2055])
    check("a whole date inside a sentence", (days("From 3 May 2057, banks file it, and from June 2058, others do."), C3.numbers("From 3 May 2057, banks file it.")), ([(2057, 5, 3), (2058, 6, None)], set()))
    check("a financial year is no single year, as before", (years("in 2057-58, it"), years("in 2057/58, it")), ([], []))

    print("amounts stay amounts")
    for t, want in (("a fee of ₹2,057, payable once", {(2057.0, None)}), ("a fee of Rs. 2057, payable once", {(2057.0, None)}), ("a fee of ₹2057 payable once", {(2057.0, None)}), ("a loan of ₹20,57,000, repaid", {(2057000.0, None)}),
                    ("a loan of 2057 crore, repaid", {(20570000000.0, "money")}), ("kept for 2000 days, then burnt", {(2000.0, "day")}), ("a rate of 20.57, not more", {(20.57, None)}), ("12,057, not less", {(12057.0, None)})):
        check(t, (C3.numbers(t), days(t)), (want, []))
    t = "In 2057, the fee was ₹2,058, and from 4 July 2059, it is 2060 crore."
    check("dates and amounts in one sentence", (days(t), C3.numbers(t)), ([(2057, None, None), (2059, 7, 4)], {(2058.0, None), (20600000000.0, "money")}))
    check("the same figures through the wider reading", C3.quantities(t), {(2058.0, None), (20600000000.0, "money")})

    print("references and labels stay references")
    for t in ("circular 2057, which followed", "paragraph 2057, which followed", "TST/KL/2057, which followed", "TST.KL/12/2057-58, which followed", "RBI/2057-58/12, which followed", "Notification No. 2057, which followed"):
        check(t, (days(t), C3.numbers(t)), ([], set()))
    check("a year beside a reference", days("Circular TST/KL/2057-58/9 of 2058, which followed"), [(2058, None, None)])

    print("the frozen checks are as they were")
    check("r7.1 still reads it in its own way", ([d for d, _ in CC1.dates("in 2057, but")], C21.CC is CC1, C21.CLAIM_CHECK_VERSION), ([], True, "s8-claim-check-2"))
    check("the version", C3.CLAIM_CHECK_VERSION, "s8-claim-check-3")

    print("a wrong year is still wrong")
    ev = F.evidence("BUF")
    one = lambda t, *c, e=ev: C3.check_item(e, "claims", t, c)
    good = "On 20 May 2061, non-banking financial companies had to hold a liquid buffer of not less than 6.5 per cent of their outstanding seed loans at the close of each month, except for seed loans guaranteed by a State."
    check("the right claim", one(good, "E1.1")["outcome"], "consistent")
    r = one(good.replace("On 20 May 2061,", "In 2063,"), "E1.1")
    check("another year before a comma is found, as a date", (r["outcome"], {f["check"] for f in r["findings"]} <= {"period", "date"}), ("violation", True))
    check("the right year before a comma is not", one(good.replace("On 20 May 2061,", "In 2061,"), "E1.1")["outcome"], "consistent")
    check("a wrong amount that looks like a year is found", "number" in {f["check"] for f in one(good[:-1] + ", up to ₹2061, payable at once.", "E1.1")["findings"]})

    print("a relationship whose circulars are not identified")
    ev, sure, open_ = linked()
    one = lambda t, *c: C3.check_item(ev, "claims", t, c)
    check("identified: nothing found", one("TST/KL/2 consolidated TST/KL/1 in 2052, but no replacement is shown in the records.", sure)["outcome"], "consistent")
    for t in ("TST/KL/3 consolidated TST/KL/0-A.", "The circular was consolidated with another circular in 2054, but no direct replacement is shown in the records.", "It was consolidated in 2054; a replacement is not identified.",
              "The circular was consolidated by a later circular, and which circular replaced it is uncertain.",
              "TST/KL/3 consolidated TST/KL/0-A; the date of the consolidation is not established.", "TST/KL/3 consolidated TST/KL/0-A, and the penalty is not certain."):
        r = one(t, open_)
        check(f"given as a fact: {t[:60]}", (r["outcome"], "identity" in {f["check"] for f in r["findings"]}), ("violation", True))
    check("the reader is told that it is unsupported", one("TST/KL/3 consolidated TST/KL/0-A.", open_)["decision"], "unsupported")
    r = one("TST/KL/3 consolidated TST/KL/1.", open_)
    check("another circular than the record's: contradicted, as before", (r["outcome"], r["decision"]), ("violation", "contradicted"))
    check("one identified record beside it does not help", one("TST/KL/1 was consolidated in 2052 and in 2054.", sure, open_)["outcome"], "violation")
    for t in ("TST/KL/3 may have consolidated TST/KL/0-A.", "A record links TST/KL/3 to an older circular that is not identified with certainty: a consolidation.", "It is uncertain whether TST/KL/3 consolidated TST/KL/0-A."):
        check(f"told as uncertain: {t[:60]}", one(t, open_)["outcome"], "unresolved")
    check("a claim on a passage is not concerned", "identity" in {f["check"] for f in C3.check_item(F.evidence("BUF"), "claims", good, ["E1.1"])["findings"]}, False)

    print("the saved response of B09")
    q, a = (BR._json(RUNS / f"4B-R71-B09_{n}.json") for n in ("request", "response"))
    ev = C3.Evidence2(*(q["evidence"][k] for k in NAMES))
    ans, bad = C3.read_output(a["text"], a["done_reason"])
    rows = [r for r in C3.check_answer(ev, ans) if r["field"] == "claims"]
    check("claim 1: withheld, because the circular is not identified, not because of its year", (rows[0]["outcome"], {f["check"] for f in rows[0]["findings"]}), ("violation", {"record", "identity"}))
    check("claims 2 to 6: nothing found", [(r["outcome"], r["findings"]) for r in rows[1:]], [("consistent", [])] * 5)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
