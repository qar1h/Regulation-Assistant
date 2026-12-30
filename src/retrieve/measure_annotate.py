"""S6 coverage and cost: what the graph annotation can say, and what it costs.

    ./venv/Scripts/python.exe -m src.retrieve.measure_annotate        # writes the report
    ./venv/Scripts/python.exe -m src.retrieve.measure_annotate --no-run   # coverage only

Writes `data/notes/phase5_s6_annotation_report.json`. Reads the graph, relationship files,
registry, documents and searchable entries; with a run, also S5 handoffs for the development
phrasings (query encoder only) and S7 results with a fixed fake scorer (no cross-encoder: S6
cost is what is measured, and the scores do not affect it). Never reads the gold data.

Coverage classes are not exclusive except `no_known_relationship`, which is the complement of
`documented`. It is never "verified independent": the graph is incomplete.
"""
import collections
import json
import statistics
import sys
import time
import tracemalloc
from datetime import date

from src.retrieve import annotate as A
from src.retrieve import annotate_check as AC
from src.retrieve import settings as ST

OUT = A.ROOT / "data" / "notes" / "phase5_s6_annotation_report.json"


class _Scorer:
    """Fixed logits for cost measurement only: the S7 shapes without the model."""
    fingerprint = "measure-fixed-1"

    def __init__(self, max_length):
        self.max_length = max_length

    def pair_length(self, q, p):
        return 4 + len(q.split()) + len(p.split())

    def score(self, q, p):
        return float(len(p) % 17) / 4

    def describe(self):
        return {"model_id": "fixed", "fingerprint": self.fingerprint}


def coverage(g, reg):
    recs = [g.record(i) for i in g.ids]
    c = collections.Counter
    rel = {
        "total": len(recs),
        "by_type": dict(sorted(c(r["relation_type"] for r in recs).items())),
        "by_type_and_primary_source": dict(sorted(c(f"{r['relation_type']}|{r['sources']['primary']}" for r in recs).items())),
        "by_date_kind": dict(sorted(c(r["dates"]["date_kind"] for r in recs).items())),
        "by_scope": dict(sorted(c(r["scope"] for r in recs).items())),
        "by_statement_kind": dict(sorted(c(r["statement_kind"] for r in recs).items())),
        "closure_capable": sum(r["closure"]["closure_capable"] for r in recs),
        "closure_capable_by_label": dict(sorted(c(r["closure"]["label"] for r in recs if r["closure"]["label"]).items())),
        "closure_capable_on_resolved_document": sum(r["closure"]["closure_capable"] and r["superseded"]["resolved"] for r in recs),
        "by_superseded_identity": dict(sorted(c(r["superseded"]["identity"] for r in recs).items())),
        "on_official_list": sum(bool(r["sources"]["on_official_list"]) for r in recs),
        "in_graph": sum(bool(r["in_graph"]) for r in recs),
    }
    corpus = {**{d: "withdrawn" for d in g.documents}, **{d: "live" for d in g.live_documents}}
    per = {}
    for d in corpus:
        roles = g.by_doc.get(d, [])
        per[d] = {
            "documented": bool(roles),
            "closure_capable": any(side == "superseded" and g.record(rid)["closure"]["closure_capable"]
                                   for rid, side in roles),
            "unresolved": any(side == "superseding" and not g.record(rid)["superseded"]["resolved"]
                              for rid, side in roles),
        }
    def classes(ds):
        ds = list(ds)
        return {"n": len(ds), "documented": sum(per[d]["documented"] for d in ds),
                "closure_capable_replacement": sum(per[d]["closure_capable"] for d in ds),
                "names_unresolved_target": sum(per[d]["unresolved"] for d in ds),
                "no_known_relationship": sum(not per[d]["documented"] for d in ds)}
    docs = {"all": classes(corpus), "withdrawn": classes(d for d in corpus if corpus[d] == "withdrawn"),
            "live": classes(d for d in corpus if corpus[d] == "live")}
    ents = [json.loads(x) for x in (A.ROOT / "data" / "index" / "search_entries.jsonl").read_text(
        encoding="utf-8").splitlines() if x.strip()]
    ent_cls = collections.Counter()
    warned = 0
    for e in ents:
        p = per.get(e["document_id"], {"documented": False, "closure_capable": False, "unresolved": False})
        ent_cls["documented" if p["documented"] else "no_known_relationship"] += 1
        ent_cls["closure_capable_replacement"] += p["closure_capable"]
        ent_cls["names_unresolved_target"] += p["unresolved"]
        units = list(e.get("cited_units") or []) + [e["shown_unit_id"]]
        warned += bool(reg.warnings_for(e["document_id"], units))
    registry = {"entries": len(reg.entries), "documents": len({e["document_id"] for e in reg.entries}),
                "units": sorted(u for e in reg.entries for u in e["scope"]["unit_ids"]),
                "issue_types": dict(c(e["issue_type"] for e in reg.entries)),
                "searchable_entries_warned": warned, "searchable_entries": len(ents),
                "documents_with_any_warning_share": f"{len({e['document_id'] for e in reg.entries})} of {len(corpus)}",
                "note": "registry coverage is separate from graph coverage: one verified defect, never a "
                        "statement that the other sources are clean"}
    return {"relationships": rel, "documents": docs,
            "searchable_entries": {"n": len(ents), **dict(sorted(ent_cls.items()))},
            "side_files": {"external_references": len(g.external), "unresolved_candidates": len(g.unresolved),
                           "reviewed_relationships": len(g.reviewed)},
            "registry": registry,
            "class_note": "documented, closure_capable_replacement and names_unresolved_target overlap; "
                          "no_known_relationship is the complement of documented and is not evidence "
                          "that no relationship exists"}


def run(g, reg, cfg):
    from src.retrieve import query_parser as qp
    from src.retrieve import rerank as RR
    from src.retrieve import search as S
    rt = S.Retriever.load()
    rer = RR.Reranker(_Scorer(ST.load_rerank().max_length), ST.load_rerank())
    rows = [json.loads(x) for x in open(A.ROOT / "data" / "eval" / "dev_phrasings.jsonl", encoding="utf-8")]
    times = {"s5": [], "s7": []}
    sizes, peaks, problems, checked = [], [], [], 0
    counts = collections.Counter()
    for row in rows:
        ref = date.fromisoformat(row["reference_date"])
        ui = date.fromisoformat(row["ui_date"]) if row.get("ui_date") else None
        s5 = rt.retrieve(qp.parse(row["question"], reference_date=ref, ui_date=ui))
        outs = [("s5", s5)]
        if s5["state"] in ("retrieved", "unsupported_only", "undated"):
            outs.append(("s7", rer.rerank(s5, rt.data).result))
        for kind, res in outs:
            t = time.perf_counter()
            a = A.annotate(res, g, reg, cfg)
            times[kind].append(time.perf_counter() - t)
            tracemalloc.start()
            A.annotate(res, g, reg, cfg)
            peaks.append(tracemalloc.get_traced_memory()[1] / 2 ** 20)
            tracemalloc.stop()
            sizes.append(len(json.dumps(a, ensure_ascii=False)))
            p = AC.check(a, res, g, reg, cfg)
            checked += 1
            if p:
                problems.append({"id": row["id"], "kind": kind, "problems": p[:3]})
            for s in a["segments"]:
                for it in s["items"]:
                    for m in it["members"]:
                        counts[f"{kind}_members"] += 1
                        counts[f"{kind}_members_with_relationships"] += bool(m["relationships"])
                        counts[f"{kind}_members_with_eligibility_closure"] += bool(m["eligibility_closure"])
                        counts[f"{kind}_members_with_warning"] += bool(m["source_quality_warnings"])
                        for x in m["relationships"]:
                            counts[f"{kind}_presentation|{x['presentation']}"] += 1

    def stats(xs):
        return {"n": len(xs), "median_s": statistics.median(xs), "max_s": max(xs), "total_s": sum(xs)} if xs else None
    return {"handoffs": {"s5": len(times["s5"]), "s7": len(times["s7"])},
            "time": {"s5": stats(times["s5"]), "s7": stats(times["s7"])},
            "peak_traced_memory_mib": {"median": statistics.median(peaks), "max": max(peaks)},
            "annotation_json_bytes": {"median": statistics.median(sizes), "max": max(sizes)},
            "checker": {"checked": checked, "problems": problems},
            "counts": dict(sorted(counts.items())),
            "scorer": "fixed fake logits (no cross-encoder); S7 shapes only"}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cfg = ST.load_annotate()
    t = time.perf_counter()
    tracemalloc.start()
    g = A.GraphIndex.load()
    load_peak = tracemalloc.get_traced_memory()[1] / 2 ** 20
    tracemalloc.stop()
    load_s = time.perf_counter() - t
    reg = A.Registry.load(cfg)
    report = {"annotation_version": A.ANNOTATE_VERSION, "config": {**cfg.to_dict(), "fingerprint": cfg.fingerprint},
              "graph_fingerprint": g.fingerprint, "registry": reg.describe(),
              "load": {"seconds": load_s, "peak_traced_memory_mib": load_peak},
              "coverage": coverage(g, reg)}
    if "--no-run" not in argv:
        report["run"] = run(g, reg, cfg)
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("load", "coverage")}, indent=1)[:6000])
    if "run" in report:
        print(json.dumps({k: v for k, v in report["run"].items() if k != "counts"}, indent=1))
        print(json.dumps(report["run"]["counts"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
