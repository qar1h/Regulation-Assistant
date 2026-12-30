"""S8-B: the claim checker on the preserved benchmark outputs (4B, 8B, 14B), against hand labels.

    python -m tests.test_preserved_outputs [--show]
"""
import json
import sys

from src.generate import claim_check as CC
from tests.preserved_labels import LABELS, TRUNCATED
from tests.preserved_outputs import runs, texts
from tests.test_claim_check import evidence

WANT = {"S": "consistent", "Q": "unresolved", "W": "violation", "C": "violation"}


def measure():
    """(rows, counts): false acceptance and false rejection are counted apart."""
    rows, n = [], {"texts": 0, "claims": 0, "false_acceptance": 0, "false_rejection": 0, "shown_without_its_condition": 0, "qualified_without_need": 0, "withheld_only_by_contract": 0, "agree": 0}
    for run, case, text, why in runs():
        if run in TRUNCATED:
            continue
        for i, ((field, t, cites), lab) in enumerate(zip(texts(json.loads(text)), LABELS[run].split(), strict=True)):
            r = CC.check_item(evidence(case), field, t, cites)
            got, want = r["outcome"], WANT[lab]
            n["texts"] += 1
            n["claims"] += field == "claims"
            n["agree"] += got == want
            n["false_acceptance"] += lab in "WC" and got != "violation"
            n["false_rejection"] += lab in "SQ" and got == "violation"
            n["shown_without_its_condition"] += lab == "Q" and got == "consistent"
            n["qualified_without_need"] += lab == "S" and got == "unresolved"
            n["withheld_only_by_contract"] += lab == "C" and got == "violation"
            rows.append({"run": run, "n": i, "field": field, "text": t, "cites": cites, "label": lab, "outcome": got, "findings": r["findings"]})
    return rows, n


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(name)
    seen = {}
    for run, case, text, why in runs():
        seen[run] = CC.read_output(text, why)[0]
    check("every stored answer is labelled or cut", sorted(seen), sorted([*LABELS, *TRUNCATED]))
    check("a cut answer fails as a whole", [seen[r] for r in TRUNCATED], [None] * len(TRUNCATED))
    rows, n = measure()
    for r in rows:
        if WANT[r["label"]] != r["outcome"] or "--show" in sys.argv:
            print(f"  -- {r['run']} {r['n']} {r['field']} label {r['label']} -> {r['outcome']}: {r['text'][:230]}\n       {[(f['check'], f['outcome'][:4], f['why'][:110]) for f in r['findings']]}")
    print("  ", n)
    check("no wrong text is accepted", n["false_acceptance"], 0)
    check("no right text is rejected", n["false_rejection"], 0)
    check("only the vague note of the 14B on B09 loses its condition", sorted({r["text"] for r in rows if r["label"] == "Q" and r["outcome"] == "consistent"}), ["The relationship identity is unverified."])
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
