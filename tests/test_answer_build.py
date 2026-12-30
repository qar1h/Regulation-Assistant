"""S8-B: the provisional answer construction (`src/generate/answer_build.py`). No model is loaded.

    python -m tests.test_answer_build [--show]
"""
import json
import re
import sys

from src.generate import answer_build as AB
from tests.test_claim_check import answer, evidence


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)
        return ok

    def run(cid, why="stop", raw=None, **k):
        a = AB.build(evidence(cid), raw if raw is not None else json.dumps(answer(**k), ensure_ascii=False), why)
        a["screen"] = AB.render_text(a)
        if "--show" in sys.argv:
            print(f"\n[{cid}] {a['status']} {a['status_reasons']}\n{a['screen']}\n")
        return a
    c = lambda text, *cites: {"cites": list(cites), "text": text}
    codes = lambda a: {x["code"] for x in a["limitations"]}
    HFC = "Housing finance companies must keep a contingency reserve of at least 7.25 per cent of outstanding loans at the end of each quarter."

    print("claims")
    a = run("A01", claims=[c(HFC, "E1.1")])
    check("a claim without a finding is shown as the model wrote it", ([p["text"] for p in a["points"]], a["status"]), ([HFC], "answered"))
    check("its source, clause and period come from the evidence", (a["points"][0]["sources"][0]["reference"], a["points"][0]["sources"][0]["clause"], a["points"][0]["periods"]), ("SYN/2031/1", "4. Requirement", ["30 June 2032"]))
    check("it is never called verified", (a["semantic_support"], a["completeness"], "verified" in a["screen"].lower()), ("not_assessed", "not_assessed", False))
    wrong = "NBFCs must keep a contingency reserve of 7.25 per cent of outstanding loans."
    a = run("A02", claims=[c(wrong, "E1.1")])
    check("a wrong group is withheld, not shown with a warning", (a["points"], a["points_to_confirm"], wrong in a["screen"], a["status"]), ([], [], False, "not_answered"))
    check("the trace keeps the text and the reason", [(t["text"], t["shown"], "institution" in {f["check"] for f in t["findings"]}) for t in a["trace"]["items"]], [(wrong, False, True)])
    check("nothing is corrected into another claim", "7.25" in a["screen"], False)
    a = run("A02", claims=[c(wrong, "E1.1"), c(HFC, "E1.1")])
    check("an independent right claim stays", ([p["text"] for p in a["points"]], a["withheld"], a["status"]), ([HFC], 1, "partly_answered"))
    check("the asked group that no source covers is named as not answered", [("NBFCs" in x["text"], x["basis"]) for x in a["not_answered"]], [(True, "evidence")])
    a = run("A01", claims=[c(HFC, "E1.1"), c(HFC.upper(), "E1.1")])
    check("a repeat is shown once", (len(a["points"]), a["trace"]["items"][1]["repeats"], a["status"]), (1, 1, "answered"))
    a = run("A02", claims=[c("The contingency reserve is at least 7.25 per cent of outstanding loans.", "E1.1")])
    check("an unresolved claim is shown only with its condition", (a["points"], len(a["points_to_confirm"]), "housing finance" in " ".join(a["points_to_confirm"][0]["conditions"]), a["status"]), ([], 1, True, "partly_answered"))

    print("limits added from the evidence")
    b = "On 15 February 2033 a bridge advance could not run for more than 140 days."
    a = run("A03", claims=[c(b, "E1.1")])
    check("an assumed start date is disclosed though the model says nothing", ("start_date_not_established" in codes(a), a["status"]), (True, "answered"))
    a = run("A07", claims=[c("NBFCs must keep a margin of 32.5 per cent on every warehouse advance.", "E1.1")], not_answered=["The penalty for a breach of the margin."])
    check("an unanswered part is kept", ([(x["text"], x["basis"]) for x in a["not_answered"]], a["status"]), ([("The penalty for a breach of the margin.", "model")], "partly_answered"))
    check("an established start date gets no such note", "start_date_not_established" in codes(a), False)
    a = run("A08", claims=[c("NBFCs lending against stored grain must keep a coverage ratio of 135 per cent.", "E1.1")])
    check("a source defect is disclosed and the rule is not settled", ("source_defect" in codes(a), a["points"], len(a["points_to_confirm"]), "threshold" in a["screen"]), (True, [], 1, True))
    a = run("A06", claims=[c("NBFCs must report a dormant guarantee within 18 days of its identification.", "E1.1"), c("NBFCs must report a dormant guarantee within 25 days of its identification.", "E2.1")])
    check("two texts that disagree: both are shown, neither as the rule", (len(a["points"]), len(a["points_to_confirm"]), a["status"]), (0, 2, "partly_answered"))
    a = run("A01", claims=[c(HFC, "E1.1")], limits=["The directive was withdrawn, so its current force is uncertain."])
    check("a wrong note is withheld like a wrong claim", ("withdrawn" in a["screen"], a["withheld"], len(a["points"])), (False, 1, 1))
    check("the collection note is always there", all("collection" in codes(run(x)) for x in ("A01", "B06")))

    print("comparisons")
    old, new = ("In August 2030 seasonal credit of NBFCs could not exceed 41 per cent of the borrower's turnover.", "E1.1"), ("In August 2032 seasonal credit of NBFCs could not exceed 36 per cent of the borrower's turnover.", "E2.1")
    a = run("A09", claims=[c(*old), c(*new)])
    check("both periods have their own claim", (a["period_support"], a["status"]), ({"first_period": "stated", "second_period": "stated"}, "answered"))
    a = run("A09", claims=[c(*old)])
    check("one period is not a complete comparison", (a["period_support"], a["status"], any("August 2032" in x["text"] for x in a["not_answered"])), ({"first_period": "stated", "second_period": "none"}, "partly_answered", True))
    a = run("A09", claims=[c("The ceiling for NBFCs fell from 41 per cent in August 2030 to 36 per cent in August 2032.", "E1.1", "E2.1")])
    check("one sentence over two periods is not settled", (a["period_support"], a["status"]), ({"first_period": "with_a_condition", "second_period": "with_a_condition"}, "partly_answered"))
    a = run("A10", claims=[c("In August 2030 unsecured staff loans of NBFCs could not exceed 2.4 per cent of owned funds.", "E1.1"), c("In August 2032 unsecured staff loans of HFCs could not exceed 1.9 per cent of owned funds.", "E2.1")])
    check("the asked group is tested in each period", (len(a["points"]), a["status"], ["August 2032" in x["text"] and "NBFCs" in x["text"] for x in a["not_answered"]]), (2, "partly_answered", [True]))
    a = run("B04", claims=[c("In March 2021 NBFCs had to keep an LTV ratio not exceeding 75 per cent for loans against gold jewellery.", "E2.1")])
    check("a period without rule text is said to have none", (a["status"], [x["basis"] for x in a["not_answered"]], any("March 2026" in x["text"] for x in a["not_answered"])), ("partly_answered", ["evidence"], True))

    print("relationships are told from the records")
    a = run("A05")
    check("a stated replacement is told although the model wrote nothing", (a["status"], ["replaced" in x["text"] for x in a["record_facts"]], "date_of_replacement_not_established" in codes(a)), ("answered", [True], True))
    check("its direction", bool(re.search(r"^Circular 990007 replaced circular 990006\.$", a["record_facts"][0]["text"])))
    a = run("A04", claims=[c("Circular 990005 replaced circular 990004.", "R1")])
    t = a["screen"]
    check("a consolidation is not told as a replacement", (a["status"], "consolidat" in t, "31 March 2034" in t, "Circular 990005 replaced" in t), ("not_answered", True, True, False))
    check("missing evidence is not told as absence", (bool(re.search(r"\bno circular (?:has )?replaced", t, re.I)), "does not mean that there is none" in t), (False, True))
    a = run("B09", claims=[c("RBI/2010-11/29 superseded RBI/2004-05/69.", "R2")])
    check("B09: the false replacement is withheld and the question stays open", (a["status"], "superseded" in a["screen"], "circular_not_identified" in codes(a)), ("not_answered", False, True))

    print("failed outputs")
    good = json.dumps(answer(claims=[c(HFC, "E1.1")]))
    for name, raw, why in (("cut", good, "length"), ("malformed", good[:-9], "stop")):
        a = run("A01", why, raw)
        check(f"{name}: nothing of it is shown", (a["status"], a["points"], "7.25" in a["screen"], a["trace"]["output"] == raw, bool(a["trace"]["output_problems"])), ("output_failed", [], False, True, True))
    a = run("A05", "length", good)
    check("the records are still told after a failed output", (a["status"], len(a["record_facts"])), ("output_failed", 1))

    print("completeness")
    a = run("B06", not_answered=["The minimum Net Owned Fund requirement for NBFCs on 1 January 1990."])
    check("no evidence: not answered, with a reason", (a["status"], a["refusal"] is not None, "1 January 1990" in a["screen"]), ("not_answered", True, True))
    many = [c(f"In August 2030 seasonal credit of NBFCs could not exceed 41 per cent of the borrower's turnover{x}.", "E1.1") for x in ("", " at any time", " in one season", " for harvest storage", " under paragraph 4", " in total", " per borrower")] + [c(*new)]
    a = run("A09", claims=many)
    check("eight claims are never complete", (a["status"], "claim_limit_reached" in a["status_reasons"]), ("partly_answered", True))

    print("what reaches the reader")
    for cid, k in (("A05", {}), ("A08", {"claims": [c("NBFCs lending against stored grain must keep a coverage ratio of 135 per cent.", "E1.1")]}), ("B09", {}), ("B04", {}),
                   ("B08", {"claims": [c("NBFCs lending against listed shares had to keep an LTV ratio of 50%.", "E5.1"), c("NBFCs lending against listed shares had to keep an LTV ratio of 50%.", "E3.1")]}),
                   ("B01", {"claims": [c("HFCs need a minimum net owned fund of ₹20 crore.", "E1.1")]})):
        t = run(cid, **k)["screen"]
        check(f"{cid}: no program words", re.findall(r"\b[EXRWPS]\d+(?:\.\d+)?\b|\b[a-z]+_[a-z_]+\b|corpus|\b[FC]\d{2}\b|SQ-\d+|\d+::", t), [])
    a = run("B01", claims=[c("HFCs need a minimum net owned fund of ₹20 crore.", "E1.1")])
    check("B01: the HFC rule stays usable, and the NBFC question stays open", (len(a["points"]), a["status"], any("NBFCs" in x["text"] for x in a["not_answered"]), "start_date_not_established" in codes(a)), (1, "partly_answered", True, True))
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
