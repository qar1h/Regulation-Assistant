"""Revision 2 of the generation component (S9): the eighth outcome, and when the model is not asked. Real entries and invented cases. No model.

    python -m tests.test_component2
"""
import inspect
import json

from src.generate import case_loader as CL
from src.generate import component as C1
from src.generate import component2 as C2
from src.generate import evidence_v3 as E3
from src.generate import record_names as RN
from tests.r7_fixtures import CASES
from tests.rig_v4 import Rig

G = C2.Generation
out = lambda claims=(): json.dumps({"claims": [{"cites": c, "text": t} for t, c in claims], "conflicts": [], "limits": [], "not_answered": []})
done = lambda text: G("completed", text, "stop")
KEYS = ("generation_input", "scope_labels", "relation_labels", "record_names")


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))
    rig = Rig()
    known, names = E3.registries(), RN.catalogue()
    text_of = lambda u: rig.data.units_by_id[u].text
    prep = lambda b: C2.prepare(b, rig.registry, known, names, text_of)
    case = lambda n: C2.from_input({k: CL.build(CASES[n])[k] for k in KEYS})

    print("the outcomes")
    check("there are eight, and they are those of S8-C", (len(C2.OUTCOMES), C2.OUTCOMES, "no_usable_statement" in C2.OUTCOMES), (8, C1.OUTCOMES, True))
    p = case("RAFT")
    cite = p["can_cite"][0]
    r = C2.conclude(p, done(out([("The bank shall have each ferry inspected for rust at least once every 41 months.", [cite])])))
    check("a wrong statement: no usable statement, a technical result, and nothing is said about the circulars", (r["outcome"], r["kind"], r["says_something_about_the_circulars"], "41 months" in r["text"], r["skipped"]), ("no_usable_statement", "technical", False, False, None))
    check("the quotations stay, as quotations, and do not raise the status", (bool(r["answer"]["extracts"]), {x["written_by"] for x in r["sentences"] if x["text"] in {e["text"] for e in r["answer"]["extracts"]}}), (True, {"source"}))
    r = C2.conclude(p, done(out()))
    check("an empty but well-formed output is the same outcome", r["outcome"], "no_usable_statement")

    print("a skipped question")
    p = case("OLD")
    check("the old case still has a record that may be cited, or it is skipped with a reason", p["skip"] is None or p["skip"]["code"] in C2.SKIP)
    b = rig.ask("What was the liquidity rule for NBFCs on 1 January 1950?", "11422::docu-0")["b7"]
    p = prep(b)
    check("no text, and only records of circulars that were not yet valid: skipped, with the reason and what was counted", (p["skip"]["code"], p["skip"]["checked"]), ("no_admissible_evidence", {"texts": 0, "relationship_and_withdrawal_records": [], "may_be_cited": 10}))
    r = C2.conclude(p, C2.not_asked(p))
    check("it is an evidence outcome, no model was called, and it counts", (r["outcome"], r["trace"]["model_called"], r["skipped"]["code"], r["skipped"]["counts_in_the_denominators"]), ("insufficient_evidence", False, "no_admissible_evidence", True))
    for name, f in (("a generation for a skipped question", lambda: C2.conclude(p, done(out()))), ("no generation for a question that must be asked", lambda: C2.conclude(case("RAFT"), G("not_called")))):
        try:
            f()
            ok = False
        except C2.CheckFailed:
            ok = True
        check(f"{name} is refused", ok)

    print("records are evidence")
    o = rig.ask("Which circular replaced RBI/2022-23/111?", "11422::docu-0")
    p = prep(o["b7"] if "b7" in o else o["b5"])
    gi = p["evidence"]["generation_input"]
    check("a relationship question without any text is asked", (len(gi["evidence"]), p["skip"], any("relationship_id" in x for x in gi["records"])), (0, None, True))

    print("what is no reason to skip")
    for name, q, about in (("a circular whose time is not settled", "What liquidity support could non-banking financial companies get from the special purpose vehicle on 1 November 2009?", "4845::docu-0"),
                           ("a question with one part far from the texts", "What relaxation of the minimum holding period applied on 15 September 2019, and what is the price of tea?", "11422::docu-0"),
                           ("a text that has nothing to do with the question", "What is the boiling point of water on 15 September 2019?", "11422::docu-0")):
        check(name, prep(rig.ask(q, about)["b7"])["skip"], None)
    check("a group that no text covers, and a defective source", [case(n)["skip"] is None or case(n)["skip"]["code"] for n in ("OTHER", "DEF")], [True, True])
    src = inspect.getsource(C2._skip)
    check("the rule reads no score, no rank and no label", [w for w in ("score", "rank", "scope", "similar", "conflict", "temporary", "sufficien") if w in src], [])
    check("every reason that must not be used is written down", {"low_similarity", "incomplete_evidence", "only_one_part_answerable", "uncertain_applicability", "conflicting_evidence"} <= set(C2.NOT_A_REASON))

    print("questions that are not searched")
    for q, code, why in (("What was the liquidity rule for NBFCs?", "needs_clarification", "clarification_required"), ("", "invalid_input", "clarification_required"),
                         ("What is the liquidity rule for NBFCs on 1 January 2027?", "period_not_covered", "period_not_covered"), ("How has the holding period for NBFCs evolved?", "no_date_given", "no_date_given")):
        r = C2.unsupported(rig.ask(q, "11422::docu-0")["s5"])
        check(repr(q), (r["outcome"], r["code"], r["skipped"]["code"], r["skipped"]["counts_in_the_denominators"], r["trace"]["versions"]["component"]), ("unsupported_question", code, why, True, C2.COMPONENT_VERSION))
    check("a searched question is not one of them", C2.unsupported(o["s5"]), None)
    for r in (C2.failed("retrieval", OSError("x")), C2.interrupted("paging")):
        check(f"{r['outcome']}: nothing about the circulars, no skip reason", (r["kind"], r["says_something_about_the_circulars"], r["skipped"]), ("technical", False, None))

    print("the frozen component")
    check("S8-C is what it was", (C1.COMPONENT_VERSION, C1.AB6.__name__, "skip" in C1.from_input({k: CL.build(CASES["RAFT"])[k] for k in KEYS})), ("s8c-generation-1", "src.generate.answer_build6", False))
    a, b = C1.from_input({k: CL.build(CASES["RAFT"])[k] for k in KEYS})["request"], case("RAFT")["request"]
    check("a question without any of the new facts gives the same request to the letter", a == b)
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
