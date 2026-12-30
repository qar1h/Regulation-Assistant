"""Passages that are limited in time and stay eligible: from the register to the reader (S9, status_layer2 to answer_build7). Real entries,
the real store of index 4, cached vectors, invented outputs. No model.

    python -m tests.test_open_validity
"""
import copy
import json

from src.generate import answer_build6 as AB6
from src.generate import answer_build7 as AB7
from src.generate import claim_check4 as C4
from src.generate import evidence_v3 as E3
from src.generate import model_view7 as V7
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope_label as SL
from src.generate import status_layer as ST6
from src.generate import status_layer2 as SL2
from tests.rig_v4 import Rig

out = lambda claims=(): json.dumps({"claims": [{"cites": c, "text": t} for t, c in claims], "conflicts": [], "limits": [], "not_answered": []})
SPV = "What liquidity support could non-banking financial companies get from the special purpose vehicle on {}?"


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))
    rig = Rig()
    known, qual, names = E3.registries(), E3.qualified(), RN.catalogue()
    text_of = lambda u: rig.data.units_by_id[u].text
    plain = lambda x: json.loads(json.dumps(x))
    problems = []

    def look(q, about):
        o = rig.ask(q, about)
        b, gi = o["b5"], o["b5_gi"]
        layer = plain(SL2.build(b, known, names, text_of, qualified=qual))
        a = (gi, plain(SL.labels2(b)), plain(RL.labels(b)), RN.names(gi, names))
        v = V7.render(*a, layer)
        problems.extend(o["problems"] + SL2.check(layer, b, known, qualified=qual) + V7.check(v, *a, layer))
        return b, layer, v, V7.Evidence6(*a)
    mine = lambda layer, row: [x for x in layer["temporary"] if x["row_id"] == row]
    answer = lambda ev, layer, *claims: AB7.build(ev, out(claims), "stop", layer=layer)
    find = lambda a: [f for r in a["trace"]["items"] for f in r["findings"] if f["check"] == "temporary_validity"]

    print("a scheme whose end is not established (4845)")
    b, layer, v, ev = look(SPV.format("1 November 2009"), "4845::docu-0")
    x = mine(layer, "4845::docu-0")
    check("it is evidence, and it is told as open", (len(x), x and x[0]["state"], bool(x and x[0]["citation_ids"])), (1, "validity_unresolved", True))
    check("each action has its own day, standing and source", [(s["last_day"], s["standing"], s["source_id"]) for s in x[0]["steps"]],
          [("2009-09-30", "passed", "liquidity-2009-second-extension"), ("2009-12-31", "open", "liquidity-2009-second-extension"), ("2010-03-31", "open", "liquidity-2009-second-extension")])
    check("the supporting page is named with its address and hash, and is no citation", ([s["source_id"] for s in x[0]["supporting_sources"]], {5326, 4936} & {ci["document_id"] for c in b["cards"] for ci in c["citations"]}), (["liquidity-2009-first-extension", "liquidity-2009-second-extension"], set()))
    c = x[0]["citation_ids"][0]
    note = [r for r in v["added"]["rows"] if c in r.split()]
    check("the model gets one note on it, without a day", (len(note), "not established" in note[0], any(ch.isdigit() for ch in note[0].split("| sources")[0])), (1, True, False))
    s = "The Special Purpose Vehicle will purchase the short term papers from eligible NBFCs."
    s = next(t.strip() + "." for t in ev.sources[c]["text"].split(". ") if "SPV" in t and 60 < len(t) < 400)
    a = answer(ev, layer, (s, [c]))
    p = a["points_to_confirm"]
    check("a right statement from it is shown only with the condition, and the answer is partial", (a["status"], a["points"], [q["text"] for q in p], "condition_open" in a["status_reasons"]), ("partly_answered", [], [s], True))
    check("... the condition says that it is not established", any("not established" in t for q in p for t in q["conditions"]))
    check("... and the reader gets the three days and who states them", all(t in AB7.render_text(a) for t in ("30 September 2009", "31 December 2009", "31 March 2010", "Second Quarter Review")))
    check("the check that found it is named, and it calls nothing expired", [(f["outcome"], f["row_id"], f["state"]) for f in find(a)], [("unresolved", "4845::docu-0", "validity_unresolved")])
    was = AB6.build(C4.C2.Evidence2(ev.gi, {"labels": ev.labels}, ev.relations, {"names": ev.names}), out([(s, [c])]), "stop")
    check("without this layer the same statement was shown without that condition", any("limited in time" in t for q in was["points_to_confirm"] for t in q["conditions"]), False)
    a = answer(ev, layer)
    e = [y for y in a["extracts"] if y["sources"][0]["document_id"] == 4845]
    check("a quotation of it is no plain rule text: the open point stands beside it", [(y["kind"], [r["code"] for r in y["reasons"] if r["code"].startswith("temporary")]) for y in e], [("reference", ["temporary_validity_not_established"])])
    b, layer, v, ev = look(SPV.format("1 March 2009"), "4845::docu-0")
    check("in the time that all sources agree on, nothing is marked", (mine(layer, "4845::docu-0"), any(ci["document_id"] == 4845 for k in b["cards"] for ci in k["citations"])), ([], True))
    b, layer, v, ev = look("How did the liquidity support of the special purpose vehicle for NBFCs differ between 1 March 2009 and 1 June 2012?", "4845::docu-0")
    x = mine(layer, "4845::docu-0")
    check("in a comparison only the later side is marked", [[i.split("[")[0] for i in y["segment_ids"]] for y in x], [["compare_to"]])
    ids = {ci["citation_id"]: k["segment_id"] for k in b["cards"] for ci in k["citations"] if ci["document_id"] == 4845}
    early, late = (next(i for i, g in ids.items() if g.startswith(w)) for w in ("compare_from", "compare_to"))
    a = answer(ev, layer, (s, [early]))
    check("... and a statement on the earlier side has no such condition", find(a), [])
    check("... one on the later side has", len(find(answer(ev, layer, (s, [late])))), 1)

    print("one provision of a passage: fertilizer finance (13124)")
    b, layer, v, ev = look("For how long may a small finance bank finance fertilizer subsidy receivables today?", "13124::clau-159")
    x = mine(layer, "13124::clau-159#fertilizer")
    c = x[0]["citation_ids"][0]
    check("told as one provision, with no day at all", (x[0]["state"], x[0]["part_of_the_passage"], x[0]["steps"], "60 days limit each financing" in x[0]["text"]), ("validity_unresolved", True, [], True))
    of = lambda t: [f["check"] for f in find(answer(ev, layer, (t, [c])))]
    check("the permission has the condition", of("The bank is permitted to finance subsidy receivable under current fertilizer subsidy schemes for periods up to 60 days."), ["temporary_validity"])
    check("the ban beside it, which is not temporary, has none", of("No other subsidy receivables, such as those in respect of freight, shall be financed by the bank."), [])
    check("nor has the rule on exporters", of("The bank may continue to grant finance against receivables from Government by exporters."), [])
    check("a statement that could come from either keeps the condition", of("The bank may finance receivables."), ["temporary_validity"])

    print("a reference to other Directions with several windows (13028)")
    b, layer, v, ev = look("What trade relief measures may primary urban cooperative banks give to exporters today?", "13028::clau-66")
    x = mine(layer, "13028::clau-66")
    t = x[0]["text"]
    check("moratorium and longer credit period have different days, and no common end is told", ([(s["last_day"], s["standing"]) for s in x[0]["steps"]], "31 December 2025" in t and "30 June 2026" in t, "keeps its longer period" in t), ([("2025-12-31", "passed"), ("2026-06-30", "passed")], True, True))
    check("what continues is kept with its sources", len(x[0]["continues"]), 4)

    print("a passage that tells its own end (9623)")
    b, layer, v, ev = look("Could an asset finance company without a rating renew deposits on 1 January 2017?", "9623::clau-4")
    x = mine(layer, "9623::clau-4#renewal")
    c = x[0]["citation_ids"][0]
    check("told as ended by its own words", (x[0]["state"], "had ended" in x[0]["text"]), ("own_end_passed", True))
    a = answer(ev, layer, ("Unrated Asset Finance Companies or those with a sub-investment grade rating shall only renew the existing deposits on maturity.", [c]))
    check("the old permission is not shown as a plain statement", (len(a["points"]), len(find(a))), (0, 1))
    a = answer(ev, layer, ("Those AFCs that do not get a minimum investment grade rating by March 31, 2016, shall not renew existing deposits or accept fresh deposits thereafter.", [c]))
    check("the rule after it has no such condition", find(a), [])

    print("an applied end (12952) and the plan that stays")
    b, layer, v, ev = look("How must an NBFC value its investment in security receipts today?", "12952::clau-2.15|minus:12952::clau-2.15#83-proviso-i")
    held = " ".join(k["text"] for k in b["cards"])
    check("the ended option is in no evidence; the valuation rule and the plan are", ("may be provided over a five-year period" in held, "notional provisioning rate" in held, "board approved plan" in held), (False, True, True))
    x = [y for y in layer["temporary"] if y["row_id"].startswith("12952")]
    check("the plan is told as one of years that are over", [(y["row_id"].split("#")[1], y["state"]) for y in x if y["citation_ids"]], [("83-proviso-iii", "own_end_passed")])
    b, layer, v, ev = look("Is an NBFC today still allowed to provide the gap in carrying value of security receipts over a five-year period starting with a financial year?",
                           "12952::clau-2.15|minus:12952::clau-2.15#83-proviso-i")
    y = [y for y in layer["temporary"] if y["row_id"] == "12952::clau-2.15#83-proviso-i"]
    check("asked for, the ended option is told as ended, with the day marked as worked out", [(z["state"], z["last_day"], "worked out" in z["text"]) for z in y], [("ended", "2026-03-31", True)])

    print("all of it")
    check("no checker of any step found a problem", problems, [])
    broken = copy.deepcopy(layer)
    q = next(y for y in broken["temporary"] if y["row_id"] in qual)
    q["state"] = "in_its_period"
    broken["sha256"] = ST6._digest({k: broken[k] for k in ("temporary", "drafts", "scope_notes")})
    check("the checker finds a row that is told otherwise than the register says", bool(SL2.check(broken, b, known, qualified=qual)))
    broken["temporary"] = [y for y in layer["temporary"] if y["row_id"] not in qual]
    broken["sha256"] = ST6._digest({k: broken[k] for k in ("temporary", "drafts", "scope_notes")})
    check("... and one that is missing", bool(SL2.check(broken, b, known, qualified=qual)))
    check("S8-C itself is unchanged", (ST6.STATUS_LAYER_VERSION, AB6.BUILD6_VERSION, "temporary_validity" in open("src/generate/claim_check4.py", encoding="utf-8").read()), ("s8c-status-layer-1", "s8-answer-6", False))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
