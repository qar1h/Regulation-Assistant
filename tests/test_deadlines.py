"""The three deadlines of circular 4845 stay apart in what the model reads, in what is asked of its statements, and in the answer (review of 30 December 2026).
An open recovery deadline never keeps an ended permission to purchase open. **No index, no vectors, no model.** The form of the evidence is that of a saved
request of r7.3; passage, days and outputs are put in here.

    python -m tests.test_deadlines
"""
import copy
import json
import re
import sys

from src.generate import component4 as C4
from src.generate import component5 as C5
from src.generate import evidence_v5 as E5
from src.generate import status_layer3 as SL3

ISSUE, BUY, RECOVER = "issue of paper that the scheme could buy", "fresh purchases by the special purpose vehicle", "recovery of all dues"
DAYS = {"2009-09-30": "ooo", "2009-10-01": "poo", "2009-12-31": "poo", "2010-01-01": "ppo", "2010-02-15": "ppo", "2010-03-31": "ppo", "2010-04-01": "ppp"}
SAID = "The SPV will purchase the short term papers from eligible NBFCs-ND-SI to meet temporary liquidity mismatches."
LAST = {ISSUE: "30 September 2009", BUY: "31 December 2009", RECOVER: "31 March 2010"}


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))
    saved = json.load(open("data/benchmark/s8b/r7.3/runs/4B-R73-P01_request.json", encoding="utf-8"))["evidence"]
    qual = E5.qualified()
    texts = {c["chunk_id"]: c["text"] for c in map(json.loads, open("data/parsed/chunks.jsonl", encoding="utf-8")) if c["chunk_id"] in qual}

    def look(C, chunk, day, layered=True, question="May the special purpose vehicle still make fresh purchases of paper from NBFCs?"):
        """The saved evidence with this passage in it, asked for this day; its layer made from the register."""
        raw = json.dumps(saved).replace("2061-11-16", day).replace("2061-08-09", "2009-02-18").replace('"hfc"', '"nbfc"')
        raw = raw.replace("housing finance companies that accept mortgage applications through brokers", "NBFCs-ND-SI").replace("housing finance companies", "NBFCs-ND-SI").replace('"overlap_not_established"', '"match"')
        raw = raw.replace('"narrowed_by": "that accept mortgage applications through brokers"', '"narrowed_by": null').replace("the statement covers only part of this category: that accept mortgage applications through brokers", "stated")
        raw = raw.replace("941671::", chunk.split("::")[0] + "::").replace("941671", chunk.split("::")[0]).replace("MEREVALE-MORTGAGE-014", "RBI/2008-09/388").replace("Valuation Summaries for Broker-Introduced Mortgage Applications", "Framework for addressing the liquidity constraints of NBFCs")
        given = json.loads(raw)
        gi, text = given["generation_input"], texts[chunk]
        e = gi["evidence"][0]
        cid = e["sources"][0]["citation_id"]
        unit = {"window_end": None, "effective_from": "2009-02-18", "effective_from_status": "assumed_issue_date", "established": False}
        seg = e["segment_id"]
        bundle = {"segments": [{"segment_id": seg, "first": day, "last": day}],
                  "cards": [{"card_id": e["card_id"], "segment_id": seg, "role": E5.RULE, "supports_applicable_rule": True, "text": text,
                             "citations": [{"citation_id": cid, "document_id": int(chunk.split("::")[0]), "chunk_id": chunk, "pieces": [{"text_span": [0, len(text)]}], "units": [unit]}]}]}
        roles = E5._S._open_cards(bundle, qual)
        role = roles.get(e["card_id"], E5.RULE)
        e.update(text=text, role=role, supports_applicable_rule=role == E5.RULE)
        for s in e["sources"]:
            s["pieces"] = [{**s["pieces"][0], "text_span": [0, len(text)]}]
        gi["task"]["question"]["text"] = question
        body = {"temporary": SL3._rows(bundle, qual, {}) if layered else [], "drafts": [], "scope_notes": []}
        layer = {"status_layer_version": SL3.STATUS_LAYER3_VERSION, "evidence_layer": E5.EVIDENCE_LAYER_VERSION, **body, "sha256": C5.SL3._M.ST6._digest(body)}
        p = C.from_input(given, layer)
        notes = [x for x in p["view"]["added"]["rows"] if cid in x.split()]
        return p, cid, role, notes

    def says(p, text, cid):
        out = json.dumps({"claims": [{"cites": [cid], "text": text}] if text else [], "conflicts": [], "limits": [], "not_answered": []})
        return C5.conclude(p, C5.Generation("completed", out, "stop"))
    word = {"o": "still open", "p": "over"}
    for chunk in ("4845::docu-0", "5073::clau-25", "5073::clau-26"):
        print(chunk)
        for day, stand in DAYS.items():
            p, cid, role, notes = look(C5, chunk, day)
            if chunk != "4845::docu-0" and stand == "ooo":
                check(f"{day}: in its settled time, no note", (role, notes), (E5.RULE, []))
                continue
            note = " ".join(notes)
            if stand == "ppp":
                check(f"{day}: nothing was open, so it is background, and no action is called open", (role, len(notes), "still open" in note, "background_only" in p["request"]["messages"][-1]["content"]), (E5.UNRESOLVED, 1, False, True))
            else:
                want = {ISSUE: word[stand[0]], BUY: word[stand[1]], RECOVER: word[stand[2]]}
                check(f"{day}: the model reads how each action stood, one by one", (role, len(notes), {k: (re.search(rf"{re.escape(k)}: ([a-z ]+)", note) or [0, None])[1] for k in want}), (E5.RULE, 1, want))
                check("     ... that an open one keeps no other open, and no day that a statement could repeat", ("does not keep another one open" in note, re.findall(r"\d{4}", note.split(" | sources ")[0])), (True, []))
                check("     ... in the request itself", notes[0] in p["request"]["messages"][-1]["content"])
            r = says(p, SAID, cid)
            a = r["answer"]
            cond = " ".join(t for x in a["points_to_confirm"] for t in x["conditions"])
            check("     a statement on purchases is never a plain point; its condition has all three days", (a["points"], len(a["points_to_confirm"]), [f"{k}: the last day was {d}" in cond for k, d in LAST.items()], r["outcome"] == "answered"), ([], 1, [True] * 3, False))
            check("     ... and says for the day asked whether purchases were over", re.search(rf"{BUY}: the last day was .*?, and it (was still open|had passed)", cond)[1], "was still open" if stand[1] == "o" else "had passed")
            r = says(p, None, cid)
            t = r["text"]
            quoted = any(x["sources"] for x in r["answer"]["extracts"])
            check(f"     without a statement: no plain answer; the passage is {'quoted with the three days' if quoted else 'not quoted, since it says nothing on purchases'}", (r["outcome"] == "answered", [d in t for d in LAST.values()] if quoted else chunk), (False, [True] * 3 if quoted else "5073::clau-25"))
    p, cid, _, _ = look(C5, "4845::docu-0", "2009-10-15", layered=False)
    a = says(p, SAID, cid)["answer"]
    check("control: without the register the same statement gets no deadline, so the condition above comes from it", ("last day was" in json.dumps(a), len(a["points"] + a["points_to_confirm"])), (False, 1))
    q = qual["4845::docu-0"]
    check("the circular has no last day", (q["last_day"], q["valid_until"]), (None, None))
    old, new = look(C4, "4845::docu-0", "2010-02-15")[3], look(C5, "4845::docu-0", "2010-02-15")[3]
    check("before, the note did not say which action was over", ("over" in old[0], "over" in new[0]), (False, True))

    print("everything else is written as before")
    for f in ("P01", "P02", "P03", "P04"):
        g = json.load(open(f"data/benchmark/s8b/r7.3/runs/4B-R73-{f}_request.json", encoding="utf-8"))["evidence"]
        check(f"{f}: the request is that of the version before, to the letter", C5.from_input(g)["request"], C4.from_input(g)["request"])
    moved = []
    for rid, r in qual.items():
        if r["qualification"]["kind"] != "steps" and r["scope"] == "chunk" and r["chunk_id"] in texts:
            moved += [rid] if look(C4, r["chunk_id"], "2026-09-12")[0]["request"] != look(C5, r["chunk_id"], "2026-09-12")[0]["request"] else []
    check("so are the other passages that are limited in time", moved, [])
    check("no store and no model library was loaded", [m for m in ("qdrant_client", "torch", "sentence_transformers", "transformers") if m in sys.modules], [])
    print("PASS" if not bad else f"{bad} FAILED")
    return bad


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
