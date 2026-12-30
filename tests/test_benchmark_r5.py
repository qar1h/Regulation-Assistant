"""S8-B: the four validation layers, the r5 inputs and the revised declaration. No model is loaded or run.

    python -m tests.test_benchmark_r5
"""
import copy
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from src.generate import acceptance_cases as AC
from src.generate import benchmark_generation as BG
from src.generate import benchmark_r5 as R5
from src.generate import benchmark_runner as BR
from src.generate import benchmark_views as BV
from src.generate import evidence_validation as EVV
from src.generate import model_view as V
from src.generate import scope_v2 as SC              # the revision r5 was built with
from tests.test_benchmark_runner import Patch, refusal

ROOT = Path(__file__).resolve().parents[1]
S8B = ROOT / "data" / "benchmark" / "s8b"
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))


def prompts(check):
    print("instructions: three separable parts")
    p = {k: R5.system_prompt(k) for k in ("D0", "D0A", "D")}
    check("each configuration has its own prompt version", [R5.PROMPTS[k] for k in p], ["s8b-prompt-4-scope", "s8b-prompt-4-scope-relations", "s8b-prompt-4"])
    check("each names its version", all(R5.PROMPTS[k] + "." in x.split("\n")[0] for k, x in p.items()))
    lines = {k: set(x.split("\n")) for k, x in p.items()}
    check("Correction B only adds lines; it changes none", [x for x in lines["D0A"] - lines["D"] if not x.startswith("You answer")], [])
    check("Correction A changes rule 8 and the layout paragraph only", sorted(x[:12] for x in lines["D0A"] - lines["D0"] if not x.startswith("You answer")),
          ["8. Consolida", "The user mes"])
    d = p["D"]
    check("the relationship rule: consolidation, identity and withdrawal establish no replacement, and absence is not denial",
          all(x in d for x in ("Consolidation, amendment, partial withdrawal, a verified pair_identity and a withdrawal do not",
                               "not that none exists")))
    check("no field that the text no longer has is mentioned", [x for x in ("pair_identity_verified", "relationship_identity_unverified", "superseding") if x in d], [])
    check("no limit on the number of claims", any(w in d.split("Writing the answer:")[1].lower() for w in ("at most", "no more than", "maximum", "up to")), False)
    check("schema, options, output allowance and user template are the original objects",
          (R5.ANSWER_SCHEMA is BG.ANSWER_SCHEMA, R5.OPTIONS is BG.OPTIONS, BG.OPTIONS["num_predict"], R5.USER_TEMPLATE is BG.USER_TEMPLATE), (True, True, 1024, True))


def layers(check):
    print("four layers: each sees its own kind of error")
    b01, gi = load(S8B / "r5" / "evidence_bundles.json")["B01"], load(S8B / "r5" / "inputs.json")["cases"]["B01"]["generation_input"]
    src = EVV.Sources.load()
    ix = SC.ScopeIndex.load()
    docs = sorted({ci["document_id"] for c in b01["cards"] for ci in c["citations"]})
    a = EVV.extraction(docs, ix, src)
    c1 = load(S8B / "r5" / "validation.json")["confirmations"]["B01"]
    check("neither 12952 passage states an amount ('transferors,' is not a rupee sign)", c1["12952_passages_with_an_amount"], [])
    check("A: every document that B01 cites agrees with a reading of the source", {x["verdict"] for x in a.values()}, {"agrees_with_source_excerpt"})
    check("B: B01's bundle agrees with the source", EVV.bundle(b01, gi, ix, src), [])
    old = load(S8B / "r3" / "evidence_bundles.json")["B01"]
    ga = EVV.extraction([12952], SC.Revision1Index.load(), src)
    check("A catches what the earlier checker could not: revision 1 finds nothing in 12952", ga[12952]["verdict"], "missed")
    check("...while the preservation check of that same r4 input passed", R5.r4_preservation("B01"), [])
    check("B catches the old bundle: its scope is not what the source says", any("12952" in x and "scope" in x for x in EVV.bundle(old, None, ix, src)))

    def damaged(f):
        b = copy.deepcopy(b01)
        f(b)
        return EVV.bundle(b, None, ix, src)
    ci = lambda b: b["cards"][0]["citations"][0]
    check("B: one changed word of a passage", bool(damaged(lambda b: b["cards"][0].update(text=b["cards"][0]["text"].replace("minimum", "maximum", 1)))))
    check("B: a wrong issue date", bool(damaged(lambda b: ci(b)["document"].update(issue_date="2020-01-01"))))
    check("B: a citation attached to another chunk", bool(damaged(lambda b: ci(b).update(chunk_id="12939::clau-3"))))
    b9 = load(S8B / "r5" / "evidence_bundles.json")["B09"]
    b9b = copy.deepcopy(b9)
    next(iter(b9b["relationships"].values()))["relation_type"] = "replaces"
    check("B: a relationship that is not the graph's", (EVV.bundle(b9, None, ix, src), bool(EVV.bundle(b9b, None, ix, src))), ([], True))
    b9b = copy.deepcopy(b9)
    b9b["withdrawal_records"][0]["withdrawn_on"] = "2020-01-01"
    check("B: a withdrawal date that is not the record's", bool(EVV.bundle(b9b, None, ix, src)))


def inputs(check):
    print("r5: inputs, identities and tokens")
    inp, tok, r2 = load(S8B / "r5" / "inputs.json"), load(S8B / "r5" / "tokens.json"), load(S8B / "r2" / "cases_prepared.json")
    check("all eleven cases", list(inp["cases"]), list(r2))
    bad, moved = [], []
    for cid, c in inp["cases"].items():
        bad += [(cid, x) for x in R5.preservation(c)]
        moved += [(cid, x) for x in R5.changes(r2[cid]["generation_input"], c["generation_input"]) if x not in R5.SCOPE_CHANGES]
    check("every view reads back to its input (layer C)", bad, [])
    check("Correction 0 changed scope facts and what follows from them, and nothing else", moved, [])
    check("the messages rebuild to the recorded hashes (layer D)",
          [(cid, k) for cid, c in inp["cases"].items() for k in ("D0", "D0A", "D") if BG._sha(R5.messages(k, cid)) != c["messages_sha256"][k]], [])
    check("the context holds prompt + 1,024 + 256 and is the smallest that does",
          [cid for cid, t in tok["cases"].items() if t["D"]["num_ctx"] != BR.context_for(t["D"]["prompt_tokens"])], [])
    check("the parts of the token change add up", [cid for cid, t in tok["cases"].items()
                                                  if sum(t["change"].values()) != t["D"]["prompt_tokens"] - t["r4_C"]["prompt_tokens"]], [])
    check("no passage was shortened", [(cid, e["card_id"]) for cid, c in inp["cases"].items() for e, o in zip(c["generation_input"]["evidence"], r2[cid]["generation_input"]["evidence"])
                                       if e["text"] != o["text"] or e["text"] not in c["D"]["text"]], [])


def declaration(check):
    print("the revised declaration")
    d, old, acc = load(S8B / "r5" / "runs_declared.json"), load(S8B / "r3" / "runs_declared.json"), load(S8B / "acceptance" / "cases_declared.json")
    check("the declaration itself authorises nothing", (d["execution_authorised"], d["status"]), (False, "declared, not executed"))
    two = [BR.authorised(x) for x in ("4B-D-B09", "4B-D-B01")]
    own = {k: v for k, v in load(S8B / "r5" / "authorisation-b09-b01.json").items()}
    keys = ("run_id", "case_id", "model", "configuration", "prompt_tokens", "num_ctx", "messages_sha256", "after", "after_rule", "mains_power")
    check("the pinned authorisation names B09 and then B01, exactly as declared", ([r["run_id"] for r in own["runs"]], [{k: r[k] for k in keys} for r in two]),
          (["4B-D-B09", "4B-D-B01"], [{k: r[k] for k in keys} for r in d["runs"][:2]]))
    check("...with the approved contexts and minimum free memory", [(r["num_ctx"], *BR.environment(r["model"])["limits"][r["num_ctx"]].values()) for r in two],
          [(8192, 5948, 8100), (16384, 7148, 9300)])
    check("...and is tied to the inputs and the declaration by hash", (own["inputs"]["sha256"], own["declaration"]["sha256"]),
          tuple(hashlib.sha256((S8B / "r5" / f).read_bytes()).hexdigest() for f in ("inputs.json", "runs_declared.json")))
    ten = load(S8B / "r5" / "authorisation-acceptance.json")
    check("a second pinned authorisation names the ten acceptance cases, in declared order and exactly as declared",
          ([r["run_id"] for r in ten["runs"]], [{k: BR.authorised(r["run_id"])[k] for k in keys} for r in d["runs"][2:]]),
          ([f"4B-D-A{i:02}" for i in range(1, 11)], [{k: r[k] for k in keys} for r in d["runs"][2:]]))
    check("...each at 4,096 with room for the full output and the safety allowance, and tied to the inputs and expectations by hash",
          ([r["run_id"] for r in ten["runs"] if r["num_ctx"] != 4096 or r["prompt_tokens"] + 1024 + 256 > 4096],
           ten["inputs"]["sha256"], ten["acceptance_declaration"]["sha256"]),
          ([], hashlib.sha256((S8B / "r5" / "acceptance_inputs.json").read_bytes()).hexdigest(),
           hashlib.sha256((S8B / "acceptance" / "cases_declared.json").read_bytes()).hexdigest()))
    check("the superseded runs and the held r4 run stay outside every later authorisation",
          ([r["run_id"] for r in d["supersedes"]["runs"] if "not authorised" not in refusal(lambda: BR.authorised(r["run_id"]))],
           BR.authorised("4B-C-B01")["authorisation"]["id"]), ([], "s8b-stage-a"))
    check("Stage A: B09 then B01; Stage B: the ten acceptance cases",
          ([r["run_id"] for r in d["runs"] if r["stage"] == "A-revised"], [r["case_id"] for r in d["runs"] if r["stage"] == "B-revised"]),
          (["4B-D-B09", "4B-D-B01"], [c["case_id"] for c in AC.CASES]))
    check("the expectations of B01 and B09 are the original ones", d["expected_behaviour"], old["expected_behaviour"])
    check("the ten acceptance cases are the declared ones, unchanged", (d["acceptance_cases_sha256"], BG._sha(AC.CASES)), (acc["cases_sha256"],) * 2)
    check("eight separate assessments", sorted(d["assessments"]), sorted(["regulatory_correctness", "structured_output_validity", "citation_support", "institution_scope",
                                                                         "temporal_correctness", "relationship_correctness", "completeness", "latency"]))
    check("the four remaining comparisons are superseded, not completed", [x["run_id"] for x in d["supersedes"]["runs"]], ["14B-B-B01", "14B-B-B09", "4B-B-B01", "4B-B-B09"])
    q = [R5.request(r["run_id"]) for r in d["runs"]]
    check("the runner would send exactly the declared requests", [r["run_id"] for r, x in zip(d["runs"], q) if BR.request_problems(x, r)], [])
    check("declared once", refusal(lambda: R5.cmd_declare(None), SystemExit) != "")
    check("the acceptance inputs as first declared still reproduce", [c["case_id"] for c in AC.CASES if json.loads(json.dumps(AC.build(c)[0])) != acc["inputs"][c["case_id"]]["generation_input"]], [])

    print("what may stop B01")
    entry = next(r for r in d["runs"] if r["run_id"] == "4B-D-B01")
    good = {"status": "completed", "comparable": False, "safety_stop": None, "memory_recovery": {"recovered": True}, "prompt_count_difference": 0,
            "truncation_suspected": False, "answer": {"done_reason": "length"}}
    with tempfile.TemporaryDirectory() as t:
        def after(**k):
            (Path(t) / "4B-D-B09_run.json").write_text(json.dumps({**good, **k}), encoding="utf-8")
            with Patch((BR, "RUNS_D", Path(t))):
                return refusal(lambda: BR.may_follow(entry))
        check("a cut or wrong B09 answer does not stop B01, and no review is needed", after(), "")
        for name, k in (("a safety stop", {"safety_stop": "commit floor"}), ("an interruption", {"status": "interrupted"}),
                        ("another prompt than the declared one", {"prompt_count_difference": 3}), ("a truncated prompt", {"truncation_suspected": True}),
                        ("memory not returned", {"memory_recovery": {"recovered": False}})):
            check(f"{name} does", after(**k) != "")
        (Path(t) / "4B-D-B09_run.json").unlink()
        with Patch((BR, "RUNS_D", Path(t))):
            check("so does a B09 that has not run", "has not been run" in refusal(lambda: BR.may_follow(entry)))


def assessment(check):
    print("assessment: a failed answer stays failed")
    cut = load(S8B / "r4" / "runs" / "4B-C-B09_run.json")["answer"]["text"]
    r = R5.assess(cut, "B09", "length")
    check("the cut B09 answer: structured output fails although claims can be read", (r["structured_output_validity"], r["json_valid"]), ("fail", False))
    check("...and its wrong circular is found", any("names_a_document_of_another_record:RBI/2009-10/19:R1" in x for x in r["flags"]))
    ans = {"schema_version": "s8b-answer-schema-1", "answer_status": "answered", "claims": [{
        "claim_id": "c1", "claim_type": "applicable_rule", "segment_id": "as_of[0]", "comparison_side": "none", "citation_ids": ["E1.1"], "quoted_values": ["₹20 crore"],
        "qualifications": [], "statement": "The minimum Net Owned Fund for NBFCs is ₹20 crore."}], "unsupported_parts": [], "conflicts": [], "limitations": [],
        "refusal": {"code": None, "explanation": None}}
    r = R5.assess(json.dumps(ans, ensure_ascii=False), "B01", "stop")
    check("valid JSON with a wrong rule: the output is valid and nothing calls the answer correct",
          (r["structured_output_validity"], r["regulatory_correctness"]), ("pass", "read_by_the_assessor"))
    check("a complete JSON that ended at the limit is still a failed output", R5.assess(json.dumps(ans, ensure_ascii=False), "B01", "length")["structured_output_validity"], "fail")


def protected(check):
    print("protected records of revision 5")
    sha = lambda p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
    m = ROOT / "data" / "benchmark" / "manifests"
    old, new = load(m / "protected-b01-hold.json")["files"], load(m / "protected-r5.json")["files"]
    check("the new list keeps every entry of the 468-file list", (len(old), {p: new.get(p) for p in old} == old), (468, True))
    check(f"all {len(new)} files are unchanged", [p for p, h in new.items() if sha(p) != h], [])
    runs = load(m / "protected-r5-runs.json")["files"]
    check(f"the later list keeps all {len(new)} and its {len(runs)} files are unchanged", ({p: runs.get(p) for p in new} == new, [p for p, h in runs.items() if sha(p) != h]), (True, []))
    last = load(m / "protected-acceptance.json")["files"]
    check(f"the acceptance list keeps all {len(runs)} and its {len(last)} files are unchanged", ({p: last.get(p) for p in runs} == runs, [p for p, h in last.items() if sha(p) != h]), (True, []))
    ten = [f"4B-D-A{i:02}" for i in range(1, 11)]
    rv = load(S8B / "reviews" / "s8b-review-acceptance-r5.json")
    check("no acceptance run can be repeated, and each assessment belongs to its run",
          [x for x in ten if "exists" not in refusal(lambda: BR.checked(x)) or rv["cases"][x[-3:]]["run_sha256"] != sha(f"data/benchmark/s8b/r5/runs/{x}_run.json")], [])
    check("neither run can be repeated", ["exists" in refusal(lambda x=x: BR.checked(x)) for x in ("4B-D-B09", "4B-D-B01")], [True, True])
    check("each review belongs to its run", [load(S8B / "reviews" / f"s8b-review-{x}.json")["run_sha256"] == sha(f"data/benchmark/s8b/r5/runs/{x}_run.json") for x in ("4B-D-B09", "4B-D-B01")], [True, True])


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:600]))
        if not ok:
            failures.append(name)
    for part in (prompts, layers, inputs, declaration, assessment, protected):
        part(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
