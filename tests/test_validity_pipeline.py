"""Revision 2 from the store to the evidence (C91, C92, C109): real entries, the real store and cached vectors. No model: the
question vector is the cached vector of the passage that the question is about, the hardest case for a filter. No network, no
evaluation question.

    python -m tests.test_validity_pipeline
"""
import copy
import json
from datetime import date

import numpy as np

from src.generate import evidence_check as EC
from src.generate import evidence_v2 as E2
from src.generate import generation_input as GI
from src.generate import model_view5 as MV
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope_label as SL
from src.index import build_index as X
from src.index import build_index_v2 as I2
from src.index import build_search_entries as bse
from src.retrieve import annotate as A
from src.retrieve import annotate_check as AC
from src.retrieve import handoff as HO
from src.retrieve import query_parser as qp
from src.retrieve import rerank as RR
from src.retrieve import search_v2 as S2
from src.retrieve import settings as ST
from src.retrieve import validity as V
from src.retrieve.dense import QueryEncoder
from src.retrieve.measure_annotate import _Scorer

from src.generate.benchmark_r6 import _plain

D = date
REF = D(2026, 9, 12)
CFG = V.DEFAULT_CONFIG


class CachedVector:
    """Stands in the place of the encoder's model."""

    def __init__(self, by_hash):
        self.by_hash, self.now = by_hash, None

    def encode_query(self, text):
        return np.asarray(self.by_hash[self.now], dtype=np.float32)


def main():
    bad = 0

    def check(label, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))

    old = bse.load()
    cache, _ = I2.cached_hashes()
    vec = {e.text_hash: cache.get(cache.config.cache_key(e.text_hash)) for e in old}
    data = S2.load_data()
    rt = S2.load_retriever(data, QueryEncoder(embedder=CachedVector(vec)))
    H = {e.entry_id: e.text_hash for e in old}
    drafts = {1149, 1330, 3543}

    print("the store")
    wrong, back = [], []
    for d in I2.DATES:
        for c in V.CONFIGS:
            want = {e.entry_id for e in data.entries if e.covers(d, c)}
            if X.eligible_ids(rt.dense.client, d, c) != want:
                wrong.append((str(d), c.value))
            if {data.by_id[i].document_id for i in want} & drafts:
                back.append((str(d), c.value))
    check(f"the filter admits exactly the eligible entries ({len(I2.DATES)} dates, 4 configurations)", wrong, [])
    check("no draft is admitted on any of them", back, [])
    ov = {e.entry_id: {str(w.config.value): w.intervals for w in e.windows} for e in old}
    same = [e.entry_id for e in data.entries if e.document_id not in {4845, 11396, 11422, 11567, 11775, 11925}
            and {str(w.config.value): w.intervals for w in e.windows} != ov[e.entry_id]]
    check("every other entry has the dates it had", same, [])

    g, reg, acfg, ecfg = A.GraphIndex.load(), A.Registry.load(ST.load_annotate()), ST.load_annotate(), ST.load_evidence()
    sc, rcfg = E2.scope_index(data.entries), ST.load_rerank()
    rer = RR.Reranker(_Scorer(rcfg.max_length), rcfg)

    def ask(q, about, parser=S2.parse, **kw):
        """Retrieval, S7 with fixed scores, annotation and evidence for both; every checker is run."""
        rt.encoder._vectors.clear()
        rt.encoder._embedder.now = H[about]
        p = parser(q, reference_date=REF, **kw)
        s5 = rt.retrieve(p)
        out = {"parsed": p, "s5": s5, "problems": list(HO.check(s5, rt.data))}
        if s5["state"] not in ("retrieved", "unsupported_only", "undated"):
            return out
        for name, res in (("b5", s5), ("b7", rer.rerank(s5, rt.data).result)):
            ann = A.annotate(res, g, reg, acfg)
            out["problems"] += AC.check(ann, res, g, reg, acfg)
            b = E2.prepare(res, ann, sc, ecfg)
            out[name], out[name + "_gi"] = b, GI.build(b, reg)
            out["problems"] += E2.check(b, res, ann, sc, ecfg) + EC.check_generation_input(out[name + "_gi"], b, reg)
        return out

    def cards(o, seg=None):
        return {ci["document_id"] for n in ("b5", "b7") for c in o[n]["cards"] if seg in (None, c["segment_id"]) for ci in c["citations"]}

    def supports(o, d):
        return any(c["supports_applicable_rule"] for n in ("b5", "b7") for c in o[n]["cards"] for ci in c["citations"] if ci["document_id"] == d)

    print("drafts (C91)")
    text = "minimum net owned fund of Rs 200 lakh for deposit taking NBFCs"
    o = ask(f"What was the {text} on 1 January 2008?", "3543::para-2")
    check("the draft 3543 is in no card, although the question is its own vector", cards(o) & drafts, set())
    check("the evidence passes every check", o["problems"], [])
    n = [x for x in o["b7"]["non_operative_records"] if x["document_id"] == 3543]
    check("it is listed apart, labelled, with its source", bool(n) and all(x["label"].startswith("Draft") and x["status_evidence"] and x["decision_reason"] == "not_operative_draft" for x in n))
    o = ask("What did the draft circular, document 3543, propose about minimum net owned fund as on 1 January 2008?", "3543::para-2")
    check("asked for by number: found, and still no rule", (o["parsed"].plan.named_documents, cards(o) & drafts, bool(o["b7"]["non_operative_records"]), o["problems"]), ((3543,), set(), True, []))
    check("... its record may support only what the draft proposed", {tuple(x["may_support"]) for x in o["b7"]["non_operative_records"] if x["document_id"] == 3543}, {("what_the_draft_proposed",)})
    named = next(x for x in o["s5"]["endpoints"][0]["segments"][0]["excluded_evidence"]["named_documents"] if x["document"]["document_id"] == 3543)
    check("... and every one of its units is explained", (named["eligible_units"], named["excluded_by_reason"]), (0, {"not_operative_draft": 7}))
    o = ask("What was the minimum net owned fund for deposit taking NBFCs on 1 January 2009?", "3543::para-2")
    check("the circular that was issued, 4243, is evidence in 2009", (4243 in cards(o), supports(o, 4243), o["problems"]), (True, True, []))
    o = ask("Which rules on opening a branch abroad applied to NBFCs on 30 July 2026?", "1149::para-3")
    check("in the snapshot gap no draft is left over", (cards(o) & drafts, o["problems"]), (set(), []))
    lie = copy.deepcopy(o["b5"])
    lie["cards"][0]["citations"][0]["document_id"] = 3543
    check("a card that cites a draft would be caught", any(x.startswith("N:") for x in E2.check(lie, o["s5"], A.annotate(o["s5"], g, reg, acfg), sc, ecfg)))

    print("temporary provisions (C92)")
    ask_mhp = "What relaxation of the minimum holding period applied to NBFC securitisation on {}?"
    seen = {}
    for d in ("28 November 2018", "29 November 2018", "15 September 2019", "30 June 2020", "1 July 2020", "1 January 2023"):
        o = ask(ask_mhp.format(d), "11422::docu-0")
        seen[d] = (11422 in cards(o), supports(o, 11422), o["problems"])
    check("11422 is evidence from its first to its last day only", {k: v[:2] for k, v in seen.items()},
          {"28 November 2018": (False, False), "29 November 2018": (True, True), "15 September 2019": (True, True), "30 June 2020": (True, True),
           "1 July 2020": (False, False), "1 January 2023": (False, False)})
    check("... and every check passes", [v[2] for v in seen.values() if v[2]], [])
    x = [r for r in o["b7"]["excluded_records"] if r["document_id"] == 11422]
    t = [r for r in o["b7"]["temporary_periods"] if r["record_id"] in {y["record_id"] for y in x}]
    check("in 2023 it is told as a period that ended, not as withdrawn or replaced",
          ({(r["role"], r["decision_reason"], tuple(r["may_support"])) for r in x}, {(r["last_day"], r["end_stated_in"]) for r in t}),
          ({("excluded_legal_end", "temporary_period_ended", ("temporary_period_claim",))}, {("2020-06-30", 11775)}))
    o = ask("What relaxation of the minimum holding period applied to NBFC securitisation in 2020?", "11422::docu-0")
    segs = [(s["first"], s["last"]) for s in o["b7"]["segments"]]
    check("a year that crosses the end is split at it", (any(a == "2020-07-01" for a, _ in segs), any(b == "2020-06-30" for _, b in segs), o["problems"]), (True, True, []))
    check("... and supports the relaxation only before it", {s["first"] < "2020-07-01" for s in o["b7"]["segments"] if 11422 in cards(o, s["segment_id"])}, {True})
    o = ask("How did the minimum holding period for NBFC securitisation differ between 1 May 2019 and 1 May 2023?", "11422::docu-0")
    check("a comparison has it on the earlier side only", ({s["endpoint_role"] for s in o["b7"]["segments"] if 11422 in cards(o, s["segment_id"])}, o["problems"]), ({"compare_from"}, []))
    o = ask("Which liquidity scheme for NBFCs and HFCs applied on 1 June 2021?", "11925::clau-1")
    x = {(r["role"], r["decision_reason"], tuple(r["may_support"])) for r in o["b7"]["excluded_records"] if r["document_id"] == 11925}
    check("an end that may have moved is not told as an end", (11925 in cards(o), x, o["problems"]), (False, {("unavailable_historical_content", "temporary_end_not_established", ())}, []))
    o = ask("To what share of capital funds may bank exposure to a single NBFC go on 1 June 2019?", "11442::docu-0")
    check("11442: its standing paragraph stays available (its expired paragraphs wait for an embedding)", (11442 in cards(o), 11396 in cards(o), o["problems"]), (True, False, []))

    note = [n for n in o["b5"]["scope_notes"] if n["document_id"] == 11442]
    cid = {ci["citation_id"] for c in o["b5"]["cards"] for ci in c["citations"] if ci["document_id"] == 11442}
    check("its citations carry the note that it is addressed to banks", (len(note), set(note[0]["citation_ids"]) == cid, note[0]["establishes_scope"]), (1, True, False))

    print("comparisons that cannot be read whole (C109)")
    q = "What changed in the holding period between July to September of 2021 and May 2023?"
    check("the frozen parser would have searched May 2023 alone", str(qp.parse(q, reference_date=REF).retrieval_plan().as_of_window[0]), "2023-05-01")
    before = dict(rt.counters)
    for name, parser in (("guarded parser", S2.parse), ("a caller that uses the frozen parser", qp.parse)):
        s5 = ask(q, "11422::docu-0", parser)["s5"]
        check(f"{name}: no search, no date, a request for clarification",
              (s5["state"], s5["searches"], s5["endpoints"], [a["issue"] for a in s5["parse"]["ambiguities"] if a["issue"] == "unsupported_date_expression"][:1],
               [m for m in s5["parse"]["temporal"] if m["period"]]), ("needs_clarification", {}, [], ["unsupported_date_expression"], []))
    check("... and no search was run", rt.counters["searches_run"], before.get("searches_run"))

    print("the frozen view of r7.3")
    o = ask(ask_mhp.format("1 January 2023"), "11422::docu-0")
    for name in ("1 January 2023", "1 January 2008"):
        b = ask(ask_mhp.format(name), "11422::docu-0" if "2023" in name else "3543::para-2")
        a = (b["b7_gi"], _plain(SL.labels2(b["b7"])), _plain(RL.labels(b["b7"])), RN.names(b["b7_gi"], RN.catalogue()))
        check(f"a bundle of revision 2 can be written by it and read back ({name})", MV.check(MV.render(*a), *a), [])
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
