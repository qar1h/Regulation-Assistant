"""S8-B: revision 2 of the claim check (`src/generate/claim_check2.py`). No model is loaded.

    python -m tests.test_claim_check2 [--show]
"""
import collections
import json
import sys

from src.generate import claim_check as CC
from src.generate import claim_check2 as C2
from tests import claim_cases, claim_cases_r7, claim_cases_r7_heldout, claim_cases_r7_heldout2, claim_cases_second, claim_cases_third
from tests import preserved_labels, preserved_outputs, quoted_sentences
from tests import r7_fixtures as F
from tests.test_claim_check import answer
from tests.test_claim_check import evidence as old_evidence

WANT = {"show": "consistent", "qualify": "unresolved", "withhold": "violation"}


def second(cid, cache={}):
    """An r6 development case as Evidence2."""
    if cid not in cache:
        e = old_evidence(cid)
        cache[cid] = C2.Evidence2(e.gi, {"labels": e.labels}, e.relations, {"names": e.names})
    return cache[cid]


def development(cid):
    return next((m.evidence(cid) for m in (claim_cases_r7_heldout, claim_cases_r7_heldout2) if cid in m.CASES), None) or F.evidence(cid)


def table(rows, ev):
    """(counts, [(case, field, text, want, outcome, findings)]) of the rows that differ from their label."""
    n, off = collections.Counter(), []
    for cid, field, cites, text, want, *_ in rows:
        want = want.split(">")[-1]
        r = C2.check_item(ev(cid), field, text, cites)
        got = r["outcome"]
        n["statements"] += 1
        n["wrong shown plainly"] += want == "withhold" and got == "consistent"
        n["wrong shown with a condition"] += want == "withhold" and got == "unresolved"
        n["right withheld"] += want != "withhold" and got == "violation"
        n["right qualified without need"] += want == "show" and got == "unresolved"
        n["shown without its condition"] += want == "qualify" and got == "consistent"
        if got != WANT[want]:
            off.append((cid, field, text, want, got, [(f["check"], f["outcome"][:5], f["why"][:120]) for f in r["findings"]]))
    return {k: v for k, v in n.items() if v or k == "statements"}, off


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)

    print("the r7 table")
    for cid, cites, text, want, by in claim_cases_r7.ROWS:
        r = C2.check_item(development(cid), "claims", text, cites)
        codes = [f["check"] for f in r["findings"] if f["outcome"] == r["outcome"]]
        if not (r["outcome"] == WANT[want] and (by is None or by in codes)):
            check(f"{cid} {text[:90]}", (r["outcome"], [(f["check"], f["outcome"], f["why"]) for f in r["findings"]]), (WANT[want], by))
    n, off = table([(c, "claims", ci, t, w) for c, ci, t, w, _ in claim_cases_r7.ROWS], development)
    print("  ", n)
    check("every statement gets its label", len(off), 0)

    print("the r6 tables, read by the r7 checks")
    for name, rows in (("first", claim_cases.ROWS), ("second", claim_cases_second.ROWS), ("third", claim_cases_third.ROWS)):
        n, off = table(rows, second)
        print("  ", name, n)
        if "--show" in sys.argv:
            for o in off:
                print("      ", *o, sep=" | ")

    print("the two held-out tables, with the rules as they are now. Nothing depends on these numbers; the only first runs are in r7/heldout-*-first-run.txt")
    for name, m in (("first (6 of its 25 rows are now in the development table)", claim_cases_r7_heldout), ("second (1 of its 23 rows is)", claim_cases_r7_heldout2)):
        print("  ", name, table([(c, "claims", ci, t, w) for c, ci, t, w in m.ROWS], m.evidence)[0])

    print("the saved r6 responses of the earlier development cases, against their hand-made labels")
    n = collections.Counter()
    for run, case, text, _ in preserved_outputs.runs():
        if run in preserved_labels.TRUNCATED:
            continue
        for (field, t, ci), lab in zip(preserved_outputs.texts(json.loads(text)), preserved_labels.LABELS[run].split(), strict=True):
            if field == "claims":
                n[lab, C2.check_item(second(case), field, t, ci)["outcome"]] += 1
    bad = {k: v for k, v in n.items() if (k[0] in "WC") != (k[1] == "violation")}
    print("  ", dict(n))
    check("no wrong claim is shown, no right one withheld", bad, {})

    print("the sources' own sentences")
    seen, odd, lost = set(), [], collections.Counter()
    for f in ("inputs", "acceptance_inputs"):
        for cid, c in json.load(open(f"data/benchmark/s8b/r6/{f}.json", encoding="utf-8"))["cases"].items():
            ev = C2.Evidence2(*(c[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")))
            for s, x in ev.sources.items():
                for q in map(str.strip, quoted_sentences._END.split(x["text"])):
                    key = (q, x["document_id"], x["segment_id"])
                    if not 40 <= len(q) <= C2.BOUNDS["claim_text"] or key in seen:
                        continue
                    seen.add(key)
                    r = C2.check_item(ev, "claims", q, [s])
                    lost[r["outcome"]] += 1
                    if r["outcome"] == "violation" and {g["check"] for g in r["findings"] if g["outcome"] == "violation"} - {"disputed", "institution"}:
                        odd.append((cid, s, q[:80], r["findings"]))
                    m = quoted_sentences._FIGURE.search(q)
                    if m:
                        lost["with a changed figure"] += 1
                        lost["with a changed figure, not withheld"] += C2.check_item(ev, "claims", q[:m.start(1)] + str(int(float(m[1])) + 37) + q[m.end(1):], [s])["outcome"] != "violation"
    print("  ", dict(lost))
    check("a quoted sentence is refused only for a defect or for another group", odd, [])
    check("a changed figure is refused, with at most one exception in the whole set", lost["with a changed figure, not withheld"] <= 1)
    return failures, check


if __name__ == "__main__":
    f, _ = main()
    print(f"\n{'FAILED: ' + str(len(f)) if f else 'all passed'}")
    sys.exit(1 if f else 0)
