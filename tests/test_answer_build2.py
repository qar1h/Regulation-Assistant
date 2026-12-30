"""S8-B: revision 2 of the answer construction (`src/generate/answer_build2.py`). No model is loaded; every output is written by hand.

    python -m tests.test_answer_build2
"""
import copy
import json
import re
import sys

from src.generate import answer_build2 as AB
from src.generate import claim_check2 as C2
from tests import claim_cases_r7_heldout as H1
from tests import r7_fixtures as F

K = ("generation_input", "scope_labels", "relation_labels", "record_names")


def out(*claims, conflicts=(), limits=(), not_answered=()):
    return json.dumps({"claims": [{"cites": c, "text": t} for t, *c in claims], "conflicts": [{"cites": c, "text": t} for t, *c in conflicts], "limits": list(limits), "not_answered": list(not_answered)}, ensure_ascii=False)


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)

    def run(case, output, done="stop", contract=C2.CONTRACT):
        ev = H1.evidence(case) if case in H1.CASES else F.evidence(case)
        a = AB.build(ev, output, done, contract)
        return a, AB.render_text(a)
    cells = lambda a: [(c["period"], c["group"], c["state"]) for c in a["cells"]]
    codes = lambda a: [x["code"] for x in a["limitations"]]
    BUF_OK = "Non-banking financial companies had to hold a liquid buffer of at least 6.5 per cent of outstanding seed loans at the close of each month, except for seed loans guaranteed by a State."
    BUF_2 = "Non-banking financial companies had to report a shortfall by the end of the ninth business day after the close of the month."

    print("complete, partial, unanswered, uncertain")
    a, t = run("BUF", out((BUF_OK, "E1.1"), (BUF_2, "E1.1")))
    check("answered", (a["status"], len(a["points"]), a["extracts"], a["refusal"]), ("answered", 2, [], None))
    check("completeness is not claimed", (a["completeness"], "Whether every part of the question is answered was not checked" in t), ("not_established", True))
    BANKS, HFCS = "In March 2061 banks had to close their tide log every 6 days.", "In September 2061 housing finance companies had to close their tide log every 11 days."
    a, t = run("GRID", out((BANKS, "E1.1"), (HFCS, "E2.1")))
    check("both missing halves of a comparison are told without the model", (a["status"], [c[2] for c in cells(a)]), ("partly_answered", ["stated", "not_for_group", "not_for_group", "stated"]))
    check("each gap names its period and its group", [x["text"] for x in a["not_answered"]], [
        "March 2061: the supplied rule text is stated for banks. It is not shown to cover housing finance companies (HFCs).",
        "September 2061: the supplied rule text is stated for housing finance companies (HFCs). It is not shown to cover banks."])
    b, t2 = run("GRID", out((BANKS, "E1.1"), (HFCS, "E2.1"), not_answered=["The interval for housing finance companies in March 2061", "The interval for banks in September 2061"]))
    check("the same gaps from the model are not repeated", (b["left_open_by_the_output"], b["not_answered"]), ([], a["not_answered"]))
    b, _ = run("GRID", out((HFCS, "E2.1"), not_answered=["The tide log interval for housing finance companies in March 2061"]))
    check("a claim for another period does not answer a named gap", b["trace"]["items"][-1]["why_not_shown"], "the evidence already shows this gap")
    a, t = run("GRID", out((BANKS, "E1.1")))
    check("rule text without a statement is not a missing source", ([c[2] for c in cells(a)][3], [x["code"] for x in a["not_answered"]][-1]), ("not_interpreted", "not_interpreted"))
    check("its text is quoted", [x["sources"][0]["id"] for x in a["extracts"]], ["E2.1"])
    check("the partial status stays", a["status"], "partly_answered")
    a, t = run("OLD", out())
    check("no eligible rule text: not answered, no extract", (a["status"], a["refusal"]["code"], a["extracts"], cells(a)[0][2]), ("not_answered", "no_rule_text_supplied", [], "no_rule_text"))
    a, t = run("RAFT", out(("Banks that finance river ferries must have each ferry inspected for rust at least once every 14 months.", "E1.1")))
    check("the group as the question has it, condition included, is answered", (a["status"], a["not_answered"], [c for c in codes(a) if c.startswith("scope")]), ("answered", [], []))
    a, t = run("ALLB", out(("Banks that finance river ferries must have each ferry inspected for rust at least once every 14 months.", "E1.1")))
    check("the same claim is not an answer for all banks", (a["status"], cells(a)[0][2]), ("partly_answered", "scope_open"))

    print("a start date that is only assumed (C93)")
    a, t = run("ASSUMED", out(("Orchard loans of banks could not exceed 12 per cent of the bank's owned funds.", "E1.1")))
    check("the answer is partial, without a word from the model", (a["status"], "start_date_not_established" in a["status_reasons"]), ("partly_answered", True))
    check("the assumed day is named as an assumption", "2 November 2059" in t and "assumed" in t)

    print("notes of the model are proposals (C96)")
    line = "The liquid buffer of non-banking financial companies"
    a, t = run("BUF", out((BUF_OK, "E1.1"), not_answered=[line]))
    check("a line that a shown claim answers is dropped", (a["left_open_by_the_output"], a["status"], line in t), ([], "answered", False))
    a, t = run("BUF", out((BUF_OK, "E1.1"), not_answered=["The evidence does not state a buffer for non-banking financial companies."]))
    check("a sentence about what the sources lack is never shown", ("does not state a buffer" in t, a["status"]), (False, "answered"))
    a, t = run("BUF", out((BUF_OK, "E1.1"), not_answered=["The penalty for a late gondola"]))
    check("an open part is shown as the output's own, not as a gap of the sources", (a["not_answered"], a["left_open_by_the_output"], "does not show that the sources are silent" in t, a["status"]),
          ([], ["The penalty for a late gondola"], True, "partly_answered"))
    a, t = run("BUF", out((BUF_OK, "E1.1"), limits=["The rule may be different for small companies."]))
    check("a limit of the model is kept in the trace only", ("small companies" in t, a["trace"]["items"][-1]["why_not_shown"]), (False, "a limit written by the model is never shown"))

    print("reasons for leaving out (C94, C97)")
    x = "Non-banking financial companies had to hold a liquid buffer of at least 6.5 per cent of outstanding seed loans, except for guaranteed loans, " + "and to keep the ledger of outstanding seed loans, " * 20 + "at each close."
    a, t = run("BUF", out((x, "E1.1")))
    check("too long is a technical reason", (a["withheld"], "does not support" in t, "technical reason" in t), ({"mechanical": 1}, False, True))
    check("and never a gap in the sources", (a["refusal"]["code"], a["status"], [e["kind"] for e in a["extracts"]]), ("interpretation_unsuccessful", "not_answered", ["rule_text_for_asked_group"]))
    a, t = run("BUF", out((BUF_OK, "E1.1"), ("Non-banking financial companies had to hold a liquid buffer of at least 9.5 per cent of deposits, except for guaranteed loans.", "E1.1")))
    check("unsupported is told as such", (a["withheld"], "9.5" in t, "did not pass the comparison" in t, a["status"]), ({"unsupported": 1}, False, True, "partly_answered"))
    check("the trace keeps the text and the reason", (a["trace"]["items"][1]["text"].count("9.5"), a["trace"]["items"][1]["decision"]), (1, "unsupported"))
    long_ok = "Non-banking financial companies had to hold a liquid buffer of not less than 6.5 per cent of their outstanding seed loans at the close of each month, except for seed loans guaranteed by a State, and a company that fell short had to report the shortfall by the end of the ninth business day after the close of the month."
    a, t = run("BUF", out((long_ok[:240], "E1.1")), contract=C2.OLD_CONTRACT)
    check("a text cut by the r6 format: technical, and the full rule is quoted", (a["withheld"], a["status"], "ninth business day" in t, long_ok[:240] in t), ({"mechanical": 1}, "not_answered", True, False))
    a, t = run("BUF", out((long_ok, "E1.1")))
    check("a right sentence of 300 characters with its exception is shown whole", (len(long_ok) > 240, a["status"], long_ok in t), (True, "answered", True))

    a, t = run("KITE", out(("Banks had to deliver the glider return by the 15th day of the following month.", "E1.1"), ("Banks had to deliver the pilot roster in electronic form.", "E2.1")))
    check("the open part is named with the words of the question, not with the rejected statement", ([x["text"] for x in a["not_answered"]], "electronic form" in t.split("Rule text supplied")[0]), (
        ["The part of the question about \"pilot roster\": no statement on it passed the checks. This does not show that the circulars are silent."], False))
    print("outputs that cannot be read")
    for name, text, done, kind in (("cut at the token limit", '{"claims": [{"cites": ["E1.1"], "text": "Non-banking', "length", "output_truncated"), ("interrupted", "", "timeout", "output_interrupted"), ("not JSON", "I think so.", "stop", "invalid_json"),
                                   ("another schema", '{"claims": []}', "stop", "schema_violation"), ("empty", "", "stop", "invalid_json")):
        a, t = run("BUF", text, done)
        check(name, (a["status"], a["refusal"]["code"], [e["kind"] for e in a["extracts"]], a["trace"]["output"] == text, a["points"]), ("output_failed", kind, ["rule_text_for_asked_group"], True, []))
        check(f"{name}: not blamed on the evidence", ("says nothing about the circulars" in t, "do not support" in t), (True, False))
    a, t = run("OLD", "", "length")
    check("a failed output without eligible text quotes nothing", (a["status"], a["extracts"]), ("output_failed", []))

    print("the fallback is evidence, not an answer")
    a, t = run("BUF", out())
    check("an empty output with useful evidence", (a["status"], a["refusal"]["code"], a["extracts"][0]["text"] in t), ("not_answered", "interpretation_unsuccessful", True))
    check("it is told that it is no answer", "It was not turned into an answer" in t)
    a, t = run("OTHER", out(not_answered=["The buffer of non-banking financial companies is not stated."]))
    check("text for a kind of the asked group: for reference, with whom it is for", (a["status"], a["extracts"][0]["kind"], "For reference only" in t, "The circular is stated for housing finance companies (HFCs)." in t), ("not_answered", "reference", True, True))
    check("and the reason for the refusal is the group", a["refusal"]["code"], "no_text_for_asked_group")
    bad = "Housing finance companies had to hold a liquid buffer of at least 9.9 per cent of deposits."
    a, t = run("OTHER", out((bad, "E1.1")))
    check("a withheld claim does not come back through the extract", ("9.9" in t, "8.5 per cent" in t), (False, True))

    print("source defects, whatever the model writes")
    D = "12 (twenty) per cent"
    for name, output in (("no claim", out()), ("a claim that repeats the defective words", out(("Orchard loans of banks could not exceed 12 (twenty) per cent of the bank's owned funds.", "E1.1"))),
                         ("a claim about another sentence of the clause", out(("Banks had to list their orchard loans in the plantation register.", "E1.1"))), ("an output that cannot be read", "x")):
        a, t = run("DEF", output)
        check(name, (len(a["disputed_sources"]), D in t, "differ" in t, "not settled" in t), (1, True, True, True))
        check(f"{name}: the disputed words are never a statement", any(D in p["text"] or "12 per cent" in p["text"] for p in a["points"] + a["points_to_confirm"]), False)
    check("the refusal names the defect", run("DEF", out())[0]["refusal"]["code"], "source_defect")
    a, t = run("DEF", out(("Orchard loans of banks could not exceed 12 per cent of the bank's owned funds.", "E1.1")))
    check("half of the disputed words is no rule either", (a["points"] + a["points_to_confirm"], a["status"]), ([], "not_answered"))
    a, t = run("PAIR", out(("Orchard loans of banks could not exceed 12 per cent of the bank's owned funds.", "E1.1")))
    check("two sources that disagree are told apart from a defect", (len(a["conflicts"]), a["disputed_sources"], a["conflicts"][0]["basis"], "17 per cent" in t), (1, [], "evidence", True))
    check("and nothing is settled", (a["status"], a["points"], len(a["points_to_confirm"])), ("partly_answered", [], 1))

    print("facts from the records and their sources (C93, B09)")
    a, t = run("REL", out())
    want = ["TST/KL/2 (circular 910002) replaced TST/KL/1 (circular 910001) on 1 March 2052.",
            "TST/KL/3 (circular 910003) replaced TST/KL/2 (circular 910002). The records do not establish the date.",
            "TST/KL/5 (circular 910005) consolidated TST/KL/4 (circular 910004) on 1 February 2055. The records do not call this a replacement."]
    check("replacements and the consolidation, each with its own date", [f["text"] for f in a["record_facts"]][:3], want)
    check("each fact names its record", [[(p["kind"], p["id"], p["relationship_id"] is not None) for p in f["provenance"]] for f in a["record_facts"]][:3], [[("relationship_record", r, True)] for r in ("R1", "R2", "R3")])
    marks = [re.search(r"\[\d+\]", ln) is not None for ln in t.split("\n") if any(ln.startswith("- " + f["text"]) for f in a["record_facts"])]
    check("each fact shows a source in the text", (len(marks), all(marks)), (len(a["record_facts"]), True))
    check("the source list says what the record is", "Relationship record" in t and "Withdrawal record" in t)
    check("one question without a replacement leaves the answer partial", (a["status"], [x["code"] for x in a["not_answered"]]), ("partly_answered", ["no_replacement_in_records"]))
    b, _ = run("REL", out(("TST/KL/2 replaced TST/KL/1 on 1 March 2052.", "R1")))
    check("a claim that repeats a record is not told twice", (b["points"], b["trace"]["items"][0]["why_not_shown"]), ([], "the records already say this"))
    x = copy.deepcopy(F.loaded("REL"))
    x["generation_input"]["records"] = [r for r in x["generation_input"]["records"] if r["record_id"] != "R1"]
    ev = C2.Evidence2(*(x[k] for k in K))
    a = AB.build(ev, out(), "stop")
    check("a fact whose record is not in the input is not told", (want[0] in [f["text"] for f in a["record_facts"]], len(a["trace"]["facts_not_shown"])), (False, 1))

    print("every sentence that the program adds can be traced")
    for name in F.CASES:
        for output in (out(), "x"):
            a, t = run(name, output)
            loose = [f["text"] for f in a["record_facts"] if not f["provenance"]] + [x["text"] for x in a["limitations"] if x["code"] not in ("collection",) and not x["support"]] + \
                [x["text"] for x in a["not_answered"] if not x["support"]] + [c["text"] for c in a["conflicts"] if not c["sources"]] + [x["registry_id"] for x in a["disputed_sources"] if not x["sources"]]
            if loose:
                check(f"{name}: a statement without support", loose, [])
            numbers = {int(n) for n in re.findall(r"\[(\d+)\]", re.sub(r'"[^"]*"', "", t))}
            listed = {int(n) for n in re.findall(r"(?m)^\[(\d+)\] ", t)}
            if numbers != listed:
                check(f"{name}: marks and list of sources differ", numbers, listed)
            if re.search(r"\b[ERW]\d+(\.\d+)?\b|as_of|compare_|not_interpreted|https?:", re.sub(r"rel:\S+", "", t)):
                check(f"{name}: an internal name in the text", re.findall(r"\b[ERW]\d+(?:\.\d+)?\b|as_of|compare_|not_interpreted|https?:", t), [])
            dup = [x["text"] for x in a["limitations"]] + [x["text"] for x in a["not_answered"]]
            if len(dup) != len(set(dup)):
                check(f"{name}: a limit told twice", dup, sorted(set(dup)))
    check("all invented cases", True)
    return failures


if __name__ == "__main__":
    f = main()
    print(f"\n{'FAILED: ' + str(len(f)) if f else 'all passed'}")
    sys.exit(1 if f else 0)
