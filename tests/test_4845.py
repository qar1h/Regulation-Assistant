"""Circular 4845, the liquidity support of 2008-09: findable after 2009, never shown as a permission that simply applied. Three dated actions, three
days. Real entries, the real store of index 4, cached vectors, invented statements. No model.

    python -m tests.test_4845
"""
import json

from src.generate import answer_build7 as AB7
from src.generate import evidence_v3 as E3
from src.generate import model_view7 as V7
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope_label as SL
from src.generate import status_layer2 as SL2
from tests.rig_v4 import Rig

ROW = "4845::docu-0"
QUESTIONS = ("What liquidity support could non-banking financial companies get from the special purpose vehicle on {}?", "Until when could the SPV make fresh purchases of paper issued by NBFCs, as of {}?",
             "Could NBFCs issue paper that the special purpose vehicle buys on {}?", "By when must the special purpose vehicle recover all dues, as of {}?")
STATEMENTS = ("Non-banking financial companies can get liquidity support from the Special Purpose Vehicle.", "Eligible NBFCs may sell short term papers to the SPV.", "The facility is available for paper issued by NBFCs.",
              "The SPV would cease to make fresh purchases after June 30, 2009.", "The SPV would recover all dues by September 30, 2009.", "The facility would not be available for any paper issued after March 31, 2009.")
# day -> how issue of paper, fresh purchases and recovery stand; None: in the time that all sources agree on
DAYS = {"1 March 2009": None, "31 March 2009": None, "1 April 2009": ("open",) * 3, "30 September 2009": ("open",) * 3, "1 October 2009": ("passed", "open", "open"), "31 December 2009": ("passed", "open", "open"),
        "1 January 2010": ("passed", "passed", "open"), "31 March 2010": ("passed", "passed", "open"), "1 April 2010": ("passed",) * 3, "1 June 2012": ("passed",) * 3, "1 June 2024": ("passed",) * 3}


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))
    rig = Rig()
    known, qual, names = E3.registries(), E3.qualified(), RN.catalogue()
    out = lambda t, c: json.dumps({"claims": [{"cites": [c], "text": t}], "conflicts": [], "limits": [], "not_answered": []})
    plain = lambda x: json.loads(json.dumps(x))

    def look(q):
        o = rig.ask(q, ROW)
        b, gi = o["b5"], o["b5_gi"]
        layer = plain(SL2.build(b, known, names, lambda u: rig.data.units_by_id[u].text, qualified=qual))
        a = (gi, plain(SL.labels2(b)), plain(RL.labels(b)), RN.names(gi, names))
        return o, b, layer, V7.Evidence6(*a), V7.render(*a, layer)

    print("each day of the three, on both sides")
    n = 0
    for d, want in DAYS.items():
        o, b, layer, ev, view = look(QUESTIONS[0].format(d))
        ids = [ci["citation_id"] for c in b["cards"] for ci in c["citations"] if ci["document_id"] == 4845]
        rows = [x for x in layer["temporary"] if x["row_id"] == ROW]
        wrong = []
        for t in STATEMENTS:
            a = AB7.build(ev, out(t, ids[0]), "stop", layer=layer)
            n += 1
            shown = [p for p in a["points_to_confirm"] if p["text"] == t]
            cond = any("not established" in c and "limited in time" in c for p in shown for c in p["conditions"])
            # shown only with the condition, or withheld by another check; never plain
            if any(p["text"] == t for p in a["points"]) and want is not None or shown and cond != (want is not None):
                wrong.append((t, a["status"]))
            if want is not None and a["status"] == "answered":
                wrong.append((t, "answered"))
        check(d, (o["problems"], bool(ids), tuple(s["standing"] for s in rows[0]["steps"]) if rows else None, wrong), ([], True, want, []))
        if want:
            check("     the note for the model says so too", any("not established" in r for r in view["added"]["rows"]))
    print(f"     {n} invented statements")

    print("three actions, three days, three sources")
    rows = [x for x in look(QUESTIONS[0].format("1 June 2012"))[2]["temporary"] if x["row_id"] == ROW]
    check("kept apart, with the day and who stated it", [(s["what"], s["last_day"], s["stated_by"].startswith("RBI Second Quarter Review")) for s in rows[0]["steps"]],
          [("issue of paper that the scheme could buy", "2009-09-30", True), ("fresh purchases by the special purpose vehicle", "2009-12-31", True), ("recovery of all dues", "2010-03-31", True)])
    check("no day ends the circular", (qual[ROW]["last_day"], rows[0]["last_day"], qual[ROW]["end_state"]), (None, None, "unresolved"))
    print("other ways to ask")
    for q in QUESTIONS[1:]:
        o, b, layer, ev, view = look(q.format("1 February 2010"))
        rows = [x for x in layer["temporary"] if x["row_id"] == ROW]
        cited = any(ci["document_id"] == 4845 for c in b["cards"] for ci in c["citations"])
        check(q[:58], (o["problems"], cited, [s["standing"] for s in rows[0]["steps"]] if rows else None), ([], True, ["passed", "passed", "open"]))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
