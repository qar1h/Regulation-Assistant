"""S8-B: verbatim extracts (`src/generate/evidence_extract.py`). No model is loaded.

    python -m tests.test_evidence_extract
"""
import copy
import json
import sys

from src.generate import case_loader as CL
from src.generate import claim_check2 as C2
from src.generate import evidence_extract as EX
from src.generate import model_view5 as V5
from tests import r7_fixtures as F
from tests.loader_fixtures import circular, question, use

K = ("generation_input", "scope_labels", "relation_labels", "record_names")


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:700] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)

    def pick(name, segs=None, **k):
        ev = F.evidence(name)
        return ev, EX.select(ev, segs or list(ev.segments), **k)
    kinds = lambda r: [(x["sources"][0]["id"], x["kind"]) for x in r["extracts"]]
    codes = lambda r, i=0: [y["code"] for y in r["extracts"][i]["reasons"]]

    print("what may be shown")
    ev, r = pick("BUF")
    x = r["extracts"][0]
    check("a rule for the asked group with an established start", (kinds(r), x["reasons"]), ([("E1.1", "rule_text_for_asked_group")], []))
    check("the text is the passage, character for character", x["text"], ev.sources["E1.1"]["text"])
    check("it names source, clause, period and dates", (x["sources"][0]["reference"], x["sources"][0]["clause"], x["periods"], x["dates"]["valid_from"], x["dates"]["start_established"]),
          (ev.sources["E1.1"]["rbi_ref"] or ev.sources["E1.1"]["dept_ref"], "4. Liquid buffer", ["as_of[0]"], "2060-01-01", True))
    check("it says whom the circular covers, in its own words", x["applicability"]["statement"], "This Order applies to non-banking financial companies.")
    check("it is never support for an answer", x["supports_an_answer"], False)
    x = CL.build(F._case(question("What liquid buffer did housing finance companies have to hold on 20 May 2061?", date=F.A1, groups=[F.group("hfc", "housing finance companies")]),
                         [circular(issued="2059-11-02", applicability=F.BANK, passages=[F._p("p4", "4.", "A bank shall hold a liquid buffer of not less than 8.5 per cent of its deposits.", head="Liquid buffer")])]))
    ev = C2.Evidence2(*(x[k] for k in K))
    r = EX.select(ev, list(ev.segments))
    check("a rule for another group is not shown", (kinds(r), r["left_out"]), ([], [{"source": "E1.1", "why": "stated for another group"}]))
    r = pick("OTHER")[1]
    check("a rule for a kind of the asked group is shown for reference, with whom it is for", (kinds(r), r["extracts"][0]["reasons"][0]["text"]), (
        [("E1.1", "reference")], "The circular is stated for housing finance companies (HFCs). It is not shown to cover NBFCs as asked."))
    check("an ended text is not shown", (kinds(pick("OLD")[1]), pick("OLD")[1]["left_out"]), ([], [{"source": "E1.1", "why": "background text only"}]))
    ev, r = pick("TWO")
    check("another duty of the same circular is shown only if it shares the words of the question", kinds(r), [("E1.1", "rule_text_for_asked_group")])
    check("relevance is told as shared words and nothing more", r["extracts"][0]["relevance"]["means"], "shared words only; it does not show that the passage answers the question")

    lamp = copy.deepcopy(F.CASES["LAMP"])
    lamp["question"] = question("On 20 May 2061, how often did housing finance companies have to renew the lantern permit?", date=F.A1, groups=[F.group("hfc", "housing finance companies")])
    x = CL.build(lamp)
    ev = C2.Evidence2(*(x[k] for k in K))
    r = EX.select(ev, list(ev.segments))
    check("a clause that sets the asked group apart is not shown", (kinds(r), r["left_out"]), ([("E2.1", "rule_text_for_asked_group")], [{"source": "E1.1", "why": "stated for another group"}]))
    lamp["circulars"][0]["passages"].pop()
    x = CL.build(lamp)
    v = V5.render(*(x[k] for k in K))
    check("and it does not count as rule text for that group", (V5.coverage(C2.Evidence2(*(x[k] for k in K)), "as_of[0]")[0][1], V5.check(v, *(x[k] for k in K))), ("not_shown", []))

    print("only for reference")
    check("an assumed start date", codes(pick("ASSUMED")[1]), ["start_date_not_established"])
    check("a circular for a part of the group", codes(pick("ALLB")[1]), ["scope_not_shown"])
    check("the same circular when the question names that part", kinds(pick("RAFT")[1]), [("E1.1", "rule_text_for_asked_group")])
    check("a circular that does not say whom it covers", codes(pick("OPEN")[1]), ["scope_not_shown"])
    ev, r = pick("PAIR")
    check("two texts that disagree are both shown, both with that reason", (kinds(r), [codes(r, i) for i in (0, 1)]), ([("E1.1", "reference"), ("E2.1", "reference")], [["another_figure"]] * 2))
    c = json.load(open("data/benchmark/s8b/r6/inputs.json", encoding="utf-8"))["cases"]["B03"]
    b3 = C2.Evidence2(*(c[k] for k in K))
    check("two paragraph numbers are no disagreement (B03: '... gold jewellery 19.' and '... 18.')", EX.other_figures(b3), {})
    r = pick("DEF")[1]
    check("a defective text is shown as defective", (kinds(r), codes(r), r["extracts"][0]["warnings"] != []), ([("E1.1", "defective_text")], ["known_defect"], True))

    print("periods")
    ev, r = pick("GRID")
    check("each period has its own text", [(x["sources"][0]["id"], x["periods"]) for x in r["extracts"]], [("E1.1", ["compare_from[0]"]), ("E2.1", ["compare_to[0]"])])
    check("only the periods asked for", kinds(pick("GRID", ["compare_to[0]"])[1]), [("E2.1", "rule_text_for_asked_group")])

    print("defence against evidence that must not be there")

    def broken(name, change):
        x = copy.deepcopy(F.loaded(name))
        ev = C2.Evidence2(*(x[k] for k in K))
        change(ev.sources["E1.1"])
        return EX.select(ev, list(ev.segments))
    early = lambda s: s["validity"].update(valid_from="2061-05-21")
    late = lambda s: s["validity"].update(valid_until="2061-05-20")
    none = lambda s: s["validity"].update(valid_from=None)
    young = lambda s: (s.update(mutable=True), s.update(text_as_of=["2062-01-01"]))
    for name, change, why in (("not yet valid", early, "not valid for the whole period"), ("ended", late, "not valid for the whole period"), ("no date", none, "not valid for the whole period"),
                              ("revised after the period", young, "the text held is younger than the period")):
        r = broken("BUF", change)
        check(name, (r["extracts"], r["left_out"][0]["why"]), ([], why))

    print("bounds")
    long_ = "The company shall hold a liquid buffer. " + "It shall record every liquid buffer in the buffer ledger of the company. " * 60
    case = F._case(question("What liquid buffer did non-banking financial companies have to hold on 20 May 2061?", date=F.A1, groups=[F.group("nbfc", "non-banking financial companies")]),
                   [circular(issued="2059-11-02", applicability=F.NBFC, passages=[F._p(f"p{i}", f"{i}.", f"Item {i}. " + (long_ if i in (2, 3) else "The company shall hold a liquid buffer."), head="Liquid buffer") for i in range(1, 8)])])
    x = CL.build(case)
    ev = C2.Evidence2(*(x[k] for k in K))
    r = EX.select(ev, list(ev.segments))
    check("at most four texts and 6,000 characters", (len(r["extracts"]) <= 4, sum(len(x["text"]) for x in r["extracts"]) <= 6000), (True, True))
    check("no text is cut", all(x["text"] == ev.sources[x["sources"][0]["id"]]["text"] for x in r["extracts"]))
    check("what does not fit is named with its clause and length", (len(r["extracts"]) + len(r["not_quoted"]), all(x["sources"][0]["clause"] and x["characters"] for x in r["not_quoted"])), (7, True))
    r = EX.select(ev, list(ev.segments), max_characters=100)
    check("a text longer than the bound is named, never shortened", ([x["text"] for x in r["extracts"] if len(x["text"]) > 100], len(r["not_quoted"]) > 0), ([], True))
    check("the same input gives the same choice", EX.select(ev, list(ev.segments)), EX.select(ev, list(ev.segments)))

    print("the saved inputs: every extract is an exact stretch of a supplied, eligible passage")
    n = bad = 0
    for f in ("r6/inputs.json", "r6/acceptance_inputs.json"):
        for cid, c in json.load(open(f"data/benchmark/s8b/{f}", encoding="utf-8"))["cases"].items():
            ev = C2.Evidence2(*(c[k] for k in K))
            texts = {s["citation_id"]: e for e in c["generation_input"]["evidence"] for s in e["sources"]}
            for x in EX.select(ev, list(ev.segments))["extracts"]:
                n += 1
                e = texts[x["sources"][0]["id"]]
                a, b = x["text_span"]
                bad += e["text"][a:b] != x["text"] or e["role"] not in EX.RULE_ROLES or (x["kind"] == "rule_text_for_asked_group" and bool(x["reasons"]))
    print(f"   {n} extracts")
    check("none is altered, none has another role", (n > 0, bad), (True, 0))
    return failures


if __name__ == "__main__":
    f = main()
    print(f"\n{'FAILED: ' + str(len(f)) if f else 'all passed'}")
    sys.exit(1 if f else 0)
