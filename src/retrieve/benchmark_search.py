"""S5 benchmark and development examples. Retrieval only; no gold question is read.

Stage S5 of `data/notes/phase5_architecture_plan.md` (§14 of the S5 brief). Writes:

- `data/notes/phase5_s5_benchmark.json`: cold load by component, then per-stage timings for one
  day, a month, a year and a comparison, each run cold (first time in the process) and repeated;
  segment counts and how much search work was reused; peak memory (Windows `PeakWorkingSetSize`
  and peak private bytes via `psapi`, as `src/index/benchmark_embed.py`); and a digest of every
  result with timings removed, to compare runs across processes.
- `data/notes/phase5_s5_dev_examples.jsonl`: one row per development phrasing
  (`data/eval/dev_phrasings.jsonl`) with the parse state, the segments, the eligible counts and the
  top fused documents. **Development examples, not an evaluation:** no row is scored.

    ./venv/Scripts/python.exe -m src.retrieve.benchmark_search
"""
import copy
import hashlib
import json
import sys
import time
from datetime import date

from src.index.benchmark_embed import memory
from src.retrieve import query_parser as qp
from src.retrieve import search as S
from src.retrieve.eligibility import ROOT

OUT = ROOT / "data" / "notes" / "phase5_s5_benchmark.json"
DEV_OUT = ROOT / "data" / "notes" / "phase5_s5_dev_examples.jsonl"
REF = date(2026, 12, 23)

CASES = [
    ("single_date", "What was the prudential norm for NBFC investments on 15 March 2011?"),
    ("month", "What were the rules on loans against gold jewellery in August 2013?"),
    ("year", "What were the NBFC rules on bank finance in 2022?"),
    ("comparison", "How did the cooling-off period rules differ between 2023 and 2025?"),
    ("current", "What is the current minimum Net Owned Fund requirement for NBFCs?"),
]


def strip(res):
    r = copy.deepcopy(res)
    r.pop("timings", None)
    r.pop("counters", None)
    for s in r.get("searches", {}).values():
        for x in s["dense"].get("fetch_log", []):
            x.pop("seconds", None)
    return r


def digest(res):
    return hashlib.sha256(json.dumps(strip(res), sort_keys=True, ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def main():
    out = {"reference_date": REF.isoformat(), "cold_load": {}, "cases": [], "memory_mib": {}}
    t = time.perf_counter()
    from src.retrieve.dense import DenseSearcher, QueryEncoder, cached_vectors
    from src.retrieve.excluded import ExcludedLookup
    out["cold_load"]["imports"] = time.perf_counter() - t
    t = time.perf_counter()
    data = S.SearchData.load()
    out["cold_load"]["entries_units_documents"] = time.perf_counter() - t
    t = time.perf_counter()
    enc = QueryEncoder()
    vectors = cached_vectors(data.entries, enc.config)
    out["cold_load"]["embedding_cache_vectors"] = time.perf_counter() - t
    t = time.perf_counter()
    dense = DenseSearcher(vectors=vectors)
    out["cold_load"]["qdrant_open"] = time.perf_counter() - t
    t = time.perf_counter()
    exl = ExcludedLookup.load(units=data.units)
    out["cold_load"]["excluded_lookup_and_keyword_index"] = time.perf_counter() - t
    t = time.perf_counter()
    enc.encode("warm-up")
    out["cold_load"]["query_model_load_and_first_encode"] = time.perf_counter() - t
    out["memory_mib"]["after_load"] = memory()
    r = S.Retriever(data, dense, enc, exl)

    for name, q in CASES:
        for run in ("cold", "repeated"):
            t = time.perf_counter()
            p = qp.parse(q, reference_date=REF)
            parse_s = time.perf_counter() - t
            before = dict(r.counters)
            res = r.retrieve(p)
            delta = {k: r.counters.get(k, 0) - before.get(k, 0) for k in r.counters}
            segs = [s for ep in res["endpoints"] for s in ep.get("segments", [])]
            out["cases"].append({
                "case": name, "run": run, "question": q, "state": res["state"],
                "parse_seconds": parse_s, "timings": res["timings"],
                "segments": len(segs), "segments_searched": sum(1 for s in segs if s.get("searched")),
                "searches_run": delta.get("searches_run", 0),
                "searches_reused": delta.get("searches_reused", 0),
                "query_embeddings": delta.get("query_embeddings", 0),
                "eligible_entries": [s.get("eligible_entries") for s in segs],
                "digest": digest(res)})
            print(f"{name:12s} {run:9s} segs {len(segs):3d} total {res['timings']['total']:.2f}s "
                  f"{ {k: round(v, 2) for k, v in res['timings'].items()} }")
    out["memory_mib"]["peak_after_cases"] = memory()
    out["memory_note"] = "(peak working set, peak private bytes) of the whole process, MiB"
    out["repeat_identical"] = {c["case"]: c["digest"] for c in out["cases"] if c["run"] == "cold"} == {
        c["case"]: c["digest"] for c in out["cases"] if c["run"] == "repeated"}

    rows = []
    for row in (json.loads(x) for x in open(ROOT / "data/eval/dev_phrasings.jsonl", encoding="utf-8")):
        ref = date.fromisoformat(row["reference_date"])
        ui = date.fromisoformat(row["ui_date"]) if row.get("ui_date") else None
        p = qp.parse(row["question"], reference_date=ref, ui_date=ui)
        res = r.retrieve(p)
        segs = []
        for ep in res["endpoints"]:
            if ep.get("absent"):
                segs.append({"role": ep["role"], "absent": True})
                continue
            for s in ep.get("segments", []):
                top = []
                if s.get("search_key"):
                    for g in res["searches"][s["search_key"]]["pool"][:5]:
                        top.append(sorted({m["document_id"] for m in g["members"]}))
                segs.append({"role": ep["role"], "first": s["first"], "last": s["last"],
                             "status": s["status"], "eligible": s.get("eligible_entries"),
                             "support": s.get("applicable_rule_support"),
                             "top5_documents": top,
                             "limitations": [l["code"] for l in s["limitations"]]})
        rows.append({"id": row["id"], "question": row["question"], "state": res["state"],
                     "intent": res["plan"]["intent"] if res.get("plan") else None,
                     "named_documents": res.get("named_documents", []), "segments": segs,
                     "note": "development example; not scored"})
    DEV_OUT.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows),
                       encoding="utf-8", newline="\n")
    out["dev_examples"] = {"rows": len(rows), "by_state": {}}
    for x in rows:
        out["dev_examples"]["by_state"][x["state"]] = out["dev_examples"]["by_state"].get(x["state"], 0) + 1
    out["counters"] = dict(r.counters)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    print("cold load", {k: round(v, 1) for k, v in out["cold_load"].items()})
    print("memory", out["memory_mib"], "repeat identical", out["repeat_identical"])
    print("digests", {c["case"]: c["digest"][:12] for c in out["cases"] if c["run"] == "cold"})
    r.dense.client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
