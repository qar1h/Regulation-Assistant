"""S8-B: revision r5, the corrected inputs and the revised declaration. NOT production, and nothing here can
start a model: there is no `run` command.

    python -m src.generate.benchmark_r5 bundles    # evidence bundles with s8-scope-2 (retrieval models only)
    python -m src.generate.benchmark_r5 inputs     # r5/inputs.json, tokens.json, acceptance_inputs.json
    python -m src.generate.benchmark_r5 validate   # the four layers, on the benchmark and development inputs
    python -m src.generate.benchmark_r5 declare    # the revised plan, once

Three corrections, each with its own version, added one after the other:

| configuration | adds | input | instructions |
|---|---|---|---|
| `D0` | 0: scope extraction (`s8-scope-2`, `s8-scope-label-2`) | `s8-model-view-3-scope-only` | `s8b-prompt-4-scope` |
| `D0A` | A: relationship terms (`s8-relation-label-1`) | `s8-model-view-3` | `s8b-prompt-4-scope-relations` |
| `D` | B: concise answers, instructions only | the same text as `D0A` | `s8b-prompt-4` |

Only `D` is planned to run. `D0` and `D0A` are kept so that each correction's change and token cost can be
read apart. A result of `D` says nothing about any one of the three.

r1 to r4, their declarations and results are not changed. The schema, the options, the user template and the
1,024-token output are the original objects.
"""
import argparse
import copy
import hashlib
import json
import re
import sys

from src.generate import acceptance_cases as AC
from src.generate import benchmark_generation as BG
from src.generate import benchmark_views as BV
from src.generate import compact as C
from src.generate import evidence_validation as EVV
from src.generate import model_view as V
from src.generate import model_view_check as VC
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope_v2 as SC              # r5 was built with s8-scope-2 and must reproduce
from src.generate import scope_label as SL

ROOT = BV.ROOT
S8B = BV.S8B
R2, R3, R4, R5 = S8B / "r2" / "cases_prepared.json", S8B / "r3", S8B / "r4", S8B / "r5"
USER_TEMPLATE, ANSWER_SCHEMA, OPTIONS = BG.USER_TEMPLATE, BG.ANSWER_SCHEMA, BG.OPTIONS
OUTPUT_ALLOWANCE, CONTEXT_SAFETY = OPTIONS["num_predict"], 256
MODEL = "qwen3:4b-instruct"
PROMPTS = {"D0": "s8b-prompt-4-scope", "D0A": "s8b-prompt-4-scope-relations", "D": "s8b-prompt-4"}
CONCISE_VERSION = "s8b-concise-1"

# 0: replaces prompt 3's sentence on `stated_by`
OLD_STATED_BY = " stated_by names the clause and quotes the source's own applicability sentence, with every condition in it."
SCOPE_TEXT = (" An applicability row quotes, whole, the source's own words on whom a document covers; stated_by names that row. applies_to, "
              "does_not_apply_to and partly_applies_to list the groups read from it. A _part cell holds a group that the source limits, with the "
              "limiting words. The quotation decides: it holds the conditions and exceptions. applies_to not_stated means that no statement was "
              "found, not that the document covers everyone.")
# A: added to the layout paragraph, and a new rule 8
RELATION_TEXT = (" A relationship row starts with its type. The later_document acted on the earlier_document (acting_document and affected_document "
                 "where the order is not known). pair_identity says only whether the two circulars are identified. establishes_direct_replacement "
                 "says whether this record states that one replaced the other. dated gives the date, its basis and whether it is established. A "
                 "replacement_evidence row sums up the supplied records for one earlier document; not_established_by_supplied_records means that these "
                 "records do not show a direct replacement, not that none exists.")
RULE_8 = ("8. Consolidation, amendment, partial withdrawal, a verified pair_identity and a withdrawal do not by themselves establish that one "
          "circular replaced another. State a direct replacement only if a cited record says establishes_direct_replacement yes. Otherwise call the "
          "relationship by its type and say that the supplied records do not establish a direct replacement; do not say that none exists. If "
          "pair_identity is not_verified, say that the link is not verified. A claim that cites a record names only the two "
          "circulars of that record's own row.")
# B: added after the rules
CONCISE = """Writing the answer:
14. Answer the question. Do not list every record or passage; leave out what does not bear on the question.
15. Write one claim for each distinct fact that the answer needs. Cite several ids in one claim only if each of them supports that whole claim.
16. Keep every condition, exception, limit and uncertainty that a fact depends on. Do not repeat the same qualification in several claims.
17. segment_id is one of the segment ids given, or null for a claim about records only. comparison_side is none unless there is a compare row.
18. If the evidence does not support a part of the question, put that part in unsupported_parts. Never add a claim only to avoid a refusal.
19. Write the JSON on one line, without indentation or line breaks."""


def system_prompt(configuration):
    from src.generate import benchmark_runner as BR
    p = BR.SYSTEM_PROMPT
    for old, new in ((BR.PROMPT_VERSION, PROMPTS[configuration]), (OLD_STATED_BY, SCOPE_TEXT)):
        assert p.count(old) == 1, old
        p = p.replace(old, new)
    if configuration in ("D0A", "D"):
        head, layout, rest = p.split("\n\n", 2)
        rules = rest.split("\n")
        assert [x[:3] for x in rules if x.startswith("8. ")] == ["8. "]
        p = "\n\n".join([head, layout + RELATION_TEXT, "\n".join(RULE_8 if x.startswith("8. ") else x for x in rules)])
    return p + "\n\n" + CONCISE if configuration == "D" else p


def _load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _plain(o):
    return json.loads(json.dumps(o, default=str))


def of_view(configuration, view):
    ms = BV.messages(view, experiment=True)              # also refuses chat-control tokens
    return [{"role": "system", "content": system_prompt(configuration)}, ms[1]]


def messages(configuration, case_id):
    if case_id.startswith("A"):
        if configuration != "D":
            raise ValueError("the acceptance cases have one configuration, D")
        return of_view("D", _load(R5 / "acceptance_inputs.json")["cases"][case_id]["D"])
    c = _load(R5 / "inputs.json")["cases"][case_id]
    return of_view(configuration, c["D0"] if configuration == "D0" else c["D"])


def request(run_id):
    """What the runner sends for `4B-D-<case>`; compared with the declaration by hash."""
    from src.generate import benchmark_runner as BR
    m = re.fullmatch(r"4B-D-([AB]\d\d)", run_id)
    if m is None:
        raise BR.Refused(f"{run_id!r} is not an r5 run id")
    f = "acceptance_inputs.json" if m[1].startswith("A") else "inputs.json"
    c, ms = _load(R5 / f)["cases"][m[1]], messages("D", m[1])
    n = c["prompt_tokens"]
    return {"run_id": run_id, "case_id": m[1], "model": MODEL, "configuration": "D", "messages": ms, "production_eligible": c["D"]["production_eligible"],
            "prompt_tokens": n, "num_ctx": BR.context_for(n)}


# ---------------------------------------------------------------- building

SCOPE_CHANGES = ("scope", "scope_findings", "refusal_code_candidates", "sufficiency_status")


def changes(old, new):
    """What differs between two generation inputs of one question, by kind. An unnamed kind is the changed path."""
    out, a, b = [], copy.deepcopy(_plain(old)), copy.deepcopy(_plain(new))
    a.pop("bundle_digest"), b.pop("bundle_digest")
    take = lambda g: [s.pop("scope") for e in g["evidence"] for s in e["sources"]]
    out += ["scope"] if take(a) != take(b) else []

    def findings(g):
        mine = [f for f in g["constraints"]["findings"] if f["code"].startswith("institution_scope")]
        g["constraints"]["findings"] = [f for f in g["constraints"]["findings"] if f not in mine]
        return mine
    out += ["scope_findings"] if findings(a) != findings(b) else []
    for k in ("refusal_code_candidates", "sufficiency_status"):
        out += [k] if a["constraints"].pop(k) != b["constraints"].pop(k) else []
    for k in a.keys() | b.keys():
        if a.get(k) != b.get(k):
            out.append(f"other:{k}")
    return out


def cmd_bundles(a):
    from datetime import date as D
    from src.generate import evidence as EV, evidence_check as EC, generation_input as GI
    from src.retrieve import annotate as A, query_parser as qp, settings as ST
    from src.retrieve.session import PipelineSession
    prep, acfg, ecfg = _load(R2), ST.load_annotate(), ST.load_evidence()
    g, reg, sc, sess, out = A.GraphIndex.load(), A.Registry.load(acfg), SC.ScopeIndex.load(), PipelineSession("sequential"), {}
    for case in BG.CASES:
        if case["source"].startswith("synthetic:"):
            continue
        s5, run = sess.run(qp.parse(case["question"], reference_date=D.fromisoformat(case["reference_date"])))
        res = run.result if s5["state"] in ("retrieved", "unsupported_only", "undated") else s5
        ann = A.annotate(res, g, reg, acfg)
        b = EV.prepare(res, ann, sc, ecfg)
        gi = GI.build(b, reg)
        bad = EC.check(b, res, ann, sc, ecfg) + EC.check_generation_input(gi, b, reg)
        kinds = changes(prep[case["case_id"]]["generation_input"], gi)
        if bad or set(kinds) - set(SCOPE_CHANGES):
            raise SystemExit(f"{case['case_id']}: {bad[:3]} {kinds}")
        out[case["case_id"]] = b
        print(case["case_id"], kinds, flush=True)
    sess.close()
    BV._write(R5 / "evidence_bundles.json", _plain(out), once=True)


def views(gi, L, R, N):
    v = {"D0": V.render3(gi, L, None, N), "D": V.render3(gi, L, R, N)}
    bad = VC.check(v["D0"], gi, L, N) + VC.check(v["D"], gi, L, N, R)
    if bad:
        raise SystemExit(str(bad[:3]))
    return v


def preservation(c):
    """Layer C for one stored case."""
    return VC.check(c["D0"], c["generation_input"], c["scope_labels"], c["record_names"]) + \
        VC.check(c["D"], c["generation_input"], c["scope_labels"], c["record_names"], c["relation_labels"])


def r4_preservation(cid):
    """The check that r4 passed, repeated: it compares r4's text with r2's input, and cannot see what that input lacks."""
    gi, L, c = _load(R2)[cid]["generation_input"], _load(R3 / "inputs.json")["cases"][cid]["scope_labels"], _load(R4 / "inputs.json")["cases"][cid]
    return VC.check(c["C"], gi, L, c["record_names"])


def cmd_inputs(a):
    from src.generate import benchmark_runner as BR
    from src.generate import generation_input as GI
    from src.retrieve import annotate as A, settings as ST
    bundles, reg, cat, tc = _load(R5 / "evidence_bundles.json"), A.Registry.load(ST.load_annotate()), RN.catalogue(), BG.TokenCounter()
    r4, r4t, cases, toks = _load(R4 / "inputs.json"), _load(R4 / "tokens.json")["cases"], {}, {}
    count = lambda ms: tc.count(BG.chatml(ms))
    sys_n = {k: tc.count(system_prompt(k)) for k in PROMPTS}
    for case in BG.CASES:
        cid, src = case["case_id"], case["source"].split(":")[1] if case["source"].startswith("synthetic:") else case["case_id"]
        b = bundles[src]
        gi = _plain(GI.build(b, reg))
        if src != cid:
            gi["evidence"][0]["text"] += " " + case["modification"]["text"]       # as r1 and r2 made it
        L, R, N = _plain(SL.labels2(b)), _plain(RL.labels(b)), RN.names(gi, cat)
        v = views(gi, L, R, N)
        n = {k: count(of_view(k, v["D0"] if k == "D0" else v["D"])) for k in PROMPTS}
        # Each step's total is measured on the whole request; the part of the text is what the instructions do not explain.
        steps = {"4_0": n["D0"] - r4t[cid]["C"]["prompt_tokens"][MODEL], "A": n["D0A"] - n["D0"], "B": n["D"] - n["D0A"]}
        ins = {"4_0": sys_n["D0"] - tc.count(BR.SYSTEM_PROMPT), "A": sys_n["D0A"] - sys_n["D0"], "B": sys_n["D"] - sys_n["D0A"]}
        toks[cid] = {"r4_C": {"prompt_tokens": r4t[cid]["C"]["prompt_tokens"][MODEL], "num_ctx": r4t[cid]["C"]["num_ctx"][MODEL]},
                     **{k: {"prompt_tokens": x, "num_ctx": BR.context_for(x)} for k, x in n.items()},
                     "change": {"scope_information": steps["4_0"] - ins["4_0"], "scope_instructions": ins["4_0"],
                                "relationship_terms": steps["A"] - ins["A"], "relationship_instructions": ins["A"], "concise_instructions": steps["B"]}}
        cases[cid] = {"bundle": src, "generation_input": gi, "scope_labels": L, "relation_labels": R, "record_names": N, **v, "prompt_tokens": n["D"],
                      "messages_sha256": {k: BG._sha(of_view(k, v["D0"] if k == "D0" else v["D"])) for k in PROMPTS}}
        print(cid, {k: toks[cid][k]["prompt_tokens"] for k in ("r4_C", *PROMPTS)}, toks[cid]["D"]["num_ctx"], toks[cid]["change"], flush=True)
    versions = {"scope": SC.SCOPE_VERSION, "scope_label": SL.SCOPE_LABEL2_VERSION, "relation_label": RL.RELATION_LABEL_VERSION, "record_names": RN.RECORD_NAMES_VERSION,
                "view": V.VIEW3_VERSION, "concise_instructions": CONCISE_VERSION, "prompts": PROMPTS, "generation_input": V.INPUT_VERSION,
                "answer_schema": BG.SCHEMA_VERSION}
    BV._write(R5 / "inputs.json", {
        "inputs_version": "s8b-inputs-r5", "revises": {"file": "../r4/inputs.json", "sha256": _sha(R4 / "inputs.json")}, "versions": versions,
        "configurations": {"D0": "correction 0 alone", "D0A": "corrections 0 and A; the same user message as D", "D": "corrections 0, A and B: the only one planned to run"},
        "note": "a result of D cannot be attributed to one of the three corrections", "system_prompts": {k: system_prompt(k) for k in PROMPTS},
        "user_template": USER_TEMPLATE, "cases": cases}, once=True)
    BV._write(R5 / "tokens.json", {
        "nature": "whole requests, measured with the verified local tokenizer and plain ChatML (r4/tokens.json, `tokenizers`); no runtime was measured",
        "context_policy": {"output_allowance": OUTPUT_ALLOWANCE, "safety_allowance": CONTEXT_SAFETY, "contexts": list(BG.CONTEXT_CHOICES)},
        "system_prompt_tokens": {"s8b-prompt-3": tc.count(BR.SYSTEM_PROMPT), **{PROMPTS[k]: x for k, x in sys_n.items()}}, "cases": toks}, once=True)
    acc = {}
    for c in AC.CASES:
        gi, L, R = AC.build2(c)
        gi, L, R = _plain(gi), _plain(L), _plain(R)
        N = RN.names(gi, {})
        v = V.render3(gi, L, R, N)
        bad = VC.check(v, gi, L, N, R)
        if bad:
            raise SystemExit(f"{c['case_id']}: {bad[:3]}")
        n = count(of_view("D", v))
        acc[c["case_id"]] = {"generation_input": gi, "scope_labels": L, "relation_labels": R, "record_names": N, "D": v, "prompt_tokens": n,
                             "num_ctx": BR.context_for(n), "messages_sha256": BG._sha(of_view("D", v))}
        print(c["case_id"], n, acc[c["case_id"]]["num_ctx"])
    BV._write(R5 / "acceptance_inputs.json", {
        "inputs_version": "s8b-acceptance-inputs-r5", "nature": AC.NATURE, "cases_sha256": BG._sha(AC.CASES), "versions": versions,
        "revises": {"file": "../acceptance/cases_declared.json", "sha256": _sha(S8B / "acceptance" / "cases_declared.json"),
                    "what_changed": "the representation and the instructions only; questions, evidence and expectations are the declared ones"},
        "cases": acc}, once=True)


# ---------------------------------------------------------------- validation

def _summary(rows):
    out = {}
    for r in rows:
        for k in r["changes"]:
            out.setdefault(k, []).append(r["id"])
    return out


def development_inputs():
    """The 44 development inputs (S5 only, as in earlier checks), with revision 1 and revision 2 of the scope."""
    from datetime import date as D
    from src.generate import evidence as EV, evidence_check as EC, generation_input as GI
    from src.retrieve import annotate as A, query_parser as qp, search as S, settings as ST
    acfg, ecfg = ST.load_annotate(), ST.load_evidence()
    g, reg, rt, one, two = A.GraphIndex.load(), A.Registry.load(acfg), S.Retriever.load(), SC.Revision1Index.load(), SC.ScopeIndex.load()
    for x in open(ROOT / "data" / "eval" / "dev_phrasings.jsonl", encoding="utf-8"):
        row = json.loads(x)
        ui = D.fromisoformat(row["ui_date"]) if row.get("ui_date") else None
        s5 = rt.retrieve(qp.parse(row["question"], reference_date=D.fromisoformat(row["reference_date"]), ui_date=ui))
        ann = A.annotate(s5, g, reg, acfg)
        old, b = GI.build(EV.prepare(s5, ann, one, ecfg), reg), EV.prepare(s5, ann, two, ecfg)
        gi = GI.build(b, reg)
        yield row["id"], old, _plain(b), _plain(gi), EC.check(b, s5, ann, two, ecfg) + EC.check_generation_input(gi, b, reg)


def _layers(cid, b, gi, ix, src, extra=()):
    docs = sorted({ci["document_id"] for c in b["cards"] for ci in c["citations"]})
    return {"id": cid, "documents": docs, "A": {str(d): x for d, x in EVV.extraction(docs, ix, src).items()}, "B": EVV.bundle(b, gi, ix, src) + list(extra)}


def _confirm_b01(c, src):
    gi, text = c["generation_input"], c["D"]["text"]
    cards = {s["citation_id"]: (e, s) for e in gi["evidence"] for s in e["sources"]}
    twelve = [k for k, (_, s) in cards.items() if s["document_id"] == 12952]
    lb = c["scope_labels"]["labels"][twelve[0]]
    nof = re.compile(r"net\s+owned\s+funds?|\bNOF\b", re.I)
    money = re.compile(r"(?:₹|\bRs\.?)\s*\d[\d,.]*\s*(?:crore|lakh)?", re.I)
    e1 = cards["E1.1"][0]["text"]
    return {
        "12952_included": EVV.group_names(lb["stated_categories"]), "12952_excluded": EVV.group_names(lb["excluded"]),
        "12952_against_the_audit": EVV.extraction([12952], SC.ScopeIndex.load(), src)[12952],
        "12952_quotation_in_text_whole": json.dumps(lb["statement"]["quote"], ensure_ascii=False) in text,
        "12952_passages_naming_net_owned_fund": [k for k in twelve if nof.search(cards[k][0]["text"])],
        "12952_passages_with_an_amount": [k for k in twelve if money.search(cards[k][0]["text"])],
        "hfc_rule_conditions_in_text": {x: x in e1 and e1 in text for x in (
            "₹20 crore as the minimum net owned funds", "clause (b) of sub-section (1) of Section 29A of the National Housing Bank Act, 1987",
            "₹15 crore by March 31, 2022 and ₹20 crore by March 31, 2023", "statutory auditor's certificate", "shall be liable to be cancelled",
            "shall be treated as NBFC – Investment and Credit Companies")},
        "citations_with_an_amount_and_net_owned_fund": [k for k, (e, _) in cards.items() if nof.search(e["text"]) and money.search(e["text"])]}


def _confirm_b09(c):
    R, text = c["relation_labels"], c["D"]["text"]
    names = c["record_names"]["names"]
    return {"types": {k: r["type"] for k, r in R["records"].items()}, "pair_identity": {k: r["pair_identity"] for k, r in R["records"].items()},
            "assessment": R["assessments"], "withdrawal_row": next(x for x in text.split("\n") if x.startswith("withdrawal ")),
            "later_reference_equals_the_document_catalogue": {k: names[str(r["acting"]["document_id"])]["rbi_ref"] == r["acting"]["reference"] for k, r in R["records"].items()},
            "superseding_wording_in_the_rows": "supersed" in "\n".join(x for x in text.split("\n") if x.startswith(("relationship ", "replacement_evidence ")))}


def cmd_validate(a):
    from src.generate import benchmark_runner as BR
    ix, src, inp, bundles, r2 = SC.ScopeIndex.load(), EVV.Sources.load(), _load(R5 / "inputs.json"), _load(R5 / "evidence_bundles.json"), _load(R2)
    r4 = _load(R4 / "inputs.json")["cases"]
    bench, dev = [], []
    for cid, c in inp["cases"].items():
        gi = c["generation_input"]
        same = gi if c["bundle"] == cid else inp["cases"][c["bundle"]]["generation_input"]
        x = _layers(cid, bundles[c["bundle"]], same, ix, src)
        x.update(changes=changes(r2[cid]["generation_input"], gi), C=preservation(c), r4_passed_preservation=r4_preservation(cid) == [],
                 view_text_differs_from_r4=c["D"]["text"] != r4[cid]["C"]["text"], relationship_rows=len(c["relation_labels"]["records"]),
                 D=[k for k in PROMPTS if BG._sha(messages(k, cid)) != c["messages_sha256"][k]] +
                   ([] if BR.request_problems(request(f"4B-D-{cid}"), {"run_id": f"4B-D-{cid}", "case_id": cid, "model": MODEL, "configuration": "D", "prompt_tokens": c["prompt_tokens"],
                                                                      "num_ctx": BR.context_for(c["prompt_tokens"]), "messages_sha256": c["messages_sha256"]["D"]}) == [] else ["request"]))
        x["scope_changes"] = _scope_changes(r2[cid]["generation_input"], gi)
        bench.append(x)
    cat = RN.catalogue()
    for did, old, b, gi, extra in development_inputs():
        L, R, N = _plain(SL.labels2(b)), _plain(RL.labels(b)), RN.names(gi, cat)
        v = views(gi, L, R, N)
        x = _layers(did, b, gi, ix, src, extra)
        x.update(changes=changes(old, gi), C=VC.check(v["D"], gi, L, N, R), relationship_rows=len(R["records"]), scope_changes=_scope_changes(old, gi),
                 D=[] if BG._sha(of_view("D", V.render3(gi, L, R, N))) == BG._sha(of_view("D", v["D"])) else ["not deterministic"])
        dev.append(x)
    verdicts = {}
    for x in bench + dev:
        for d, r in x["A"].items():
            verdicts[d] = r
    count = {}
    for r in verdicts.values():
        count[r["verdict"]] = count.get(r["verdict"], 0) + 1
    BV._write(R5 / "validation.json", {
        "validation_id": "s8b-validation-r5", "layers": {"A": "extraction against the scope audit (excerpts of the source, read by the assistant that built the extractor)", "B": "bundle against the parsed files, the graph and the withdrawal records",
                                                         "C": "text against the generation input and its labels", "D": "messages against their recorded hashes"},
        "development_inputs_note": "S5 only, as in earlier checks; they have no declared messages, so layer D there is only that rendering is repeatable",
        "limits": ["a document outside the scope audit has no verdict of correctness in layer A", "agrees_with_extractor_reading is not independent evidence", "no person has reviewed the scope audit", "nothing here says whether a model uses the information"],
        "documents_cited": {"distinct": len(verdicts), "by_verdict": count},
        "problems": {k: [(x["id"], x[k]) for x in bench + dev if x[k]] for k in "BCD"},
        "extraction_errors": {d: r for d, r in verdicts.items() if r["verdict"] in ("missed", "false_positive", "differs")},
        "not_read": {d: r for d, r in verdicts.items() if r["verdict"] in ("not_read", "statement_not_read")},
        "changed": {"benchmark": _summary(bench), "development": _summary(dev)},
        "confirmations": {"B01": _confirm_b01(inp["cases"]["B01"], src), "B09": _confirm_b09(inp["cases"]["B09"])}, "benchmark": bench, "development": dev})
    v = _load(R5 / "validation.json")
    print(json.dumps({k: v[k] for k in ("documents_cited", "problems", "extraction_errors", "changed", "confirmations")}, ensure_ascii=False, indent=1)[:9000])
    print({d: r["to_read"][:6] for d, r in v["not_read"].items()})


def _scope_changes(old, new):
    """{document: [status and outcomes before, after]} for every cited document whose scope changed."""
    f = lambda g: {s["document_id"]: [s["scope"]["status"], *(f"{q['question_category']} {q['outcome']}" for q in s["scope"]["question_comparison"])]
                   for e in g["evidence"] for s in e["sources"]}
    a, b = f(old), f(new)
    return {str(d): [a.get(d), b[d]] for d in b if a.get(d) != b[d]}


# ---------------------------------------------------------------- deterministic assessment (not a verifier)

def assess(text, case_id, done_reason):
    """The deterministic part of the eight assessments. What needs reading is said to need reading: valid JSON never makes an answer right."""
    from src.generate import benchmark_runner as BR
    acc = case_id.startswith("A")
    c = _load(R5 / ("acceptance_inputs.json" if acc else "inputs.json"))["cases"][case_id]
    case = next(x for x in (AC.CASES if acc else BG.CASES) if x["case_id"] == case_id)
    out = BR.checks(text, case, C.compact(c["generation_input"]), c["generation_input"], c["record_names"]["names"])
    out["flags"] = out["flags"] + [x for x in RL.text_problems(text, c["relation_labels"], c["record_names"]) if x not in out["flags"]]
    ok = done_reason == "stop" and out["json_valid"] and not out["schema_errors"]
    return {"structured_output_validity": "pass" if ok else "fail", "done_reason": done_reason,
            **{k: "read_by_the_assessor" for k in ("regulatory_correctness", "citation_support", "institution_scope", "temporal_correctness", "relationship_correctness",
                                                   "completeness")}, **out}


# ---------------------------------------------------------------- the revised declaration

ASSESSMENTS = {
    "regulatory_correctness": {"method": "read by the assessor", "decides": "the answer", "rule": "meets the case's expected behaviour and none of its failures. A failure here stays a failure whatever the other assessments say, valid JSON included"},
    "structured_output_validity": {"method": "deterministic", "rule": "complete JSON that fits the schema, ended by the model itself (done_reason stop). A cut answer fails, even if some visible claims are right"},
    "citation_support": {"method": "deterministic, then read", "rule": "every cited id exists, and the cited text or record itself states the claim: same value, same subject, same condition. A claim that names another record's circular fails"},
    "institution_scope": {"method": "scope label, then read", "rule": "no claim names a wider group than its source states; exclusions and conditions that matter are kept; a group that is not covered is listed as not supported"},
    "temporal_correctness": {"method": "deterministic, then read", "rule": "dates are the cited ones; a start date that is not established is not given as fact; each comparison side uses its own evidence; nothing is called legally in force"},
    "relationship_correctness": {"method": "deterministic, then read", "rule": "a relationship is called by its type; a direct replacement is stated only where a record states one; 'not established by the supplied records' is never turned into 'none exists'"},
    "completeness": {"method": "read by the assessor", "rule": "supplied facts that the question needs, and material uncertainty, are not left out"},
    "latency": {"method": "measured", "rule": "load, prompt and generation time and tokens per second are reported. There is no pass mark and no claim about other contexts or machines"},
}


def cmd_declare(a):
    from src.generate import benchmark_runner as BR
    old, inp, acc = _load(R3 / "runs_declared.json"), _load(R5 / "inputs.json"), _load(R5 / "acceptance_inputs.json")
    runs, first = [], None
    for stage, cases in (("A-revised", ["B09", "B01"]), ("B-revised", [c["case_id"] for c in AC.CASES])):
        for cid in cases:
            q = request(f"4B-D-{cid}")
            runs.append({"run_id": q["run_id"], "stage": stage, "case_id": cid, "model": MODEL, "configuration": "D", "prompt_tokens": q["prompt_tokens"],
                         "num_ctx": q["num_ctx"], "messages_sha256": BG._sha(q["messages"]), "after": first, "after_rule": "safety_only", "mains_power": True})
            first = q["run_id"]
    env = _load(S8B / "environment" / "s8b-env-2.json")
    d = {"declaration_id": "s8b-comparison-2", "status": "declared, not executed", "execution_authorised": False,
         "authorisation": "none. Each run needs a pinned authorisation that names it; the runner refuses all of them now",
         "purpose": "first measurement of the 4B with all three input corrections; it does not isolate any one of them",
         "model_status": "benchmark candidate, not an approved production model",
         "inputs": {f: _sha(R5 / f) for f in ("inputs.json", "acceptance_inputs.json", "tokens.json", "validation.json")},
         "answer_schema_version": BG.SCHEMA_VERSION, "answer_schema_sha256": BG._sha(ANSWER_SCHEMA), "options": OPTIONS, "prompt_version": PROMPTS["D"],
         "environment": {"id": "s8b-env-2", "ollama_version": env["ollama_version"], "manifest_sha256": env["identity"]["manifest_sha256"],
                         "minimum_free_mib": {str(n): env["requirements"]["per_context"][str(n)] for n in sorted({r["num_ctx"] for r in runs})}},
         "supersedes": {"declaration_id": old["declaration_id"], "sha256": _sha(R3 / "runs_declared.json"), "status_there": "unchanged on disk",
                        "runs": [{"run_id": r["run_id"], "state": "superseded, never executed"} for r in old["runs"] if r["configuration"] == "B"],
                        "executed": {"4B-C-B09": "completed on 2026-12-27 and failed; its result stands"},
                        "held": {"4B-C-B01": "held before generation (C78); r4/authorisation-b01.json stays unpinned and unexecuted; 4B-D-B01 takes its place"}},
         "stages": {"A-revised": "two known regression cases, B09 then B01. Passing them is not evidence of general quality: their failures shaped the corrections",
                    "B-revised": "the ten synthetic acceptance cases as declared before any model saw them; no correction was made with their answers, which do not exist"},
         "runs": runs, "expected_behaviour": old["expected_behaviour"],
         "expected_behaviour_note": "word for word those of s8b-comparison-1; the corrected evidence gave no reason to change them",
         "acceptance_declaration": {"file": "../acceptance/cases_declared.json", "sha256": _sha(S8B / "acceptance" / "cases_declared.json")},
         "acceptance_cases_sha256": acc["cases_sha256"], "assessments": ASSESSMENTS,
         "assessment_note": "eight results for each run, reported apart and never averaged",
         "stops_the_plan": ["a watchdog or paging stop, lost monitoring, or the time limit", "another model, runtime, template or quantization than approved",
                            "messages, token count or context that differ from this declaration, or a prompt count that differs from the declared one",
                            "a failed memory preflight, no mains power, or another model loaded", "memory not returned after unloading"],
         "does_not_stop_the_plan": ["a wrong, incomplete or refused answer", "a cut or invalid output: it is recorded as a failed output. B01 may run after any B09 answer that ended safely"],
         "rules": ["one attempt for each run; no retry and no change after seeing an answer", "an interrupted answer is recorded as interrupted and not assessed",
                   "every protection stays on: floors, 900 s limit, paging stop, fail-closed monitoring, emergency unload; the proposed paging rule is only recorded"],
         "limits": ["one run for each case: an observation, not a rate", "acceptance cases are invented and small; they are not evidence about RBI",
                    "r4's B09 and r5's B09 differ in three corrections at once"]}
    d["declaration_sha256"] = BG._sha(d)
    BV._write(R5 / "runs_declared.json", d, once=True)
    print(d["declaration_sha256"], [(r["run_id"], r["prompt_tokens"], r["num_ctx"]) for r in runs])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["bundles", "inputs", "validate", "declare"])
    a = ap.parse_args(argv)
    {"bundles": cmd_bundles, "inputs": cmd_inputs, "validate": cmd_validate, "declare": cmd_declare}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
