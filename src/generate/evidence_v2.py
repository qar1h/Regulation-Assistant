"""Evidence preparation on revision 2: drafts and unsettled documents stand apart from the evidence (C91).

`prepare` is the frozen `s8-evidence-1` with two more kinds of excluded text. The bundle keeps its shape, and gets one new list:

- `non_operative_records` (`N<n>`): a draft for comments, or a document whose status is not settled, that the question named or
  whose words it used. Each has a label, what it may support, and the source evidence for its status. **It is never in `cards` or
  `excluded_records`**, so no list of rule text, no citation list and no frozen view of r7.3 can take it for a rule.
- A temporary provision after its end stays in `excluded_records` as `excluded_legal_end`, with the reason
  `temporary_period_ended`; `temporary_periods` gives its last day, the circular that states it and the extensions.
- `scope_notes`: for a cited passage, whom its circular is addressed to or which Directions it amends (`build_scope_notes`). The
  scope record beside the citation is the frozen reader's and stays as it is: a note establishes no scope.

`check` runs the frozen checker and then the rules above. `scope_index` is the frozen scope reader with the windows of revision 2.

A stage that writes answers must read `non_operative_records` to say "RBI published a draft on this". The frozen r7.3 does not;
that belongs to S8-C.
"""
import collections
import copy
import json
import types

from src.generate import evidence as EV
from src.generate import evidence_check as EC
from src.generate import scope as SC
from src.index import build_index_v2 as I2
from src.retrieve import validity as V

EVIDENCE_LAYER_VERSION = "s8-evidence-status-1"
NOTES_FILE = "data/parsed/scope_notes.jsonl"
NOT_RULE = {"not_operative": "draft_for_consultation", "status_unresolved": "regulatory_status_unresolved"}
LABEL = {"not_operative": "Draft that RBI published for comments. It is not a rule and never applied.",
         "status_unresolved": "The source does not settle whether this was issued. It supports no rule."}
_EV = V._second(EV, EXCLUDED_ROLES={**EV.EXCLUDED_ROLES, **{k: f"excluded_{v}" for k, v in NOT_RULE.items()}}, EvidenceError=EV.EvidenceError)


def registries(root=V.ROOT):
    """(status rows by document, temporary rows by chunk, scope notes)."""
    return ({r["document_id"]: r for r in V._rows(root / V.STATUS_FILE)},
            {r["row_id"]: r for r in V._rows(root / V.TEMPORARY_FILE)}, V._rows(root / NOTES_FILE))


def scope_index(entries=None, root=V.ROOT):
    def rows(name):
        return [json.loads(x) for x in (root / "data" / "parsed" / name).read_text(encoding="utf-8").splitlines() if x.strip()]
    docs = {d["id"]: d for f in ("documents.jsonl", "live_documents.jsonl") for d in rows(f)}
    chunks = rows("chunks.jsonl") + rows("live_chunks.jsonl")
    drafts = {d for d, r in registries(root)[0].items() if not r["may_support_applicable_rule"]}
    windows = {c["chunk_id"]: [] for c in chunks if c["document_id"] in drafts}      # no period at all, not an unknown one
    for e in entries if entries is not None else I2.load_entries():
        got = windows.setdefault(e.chunk_id, [])
        got += [i for i in ({"valid_from": iv.valid_from.isoformat(), "valid_until": iv.valid_until and iv.valid_until.isoformat()}
                            for iv in e.window(V.DEFAULT_CONFIG).intervals) if i not in got]
    spans = collections.defaultdict(list)
    for s in rows("provision_spans.jsonl"):
        if s["applied"] != "not_applied" and s["start_char"] is not None:
            spans[s["chunk_id"]].append((s["start_char"], s["end_char"], s["effective_from"]))
    return SC.ScopeIndex(chunks, docs, windows, dict(spans))


def prepare(result, ann, scope, cfg, expansion=None, known=None):
    from src.generate import sufficiency as SU
    status, temporary, notes = known or registries()
    b = _EV.prepare(result, ann, scope, cfg, expansion)
    out, kept = [], []
    for x in b["excluded_records"]:
        if x["kind"] not in NOT_RULE:
            kept.append(x)
            continue
        r = status.get(x["document_id"], {})
        out.append({**x, "record_id": f"N{len(out) + 1}", "role": NOT_RULE[x["kind"]], "label": LABEL[x["kind"]], "content_type": "contextual_only",
                    "registry_id": r.get("registry_id"), "status_note": r.get("note"), "status_evidence": copy.deepcopy(r.get("evidence", []))})
    for i, x in enumerate(kept, 1):
        x["record_id"] = f"X{i}"
    b.update(evidence_layer=EVIDENCE_LAYER_VERSION, excluded_records=kept, non_operative_records=out, temporary_periods=[
        {"record_id": x["record_id"], **{k: temporary[x["unit_id"]][k] for k in ("last_day", "end_state", "date_basis", "end_stated_in", "end_reference", "extensions")}}
        for x in kept if x["unit_id"] in temporary and x["decision_reason"].startswith("temporary_")])
    cited = [(ci["citation_id"], ci["document_id"], ci["chunk_id"]) for c in b["cards"] for ci in c["citations"]]
    b["scope_notes"] = [{**{k: n[k] for k in ("document_id", "kind", "quotes", "note", "establishes_scope")}, "citation_ids": ids} for n in notes
                        for ids in [[i for i, d, ch in cited if d == n["document_id"] and (n["chunk_ids"] is None or ch in n["chunk_ids"])]] if ids]
    for s in b["segments"]:
        for name, rows in (("excluded_record_ids", kept), ("non_operative_record_ids", out)):
            s[name] = [x["record_id"] for x in rows if x["segment_id"] == s["segment_id"]]
    b["sufficiency"] = SU.assess(b, result["retrieval"] if b["inputs"]["kind"] == "s7" else result)
    return b


# The frozen checker prepares the bundle again and compares: it must do that with the `prepare` of this module.
_EC = V._second(EC, EV=types.SimpleNamespace(**{**vars(EV), "prepare": prepare}))


def check(bundle, result, ann, scope, cfg, expansion=None, known=None):
    status = (known or registries())[0]
    barred = {d for d, r in status.items() if not r["may_support_applicable_rule"]}
    bad = _EC.check(bundle, result, ann, scope, cfg, expansion)
    for c in bundle["cards"]:
        bad += [f"N: {ci['citation_id']} cites document {ci['document_id']}, which is no operative instrument" for ci in c["citations"] if ci["document_id"] in barred]
    for x in bundle["excluded_records"]:
        if x["document_id"] in barred:
            bad.append(f"N: {x['record_id']} lists a non-operative document among the rule texts")
    for x in bundle["non_operative_records"]:
        if x["supports_applicable_rule"] or x["document_id"] not in barred or x["role"] not in NOT_RULE.values() or not x["label"] or (x["role"] == "draft_for_consultation" and not x["status_evidence"]):
            bad.append(f"N: {x['record_id']} is not labelled as contextual evidence with its source")
    return bad
