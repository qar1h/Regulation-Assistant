"""The role of a passage whose applicability is not established, from the evidence to the reader (review of 30 December 2026, section 3).
All 22 qualified rows of the register, then circular 4845. Real entries, the real store of index 4, cached vectors, invented outputs. No model.

    python -m tests.test_evidence_roles
"""
import copy
import json
import re
from datetime import date, timedelta

from src.generate import answer_build7 as AB7
from src.generate import answer_build8 as AB8
from src.generate import component2 as C2
from src.generate import component3 as C3
from src.generate import evidence_v3 as E3
from src.generate import evidence_v4 as E4
from src.generate import model_view7 as V7
from src.generate import model_view8 as V8
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope_label as SL
from src.generate import status_layer2 as SL2
from src.retrieve import annotate as A
from tests.rig_v5 import REF, Rig

RULE, OPEN, OLD = "applicable_rule_evidence", E4.UNRESOLVED, "historical_context"
SPV = "What liquidity support could non-banking financial companies get from the special purpose vehicle on {}?"
BOTH = "How did the liquidity support of the special purpose vehicle for NBFCs differ between 1 March 2009 and 1 June 2012?"
plain = lambda x: json.loads(json.dumps(x))
out = lambda claims=(): json.dumps({"claims": [{"cites": c, "text": t} for t, c in claims], "conflicts": [], "limits": [], "not_answered": []})
as_v7 = lambda gi: {**gi, "evidence": [{**e, "role": RULE, "supports_applicable_rule": True} if e["role"] == OPEN else e for e in gi["evidence"]]}
said = lambda d: f"{d.day} {d:%B} {d.year}"


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))
    rig = Rig()
    known, qual, names = E4.registries(), E4.qualified(), RN.catalogue()
    text_of = lambda u: rig.data.units_by_id[u].text

    def look(q, about, which="b5"):
        o = rig.ask(q, about)
        b = o[which]
        p = C3.prepare(b, rig.registry, known, names, text_of)
        a = [p["evidence"][k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")]
        return {"o": o, "b": b, "p": p, "view": p["view"], "layer": p["layer"], "gi": a[0], "ev": lambda: V8.Evidence6(*a), "problems": o["problems"] + E4.role_problems(b, qual)}
    cited = lambda b, chunk, seg=None: [(c, ci) for c in b["cards"] for ci in c["citations"] if ci["chunk_id"] == chunk and seg in (None, c["segment_id"])]

    def row_of(view, text):
        """What the model is told about a passage: the cells of its row, found by the passage's own words."""
        lines = view["text"].split("\n")
        i = next(i for i, x in enumerate(lines) if x.startswith("<<<P") and text[:60] in "\n".join(lines[i:i + 3]))
        name = re.match(r"<<<(P\d+)", lines[i])[1]
        return next(x for x in lines if x.startswith(f"passage {name} ")).split(" | ")

    print("every passage of the register that is limited in time without an enforced end")
    whole = part = absent = 0
    for rid, r in sorted(qual.items()):
        e = next((e for e in rig.data.entries if e.chunk_id == r["chunk_id"]), None)
        if e is None:                                           # a text that is never eligible is in no index, so it can be no evidence
            absent += 1
            continue
        iv = [i for i in e.window(rig.retriever.config.eligibility).intervals]
        lo = max(iv[0].valid_from, date.fromisoformat(r["qualification"]["settled_through"]) + timedelta(1) if r["qualification"]["settled_through"] else iv[0].valid_from)
        d = REF if iv[-1].valid_until is None else min(lo + timedelta(30), iv[-1].valid_until - timedelta(1))
        ask = f"What may a non-banking financial company do on {said(d)}?" if d != REF else "What may a bank or a non-banking financial company do today?"
        x = next((x for x in (look(ask, e.entry_id, w) for w in ("b5", "b7")) if cited(x["b"], r["chunk_id"])), None)
        if x is None:
            check(f"{rid}: is among the evidence", False)
            continue
        mine = [(c, ci) for c, ci in cited(x["b"], r["chunk_id"]) if any(ci["citation_id"] in y["citation_ids"] for y in x["layer"]["temporary"] if y["row_id"] == rid)]
        roles = {(c["role"], c["supports_applicable_rule"]) for c, _ in mine}
        shown = {row_of(x["view"], c["text"])[1] for c, _ in mine}
        noted = all(any(ci["citation_id"] in ln.split() for ln in x["view"]["added"]["rows"]) for _, ci in mine)
        if r["scope"] == "chunk":
            whole += 1
            check(f"{rid}: found, and no rule text", (x["problems"], bool(mine), roles, shown, noted), ([], True, {(OPEN, False)}, {"background_only"}, True))
        else:
            part += 1
            check(f"{rid}: one provision only, so the rest stays rule text, with the note", (x["problems"], bool(mine), roles, shown, noted), ([], True, {(RULE, True)}, {"rule_text_for_this_period"}, True))
    check("whole passages, single provisions, and provisions of texts that are never eligible", (whole, part, absent), (8, 8, 6))

    print("circular 4845 on both sides of its settled time")
    for d in ("1 March 2009", "31 March 2009"):
        x = look(SPV.format(d), "4845::docu-0")
        check(d, ({c["role"] for c, _ in cited(x["b"], "4845::docu-0")}, row_of(x["view"], cited(x["b"], "4845::docu-0")[0][0]["text"])[1], x["problems"]), ({RULE}, "rule_text_for_this_period", []))
    for d in ("1 April 2009", "1 October 2009", "1 January 2010", "1 April 2010", "1 June 2012"):
        x = look(SPV.format(d), "4845::docu-0")
        c, ci = cited(x["b"], "4845::docu-0")[0]
        check(d, (c["role"], c["supports_applicable_rule"], x["problems"]), (OPEN, False, []))
        ev = x["ev"]()
        s = next(t.strip() + "." for t in ev.sources[ci["citation_id"]]["text"].split(". ") if "SPV" in t and 60 < len(t) < 400)
        for text in (s, f"On {d}, " + s[0].lower() + s[1:]):
            a = AB8.build(x["ev"](), out([(text, [ci["citation_id"]])]), "stop", layer=x["layer"])
            check("     a statement from it is never a plain point, and the answer is not whole", (a["points"], a["status"] != "answered", all(any("not established" in t for t in p["conditions"]) for p in a["points_to_confirm"])), ([], True, True))
        a = AB8.build(x["ev"](), out(), "stop", layer=x["layer"])
        t = AB8.render_text(a)
        ex = [y for y in a["extracts"] if y["sources"][0]["document_id"] == 4845]
        check("     without a statement: quoted for reference, never as rule text", ([y["kind"] for y in ex], [r["code"] for y in ex for r in y["reasons"] if r["code"].startswith("temporary")]), (["reference"], ["temporary_validity_not_established"]))
        check("     the same passages are quoted as before", [y["text"] for y in a["extracts"]], [y["text"] for y in AB7.build(V7.Evidence6(*[x["p"]["evidence"][k] if k != "generation_input" else as_v7(x["gi"]) for k in ("generation_input", "scope_labels", "relation_labels", "record_names")]), out(), "stop", layer=x["layer"])["extracts"]])
        check("     the three days stay apart, each with who states it", [w for w in ("issue of paper that the scheme could buy: the last day was 30 September 2009", "fresh purchases by the special purpose vehicle: the last day was 31 December 2009",
                                                                                    "recovery of all dues: the last day was 31 March 2010", "Second Quarter Review") if w not in t], [])
    check("no last day is given for the circular", (qual["4845::docu-0"]["last_day"], qual["4845::docu-0"]["end_state"]), (None, "unresolved"))

    print("the comparison of the smoke test")
    x = look(BOTH, "4845::docu-0")
    assert {"4845::docu-0"} <= {y["row_id"] for y in x["layer"]["temporary"]}
    side = {c["segment_id"]: c for c, _ in cited(x["b"], "4845::docu-0")}
    check("rule text on the first day, not on the second", {k: (c["role"], c["supports_applicable_rule"]) for k, c in side.items()}, {"compare_from[0]": (RULE, True), "compare_to[0]": (OPEN, False)})
    rows = [ln.split(" | ") for ln in x["view"]["text"].split("\n") if ln.startswith("passage ")]
    of = {c["card_id"]: c for c in x["gi"]["evidence"]}
    check("the model is told the same", sorted((r[0].split()[-1], r[1]) for r in rows if side["compare_to[0]"]["text"][:60] in next(b for b in x["view"]["text"].split("<<<")[1:] if b.startswith(r[0].split()[1]))),
          [("first_period", "rule_text_for_this_period"), ("second_period", "background_only")])
    check("the words of the instructions and the format are those of before", (x["p"]["request"]["messages"][0], sorted(x["p"]["request"]["format"]["properties"])), (C2._C1.CT.messages(x["view"])[0], ["claims", "conflicts", "limits", "not_answered"]))
    ids = {k: next(ci["citation_id"] for ci in c["citations"] if ci["document_id"] == 4845) for k, c in side.items()}
    s = "The Special Purpose Vehicle will purchase the short term papers from eligible NBFCs."
    a = AB8.build(x["ev"](), out([(s, [ids["compare_from[0]"]])]), "stop", layer=x["layer"])
    check("the first side can be a plain point or one with conditions of its own, none of them on time", [t for p in a["points"] + a["points_to_confirm"] for t in p.get("conditions", []) if "limited in time" in t], [])
    a = AB8.build(x["ev"](), out(), "stop", layer=x["layer"])
    e = next(y for y in a["extracts"] if y["sources"][0]["document_id"] == 4845)
    points = [r["text"] for r in e["reasons"] if r["code"].startswith("temporary")]
    check("a passage quoted for both days: for reference, and its open time belongs to the second day only", (e["kind"], e["periods"], [t.startswith("For 1 June 2012: ") for t in points]), ("reference", ["1 March 2009", "1 June 2012"], [True]))
    check("... also under the temporary provisions", {t["text"].startswith("For 1 June 2012. ") for t in a["temporary_provisions"]}, {True})
    second = next(c for c in a["cells"] if c["role"] == "compare_to")
    gap = [g["text"] for g in a["not_answered"] if g["code"] == second["state"]]
    check("the second side is told as not settled, and not as if nothing were held", (second["state"] in ("time_not_settled", "not_interpreted", "scope_open", "not_for_group"), any("no rule text of that time is held" in g for g in gap)), (True, False))

    print("only unsettled text for a day")
    x = look(SPV.format("1 June 2012"), "4845::docu-0")
    keep = [c for c in x["b"]["cards"] if c["role"] == OPEN]
    gi = copy.deepcopy(x["gi"])
    gi["evidence"] = [e for e in gi["evidence"] if e["role"] == OPEN]
    ids = {s["citation_id"] for e in gi["evidence"] for s in e["sources"]}
    given = {**x["p"]["evidence"], "generation_input": gi, "scope_labels": {**x["p"]["evidence"]["scope_labels"], "labels": {k: v for k, v in x["p"]["evidence"]["scope_labels"]["labels"].items() if k in ids}}}
    ev = V8.Evidence6(*(given[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")))
    a = AB8.build(ev, out(), "stop", layer=x["layer"])
    t = AB8.render_text(a)
    check("no answer; the reason is the open time, not a missing text", (bool(keep), a["status"], a["refusal"]["code"], "no rule text of that time is held" in t, "not established" in a["refusal"]["text"]), (True, "not_answered", "validity_not_settled", False, True))
    check("... and the passage is quoted", 4845 in [y["sources"][0]["document_id"] for y in a["extracts"]])

    print("general rules, on invented changes of real evidence")
    base = E3.prepare
    s5 = look(SPV.format("1 March 2009"), "4845::docu-0")["o"]["s5"]
    ann = A.annotate(s5, rig.graph, rig.registry, rig.acfg)
    b3 = base(s5, ann, rig.scope, rig.ecfg)
    b4 = E4.prepare(s5, ann, rig.scope, rig.ecfg)
    same = lambda b: {k: v for k, v in b.items() if k not in ("timings", "evidence_layer")}
    check("without an open passage the evidence is that of before", same(b4) == same(b3))
    row = copy.deepcopy(qual["4845::docu-0"])
    row["qualification"].update(certainty="confirmed_ended", settled_through="2009-01-31", steps=[], why="Its own words end it.")
    b = E4.settle(copy.deepcopy(b3), {row["row_id"]: row}, s5)
    c = cited(b, "4845::docu-0")[0][0]
    check("a whole passage that its own words had ended is background, not open evidence", (c["role"], c["supports_applicable_rule"]), (OLD, False))
    row["qualification"].update(certainty="unresolved")
    mixed = copy.deepcopy(b3)
    m = cited(mixed, "4845::docu-0")[0][0]
    m["citations"].append({**copy.deepcopy(m["citations"][0]), "citation_id": m["card_id"] + ".9", "chunk_id": "1::other", "document_id": 1})
    b = E4.settle(mixed, {row["row_id"]: row}, s5)
    c = next(c for c in b["cards"] if c["card_id"] == m["card_id"])
    check("the same words also in a settled source: that source still supports the rule", (c["role"], c["supports_applicable_rule"]), (RULE, True))
    b = E4.settle(copy.deepcopy(b3), {row["row_id"]: row}, s5)
    n = lambda b: {s["segment_id"]: len(s["supporting_cards"]) for s in b["sufficiency"]["segments"]}
    check("open evidence does not count as support when the evidence is judged", {k: v - 1 for k, v in n(b3).items()}, n(b))
    x = look(SPV.format("1 June 2012"), "4845::docu-0")
    spoiled = copy.deepcopy(x["b"])
    c = cited(spoiled, "4845::docu-0")[0][0]
    c.update(role=RULE, supports_applicable_rule=True)
    check("the checker finds an open passage that is presented as rule text", bool(E4.role_problems(spoiled, qual)))
    c.update(role=OPEN)
    check("... and one that is called open and still counted as support", bool(E4.role_problems(spoiled, qual)))
    spoiled = copy.deepcopy(x["b"])
    c = next(c for c in spoiled["cards"] if c["role"] == RULE)
    c.update(role=OPEN, supports_applicable_rule=False)
    check("... and a settled passage that is called open", bool(E4.role_problems(spoiled, qual)))
    v = copy.deepcopy(x["view"])
    v["text"] = v["text"].replace("background_only", "rule_text_for_this_period")
    a = [x["p"]["evidence"][k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")]
    check("the checker of the model's text finds it too", (V8.check(x["view"], *a, x["layer"]), bool(V8.check(v, *a, x["layer"]))), ([], True))

    print("questions that touch no such passage: the same request and the same answer, to the letter")
    for q, about in (("What relaxation of the minimum holding period applied to NBFC securitisation on 15 September 2019?", "11422::docu-0"), ("What must an NBFC do before it outsources a financial service today?", "12957::clau-6"),
                     ("What must a lending service provider agreement define today?", "12957::clau-62"), ("What liquidity support could NBFCs get on 1 March 2009?", "4845::docu-0")):
        about = about if about in rig.hash else next(e.entry_id for e in rig.data.entries if e.chunk_id == about or e.document_id == int(about.split("::")[0]))
        x = look(q, about)
        ann = A.annotate(x["o"]["s5"], rig.graph, rig.registry, rig.acfg)
        old = base(x["o"]["s5"], ann, rig.scope, rig.ecfg)
        new = E4.prepare(x["o"]["s5"], ann, rig.scope, rig.ecfg)
        p, n = (C.prepare(b, rig.registry, known, names, text_of) for C, b in ((C2, old), (C3, new)))
        ra, rb = C2.conclude(p, C2.Generation("completed", out(), "stop")), C3.conclude(n, C3.Generation("completed", out(), "stop"))
        opened = any(y["state"] in SL2.OPEN_STATES and not y["part_of_the_passage"] for y in x["layer"]["temporary"])
        check(q[:70], (opened, p["request"] == n["request"], ra["text"] == rb["text"], ra["outcome"] == rb["outcome"]), (False, True, True, True))
    check("the accepted modules are as they were", (E3.EVIDENCE_LAYER_VERSION, V7.VIEW7_VERSION, AB7.BUILD7_VERSION, C2.COMPONENT_VERSION), ("s9-evidence-status-2", "s9-model-view-7", "s9-answer-7", "s9-generation-2"))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
