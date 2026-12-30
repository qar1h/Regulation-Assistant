"""S8-B: the part of the benchmark runner that knows the frozen r6 contract. A benchmark harness, NOT production.

    python -m src.generate.benchmark_runner_r6 draft --id NAME --runs 4B-R6-N01,4B-R6-N02   # a draft authorisation; allows nothing
    python -m src.generate.benchmark_runner_r6 stages --run ID                              # stages again from a saved response
    python -m src.generate.benchmark_runner gate|run --run ID                               # the runner itself, for every revision

Run ids: `4B-R6-B01` to `B11` (the stored r6 benchmark inputs), `4B-R6-A01` to `A10` (the ten cases that r6 was developed
with; never independent) and `4B-R6-N01`, `N02`, ... (independent cases, read by `case_loader` from `CASES`).

The load, the watchdogs, the memory rules, the time limit, the power check and the unload are the existing runner's.
This module adds:

- **the approval.** A run needs an authorisation pinned in `benchmark_pins_r6.py`. It names the messages, the output format, the
  evidence, the context and, for an independent case, the case file and the file of expected answers, all by hash. It also
  names the frozen contract and the infrastructure freeze, and every file they list must be unchanged. A case blocked by the
  scope review is refused whatever the authorisation says.
- **the records.** One file each, written once: `request` (exactly what is sent), `response` (all that came back), `parsed`,
  `proposed` (the model's own fields), `checks`, `answer` (what a reader would see), `added` (what the program added),
  and the runner's `run` and `monitor` files with performance and safety.

The file of expected answers is only hashed, after the request exists. Its content is never read here.
**A retained claim is not a verified claim.** The checks found nothing against it; whether it is right is for the assessor.
"""
import argparse
import json
import re
import sys

from src.generate import answer_build as AB
from src.generate import answer_contract as CT
from src.generate import benchmark_generation as BG
from src.generate import benchmark_runner as BR
from src.generate import claim_check as CC
from src.generate import benchmark_pins_r6 as P

RUNNER_VERSION = "s8b-runner-r6-1"
AUTHORISATION_FORMAT = "s8b-r6-authorisation-1"
STAGES_VERSION = "s8b-run-stages-1"
R6, INFRA = BR.S8B / "r6", BR.S8B / "r6-infra"
RUNS, CASES = INFRA / "runs", BR.S8B / "independent-cases"
BLOCKED, INFRA_FREEZE, CONTRACT_FREEZE = INFRA / "blocked-cases.json", INFRA / "infrastructure-freeze.json", R6 / "freeze.json"
EVIDENCE = ("generation_input", "scope_labels", "relation_labels", "record_names", "view")
STAGES = ("parsed", "proposed", "checks", "answer", "added")
CONFIGURATION = "R6"
_ID = re.compile(r"4B-R6-(([ABN])\d\d)")
_NOTE = ("Simple checks compared each text with the cited evidence. 'retained' means that no check found anything against the claim, not that it is right. "
         "'conditionally_retained' means that something about it is open and it is shown with that condition; the claim may still be wrong.")
_counter = None


def is_r6(run_id):
    return _ID.fullmatch(run_id or "") is not None


# ---------------------------------------------------------------- the request

def _tokens(messages):
    global _counter
    _counter = _counter or BG.TokenCounter()               # the tokenizer only; no model
    return _counter.count(BG.chatml(messages))


def _evidence(kind, case_id):
    """(the authoritative evidence and its text, hash of the case file or None)"""
    if kind in "AB":
        cases = BR._json(R6 / ("inputs.json" if kind == "B" else "acceptance_inputs.json"))["cases"]
        if case_id not in cases:
            raise BR.Refused(f"there is no stored r6 input {case_id}")
        return {k: cases[case_id][k] for k in EVIDENCE}, None
    from src.generate import case_loader as CL
    path = CASES / f"{case_id}.case.json"
    if not path.exists():
        raise BR.Refused(f"no case file for {case_id}")
    try:
        x = CL.load(path)
    except CL.CaseError as e:
        raise BR.Refused(f"{path.name} is not a valid case: {json.dumps(e.problems, ensure_ascii=False)[:1500]}")
    if x["case_id"] != case_id:
        raise BR.Refused(f"{path.name} holds case {x['case_id']}")
    return {k: x[k] for k in EVIDENCE}, BR._file_sha(path)


def request(run_id):
    m = _ID.fullmatch(run_id or "")
    if m is None:
        raise BR.Refused(f"{run_id!r} is not an r6 run")
    from src.generate import benchmark_r6 as B6
    ev, case_sha = _evidence(m[2], m[1])
    r = B6.request(ev["view"])
    n = _tokens(r["messages"])
    return {"run_id": run_id, "case_id": m[1], "model": BR.MODELS["4B"], "configuration": CONFIGURATION, **r, "prompt_tokens": n, "num_ctx": BR.context_for(n),
            "production_eligible": False, "contract": {**B6.VERSIONS, "claim_check": CC.CLAIM_CHECK_VERSION, "answer_build": AB.ANSWER_BUILD_VERSION},
            "evidence": ev, "generation_input_sha256": BG._sha(ev["generation_input"]), "case_file_sha256": case_sha}


# ---------------------------------------------------------------- the approval

def _changed(files):
    return [p for p, h in files.items() if not (BR.ROOT / p).exists() or BR._file_sha(BR.ROOT / p) != h]


def _frozen(auth):
    """The contract and the infrastructure are the approved ones, and none of their files has changed."""
    for name, path, k in (("contract", CONTRACT_FREEZE, "contract_freeze_sha256"), ("infrastructure", INFRA_FREEZE, "infrastructure_freeze_sha256")):
        if not path.exists() or BR._file_sha(path) != auth.get(k):
            raise BR.Refused(f"the {name} freeze record is missing or not the authorised one")
        rec = BR._json(path)
        bad = _changed(rec["files"] if "files" in rec else {**rec["implementation"], **rec["specification"]})
        if bad:
            raise BR.Refused(f"files of the {name} freeze have changed: {bad}")


def _blocked(case_id):
    try:
        rows = BR._json(BLOCKED)["blocked"]
    except (OSError, ValueError, KeyError):
        raise BR.Refused("there is no readable record of blocked cases")
    if case_id in rows:
        raise BR.Refused(f"{case_id} is blocked: {rows[case_id]}")


def authorised(run_id):
    found = None
    for spec in P.PINS:                                    # all are read, so an edited one refuses every run
        auth = BR.pinned(spec)
        entry = next((r for r in auth["runs"] if r["run_id"] == run_id), None)
        if entry is not None:
            found = auth, {**entry, "authorisation": {"id": spec["id"], "sha256": spec["sha256"]}}
    if found is None:
        raise BR.Refused(f"{run_id or 'no run'} is not authorised")
    auth, entry = found
    if auth.get("format") != AUTHORISATION_FORMAT or auth.get("status") != "approved":
        raise BR.Refused(f"the authorisation is a {auth.get('status')} of format {auth.get('format')}, not an approved one of format {AUTHORISATION_FORMAT}")
    _frozen(auth)
    _blocked(_ID.fullmatch(run_id)[1])
    if entry.get("mains_power") is not True or "after" not in entry:
        raise BR.Refused("an r6 authorisation must set mains_power and say which run comes first")
    return entry


def _expectation_sha(case_id):
    p = CASES / f"{case_id}.expected.json"
    return BR._file_sha(p) if case_id[0] == "N" and p.exists() else None


def request_problems(q, entry):
    bad = [f"{k} is not the authorised one" for k in ("generation_input_sha256", "case_file_sha256") if q[k] != entry.get(k)]
    if BG._sha(q["format"]) != entry.get("format_sha256"):
        bad.append("the output format is not the authorised one")
    now = _expectation_sha(q["case_id"])
    if now != entry.get("expectation_sha256") or (now is None and q["case_id"][0] == "N"):
        bad.append("the expectation file is missing or not the one fixed before the run")
    return bad


def draft(run_ids, name):
    """An authorisation to be reviewed. It allows nothing until it is approved and pinned."""
    runs = []
    for r in run_ids:
        q = request(r)
        runs.append({**{k: q[k] for k in ("run_id", "case_id", "model", "configuration", "prompt_tokens", "num_ctx", "generation_input_sha256", "case_file_sha256")},
                     "messages_sha256": BG._sha(q["messages"]), "format_sha256": BG._sha(q["format"]), "expectation_sha256": _expectation_sha(q["case_id"]),
                     "mains_power": True, "after": runs[-1]["run_id"] if runs else None, "after_rule": "safety_only"})
    return {"format": AUTHORISATION_FORMAT, "authorisation_id": name, "status": "draft",
            "note": "A draft allows nothing. The architecture review approves it by setting status to 'approved', and it takes effect only when its digest is in src/generate/benchmark_pins_r6.py.",
            "contract_freeze_sha256": BR._file_sha(CONTRACT_FREEZE), "infrastructure_freeze_sha256": BR._file_sha(INFRA_FREEZE) if INFRA_FREEZE.exists() else None,
            "environment": BR.ENVIRONMENTS[BR.MODELS["4B"]]["id"], "conditions": ["one attempt for each run", "no change between runs", "a wrong or cut answer is a result and stops nothing", "a safety stop ends everything that follows"],
            "runs": runs}


# ---------------------------------------------------------------- the records

def _once(path, obj):
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str)


def save_request(folder, q):
    """Exactly what is sent, and the evidence that its answer is checked against."""
    body = BG.chat_body(q["messages"], q["num_ctx"], model=q["model"], format=q["format"])
    _once(folder / f"{q['run_id']}_request.json", {"run_id": q["run_id"], "runner_version": RUNNER_VERSION, "contract": q["contract"], "body": body, "body_sha256": BG._sha(body),
                                                   "rendered_prompt": BG.chatml(q["messages"]), "rendered_prompt_note": "the model's chat template applied to the messages; Ollama applies it itself. The format is sent as a grammar",
                                                   "case_file_sha256": q["case_file_sha256"], "evidence": q["evidence"]})
    return BG._sha(body)


def _fate(r):
    if r["outcome"] == "violation":
        return "rejected"
    if r["outcome"] == "consistent":
        return "retained"
    return "conditionally_retained" if r["field"] == "claims" else "unresolved"


def stages(evidence, ans):
    """The five records between the raw response and the assessor. Pure: the same response gives the same records."""
    text, done = ans["text"], ans["done_reason"]
    ev = CC.Evidence(*(evidence[k] for k in EVIDENCE[:4]))
    parsed, problems = CC.read_output(text, done)
    try:
        raw = json.loads(text)
    except ValueError:
        raw = None
    a = AB.build(ev, text, done)
    items = a["trace"]["items"]
    rows = [{**{k: r[k] for k in ("field", "n", "text", "cites", "outcome")}, "fate": _fate(r), **{k: r[k] for k in ("findings", "shown", "why_not_shown", "repeats", "periods", "groups", "semantic_support")}} for r in items]
    count = {}
    for r in rows:
        count.setdefault(r["field"], {}).setdefault(r["fate"], 0)
        count[r["field"]][r["fate"]] += 1
    return {
        "parsed": {"done_reason": done, "truncated": done != "stop", "malformed": raw is None, "fits_contract": parsed is not None, "problems": problems, "contract": CT.ANSWER2_VERSION},
        "proposed": {"note": "the model's own fields, before any check. null: the output is not readable JSON", "fields": raw, "raw_text": text},
        "checks": {"note": _NOTE, "claim_check": CC.CLAIM_CHECK_VERSION, "counts": count, "items": rows},
        "answer": {"answer_build": AB.ANSWER_BUILD_VERSION, "text": AB.render_text(a), "answer": {k: v for k, v in a.items() if k != "trace"}},
        "added": {"note": "written by the program from the evidence, not by the model", "record_facts": a["record_facts"], "limitations": [x for x in a["limitations"] if x["code"] != "note_of_the_model"],
                  "conditions": [{"text": p["text"], "conditions": p["conditions"]} for p in a["points_to_confirm"]], "not_answered": [x for x in a["not_answered"] if x["basis"] == "evidence"],
                  "period_support": a["period_support"], "refusal": a["refusal"]}}


def save_response(folder, run_id, ans):
    _once(folder / f"{run_id}_response.json", ans)


def save_stages(folder, run_id):
    """From the two saved files only, so the records can be made again without the model."""
    ans, q = (BR._json(folder / f"{run_id}_{n}.json") for n in ("response", "request"))
    have = [n for n in STAGES if (folder / f"{run_id}_{n}.json").exists()]
    if have:
        raise BR.Refused(f"records of {run_id} exist and are never overwritten: {have}")
    for n, x in stages(q["evidence"], ans).items():
        _once(folder / f"{run_id}_{n}.json", {"run_id": run_id, "stage": n, "stages_version": STAGES_VERSION, "response_sha256": BG._sha(ans), **x})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["draft", "stages"])
    ap.add_argument("--run", default="")
    ap.add_argument("--runs", default="")
    ap.add_argument("--id", default="")
    a = ap.parse_args(argv)
    try:
        if a.command == "stages":
            if not is_r6(a.run) or not (RUNS / f"{a.run}_response.json").exists():
                raise BR.Refused(f"there is no saved response of {a.run!r}")
            save_stages(RUNS, a.run)
        else:
            out = INFRA / f"draft-{a.id}.json"
            if not re.fullmatch(r"[a-z0-9-]+", a.id) or out.exists():
                raise BR.Refused("a draft needs a new id of small letters, digits and hyphens")
            _once(out, draft([r for r in a.runs.split(",") if r], a.id))
            print("draft written; it allows nothing:", out)
    except BR.Refused as e:
        print("refused:", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
