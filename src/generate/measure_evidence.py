"""S8-A measurement: what evidence preparation hands on, and what it costs. NOT accuracy.

    ./venv/Scripts/python.exe -m src.generate.measure_evidence

Writes `data/notes/phase5_s8a_evidence_report.json`. Runs the development phrasings
(`data/eval/dev_phrasings.jsonl`: question, reference date and UI date only) through S5 (query
encoder only), S7 with a fixed fake scorer (no cross-encoder: the S7 list shapes, not its
ordering, are what is measured), S6 and S8-A. Never reads the gold questions, answers or evidence.
Nothing here says whether any evidence answers its question.
"""
import collections
import json
import statistics
import sys
import time
import tracemalloc
from datetime import date

from src.generate import evidence as EV
from src.generate import evidence_check as EC
from src.generate import generation_input as GI
from src.generate import scope as SC
from src.retrieve import annotate as A
from src.retrieve import settings as ST
from src.retrieve.measure_annotate import _Scorer

OUT = A.ROOT / "data" / "notes" / "phase5_s8a_evidence_report.json"


def _stats(xs):
    xs = list(xs)
    if not xs:
        return None
    return {"n": len(xs), "min": min(xs), "median": statistics.median(xs), "max": max(xs), "total": sum(xs)}


def bundle_measures(b, gi):
    cards = b["cards"]
    bands = collections.Counter(c["band"] for c in cards)
    roles = collections.Counter(c["role"] for c in cards)
    cits = [ci for c in cards for ci in c["citations"]]
    by_text = collections.defaultdict(set)
    for c in cards:
        by_text[c["text_hash"]].add(c["segment_id"])
    chars = sum(len(c["text"]) for c in cards)
    unique_chars = sum(len(t) for t in {c["text_hash"]: c["text"] for c in cards}.values())
    codes = collections.Counter(f["code"] for s in b["sufficiency"]["segments"] for f in s["findings"])
    codes.update(f["code"] for f in b["sufficiency"]["findings"])
    scope = collections.Counter(ci["scope"]["status"] for ci in cits)
    outcomes = collections.Counter(q["outcome"] for ci in cits for q in ci["scope"]["question_comparison"])
    starts = collections.Counter(u["start_date_state"] for ci in cits for u in (ci["units"] or []))
    return {"segments": len(b["segments"]), "cards": len(cards), "bands": dict(bands), "roles": dict(roles),
            "citations": len(cits), "pieces": sum(len(ci["pieces"]) for ci in cits),
            "combined_entries": sum(ci["combined_entry"] for ci in cits),
            "multi_member_cards": sum(len(c["citations"]) > 1 for c in cards),
            "distinct_documents": len({ci["document_id"] for ci in cits}),
            "distinct_entries": len({ci["entry_id"] for ci in cits}),
            "distinct_texts": len(by_text),
            "texts_in_several_segments": sum(len(v) > 1 for v in by_text.values()),
            "card_chars": chars, "distinct_text_chars": unique_chars,
            "repeated_chars_share": (1 - unique_chars / chars) if chars else 0.0,
            "records": {"excluded": len(b["excluded_records"]), "relationship": len(b["relationship_records"]),
                        "withdrawal": len(b["withdrawal_records"])},
            "findings": dict(codes), "scope_status": dict(scope), "scope_outcomes": dict(outcomes),
            "start_date_states": dict(starts),
            "with_warning": sum(bool(ci["source_quality_warnings"]) for ci in cits),
            "with_amendment": sum(bool(ci["documented_amendments"]) for ci in cits),
            "with_edition_group": sum(ci["edition_group"] is not None for ci in cits),
            "status": b["sufficiency"]["status"],
            "bundle_json_bytes": len(json.dumps(b, ensure_ascii=False)),
            "generation_input_json_bytes": len(json.dumps(gi, ensure_ascii=False)),
            "generation_input_evidence_chars": sum(len(e["text"]) for e in gi["evidence"])}


def main(argv=None):
    from src.retrieve import query_parser as qp
    from src.retrieve import rerank as RR
    from src.retrieve import search as S
    acfg, rcfg, ecfg = ST.load_annotate(), ST.load_rerank(), ST.load_evidence()
    t = time.perf_counter()
    tracemalloc.start()
    sc = SC.ScopeIndex.load()
    scope_peak = tracemalloc.get_traced_memory()[1] / 2 ** 20
    tracemalloc.stop()
    scope_s = time.perf_counter() - t
    g = A.GraphIndex.load()
    reg = A.Registry.load(acfg)
    rt = S.Retriever.load()
    rer = RR.Reranker(_Scorer(rcfg.max_length), rcfg)
    rows = [json.loads(x) for x in open(A.ROOT / "data" / "eval" / "dev_phrasings.jsonl", encoding="utf-8")]
    per = {"s5": [], "s7": []}
    times = {"s5": [], "s7": []}
    peaks, problems, statuses = [], [], collections.Counter()
    for row in rows:
        ref = date.fromisoformat(row["reference_date"])
        ui = date.fromisoformat(row["ui_date"]) if row.get("ui_date") else None
        s5 = rt.retrieve(qp.parse(row["question"], reference_date=ref, ui_date=ui))
        outs = [("s5", s5)]
        if s5["state"] in ("retrieved", "unsupported_only", "undated"):
            outs.append(("s7", rer.rerank(s5, rt.data).result))
        for kind, res in outs:
            ann = A.annotate(res, g, reg, acfg)
            t = time.perf_counter()
            b = EV.prepare(res, ann, sc, ecfg)
            gi = GI.build(b, reg)
            times[kind].append(time.perf_counter() - t)
            tracemalloc.start()
            EV.prepare(res, ann, sc, ecfg)
            peaks.append(tracemalloc.get_traced_memory()[1] / 2 ** 20)
            tracemalloc.stop()
            p = EC.check(b, res, ann, sc, ecfg) + EC.check_generation_input(gi, b, reg)
            if p:
                problems.append({"id": row["id"], "kind": kind, "problems": p[:3]})
            m = bundle_measures(b, gi)
            m["id"], m["state"] = row["id"], s5["state"]
            per[kind].append(m)
            statuses[(kind, b["sufficiency"]["status"])] += 1

    def summary(ms):
        ret = [m for m in ms if m["state"] == "retrieved"]
        agg = lambda key: dict(sorted(sum((collections.Counter(m[key]) for m in ms), collections.Counter()).items()))
        return {
            "bundles": len(ms), "retrieved_bundles": len(ret),
            "cards_per_retrieved_bundle": _stats(m["cards"] for m in ret),
            "segments_per_retrieved_bundle": _stats(m["segments"] for m in ret),
            "bands_total": agg("bands"), "roles_total": agg("roles"),
            "mandatory_per_bundle": _stats(m["bands"].get("mandatory", 0) for m in ret),
            "citations_total": sum(m["citations"] for m in ms),
            "multi_member_cards_total": sum(m["multi_member_cards"] for m in ms),
            "combined_entry_citations_total": sum(m["combined_entries"] for m in ms),
            "distinct_documents_per_bundle": _stats(m["distinct_documents"] for m in ret),
            "card_chars_per_bundle": _stats(m["card_chars"] for m in ret),
            "distinct_text_chars_per_bundle": _stats(m["distinct_text_chars"] for m in ret),
            "repeated_chars_share_per_bundle": _stats(round(m["repeated_chars_share"], 4) for m in ret),
            "bundles_with_text_in_several_segments": sum(m["texts_in_several_segments"] > 0 for m in ret),
            "generation_input_evidence_chars": _stats(m["generation_input_evidence_chars"] for m in ret),
            "generation_input_json_bytes": _stats(m["generation_input_json_bytes"] for m in ms),
            "bundle_json_bytes": _stats(m["bundle_json_bytes"] for m in ms),
            "finding_frequency": {k: sum(1 for m in ms if k in m["findings"]) for k in sorted(
                {k for m in ms for k in m["findings"]})},
            "finding_occurrences": agg("findings"),
            "scope_status_of_citations": agg("scope_status"), "scope_outcomes_of_citations": agg("scope_outcomes"),
            "start_date_states_of_units": agg("start_date_states"),
            "citations_with_source_quality_warning": sum(m["with_warning"] for m in ms),
            "citations_with_documented_amendment": sum(m["with_amendment"] for m in ms),
            "citations_with_edition_group": sum(m["with_edition_group"] for m in ms),
            "records_total": {k: sum(m["records"][k] for m in ms) for k in ("excluded", "relationship", "withdrawal")},
        }

    report = {
        "evidence_version": EV.EVIDENCE_VERSION, "config": {**ecfg.to_dict(), "fingerprint": ecfg.fingerprint},
        "scope_rules": sc.describe(), "scope_load": {"seconds": scope_s, "peak_traced_memory_mib": scope_peak},
        "not_accuracy": "counts, sizes and costs of what S8-A hands on; nothing here says whether any "
                        "evidence answers its question. S7 uses fixed fake logits: list shapes only",
        "phrasings": len(rows),
        "status_counts": {f"{k}|{s}": v for (k, s), v in sorted(statuses.items())},
        "s5": summary(per["s5"]), "s7": summary(per["s7"]),
        "time_s": {k: _stats(v) for k, v in times.items()},
        "peak_traced_memory_mib_one_prepare": {"median": statistics.median(peaks), "max": max(peaks)},
        "checker": {"checked": sum(len(v) for v in per.values()), "problems": problems},
        "per_bundle": per,
    }
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in report.items() if k != "per_bundle"}, indent=1, ensure_ascii=False)[:20000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
