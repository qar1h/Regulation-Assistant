"""S8-B: the provisional claim checker (`src/generate/claim_check.py`). No model is loaded.

    python -m tests.test_claim_check
"""
import collections
import json
import sys

from src.generate import benchmark_r5 as R5
from src.generate import claim_check as CC
from src.generate import record_names as RN
from tests.claim_cases import ROWS
from tests.claim_cases_second import KNOWN_MISSES
from tests.claim_cases_second import ROWS as SECOND
from tests import claim_cases_third as THIRD
from tests.test_model_view4 import case as synthetic
from tests.test_model_view4 import old

WANT = {"show": "consistent", "qualify": "unresolved", "withhold": "violation"}


def evidence(cid, cache={}):
    if cid not in cache:
        cache[cid] = CC.Evidence(*(synthetic(cid) if cid.startswith("A") else old(json.loads((R5.R5 / "inputs.json").read_text(encoding="utf-8"))["cases"][cid])))
    return cache[cid]


def answer(**k):
    return {"claims": [], "conflicts": [], "limits": [], "not_answered": [], **k}


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:700] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)

    print("known failures and correct statements")
    n = collections.Counter()
    for cid, field, cites, text, want, by in ROWS:
        r = CC.check_item(evidence(cid), field, text, cites)
        codes = [f["check"] for f in r["findings"] if f["outcome"] == r["outcome"]]
        ok = r["outcome"] == WANT[want] and (by is None or by in codes)
        n["total"] += 1
        n["false acceptance"] += want == "withhold" and r["outcome"] != "violation"
        n["false rejection"] += want != "withhold" and r["outcome"] == "violation"
        n["shown without its condition"] += want == "qualify" and r["outcome"] == "consistent"
        n["qualified without need"] += want == "show" and r["outcome"] == "unresolved"
        if not ok:
            check(f"{cid} {field} {text[:80]}", (r["outcome"], [(f["check"], f["outcome"], f["why"]) for f in r["findings"]]), (WANT[want], by))
    check(f"{n['total']} statements: false acceptance 0, false rejection 0, shown without a condition 0, qualified without need 0",
          [n[k] for k in ("false acceptance", "false rejection", "shown without its condition", "qualified without need")], [0, 0, 0, 0])

    print("the second table")
    wrong = {t: (CC.check_item(evidence(cid), field, t, cites)["outcome"], WANT[want.split(">")[-1]]) for cid, field, cites, t, want in SECOND}
    check(f"{len(SECOND)} statements: only the known misses differ", sorted(t for t, (a, b) in wrong.items() if a != b), sorted(KNOWN_MISSES))
    check("a known miss is at least not shown without a condition", {wrong[t][0] for t in KNOWN_MISSES}, {"unresolved"})

    print("the third table: the known limits of a check that does not read for meaning")
    got = {t: CC.check_item(evidence(cid), field, t, cites)["outcome"] for cid, field, cites, t, want in THIRD.ROWS}
    want = {t: w for *_, t, w in THIRD.ROWS}
    check("KNOWN LIMIT: five wrong statements of 18 pass without a finding", [t for t in got if want[t] == "withhold" and got[t] == "consistent"], THIRD.SHOWN_THOUGH_WRONG)
    check("KNOWN LIMIT: three more pass with a condition", [t for t in got if want[t] == "withhold" and got[t] == "unresolved"], THIRD.SHOWN_WITH_A_CONDITION_THOUGH_WRONG)
    check("KNOWN LIMIT: one right statement of 14 is rejected", [t for t in got if want[t] == "show" and got[t] != "consistent"], THIRD.REJECTED_THOUGH_RIGHT)

    print("reading the output")
    ev = evidence("A01")
    good = json.dumps(answer(claims=[{"cites": ["E1.1"], "text": ROWS[0][3]}]))
    check("a complete answer is read", CC.read_output(good, "stop")[1], [])
    for name, t, why in (("cut at the output limit", good, "length"), ("cut inside the JSON", good[:-30], "stop"), ("text before the JSON", "Here: " + good, "stop"), ("text after it", good + " done", "stop"),
                         ("a fenced block", "```json\n" + good + "\n```", "stop"), ("a missing field", json.dumps({"claims": []}), "stop"), ("a field of the old contract", json.dumps(answer(answer_status="answered")), "stop"),
                         ("a repeated key", good[:-1] + ', "claims": []}', "stop"), ("nine claims", json.dumps(answer(claims=[{"cites": ["E1.1"], "text": "x"}] * 9)), "stop"),
                         ("a claim that is too long", json.dumps(answer(claims=[{"cites": ["E1.1"], "text": "x" * 241}])), "stop"), ("a number instead of a text", json.dumps(answer(limits=[5])), "stop"),
                         ("an empty text", json.dumps(answer(limits=[" "])), "stop"), ("not JSON", "7.25 per cent", "stop"), ("nothing", "", "stop")):
        a, bad = CC.read_output(t, why)
        check(f"{name}: failed as a whole, nothing recovered", (a, bool(bad)), (None, True))

    long = "HFCs must keep a contingency reserve of at least 7.25 per cent of outstanding loans at the end of each quarter, " * 3
    r = [CC.check_item(ev, "claims", t, ["E1.1"]) for t in (long[:240], long[:239] + ".")]
    check("a sentence closed by the bound itself is withheld as cut", [("cut" in [f["check"] for f in x["findings"]]) for x in r], [True, False])

    print("repeats")
    a = answer(claims=[{"cites": ["E1.1"], "text": ROWS[0][3]}, {"cites": ["E1.1"], "text": ROWS[1][3]}, {"cites": ["E1.1"], "text": ROWS[0][3].upper()}])
    r = CC.check_answer(ev, a)
    check("the same fact in other words is kept once", [x["repeats"] for x in r if x["field"] == "claims"], [None, 1, 1])
    ev = evidence("A09")
    a = answer(claims=[{"cites": ["E1.1"], "text": ROWS[[x[3] for x in ROWS].index("In August 2030 seasonal credit of NBFCs could not exceed 41 per cent of the borrower's turnover.")][3]},
                       {"cites": ["E2.1"], "text": "In August 2032 seasonal credit of NBFCs could not exceed 36 per cent of the borrower's turnover."}])
    r = CC.check_answer(ev, a)
    check("two periods are not repeats", [x["repeats"] for x in r], [None, None])
    check("the period of a claim follows from its source", [x["periods"] for x in r], [["compare_from[0]"], ["compare_to[0]"]])

    print("what it does not claim")
    r = CC.check_item(evidence("A01"), "claims", ROWS[0][3], ["E1.1"])
    check("a consistent claim is not called verified", (r["outcome"], r["semantic_support"]), ("consistent", "not_assessed"))
    check("the original text is kept beside every finding", r["text"], ROWS[0][3])
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
