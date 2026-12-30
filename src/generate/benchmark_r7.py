"""S8-B: revision r7, the inputs and the offline replay. NOT production, and nothing here can start a generator:
there is no `run` command, and no runner knows an r7 run.

    python -m src.generate.benchmark_r7 inputs    # r7/inputs.json, r7/tokens.json: B01, B09, N01 to N08
    python -m src.generate.benchmark_r7 replay    # r7/replay/: the saved r6 responses, read and built by r7

| part | r6 (frozen) | r7 |
|---|---|---|
| scope reader, scope labels, relation labels, record names | `s8-scope-3` and the labels of r6 | unchanged |
| input text | `s8-model-view-4` | `s8-model-view-5` |
| instructions | `s8b-prompt-5` | `s8b-prompt-6` |
| output | `s8b-answer-schema-2` | `s8b-answer-schema-3` |
| claim check | `s8-claim-check-1` | `s8-claim-check-2` |
| answer | `s8-answer-1` | `s8-answer-2`, with `s8-evidence-extract-1` |

The evidence is what the r6 runs received, object for object. **The replay is an offline construction experiment.** The
responses were written for the r6 contract and the r6 instructions, so they are read under the r6 contract, with its cuts.
They show what r7 makes of the same words. They say nothing about what a model would write for r7.
"""
import argparse
import collections
import json
from pathlib import Path

from src.generate import answer_build2 as AB2
from src.generate import answer_contract3 as CT
from src.generate import benchmark_generation as BG
from src.generate import benchmark_r6 as R6
from src.generate import claim_check2 as C2
from src.generate import evidence_extract as EX
from src.generate import model_view5 as V5

S8B = Path("data/benchmark/s8b")
R7, RUNS, ASSESSED, INDEPENDENT = S8B / "r7", S8B / "r6-infra/runs", S8B / "r6-infra/assessments", S8B / "independent-cases"
CASES = ("B09", "B01", "N01", "N02", "N03", "N04", "N05", "N06", "N07", "N08")
K = ("generation_input", "scope_labels", "relation_labels", "record_names")
OUTPUT, SAFETY = 1024, 256
VERSIONS = {**{k: v for k, v in R6.VERSIONS.items() if k in ("scope", "scope_label", "relation_label", "record_names", "generation_input")}, "view": V5.VIEW5_VERSION, "prompt": CT.PROMPT_VERSION,
            "answer_schema": CT.ANSWER3_VERSION, "claim_check": C2.CLAIM_CHECK_VERSION, "extract": EX.EXTRACT_VERSION, "answer_build": AB2.BUILD2_VERSION}


def _load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _write(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def saved(case):
    """(the evidence of the r6 run, its raw response)."""
    return _load(RUNS / f"4B-R6-{case}_request.json")["evidence"], _load(RUNS / f"4B-R6-{case}_response.json")


def evidence(case):
    e, _ = saved(case)
    return C2.Evidence2(*(e[k] for k in K))


def request(view):
    """What a runner would send, without the model: messages, format and options. The options are those of r6."""
    return {"messages": CT.messages(view), "format": CT.schema(view["can_cite"]), "options": BG.OPTIONS}


def one_input(case, tc):
    e, _ = saved(case)
    a = [e[k] for k in K]
    v = V5.render(*a)
    bad = V5.check(v, *a)
    if bad:
        raise SystemExit(f"{case}: {bad[:3]}")
    q, old = request(v), R6.request(e["view"])
    n, m = tc.count(BG.chatml(q["messages"])), tc.count(BG.chatml(old["messages"]))
    f = tc.count(json.dumps(q["format"], separators=(",", ":")))
    return {"evidence_sha256": BG._sha(a), "view": v, "messages_sha256": BG._sha(q["messages"]), "format_sha256": BG._sha(q["format"])}, {
        "prompt_tokens_r6": m, "prompt_tokens_r7": n, "needed_with_output_and_safety": n + OUTPUT + SAFETY, "num_ctx_r6": R6.context_for(m), "num_ctx_r7": R6.context_for(n),
        "schema_tokens_if_it_were_in_the_prompt": f, "num_ctx_with_schema_in_the_prompt": R6.context_for(n + f)}


def make_inputs():
    tc = BG.TokenCounter()
    xs = {c: one_input(c, tc) for c in CASES}
    evs = {c: evidence(c) for c in CASES}
    sizes = sorted(tc.count(s) for ev in evs.values() for x in ev.sources.values() for s in C2.sentences(x["text"]) if 40 <= len(s) <= C2.BOUNDS["claim_text"])
    near = sorted((len(s), tc.count(s)) for ev in evs.values() for x in ev.sources.values() for s in C2.sentences(x["text"]) if 700 <= len(s) <= C2.BOUNDS["claim_text"])
    _write(R7 / "inputs.json", {"revision": "r7", "versions": VERSIONS, "options": BG.OPTIONS, "output_allowance": OUTPUT, "safety": SAFETY, "cases": {c: x[0] for c, x in xs.items()}})
    _write(R7 / "tokens.json", {"versions": VERSIONS, "tokenizer": "the 4B's own, offline", "output_allowance": OUTPUT, "safety": SAFETY, "cases": {c: x[1] for c, x in xs.items()},
                                "instructions": {"r6": tc.count(R6.CT.SYSTEM_PROMPT), "r7": tc.count(CT.SYSTEM_PROMPT)},
                                "source_sentences": {"n": len(sizes), "median_tokens": sizes[len(sizes) // 2], "p95_tokens": sizes[int(len(sizes) * .95)], "largest_tokens": sizes[-1], "700_to_1000_characters": near}})
    for c, x in xs.items():
        print(c, x[1])


# ---------------------------------------------------------------- the replay

def replay(case):
    e, r = saved(case)
    a = AB2.build(C2.Evidence2(*(e[k] for k in K)), r["text"], r["done_reason"], C2.OLD_CONTRACT)
    if a["trace"]["output"] != r["text"]:
        raise SystemExit(f"{case}: the response was changed")
    old, given = _load(RUNS / f"4B-R6-{case}_answer.json"), _load(ASSESSED / f"4B-R6-{case}.json")
    label = {(x["field"], x["n"]): x for x in given["claims"]}
    rows = [{"field": x["field"], "n": x["n"], "text": x["text"], "assessed": label[x["field"], x["n"]]["correct"], "shown_by_r6": label[x["field"], x["n"]]["shown"], "shown_by_r7": x["shown"],
             "with_conditions": any(p["text"] == x["text"] for p in a["points_to_confirm"]), "decision": x["decision"], "why_not_shown": x["why_not_shown"], "checks": [f["check"] for f in x["findings"]]}
            for x in a["trace"]["items"]]
    want = _load(INDEPENDENT / f"{case}.expected.json")["accepted_status"] if case[0] == "N" else None
    added = {k: [x["text"] for x in a[k]] for k in ("record_facts", "not_answered", "limitations", "disputed_sources")} | {
        "conflicts_from_evidence": [x["text"] for x in a["conflicts"] if x["basis"] == "evidence"], "extracts": [{"kind": x["kind"], "source": x["sources"][0]["reference"], "clause": x["sources"][0]["clause"], "characters": x["characters"]} for x in a["extracts"]]}
    return {"case": case, "experiment": "offline construction from a saved r6 response; not an r7 generation result", "response_sha256": BG._sha(r["text"]), "contract_read_under": C2.OLD_CONTRACT,
            "fits_the_r7_contract": C2.read_output(r["text"], r["done_reason"])[1] is None, "status_r6": old["status"] if "status" in old else old["answer"]["status"], "status_r7": a["status"], "accepted_status": want, "status_reasons": a["status_reasons"], "refusal": a["refusal"],
            "cells": a["cells"], "texts": rows, "added_by_the_program": added, "withheld": a["withheld"], "answer": a}, AB2.render_text(a)


def table(reps):
    """{field: {(assessed, how r7 treats it): number}} next to r6."""
    n = {"r6": collections.Counter(), "r7": collections.Counter()}
    for x in reps:
        for t in x["texts"]:
            f = "claims" if t["field"] == "claims" else "notes"
            n["r6"][f"{f}: {t['assessed']}, {'shown' if t['shown_by_r6'] else 'withheld'}"] += 1
            how = ("shown with conditions" if t["with_conditions"] else "shown") if t["shown_by_r7"] else "told from the records instead" if t["why_not_shown"] == "the records already say this" else "not shown"
            n["r7"][f"{f}: {t['assessed']}, {how}"] += 1
    return {k: dict(sorted(v.items())) for k, v in n.items()}


def make_replay():
    reps = []
    for c in CASES:
        x, text = replay(c)
        reps.append(x)
        _write(R7 / "replay" / f"{c}.json", x)
        _write(R7 / "replay" / f"{c}.txt", text + "\n")
        print(c, x["status_r6"], "->", x["status_r7"], "accepted", x["accepted_status"], x["withheld"])
    t = {"experiment": reps[0]["experiment"], "versions": VERSIONS, "N01 to N08": table([x for x in reps if x["case"][0] == "N"]), "all ten": table(reps),
         "status": {x["case"]: {k: x[k] for k in ("status_r6", "status_r7", "accepted_status")} for x in reps}}
    _write(R7 / "replay" / "summary.json", t)
    print(json.dumps(t["N01 to N08"], indent=1))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("inputs", "replay"))
    {"inputs": make_inputs, "replay": make_replay}[p.parse_args().command]()
