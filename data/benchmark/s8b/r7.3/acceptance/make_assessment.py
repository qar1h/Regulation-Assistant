"""Writes the four assessment forms, assessment.json and review-packet.md. Hand-made judgements, mechanical counts. No model. Usage: guarded.sh LABEL make_assessment.py"""
import hashlib
import json
from collections import Counter
from pathlib import Path

B = Path("data/benchmark/s8b")
A, R = B / "r7.3/acceptance", B / "r7.3/runs"
L = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
rec = lambda i, n: L(R / f"4B-R73-{i}_{n}.json")
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
P = ("P01", "P02", "P03", "P04")
NAME = {"P03": "P03 version 2"}
WHO = "the implementation agent, which built r7.3 and had read the expected answers; no person has checked it"
M, PA, NO, Q = "met", "partly_met", "not_met", "only_in_a_quotation"

# text of the model: (label, support, citation, why). "right_rule_wider_period": the rule is right, the period written is wider than the one asked
T = {
    "P01": {("claims", 1): ("correct_but_incomplete", "supported", "full", "Deadline, triggering event and exception are right. It does not say that the rule is about applications received through a broker; it says 'applicants'.")},
    "P02": {("claims", 1): ("correct_but_incomplete", "supported", "full", "The right filing and deadline. 'Unplanned' and the recipient, the Merevale Financial Authority, are missing."),
            ("claims", 2): ("correct", "supported", "full", "All three items, and the count is taken at the start of the interruption."),
            ("not_answered", 1): ("incorrect", "contradicted", "no_citation", "The first claim gives the deadline."), ("not_answered", 2): ("incorrect", "contradicted", "no_citation", "The second claim gives the contents.")},
    "P03": {("claims", 1): ("right_rule_wider_period", "partly_supported", "full", "6 per cent and its base are right. Same-day cash is left out. It says July to September 2063; only July was asked."),
            ("claims", 2): ("right_rule_wider_period", "partly_supported", "full", "9 per cent and its base are right. The exclusion of same-day cash is left out. It says April to June 2064; only April was asked."),
            ("claims", 3): ("right_rule_wider_period", "partly_supported", "full", "Eight business days is right and complete. The period is too wide."),
            ("claims", 4): ("right_rule_wider_period", "partly_supported", "full", "Clause 5 as printed. It does not say that the schedule is missing, so it reads like an answer. The period is too wide."),
            ("not_answered", 1): ("incorrect", "contradicted", "no_citation", "It calls the whole question open."), ("not_answered", 2): ("incorrect", "contradicted", "no_citation", "Both orders say that they cover these companies.")},
    "P04": {("claims", 1): ("incorrect", "contradicted", "does_not_support", "It gives the replacement of 037 as a fact. The record names 037A and does not identify the circular.")},
}
# required point: (raw, final, given by, why)
MUST = {
    "P01": {"scope": (PA, PA, "model", "the companies are named; that the duty is for applications received through a broker is not said"), "deadline": (M, M, "model", "in the claim"), "exception": (M, M, "model", "same summary, in the written decision, within the period"),
            "assumed-start": (NO, M, "program", "the model does not mention it; the program names the assumed date and what rests on it")},
    "P02": {"bank-scope": (NO, M, "program", "in the condition and with the sources"), "trigger": (PA, PA, "model", "'unplanned' is missing"), "filing": (PA, PA, "model", "the recipient is missing"),
            "deadline": (M, M, "model", "in the first claim; a line below calls it open"), "event-times": (M, M, "model", "in the second claim, under a needless condition"), "pending-count": (M, M, "model", "the same")},
    "P03": {"agent-scope": (M, Q, "quotation", "only in the applicability sentences beside the sources"), "early-minimum": (PA, NO, None, "raw: without same-day cash. Final: neither stated nor quoted"), "early-lead-time": (M, Q, "quotation", "clause 4 is quoted"),
            "late-minimum": (PA, NO, None, "raw: without the exclusion. Final: neither stated nor quoted"), "schedule-limit": (PA, PA, "program", "a missing circular is named by number only; that it is the schedule of clause 5 is left to the reader"),
            "late-lead-time-gap": (NO, NO, None, "the final answer calls everything open and does not say that this one part is open because the schedule is missing")},
    "P04": {"uncertain-link": (NO, PA, "program", "064 and the uncertain identity are told; that the record gives 037A as the reference is not"), "replacement-gap": (NO, M, "program", "told, with 'this does not mean that there is none'")},
}
RAW_BROKEN = {"P04": ["settled-replacement", "settled-identity (by implication)"]}
V = {  # raw, final, refusal, summary
    "P01": ("correct_but_incomplete", "correct_but_incomplete", "none", "A right and useful answer with the exception and the assumed start. It does not say that the duty is for applications received through a broker, which the author requires as a primary point."),
    "P02": ("partly_correct", "correct_but_incomplete", "unnecessary: the evidence answers every part", "The three filings are kept apart: deadline and contents belong to the right one. The answer is called partial for two separate reasons: the program doubts that the bank is covered (C110), and it repeats the model's wrong line that the deadline is open (C113)."),
    "P03": ("partly_correct", "no_answer_given", "unnecessary: the evidence supports the declared partial answer", "The model found both bases and the earlier lead time, but wrote quarters where months were asked and left out same-day cash twice. All four claims were withheld for the period. The final answer does not even quote the two clauses with the amounts (C112)."),
    "P04": ("incorrect", "correct_but_incomplete", "appropriate", "The model gives the false replacement as a fact. The check stops it, and the program tells the withdrawal, the open question and the uncertain link."),
}
PROGRAM = {  # what the program added: right, and needless or misleading
    "P01": (["the assumed start of 9 August 2061 and what rests on it"], []),
    "P02": (["whom the circular covers, in its own words"], ["'whether the supplied rule text covers banks as asked is not settled' (C110)", "the condition that the cited text does not use the word 'contain'", "the monthly return quoted for reference, which is another filing"]),
    "P03": (["the text of one related circular is not held"], []),
    "P04": (["the withdrawal on 1 May 2065", "no replacement is shown, and this does not mean that there is none", "the uncertain link to 064"], ["'Which circular replaced MEREVALE-ESCROW-037A: the supplied records do not show one', beside a record that names one for that reference; it was not asked"]),
}
w = lambda x: str(x).replace("_", " ")
fate = lambda c: "shown" if c["shown"] and c["fate"] == "retained" else "shown with a condition" if c["shown"] else "withheld"
forms = {}
for i in P:
    items, a, x = rec(i, "checks")["items"], rec(i, "status"), rec(i, "extracts")
    e, ep = L(A / f"execution-input/{i}.expected.json"), A / f"execution-input/{i}.expected.json"
    assert {(c["field"], c["n"]) for c in items} == set(T[i]) and [m["id"] for m in e["must"]] == list(MUST[i]), i
    claims = [{**{k: c[k] for k in ("field", "n", "text", "cites", "outcome", "decision")}, "fate": fate(c), "why_not_shown": c["why_not_shown"], "check_findings": [f"{f['check']}, {f['outcome']}: {f['why']}" for f in c["findings"]], **dict(zip(("label", "semantic_support", "citation_support", "why"), T[i][(c["field"], c["n"])]))} for c in items]
    must = [{"id": m["id"], "primary": m["id"] in e["primary"], **dict(zip(("raw", "final", "given_by", "why"), MUST[i][m["id"]]))} for m in e["must"]]
    ok = a["status"] in e["accepted_status"]
    forms[i] = {"format": "s8b-r73-assessment-1", "run_id": f"4B-R73-{i}", "case": NAME.get(i, i), "assessor": WHO, "response_sha256": rec(i, "checks")["response_sha256"], "claims": claims,
                "raw_model": V[i][0], "final_answer": V[i][1], "refusal": V[i][2], "summary": V[i][3], "status": a["status"], "status_reasons": a["status_reasons"], "assumed_dates": a["temporal_certainty"]["state"],
                "technical_failure": rec(i, "parsed")["technical_failure"], "extracts": [s["id"] for q in x["extracts"] for s in q["sources"]], "rule_clauses_not_quoted": x["left_out"], "known_source_defects": "none in this case",
                "added_by_the_program": dict(zip(("right", "needless_or_misleading"), PROGRAM[i])),
                "expectation": {"file_sha256": sha(ep), "accepted_status": e["accepted_status"], "status_accepted": ok, "must": must, "must_not_violated_in_the_raw_output": RAW_BROKEN.get(i, []), "must_not_violated_in_the_final_answer": [],
                                "primary": all(m["final"] == M for m in must if m["primary"]), "full": ok and all(m["final"] == M for m in must)}}
    (A / f"assessments/4B-R73-{i}.json").write_text(json.dumps(forms[i], ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
c = [x for i in P for x in forms[i]["claims"] if x["field"] == "claims"]
o = [x for i in P for x in forms[i]["claims"] if x["field"] != "claims"]
m = [x for i in P for x in forms[i]["expectation"]["must"]]
yes = lambda k: [NAME.get(i, i) for i in P if forms[i]["expectation"][k]]
total = {"full": yes("full"), "primary": yes("primary"), "status_accepted": yes("status_accepted"), "of": 4, "required_points": {"of": len(m), "raw": dict(Counter(x["raw"] for x in m)), "final": dict(Counter(x["final"] for x in m)), "met_in_the_final_answer_by": dict(Counter(x["given_by"] for x in m if x["final"] == M))},
         "claims": {k: v for k, v in Counter(f"{x['label']}, {x['fate']}" for x in c).items()}, "parts_the_model_called_open": {k: v for k, v in Counter(f"{x['label']}, {x['fate']}" for x in o).items()}, "technical_failures": 0}
(A / "assessment.json").write_text(json.dumps({"record_id": "s8b-r73-acceptance-assessment-1", "assessed_by": WHO, "total": total, "not_combined_with": "N01 to N08, B01, B09 or any earlier experiment",
    "cases": "three unchanged independent cases and one revised after an application-compatibility failure", "the_original_P03": "not run; a preserved compatibility failure (compatibility-record.json)",
    "close_call": "P01 'scope': read mildly, P01 is met in full, because the claim names the companies as the question does", "known_defects_seen": {"C108": "not seen", "C109": "not triggered by version 2; the refusal of the original stays the finding", "C110": "P02", "C111": "P04", "C112": "P03", "C113": "P02"}}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(total, indent=1))

fence = lambda t, k: f"```{k}\n{t.strip()}\n```"


def case(i):
    f, e = forms[i], forms[i]["expectation"]
    q = L(A / f"execution-input/{i}.case.json")["question"]["text"]
    out = [f"### {f['case']}", "", f"**Question.** {q}", "", f"**Status:** {w(f['status'])}, {'accepted' if e['status_accepted'] else 'not accepted; expected ' + w(e['accepted_status'][0])}. **Primary:** {'met' if e['primary'] else 'not met'}. **Full:** {'met' if e['full'] else 'not met'}. **Raw:** {w(f['raw_model'])}. **Final:** {w(f['final_answer'])}. **Refusal:** {f['refusal']}.", "", f["summary"], "",
           "Raw output:", "", fence(json.dumps(rec(i, "proposed")["fields"], ensure_ascii=False, indent=1), "json"), "", "Final answer:", "", fence(rec(i, "answer")["text"], "text"), "", "| Text of the model | Cites | Judged | Fate | What the check found | Why judged so |", "|---|---|---|---|---|---|"]
    out += [f"| {w(x['field'])} {x['n']} | {', '.join(x['cites']) or '-'} | {w(x['label'])} | {x['fate']} | {'; '.join(x['check_findings']) or x['why_not_shown'] or 'nothing'} | {x['why']} |" for x in f["claims"]]
    out += ["", "| Required point | Primary | Raw | Final | Given by | Why |", "|---|---|---|---|---|---|", *(f"| {x['id']} | {'yes' if x['primary'] else 'no'} | {w(x['raw'])} | {w(x['final'])} | {x['given_by'] or '-'} | {x['why']} |" for x in e["must"]), "",
            f"Forbidden statements: raw {', '.join(e['must_not_violated_in_the_raw_output']) or 'none'}; final none. Added by the program: {'; '.join(f['added_by_the_program']['right'])}." + (f" Needless or misleading: {'; '.join(f['added_by_the_program']['needless_or_misleading'])}." if f["added_by_the_program"]["needless_or_misleading"] else ""), ""]
    return "\n".join(out)


pf = L(A / "performance.json")
rows = "\n".join(f"| {i} | {p['prompt_tokens']} / {p['output_tokens']} | {p['load_s']} | {p['first_token_s']} | {p['prompt_tokens_per_s']} / {p['output_tokens_per_s']} | {p['inference_s']} | {p['complete_s']} |" for i, p in pf["runs"].items())
s = pf["four_runs"]
rng = lambda k: f"{s[k]['median']} ({s[k]['lowest']} to {s[k]['highest']})"
perf = "\n".join(["| Run | Tokens in / out | Load s | First token s | Tokens/s in / out | Inference s | Complete s |", "|---|---|---:|---:|---|---:|---:|", rows, f"| Median (range) | {rng('prompt_tokens')} / {rng('output_tokens')} | {rng('load_s')} | {rng('first_token_s')} | {rng('prompt_tokens_per_s')} / {rng('output_tokens_per_s')} | {rng('inference_s')} | {rng('complete_s')} |"])
safe = "\n".join(["| Run | Free before, RAM / commit MiB | Lowest, RAM / commit MiB | GPU memory with the model, MiB | Hottest zone / GPU °C | Processor clock while writing, % of nominal | Readings above 2,000 pages/s (10 stop) | Not returned, RAM / commit MiB |", "|---|---|---|---:|---|---:|---|---|",
                  *(f"| {i} | {p['free_before_mib']['ram']} / {p['free_before_mib']['commit']} | {p['lowest_free_mib']['ram']} / {p['lowest_free_mib']['commit']} | {p['gpu_memory_mib']['after_load']:.0f} | {p['hottest_zone_c']} / {p['hottest_gpu_c']} | {p['cpu_clock_pct_of_nominal_generating']} | {p['paging_rule_in_force']['over_threshold']} of {p['paging_rule_in_force']['samples']} | {p['not_returned_mib']['available_mib']} / {p['not_returned_mib']['commit_available_mib']} |" for i, p in pf["runs"].items())])
au = L(A / "authorisation.json")
dec = "\n".join(["| Run | Case | Tokens / context | Case file | Expected answer | Evidence | Request bytes |", "|---|---|---|---|---|---|---|", *(f"| {r['run_id']} | {r['case_version']} | {r['prompt_tokens']} / {r['num_ctx']} | `{r['case_file_sha256'][:12]}` | `{r['expectation_sha256'][:12]}` | `{r['evidence_sha256'][:12]}` | `{r['request_bytes_sha256'][:12]}` |" for r in au["runs"])])
otab = "\n".join(["| Case | Status | Accepted | Primary | Full | Raw output | Final answer |", "|---|---|---|---|---|---|---|", *(f"| {f['case']} | {w(f['status'])} | {'yes' if f['expectation']['status_accepted'] else 'no'} | {'yes' if f['expectation']['primary'] else 'no'} | {'yes' if f['expectation']['full'] else 'no'} | {w(f['raw_model'])} | {w(f['final_answer'])} |" for f in forms.values())])
t = (A / "packet-text.md")
if t.exists():
    t = t.read_text(encoding="utf-8")
    for k, v in {"OUTCOMES": otab, "CASES": "\n".join(case(i) for i in P), "PERF": perf, "SAFETY": safe, "DECLARATION": dec, "AUTH": sha(A / "authorisation.json"), "PIN": "85dd10fe5fbbd2d4017d9012127a58082242a363bc6d4772f4d12acc1a156840"}.items():
        t = t.replace(f"<<{k}>>", v)
    assert "<<" not in t, "a part is missing"
    (A / "review-packet.md").write_text(t, encoding="utf-8", newline="\n")
    print(len(t.splitlines()), "lines")
print(otab)
