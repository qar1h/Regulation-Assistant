"""S8-B: revision r6, the inputs for the reduced contract and their checks. NOT production, and nothing here can
start a generator: there is no `run` command, and the runner knows no r6 run.

    python -m src.generate.benchmark_r6 inputs     # r6/inputs.json, acceptance_inputs.json, tokens.json
    python -m src.generate.benchmark_r6 validate   # r6/development_inputs.json, validation.json (loads the query encoder)

| part | r5 | r6 |
|---|---|---|
| scope reader | `s8-scope-2` (`scope_v2`) | `s8-scope-3` |
| input text | `s8-model-view-3` | `s8-model-view-4` |
| instructions | `s8b-prompt-4` | `s8b-prompt-5` |
| output | `s8b-answer-schema-1` | `s8b-answer-schema-2`, one schema per request |

The evidence is r5's: the stored bundles are read again with the new scope reader, so no retrieval model runs for the
eleven benchmark cases. The same step with the old scope reader must give r5's bundles back exactly, or nothing is written.
"""
import argparse
import copy
import json
import sys

from src.generate import acceptance_cases as AC
from src.generate import answer_contract as CT
from src.generate import benchmark_generation as BG
from src.generate import benchmark_r5 as R5
from src.generate import benchmark_views as BV
from src.generate import evidence_validation as EVV
from src.generate import model_view as V
from src.generate import model_view4 as V4
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope as SC
from src.generate import scope_label as SL
from src.generate import scope_v2 as SC2
from src.generate import sufficiency as SU

R6 = R5.S8B / "r6"
_load, _sha, _plain = R5._load, R5._sha, R5._plain
VERSIONS = {"scope": SC.SCOPE_VERSION, "scope_label": SL.SCOPE_LABEL2_VERSION, "relation_label": RL.RELATION_LABEL_VERSION, "record_names": RN.RECORD_NAMES_VERSION,
            "view": V4.VIEW4_VERSION, "prompt": CT.PROMPT_VERSION, "generation_input": V.INPUT_VERSION, "answer_schema": CT.ANSWER2_VERSION}


def rescope(bundle, scope):
    """A stored evidence bundle with every citation's scope read again; the findings follow. Nothing else is touched."""
    b = _plain(copy.deepcopy(bundle))
    segs = {s["segment_id"]: (s["first"], s["last"]) for s in b["segments"]}
    cats = SC.question_categories({"institutions": b["request"]["institutions"]})
    for c in b["cards"]:
        for ci in c["citations"]:
            ci["scope"] = scope.member_scope(ci["document_id"], ci["chunk_id"], ci["clause_ref"], cats, validity=ci["validity"], segment=segs[c["segment_id"]])
    b["scope_rules"] = scope.describe()
    b["inputs"]["fingerprints"]["scope_rules"] = scope.fingerprint
    b["sufficiency"] = SU.assess(b, None)
    return _plain(b)


def _without_time(b):
    return {k: v for k, v in b.items() if k != "timings"}


def context_for(n):
    from src.generate import benchmark_runner as BR
    return BR.context_for(n)


def request(view):
    """What a runner would send, without the model: messages, format and options."""
    return {"messages": CT.messages(view), "format": CT.schema(view["can_cite"]), "options": BG.OPTIONS}


def _case(gi, L, R, N, tc):
    v = V4.render(gi, L, R, N)
    bad = V4.check(v, gi, L, R, N)
    if bad:
        raise SystemExit(str(bad[:3]))
    q = request(v)
    n, f = tc.count(BG.chatml(q["messages"])), tc.count(json.dumps(q["format"], separators=(",", ":")))
    return {"generation_input": gi, "scope_labels": L, "relation_labels": R, "record_names": N, "view": v, "messages_sha256": BG._sha(q["messages"]), "format_sha256": BG._sha(q["format"])}, \
        {"prompt_tokens": n, "num_ctx": context_for(n), "schema_tokens_if_it_were_in_the_prompt": f, "num_ctx_with_schema_in_the_prompt": context_for(n + f)}


def cmd_inputs(a):
    from src.generate import generation_input as GI
    from src.retrieve import annotate as A, settings as ST
    stored, r5, r5t = _load(R5.R5 / "evidence_bundles.json"), _load(R5.R5 / "inputs.json")["cases"], _load(R5.R5 / "tokens.json")["cases"]
    old, new, reg, cat, tc = SC2.ScopeIndex.load(), SC.ScopeIndex.load(), A.Registry.load(ST.load_annotate()), RN.catalogue(), BG.TokenCounter()
    differs = [k for k, b in stored.items() if _without_time(rescope(b, old)) != _without_time(b)]
    if differs:
        raise SystemExit(f"r5's own bundles do not come back: {differs}")
    cases, toks, acc = {}, {}, {}
    for case in BG.CASES:
        cid = case["case_id"]
        src = r5[cid]["bundle"]
        gi = _plain(GI.build(rescope(stored[src], new), reg))
        if src != cid:
            gi["evidence"][0]["text"] += " " + case["modification"]["text"]
        b = rescope(stored[src], new)
        kinds = R5.changes(r5[cid]["generation_input"], gi)
        if set(kinds) - set(R5.SCOPE_CHANGES):
            raise SystemExit(f"{cid}: something other than scope changed: {kinds}")
        c, t = _case(gi, _plain(SL.labels2(b)), _plain(RL.labels(b)), RN.names(gi, cat), tc)
        cases[cid] = {"bundle": src, "changes_from_r5": kinds, "scope_changes": R5._scope_changes(r5[cid]["generation_input"], gi), **c}
        toks[cid] = {"r5": {k: r5t[cid]["D"][k] for k in ("prompt_tokens", "num_ctx")}, **t}
        print(cid, kinds, toks[cid], flush=True)
    r5a = _load(R5.R5 / "acceptance_inputs.json")["cases"]
    for case in AC.CASES:
        cid = case["case_id"]
        gi, L, R = map(_plain, AC.build2(case, scope=SC))
        if R5.changes(r5a[cid]["generation_input"], gi):
            raise SystemExit(f"{cid}: the acceptance evidence changed")
        c, t = _case(gi, L, R, RN.names(gi, {}), tc)
        acc[cid] = c
        toks[cid] = {"r5": {k: r5a[cid][k] for k in ("prompt_tokens", "num_ctx")}, **t}
        print(cid, toks[cid], flush=True)
    head = {"versions": VERSIONS, "production_eligible": False, "status": "prepared; no model has read these inputs"}
    BV._write(R6 / "inputs.json", {"inputs_version": "s8b-inputs-r6", "revises": {"file": "../r5/inputs.json", "sha256": _sha(R5.R5 / "inputs.json")}, **head,
                                   "system_prompt": CT.SYSTEM_PROMPT, "user_template": CT.USER_TEMPLATE, "cases": cases}, once=True)
    BV._write(R6 / "acceptance_inputs.json", {"inputs_version": "s8b-acceptance-inputs-r6", "nature": AC.NATURE + " These ten are development cases now: r6 was corrected with their results.",
                                              "revises": {"file": "../r5/acceptance_inputs.json", "sha256": _sha(R5.R5 / "acceptance_inputs.json")}, **head, "cases": acc}, once=True)
    BV._write(R6 / "tokens.json", {
        "nature": "whole requests, counted with the verified local tokenizer of qwen3:4b-instruct and its runtime template; no runtime was measured",
        "schema": "sent as `format`, a grammar: the stored r5 runs had a prompt count difference of 0 against this same count, so it takes no prompt tokens. The other count is only for a runtime that would print it in the prompt",
        "context_policy": {"output_allowance": R5.OUTPUT_ALLOWANCE, "safety_allowance": R5.CONTEXT_SAFETY, "contexts": list(BG.CONTEXT_CHOICES), "truncation": "never"},
        "system_prompt_tokens": tc.count(CT.SYSTEM_PROMPT), "cases": toks}, once=True)


def development_inputs():
    """The 44 development inputs with the r5 and the r6 scope reader. S5 only; it needs the query encoder, not a generator."""
    from datetime import date as D
    from src.generate import evidence as EV, evidence_check as EC, generation_input as GI
    from src.retrieve import annotate as A, query_parser as qp, search as S, settings as ST
    acfg, ecfg = ST.load_annotate(), ST.load_evidence()
    g, reg, rt, one, two = A.GraphIndex.load(), A.Registry.load(acfg), S.Retriever.load(), SC2.ScopeIndex.load(), SC.ScopeIndex.load()
    for x in open(R5.ROOT / "data" / "eval" / "dev_phrasings.jsonl", encoding="utf-8"):
        row = json.loads(x)
        ui = D.fromisoformat(row["ui_date"]) if row.get("ui_date") else None
        s5 = rt.retrieve(qp.parse(row["question"], reference_date=D.fromisoformat(row["reference_date"]), ui_date=ui))
        ann = A.annotate(s5, g, reg, acfg)
        a, b = EV.prepare(s5, ann, one, ecfg), EV.prepare(s5, ann, two, ecfg)
        ga, gb = GI.build(a, reg), GI.build(b, reg)
        yield row["id"], (_plain(a), _plain(ga)), (_plain(b), _plain(gb)), EC.check(b, s5, ann, two, ecfg) + EC.check_generation_input(gb, b, reg)


def cmd_validate(a):
    from src.generate import benchmark_runner as BR
    ix, src, cat, tc = SC.ScopeIndex.load(), EVV.Sources.load(), RN.catalogue(), BG.TokenCounter()
    inp, stored, r5 = _load(R6 / "inputs.json")["cases"], _load(R5.R5 / "evidence_bundles.json"), _load(R5.R5 / "inputs.json")["cases"]
    again = lambda c: [k for k, x in (("messages", BG._sha(CT.messages(c["view"])) != c["messages_sha256"]), ("format", BG._sha(CT.schema(c["view"]["can_cite"])) != c["format_sha256"])) if x]
    bench, dev, out = [], [], {}
    for cid, c in inp.items():
        b = rescope(stored[c["bundle"]], ix)
        same = c["generation_input"] if c["bundle"] == cid else inp[c["bundle"]]["generation_input"]
        x = R5._layers(cid, b, same, ix, src)
        x.update(changes=c["changes_from_r5"], scope_changes=c["scope_changes"], C=V4.check(c["view"], *(c[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names"))), D=again(c))
        bench.append(x)
    for did, (b0, g0), (b, gi), extra in development_inputs():
        L, R, N = _plain(SL.labels2(b)), _plain(RL.labels(b)), RN.names(gi, cat)
        c, t = _case(gi, L, R, N, tc)
        n0 = tc.count(BG.chatml(R5.of_view("D", V.render3(g0, _plain(SL.labels2(b0)), _plain(RL.labels(b0)), RN.names(g0, cat)))))
        x = R5._layers(did, b, gi, ix, src, extra)
        kinds = R5.changes(g0, gi)
        x.update(changes=kinds, scope_changes=R5._scope_changes(g0, gi), C=V4.check(c["view"], gi, L, R, N), D=again(c) + [k for k in kinds if k not in R5.SCOPE_CHANGES])
        dev.append(x)
        out[did] = {"tokens": {"r5_form": {"prompt_tokens": n0, "num_ctx": BR.context_for(n0)}, **t}, "changes_from_r5": kinds, "messages_sha256": c["messages_sha256"], "format_sha256": c["format_sha256"],
                    "can_cite": c["view"]["can_cite"], "text": c["view"]["text"]}
        print(did, kinds, out[did]["tokens"], flush=True)
    acc = {k: again(c) + V4.check(c["view"], *(c[x] for x in ("generation_input", "scope_labels", "relation_labels", "record_names"))) for k, c in _load(R6 / "acceptance_inputs.json")["cases"].items()}
    BV._write(R6 / "development_inputs.json", {"inputs_version": "s8b-development-inputs-r6", "versions": VERSIONS, "note": "S5 results, as in earlier checks; the query encoder ran, no generator and no reranker did", "cases": out}, once=True)
    verdicts = {d: r for x in bench + dev for d, r in x["A"].items()}
    count = {}
    for r in verdicts.values():
        count[r["verdict"]] = count.get(r["verdict"], 0) + 1
    BV._write(R6 / "validation.json", {
        "validation_id": "s8b-validation-r6", "layers": {"A": "extraction against scope audits 1 and 2 (read by an agent, not validated by a person)", "B": "bundle against the parsed files, the graph and the withdrawal records",
                                                         "C": "text against the generation input and its labels, by the separate reader", "D": "messages and format against their hashes, and only scope differs from r5"},
        "documents_cited": {"distinct": len(verdicts), "by_verdict": count},
        "problems": {**{k: [(x["id"], x[k]) for x in bench + dev if x[k]] for k in "BCD"}, "acceptance": {k: v for k, v in acc.items() if v}},
        "extraction_errors": {d: r for d, r in verdicts.items() if r["verdict"] in ("missed", "false_positive", "differs")},
        "not_read": {d: r for d, r in verdicts.items() if r["verdict"] in ("not_read", "statement_not_read")},
        "changed": {"benchmark": R5._summary(bench), "development": R5._summary(dev)}, "benchmark": bench, "development": dev}, once=True)
    v = _load(R6 / "validation.json")
    print(json.dumps({k: v[k] for k in ("documents_cited", "problems", "extraction_errors", "changed")}, ensure_ascii=False, indent=1)[:6000])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("inputs", "validate"))
    a = p.parse_args()
    R6.mkdir(exist_ok=True)
    {"inputs": cmd_inputs, "validate": cmd_validate}[a.command](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
