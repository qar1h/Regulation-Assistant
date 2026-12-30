"""The boundary of circular 4845 (review of 30 December 2026, second part): its dated actions decide, not the first day that the circular once gave.
The register and the text of the circular only. **No index, no vectors, no model.** The bundle is a small invented one.

    python -m tests.test_dated_actions
"""
import copy
import json
import sys
from datetime import date

from src.generate import component3 as C3
from src.generate import component4 as C4
from src.generate import evidence_v4 as E4
from src.generate import evidence_v5 as E5
from src.generate import status_layer2 as SL2
from src.generate import status_layer3 as SL3

RULE, OPEN = E4.RULE, E4.UNRESOLVED
DAYS = {"2009-03-01": (RULE, None), "2009-03-31": (RULE, None), "2009-04-01": (RULE, 3), "2009-09-30": (RULE, 3), "2009-10-01": (RULE, 2), "2009-12-31": (RULE, 2), "2010-01-01": (RULE, 1), "2010-03-31": (RULE, 1),
        "2010-04-01": (OPEN, 0), "2012-06-01": (OPEN, 0)}


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))
    qual = E5.qualified()
    text = next(json.loads(x)["text"] for x in open("data/parsed/chunks.jsonl", encoding="utf-8") if '"4845::docu-0"' in x)

    def bundle(chunk, first, last=None):
        unit = {"window_end": None, "effective_from": "2009-02-18", "effective_from_status": "assumed_issue_date", "established": False}
        return {"segments": [{"segment_id": "as_of[0]", "first": first, "last": last or first}],
                "cards": [{"card_id": "E1", "segment_id": "as_of[0]", "role": RULE, "supports_applicable_rule": True, "text": text,
                           "citations": [{"citation_id": "E1.1", "document_id": int(chunk.split("::")[0]), "chunk_id": chunk, "pieces": [{"text_span": [0, len(text)]}], "units": [unit]}]}]}

    def look(E, L, b):
        b, judged = copy.deepcopy(b), []
        su, E.SU = E.SU, type("SU", (), {"assess": staticmethod(lambda *a: judged.append(1) or "judged again")})
        try:
            E.settle(b, qual, None)
        finally:
            E.SU = su
        c = b["cards"][0]
        return c["role"], c["supports_applicable_rule"], L._rows(b, qual, {}), E.role_problems(b, qual)

    print("circular 4845 around each of its days")
    for d, (role, still) in DAYS.items():
        got_role, support, rows, problems = look(E5, SL3, bundle("4845::docu-0", d))
        check(f"{d}: role, support, and how many actions were still open", (got_role, support, sum(s["standing"] == "open" for x in rows for s in x["steps"]) if rows else None, problems), (role, role == RULE, still, []))
        if rows:
            x = rows[0]
            check("     told once, with its condition, as a part while something is open; three days, each with who states it; no last day",
                  (len(rows), x["part_of_the_passage"], [s["last_day"] for s in x["steps"]], "not established" in x["text"], "31 March, 30 June and 30 September 2009" in x["text"], x["last_day"]),
                  (1, bool(still), ["2009-09-30", "2009-12-31", "2010-03-31"], True, True, None))
            check("     the sentence does not deny what the days say", ("whether it applied on the dates asked about is not established" in x["text"], "still running" in x["text"]), (not still, bool(still)))
    check("before: withdrawn from 1 April 2009, although all three actions were open", look(E4, SL2, bundle("4845::docu-0", "2009-04-01"))[:2], (OPEN, False))
    check("a period that begins inside and ends after the last day is not settled", look(E5, SL3, bundle("4845::docu-0", "2010-03-01", "2010-05-31"))[0], OPEN)
    check("... one within the days is", look(E5, SL3, bundle("4845::docu-0", "2009-10-01", "2009-10-31"))[0], RULE)

    print("the restatement in 5073 follows the same scheme")
    for d, role in (("2009-07-02", RULE), ("2009-10-01", RULE), ("2010-03-31", RULE), ("2010-04-01", OPEN)):
        check(f"5073, {d}", look(E5, SL3, bundle("5073::clau-25", d))[0], role)

    print("nothing else moves")
    others = [r for r in qual.values() if r["qualification"]["kind"] != "steps"]
    same = lambda r, d: [look(E4, SL2, bundle(r["chunk_id"], d)), look(E5, SL3, bundle(r["chunk_id"], d))]
    moved = [(r["row_id"], d) for r in others for d in ("2013-06-01", "2016-06-01", "2019-12-15", "2026-01-15", "2026-09-12") for a, b in [same(r, d)] if a != b]
    check(f"the other {len(others)} qualified rows, on five days each", moved, [])
    check("rows whose rule this is", sorted(r["row_id"] for r in qual.values() if r["qualification"]["kind"] == "steps"), ["4845::docu-0", "5073::clau-25", "5073::clau-26"])
    check("the register and its days are untouched", (qual["4845::docu-0"]["last_day"], qual["4845::docu-0"]["valid_until"], qual["4845::docu-0"]["qualification"]["settled_through"]), (None, None, "2009-03-31"))
    check("the older versions still answer as before", SL2.standing(qual["4845::docu-0"], date(2009, 7, 1), date(2009, 7, 1))["text"].startswith("This passage is limited in time, and whether it applied"))

    print("the parts of revision 4 of the component")
    check("evidence, status layer and versions are the new ones, the rest is that of revision 3", (C4.S._M.E2 is E5, C4.S._M.ST6 is SL3, C4.S._M.V6 is C3.S._M.V6, C4.S._M.AB6 is C3.S._M.AB6, C4.S._M.C4 is C3.S._M.C4, {k for k in C4.VERSIONS if C4.VERSIONS[k] != C3.VERSIONS[k]}),
          (True, True, True, True, True, {"component", "status_layer", "evidence_layer"}))
    check("no search library and no model library was loaded", [m for m in ("qdrant_client", "torch", "sentence_transformers", "transformers") if m in sys.modules], [])
    print("PASS" if not bad else f"{bad} FAILED")
    return bad


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
