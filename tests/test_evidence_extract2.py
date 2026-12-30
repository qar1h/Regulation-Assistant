"""S8-C: quoted evidence for every part and period of a question (C112, `src/generate/evidence_extract2.py`). Invented cases on subjects of
their own, and the saved inputs of P03 version 2. No model.

    python -m tests.test_evidence_extract2
"""
import copy
import json

from src.generate import case_loader as CL
from src.generate import claim_check4 as C4
from src.generate import evidence_extract as EX1
from src.generate import evidence_extract2 as EX
from tests.loader_fixtures import circular, question, use
from tests.r7_fixtures import A1, BANK, CASES, HFC, NBFC, _case, _p, group, scope

K = ("generation_input", "scope_labels", "relation_labels", "record_names")
FIRST, SECOND = {"first": "2061-03-01", "last": "2061-03-31"}, {"first": "2061-09-01", "last": "2061-09-30"}
NB, HF, BK = group("nbfc", "non-banking financial companies"), group("hfc", "housing finance companies"), group("bank", "banks")
one = lambda: [use("first_period")]
two = lambda: [use("second_period")]
BEES = "The company shall keep an apiary reserve of {} per cent of its honey advances."
HIVE = "The company shall have its hives surveyed every {} weeks by a sworn beekeeper."
SEAL = "The company shall send the wax seal ledger to the Orchard Registry within {} days."


def both(first, second, app=NBFC):
    """A comparison: one circular for each period, with the given (clause, text) pairs."""
    return [circular(issued="2059-11-02", applicability=app, passages=[_p(f"a{i}", f"{i + 2}.", t, end="2061-07-01", uses=u or one(), head=h) for i, (h, t, u) in enumerate(first)]),
            circular("c2", 910002, "2061-06-02", app, [_p(f"b{i}", f"{i + 2}.", t, "2061-07-01", uses=u or two(), head=h) for i, (h, t, u) in enumerate(second)])]


def q2(text, groups=(NB,)):
    return question(text, "comparison", None, FIRST, SECOND, list(groups))


FOUR = "How did the apiary reserve, the hive survey and the time for sending the wax seal ledger of non-banking financial companies differ between March 2061 and September 2061?"


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))

    def run(case, segs=None, **k):
        x = CL.build(case)
        ev = C4.C2.Evidence2(*(x[i] for i in K))
        return ev, EX.select(ev, segs or list(ev.segments), **{"forced": list(ev.segments), **k})
    ids = lambda r: [x["sources"][0]["id"] for x in r["extracts"]]
    cells = lambda r: [(c["part_text"], c["segment_id"].split("[")[0], c["state"]) for c in r["coverage"]]
    text_of = lambda ev, i: ev.sources[i]["text"]

    def sound(ev, r):
        """What must hold for every selection."""
        out = []
        for x in r["extracts"]:
            s = ev.sources[x["sources"][0]["id"]]
            out += ["not the stored text"] * (x["text"] not in s["text"]) + ["counts as an answer"] * (x["supports_an_answer"] is not False)
            for seg in x["periods"]:
                p = ev.segments[seg]
                out += ["not valid for the period"] * (s["validity"]["valid_from"] > p["first"] or (s["validity"]["valid_until"] or "9999") <= p["last"])
            out += ["not rule text"] * (s["role"] not in EX.RULE_ROLES)
        out += ["over the bounds"] * (len(r["extracts"]) > r["bounds"]["max_extracts"] or sum(x["characters"] for x in r["extracts"]) > r["bounds"]["max_characters"])
        shown = {x["text"] for x in r["extracts"]}
        out += [f"{c['part_text']}: said to be quoted and is not" for c in r["coverage"] if c["state"] == "quoted" and not any(text_of(ev, s["id"]) in shown or any(t in text_of(ev, s["id"]) for t in shown) for s in c["sources"])]
        return out

    print("the parts of a question")
    parts = lambda case: [(p["text"], sorted(p["words"])) for p in EX.question_parts(run(case)[0])]
    first3 = [("Apiary reserve", BEES.format(4), None), ("Hive survey", HIVE.format(6), None), ("Wax seal ledger", SEAL.format(20), None)]
    second3 = [("Apiary reserve", BEES.format(7), None), ("Hive survey", HIVE.format(3), None), ("Wax seal ledger", SEAL.format(12), None)]
    whole = _case(q2(FOUR), both(first3, second3))
    check("commas and 'and' cut, the asking words, dates and groups do not count", parts(whole), [("apiary reserve", ["apiary", "reserve"]), ("hive survey", ["hive", "survey"]), ("time for sending the wax seal ledger", ["ledger", "seal", "sending"])])
    simple = _case(question("What apiary reserve did non-banking financial companies have to keep on 20 May 2061?", date=A1, groups=[NB]), [circular(issued="2059-11-02", applicability=NBFC, passages=[_p("p4", "4.", BEES.format(4), head="Apiary reserve")])])
    check("a question about one thing has one part", parts(simple), [("apiary reserve", ["apiary", "reserve"])])
    hint = _case(question("On 20 May 2061, what was the wax seal ledger of non-banking financial companies and what was the time limit?", date=A1, groups=[NB]), [circular(issued="2059-11-02", applicability=NBFC, passages=[_p("p4", "4.", SEAL.format(9), head="Ledger")])])
    check("a part made of common words is about the thing before it", parts(hint), [("seal ledger", ["ledger", "seal"]), ("time limit", ["ledger", "seal"])])
    cond = scope("This Order applies to banks that finance river ferries and ferry docks.", ("bank", "banks", "that finance river ferries and ferry docks"))
    who = _case(question("On 20 May 2061, what ferry ballast did banks that finance river ferries and ferry docks have to carry?", date=A1, groups=[BK]), [circular(issued="2059-11-02", applicability=cond, passages=[_p("p4", "4.", "The bank shall see that each ferry carries ballast of 9 tonnes.", head="Ferry ballast")])])
    check("the condition of a group is no part, and its words count elsewhere", parts(who), [("ferry ballast", ["ballast", "ferry"])])

    print("a comparison of three things")
    ev, r = run(whole)
    check("every part has its text for both periods", (len(r["extracts"]), {c[2] for c in cells(r)}, len(cells(r)), sound(ev, r)), (6, {"quoted"}, 6, []))
    check("the order is part by part, first period before second", [text_of(ev, i).split(". ", 1)[1] for i in ids(r)], [t for a, b in zip(first3, second3) for t in (a[1], b[1])])
    old = EX1.select(ev, list(ev.segments))
    check("the first module quoted none or some of them, and named the rest in the trace only", (len(old["extracts"]) < 6, [x["why"] for x in old["left_out"]] != []), (True, True))
    ev, r = run(whole, max_extracts=4)
    lost = [c for c in r["coverage"] if c["state"] == "not_quoted"]
    check("with room for four, two parts are whole and the third is named", ([c[2] for c in cells(r)], {c["part_text"] for c in lost}, all(c["sources"] and c["why"] for c in lost), sound(ev, r)),
          (["quoted"] * 4 + ["not_quoted"] * 2, {"time for sending the wax seal ledger"}, True, []))
    check("... and each unquoted passage is listed", sorted(x["sources"][0]["id"] for x in r["not_quoted"]), sorted(s["id"] for c in lost for s in c["sources"]))
    ev, r = run(whole, max_characters=200)
    check("a passage is never shortened to fit", (sound(ev, r), any("too long" in (c["why"] or "") for c in r["coverage"])), ([], True))

    print("missing evidence")
    ev, r = run(_case(q2(FOUR), both(first3, second3[:2])))
    check("a part without text in one period is told", cells(r)[-2:], [("time for sending the wax seal ledger", "compare_from", "quoted"), ("time for sending the wax seal ledger", "compare_to", "few_words")])
    check("... with what is supplied for that period", [s["id"][:1] for s in r["coverage"][-1]["sources"]], ["E", "E"])
    ev, r = run(_case(q2(FOUR), both(first3, [("Apiary reserve", BEES.format(7), [use("second_period", "background")])])))
    check("background text never stands in for rule text", ({c[2] for c in cells(r) if c[1] == "compare_to"}, sound(ev, r), any(x["why"] == "background text only" for x in r["left_out"])), ({"no_text"}, [], True))
    ev, r = run(_case(question("On 20 May 2061, what was the kelp tariff of non-banking financial companies and their apiary reserve?", date=A1, groups=[NB]), simple["circulars"]))
    check("a part that no text speaks of is told as such", [(c[0], c[2]) for c in cells(r)], [("kelp tariff", "few_words"), ("apiary reserve", "quoted")])
    stranger = _case(question("What did non-banking financial companies have to do on 20 May 2061?", date=A1, groups=[NB]), simple["circulars"])
    ev, r = run(stranger)
    check("a question without a subject gets no quotation, and is told what is supplied", (r["extracts"], [c[2] for c in cells(r)], len(r["few_words"])), ([], ["few_words"], 1))

    print("groups")
    ask = question("On 20 May 2061, what apiary reserve and what hive survey applied to non-banking financial companies and housing finance companies?", date=A1, groups=[NB, HF])
    apart = lambda app, n, m, i: [_p(f"{i}1", "2.", BEES.format(n), head="Apiary reserve"), _p(f"{i}2", "3.", HIVE.format(m), head="Hive survey")]
    ev, r = run(_case(ask, [circular(issued="2059-11-02", applicability=NBFC, passages=apart(NBFC, 4, 6, "a")), circular("c2", 910002, "2059-11-03", HFC, apart(HFC, 9, 2, "b"))]))
    check("each group has its own text for each part", ([(c["part_text"], c["group"], ev.sources[c["sources"][0]["id"]]["document_id"], c["state"]) for c in r["coverage"]], sound(ev, r)),
          ([("apiary reserve", "NBFCs", 910001, "quoted"), ("apiary reserve", "housing finance companies (HFCs)", 910002, "quoted"), ("hive survey", "NBFCs", 910001, "quoted"),
            ("hive survey", "housing finance companies (HFCs)", 910002, "quoted")], []))
    ev, r = run(_case(question(ask["text"].replace("non-banking financial companies and housing finance companies", "non-banking financial companies"), date=A1, groups=[NB]), [circular(issued="2059-11-02", applicability=HFC, passages=apart(HFC, 9, 2, "b"))]))
    check("a text for a kind of the asked group is quoted for reference only", ({x["kind"] for x in r["extracts"]}, {y["code"] for x in r["extracts"] for y in x["reasons"]}), ({"reference"}, {"scope_not_shown"}))
    ev, r = run(_case(question("On 20 May 2061, what apiary reserve and what hive survey applied to housing finance companies?", date=A1, groups=[HF]), [circular(issued="2059-11-02", applicability=BANK, passages=apart(BANK, 9, 2, "b"))]))
    check("a text for another group is never quoted, and the reader is told why", (r["extracts"], {c[2] for c in cells(r)}), ([], {"not_for_group"}))

    print("the same words, disagreement and defects")
    ev, r = run(_case(q2(FOUR), both(first3, [("Apiary reserve", BEES.format(4), None), *second3[1:]])))
    c = [c for c in r["coverage"] if c["state"] == "same_words_quoted"]
    check("the same words in the second period are told, not left out", (len(c), c and c[0]["segment_id"], "the same words" in (c and c[0]["why"] or ""), sound(ev, r)), (1, "compare_to[0]", True, []))
    x = CL.build(CASES["PAIR"])
    ev = C4.C2.Evidence2(*(x[i] for i in K))
    r = EX.select(ev, list(ev.segments), forced=list(ev.segments))
    check("both sides of a disagreement are quoted", (ids(r), {y["code"] for x in r["extracts"] for y in x["reasons"]}), (["E1.1", "E2.1"], {"another_figure"}))
    x = CL.build(CASES["DEF"])
    ev = C4.C2.Evidence2(*(x[i] for i in K))
    r = EX.select(ev, list(ev.segments), forced=list(ev.segments))
    check("a defective text keeps its warning", [(x["kind"], bool(x["warnings"])) for x in r["extracts"]], [("defective_text", True)])

    print("beside checked statements")
    ev = run(whole)[0]
    told = [{"text": "The apiary reserve was 4 per cent of honey advances.", "segments": {"compare_from[0]"}, "groups": ["nbfc"], "cites": ["E1.1"]}]
    r = EX.select(ev, list(ev.segments), told=told)
    st = {(c["part_text"], c["segment_id"]): c["state"] for c in r["coverage"]}
    check("what a statement tells is not quoted again; the rest is", (st["apiary reserve", "compare_from[0]"], [v for k, v in st.items() if k != ("apiary reserve", "compare_from[0]")], "E1.1" in ids(r)), ("told_by_a_statement", ["quoted"] * 5, False))
    r = EX.select(ev, ["compare_to[0]"], told=told)
    check("only the wanted period", {c["segment_id"] for c in r["coverage"]}, {"compare_to[0]"})

    print("what was right before stays right")
    diff = []
    for name in CASES:
        x = CL.build(CASES[name])
        ev = C4.C2.Evidence2(*(x[i] for i in K))
        a, b = EX.EX.select(ev, list(ev.segments)), EX.select(ev, list(ev.segments), forced=list(ev.segments))
        gone = {(x["text"], x["kind"]) for x in a["extracts"]} - {(x["text"], x["kind"]) for x in b["extracts"]}
        if gone or sound(ev, b):
            diff.append((name, gone, sound(ev, b)))
    check(f"every quotation of the first module is still there ({len(CASES)} invented cases)", diff, [])

    print("P03 version 2, from its saved input (regression, C112)")
    given = json.load(open("data/benchmark/s8b/r7.3/runs/4B-R73-P03_request.json", encoding="utf-8"))["evidence"]
    before = copy.deepcopy(given)
    ev = C4.C2.Evidence2(*(given[k] for k in K))
    r = EX.select(ev, list(ev.segments), forced=list(ev.segments))
    check("every rule text of both periods is quoted; the background text is not", (sorted(ids(r)), sound(ev, r)), (sorted(c for c, s in ev.sources.items() if s["role"] in EX.RULE_ROLES), []))
    check("the first module quoted two of the four", len(EX1.select(ev, list(ev.segments))["extracts"]), 2)
    check("the input is not changed", given == before)
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
