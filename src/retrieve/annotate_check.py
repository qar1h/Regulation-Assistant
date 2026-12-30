"""Checks an S6 annotation (`annotate.annotate`) against its input, the graph and the registry.

    problems = check(annotation, result, graph, registry, cfg)    # [] when sound

Each invariant has its own message, so a negative test can tell which one failed. The last check
recomputes the whole annotation and compares it, so a fault that no targeted check names is still
caught.

1. The input is unchanged: its digest is the one recorded, and the S5 digest matches.
2. Settings, graph and registry fingerprints are the ones in use.
3. Every relationship id exists in the records, and each relationship as annotated equals its
   record: direction, superseding and superseded identity, type, scope, provision, attribution,
   sources, evidence and dates. No closure, closing date or relationship date is invented, and
   `admitted_by_this_configuration` follows `CLOSURE_BASES_ALLOWED`.
4. An unresolved, outside-corpus or other-endpoint identity stays unresolved.
5. Every relationship id used anywhere is annotated; every temporal position equals
   `annotate.temporal`; a later relationship is never shown as having occurred, and a relationship
   with no date of its own is never placed in time.
6. Source-quality warnings equal the registry's for that member alone: a warning is never on a
   member whose document or unit it does not name, so identical text from another source is not
   contaminated. The group summary lists exactly the warned members.
7. Items are the input's evidence items, in their lists and order, with the copied fields equal
   to the input's: text identity, members, validity, window ends, positions, scores, roles and
   `supports_applicable_rule`. Nothing is added, dropped, moved between lists or promoted; an
   eligibility closure is the card's own window end.
8. In a snapshot gap, no item and no excluded unit supports an applicable rule.
9. Excluded units, relationship evidence and document candidates support no applicable rule;
   relationship evidence is never inferred, and an identity S5 joined by bare id that the graph
   does not resolve stays `identity_unverified`. No document candidate is chosen.
10. A document with no relationship says so, with the incompleteness limitation, and never claims
    independence; chains follow closure-capable relationships only, are bounded by `chain_depth`,
    and a path longer than one step is flagged.
11. Coexisting editions never exclude, carry the limitation, and link only by recorded
    relationships.
"""
import copy

from src.retrieve import annotate as A
from src.retrieve.contracts import EligibilityConfig

FORBIDDEN_WORDS = ("verified independent", "verified_independent")


def _walk_ids(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "relationship_id" and isinstance(v, str):
                out.add(v)
            elif k == "relationship_ids" and isinstance(v, list):
                out.update(v)
            else:
                _walk_ids(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_ids(v, out)


def _expected_items(result, seg_in, s5):
    if "rerank_version" in result:
        return list(A._s7_items(result, s5, seg_in))
    return list(A._s5_items(s5, seg_in))


def check(ann, result, graph, registry, cfg):
    bad = []
    if ann.get("annotation_version") != A.ANNOTATE_VERSION:
        bad.append(f"annotation version {ann.get('annotation_version')!r} is not {A.ANNOTATE_VERSION}")
    if ann["input"]["digest"] != A.digest(result):
        bad.append("the input result changed, or the annotation names another input")
    s5 = result.get("retrieval", result)
    if ann["input"]["s5_digest"] != A.digest(s5):
        bad.append("the S5 digest does not match")
    if ann["config"]["fingerprint"] != cfg.fingerprint:
        bad.append("the annotation settings fingerprint is not the one in use")
    if ann["graph"]["fingerprint"] != graph.fingerprint:
        bad.append("the graph fingerprint is not the one in use")
    if ann["registry"] != registry.describe():
        bad.append("the registry description is not the one in use")
    config = EligibilityConfig(s5["config"]["eligibility"]) if s5.get("config") else None

    # 3, 4: relationships equal their records
    for rid, rec in ann["relationships"].items():
        if rid not in graph.by_id:
            bad.append(f"relationship {rid} is not in the records")
            continue
        want = copy.deepcopy(graph.record(rid))
        if config is not None:
            want["closure"]["admitted_by_this_configuration"] = \
                config.value in want["closure"]["admitted_by_configurations"]
        if rec.get("closure", {}).get("closure_capable") and not want["closure"]["closure_capable"]:
            bad.append(f"relationship {rid}: a closure was invented")
        if rec.get("dates", {}).get("closing_date") != want["dates"]["closing_date"]:
            bad.append(f"relationship {rid}: closing date differs from the record")
        if rec.get("dates", {}).get("relationship_date") != want["dates"]["relationship_date"] or \
                rec.get("dates", {}).get("date_kind") != want["dates"]["date_kind"]:
            bad.append(f"relationship {rid}: date or date kind differs from the record")
        if (rec.get("superseding", {}).get("document_id"), rec.get("superseded", {}).get("document_id")) != \
                (want["superseding"]["document_id"], want["superseded"]["document_id"]):
            bad.append(f"relationship {rid}: direction or endpoints differ from the record")
        if rec.get("superseded", {}).get("resolved") and not want["superseded"]["resolved"]:
            bad.append(f"relationship {rid}: an unresolved identity is presented as resolved")
        if rec != want:
            diff = sorted(k for k in set(rec) | set(want) if rec.get(k) != want.get(k))
            bad.append(f"relationship {rid} differs from its record in {diff}")

    # 5: ids used anywhere are annotated
    used = set()
    _walk_ids({k: v for k, v in ann.items() if k != "relationships"}, used)
    missing = sorted(used - set(ann["relationships"]))
    if missing:
        bad.append(f"relationship ids used but not annotated: {missing[:3]}")
    unknown = sorted(i for i in used if i not in graph.by_id)
    if unknown:
        bad.append(f"relationship ids not in the records: {unknown[:3]}")

    def positions(where, plist, first, last):
        for p in plist:
            rec = ann["relationships"].get(p["relationship_id"])
            if rec is None:
                continue
            want = A.temporal(rec, first, last)
            if p.get("presentation") != want["presentation"]:
                if want["relative_to_segment"] == "after_segment":
                    bad.append(f"{where}: a later relationship is shown as having occurred")
                elif want["relative_to_segment"] == "timing_unknown":
                    bad.append(f"{where}: a relationship with no date of its own is placed in time")
                else:
                    bad.append(f"{where}: temporal position differs from its date")
            elif p.get("relative_to_segment") != want["relative_to_segment"]:
                bad.append(f"{where}: temporal position differs from its date")

    # 6-8: segments
    from datetime import date
    s5segs = {(ep["role"], i): s for ep in s5.get("endpoints", []) if not ep.get("absent")
              for i, s in enumerate(ep.get("segments", []))}
    seg_inputs = result["segments"] if "rerank_version" in result else [
        {"endpoint_role": r, "segment_index": i, **s} for (r, i), s in s5segs.items()]
    if len(ann["segments"]) != len(seg_inputs):
        bad.append("segments were added or dropped")
    for seg, seg_in in zip(ann["segments"], seg_inputs):
        s = s5segs[(seg_in["endpoint_role"], seg_in["segment_index"])]
        where = f"{seg_in['endpoint_role']}[{seg_in['segment_index']}]"
        first, last = date.fromisoformat(s["first"]), date.fromisoformat(s["last"])
        if (seg["first"], seg["last"], seg["status"]) != (s["first"], s["last"], s["status"]):
            bad.append(f"{where}: segment dates or status changed")
        exp = _expected_items(result, seg_in if "rerank_version" in result else s, s5)
        got = [(it["list"], it["text_hash"]) for it in seg["items"]]
        want = [(n, c["text_hash"]) for n, c, _ in exp]
        if got != want:
            if sorted(got) == sorted(want):
                bad.append(f"{where}: items were reordered")
            elif set(h for _, h in got) == set(h for _, h in want):
                bad.append(f"{where}: an item was moved to another list (promoted or demoted)")
            else:
                bad.append(f"{where}: items were added or dropped")
            continue
        for it, (name, card, copied) in zip(seg["items"], exp):
            iw = f"{where} {name} {card['text_hash'][:12]}"
            for k, v in copied.items():
                if it.get(k) != v:
                    if k == "supports_applicable_rule":
                        bad.append(f"{iw}: applicable-rule support changed (promoted)")
                    else:
                        bad.append(f"{iw}: copied field {k} changed")
            if s["status"] == "snapshot_gap" and it.get("supports_applicable_rule"):
                bad.append(f"{iw}: gap evidence supports an applicable rule")
            if [m["entry_id"] for m in it["members"]] != [m["entry_id"] for m in card["members"]]:
                bad.append(f"{iw}: group membership changed")
                continue
            warned = []
            for m, mc in zip(it["members"], card["members"]):
                mw = f"{iw} {m['entry_id']}"
                if (m["document_id"], m.get("chunk_id"), m.get("validity")) != \
                        (mc["document_id"], mc.get("chunk_id"), mc.get("validity")):
                    bad.append(f"{mw}: member identity or validity changed")
                ends = [{"unit_id": u.get("unit_id"), "window_end": u.get("window_end")} for u in mc.get("units", [])]
                if m["window_ends"] != ends:
                    bad.append(f"{mw}: window ends differ from the card")
                card_ends = [u.get("window_end") for u in mc.get("units", [])]
                for c in m["eligibility_closure"]:
                    if c["window_end"] not in card_ends:
                        bad.append(f"{mw}: an eligibility closure is not the card's window end")
                    if c.get("relative_to_segment") == "closed_on_or_before_segment" and \
                            date.fromisoformat(c["window_end"]["on"]) > first:
                        bad.append(f"{mw}: a later window end is shown as already closed")
                units = [u for u in list(mc.get("cited_units", [])) + [mc.get("shown_unit_id")] if u]
                want_w = registry.warnings_for(mc["document_id"], units)
                if m["source_quality_warnings"] != want_w:
                    named = {e["document_id"] for e in registry.entries}
                    if m["source_quality_warnings"] and not want_w:
                        bad.append(f"{mw}: a warning is applied to a source it does not name"
                                   + (" (another member of an identical-text group)"
                                      if len(card["members"]) > 1 or mc["document_id"] not in named else ""))
                    else:
                        bad.append(f"{mw}: source-quality warnings differ from the registry")
                if m["source_quality_warnings"]:
                    warned.append(m["entry_id"])
                positions(mw, m["relationships"], first, last)
            if it["members_with_source_quality_warnings"] != warned:
                bad.append(f"{iw}: the warned-member summary is wrong")
        for x in seg["excluded_evidence"]:
            if x.get("supports_applicable_rule"):
                bad.append(f"{where}: excluded unit {x['unit_id']} supports an applicable rule")
            positions(f"{where} excluded {x['unit_id']}", x["relationships"], first, last)
        for ed in seg["coexisting_editions"]:
            if ed.get("never_excludes") is not True or ed.get("limitation") != A.EDITION_LIMIT:
                bad.append(f"{where}: an edition group lost never_excludes or its limitation")
            for l in ed["graph_links_between_editions"]:
                rec = ann["relationships"].get(l["relationship_id"])
                if rec is None or (rec["superseding"]["document_id"], rec["superseded"]["document_id"]) != \
                        (l["superseding"], l["superseded"]):
                    bad.append(f"{where}: an edition link is not a recorded relationship")

    # 9
    for ev in ann["relationship_evidence"] + [x for c in ann["document_candidates"]
                                              for x in c["relationship_evidence"]]:
        for it in ev["items"]:
            if it.get("supports_applicable_rule") or it.get("inferred"):
                bad.append(f"relationship evidence {it['relationship_id']}: supports a rule or is inferred")
            rec = ann["relationships"].get(it["relationship_id"])
            if rec is None:
                continue
            verified = rec["superseded"]["resolved"] or it["s5_role"] == "superseding"
            if it["identity_verified"] != verified or (not verified and it["role"] != "identity_unverified"):
                bad.append(f"relationship evidence {it['relationship_id']}: an unverified identity "
                           "is presented as verified")
    if any(c.get("chosen") for c in ann["document_candidates"]):
        bad.append("a document candidate was chosen")

    # 10
    for d, doc in ann["documents"].items():
        if bool(doc["relationships"]) != (doc["relationship_status"] == "documented_relationships"):
            bad.append(f"document {d}: relationship status does not match its relationships")
        if not doc["relationships"] and doc.get("limitation") != A.NO_RELATIONSHIP:
            bad.append(f"document {d}: no relationship is shown without the incompleteness limitation")
        want_roles = [{"relationship_id": rid, "role": graph.role(rid, int(d))}
                      for rid, _ in sorted(graph.by_doc.get(int(d), []))]
        if doc["relationships"] != want_roles:
            bad.append(f"document {d}: relationships or roles differ from the records")
        for ch in doc["chains"]:
            steps = [s for s in ch["steps"] if "document_id" in s]
            if len(steps) > cfg.chain_depth:
                bad.append(f"document {d}: a chain exceeds chain_depth")
            if ch["multi_step_path"] != (len(steps) > 1):
                bad.append(f"document {d}: a multi-step path is not flagged")
            for st in steps:
                rec = ann["relationships"].get(st["relationship_id"])
                if rec is None or not rec["closure"]["closure_capable"]:
                    bad.append(f"document {d}: a chain step is not a closure-capable relationship")
    text = repr(ann).lower()
    for w in FORBIDDEN_WORDS:
        if w in text:
            bad.append(f"the annotation claims {w!r}")

    # recompute
    if not bad:
        again = A.annotate(result, graph, registry, cfg)
        a, b = dict(ann), dict(again)
        a.pop("timings", None)
        b.pop("timings", None)
        if a != b:
            diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
            bad.append(f"the annotation differs from a recomputation in {diff}")
    return bad
