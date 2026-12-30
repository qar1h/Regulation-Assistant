"""Writes data/benchmark/s8b/r6/offline-verification.json once: how often the claim checker is wrong, by table.

    python -m tests.offline_verification <first run of the second table>
"""
import collections
import hashlib
import json
import sys
from pathlib import Path

from src.generate import claim_check as CC
from src.generate.benchmark_r6 import R6
from src.generate.benchmark_views import _write
from tests import claim_cases, claim_cases_second, claim_cases_third
from tests.preserved_labels import TRUNCATED
from tests.quoted_sentences import measure as quoted
from tests.test_claim_check import WANT, evidence
from tests.test_preserved_outputs import measure as preserved


def table(rows):
    n, wrong = collections.Counter(), []
    for cid, field, cites, text, want, *_ in rows:
        want = want.split(">")[-1]
        r = CC.check_item(evidence(cid), field, text, cites)
        got = r["outcome"]
        bad, right = want == "withhold", want != "withhold"
        n["statements"] += 1
        n["wrong_statements"] += bad
        n["right_statements"] += right
        n["false_acceptance_without_a_condition"] += bad and got == "consistent"
        n["false_acceptance_with_a_condition"] += bad and got == "unresolved"
        n["false_rejection"] += right and got == "violation"
        n["shown_without_its_condition"] += want == "qualify" and got == "consistent"
        n["qualified_without_need"] += want == "show" and got == "unresolved"
        if got != WANT[want]:
            wrong.append({"case": cid, "field": field, "text": text, "label": want, "outcome": got, "findings": r["findings"]})
    return {"counts": {k: int(v) for k, v in n.items()}, "disagreements": wrong}


def main():
    cases = {}
    for f in ("inputs", "acceptance_inputs"):
        cases.update(json.loads((R6 / f"{f}.json").read_text(encoding="utf-8"))["cases"])
    q, rejected, accepted = quoted(cases)
    rows, p = preserved()
    _write(R6 / "offline-verification.json", {
        "record_id": "s8b-offline-verification-r6", "created": "2026-12-27", "claim_check_version": CC.CLAIM_CHECK_VERSION,
        "claim_check_sha256": hashlib.sha256((Path("src/generate/claim_check.py")).read_bytes()).hexdigest(),
        "nature": "regression tests written and labelled by the agent that wrote the checker. Not independent acceptance cases, not reviewed by a person, no model was run",
        "how_to_read": "only the third table and the first runs say something about new text. The other zeros were reached by correcting the checker on the same statements",
        "first_table": {"what": "known failures of B01, B09 and A01 to A10, and right statements beside them; written before the checker", **table(claim_cases.ROWS)},
        "preserved_outputs": {
            "what": "every text of the 18 complete stored answers of the 4B, 8B and 14B that are not cut, against hand labels written before the first run",
            "first_run": {"texts": 109, "false_acceptance": 11, "of_these_only_against_the_new_contract": 7, "false_rejection": 3, "shown_without_its_condition": 2, "qualified_without_need": 2},
            "after_corrections": {k: int(v) for k, v in p.items()}, "cut_answers_that_fail_as_a_whole": list(TRUNCATED),
            "disagreements": [{k: r[k] for k in ("run", "n", "field", "text", "label", "outcome")} for r in rows if WANT.get({"S": "show", "Q": "qualify"}.get(r["label"], "withhold")) != r["outcome"]]},
        "second_table": {"what": "other benchmark cases, written after the checker", "first_run": json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")),
                         "note": "seven right statements were first labelled 'show'; reading the applicability statements again showed that the condition is right", "after_corrections": table(claim_cases_second.ROWS)},
        "third_table": {"what": "written after the last change of the rules, run once, checker not changed afterwards", **table(claim_cases_third.ROWS)},
        "sentences_of_the_evidence": {"what": "sentences of 40 to 240 characters copied from the r6 inputs and cited to their own source; and the same with one figure changed",
                                      "first_run": {"quoted": 238, "rejected": 3, "changed_figure": 69, "changed_figure_accepted": 0}, "after_corrections": q, "rejected": rejected, "changed_figure_accepted": accepted,
                                      "note": "about four in five are shown only with a condition, mostly because the circular does not say whom it covers or covers a group only in part"}}, once=True)
    d = json.loads((R6 / "offline-verification.json").read_text(encoding="utf-8"))
    for k in ("first_table", "third_table"):
        print(k, d[k]["counts"])
    print(d["second_table"]["first_run"]["counts"], d["second_table"]["after_corrections"]["counts"])
    print(d["preserved_outputs"]["after_corrections"], len(d["preserved_outputs"]["disagreements"]), d["sentences_of_the_evidence"]["after_corrections"])


if __name__ == "__main__":
    main()
