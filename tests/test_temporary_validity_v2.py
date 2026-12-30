"""The supporting-source register and revision 2 of the temporary-validity register (S9; reconciled independent review). No model.

    python -m tests.test_temporary_validity_v2
"""
import copy
import json
from datetime import date

from src.parse import build_temporary_validity as B1
from src.parse import build_temporary_validity_v2 as B
from src.parse import build_validity_sources as VS

REVIEW = B.ROOT / "data/notes/temporal_review/independent/proposed-registry-reconciliation.json"


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))

    def refuses(f):
        try:
            f()
            return False
        except ValueError:
            return True

    print("supporting sources")
    src = VS.build()
    check("five, each with hash, official address, date and identity found in the saved page", (len(src), all(s["sha256"] and s["url"].startswith("https://www.rbi.org.in") or s["url"].startswith("https://rbi.org.in") for s in src), all(s["identity_quotes"] for s in src)), (5, True, True))
    check("none is searchable, none is a corpus document, none is younger than the snapshot", ([s["searchable"] for s in src], [s["published"] <= "2026-09-12" for s in src]), ([False] * 5, [True] * 5))
    check("a changed page is refused", refuses(lambda: VS.build([{**VS.SOURCES[0], "sha256": "0" * 64}])))
    check("a wrong identity is refused", refuses(lambda: VS.build([{**VS.SOURCES[0], "identity_quotes": ["RBI/1999-00/1"]}])))

    rows = B.build()
    by = {r["row_id"]: r for r in rows}
    r1 = {r["row_id"]: r for r in B1.build()}
    print("against revision 1")
    check("revision 1 is not touched and still builds as it was", B1.OUT.read_text(encoding="utf-8") == B1.render(list(r1.values())))
    kept = [i for i in r1 if i not in ("4845::docu-0", "4716::docu-0")]
    same = ("last_day", "valid_until", "end_state", "text", "evidence", "extensions", "end_stated_in")
    check("its other eight rows keep their dates, texts and evidence", [i for i in kept if any(by[i][k] != r1[i][k] for k in same)], [])
    check("the two that waited for an embedding are applied", [by[i]["applied"] for i in ("11442::docu-0#2-3", "11949::clau-2#2.2-last-sentence")], ["provision_unit"] * 2)
    check("4845 has no hard end any more", (by["4845::docu-0"]["applied"], by["4845::docu-0"]["valid_until"]), ("qualified", None))

    print("the cuts, against the reconciliation")
    d = json.loads(REVIEW.read_text(encoding="utf-8"))
    want = {p["row_id"]: p for p in d["primary_rows"] if p["eligibility_changes"]}
    new = {i: r for i, r in by.items() if r["applied"] in ("chunk_end", "provision_unit") and i not in r1}
    check("exactly the three confirmed rows, with the reviewer's words, places and days",
          {i: (r["text"], [r["start_char"], r["end_char"]], r["last_day"], r["valid_until"]) for i, r in new.items()}, {i: (p["text"], p["chunk_source_span"], p["last_day"], p["first_ineligible_day"]) for i, p in want.items()})
    ctx = B.Context.load()
    for x in d["shortened_texts"]:
        r = next(r for r in new.values() if r["chunk_id"] == x["chunk_id"])
        t = ctx.chunks[x["chunk_id"]]["text"]
        check(f"{x['chunk_id']}: what is left is what the reviewer read", "".join(t[a:b] for a, b in x["source_segments"]) == x["text"] and r["text"] not in x["text"])
    check("the plan of item (iii) stays in both security-receipt passages", [sum("(iii) " in x["text"] and "board approved plan" in x["text"] for x in d["shortened_texts"])], [2])
    check("the day computed from a financial year is marked as computed", [by[i]["stated_period"]["basis"] for i in want if i.startswith("129")], ["computed_from_a_stated_financial_year"] * 2)

    print("what is qualified and never cut")
    check("every primary row has a disposition here", [p["row_id"] for p in d["primary_rows"] if not any(r["primary_id"] == p["primary_id"] for r in rows)], [])
    check("every additional record too", [a["id"] for a in d["additional_records"] if not any(a["id"] in r["review_records"] for r in rows)], [])
    q = [r for r in rows if r["applied"] == "qualified"]
    check("no qualified row has a date that ends eligibility", [r["row_id"] for r in q if r["valid_until"] is not None], [])
    s = by["4845::docu-0"]["qualification"]
    check("the liquidity scheme: three actions with their own days, from the RBI review of October 2009", [(x["last_day"], x["source_id"]) for x in s["steps"]], [("2009-09-30", "liquidity-2009-second-extension"), ("2009-12-31", "liquidity-2009-second-extension"), ("2010-03-31", "liquidity-2009-second-extension")])
    check("... and both parts of paragraph 32 of 5073 have the same", [by[f"5073::clau-{i}"]["qualification"]["steps"] == s["steps"] for i in (25, 26)], [True, True])
    check("the ban on write-back is outside the qualified words", ["write-back" in by[i]["text"] for i in ("8195::clau-8.1#ap-add-back", "9012::clau-7#ap-add-back")], [False, False])
    t = by["13028::clau-66"]["qualification"]
    check("trade relief: two windows, not one", [(x["last_day"], x["source_id"]) for x in t["steps"]], [("2025-12-31", "trade-2025"), ("2026-06-30", "trade-2026")])
    check("... follow-on duties are kept apart, with their own quotations", {x["what"] for x in t["continues"]} >= {"repayment of a funded interest term loan", "liquidation of packing credit"})
    ap = by["8195::clau-8.1#ap-add-back"]["qualification"]
    check("the Andhra Pradesh add-back: annual steps, no daily end", ([(x["year"], x["per_cent"]) for x in ap["annual"]], ap["settled_through"], by["8195::clau-8.1#ap-add-back"]["last_day"]),
          ([("2012-13", 100), ("2013-14", 80), ("2014-15", 60), ("2015-16", 40), ("2016-17", 20), ("2017-18", 0)], "2017-02-28", None))
    check("the monthly return of 4716 and 5073 is outside the qualified words", ["monthly return" in by[i]["text"] for i in ("4716::docu-0#permission", "5073::clau-23#permission")], [False, False])
    check("the ban on other subsidy receivables is outside the qualified words", ["No other subsidy" in by[i]["text"] for i in ("13124::clau-159#fertilizer", "13156::clau-169#fertilizer")], [False, False])

    print("what a period makes of a row")
    st = lambda i, a, b=None: B.standing(by[i], date.fromisoformat(a), date.fromisoformat(b or a))
    check("4845: settled, then open", [st("4845::docu-0", x)["state"] for x in ("2009-02-18", "2009-03-31", "2009-04-01", "2012-01-01")], ["in_its_period", "in_its_period", "validity_unresolved", "validity_unresolved"])
    x = st("4845::docu-0", "2009-11-01")
    check("... each action on its own: papers closed, purchases open", [y["standing"] for y in x["steps"]], ["passed", "open", "open"])
    check("... on both sides of each day", [[st("4845::docu-0", x)["steps"][n]["standing"] for x in ds] for n, ds in enumerate((("2009-09-29", "2009-09-30", "2009-10-01"), ("2009-12-30", "2009-12-31", "2010-01-01"), ("2010-03-30", "2010-03-31", "2010-04-01")))], [["open", "open", "passed"]] * 3)
    check("a period across a last day is told as such", st("4845::docu-0", "2009-12-01", "2010-01-31")["steps"][1]["standing"], "within_the_period")
    check("trade relief on both sides of both days", [[y["standing"] for y in st("13028::clau-66", x)["steps"]] for x in ("2025-12-31", "2026-01-01", "2026-06-30", "2026-07-01", "2026-09-12")], [["open", "open"], ["passed", "open"], ["passed", "open"], ["passed", "passed"], ["passed", "passed"]])
    check("fertilizer finance: no end in the source, always open", st("13124::clau-159#fertilizer", "2026-09-12")["state"], "validity_unresolved")
    check("the renewal of deposits: a confirmed end, not an open one", [st("9623::clau-4#renewal", x)["state"] for x in ("2016-03-30", "2016-03-31", "2016-04-01")], ["in_its_period", "in_its_period", "own_end_passed"])
    check("the words for a reader name day and source, and call nothing an established end that is not", ("31 December 2009" in x["text"], "not established" in st("4845::docu-0", "2012-01-01")["text"]), (True, True))

    print("the checks refuse")

    def with_(i, f):
        es = copy.deepcopy(B.ENTRIES)
        f(next(e for e in es if e["row_id"] == i))
        return lambda: B.build(entries=es)
    check("another last day for a cut", refuses(with_("417::clau-28#7.6-higher-limit", lambda e: e.update(last_day="2003-03-31"))))
    check("another last day for a step", refuses(with_("4845::docu-0", lambda e: e["qualification"]["steps"][0].update(last_day="2010-09-30"))))
    check("a quotation that is not in the supporting page", refuses(with_("13028::clau-66", lambda e: e["qualification"]["steps"][0].update(quote="falling due until December 31, 2025"))))
    check("another percentage of the annex", refuses(with_("8195::clau-8.1#ap-add-back", lambda e: e["qualification"]["annual"][2].update(per_cent=50))))
    check("a computed day that is not the end of the named financial year", refuses(with_("12952::clau-2.15#83-proviso-i", lambda e: e.update(last_day="2026-03-30"))))
    check("a qualified row with a date that would end eligibility", refuses(with_("4845::docu-0", lambda e: e.update(last_day="2010-03-31"))))
    print("the files")
    check("both are current", (VS.OUT.read_text(encoding="utf-8") == B1.render(src), B.OUT.read_text(encoding="utf-8") == B1.render(rows)), (True, True))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
