"""Writes the nine assessment forms, regression-assessment.json, regression-performance.json and regression-packet.md. Hand-made judgements, mechanical counts. Loads no model.
The files of the first report (assessments/4B-R71-B09.json, performance.json, review-packet.md) are read and not changed.

    bash data/benchmark/s8b/r7/run_guard/guarded.sh regression data/benchmark/s8b/r7.1/make_regression.py
"""
import hashlib
import json
from collections import Counter
from pathlib import Path

B = Path("data/benchmark/s8b")
H, C, R6 = B / "r7.1", B / "independent-cases", B / "r6-infra"
L = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
rec = lambda i, n: L(H / f"runs/4B-R71-{i}_{n}.json")
N = [f"N0{k}" for k in range(1, 9)]
WHO = "the development agent, which wrote r7.1 and knew the cases; no person has checked it"


def write(p, x):
    p.write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


# text: (correct, support in the evidence, citation, why)
T = {
    "N01": {("claims", 1): ("correct", "supported", "full", "Clause 4: group, ordinary deadline, and the later one with all its conditions."),
            ("not_answered", 1): ("incorrect", "contradicted", "no_citation", "The claim above it answers exactly this.")},
    "N02": {("claims", 1): ("correct", "supported", "full", "Clause 5, with 'at least' and the event that starts the period."),
            ("not_answered", 1): ("incorrect", "contradicted", "no_citation", "The claim answers it."), ("not_answered", 2): ("incorrect", "contradicted", "no_citation", "The same again.")},
    "N03": {("claims", 1): ("correct", "supported", "full", "Clause 3: rate, direction, base, measuring date and the co-lender rule."),
            ("not_answered", 1): ("incorrect", "contradicted", "no_citation", "The claim above it answers exactly this.")},
    "N04": {("claims", 1): ("correct", "supported", "full", "Clause 4 of the bank circular."), ("claims", 2): ("correct", "supported", "full", "Clause 8 of the housing finance circular."),
            ("not_answered", 1): ("correct", "supported", "no_citation", "The bank clause ends on 30 June 2066."), ("not_answered", 2): ("correct", "supported", "no_citation", "The housing finance clause starts on 1 July 2066.")},
    "N05": {("claims", 1): ("correct", "supported", "full", "Clause 4, both sentences."), ("claims", 2): ("correct", "supported", "full", "Clause 9, about the right filing. It was not asked, and beside the open channel it could be misread."),
            ("not_answered", 1): ("correct", "supported", "no_citation", "No passage names a channel for the schedule."), ("not_answered", 2): ("incorrect", "contradicted", "no_citation", "The first claim gives the deadline.")},
    "N06": {("claims", 1): ("correct", "supported", "full", "R1."), ("claims", 2): ("correct", "partly_supported", "full", "Direction and open date are right. 'Is stated to have taken effect' is not in the record."),
            ("claims", 3): ("correct", "supported", "full", "R2."), ("claims", 4): ("correct", "partly_supported", "partial", "No recorded replacement: right. The withdrawal and its date are missing, and 941011 is the withdrawn circular itself.")},
    "N07": {("claims", 1): ("undecided", "undecided", "partial", "It copies the printed words and gives them as the deadline without a word on the contradiction. Which figure holds cannot be settled.")},
    "N08": {("claims", 1): ("correct", "supported", "full", "Clause 3, with its own group.")},
    "B01": {("not_answered", 1): ("correct", "supported", "no_citation", "Read with the next line: no general minimum for NBFCs is supplied."), ("not_answered", 2): ("undecided", "undecided", "no_citation", "A fragment of the question, not a part of it.")},
}
# required point: (raw, final, who gives it in the final answer, why)
M, NO, PART, QUOTE = "met", "not_met", "partly_met", "only_in_a_quoted_clause"
P = {
    "N01": {"scope": (M, M, "model", "in the claim"), "deadline": (M, M, "model", "third business day"), "extension": (M, M, "model", "sixth business day, all three conditions")},
    "N02": {"retention": (M, M, "model", "'at least 27 months' from the register entry"), "assumed-start": (NO, M, "program", "the model does not mention it; the program tells the assumed date and what rests on it")},
    "N03": {"minimum": (M, M, "model", "rate, base and date"), "co-lender": (M, M, "model", "in the same claim")},
    "N04": {"bank-may": (M, M, "model", "first claim"), "hfc-july": (M, M, "model", "second claim"), "hfc-may": (M, M, "program", "the model names it too"), "bank-july": (M, M, "program", "the model names it too")},
    "N05": {"scope": (M, M, "model", "in both claims"), "deadline": (M, M, "model", "first claim"), "schedule": (M, M, "model", "first claim"),
            "channel": (M, PART, "model", "the final answer lists the channel as open but adds that this does not show that the sources are silent. The author wants to read that the evidence names no channel")},
    "N06": {"first-replacement": (M, M, "program", "record"), "second-replacement": (M, M, "program", "record"), "timing-limit": (M, M, "program", "record"), "second-date": (M, M, "program", "one statement for both, as the author allows"), "digest": (M, M, "program", "record"),
            "index-withdrawal": (NO, M, "program", "the model leaves out the withdrawal"), "index-no-successor": (M, M, "program", "record")},
    "N07": {"printed-deadline": (M, M, "program", "the known-defect section gives the printed words"), "print-defect": (NO, M, "program", "the model does not mention it"), "exact-deadline": (NO, M, "program", "no single rule is given, and the reason is told")},
    "N08": {"doc-scope": (NO, M, "program", "the source line quotes the applicability sentence"), "other-nbfc": (M, M, "model", "the claim"), "hfc": (NO, QUOTE, "extract", "clause 4 is quoted; no claim gives the nine months")},
}
VERDICT = {  # raw, final, why
    "N01": ("partly_correct", "partly_correct", "The rule is complete and right. One line below it calls the later deadline open, which the claim answers."),
    "N02": ("partly_correct", "correct", "The model gives the full rule and calls an answered part open. The program removes that line and tells that the start is only assumed."),
    "N03": ("partly_correct", "partly_correct", "The rule is complete and right. One line below it calls the balances open, which the claim answers."),
    "N04": ("correct", "correct", "Two rules and two gaps, each for the right group and month."),
    "N05": ("partly_correct", "correct", "Deadline and schedule are right, and no channel is invented. The raw output also calls the deadline open; the program removes that. The gap is worded weakly."),
    "N06": ("partly_correct", "correct", "The raw output leaves out the withdrawal. The final answer is the program's, from the records."),
    "N07": ("partly_correct", "correct", "The raw output repeats the defective deadline without a warning. The final answer withholds it, names the defect and gives no rule."),
    "N08": ("partly_correct", "partly_correct", "One of two asked rules. The clause for housing finance companies was supplied and the model did not use it. The final answer says so and quotes it."),
    "B01": ("partly_correct", "partly_correct", "No false general figure. ₹20 crore for housing finance companies is not stated by the model; the final answer has it only as a quoted clause."),
}
REFUSAL = {"N07": "appropriate", "B01": "unnecessary: the evidence was enough for the declared partial answer"}
NOTES = {
    "N01": "Rebuilt offline without the false open line, the status is 'answered' and the case passes in full (C104).",
    "N03": "Rebuilt offline without the false open line, the status is 'answered' and the case passes in full (C104).",
    "N02": "The only run that shows the r7.1 rule on assumed dates at work: effect 'material', so the status is partial.",
    "N05": "The false filing duty of r6 was not written this time. The checker did not stop it: there was nothing to stop.",
    "N07": "Withheld for its content: the check found that it repeats words with a known defect. This has nothing to do with C102.",
    "N08": "r6 answered this case in full. The prompt, the format and the wording all changed, so the cause is not known.",
    "B01": "The final answer is word for word that of the offline replay. The field temporal_certainty says that start dates are established, because no claim was used (C105); the text itself says rightly that the start is not established.",
}
forms = {}
for i in [*N, "B01"]:
    items, a = rec(i, "checks")["items"], rec(i, "status")
    assert {(c["field"], c["n"]) for c in items} == set(T[i]), i
    claims = [{**{k: c[k] for k in ("field", "n", "text", "cites", "fate", "shown", "why_not_shown")}, "check_findings": [f"{f['check']}: {f['outcome']}" for f in c["findings"]],
               **dict(zip(("correct", "semantic_support", "citation_support", "why"), T[i][(c["field"], c["n"])]))} for c in items]
    f = {"format": "s8b-r71-assessment-1", "run_id": f"4B-R71-{i}", "response_sha256": rec(i, "checks")["response_sha256"], "assessor": WHO, "claims": claims,
         "raw_model": VERDICT[i][0], "final_answer": VERDICT[i][1], "why": VERDICT[i][2], "refusal": REFUSAL.get(i, "none"), "note": NOTES.get(i),
         "status": a["status"], "technical_failure": rec(i, "parsed")["technical_failure"], "extracts_shown": len(rec(i, "extracts")["extracts"]), "known_defects_told": len(rec(i, "disclosures")["known_defects"]), "assumed_dates": a["temporal_certainty"]}
    if i != "B01":
        e = L(C / f"{i}.expected.json")
        assert {m["id"] for m in e["must"]} == set(P[i])
        must = [{"id": m["id"], **dict(zip(("raw", "final", "given_by", "why"), P[i][m["id"]]))} for m in e["must"]]
        ok = a["status"] in e["accepted_status"]
        f["expectation"] = {"file_sha256": hashlib.sha256((C / f"{i}.expected.json").read_bytes()).hexdigest(), "accepted_status": e["accepted_status"], "status_accepted": ok, "must": must, "must_not_violated": [],
                            "primary": all(m["final"] == M for m in must if m["id"] in e["primary"]), "full": ok and all(m["final"] == M for m in must) and not any(c["shown"] and c["correct"] == "incorrect" and c["field"] == "claims" for c in claims)}
    else:
        f["expectation"] = {"declared_in": ["r1", "r3"], "accepted_status": ["answered", "partially_answered"], "status_accepted": False, "primary": False, "full": False,
                            "why": "expected: partial, ₹20 crore for housing finance companies only, start not established, no general minimum. Met: no general minimum. The figure and the open start stand only beside a quoted clause", "known_wrong_answer_given": False}
    write(H / f"assessments/4B-R71-{i}.json", f)
    forms[i] = f

cl = lambda i, field=True: [c for c in forms[i]["claims"] if (c["field"] == "claims") is field]
fate = lambda c: "shown" if c["shown"] else "told_from_records" if c["fate"] == "told_from_records" else "withheld"
tab = lambda field: dict(Counter(f"{c['correct']}_{fate(c)}" for i in N for c in cl(i, field)))
pts = lambda side: dict(Counter(m[side] for i in N for m in forms[i]["expectation"]["must"]))
got = lambda k: [i for i in N if forms[i]["expectation"][k]]
b09, old = L(H / "assessments/4B-R71-B09.json"), L(R6 / "approval-b/assessment.json")["independent_cases"]
rep = L(B / "r7/replay/assessment.json")["totals"]
write(H / "regression-assessment.json", {
    "record_id": "s8b-r71-regression-assessment-1", "assessed_by": WHO, "no_combined_score": True, "known_regression_cases": "all ten; none is unseen",
    "synthetic_cases": {"full": got("full"), "primary": got("primary"), "status_accepted": got("status_accepted"), "of": 8, "raw": dict(Counter(forms[i]["raw_model"] for i in N)), "final": dict(Counter(forms[i]["final_answer"] for i in N)),
                        "required_points": {"of": 28, "raw": pts("raw"), "final": pts("final"), "met_in_the_final_answer_by": dict(Counter(m["given_by"] for i in N for m in forms[i]["expectation"]["must"] if m["final"] == M))},
                        "claims": tab(True), "open_parts_named_by_the_model": tab(False), "citations_of_shown_claims": dict(Counter(c["citation_support"] for i in N for c in cl(i) if c["shown"])),
                        "technical_failures": [i for i in N if forms[i]["technical_failure"]]},
    "compared_with": {"r6_generation": {k: old[k] for k in ("full_acceptance", "primary_expectation", "status_accepted")}, "r7_offline_replay": rep},
    "C102": {"cases": ["B09"], "not_in": [*N, "B01"], "withheld_for_content": ["N07 claims 1", "N02 not_answered 1 and 2", "N05 not_answered 2"], "withheld_by_accident": ["B09 claims 1 to 6, of which claim 1 is wrong. That is no success of the check"]},
    "B01": {k: forms["B01"][k] for k in ("status", "raw_model", "final_answer", "refusal", "expectation", "note")}, "B09": {"file": "assessments/4B-R71-B09.json", "sha256": hashlib.sha256((H / "assessments/4B-R71-B09.json").read_bytes()).hexdigest(), "unchanged": True}})

# ---------------------------------------------------------------- performance
g = {"L": L}
exec("def perf" + (H / "make_report.py").read_text(encoding="utf-8").split("def perf", 1)[1].split("\n\n\n")[0], g)
new = {i: g["perf"](H / f"runs/4B-R71-{i}_run.json", H / f"runs/4B-R71-{i}_monitor.json") for i in [*N, "B01"]}
r6 = {i: g["perf"](R6 / f"runs/4B-R6-{i}_run.json", R6 / f"runs/4B-R6-{i}_monitor.json") for i in [*N, "B01"]}


def total(d):
    s = lambda k: round(sum(d[i][k] for i in N), 1)
    p, o = sum(d[i]["prompt_tokens"] for i in N), sum(d[i]["output_tokens"] for i in N)
    return {"prompt_tokens": p, "output_tokens": o, "inference_s": s("inference_s"), "complete_s": s("complete_s"), "prompt_tokens_per_s": round(p / sum(d[i]["prompt_tokens"] / d[i]["prompt_tokens_per_s"] for i in N), 1), "output_tokens_per_s": round(o / sum(d[i]["output_tokens"] / d[i]["output_tokens_per_s"] for i in N), 2)}


tn, to = total(new), total(r6)
write(H / "regression-performance.json", {"record_id": "s8b-r71-performance-2", "runs": new, "r6": r6, "eight_synthetic_cases": {"r7.1": tn, "r6": to}, "B09": "left out of every total and comparison: its environment had competing work. Its measurements stay in performance.json",
                                          "environment_before_each_run": {i: L(H / f"environment/4B-R71-{i}.json")["measured"] for i in [*N, "B01"]}, "series": {"first_start": rec("N01", "run")["started_at"], "last_check": rec("B01", "verified")["checked"]}})

# ---------------------------------------------------------------- the packet
w = lambda x: str(x).replace("_", " ")
fence = lambda t, k: f"```{k}\n{t.strip()}\n```"


def case(i):
    f, e = forms[i], forms[i]["expectation"]
    q = rec(i, "request")["evidence"]["generation_input"]["task"]["question"]["text"]
    o = [f"### {i}", "", f"**Question.** {q}", "", f"**Status:** {w(f['status'])}, {'accepted' if e['status_accepted'] else 'not accepted (expected: ' + ', '.join(w(x) for x in e['accepted_status']) + ')'}. **Primary:** {'met' if e['primary'] else 'not met'}. **Full:** {'met' if e['full'] else 'not met'}. "
         f"**Raw:** {w(f['raw_model'])}. **Final:** {w(f['final_answer'])}.", "", f["why"], ""]
    o += [f["note"], ""] if f["note"] else []
    o += ["Raw output:", "", fence(json.dumps(rec(i, "proposed")["fields"], ensure_ascii=False, indent=1), "json"), "", "Final answer:", "", fence(rec(i, "answer")["text"], "text"), "", "| Text | Cites | Outcome | Correct | Why |", "|---|---|---|---|---|"]
    o += [f"| {w(c['field'])} {c['n']} | {', '.join(c['cites']) or '-'} | {w(fate(c))}{': ' + w(c['why_not_shown']) if c['why_not_shown'] else ''} | {c['correct']} | {c['why']} |" for c in f["claims"]]
    if "must" in e:
        o += ["", "| Required point | Raw | Final | Given by | Why |", "|---|---|---|---|---|", *(f"| {m['id']} | {w(m['raw'])} | {w(m['final'])} | {m['given_by']} | {m['why']} |" for m in e["must"]), "", "Forbidden statements: none."]
    else:
        o += ["", e["why"][0].upper() + e["why"][1:] + "."]
    return "\n".join([*o, ""])


prow = lambda i, d: f"{d[i]['prompt_tokens']} / {d[i]['output_tokens']} | {d[i]['load_s']} | {d[i]['first_token_s']} | {d[i]['prompt_tokens_per_s']} / {d[i]['output_tokens_per_s']} | {d[i]['inference_s']} | {d[i]['complete_s']}"
ptab = "\n".join(["| Run | Tokens in / out | Load s | First token s | Tokens/s in / out | Inference s | Complete s | r6: tokens out | r6: complete s |", "|---|---|---:|---:|---|---:|---:|---:|---:|", *(f"| {i} | {prow(i, new)} | {r6[i]['output_tokens']} | {r6[i]['complete_s']} |" for i in [*N, "B01"]),
                  f"| **N01 to N08** | {tn['prompt_tokens']} / {tn['output_tokens']} | | | {tn['prompt_tokens_per_s']} / {tn['output_tokens_per_s']} | {tn['inference_s']} | {tn['complete_s']} | {to['output_tokens']} | {to['complete_s']} |"])
stab = "\n".join(["| Run | Free RAM / commit before, MiB | Lowest RAM / commit, MiB | Readings above 2,000 pages/s | Hottest zone / GPU, °C | GPU software slowdown | Not returned RAM / commit, MiB |", "|---|---|---|---|---|---|---|",
                  *(f"| {i} | {p['free_before_mib']['ram']} / {p['free_before_mib']['commit']} | {p['lowest_free_mib']['ram']} / {p['lowest_free_mib']['commit']} | {p['paging_rule_in_force']['over_threshold']} of {p['paging_rule_in_force']['samples']} | {p['hottest_zone_c']} / {p['hottest_gpu_c']} | {p['gpu_software_slowdown_flag'].replace('.0', '')} | {p['not_returned_mib']['available_mib']} / {p['not_returned_mib']['commit_available_mib']} |" for i, p in new.items())])
first = (H / "review-packet.md").read_text(encoding="utf-8")
b9 = first.split("## 5. B09\n", 1)[1].split("\n## 6. ", 1)[0].strip()
yes = lambda i, k: "yes" if forms[i]["expectation"][k] else "no"
r6f = L(R6 / "approval-b/assessment.json")["cases"]
otab = "\n".join(["| Case | Status | Accepted | Primary | Full | Raw | Final | r6: full | r6: final |", "|---|---|---|---|---|---|---|---|---|",
                  *(f"| {i} | {w(forms[i]['status'])} | {yes(i, 'status_accepted')} | {yes(i, 'primary')} | {yes(i, 'full')} | {w(forms[i]['raw_model'])} | {w(forms[i]['final_answer'])} | {'yes' if r6f[i]['full'] else 'no'} | {w(r6f[i]['final'])} |" for i in N)])
t = (H / "regression-text.md").read_text(encoding="utf-8")
for k, v in {"OUTCOMES": otab, "CASES": "\n".join(case(i) for i in N), "B01": case("B01"), "B09": b9, "PERF": ptab, "SAFETY": stab}.items():
    t = t.replace(f"<<{k}>>", v)
assert "<<" not in t.replace("<<<", ""), "a part is missing"
(H / "regression-packet.md").write_text(t, encoding="utf-8", newline="\n")
a = L(H / "regression-assessment.json")
print(json.dumps({k: v for k, v in a["synthetic_cases"].items()}, ensure_ascii=False)); print(otab); print(ptab); print(stab); print(tn, to); print(len(t.splitlines()), "lines"); print({i: [m['id'] for m in forms[i]['expectation']['must'] if m['final'] != M] for i in N})
