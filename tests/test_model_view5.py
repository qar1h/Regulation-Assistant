"""S8-B: the revision-5 input text (`src/generate/model_view5.py`). No model is loaded.

    python -m tests.test_model_view5
"""
import copy
import json
import sys

from src.generate import model_view4 as V4
from src.generate import model_view5 as V5
from tests import r7_fixtures as F

K = ("generation_input", "scope_labels", "relation_labels", "record_names")
OLD = ("These sources are stated for other kinds", "None of the statements shows")


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:700] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)

    def view(name):
        x = F.loaded(name)
        return V5.render(*(x[k] for k in K)), [x[k] for k in K]
    notes = lambda v: [ln for ln in v["text"].split("\n") if ln.startswith("note ") and ("cover" in ln)]

    v, a = view("GRID")                                         # each group is covered in one of the two periods
    check("a gap is told for its own group and period", notes(v), [
        'note first_period "No rule text supplied for this period is shown to cover housing finance companies (HFCs)." | sources E1.1',
        'note second_period "No rule text supplied for this period is shown to cover banks." | sources E2.1'])
    check("the general notes are gone", [w for w in OLD if w in v["text"]], [])
    check("the old text had them", any(w in V4.render(*a)["text"] for w in OLD))
    v, a = view("RAFT")                                         # the question has the statement's own condition
    check("the group is covered as asked", ("asked_group bank covered" in v["text"], "covered_only_in_part" in v["text"], notes(v)), (True, False, []))
    v, a = view("ALLB")
    check("without the condition in the question it is covered only in part", ("covered_only_in_part" in v["text"], notes(v)),
          (True, ['note asked_date "The rule text supplied for this period covers only a part of banks. See covers_part." | sources E1.1']))
    v, a = view("OTHER")
    check("a rule for another group", notes(v), ['note asked_date "No rule text supplied for this period is shown to cover NBFCs." | sources E1.1'])
    v, a = view("TWO")
    check("nothing to say, nothing changed", (v["text"], v["changes"]), (V4.render(*a)["text"], []))

    print("the checker")
    for name in F.CASES:
        v, a = view(name)
        bad = V5.check(v, *a)
        if bad:
            check(f"{name} is read back", bad, [])
    check("all invented cases are read back", True)
    v, a = view("GRID")
    for name, old, new in (("another group", "housing finance companies (HFCs).", "NBFCs."), ("another period", "note first_period \"No", "note second_period \"No"),
                           ("a changed figure", "every 6 days", "every 7 days")):
        w = copy.deepcopy(v)
        w["text"] = w["text"].replace(old, new, 1)
        w["changes"] = json.loads(json.dumps(w["changes"]).replace(json.dumps(old)[1:-1], json.dumps(new)[1:-1], 1))
        check(f"{name} is found", V5.check(w, *a) != [])
    w = copy.deepcopy(v)
    dropped = next(ln for ln in w["text"].split("\n") if "shown to cover banks" in ln)
    w["text"] = w["text"].replace(dropped + "\n", "")
    w["changes"] = [c for c in w["changes"]]
    check("a dropped note is found", V5.check(w, *a) != [])
    v, a = view("ALLB")
    w = copy.deepcopy(v)
    w["text"] = w["text"].replace("asked_group bank covered_only_in_part", "asked_group bank covered")
    check("a group made wider is found", V5.check(w, *a) != [])

    print("the frozen inputs")
    n = 0
    for f in ("r6/inputs.json", "r6/acceptance_inputs.json"):
        for cid, c in json.load(open(f"data/benchmark/s8b/{f}", encoding="utf-8"))["cases"].items():
            v = V5.render(*(c[k] for k in K))
            bad = V5.check(v, *(c[k] for k in K))
            n += bad == [] and v["can_cite"] == c["view"]["can_cite"]
            if bad:
                print("  ", cid, bad[:3])
    check("all 21 development inputs are rendered and read back", n, 21)
    return failures


if __name__ == "__main__":
    f = main()
    print(f"\n{'FAILED: ' + str(len(f)) if f else 'all passed'}")
    sys.exit(1 if f else 0)
