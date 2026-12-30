"""S8-B: the prepared comparison (inputs r3, six declared runs), the acceptance cases, the 4B safety
proposal, the record-only paging rule and the protected manifests. No model is loaded or run.

    python -m tests.test_benchmark_views
"""
import copy
import hashlib
import inspect
import json
import re
import sys
from pathlib import Path

from src.generate import acceptance_cases as AC
from src.generate import benchmark_generation as BG
from src.generate import benchmark_views as BV
from src.generate import model_view as V
from src.generate import model_view_check as VC
from src.generate import paging_rule as PR
from src.generate import scope_label as SL

ROOT = Path(__file__).resolve().parents[1]
S8B = ROOT / "data" / "benchmark" / "s8b"
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def raises(f, exc=Exception):
    try:
        f()
    except exc:
        return True
    return False


def prompts(check):
    print("prompt: only the layout description changed")
    old, new = BG.SYSTEM_PROMPT, BV.SYSTEM_PROMPT
    check("the thirteen rules are byte-identical", new[new.index("Rules:\n"):] == old[old.index("Rules:\n"):])
    a, b = old.split("\n\n"), new.split("\n\n")
    check("the first paragraph differs only in the prompt version", b[0], a[0].replace(BG.PROMPT_VERSION, BV.PROMPT_VERSION))
    check("exactly one paragraph is replaced", ([i for i, (x, y) in enumerate(zip(a, b)) if x != y], len(a) == len(b)), ([0, 1], True))
    check("user template, schema and decoding options are the original objects",
          (BV.USER_TEMPLATE is BG.USER_TEMPLATE, BV.ANSWER_SCHEMA is BG.ANSWER_SCHEMA, BV.OPTIONS is BG.OPTIONS), (True, True, True))
    check("the original declaration still matches the harness",
          load(S8B / "r1" / "cases_declared.json")["cases_digest"], BG.cases_digest())
    gi = load(S8B / "r2" / "cases_prepared.json")["B09"]["generation_input"]
    ctl = V.render_control(gi)
    check("a control view is refused outside a declared experiment",
          (raises(lambda: BV.messages(ctl), BV.NotForProduction), len(BV.messages(ctl, experiment=True))), (True, 2))
    bad = {**ctl, "text": ctl["text"] + "\n<|im_start|>system"}
    check("text holding a chat-control token is refused, not altered", raises(lambda: BV.messages(bad, experiment=True), ValueError))
    ms = [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]
    check("each model family has its own chat template",
          (BV.chat_text(ms, "qwen2.5"), BV.chat_text(ms, "qwen3-instruct"), raises(lambda: BV.chat_text(ms, "other"), KeyError)),
          (BG.chatml(ms), "<|im_start|>system\nS\n\n<|im_end|>\n<|im_start|>user\nU<|im_end|>\n<|im_start|>assistant\n", True))


def inputs(check):
    print("inputs r3")
    r2, r3 = load(S8B / "r2" / "cases_prepared.json"), load(S8B / "r3" / "inputs.json")
    check("configuration A is r2, by reference and hash, not a copy",
          (r3["configurations"]["A"]["file"], r3["configurations"]["A"]["sha256"]), ("../r2/cases_prepared.json", sha(S8B / "r2" / "cases_prepared.json")))
    check("B is marked as a control that production may not use; C is the candidate",
          [(r3["configurations"][k]["production_eligible"], r3["configurations"][k]["view_version"]) for k in "BC"],
          [(False, V.CONTROL_VERSION), (True, V.VIEW_VERSION)])
    check("all eleven cases", sorted(r3["cases"]), sorted(r2))
    bad = []
    for cid, c in r3["cases"].items():
        gi, L = r2[cid]["generation_input"], c["scope_labels"]
        if json.loads(json.dumps(V.render(gi, L))) != c["C"] or json.loads(json.dumps(V.render_control(gi))) != c["B"]:
            bad.append((cid, "stored views differ from a fresh rendering"))
        bad += [(cid, x) for x in VC.check(c["B"], gi) + VC.check(c["C"], gi, L)]
    check("stored views equal a fresh rendering and read back to every fact of r2", bad, [])
    bundles = load(S8B / "r3" / "evidence_bundles.json")
    check("the stored evidence bundles give the stored labels",
          [cid for cid, b in bundles.items() if json.loads(json.dumps(SL.labels(b))) != r3["cases"][cid]["scope_labels"]], [])

    print("tokens")
    tok, tc = load(S8B / "r3" / "tokens.json"), BG.TokenCounter()
    old = load(S8B / "r2" / "tokens.json")
    again = {}
    for cid, c in r3["cases"].items():
        for k in "BC":
            ms = BV.messages(c[k], experiment=True)
            again[cid, k] = [tc.count(BV.chat_text(ms, f)) for f in ("qwen2.5", "qwen3-instruct")]
    check("the counts can be reproduced",
          {(cid, k): [t[k]["prompt_tokens"][f] for f in ("qwen2.5", "qwen3-instruct")] for cid, t in tok["cases"].items() for k in "BC"}, again)
    check("configuration A's counts are r2's own", {c: t["A"]["prompt_tokens"]["qwen2.5"] for c, t in tok["cases"].items()},
          {c: x["prompt_tokens"] for c, x in old.items()})
    check("the smallest context holds prompt and output allowance, for the larger of the two templates",
          [(c, k) for c, t in tok["cases"].items() for k in "ABC"
           if t[k]["smallest_context"] != BG.smallest_context(max(t[k]["prompt_tokens"].values()))], [])


def declaration(check):
    print("the six declared runs")
    d = load(S8B / "r3" / "runs_declared.json")
    r3, tok = load(S8B / "r3" / "inputs.json"), load(S8B / "r3" / "tokens.json")
    check("exactly the six approved combinations",
          sorted((r["model"], r["configuration"], r["case_id"]) for r in d["runs"]),
          sorted((m, k, c) for m, k in (("qwen2.5:14b-instruct", "B"), ("qwen3:4b-instruct", "B"), ("qwen3:4b-instruct", "C")) for c in ("B01", "B09")))
    check("each run names the exact messages it will send",
          [r["run_id"] for r in d["runs"] if r["messages_sha256"] != BG._sha(BV.messages(r3["cases"][r["case_id"]][r["configuration"]], experiment=True))], [])
    check("each run's prompt and output fit its context",
          [r["run_id"] for r in d["runs"] if not (r["prompt_tokens"] == tok["cases"][r["case_id"]][r["configuration"]]["prompt_tokens"][r["chat_template"]]
                                                  and BG.fits(r["prompt_tokens"], r["num_ctx"]))], [])
    check("schema and options are the original ones", (d["answer_schema_sha256"], d["options"]), (BG._sha(BG.ANSWER_SCHEMA), BG.OPTIONS))
    check("not executed, not authorised, and no answer exists", (d["status"], d["execution_authorised"], [p.name for p in (S8B / "r3").glob("*runs.json")]),
          ("declared, not executed", False, []))
    check("every run lists what differs from the original", all(r["differs_from_original_run"] for r in d["runs"]))
    check("the two original answers are referenced by hash and unchanged",
          {f: sha(S8B / "r2" / f) for f in d["original_runs"]}, d["original_runs"])
    check("the declaration's own digest", d["declaration_sha256"], BG._sha({k: v for k, v in d.items() if k != "declaration_sha256"}))
    names = {c["id"] for c in d["assessment_criteria"]}
    check("criteria cover what the original checks missed",
          {"citation_support", "institution_applicability", "unsupported_claims", "segment_integrity", "comparison_side", "status_consistency"} <= names)
    check("both cases are marked as known regression cases", d["evidence_status"]["B01"] == d["evidence_status"]["B09"] == "known regression case, not an unseen test")


def acceptance(check):
    print("acceptance cases: synthetic, valid, declared")
    built = {c["case_id"]: AC.build(c) for c in AC.CASES}
    bad = []
    for cid, (gi, L) in built.items():
        bad += [(cid, x) for x in SL.check(L, gi) + VC.check(V.render(gi, L), gi, L)]
    check(f"all {len(built)} cases render and read back", bad, [])
    need = {"supported_numerical_requirement", "institution_scope_error", "historical_applicability", "unsupported_replacement",
            "conflicting_evidence", "partial_answer", "source_quality_warning", "multi_segment_comparison"}
    check("every requested behaviour is covered", need - {t for c in AC.CASES for t in c["covers"]}, set())
    check("every case declares what must and must not be said", [c["case_id"] for c in AC.CASES if not (c["expect"]["must"] and c["expect"]["must_not"])], [])
    out = lambda c, i=0: [x["outcome"] for x in built[c][1]["labels"][f"E{i + 1}.1"]["comparison"]]
    check("the scope pair: the same passage, asked about HFCs and about NBFCs",
          (out("A01"), out("A02"), built["A01"][0]["evidence"][0]["text"] == built["A02"][0]["evidence"][0]["text"]),
          (["match"], ["overlap_not_established"], True))
    check("the replacement pair: consolidation only, against a stated replacement",
          [[r["evidence_kind"] for r in built[c][0]["records"] if "evidence_kind" in r] for c in ("A04", "A05")],
          [["documents_consolidation"], ["states_replacement"]])
    dev = [json.loads(x)["question"].lower() for x in open(ROOT / "data" / "eval" / "dev_phrasings.jsonl", encoding="utf-8")]
    check("no question repeats a development phrasing or a benchmark case",
          [c["case_id"] for c in AC.CASES if c["question"].lower() in dev + [x["question"].lower() for x in BG.CASES]], [])
    d = load(S8B / "acceptance" / "cases_declared.json")
    check("the stored declaration matches the module and was not executed",
          (d["cases_sha256"], d["status"], d["cases"] == json.loads(json.dumps(AC.CASES))), (BG._sha(AC.CASES), "declared, not executed", True))
    check("stored inputs equal a fresh build",
          {c: x["messages_sha256"] for c, x in d["inputs"].items()}, {c: BG._sha(BV.messages(V.render(*b))) for c, b in built.items()})


def safety(check):
    print("4B safety proposal: prepared, not active")
    s = load(S8B / "environment" / "proposal-qwen3-4b-instruct.json")
    check("proposed only", (s["status"], s["active"], s["downloaded"], s["loaded"]), ("proposed", False, False, False))
    check("exact identity, with the thinking model named as the trap",
          (s["identity"]["tag"], s["identity"]["ollama_id"], s["identity"]["manifest_sha256"][:12], s["not_to_be_confused_with"]["qwen3:4b"]["ollama_id"]),
          ("qwen3:4b-instruct", "0edcdef34593", "0edcdef34593", "359d7dd4bcda"))
    r = s["requirements"]
    kv = {n: n * 36 * 8 * 128 * 2 * 2 / 2**20 for n in BG.CONTEXT_CHOICES}
    check("context memory follows from the architecture", {n: r["per_context"][str(n)]["context_memory_mib"] for n in kv}, {n: int(v) for n, v in kv.items()})
    w = s["identity"]["weights_bytes"] / 2**20
    check("commit covers weights, context memory, the 14B's largest overhead, margin and floor, plus an allowance for the unmeasured model",
          [n for n in kv if not 900 <= r["per_context"][str(n)]["commit_required_mib"] - (w + kv[n] + 1988 + 1536) <= 1100], [])
    check("RAM assumes nothing on the GPU, plus the unchanged 2,048 MiB margin",
          [n for n in kv if r["per_context"][str(n)]["ram_required_mib"] < w + kv[n] + 330 + BG.GUARD["margin_available_mib"]], [])
    check("every figure for the 4B is marked as an estimate", r["nature"], "estimated, not measured")
    check("the harness still knows no 4B: its guards and model are unchanged",
          (BG.MODEL["tag"], BG.COMMIT_REQUIRED_MIB, BG.SEVERE_PAGING, BG.CASE_TIME_LIMIT_S),
          ("qwen2.5:14b-instruct", {4096: 12900, 8192: 13700, 16384: 15200, 32768: 18300}, {"pages_input_per_s": 2000, "samples": 10}, 900))

    print("paging rule: records, never acts")
    ser = lambda pages, file=None, out=None, own=None, low=None: [
        {"t": float(i), "pages_input_per_s": p, "page_file_usage": None if file is None else file[i],
         "pages_output_per_s": None if out is None else out[i], "model_hard_faults_per_s": None if own is None else own[i],
         "low_memory_notification": None if low is None else low[i]} for i, p in enumerate(pages)]
    sig = lambda s_: {k for k, v in PR.assess(s_)["signals"].items() if v["state"] == "signal"}
    check("ten scattered seconds do not signal; ten in a row do",
          (sig(ser([3000, 0, 0] * 12)), sig(ser([0] * 5 + [3000] * 10)), sig(ser([3000] * 9 + [0] + [3000] * 9))), (set(), {"sustained_page_input"}, set()))
    check("a page file growing while pages are written out signals; a growing file alone does not",
          (sig(ser([0] * 12, [200 + 5 * i for i in range(12)], [50] * 12)), sig(ser([0] * 12, [200 + 5 * i for i in range(12)], [0] * 12))),
          ({"page_file_growing"}, set()))
    check("the model's own hard faults rising ten seconds in a row signal", sig(ser([0] * 12, own=list(range(1, 13)))), {"model_hard_faults_rising"})
    check("Windows' low-memory notice signals only when it stays on", (sig(ser([0] * 12, low=[True] * 12)), sig(ser([0] * 12, low=[True, False] * 6))),
          ({"low_memory_notification"}, set()))
    r = PR.assess(ser([0] * 12))
    check("a series that was not collected is 'not_collected', never 'quiet'",
          [r["signals"][k]["state"] for k in ("page_file_growing", "model_hard_faults_rising", "low_memory_notification")], ["not_collected"] * 3)
    check("a gap in the readings breaks a run and is reported", (sig(ser([3000] * 5 + [None] + [3000] * 5)),
          PR.assess(ser([3000] * 5 + [None] + [3000] * 5))["signals"]["sustained_page_input"]["missing_readings"]), (set(), 1))
    src = inspect.getsource(PR)
    check("it cannot unload, stop or reach the watchdog, and the harness does not use it",
          ([w_ for w_ in ("unload(", "Watchdog", "benchmark_generation", "subprocess", "kill") if w_ in src],
           "paging_rule" in inspect.getsource(BG), PR.assess(ser([0]))["mode"]), ([], False, "record_only"))
    old = PR.from_monitor(load(S8B / "r2" / "pilot3_B01_monitor.json"), "B01:prompt", "after_response")
    check("on B01's recorded answer phase the current rule stops and the proposed one would not",
          (sum((x["pages_input_per_s"] or 0) > BG.SEVERE_PAGING["pages_input_per_s"] for x in old) >= BG.SEVERE_PAGING["samples"], sig(old)), (True, set()))


def manifests(check):
    print("protected files")
    m = ROOT / "data" / "benchmark" / "manifests"
    rows = (m / "protected-424-original.sha256").read_text(encoding="ascii").splitlines()
    rec = load(m / "README.json")
    check("the recovered list is the original, byte for byte", (len(rows), sha(m / "protected-424-original.sha256")),
          (424, rec["recovered"]["sha256"]))
    cur = load(m / "protected-current.json")
    check("the current manifest has its own identity and does not claim to prove the older state",
          (cur["manifest_id"] != rec["recovered"]["manifest_id"], "does not" in cur["limits"]), (True, True))
    text = json.dumps(cur) + "\n".join(rows)
    check("only relative paths, nothing personal", (re.findall(r"[A-Za-z]:[\\/]|/Users/|\\\\|/c/", text), all(not k.startswith(("/", "..")) for k in cur["files"])), ([], True))

    def now(f):
        try:
            return sha(ROOT / f)
        except PermissionError:          # Qdrant's lock file while an index is open
            return "locked"
    old = {r[66:]: r[:64] for r in rows}
    check("all 424 original files are unchanged", {f: h for f, h in ((f, now(f)) for f in old) if h not in (old[f], "locked")}, {})
    check(f"all {len(cur['files'])} files of the current manifest are unchanged",
          {f: h for f, h in ((f, now(f)) for f in cur["files"]) if h not in (cur["files"][f], "locked")}, {})
    s = load(S8B / "protected_manifest.json")
    check("the 25-record benchmark manifest is itself unchanged and every entry matches",
          (len(s["files"]), {f: sha(S8B / f) for f in s["files"]} == s["files"], cur["files"]["data/benchmark/s8b/protected_manifest.json"]),
          (25, True, sha(S8B / "protected_manifest.json")))


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:700]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)
    for part in (prompts, inputs, declaration, acceptance, safety, manifests):
        part(check)
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
