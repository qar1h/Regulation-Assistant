"""S8-C: revision 6 of the answer construction (`src/generate/answer_build6.py`), on invented outputs and on saved responses. No model.

    python -m tests.test_answer_build6
"""
import glob
import json

from src.generate import answer_build5 as AB5
from src.generate import answer_build6 as AB6
from src.generate import case_loader as CL
from src.generate import claim_check4 as C4
from src.generate import status_layer as ST6
from tests.r7_fixtures import CASES
from tests.test_evidence_extract2 import BEES, FOUR, HIVE, NB, NBFC, SEAL, A1, _case, _p, both, circular, q2, question

K = ("generation_input", "scope_labels", "relation_labels", "record_names")
SAME = ("status", "status_reasons", "completeness", "semantic_support", "refusal", "record_facts", "points", "points_to_confirm", "cells", "conflicts", "disputed_sources", "not_answered",
        "left_open_by_the_output", "limitations", "withheld", "temporal_certainty")
out = lambda claims=(), open_=(), conflicts=(): json.dumps({"claims": [{"cites": c, "text": t} for t, c in claims], "conflicts": list(conflicts), "limits": [], "not_answered": list(open_)})


def _ev(case):
    x = CL.build(case)
    return C4.C2.Evidence2(*(x[i] for i in K))


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))
    ids = lambda a: [x["sources"][0]["id"] for x in a["extracts"]]

    print("nothing but the quotations changed: every saved response of r7.1 and r7.3")
    n = other = lost = 0
    for path in sorted(glob.glob("data/benchmark/s8b/r7.[13]*/runs/*_response.json") + glob.glob("data/benchmark/s8b/r7.1/pilot*/*_response.json")):
        rs, rq = json.load(open(path, encoding="utf-8")), json.load(open(path.replace("_response", "_request"), encoding="utf-8"))
        ev = C4.C2.Evidence2(*(rq["evidence"][k] for k in K))
        a, b = AB5.build(ev, rs["text"], rs["done_reason"]), AB6.build(ev, rs["text"], rs["done_reason"])
        n += 1
        other += any(a[k] != b[k] for k in SAME) or [i["text"] for i in a["trace"]["items"] if i["shown"]] != [i["text"] for i in b["trace"]["items"] if i["shown"]]
        lost += bool({x["text"] for x in a["extracts"]} - {x["text"] for x in b["extracts"]})
    check(f"claims, gaps, limits, status and reasons are those of r7.3 ({n} responses)", (n > 9, other), (True, 0))
    check("no quotation of r7.3 is lost", lost, 0)
    check("r7.3 itself is not touched: it still uses its own extract module", (AB5.EX.EXTRACT_VERSION, AB5.AB2.EX is AB5.EX, "select" in vars(AB5.EX)), ("s8-evidence-extract-1", True, True))

    print("P03 version 2, from its saved records (regression, C112)")
    rq, rs, was = (json.load(open(f"data/benchmark/s8b/r7.3/runs/4B-R73-P03_{x}.json", encoding="utf-8")) for x in ("request", "response", "answer"))
    ev = C4.C2.Evidence2(*(rq["evidence"][k] for k in K))
    a = AB6.build(ev, rs["text"], rs["done_reason"])
    rule = [c for c, s in ev.sources.items() if s["role"] in AB6.EX2.RULE_ROLES]
    check("the status is the one recorded: a quotation does not raise it", (a["status"], a["refusal"]), (was["answer"]["status"], was["answer"]["refusal"]))
    check("every part has a quotation in every period", (sorted(ids(a)), {c["state"] for c in a["coverage"]}, len(a["coverage"])), (sorted(rule), {"quoted"}, 4))
    check("... of which the recorded answer had two", len(was["answer"]["extracts"]), 2)
    check("a circular that a quotation names and that is not held is told at the quotation", [(x["sources"][0]["id"], len(x["names_texts_not_supplied"])) for x in a["extracts"] if x["names_texts_not_supplied"]],
          [(c, 1) for c in rule if any(r["role"] in AB6.AB.MISSING and d == r["document_id"] for _, d in ev.named(ev.sources[c]["text"]) for r in rq["evidence"]["generation_input"]["records"] if "role" in r)])
    t = AB6.render_text(a)
    check("the reader sees each text, character for character", all(ev.sources[c]["text"] in t for c in rule))
    check("... and nothing of what was withheld", [i["text"] for i in a["trace"]["items"] if i["field"] == "claims" and i["text"] in t], [])

    print("when evidence is quoted")
    ev = _ev(_case(q2(FOUR), both([("Apiary reserve", BEES.format(4), None), ("Hive survey", HIVE.format(6), None), ("Wax seal ledger", SEAL.format(20), None)],
                                  [("Apiary reserve", BEES.format(7), None), ("Hive survey", HIVE.format(3), None), ("Wax seal ledger", SEAL.format(12), None)])))
    a = AB6.build(ev, out(), "stop")
    check("no statement at all: the whole question", (a["status"], a["refusal"]["code"], len(a["extracts"]), {c["state"] for c in a["coverage"]}), ("not_answered", "interpretation_unsuccessful", 6, {"quoted"}))
    for text, done, kind in (("{\"claims\": [", "length", "output_truncated"), ("no json", "stop", "invalid_json"), ("{\"claims\": []}", "stop", "schema_violation"), ("", None, "output_interrupted")):
        a = AB6.build(ev, text, done)
        check(f"{kind}: a failed output, with the whole question quoted", (a["status"], a["refusal"]["code"], len(a["extracts"]), "says nothing about the circulars" in a["refusal"]["text"]), ("output_failed", kind, 6, True))
    good = ("In March 2061 a non-banking financial company had to keep an apiary reserve of 4 per cent of its honey advances.", ["E1.1"])
    doc = {s["document_id"]: [c for c, x in ev.sources.items() if x["document_id"] == s["document_id"]] for s in ev.sources.values()}
    first = next(c for c in ev.sources if "4 per cent" in ev.sources[c]["text"])
    a = AB6.build(ev, out([(good[0], [first])]), "stop")
    check("one statement for one part of one period: the other period is quoted whole", (a["status"], len(a["points"]), {c["period"] for c in a["coverage"]}, sorted(c["state"] for c in a["coverage"])), ("partly_answered", 1, {"September 2061"}, ["quoted"] * 3))
    both_ = [(good[0], [first]), ("In September 2061 a non-banking financial company had to keep an apiary reserve of 7 per cent of its honey advances.", [next(c for c in ev.sources if "7 per cent" in ev.sources[c]["text"])])]
    a, b = AB6.build(ev, out(both_, ["the hive survey"]), "stop"), AB5.build(ev, out(both_, ["the hive survey"]), "stop")
    check("a part that the output itself leaves open is quoted for both periods", (a["status"] == b["status"], a["status_reasons"] == b["status_reasons"], [c["part_text"] for c in a["coverage"]], len(a["extracts"]), len(b["extracts"])), (True, True, ["hive survey"] * 2, 2, 0))
    a = AB6.build(ev, out(both_), "stop")
    check("a part that nobody mentions is NOT noticed (a known limit, unchanged)", (a["status"], a["extracts"], "Whether every part of the question is answered was not checked" in AB6.render_text(a)), ("answered", [], True))
    lie = ("In March 2061 a non-banking financial company had to keep an apiary reserve of 9 per cent of its honey advances.", [first])
    a = AB6.build(ev, out([lie]), "stop")
    check("a rejected statement: quoted, not shown", (a["status"], lie[0] in AB6.render_text(a), first in ids(a)), ("not_answered", False, True))

    print("status")
    none = _ev(CASES["OLD"])
    a = AB6.build(none, out(), "stop")
    check("no rule text: told as that, and nothing ended is quoted", (a["refusal"]["code"], a["extracts"]), ("no_rule_text_supplied", []))
    worse = []
    for name, c in CASES.items():
        ev_ = _ev(c)
        for o, d in ((out(), "stop"), ("x", "stop"), ("", "length")):
            a, b = AB5.build(ev_, o, d), AB6.build(ev_, o, d)
            worse += [(name, k) for k in SAME if a[k] != b[k]]
    check(f"the same status, gaps and limits as r7.3 on {len(CASES)} invented cases with three outputs", worse, [])

    print("the text for the reader")
    same = 0
    for name, c in CASES.items():
        ev_ = _ev(c)
        b5 = AB5.build(ev_, out(), "stop")
        b6 = AB6.build(ev_, out(), "stop")
        for k in ("extracts", "not_quoted"):                       # the old quotations in the new frame
            b6[k] = [{**x, "chosen_for": [], "names_texts_not_supplied": []} for x in b5[k]]
        b6.update(coverage=[], few_words=[])
        same += AB6.render_text(b6) == AB5.render_text(b5) or (not b5["extracts"] and bool(b5["not_quoted"]))
    check("without the new parts the text is that of r7.3", same, len(CASES))
    big = _ev(_case(q2(FOUR), both([("Apiary reserve", BEES.format(4) + " " + "Wax is weighed at dawn. " * 180, None), ("Hive survey", HIVE.format(6) + " " + "Smoke is not used. " * 230, None), ("Wax seal ledger", SEAL.format(20) + " " + "Ink is black. " * 300, None)],
                                   [("Apiary reserve", BEES.format(7), None), ("Hive survey", HIVE.format(3), None), ("Wax seal ledger", SEAL.format(12), None)])))
    a = AB6.build(big, out(), "stop")
    t = AB6.render_text(a)
    lost = [c for c in a["coverage"] if c["state"] == "not_quoted"]
    check("what does not fit is named with circular, clause and length, and never as a gap in the law", (len(lost) > 0, all(f"{c['characters']:,} characters" in t and c["sources"][0]["reference"] in t for c in lost), "Parts of the question without a quotation:" in t), (True, True, True))
    check("... and with its number in the list of sources", all(any(ln.startswith("[") and c["sources"][0]["clause"] in ln for ln in t.split("\n")) for c in lost))

    print("citations and writers")
    broken = []
    for ev_, o in ((ev, out(both_, ["the hive survey"])), (ev, out([lie])), (ev, "x"), (big, out()), (_ev(CASES["REL"]), out()), (_ev(CASES["DEF"]), out()), (_ev(CASES["PAIR"]), out())):
        a = AB6.build(ev_, o, "stop")
        rows, t = AB6.sentences(a), AB6.render_text(a)
        for r in rows:
            broken += [("no source and no support", r["part"])] if not r["sources"] and not r["support"] and r["part"] != "open_part_named_by_the_output" and r["text"] != AB6.AB.COLLECTION else []
            broken += [("unknown source", s["id"]) for s in r["sources"] if s["id"] not in ev_.sources and s["id"] not in ev_.records]
            broken += [("writer", r["part"])] if r["written_by"] not in ("model", "program", "source") else []
            broken += [("text of the model without a claim", r["text"])] if r["written_by"] == "model" and r["text"] not in [i["text"] for i in a["trace"]["items"] if i["shown"]] else []
            broken += [("not in the text", r["part"], r["text"][:60])] if r["text"] not in t and r["part"] not in ("not_quoted",) else []
        broken += [("an extract is not its source", x["piece_id"]) for x in a["extracts"] if x["text"] not in ev_.sources[x["sources"][0]["id"]]["text"]]
    check("every shown text has a writer and a source or a record that exists", broken, [])

    print("with a status layer")
    empty = {"status_layer_version": "x", "temporary": [], "drafts": [], "scope_notes": []}
    a, b = AB6.build(ev, out(), "stop"), AB6.build(ev, out(), "stop", layer=empty)
    check("an empty one changes nothing in the text", AB6.render_text(a) == AB6.render_text(b))
    row = {"row_id": "r", "state": "in_its_period", "commencement": None, "last_day": "2061-06-30", "date_basis": "stated", "end_stated_in": 1, "extensions": [], "evidence": [], "text": "The provision was temporary.", "record_ids": [], "bears_on_the_question": True}
    layer = {**empty, "temporary": [{**row, "citation_ids": [first]}, {**row, "row_id": "q", "text": "NOT USED", "citation_ids": ["E99.1"]}],
             "drafts": [{"document_id": 5, "registry_id": "RS", "record_ids": ["N1"], "text": "RBI published a draft for comments: \"D\".", "bears_on_the_question": True}, {"document_id": 6, "registry_id": "RS", "record_ids": ["N2"], "text": "OTHER DRAFT", "bears_on_the_question": False}],
             "scope_notes": [{"document_id": 910001, "kind": "addressed_to", "text": "Addressed to banks.", "quotes": ["q"], "citation_ids": [first]}]}
    c = AB6.build(ev, out([(good[0], [first])]), "stop", layer=layer)
    d = AB6.build(ev, out([(good[0], [first])]), "stop")
    t = AB6.render_text(c)
    check("it tells the end, the draft and whom the circular addresses, for what is shown only", ([x in t for x in ("The provision was temporary.", "RBI published a draft for comments", "Addressed to banks.", "NOT USED", "OTHER DRAFT")], c["status"] == d["status"]), ([True, True, True, False, False], True))
    check("... and the statement stays the model's, the note the program's", {r["part"]: r["written_by"] for r in AB6.sentences(c) if r["part"] in ("claim", "temporary_provision", "draft", "scope_context")}, {"claim": "model", "temporary_provision": "program", "draft": "program", "scope_context": "program"})
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
