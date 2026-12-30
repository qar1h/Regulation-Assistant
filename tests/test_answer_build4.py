"""S8-B r7.2: open parts (`open_parts.py`) and the state of the start dates (`answer_build4.py`). No model is loaded.

    python -m tests.test_answer_build4
"""
import copy
import json
import sys

from src.generate import answer_build3 as AB3
from src.generate import answer_build4 as AB4
from src.generate import benchmark_r7 as R7
from src.generate import benchmark_runner as BR
from src.generate import case_loader as CL
from src.generate import claim_check3 as C3
from tests import r7_fixtures as F
from tests.loader_fixtures import circular, day, question, relation, use
from tests.r7_right_answers import RIGHT, STATUS
from tests.test_answer_build2 import out

NAMES = ("generation_input", "scope_labels", "relation_labels", "record_names")
G = {"bank": ("banks", F.BANK), "hfc": ("housing finance companies", F.HFC), "nbfc": ("non-banking financial companies", F.NBFC)}


def ask(q, circulars, kind="rule_on_a_date", date=F.A1, first=None, second=None, groups=("bank",), **rec):
    x = CL.build(F._case(question(q, kind, date, first, second, [F.group(g, G[g][0]) for g in groups]), circulars, **rec))
    return C3.Evidence2(*(x[k] for k in NAMES))


def order(*texts, g="bank", known="established", start="2060-01-01", n=1, issued="2059-11-02", uses=None, end=None):
    """One circular with a clause for each text."""
    k = {**({"uses": uses} if uses else {}), **({"end": end} if end else {})}
    return circular(f"c{n}", 910000 + n, issued, G[g][1], [F._p(f"p{n}{i}", f"{i}.", t, start, known, head="Requirement", **k) for i, t in enumerate(texts, 2)])


# one rule with an alternative, on a subject no case uses
MOORING = "The bank shall enter each mooring report by the end of the fourth business day after its receipt. For a report from its own pier, the bank may instead enter it by the end of the tenth business day after its receipt if the pier seal is unbroken."
MAIN = "Banks had to enter each mooring report by the end of the fourth business day after its receipt"
FULL = MAIN + "; for a report from their own pier they could instead enter it by the end of the tenth business day after its receipt if the pier seal was unbroken."
WHEN = "On 20 May 2061, by when did banks have to enter a mooring report, and when could they use a longer deadline?"
RATIO = "The bank shall hold a tar reserve of not less than 4.5 per cent of its outstanding kiln advances at the close of each month. It shall exclude kiln advances guaranteed by a State from the advances."
HOLD = "Banks had to hold a tar reserve of not less than 4.5 per cent of their outstanding kiln advances at the close of each month"


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:400]))
        if not ok:
            failures.append(name)

    def result(ev, line, *claims):
        """established (gone), open (listed as open) or not_determined (told as uncertain), and the status."""
        a = AB4.build(ev, out(*claims, not_answered=[line]), "stop")
        t = AB4.render_text(a)
        r = next(x for x in a["trace"]["items"] if x["field"] == "not_answered")
        doubt = [x for x in a["limitations"] if x["code"] == "coverage_not_determined"]
        kind = "open" if line in a["left_open_by_the_output"] else "not_determined" if doubt else "gone"
        if (kind == "open") != (f"- {line}" in t) or (kind == "not_determined") != ("could not be determined whether" in t) or r["shown"] != (kind == "open"):
            return "the text and the data differ", a["status"]
        return kind, a["status"]

    print("a complete answer")
    ev = ask(WHEN, [order(MOORING)])
    check("the longer deadline is stated with its condition", result(ev, "use of a longer deadline", (FULL, "E1.1")), ("gone", "answered"))
    check("the same in two claims", result(ev, "longer deadline", (MAIN + ".", "E1.1"), ("Banks could enter a report from their own pier by the end of the tenth business day after its receipt if the pier seal was unbroken.", "E1.1")), ("gone", "answered"))
    check("the main deadline", result(ev, "deadline for the mooring report", (FULL, "E1.1")), ("gone", "answered"))
    ev = ask("On 20 May 2061, what tar reserve did banks have to hold, and which advances counted?", [order(RATIO)])
    check("the basis of a percentage, with what is excluded", result(ev, "which advances counted in the calculation", (HOLD + ", without kiln advances guaranteed by a State.", "E1.1")), ("gone", "answered"))
    ev = ask("On 20 May 2061, what tar reserve did banks have to hold, and which leases counted?", [order("The bank shall hold a tar reserve of not less than 4.5 per cent of its outstanding kiln advances. It shall deduct the lease of a barge.")])
    check("one and many: leases and a lease", result(ev, "which leases counted", ("Banks had to hold a tar reserve of not less than 4.5 per cent of their outstanding kiln advances, and to deduct the lease of a barge.", "E1.1")), ("gone", "answered"))
    KEEP = "The bank shall keep a sail receipt for at least 31 months from the date on which the voyage is closed in the pier ledger."
    ev = ask("On 20 May 2061, how long did banks have to keep a sail receipt, and when did that period start for each voyage?", [order(KEEP)])
    kept = "Banks had to keep a sail receipt for at least 31 months"
    whole = (kept + " from the date on which the voyage was closed in the pier ledger.", "E1.1")
    check("what a period runs from is not the start of the rule", [result(ev, x, whole) for x in ("start date of the period for each voyage", "starting point of the retention period of a sail receipt")], [("gone", "answered")] * 2)
    check("a line that does not say which period stays uncertain", result(ev, "when the period started", whole)[0], "not_determined")
    check("the period without its starting point", result(ev, "start date of the period for each voyage", (kept + ".", "E1.1"))[0], "open")
    check("another starting point is not it", result(ev, "start date of the period for each voyage", (kept + ", counted by the pier ledger.", "E1.1"))[0] != "gone")
    check("the start of the rule is still another question", result(ev, "start date of the rule", whole)[0] != "gone")

    print("a partial answer")
    ev = ask(WHEN, [order(MOORING)])
    check("only the main deadline is stated: the longer one stays open", result(ev, "use of a longer deadline", (MAIN + ".", "E1.1")), ("open", "partly_answered"))
    ev = ask("On 20 May 2061, what tar reserve did banks have to hold, and which advances counted?", [order(RATIO)])
    check("the basis without the exclusion is not called complete", result(ev, "which advances counted in the calculation", (HOLD + ".", "E1.1"))[0], "not_determined")
    ev = F.evidence("TWO")
    att = ("On 20 May 2061, housing finance companies had to lodge the vendor attestation within 45 days of the end of the half-year, and a signed inventory had to accompany it.", "E1.1")
    cen = ("On 20 May 2061, housing finance companies had to lodge the annual Locker Census through the Harbour Gateway.", "E2.1")
    check("a channel of another filing does not answer it", result(ev, "gateway for the signed inventory", att, cen), ("open", "partly_answered"))
    check("nor with shared words in one claim", result(ev, "channel for the vendor attestation", att, cen)[0], "open")
    check("the channel of the census is stated", result(ev, "channel for the annual Locker Census", att, cen)[0], "gone")
    check("a kind of information that nobody gives", result(ev, "exceptions for small companies", att)[0], "open")
    check("a part of no known kind, with words of the answer: uncertain", result(ev, "form of the signed inventory", att), ("not_determined", "partly_answered"))
    check("a part of no known kind, on something else", result(ev, "penal interest on arrears", att)[0], "open")
    check("a frequency word that differs", result(ev, "deadline for the annual attestation", att)[0] != "gone")

    print("words and figures alone")
    j = "The bank shall lodge the harbour return by the end of the fifth business day, and shall lodge the lighthouse register through the Beacon Portal."
    ev = ask("On 20 May 2061, by when and how did banks have to lodge the harbour return?", [order(j)])
    c = ("Banks had to lodge the harbour return by the end of the fifth business day, and had to lodge the lighthouse register through the Beacon Portal.", "E1.1")
    check("two duties in one sentence: the channel is not that of the return", result(ev, "channel for the harbour return", c)[0] != "gone")
    check("but its deadline is", result(ev, "deadline for the harbour return", c)[0], "gone")
    ev = ask("On 20 May 2061, how long did banks have to keep the harbour log, and when may they destroy it?", [order("The bank shall keep the harbour log for 9 years and audit it within 30 days.")])
    check("a time that is not an alternative", result(ev, "longer deadline", ("Banks had to keep the harbour log for 9 years and audit it within 30 days.", "E1.1"))[0] != "gone")
    ev, buf = F.evidence("BUF"), ("On 20 May 2061, non-banking financial companies had to hold a liquid buffer of not less than 6.5 per cent of their outstanding seed loans at the close of each month, except for seed loans guaranteed by a State.", "E1.1")
    check("a minimum is no maximum", result(ev, "maximum liquid buffer", buf)[0] != "gone")
    ev = ask("On 20 May 2061, by when did banks have to file the berth list, and what was the retention period?", [order("The bank shall file the berth list within 12 days of the month-end. The bank shall keep it for 6 years.")])
    c = ("Banks had to file the berth list within 12 days of the month-end.", "E1.1")
    check("a filing deadline is no retention period", result(ev, "retention period", c)[0] != "gone")
    check("a line that does not say which deadline", result(ev, "deadline", c)[0] != "gone")
    check("a penalty is not any amount", result(F.evidence("BUF"), "amount of the penalty for a low buffer", buf)[0] != "gone")
    ev = ask("On 20 May 2061, when could banks use a longer deadline for the mooring report, and when a longer deadline for the tide report?", [order(MOORING)])
    check("two longer deadlines are asked for, one is stated", result(ev, "longer deadline", (FULL, "E1.1"))[0] != "gone")
    ev = ask(WHEN, [order(MOORING.replace("if the pier seal is unbroken", "if the pier seal is unbroken, except for ferry mail"))])
    check("the longer deadline without its exception", result(ev, "longer deadline", (FULL, "E1.1"))[0] != "gone")
    check("a longer deadline for something else", result(ev, "longer deadline for paper reports", (FULL, "E1.1"))[0] != "gone")
    ev = ask("On 20 May 2061, what tar reserve did banks have to hold, and which advances counted?", [order("The bank shall hold a tar reserve of 4.5 per cent of its outstanding kiln advances. Seasonal kiln advances are omitted here.")])
    c = ("Banks had to hold a tar reserve of 4.5 per cent of their outstanding kiln advances.", "E1.1")
    check("a deduction in unlisted words is missed by the claim", result(ev, "which kiln advances counted", c)[0] != "gone")
    check("a plain figure is no minimum", result(ev, "minimum tar reserve", c)[0] != "gone")
    ev = ask("On 20 May 2061, how did banks have to file the berth list?", [order("The bank shall upload the berth list to the Quay Portal.")])
    check("a portal after 'to'", result(ev, "channel for the berth list", ("Banks had to upload the berth list to the Quay Portal.", "E1.1"))[0], "gone")
    a = AB4.build(F.evidence("TWO"), out(not_answered=["the signed inventory"]), "stop")
    check("an extract is no interpreted answer", (bool(a["extracts"]), a["status"]), (True, "not_answered"))
    ev = F.evidence("ALLB")
    check("a claim that stands only with a condition settles nothing", result(ev, "inspection interval", ("Banks had to have each ferry inspected for rust at least once every 14 months.", "E1.1"))[0] != "gone")

    print("groups and periods")
    two = ask("On 20 May 2061, by when did banks and housing finance companies have to file the berth list?", [order("The bank shall file the berth list within 12 days of the month-end."), order("The company shall file the berth list within 25 days of the month-end.", g="hfc", n=2)], groups=("bank", "hfc"))
    b, h = ("Banks had to file the berth list within 12 days of the month-end.", "E1.1"), ("Housing finance companies had to file the berth list within 25 days of the month-end.", "E2.1")
    check("both groups stated", result(two, "deadline for the berth list", b, h), ("gone", "answered"))
    check("a part that names one group, which is stated", result(two, "deadline of housing finance companies for the berth list", b, h)[0], "gone")
    check("the deadline of the one is not that of the other", result(two, "deadline for the berth list", b)[0] != "gone")
    check("a group that nobody asked about", result(two, "deadline of core investment companies for the berth list", b, h)[0] != "gone")
    ev = ask("What was the ceiling on slip loans of banks in March 2061 and in September 2061?", [order("Slip loans shall not exceed 11 per cent of owned funds.", end="2061-07-01", uses=[use("first_period")]), order("Slip loans shall not exceed 19 per cent of owned funds.", n=2, start="2061-07-01", issued="2061-06-01", uses=[use("second_period")])],
             "comparison", None, {"first": "2061-03-01", "last": "2061-03-31"}, {"first": "2061-09-01", "last": "2061-09-30"})
    m, s = ("In March 2061 slip loans of banks could not exceed 11 per cent of owned funds.", "E1.1"), ("In September 2061 slip loans of banks could not exceed 19 per cent of owned funds.", "E2.1")
    check("a comparison with both sides", result(ev, "ceiling on slip loans", m, s), ("gone", "answered"))
    check("with one side only", result(ev, "ceiling on slip loans", m)[0] != "gone")
    check("a line that names the side that is stated", result(ev, "ceiling on slip loans in March 2061", m)[0], "gone")
    a = AB4.build(ev, out(m, s, not_answered=["ceiling on slip loans in June 2060"]), "stop")
    check("a line that names a time nobody asked about is never called answered", a["trace"]["items"][-1].get("coverage") != "established")

    print("records")
    rel = lambda known: ask_rel(known)
    a = AB4.build(rel("established"), out(not_answered=["which circular replaced TST/KL/1"]), "stop")
    check("a replacement that a record states is not listed as open", (a["status"], a["left_open_by_the_output"], len(a["record_facts"])), ("answered", [], 1))
    a = AB4.build(rel("unknown"), out(not_answered=["the date of the replacement of TST/KL/1"]), "stop")
    check("its date stays open where the record does not establish it", (a["status"], a["left_open_by_the_output"]), ("partly_answered", ["the date of the replacement of TST/KL/1"]))

    print("the uncertain result")
    ev = F.evidence("TWO")
    a = AB4.build(ev, out(att, not_answered=["form of the signed inventory"]), "stop")
    x = next(x for x in a["limitations"] if x["code"] == "coverage_not_determined")
    check("it has its own reason, and claims no known gap", (a["status_reasons"], a["completeness"]), (["coverage_not_determined"], "not_established"))
    check("it names the part and the sources of the statements", ("form of the signed inventory" in x["text"], x["support"], [s["id"] for s in x["sources"]]), (True, ["E1.1"], ["E1.1"]))

    print("the state of the start dates")
    CEIL = "Slip loans of banks must not exceed 11 per cent of owned funds."
    now = lambda known, day_="2059-11-02": ask("What is the current ceiling on slip loans of banks?", [order("Slip loans shall not exceed 11 per cent of owned funds.", known=known, start=day_)], "current_rule")
    state = lambda a: (a["temporal_certainty"]["state"], a["temporal_certainty"]["start_dates_established"])
    a = AB4.build(now("assumed_from_issue_date"), out(), "stop")
    check("no claim: not assessed", (a["status"], state(a)), ("not_answered", ("not_assessed", None)))
    a = AB4.build(now("assumed_from_issue_date"), '{"claims": [', "length")
    check("a failed output: not assessed", (a["status"], state(a)), ("output_failed", ("not_assessed", None)))
    a = AB4.build(now("assumed_from_issue_date"), out((CEIL, "E1.1")), "stop")
    t = AB4.render_text(a)
    check("the present rule with an assumed start: answered, the assumption told", (a["status"], state(a), "assumes that it had started" in t, "assumed from the issue date, 2 November 2059" in t), ("answered", ("assumed", False), True, True))
    a = AB4.build(now("established"), out((CEIL, "E1.1")), "stop")
    check("a stated start", (a["status"], state(a), a["temporal_certainty"]["established_sources"]), ("answered", ("established", True), ["E1.1"]))
    a = AB4.build(now("several_dates"), out((CEIL, "E1.1")), "stop")
    check("several printed dates: unresolved", (a["status"], state(a)), ("partly_answered", ("unresolved", False)))
    past = ask("On 20 May 2061, what ceiling applied to slip loans of banks?", [order("Slip loans shall not exceed 11 per cent of owned funds.", known="assumed_from_issue_date", start="2059-11-02")])
    a = AB4.build(past, out(("On 20 May 2061 slip loans of banks could not exceed 11 per cent of owned funds.", "E1.1")), "stop")
    check("a past date with an assumed start stays partial", (a["status"], state(a)), ("partly_answered", ("assumed", False)))
    mixed = ask("What are the current ceilings on slip loans and on dock loans of banks?", [order("Slip loans shall not exceed 11 per cent of owned funds."), order("Dock loans shall not exceed 23 per cent of owned funds.", n=2, known="assumed_from_issue_date", start="2059-11-02")], "current_rule")
    a = AB4.build(mixed, out((CEIL, "E1.1"), ("Dock loans of banks must not exceed 23 per cent of owned funds.", "E2.1")), "stop")
    check("one of each: mixed, and each source named", (a["status"], state(a), a["temporal_certainty"]["established_sources"], [x["source"] for x in a["temporal_certainty"]["sources"]]), ("answered", ("mixed", False), ["E1.1"], ["E2.1"]))
    a = AB4.build(rel("established"), out(), "stop")
    check("a question about records only: not applicable", state(a), ("not_applicable", None))
    a = AB4.build(ask("When did the current ceiling on slip loans of banks come into force?", [order("Slip loans shall not exceed 11 per cent of owned funds.", known="assumed_from_issue_date", start="2059-11-02")], "current_rule"), out(), "stop")
    check("the start is asked for: assessed even without a claim", state(a), ("assumed", False))

    print("nothing else moves")
    for name in ("BUF", "GRID", "OTHER", "OLD", "REL", "DEF", "PAIR", "LAMP", "RAFT"):
        ev = F.evidence(name)
        x, y = AB3.build(ev, out(), "stop"), AB4.build(ev, out(), "stop")
        drop = ("answer_version", "claim_check_version", "temporal_certainty")
        check(f"{name}: as r7.1 builds it", ({k: v for k, v in y.items() if k not in drop} == {k: v for k, v in x.items() if k not in drop}, AB3.render_text(x) == AB4.render_text(y)), (True, True))
    ev = F.evidence("BUF")
    before = copy.deepcopy(ev.gi)
    AB4.build(ev, out(("x", "E1.1"), not_answered=["the buffer"]), "stop")
    check("the evidence is not changed", ev.gi, before)

    print("the ten known cases with right answers")
    for c, (claims, gaps) in RIGHT.items():
        o = json.dumps({"claims": [{"cites": [*x], "text": t} for t, *x in claims], "conflicts": [], "limits": [], "not_answered": list(gaps)}, ensure_ascii=False)
        a = AB4.build(R7.evidence(c), o, "stop")
        check(f"{c}: status", a["status"], STATUS[c])
    saved = lambda c: [BR._json(BR.S8B / f"r7.1/runs/4B-R71-{c}_{n}.json") for n in ("request", "response")]
    for c, want in (("N01", ("answered", [])), ("N03", ("answered", [])), ("N05", ("partly_answered", ["channel for adjustment schedule"]))):
        q, r = saved(c)
        a = AB4.build(C3.Evidence2(*(q["evidence"][k] for k in NAMES)), r["text"], r["done_reason"])
        check(f"{c}: the saved response", (a["status"], a["left_open_by_the_output"]), want)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


def ask_rel(known):
    x = CL.build(F._case(question("Which circular replaced TST/KL/1, and when?", "relationship", None, groups=[], names=["c1"]), [circular(issued="2050-01-10"), circular("c2", 910002, "2052-01-10")],
                         relationships=[relation("r1", "replacement", "c2", {"circular": "c1"}, "2052-03-01" if known == "established" else None, known)]))
    return C3.Evidence2(*(x[k] for k in NAMES))


if __name__ == "__main__":
    sys.exit(main())
