"""S8-B: the assessment record: blank form, validator, summary. No model and no case-specific expectation.

    python -m tests.test_benchmark_assessment
"""
import copy
import json
import sys
import tempfile

from src.generate import benchmark_assessment as AF
from src.generate import benchmark_runner_r6 as R
from tests import loader_fixtures as F
from tests.test_benchmark_runner import Patch
from tests.test_benchmark_runner_r6 import Setup, answer, output

GOOD, BAD, OPEN = "NBFCs must keep a cash float of 3.5 per cent of kiosk loans.", "NBFCs must keep a cash float of 9 per cent of kiosk loans.", "Kiosk branches need written permission from their regional supervisor."


def run_files(text, done="stop"):
    with tempfile.TemporaryDirectory() as d, Patch(*Setup(d).base):
        q = R.request("4B-R6-N01")
    a = answer(text, done)
    return {"request": {"run_id": "4B-R6-N01", "case_id": "N01", "evidence": q["evidence"]}, "response": a, **R.stages(q["evidence"], a)}, q["evidence"]["view"]["can_cite"][0]


def filled(files, **claims):
    """A complete record, filled as an assessor would."""
    r = AF.blank(files)
    r["assessor"].update(kind="agent", who="test")
    quote = files["request"]["evidence"]["generation_input"]["evidence"][0]["text"][:40]
    r["sources_read"] = [{"where": "evidence", "document": 910001, "place": "paragraph 4", "words": quote}]
    for c in r["claims"]:
        ok = c["text"] == GOOD
        c.update(correct="correct" if ok else "incorrect", semantic_support="supported" if ok else "not_supported", citation_support="full" if ok else "none", why="read paragraph 4", condition_needed="no" if c["fate"] == "conditionally_retained" else None)
    for side in ("raw_model", "final_answer"):
        r[side].update(regulatory_correctness="partly_correct", why="one statement is right, others are not")
        for t in AF.TOPICS:
            r[side][t] = {"verdict": "right" if t in ("institution_scope", "temporal_interpretation") else "not_applicable", "why": "read"}
        r[side]["question_coverage"] = {"verdict": "right", "why": "the figure is given"}
        r[side]["material_omissions"] = []
    r["final_answer"].update(unnecessary_conditions=[], answer_construction_errors=[])
    r["refusal"].update(refused=False, evidence_was_enough=True, usefulness_failure=False, why="it answers")
    r["expectation"].update(status_accepted=None, must=[], must_not=[])
    return r


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:900]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)
    files, e = run_files("")
    text = output([([e], GOOD), ([e], BAD), ([e], OPEN)])
    files, _ = run_files(text)

    print("the blank form")
    b = AF.blank(files)
    check("it holds every claim with its fate, copied", [(c["text"], c["fate"]) for c in b["claims"]], [(GOOD, "retained"), (BAD, "rejected"), (OPEN, "conditionally_retained")])
    check("it belongs to one response", b["response_sha256"], AF.digest(files["response"]))
    check("a blank form is not a finished one", len(AF.problems(b, files)) > 10)
    check("it proposes no judgement", [c["correct"] for c in b["claims"]] + [b[s]["regulatory_correctness"] for s in ("raw_model", "final_answer")], [None] * 5)
    check("raw output and final answer are judged apart, on the same topics", ([t for t in AF.TOPICS if t not in b["raw_model"] or t not in b["final_answer"]], set(AF.TOPICS)),
          ([], {"institution_scope", "temporal_interpretation", "relationship_interpretation", "source_defect_handling", "question_coverage"}))

    print("a finished form")
    r = filled(files)
    check("a complete record is accepted", AF.problems(r, files), [])
    s = AF.summary(r)
    check("the counts of the brief", s["claims"], {"correct_retained": 1, "incorrect_retained": 0, "correct_displayed_conditionally": 0, "incorrect_displayed_conditionally": 1, "correct_rejected": 0, "incorrect_rejected": 1,
                                                  "correct_not_checked": 0, "incorrect_not_checked": 0, "undecided": 0, "condition_not_needed": 1})
    check("mechanical result and meaning are counted apart", (s["mechanical"], s["semantic"]), ({"retained": 1, "rejected": 1, "conditionally_retained": 1}, {"supported": 1, "not_supported": 2}))
    check("there is no single score", [k for k in json.dumps(s).lower().replace('"', " ").split() if "score" in k or "accuracy" in k], [])

    def bad(change, f=files, exp=None, base=None):
        x = copy.deepcopy(base or r)
        change(x)
        return " | ".join(AF.problems(x, f, exp))
    print("what the validator refuses")
    check("a wrong claim shown with a condition cannot leave the answer correct", "condition does not make" in bad(lambda x: x["final_answer"].update(regulatory_correctness="correct")))
    check("a wrong claim that was withheld cannot leave the raw output correct", "raw_model" in bad(lambda x: x["raw_model"].update(regulatory_correctness="correct")))
    check("a material omission cannot leave the answer correct", "omission" in bad(lambda x: (x["final_answer"].update(regulatory_correctness="correct", material_omissions=[{"what": "x", "source": "y"}]), [c.update(correct="correct") for c in x["claims"]])))
    check("a claim marked correct without support in its source", "support" in bad(lambda x: x["claims"][1].update(correct="correct")))
    check("a changed claim text", "claims" in bad(lambda x: x["claims"][0].update(text="other")))
    check("a changed fate", "claims" in bad(lambda x: x["claims"][1].update(fate="retained")))
    check("a missing claim", "claims" in bad(lambda x: x["claims"].pop()))
    check("a judgement without a reason", "why" in bad(lambda x: x["claims"][0].update(why="")))
    check("a word outside the list", "correct" in bad(lambda x: x["claims"][0].update(correct="fine")))
    check("no source read", "sources_read" in bad(lambda x: x.update(sources_read=[])))
    check("words that are not in the evidence", "sources_read" in bad(lambda x: x["sources_read"][0].update(words="A lender may do as it likes with kiosk loans.")))
    check("a score", "score" in bad(lambda x: x.update(score=0.8)))
    check("a record of another response", "response" in bad(lambda x: x.update(response_sha256="0")))
    check("a needless refusal that is not called a usefulness failure", "usefulness" in bad(lambda x: x["refusal"].update(refused=True, evidence_was_enough=True, usefulness_failure=False)))
    check("a refusal that is not stated", "refusal" in bad(lambda x: x["refusal"].update(refused=None)))
    check("a condition that is not judged", "condition_needed" in bad(lambda x: x["claims"][2].update(condition_needed=None)))
    exp = {**F.expectation(), "case_id": "N01"}
    full = copy.deepcopy(r)
    full["expectation"] = {"status_accepted": True, "must": [{"id": m["id"], "in_raw_model": "met", "in_final_answer": "met", "why": "w"} for m in exp["must"]],
                           "must_not": [{"id": m["id"], "in_raw_model": False, "in_final_answer": False, "why": "w"} for m in exp["must_not"]]}
    check("with an expectation file every entry is judged", (AF.problems(full, files, exp), "expectation" in bad(lambda x: None, exp=exp), "expectation" in bad(lambda x: x["expectation"]["must"].pop(), exp=exp, base=full)), ([], True, True))

    print("outputs that cannot be used")
    cut, _ = run_files(text, "length")
    b = AF.blank(cut)
    check("a cut output is recorded as cut, and its readable claims are still judged", (b["output"], {c["fate"] for c in b["claims"]}), ({"truncated": True, "malformed": False, "fits_contract": False}, {"not_checked"}))
    broken, _ = run_files("{")
    check("a malformed one has no claims", (AF.blank(broken)["output"]["malformed"], AF.blank(broken)["claims"]), (True, []))
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
