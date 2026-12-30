"""S7 integrated benchmark: S5 retrieval plus S7 reranking, timed and measured for memory.

Not part of the pipeline; writes `data/notes/phase5_s7_pipeline_benchmark.json`. Each strategy
runs in its own process, so its memory is its own:

    python -m src.retrieve.benchmark_pipeline run --strategy resident   --part <a.json>
    python -m src.retrieve.benchmark_pipeline run --strategy sequential --part <b.json>
    python -m src.retrieve.benchmark_pipeline agree --part <c.json>
    python -m src.retrieve.benchmark_pipeline report <a.json> <b.json> <c.json>

`run` answers the four representative development questions below (and, for `resident`, the
first one again), recording per stage: seconds, the process's working set and private bytes
(current and peak) and the system's available RAM. `agree` rescores, with the production
scorer, the 60 sample pairs whose logits the S6-brief harness recorded
(`phase5_s6_rerank_benchmark.json`), using the exact SearchEntry text of each recorded hash.
No gold question, answer or evidence is read: the questions are the S5 benchmark cases and a
development phrasing (question text, reference date and UI date only).
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import pathlib
import sys
import time
from datetime import date

from src.retrieve.eligibility import ROOT

OUT = ROOT / "data" / "notes" / "phase5_s7_pipeline_benchmark.json"
S6_BENCH = ROOT / "data" / "notes" / "phase5_s6_rerank_benchmark.json"
REF = date(2026, 12, 23)
CASES = [
    ("single_date", "S5-single_date", "What was the prudential norm for NBFC investments on 15 March 2011?"),
    ("named_document", "DEV-42", None),
    ("full_year", "S5-year", "What were the NBFC rules on bank finance in 2022?"),
    ("comparison", "S5-comparison", "How did the cooling-off period rules differ between 2023 and 2025?"),
]
# F22 figures for the same questions: measured (single date, named document) or estimated.
EARLIER = {"single_date": {"measured_bs1_seconds": [26.7, 27.4], "pairs": 30},
           "named_document": {"measured_bs1_seconds": [67.2, 63.4], "pairs": 31},
           "full_year": {"estimated_seconds": [41, 58], "distinct_pairs": 46, "occurrences": 240},
           "comparison": {"estimated_seconds": [72, 101], "distinct_pairs": 78, "occurrences": 390}}


class _PMC(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


class _MS(ctypes.Structure):
    _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def memory():
    """This process (MiB): working set and private bytes, current and peak; the system's
    available physical RAM (MiB)."""
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(pmc)
    k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    k32.GetCurrentProcess.restype = wt.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
    psapi.GetProcessMemoryInfo.restype = wt.BOOL
    if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        raise OSError("GetProcessMemoryInfo failed")
    ms = _MS()
    ms.dwLength = ctypes.sizeof(ms)
    if not k32.GlobalMemoryStatusEx(ctypes.byref(ms)):
        raise OSError("GlobalMemoryStatusEx failed")
    m = 2 ** 20
    return {"working_set": pmc.WorkingSetSize / m, "private": pmc.PagefileUsage / m,
            "peak_working_set": pmc.PeakWorkingSetSize / m, "peak_private": pmc.PeakPagefileUsage / m,
            "system_available": ms.ullAvailPhys / m, "system_total": ms.ullTotalPhys / m}


def _questions():
    dev = {}
    with open(ROOT / "data" / "eval" / "dev_phrasings.jsonl", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            # Only what a user would type: the question and its dates. Not the parser expectations.
            dev[row["id"]] = {"question": row["question"], "reference_date": row.get("reference_date"),
                              "ui_date": row.get("ui_date")}
    out = []
    for name, qid, text in CASES:
        if text is None:
            d = dev[qid]
            text = d["question"]
            ref = date.fromisoformat(d["reference_date"]) if d.get("reference_date") else REF
            ui = date.fromisoformat(d["ui_date"]) if d.get("ui_date") else None
        else:
            ref, ui = REF, None
        out.append((name, qid, text, ref, ui))
    return out


def ranking_digest(result):
    rows = [(k, [(r["text_hash"], r["score"]["logit"], r["rerank_position"]) for r in s["ranking"]])
            for k, s in sorted(result["searches"].items())]
    segs = [(s["endpoint_role"], s["segment_index"],
             [x["text_hash"] for k in ("ordinary_evidence", "extended_evidence", "mandatory_evidence",
                                       "document_text_evidence", "context_evidence") for x in s[k]])
            for s in result["segments"]]
    return hashlib.sha256(json.dumps([rows, segs]).encode()).hexdigest()


def run(strategy, part):
    t_start = time.perf_counter()
    marks = [{"stage": "start", "t": 0.0, **memory()}]

    def mark(stage, **kw):
        marks.append({"stage": stage, "t": time.perf_counter() - t_start, **memory(), **kw})

    from src.retrieve import query_parser as qp
    from src.retrieve import rerank_check
    from src.retrieve.session import PipelineSession
    mark("imports")
    sess = PipelineSession(strategy)
    sess.load_retriever()
    mark("retriever_loaded_no_model")
    qs = _questions()
    if strategy == "resident":
        qs = qs + [(qs[0][0] + "_repeat", qs[0][1], qs[0][2], qs[0][3], qs[0][4])]
    rows = []
    for name, qid, text, ref, ui in qs:
        t0 = time.perf_counter()
        parsed = qp.parse(text, reference_date=ref, ui_date=ui)
        t_parse = time.perf_counter() - t0
        n_events = len(sess.events)
        s5, rr = sess.run(parsed, hook=lambda st: mark(f"{name}:{st}"))
        total = time.perf_counter() - t0
        res = rr.result
        problems = rerank_check.check(res, s5, sess.retriever.data)
        ev = sess.events[n_events:]
        segs = res["segments"]
        rows.append({
            "case": name, "qid": qid, "question": text, "state": res["state"],
            "intent": (s5.get("plan") or {}).get("intent"),
            "segments": len(segs), "segments_scored": res["score_reuse"]["segments_scored"],
            "distinct_searches": len(res["searches"]),
            "candidate_occurrences": res["score_reuse"]["candidate_occurrences"],
            "search_occurrences": res["score_reuse"]["search_occurrences"],
            "scoring_lookups": res["score_reuse"]["lookups"],
            "distinct_scored_pairs": res["score_reuse"]["distinct_scoring_inputs"],
            "model_evaluations": res["score_reuse"]["model_evaluations"],
            "cache_hits": res["score_reuse"]["cache_hits"],
            "mandatory_evidence": sum(len(s["mandatory_evidence"]) for s in segs),
            "mandatory_items_in_budget": sum(x["mandatory"] for s in segs
                                             for k in ("ordinary_evidence", "extended_evidence")
                                             for x in s[k]),
            "ordinary_items": sum(len(s["ordinary_evidence"]) for s in segs),
            "extended_items": sum(len(s["extended_evidence"]) for s in segs),
            "score_status": {st: sum(r["score"]["status"] == st for s in res["searches"].values()
                                     for r in s["ranking"]) for st in ("scored", "scored_by_piece", "unscored")},
            "max_pair_tokens": max((r["score"]["tokens"] for s in res["searches"].values() for r in s["ranking"]),
                                   default=None),
            "seconds": {"parse": t_parse, "retrieve": res["timings"]["retrieve_seconds"],
                        "s5_query_embedding": s5["timings"].get("query_embedding", 0.0),
                        "handoff_check": res["timings"]["handoff_check"],
                        "rerank_total": res["timings"]["rerank_seconds"],
                        "model_scoring": res["timings"]["scoring"],
                        "model_loading": sum(e["seconds"] for e in ev if e["event"] == "load_reranker"),
                        "model_release": sum(e["seconds"] for e in ev if e["event"].startswith("release")),
                        "total_pipeline": total},
            "model_events": ev,
            "checker_problems": problems, "ranking_digest": ranking_digest(res)})
        print(f"{name}: {total:.1f}s total, {res['score_reuse']['model_evaluations']} evaluations, "
              f"{res['score_reuse']['cache_hits']} hits, check {len(problems)} problems", flush=True)
    sess.close()
    mark("closed")
    out = {"strategy": strategy, "rerank_config_fingerprint": sess.rerank_config.fingerprint,
           "scorer": sess.scorer.describe() if sess.scorer else None, "cases": rows, "memory_marks": marks,
           "events": sess.events, "wall_seconds": time.perf_counter() - t_start}
    pathlib.Path(part).write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")


def agree(part):
    """Production scores of the harness's 60 recorded sample pairs, against its recorded logits."""
    from src.retrieve import benchmark_rerank as BR
    from src.retrieve import settings
    from src.retrieve.rerank_model import CrossEncoder
    from src.retrieve.search import SearchData
    bench = json.loads(S6_BENCH.read_text(encoding="utf-8"))
    data = SearchData.load()
    text_of_hash = {}
    for e in data.entries:
        text_of_hash.setdefault(e.text_hash, e.text)
    qtext = dict((qid, q) for qid, q in BR.S5_CASES)
    with open(ROOT / "data" / "eval" / "dev_phrasings.jsonl", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            qtext[row["id"]] = row["question"]
    ce = CrossEncoder(settings.load_rerank())
    rows, t = [], time.perf_counter()
    for b in ("short", "medium", "long"):
        for p, want in zip(bench["sample"][b]["pairs"], bench["sample_logits_bs1"][b]):
            got = ce.score(qtext[p["qid"]], text_of_hash[p["text_hash"]])
            rows.append({"bin": b, "qid": p["qid"], "text_hash": p["text_hash"], "harness": want,
                         "production": got, "abs_diff": abs(got - want)})
    out = {"pairs": len(rows), "seconds": time.perf_counter() - t,
           "identical": sum(r["abs_diff"] == 0.0 for r in rows), "max_abs_diff": max(r["abs_diff"] for r in rows),
           "scorer_fingerprint": ce.fingerprint, "rows": rows}
    pathlib.Path(part).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"agree: {out['identical']}/{out['pairs']} identical, max diff {out['max_abs_diff']}")


def report(parts):
    loaded = [json.loads(pathlib.Path(p).read_text(encoding="utf-8")) for p in parts]
    runs = {x["strategy"]: x for x in loaded if "strategy" in x}
    agreement = next((x for x in loaded if "pairs" in x), None)
    same = {}
    if "resident" in runs and "sequential" in runs:
        a = {c["case"]: c["ranking_digest"] for c in runs["resident"]["cases"]}
        b = {c["case"]: c["ranking_digest"] for c in runs["sequential"]["cases"]}
        same = {k: a[k] == b.get(k) for k in b}
        same["single_date_repeat_in_process"] = a.get("single_date") == a.get("single_date_repeat")
    out = {"benchmark": "S7 integrated S5 + S7 (src/retrieve/benchmark_pipeline.py)", "gold_read": False,
           "reference_date": REF.isoformat(), "earlier_figures_F22": EARLIER,
           "identical_rankings_across_processes_and_strategies": same,
           "harness_agreement": {k: v for k, v in (agreement or {}).items() if k != "rows"} | (
               {"rows": agreement["rows"]} if agreement else {}),
           "runs": runs}
    OUT.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(f"wrote {OUT}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--strategy", required=True, choices=("resident", "sequential"))
    r.add_argument("--part", required=True)
    g = sub.add_parser("agree")
    g.add_argument("--part", required=True)
    p = sub.add_parser("report")
    p.add_argument("parts", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        run(a.strategy, a.part)
    elif a.cmd == "agree":
        agree(a.part)
    else:
        report(a.parts)


if __name__ == "__main__":
    sys.exit(main())
