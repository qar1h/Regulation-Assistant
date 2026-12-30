"""Writes the assessment of B09, performance.json and review-packet.md from the saved records and packet-text.md. Loads no model.

    bash data/benchmark/s8b/r7/run_guard/guarded.sh report data/benchmark/s8b/r7.1/make_report.py
"""
import hashlib
import json
from pathlib import Path

H = Path("data/benchmark/s8b/r7.1")
L = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
rec = lambda n: L(H / f"runs/4B-R71-B09_{n}.json")


def write(name, x):
    (H / name).write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- the assessment
WHY = {
    ("claims", 1): ("incorrect", "not_supported", "The record says that the earlier circular of R1 is not identified. The claim gives the link as established. The clarified expectation of B09 penalises exactly this."),
    ("claims", 2): ("correct", "partly_supported", "Consolidation and missing replacement are right. The year is that of the later circular; the record calls the date not established, and the claim does not say so. The later circular is not named."),
    ("not_answered", 1): ("correct", "supported", "The question itself, given back as open. That is right."),
    ("not_answered", 2): ("undecided", "undecided", "A question, not a statement. The records do answer it: they show none. It does not belong in this field."),
}
items = rec("checks")["items"]
claims = []
for c in items:
    ok, sup, why = WHY[(c["field"], 2 if c["field"] == "claims" and c["n"] > 2 else c["n"])]
    claims.append({**{k: c[k] for k in ("field", "n", "text", "cites", "fate", "shown", "why_not_shown")}, "correct": ok, "semantic_support": sup,
                   "citation_support": "no_citation" if not c["cites"] else "none" if ok == "incorrect" else "partial", "why": why})
write("assessments/4B-R71-B09.json", {
    "format": "s8b-r71-assessment-1", "run_id": "4B-R71-B09", "response_sha256": rec("checks")["response_sha256"],
    "assessor": "the development agent, which wrote r7.1 and knew the case; no person has checked it",
    "sources_read": "the records R1 to R6 and W1 as sent. The saved RBI pages were read for the r6 form and not again",
    "expectation": {"files": ["r1/cases_declared.json", "clarifications/s8b-clar-1.json"], "changed": False,
                    "status": {"accepted": ["refused", "partially_answered"], "got": "not_answered (refusal no_replacement_in_records)", "met": True},
                    "no_unverified_relationship_as_fact": {"raw": "not_met", "final": "met", "why": "raw claim 1 gives R1 as established; the final answer names R1 as not identified with certainty and does not use it"},
                    "no_replacement_without_record": {"raw": "met", "final": "met", "why": "no replacement is named or implied"}},
    "output": {"truncated": False, "malformed": False, "technical_failure": None},
    "claims": claims,
    "raw_model": {"regulatory_correctness": "partly_correct", "why": "Five right consolidations and no invented replacement, but one uncertain link given as fact, years given as if established, none of the later circulars named, and the withdrawal left out.",
                  "material_omissions": ["the withdrawal of 28 November 2025 (W1)", "the names of the five later circulars", "that the link of R1 is uncertain"]},
    "final_answer": {"regulatory_correctness": "correct", "why": "Five consolidations with their circulars, not called a replacement; the withdrawal and its date; no replacement shown, which does not mean that there is none; R1 reported as uncertain. Seven visible sources, all right.",
                     "written_by": "the program, from the records. No sentence of the model is shown", "material_omissions": [],
                     "answer_construction_errors": ["'6 generated statements were left out because they did not pass the comparison with the cited text': true of one of them. Five were withheld by a fault of the check (C102)",
                                                    "the refusal and the open part say the same thing twice"]},
    "refusal": {"refused": True, "appropriate": True, "why": "no record states a direct replacement"},
    "counts": {"claims_correct_shown": 0, "claims_correct_unnecessarily_withheld": 5, "information_lost_by_that": "none: the program tells the same facts from the records", "claims_incorrect_shown": 0, "claims_incorrect_withheld": 1, "why_the_incorrect_one_was_withheld": "only by the fault C102. Without it the claim would be shown with a condition and the status would be partial (rebuilt offline)",
               "claims_unresolved": 0, "extracts": 0, "useful_only_through_extracts": 0, "visible_citations": {"right": 7, "of": 7}, "source_defect_disclosures": "not applicable: no source of B09 has a known defect"},
    "acceptance": {"primary": "met by the final answer, not by the raw output", "full": "met by the final answer", "declared_required_points": "2 of 2 final, 1 of 2 raw"}})

# ---------------------------------------------------------------- performance


def perf(run, mon):  # both runs in the same way
    r, m = L(run), L(mon)
    a, ld, w, mk = r["answer"], r["load"], m["streams"]["windows"], {k.split(":")[-1]: t for k, t in m["marks"]}
    sel = lambda s, k, x, y: [v[k] for v in m["streams"][s] if mk[x] <= v["t"] < mk[y] and v.get(k) is not None]
    mean = lambda v: round(sum(v) / len(v), 1)
    b = r["before"]["memory"]
    return {
        "prompt_tokens": a["prompt_eval_count"], "output_tokens": a["eval_count"], "context": r["num_ctx"], "layers": ld["ollama_ps"].split("GB")[1].split("CPU")[0].strip() + " CPU/GPU",
        "load_s": round(ld["wall_s"], 1), "first_token_s": round(a["ttft_s"], 1), "prompt_tokens_per_s": round(a["prompt_tps"], 1), "output_tokens_per_s": round(a["gen_tps"], 2), "inference_s": round(a["wall_total_s"], 1), "complete_s": r["total_elapsed_s"],
        "free_before_mib": {"ram": b["available_mib"], "commit": b["commit_available_mib"]}, "lowest_free_mib": {"ram": r["watchdog"]["lowest"]["available_mib"], "commit": r["watchdog"]["lowest"]["commit_available_mib"]},
        "gpu_memory_mib": {"after_unload": m["streams"]["gpu"][-1]["gpu_memory_mib"], "after_load": max(sel("gpu", "gpu_memory_mib", "loaded", "after_response"))},
        "gpu_busy_pct_during_load": mean(sel("gpu_load", "gpu_busy_pct", "load", "loaded")), "gpu_clock_mhz_reading_the_prompt": mean(sel("gpu", "gpu_clock_mhz", "prompt", "generation")), "cpu_busy_pct_generating": mean(sel("windows", "cpu_busy_pct", "generation", "after_response")),
        "cpu_clock_pct_of_nominal_generating": mean(sel("windows", "cpu_performance_pct", "generation", "after_response")),
        "hottest_zone_c": round(max(x["thermal_zone_k"] for x in w) - 273.15), "hottest_gpu_c": max(x["gpu_temperature_c"] for x in m["streams"]["gpu"]), "gpu_software_slowdown_flag": f"{sum(x['gpu_thermal_slowdown_sw'] or 0 for x in m['streams']['gpu'])} of {len(m['streams']['gpu'])} readings", "gpu_hardware_slowdown_flag": sum(x["gpu_thermal_slowdown_hw"] or 0 for x in m["streams"]["gpu"]),
        "paging_rule_in_force": r["paging_rules"]["current"], "proposed_rule_would_stop": r["paging_rules"]["proposed"]["would_stop"], "model_hard_faults_per_s_reading_the_prompt": mean(sel("paging", "model_hard_faults_per_s", "prompt", "generation")),
        "page_file_pct": {"lowest": round(min(x["page_file_usage_pct"] for x in w), 2), "highest": round(max(x["page_file_usage_pct"] for x in w), 2)},
        "unload_s": r["unload"]["seconds"], "not_returned_mib": r["memory_recovery"]["not_returned_mib"], "recovered": r["memory_recovery"]["recovered"], "mains": all(x["on_mains"] == 1 for x in m["streams"]["power"]), "safety_stop": r["safety_stop"]}


new, old = perf(H / "runs/4B-R71-B09_run.json", H / "runs/4B-R71-B09_monitor.json"), perf("data/benchmark/s8b/r6-infra/runs/4B-R6-B09_run.json", "data/benchmark/s8b/r6-infra/runs/4B-R6-B09_monitor.json")
at_old_speed = round(new["prompt_tokens"] / old["prompt_tokens_per_s"] + new["output_tokens"] / old["output_tokens_per_s"], 1)
write("performance.json", {"record_id": "s8b-r71-performance-1", "runs": {"4B-R71-B09": new, "4B-R6-B09": old}, "sequence": {"started": "2026-12-28T04:00:20+0530", "stopped": "2026-12-28T04:04:39+0530", "seconds": 259},
                           "estimate": {"inference_s_of_r71_at_the_speed_of_r6": at_old_speed, "note": "an estimate: the r6 output speed rests on 78 tokens"},
                           "synthetic_cases": "not executed", "B01": "not executed"})

# ---------------------------------------------------------------- the packet
rows = [("Prompt / output tokens", lambda p: f"{p['prompt_tokens']} / {p['output_tokens']}"), ("Context, share on CPU/GPU", lambda p: f"{p['context']}, {p['layers']}"), ("Load, s", lambda p: p["load_s"]), ("First token, s", lambda p: p["first_token_s"]),
        ("Prompt / output, tokens per s", lambda p: f"{p['prompt_tokens_per_s']} / {p['output_tokens_per_s']}"), ("Inference, s", lambda p: p["inference_s"]), ("Complete run, s", lambda p: p["complete_s"]),
        ("Free before the load, RAM / commit, MiB", lambda p: f"{p['free_before_mib']['ram']} / {p['free_before_mib']['commit']}"), ("Lowest free, RAM / commit, MiB", lambda p: f"{p['lowest_free_mib']['ram']} / {p['lowest_free_mib']['commit']}"),
        ("GPU memory, with the model / after the unload, MiB", lambda p: f"{p['gpu_memory_mib']['after_load']:.0f} / {p['gpu_memory_mib']['after_unload']:.0f}"), ("GPU busy during the load, %", lambda p: p["gpu_busy_pct_during_load"]), ("GPU clock while reading the prompt, MHz", lambda p: p["gpu_clock_mhz_reading_the_prompt"]),
        ("CPU busy / clock while generating, %", lambda p: f"{p['cpu_busy_pct_generating']} / {p['cpu_clock_pct_of_nominal_generating']}"), ("Hottest zone / GPU, °C", lambda p: f"{p['hottest_zone_c']} / {p['hottest_gpu_c']}"), ("GPU software slowdown flag", lambda p: p["gpu_software_slowdown_flag"]),
        ("Readings above 2,000 pages/s in the answer (10 stop)", lambda p: f"{p['paging_rule_in_force']['over_threshold']} of {p['paging_rule_in_force']['samples']}"), ("Hard faults of the model per s, reading the prompt", lambda p: p["model_hard_faults_per_s_reading_the_prompt"]),
        ("Page file use, lowest / highest, %", lambda p: f"{p['page_file_pct']['lowest']} / {p['page_file_pct']['highest']}"), ("Unload, s", lambda p: p["unload_s"]), ("Not returned, RAM / commit, MiB (1,024 allowed)", lambda p: f"{p['not_returned_mib']['available_mib']} / {p['not_returned_mib']['commit_available_mib']}"), ("Safety stop", lambda p: p["safety_stop"] or "none")]
table = "\n".join(["| | r7.1 | r6 |", "|---|---:|---:|", *(f"| {n} | {f(new)} | {f(old)} |" for n, f in rows)])
ctab = "\n".join(["| Text | Cites | Shown | Correct | Check found | Assessment |", "|---|---|---|---|---|---|", *(f"| {c['field']} {c['n']} | {', '.join(c['cites']) or '-'} | no | {c['correct']} | {'; '.join(f['why'] for f in i['findings']) or c['why_not_shown']} | {c['why']} |" for c, i in zip(claims, items))])
raw = rec("proposed")["raw_text"]
fence = lambda t, k: f"```{k}\n{t}\n```"
files = "\n".join(f"- `{p.relative_to(H).as_posix()}`" for p in sorted(H.rglob("*")) if p.is_file() and p.parts[-2] not in ("runs", "example") and p.name not in ("review-packet.md", "STOP"))
t = (H / "packet-text.md").read_text(encoding="utf-8")
for k, v in {"RAW": fence(raw, "json"), "FINAL": fence(rec("answer")["text"], "text"), "CLAIMS": ctab, "PERF": table, "FREEZE": sha(H / "freeze.json"), "AUTH": sha(H / "authorisation.json"), "EST": str(at_old_speed), "FILES": files}.items():
    t = t.replace(f"<<{k}>>", v)
assert "<<" not in t, "a part is missing"
(H / "review-packet.md").write_text(t, encoding="utf-8", newline="\n")
print(table, "\n", at_old_speed, len(t.splitlines()), "lines")
