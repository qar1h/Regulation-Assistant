"""Index revision 3 from the store to the evidence (C91, C92, C109, C114). Real entries, the real store, cached vectors, no model.

    python -m tests.test_validity_pipeline_v3
"""
from datetime import date

from src.index import build_index as X
from src.index import build_index_v2 as I2
from src.index import build_index_v3 as I3
from src.retrieve import query_parser as qp
from src.retrieve import search_v3 as S3
from src.retrieve import validity as V
from tests.rig_v3 import Rig, cards, supports

DRAFTS = {1149, 1330, 3543}
CUTS = {"11442::docu-0": ("11442::docu-0|minus:11442::docu-0#2-3", "2019-03-31", "2019-04-01"),
        "11949::clau-2": ("11949::clau-2|minus:11949::clau-2#2.2-last-sentence", "2023-03-31", "2023-04-01")}


def main():
    bad = 0

    def check(label, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))
    rig = Rig()
    data, rt = rig.data, rig.retriever

    print("the store")
    wrong, back = [], []
    for d in I3.DATES:
        for c in V.CONFIGS:
            want = {e.entry_id for e in data.entries if e.covers(d, c)}
            if X.eligible_ids(rt.dense.client, d, c) != want:
                wrong.append((str(d), c.value))
            if {data.by_id[i].document_id for i in want} & DRAFTS:
                back.append((str(d), c.value))
    check(f"the filter admits exactly the eligible entries ({len(I3.DATES)} dates, {len(V.CONFIGS)} configurations)", wrong, [])
    check("no draft is admitted on any of them", back, [])
    old = {e.entry_id: e for e in I2.load_entries()}
    new = {e.entry_id: e for e in data.entries}
    check("only the two cut entries are new, and nothing is lost", (set(new) - set(old), set(old) - set(new)), ({c[0] for c in CUTS.values()}, set()))
    check("every entry but the two whole texts is that of revision 2, dates and text",
          sorted(i for i in old if (new[i].text, new[i].windows, new[i].text_hash) != (old[i].text, old[i].windows, old[i].text_hash)), sorted(CUTS))
    check("the first cache holds no vector for the cut texts, so it cannot stand in for them", [I2.cached_hashes()[1](new[c[0]].text_hash) for c in CUTS.values()], [False, False])
    for whole, (cut, last, after) in CUTS.items():
        on = lambda d: [i for i in (whole, cut) if new[i].covers(date.fromisoformat(d), V.DEFAULT_CONFIG)]
        check(f"{whole}: whole on its last day, cut on the next", (on(last), on(after)), ([whole], [cut]))
        lapsed = next(r["text"] for r in V._rows(V.ROOT / V.TEMPORARY_FILE) if r["row_id"] == cut.split("minus:")[1])
        check("... and the lapsed words are in the whole text only", (lapsed in new[whole].text, lapsed in new[cut].text), (True, False))

    print("one text for dense search, BM25 and evidence")
    q = {"11442::docu-0": "To what share of capital funds may bank exposure to a single NBFC go on {}?", "11949::clau-2": "What moratorium on loan instalments did lending institutions have on {}?"}
    say = {"2019-03-31": "31 March 2019", "2019-04-01": "1 April 2019", "2023-03-31": "31 March 2023", "2023-04-01": "1 April 2023"}
    for whole, (cut, last, after) in CUTS.items():
        for d, want in ((last, whole), (after, cut)):
            o = rig.ask(q[whole].format(say[d]), want)
            texts = {c["text"] for n in ("b5", "b7") for c in o[n]["cards"] for ci in c["citations"] if ci["document_id"] == new[whole].document_id and ci["chunk_id"] == whole}
            check(f"{d}: the evidence holds the text of {want}, character for character", (texts, o["problems"]), ({new[want].text}, []))
    print("the lapsed words")
    o = rig.ask(q["11442::docu-0"].format("1 June 2019"), "11442::docu-0")
    x = [(r["unit_id"], r["role"], r["decision_reason"], tuple(r["may_support"])) for r in o["b7"]["excluded_records"] if r["document_id"] == 11442]
    check("11442: told as a period that ended, beside the standing paragraph", (x, supports(o, 11442)), ([("11442::docu-0#2-3", "excluded_legal_end", "temporary_period_ended", ("temporary_period_claim",))], True))
    t = [r for r in o["b7"]["temporary_periods"] if r["last_day"] == "2019-03-31"]
    check("... with its last day and the circular that states it", (len(t), t and t[0]["end_stated_in"]), (1, 11442))

    print("everything that revision 2 corrected")
    o = rig.ask("What was the minimum net owned fund of Rs 200 lakh for deposit taking NBFCs on 1 January 2008?", next(i for i in rig.hash if i.startswith("4243::")))
    check("a draft is in no card", (cards(o) & DRAFTS, o["problems"]), (set(), []))
    ask = "What relaxation of the minimum holding period applied to NBFC securitisation on {}?"
    seen = {d: (11422 in cards(o := rig.ask(ask.format(d), "11422::docu-0")), o["problems"]) for d in ("28 November 2018", "29 November 2018", "30 June 2020", "1 July 2020")}
    check("11422 is evidence from its first to its last day only", seen, {"28 November 2018": (False, []), "29 November 2018": (True, []), "30 June 2020": (True, []), "1 July 2020": (False, [])})

    print("dates that were not read whole (C109, C114)")
    before = dict(rt.counters)
    for text in ("What changed in the holding period between July to September of 2021 and May 2023?", "What holding period applied from 1 to 30 September 2021?", "What holding period applied between July and 30 September 2021?"):
        for name, parser in (("guarded parser", S3.parse), ("a caller with the frozen parser", qp.parse)):
            s5 = rig.ask(text, "11422::docu-0", parser)["s5"]
            check(f"{text[:62]}... ({name})", (s5["state"], s5["searches"], s5["endpoints"]), ("needs_clarification", {}, []))
    check("no search was run for any of them", rt.counters["searches_run"], before.get("searches_run"))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
