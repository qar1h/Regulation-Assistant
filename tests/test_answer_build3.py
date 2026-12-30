"""S8-B r7.1: what an assumed start date does to an answer (`src/generate/answer_build3.py`). No model is loaded.

    python -m tests.test_answer_build3
"""
import copy
import json
import sys

from src.generate import answer_build2 as AB2
from src.generate import answer_build3 as AB3
from src.generate import benchmark_r7 as R7
from src.generate import case_loader as CL
from src.generate import claim_check2 as C2
from tests import r7_fixtures as F
from tests.loader_fixtures import circular, day, question, use
from tests.r7_right_answers import RIGHT
from tests.test_answer_build2 import out

BANKS = [F.group("bank", "banks")]
CEIL = "Orchard loans of banks could not exceed 12 per cent of the bank's owned funds."
NOW = "Orchard loans of banks must not exceed 12 per cent of the bank's owned funds."


def source(known="assumed_from_issue_date", start="2059-11-02", n=910001, i="c1", p="p8", text="Orchard loans shall not exceed 12 per cent of the bank's owned funds.", **k):
    return circular(i, n, "2059-11-02", F.BANK, [F._p(p, "8.", text, start, known, head="Orchard loans", **k)])


def ask(text, kind="rule_on_a_date", date=F.A1, first=None, second=None, circulars=None, **k):
    x = CL.build(F._case(question(text, kind, date, first, second, BANKS, **k), circulars or [source()]))
    return C2.Evidence2(*(x[y] for y in ("generation_input", "scope_labels", "relation_labels", "record_names")))


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)

    def run(ev, *claims, **k):
        a = AB3.build(ev, out(*claims, **k), "stop")
        return a, AB3.render_text(a)
    effect = lambda a: [x["effect"] for x in a["temporal_certainty"]["sources"]]
    PRESENT, PAST = "What is the current ceiling on orchard loans of banks?", "On 20 May 2061, what ceiling applied to orchard loans of banks?"

    print("the present rule")
    a, t = run(ask(PRESENT, "current_rule"), (NOW, "E1.1"))
    check("an assumed start does not make the answer partial", (a["status"], a["status_reasons"], effect(a)), ("answered", [], ["disclosed_assumption"]))
    check("the assumption is told, with its day and its origin", ("assumed from the issue date, 2 November 2059" in t, "assumes that it had started" in t), (True, True))
    check("complete is still not claimed", (a["completeness"], a["temporal_certainty"]["start_dates_established"]), ("not_established", False))
    a, t = run(ask(PRESENT, "current_rule", circulars=[source("established")]), (NOW, "E1.1"))
    check("a stated start needs no word", (a["status"], a["temporal_certainty"], "not established" in t), ("answered", {"start_dates_established": True, "sources": []}, False))
    a, t = run(ask(PRESENT, "current_rule"))
    check("without a claim an assumption gives no answer", (a["status"], a["refusal"]["code"]), ("not_answered", "interpretation_unsuccessful"))
    a, t = run(ask(PRESENT, "current_rule"), (NOW, "E1.1"), not_answered=["Exceptions for wine growers"])
    check("another open part still makes it partial", (a["status"], a["status_reasons"]), ("partly_answered", ["open_part_named_by_the_output"]))
    for known, state in (("several_dates", "multiple_dates_not_resolved"), ("unknown", "unknown")):
        a, t = run(ask(PRESENT, "current_rule", circulars=[source(known, None if known == "unknown" else "2059-11-02")]), (NOW, "E1.1")) if known != "unknown" else run(unknown(ask(PRESENT, "current_rule")), (NOW, "E1.1"))
        check(f"{state}: whether it matters cannot be told, and the answer says so", (effect(a), a["status"], a["status_reasons"], "could not be determined" in t), (["not_determined"], "partly_answered", ["start_date_effect_not_determined"], True))
    ev = ask(PRESENT, "current_rule", date=day("2059-11-02"))
    check("a circular of the very day asked about: not determined", effect(run(ev, (NOW, "E1.1"))[0]), ["not_determined"])

    print("a rule on a past date")
    a, t = run(ask(PAST), (CEIL, "E1.1"))
    check("that it applied then rests on the assumption", (a["status"], a["status_reasons"], effect(a)), ("partly_answered", ["application_rests_on_unestablished_start"], ["material"]))
    check("the text says so", "That the rule applied then (20 May 2061) rests on this." in t)
    a, t = run(ask(PAST, circulars=[source("established")]), (CEIL, "E1.1"))
    check("a stated start answers it", (a["status"], effect(a)), ("answered", []))
    two = [source("established", end="2061-07-01", uses=[use("first_period")]), source(n=910002, i="c2", p="p9", start="2061-07-01", text="Orchard loans shall not exceed 17 per cent of the bank's owned funds.", uses=[use("second_period")])]
    two[1]["issued"] = "2061-07-01"
    ev = ask("What was the ceiling on orchard loans of banks in March 2061 and in September 2061?", "comparison", None, {"first": "2061-03-01", "last": "2061-03-31"}, {"first": "2061-09-01", "last": "2061-09-30"}, two)
    a, t = run(ev, ("In March 2061 orchard loans of banks could not exceed 12 per cent of the bank's owned funds.", "E1.1"), ("In September 2061 orchard loans of banks could not exceed 17 per cent of the bank's owned funds.", "E2.1"))
    check("a comparison: only the source with the assumed start is marked", (a["status"], [(x["source"], x["effect"]) for x in a["temporal_certainty"]["sources"]]), ("partly_answered", [("E2.1", "material")]))

    print("the start date itself is asked for")
    for q, kind in (("From which date did the current ceiling on orchard loans of banks take effect, and what is it?", "current_rule"), ("When did the current ceiling on orchard loans of banks come into force?", "current_rule"),
                    ("What is the effective date of the current ceiling on orchard loans of banks?", "current_rule")):
        a, t = run(ask(q, kind), (NOW, "E1.1"))
        check(f"{q[:34]}...: not answered by an assumption", (effect(a), a["status"], [x["code"] for x in a["not_answered"]]), (["asked"], "partly_answered", ["asked_start_date_not_established"]))
    a, t = run(ask("When did the current ceiling on orchard loans of banks come into force?", "current_rule"), ("The ceiling on orchard loans of banks came into force on 2 November 2059.", "E1.1"))
    check("an assumed day stated as the start is never shown", (a["status"], a["points"], a["points_to_confirm"], "came into force on 2 November 2059" in t), ("not_answered", [], [], False))
    check("the reader learns that no source gives it", "no source establishes" in t)
    a, t = run(ask("When did the current ceiling on orchard loans of banks come into force?", "current_rule", circulars=[source("established", "2060-01-01", text="The ceiling on orchard loans, 12 per cent of owned funds, comes into force on 1 January 2060.")]), ("The ceiling on orchard loans of banks came into force on 1 January 2060.", "E1.1"))
    check("a stated start is an answer", (a["status"], a["not_answered"]), ("answered", []))
    check("the start of something else is not the start of the rule", [AB3.asks_for_start(x) for x in ("when did that retention period start for each batch?", "When must a bank start the inspection?", "When did the board commence its review?", "Which circulars replaced X, and when?")], [False] * 4)
    check("forms of the question that are read", [AB3.asks_for_start(x) for x in ("Since when has the rule been effective?", "On what date did the Directions commence?", "What is the commencement date of the circular?")], [True] * 3)

    print("nothing else moves")
    for name in ("BUF", "GRID", "OTHER", "OLD", "REL", "DEF", "PAIR", "LAMP", "RAFT"):
        ev = F.evidence(name)
        x, y = AB2.build(ev, out(), "stop"), AB3.build(ev, out(), "stop")
        same = {k: v for k, v in y.items() if k not in ("answer_version", "temporal_certainty")} == {k: v for k, v in x.items() if k != "answer_version"}
        check(f"{name}: as r7 builds it", (same, AB2.render_text(x) == AB3.render_text(y)), (True, True))
    a = AB3.build(ask(PRESENT, "current_rule"), '{"claims": [', "length")
    check("a failed output stays failed", (a["status"], a["refusal"]["code"]), ("output_failed", "output_truncated"))
    ev = ask(PRESENT, "current_rule")
    before = copy.deepcopy(ev.gi)
    run(ev, (NOW, "E1.1"))
    check("the evidence is not changed", ev.gi, before)

    print("the ten known cases")
    for c, (claims, gaps) in RIGHT.items():
        ev, o = R7.evidence(c), json.dumps({"claims": [{"cites": [*x], "text": t} for t, *x in claims], "conflicts": [], "limits": [], "not_answered": list(gaps)}, ensure_ascii=False)
        x, y = AB2.build(ev, o, "stop"), AB3.build(ev, o, "stop")
        ok = y["status"] in R7._load(R7.INDEPENDENT / f"{c}.expected.json")["accepted_status"] if c[0] == "N" else True
        check(f"{c}: status as in r7 and accepted", (y["status"] == x["status"], ok, effect(y)), (True, True, {"N02": ["material"], "B01": ["disclosed_assumption"]}.get(c, [])))
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


def unknown(ev):
    """The same evidence, with a source whose start is not known at all. The loader does not offer such a rule text."""
    for s in ev.sources.values():
        s["start_dates"] = None
    return ev


if __name__ == "__main__":
    sys.exit(main())
