"""S8-C: the status layer and the input text of revision 6 (`status_layer.py`, `model_view6.py`; C91, C92). Real entries and the real
store, cached vectors, a stand-in for the reranker. No model.

    python -m tests.test_status_layer
"""
import copy
import glob
import json

from src.generate import component as CO
from src.generate import evidence_v2 as E2
from src.generate import model_view5 as V5
from src.generate import model_view6 as V6
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope_label as SL
from src.generate import status_layer as ST6
from src.generate.benchmark_r6 import _plain
from tests.rig_v3 import Rig

K = ("generation_input", "scope_labels", "relation_labels", "record_names")
MHP = "What relaxation of the minimum holding period applied to NBFC securitisation on {}?"


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))

    print("a question that touches none of it")
    n, diff = 0, []
    for path in sorted(glob.glob("data/benchmark/s8b/r7.3/runs/*_request.json")):
        rq = json.load(open(path, encoding="utf-8"))
        p = CO.from_input(rq["evidence"])
        n += 1
        diff += [path] if (p["request"]["messages"], p["request"]["format"], p["request"]["model"]) != (rq["body"]["messages"], rq["body"]["format"], rq["body"]["model"]) or {**p["request"]["options"], "num_ctx": rq["body"]["options"]["num_ctx"]} != rq["body"]["options"] else []
    check(f"the request is that of r7.3 to the letter ({n} saved requests)", (n, diff), (4, []))

    rig = Rig()
    known, names = E2.registries(), RN.catalogue()
    text_of = lambda u: rig.data.units_by_id[u].text
    problems = []

    def look(q, about, which="b5"):
        o = rig.ask(q, about)
        b, gi = o[which], o[which + "_gi"]
        layer = ST6.build(b, known, names, text_of)
        a = (gi, _plain(SL.labels2(b)), _plain(RL.labels(b)), RN.names(gi, names))
        v = V6.render(*a, layer)
        problems.extend(o["problems"] + ST6.check(layer, b, known) + V6.check(v, *a, layer))
        return b, layer, v, a
    notes = lambda v: v["added"]["rows"]
    row = lambda layer, d: [x for x in layer["temporary"] if x["document_id"] == d]

    print("temporary provisions")
    b, layer, v, a = look(MHP.format("15 September 2019"), "11422::docu-0")
    x = row(layer, 11422)
    check("in its extended period: state, last day, the circular that states it, both extensions with their words",
          [(y["state"], y["last_day"], y["end_stated_in"], y["date_basis"], [(e["document_id"], e["last_day"], bool(e["quote"])) for e in y["extensions"]]) for y in x],
          [("in_its_period", "2020-06-30", 11775, "stated", [(11567, "2019-12-31", True), (11775, "2020-06-30", True)])])
    check("the first day with its basis: assumed, not stated", (x[0]["commencement"]["date"], x[0]["commencement"]["established"], "the start is assumed" in x[0]["text"]), ("2018-11-29", False, True))
    check("the model is told that it was temporary and extended, with the sources", [r for r in notes(v) if x[0]["citation_ids"][0] in r.split()], [f"note asked_date \"The rule of these sources was temporary. A later circular extended its period.\" | sources {' '.join(x[0]['citation_ids'])}"])
    check("no day in the note: the row of the document has it", ("2020" in " ".join(notes(v)), "used_until 2020-07-01" in v["text"]), (False, True))
    b, layer, v, a = look(MHP.format("1 January 2023"), "11422::docu-0")
    x = row(layer, 11422)
    check("after its end: told as ended, no citation", [(y["state"], y["citation_ids"], bool(y["record_ids"]), "had ended before the period" in y["text"]) for y in x], [("ended", [], True, True)])
    check("... and in the text for the model it is among the texts that are not supplied", any(ln.startswith("text_not_supplied") and "=11422" in ln for ln in v["text"].split("\n")))
    b, layer, v, a = look("How did the minimum holding period for NBFC securitisation differ between 1 May 2019 and 1 May 2023?", "11422::docu-0")
    x = row(layer, 11422)
    check("a comparison has it in its period on the earlier side only, and its last day is told", ([(y["state"], [s.split("[")[0] for s in y["segment_ids"]]) for y in x if y["state"] == "in_its_period"], "30 June 2020" in x[0]["text"]), ([("in_its_period", ["compare_from"])], True))
    q = "To what share of capital funds may bank exposure to a single NBFC go on {}?"
    b, layer, v, a = look(q.format("1 February 2019"), "11442::docu-0")
    x = row(layer, 11442)
    check("one provision of a passage, before its end: told as a part, with its words", ([(y["state"], y["part_of_the_passage"], y["last_day"]) for y in x], any("One provision of these sources was temporary" in r for r in notes(v))), ([("in_its_period", True, "2019-03-31")], True))
    b, layer, v, a = look(q.format("1 June 2019"), "11442::docu-0|minus:11442::docu-0#2-3")
    cited = {ci["citation_id"] for c in b["cards"] for ci in c["citations"] if ci["document_id"] == 11442}
    check("after its end: the passage without it is cited and is not called temporary", (bool(cited), [(y["state"], y["citation_ids"]) for y in row(layer, 11442)], any("temporary" in r for r in notes(v))), (True, [("ended", [])], False))
    b, layer, v, a = look("Which liquidity scheme for NBFCs and HFCs applied on 1 June 2021?", "11925::clau-1")
    check("an end that may have moved is not told as an end", [(y["state"], "Whether it went on after that day is not established" in y["text"], "had ended" in y["text"]) for y in row(layer, 11925)], [("end_not_established", True, False)])
    q = "What monthly return on short term foreign currency borrowings did NBFCs send on 1 January 2010?"
    b, layer, v, a = look(q, "4716::docu-0")
    check("a measure without an end in its source says so", ([y["state"] for y in row(layer, 4716)], any("give no end for it" in r for r in notes(v))), (["no_end_in_source"], True))

    print("drafts")
    b, layer, v, a = look("What was the minimum net owned fund of Rs 200 lakh for deposit taking NBFCs on 1 January 2008?", next(i for i in rig.hash if i.startswith("4243::")))
    d = next(x for x in layer["drafts"] if x["document_id"] == 3543)
    check("told apart, with label, role, the source's words, and what it may support", (d["role"], d["label"].startswith("Draft"), bool(d["status_evidence"]), d["may_support"], d["bears_on_the_question"]), ("draft_for_consultation", True, True, ["what_the_draft_proposed"], True))
    check("the model learns that there is one, and neither its number nor its title", ([r for r in notes(v) if "raft" in r], "3543" in v["text"], d["title"] in v["text"]), (["note whole_question \"" + V6.DRAFT + "\""], False, False))
    check("it cannot be cited", 3543 in {s["document_id"] for e in a[0]["evidence"] for s in e["sources"]}, False)
    b2 = look("What did the draft circular, document 3543, propose about minimum net owned fund as on 1 January 2008?", next(i for i in rig.hash if i.startswith("4243::")))[1]
    check("a draft that the question names always bears on it", [x["bears_on_the_question"] for x in b2["drafts"] if x["document_id"] == 3543], [True])

    print("whom a circular addresses")
    b, layer, v, a = look("To what share of capital funds may bank exposure to a single NBFC go on 1 June 2019?", "11442::docu-0|minus:11442::docu-0#2-3")
    x = [y for y in layer["scope_notes"] if y["document_id"] == 11442]
    check("the note goes along with its citations and quotation, and establishes no scope", (len(x), set(x[0]["citation_ids"]) == cited or bool(x[0]["citation_ids"]), x[0]["establishes_scope"], bool(x[0]["quotes"])), (1, True, False, True))
    check("the model sees it once for all circulars with the same note", len([r for r in notes(v) if "Addressed to banks" in r]), 1)
    check("the scope labels are still those of the frozen reader", a[1] == _plain(SL.labels2(b)))

    print("two faults of the frozen view (C116, C117)")

    def frozen(a):
        try:
            v5 = V5.render(*a)
            return "ok" if not V5.check(v5, *a) else "refused by the check"
        except Exception as e:
            return type(e).__name__
    _, _, _, a = look("What must an asset reconstruction company do on 1 June 2025?", "10949::clau-1")
    check("a relationship effective on publication, day unknown (12669): the frozen view stops, this one renders and checks", ("publication_date_unknown" in json.dumps(a[0]), frozen(a)), (True, "ModelViewError"))
    q = "What bills rediscounting rule applied to {} on 12 August 2024?"
    seen = []
    for who in ("banks", "banks, and may a bank with other banks", "banks and to commercial banks", "NBFCs, and may an NBFC", "banks other than small finance banks", "NBFCs except housing finance companies, and to any NBFC"):
        _, _, v, a = look(q.format(who), "12670::clau-0")
        xs = [r for r in v["text"].split("\n") if r.startswith("note ") and "supplied for this period" in r]
        seen.append((who, len(xs) == len(set(xs)), frozen(a)))
    check("a group named twice, with a detail, or beside an exclusion: rendered, checked, no note twice", [x[:2] for x in seen], [(x[0], True) for x in seen])
    check("... the frozen check refuses at least one of them", "refused by the check" in [x[2] for x in seen])
    _, _, v, a = look("What banks rediscounting and bills deposit applied to banks on 12 August 2024?", "12670::clau-0")
    x = next(r for r in v["text"].split("\n") if r.startswith("note ") and "supplied for this period" in r)
    change = lambda new: bool(V6._group_notes({**v, "text": v["text"].replace(x, new)}, *a))
    check("the check that replaces it finds a lost, a doubled and a wrong note", (change(x), change("note asked_date \"-\""), change(x + "\n" + x), change(x.replace("only a part of banks", "only a part of NBFCs"))), (False, True, True, True))

    print("the checks")
    check("no problem in any of these bundles", problems, [])
    b, layer, v, a = look(MHP.format("15 September 2019"), "11422::docu-0")

    def broken(change, what="layer"):
        x, y = copy.deepcopy(layer), copy.deepcopy(v)
        change(x if what == "layer" else y)
        if what == "layer":
            x["sha256"] = ST6._digest({k: x[k] for k in ("temporary", "drafts", "scope_notes")})
            return bool(ST6.check(x, b, known))
        return bool(V6.check(y, *a, x))
    check("another last day is found", broken(lambda x: x["temporary"][0].update(last_day="2021-06-30")))
    check("a lost extension is found", broken(lambda x: x["temporary"][0].update(extensions=[])))
    check("a lost temporary provision is found", broken(lambda x: x["temporary"].clear()))
    check("an ended state for a cited passage is found", broken(lambda x: x["temporary"][0].update(state="ended")))
    check("an invented draft is found", broken(lambda x: x["drafts"].append({"document_id": 11422, "record_ids": ["N1"], "may_support": [], "label": "x", "bears_on_the_question": True, "found_by": []})))
    check("a changed digest is found", bool(ST6.check({**layer, "sha256": "0"}, b, known)))
    check("a changed note is found", broken(lambda y: y.update(text=y["text"].replace("was temporary", "is permanent")), "view"))
    check("a changed row outside the notes is found", broken(lambda y: y.update(text=y["text"].replace("used_until 2020-07-01", "used_until 2030-07-01")), "view"))
    check("a lost note is found", broken(lambda y: (y.update(text=y["text"].replace(y["added"]["rows"][0] + "\n", "")), y["added"]["rows"].pop(0)), "view"))
    check("without its notes it is the view of revision 5", "\n".join(ln for ln in v["text"].split("\n") if ln not in notes(v)) == V5.render(*a)["text"])
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
