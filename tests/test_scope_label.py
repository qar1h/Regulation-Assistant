"""S8-B: the institution-scope label (`src/generate/scope_label.py`, C75). No model is loaded.

    python -m tests.test_scope_label

B01's regression: its first citation comes from Directions that say they apply to Housing Finance
Companies. The evidence bundle knew that; the generation input kept only "explicit_applicable".
"""
import copy
import json
import sys
from datetime import date as D
from pathlib import Path

from src.generate import generation_input as GI
from src.generate import scope as S2
from src.generate import scope_v1 as SC            # revision 1 of the label reads revision 1 of the scope
from src.generate import scope_label as SL
from tests.test_evidence import CHUNKS, FULLREG, SDOCS, inst, pq, q, run

ROOT = Path(__file__).resolve().parents[1]
S8B = ROOT / "data" / "benchmark" / "s8b"


def raises(f, exc=Exception):
    try:
        f()
    except exc:
        return True
    return False


def label(ix, doc, *cats, chunk=None, clause="5. Some clause"):
    return SL.label(ix.member_scope(doc, chunk or f"{doc}::clau-5", clause, [q(*c) if isinstance(c, tuple) else q(c) for c in cats]))


def outcome(lb):
    return [(c["question_category"], c["outcome"]) for c in lb["comparison"]]


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(name)

    ix = SC.ScopeIndex(CHUNKS, SDOCS)
    print("one label per kind of scope")
    lb = label(ix, 602, "nbfc")
    check("supported scope: the stated category, a match, and the quoted statement as provenance",
          (lb["state"], [c["category"] for c in lb["stated_categories"]], outcome(lb), lb["statement"]["chunk_id"],
           "every Non-Banking Financial Company" in lb["statement"]["quote"]),
          ("stated", ["nbfc"], [("nbfc", "match")], "602::clau-2", True))
    lb = label(ix, 601, "nbfc")
    check("overlapping categories: HFC Directions against an NBFC question stay HFC, never a match and never a mismatch",
          ([c["category"] for c in lb["stated_categories"]], outcome(lb), lb["comparison"][0]["basis"]),
          (["hfc"], [("nbfc", "overlap_not_established")], SC.OVERLAP[frozenset({"hfc", "nbfc"})]))
    check("...and the exception the statement makes is kept, marked as not located",
          lb["exceptions_not_located"], ["directions contained in Chapter IX"])
    lb = label(ix, 607, "nbfc")
    check("narrower scope: NBFC-Factors keep their sub-type, so the label is not NBFCs in general",
          ([(c["category"], c["detail"]) for c in lb["stated_categories"]], outcome(lb)),
          ([("nbfc", "qualified:factor")], [("nbfc", "overlap_not_established")]))
    lb = label(ix, 603, "nbfc")
    check("incompatible scope: a bank rule against an NBFC question is a mismatch, with the bank category shown",
          ([c["category"] for c in lb["stated_categories"]], outcome(lb)), (["bank"], [("nbfc", "mismatch")]))
    lb = label(ix, 606, "hfc")
    check("unknown scope stays unknown, even when the title names the institution (606, 608)",
          [(x["state"], x["stated_categories"], x["statement"], outcome(x)) for x in (lb, label(ix, 608, "hfc"))],
          [("not_stated", [], None, [("hfc", "scope_not_established")])] * 2)
    check("the title's wording appears nowhere in the label",
          "Housing Finance Compan" in json.dumps(label(ix, 608, "hfc")), False)
    lb = label(ix, 605, "nbfc")
    check("an ambiguous statement ('every auditor of an NBFC') is unsettled: the category is only mentioned",
          (lb["state"], lb["stated_categories"], [c["category"] for c in lb["mentioned_categories"]], bool(lb["ambiguity"]),
           outcome(lb)), ("unsettled", [], ["nbfc"], True, [("nbfc", "scope_not_established")]))
    lb = label(ix, 604, "nbfc")
    check("an enumerated list is unsettled, never explicit", (lb["state"], lb["stated_categories"]), ("unsettled", []))

    two = SC.ScopeIndex(CHUNKS + [{"chunk_id": "610::clau-2", "document_id": 610, "clause_ref": "Applicability", "part_index": 1,
                                   "text": "These Directions shall apply to Housing Finance Companies and Small Finance Banks."}],
                        {**SDOCS, 610: {"title": "x"}})
    lb = label(two, 610, "nbfc", ("bank", "small_finance_bank"), "hfc")
    check("multiple categories: all are kept, and each asked group has its own outcome",
          ([c["category"] for c in lb["stated_categories"]], outcome(lb)),
          (["hfc", "bank"], [("nbfc", "overlap_not_established"), ("bank", "match"), ("hfc", "match")]))

    lb = label(ix, 601, "hfc", chunk="601::clau-9", clause=CHUNKS[1]["clause_ref"])
    check("a passage that excludes part of a group keeps the exclusion and its limit",
          (lb["state"], lb["passage_exclusion"]["subset_qualifier"], outcome(lb)),
          ("stated_with_passage_exclusion", "in Upper Layer", [("hfc", "overlap_not_established")]))

    print("nothing is invented; the bundle is untouched")
    rec = ix.member_scope(601, "601::clau-5", "x", [q("nbfc")])
    before = copy.deepcopy(rec)
    SL.label(rec)
    check("the scope record is not modified", rec, before)
    check("a scope status this version does not know is refused", raises(lambda: SL.label({**rec, "status": "probably"}), SL.ScopeLabelError))
    check("a revision-2 scope record is refused: this label has no place for its exclusions",
          raises(lambda: SL.label(S2.ScopeIndex(CHUNKS, SDOCS).member_scope(602, "602::clau-5", "x", [q("nbfc")])), SL.ScopeLabelError))
    check("an explicit status without a quoted statement is refused", raises(lambda: SL.label({**rec, "source": None}), SL.ScopeLabelError))
    check("an explicit status without a category is refused", raises(lambda: SL.label({**rec, "categories": []}), SL.ScopeLabelError))

    print("labels for a whole bundle")
    T = run(inst(pq("What did the guidelines say on lending against shares?", as_of=D(2020, 1, 1)), ("nbfc", "positive", None)), sc=S2.Revision1Index(CHUNKS, SDOCS))
    b, gi = T["b7"], GI.build(T["b7"], FULLREG)
    before = json.dumps(b, default=str)
    L = SL.labels(b)
    check("one label for every citation, tied to its document",
          ({k: v["document_id"] for k, v in L["labels"].items()} ==
           {s["citation_id"]: s["document_id"] for e in gi["evidence"] for s in e["sources"]}, bool(L["labels"])), (True, True))
    check("the bundle is not modified", json.dumps(b, default=str) == before)
    check("labels agree with the generation input", SL.check(L, gi), [])

    def neg(name, mutate, word):
        x = copy.deepcopy(L)
        mutate(x["labels"])
        check(name, any(word in p for p in SL.check(x, gi)))
    k = next(iter(L["labels"]))
    neg("a missing label is caught", lambda d: d.pop(k), "no label")
    neg("a label on another document is caught", lambda d: d[k].update(document_id=999), "document")
    neg("a changed outcome is caught", lambda d: d[k]["comparison"][0].update(outcome="match"), "outcome")
    neg("unknown turned into explicit is caught", lambda d: d[k].update(state="stated"), "state")

    print("B01, as benchmarked (r2)")
    old = json.loads((S8B / "r2" / "cases_prepared.json").read_text(encoding="utf-8"))["B01"]["generation_input"]
    s = old["evidence"][0]["sources"][0]
    check("r2 shows the loss: explicit, but never says to whom", (s["citation_id"], s["scope"]),
          ("E1.1", {"status": "explicit_applicable", "question_comparison": [
              {"question_category": "nbfc", "outcome": "overlap_not_established"}]}))
    real = SC.ScopeIndex.load()
    lb = SL.label(real.member_scope(s["document_id"], "12939::clau-19", s["clause_ref"], SC.question_categories(old["task"])))
    check("the label restores it: HFCs, quoted from the document's own applicability clause, NBFC still not established",
          ([c["category"] for c in lb["stated_categories"]], lb["statement"]["chunk_id"],
           "shall be applicable to Housing Finance Companies" in lb["statement"]["quote"], outcome(lb)),
          (["hfc"], "12939::clau-3", True, [("nbfc", "overlap_not_established")]))
    lb = SL.label(real.member_scope(12957, "12957::clau-9", "x", [q("nbfc")]))
    check("the NBFC credit Directions' enumerated list is not turned into an explicit scope",
          (lb["state"], lb["stated_categories"]), ("unsettled", []))
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
