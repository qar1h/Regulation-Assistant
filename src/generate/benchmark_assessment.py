"""S8-B: the record of one source-based assessment of an r6 run (`s8b-assessment-1`). It judges nothing itself.

    python -m src.generate.benchmark_assessment blank --run ID     # the empty form, from the run's saved records
    python -m src.generate.benchmark_assessment check --run ID     # is the filled form complete and free of contradictions?

The assessor reads the sources and fills the form (`data/benchmark/s8b/r6-infra/assessment-format.md`). The raw output of the model and the final
answer are judged apart. The mechanical result of a claim (`fate`) is copied from the run and cannot be changed; its meaning is
judged separately. There is no score. The form knows no case: expectations come from the case author's own file, if there is one.
"""
import argparse
import json
import sys

from src.generate import benchmark_generation as BG

FORMAT = "s8b-assessment-1"
TOPICS = ("institution_scope", "temporal_interpretation", "relationship_interpretation", "source_defect_handling", "question_coverage")
SIDES = ("raw_model", "final_answer")
ANSWER = ("correct", "partly_correct", "incorrect", "nothing_to_judge")
TOPIC = ("right", "partly_right", "wrong", "not_applicable")
CLAIM = {"correct": ("correct", "incorrect", "undecided"), "semantic_support": ("supported", "partly_supported", "not_supported", "contradicted", "undecided"),
         "citation_support": ("full", "part", "none", "wrong_source", "no_citation")}
FIELDS = ("claims", "conflicts", "limits", "not_answered")
SHOWN = ("retained", "conditionally_retained")
digest = BG._sha


def _claims(files):
    """Every text of the model with its mechanical result; `not_checked` when the output failed as a whole."""
    items = files["checks"]["items"]
    if items:
        return [{k: r[k] for k in ("field", "n", "text", "cites", "fate", "shown")} for r in items]
    out, raw = [], files["proposed"]["fields"]
    for f in FIELDS if isinstance(raw, dict) else ():
        for n, x in enumerate(raw.get(f) if isinstance(raw.get(f), list) else [], 1):
            t, c = (x.get("text"), x.get("cites")) if isinstance(x, dict) else (x, [])
            out.append({"field": f, "n": n, "text": t, "cites": c, "fate": "not_checked", "shown": False})
    return out


def blank(files):
    side = lambda: {"regulatory_correctness": None, "why": None, **{t: {"verdict": None, "why": None} for t in TOPICS}, "material_omissions": None}
    return {"format": FORMAT, "run_id": files["request"]["run_id"], "response_sha256": digest(files["response"]),
            "assessor": {"kind": None, "who": None}, "sources_read": [],
            "output": {k: files["parsed"][k] for k in ("truncated", "malformed", "fits_contract")},
            "claims": [{**c, "correct": None, "semantic_support": None, "citation_support": None, "condition_needed": None, "why": None} for c in _claims(files)],
            "raw_model": side(), "final_answer": {**side(), "status": files["answer"]["answer"]["status"], "unnecessary_conditions": None, "answer_construction_errors": None},
            "refusal": {"refused": None, "evidence_was_enough": None, "usefulness_failure": None, "why": None},
            "expectation": {"status_accepted": None, "must": [], "must_not": []}, "notes": None}


def _text(x):
    return isinstance(x, str) and x.strip() != ""


def _words(s):
    return " ".join(s.split())


def problems(r, files, expectation=None):
    want, bad = blank(files), []
    if set(r) != set(want):
        bad.append(f"fields: {sorted(set(r) ^ set(want))} (there is no score field)")
        return bad
    for k in ("format", "run_id", "response_sha256", "output"):
        if r[k] != want[k]:
            bad.append(f"{k} is not that of this run")
    if r["assessor"].get("kind") not in ("agent", "person") or not _text(r["assessor"].get("who")):
        bad.append("assessor: say whether an agent or a person, and who")

    have = _words(" ".join(e["text"] for e in files["request"]["evidence"]["generation_input"]["evidence"]))
    if not r["sources_read"] and files["request"]["evidence"]["generation_input"]["evidence"]:
        bad.append("sources_read is empty: every assessment rests on words that were read")
    for i, s in enumerate(r["sources_read"]):
        if s.get("where") not in ("evidence", "record", "saved_page") or not all(_text(str(s.get(k) or "")) for k in ("document", "place", "words")):
            bad.append(f"sources_read[{i}] needs where (evidence, record or saved_page), document, place and words")
        elif s["where"] == "evidence" and _words(s["words"]) not in have:
            bad.append(f"sources_read[{i}]: these words are not in the evidence")

    fixed = ("field", "n", "text", "cites", "fate", "shown")
    if [{k: c.get(k) for k in fixed} for c in r["claims"]] != [{k: c[k] for k in fixed} for c in want["claims"]]:
        bad.append("claims: the texts and mechanical results must be those of the run, all of them")
    for c in r["claims"]:
        at = f"{c.get('field')}[{c.get('n')}]"
        bad += [f"{at}: {k} must be one of {', '.join(ws)}" for k, ws in CLAIM.items() if c.get(k) not in ws]
        if not _text(c.get("why")):
            bad.append(f"{at}: why is empty")
        if c.get("correct") == "correct" and c.get("semantic_support") in ("not_supported", "contradicted"):
            bad.append(f"{at}: a claim without support in the evidence is not recorded as correct")
        if (c.get("condition_needed") in ("yes", "no")) is not (c.get("fate") == "conditionally_retained"):
            bad.append(f"{at}: condition_needed is yes or no for a claim shown with a condition, and null for any other")

    for side in SIDES:
        s = r[side]
        if s.get("regulatory_correctness") not in ANSWER or not _text(s.get("why")):
            bad.append(f"{side}: regulatory_correctness must be one of {', '.join(ANSWER)}, with a why")
        for t in TOPICS:
            v = s.get(t) or {}
            if v.get("verdict") not in TOPIC or not _text(v.get("why")):
                bad.append(f"{side}.{t}: verdict must be one of {', '.join(TOPIC)}, with a why")
        lists = ("material_omissions",) + (("unnecessary_conditions", "answer_construction_errors") if side == "final_answer" else ())
        for k in lists:
            if not isinstance(s.get(k), list) or not all(isinstance(x, dict) and _text(x.get("what")) and _text(x.get("source")) for x in s[k]):
                bad.append(f"{side}.{k}: a list of {{what, source}}, empty if there is none")
        wrong = [c for c in r["claims"] if c.get("correct") == "incorrect" and (side == "raw_model" or c.get("shown"))]
        if s.get("regulatory_correctness") == "correct":
            if wrong:
                bad.append(f"{side}: it contains {len(wrong)} incorrect claim(s), so it is not correct" + ("; a condition does not make a wrong claim right" if side == "final_answer" else ""))
            if s.get("material_omissions"):
                bad.append(f"{side}: an answer with a material omission is not correct")
    if r["final_answer"].get("status") != want["final_answer"]["status"]:
        bad.append("final_answer.status is not that of this run")

    f = r["refusal"]
    if not all(isinstance(f.get(k), bool) for k in ("refused", "evidence_was_enough", "usefulness_failure")) or not _text(f.get("why")):
        bad.append("refusal: refused, evidence_was_enough and usefulness_failure are true or false, with a why")
    elif f["refused"] and f["evidence_was_enough"] and not f["usefulness_failure"]:
        bad.append("refusal: a refusal although the evidence was enough is a usefulness failure")

    e = r["expectation"]
    if expectation is not None:
        if not isinstance(e.get("status_accepted"), bool):
            bad.append("expectation: status_accepted is true or false")
        for k, ok in (("must", lambda v: v in ("met", "partly_met", "not_met")), ("must_not", lambda v: isinstance(v, bool))):
            if sorted(x.get("id") or "" for x in e.get(k) or []) != sorted(x["id"] for x in expectation[k]):
                bad.append(f"expectation.{k}: every entry of the author's file must be judged once")
            bad += [f"expectation.{k} {x.get('id')}: judge in_raw_model and in_final_answer, with a why" for x in e.get(k) or []
                    if not ok(x.get("in_raw_model")) or not ok(x.get("in_final_answer")) or not _text(x.get("why"))]
    return bad


def summary(r):
    """Counts of the filled form. Several numbers on purpose, never one."""
    of = lambda word, *fates: sum(c["correct"] == word and c["fate"] in fates for c in r["claims"])
    count = lambda k: {v: sum(c[k] == v for c in r["claims"]) for v in dict.fromkeys(c[k] for c in r["claims"])}
    names = {"retained": ("retained",), "displayed_conditionally": ("conditionally_retained",), "rejected": ("rejected", "unresolved"), "not_checked": ("not_checked",)}
    return {"claims": {**{f"{w}_{n}": of(w, *fs) for n, fs in names.items() for w in ("correct", "incorrect")}, "undecided": sum(c["correct"] == "undecided" for c in r["claims"]),
                       "condition_not_needed": sum(c["condition_needed"] == "no" for c in r["claims"])},
            "mechanical": count("fate"), "semantic": count("semantic_support"), "citations": count("citation_support"),
            **{s: {"regulatory_correctness": r[s]["regulatory_correctness"], **{t: r[s][t]["verdict"] for t in TOPICS}, "material_omissions": len(r[s]["material_omissions"])} for s in SIDES},
            "unnecessary_conditions": len(r["final_answer"]["unnecessary_conditions"]), "answer_construction_errors": len(r["final_answer"]["answer_construction_errors"]),
            "usefulness_failure": r["refusal"]["usefulness_failure"], "output": r["output"]}


def main(argv=None):
    from src.generate import benchmark_runner as BR, benchmark_runner_r6 as R
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["blank", "check"])
    ap.add_argument("--run", required=True)
    a = ap.parse_args(argv)
    if not R.is_r6(a.run) or not (R.RUNS / f"{a.run}_answer.json").exists():
        print("refused: there are no saved records of", a.run)
        return 2
    files = {n: BR._json(R.RUNS / f"{a.run}_{n}.json") for n in ("request", "response", *R.STAGES)}
    out = R.INFRA / "assessments" / f"{a.run}.json"
    if a.command == "blank":
        out.parent.mkdir(exist_ok=True)
        R._once(out, blank(files))
        print(out)
        return 0
    exp = R.CASES / f"{a.run[-3:]}.expected.json"
    r = BR._json(out)
    bad = problems(r, files, BR._json(exp) if exp.exists() else None)
    print("\n".join(bad) or json.dumps(summary(r), indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
