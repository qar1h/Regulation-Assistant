"""The S7 contract check: a reranked result against the S5 handoff it was made from.

`check(s7, s5, data=None)` returns every problem as a string; empty means sound. `data`, the
`search.SearchData`, adds the eligibility and exact-text checks of requested overflow and of each
listed member. Every invariant is deliberately broken in `tests/test_rerank.py`.

1. The S5 result is unchanged: its digest equals the recorded one and `s7["retrieval"]` is it.
2. A result that is not `retrieved` has no scores, no rankings and no evidence; segments S5 did
   not search have none either. Unsupported requests never produce supporting pools.
3. Per search: the ranking holds exactly the pool, each group once; positions are 1..n; scored
   groups come first in the documented order, unscored ones after in pool order; S5 ranks,
   scores, origins, forced reasons and members are copied unchanged; `mandatory` equals having a
   named paragraph or heading reason.
4. Scores: finite floats, or `null` with an actual reason; piece scores lie on the members' own
   piece boundaries and the group score is their best; each key is the hash of the scorer
   fingerprint, the question, the exact passage and the mode, and one key has one value
   everywhere (reuse carries the number only).
5. Segments mirror S5's endpoints and segments. Supported: ordinary = positions 1..5, extended =
   6..8. Gap: no ordinary or extended evidence, document-text groups only from S5's
   `document_text_support`, context marked not supporting. Support flags equal S5's.
6. Every item belongs to its segment's search pool and carries that pool's card unchanged
   (exact text, members, pieces, validity, source-quality lists), with every member eligible for
   the segment. Excluded units never appear.
7. Mandatory evidence survives: every named-paragraph or heading group is listed; every named
   document with pool groups has one listed; mandatory items are mandatory and outside the
   budgeted lists; no group is listed twice in one segment.
8. Requested overflow comes only from the segment's own overflow lists, is eligible, carries the
   exact entry text, and never enters ordinary, extended or mandatory evidence.
9. The configuration fingerprint is the hash of the recorded settings.
10. (`s7-rerank-2`, C61) A search used only by snapshot-gap segments scores exactly its named
    document-specific groups (`rerank.scoring_scope`); every other group is `not_scored` with the
    recorded reason and no number. A search used by a supported segment scores every group.
11. (C62) Each search's `reference_resolution` is recomputed from its pool and must agree; each
    group and item carries its own resolution and `retention`; only a `confirmed` request makes a
    group `confirmed_provision` or `resolves_requested_reference`; every candidate of an
    ambiguous or heading-only request is still listed, as `reference_candidate`.
"""
import math
from datetime import date

from src.retrieve.contracts import EligibilityConfig
from src.retrieve.rerank import (MANDATORY_REASONS, NOT_SCORED_REASON, PIECE_UNSCORED_REASONS,
                                 RERANK_VERSION, SCORED_STATES, SEARCHED_STATUSES, UNSCORED_REASONS,
                                 _resolution_of, digest, reference_resolution, retention_of,
                                 score_key, scoring_scope)
from src.retrieve.rerank_model import _sha_json

COPIED = ("origin", "fused_rank", "rrf_score", "dense_rank", "dense_score", "bm25_rank", "bm25_score",
          "forced_reasons")
LISTS = ("ordinary_evidence", "extended_evidence", "mandatory_evidence", "document_text_evidence",
         "context_evidence")


def _finite(v):
    return type(v) is float and math.isfinite(v)


def _check_score(sc, card, question, fp, where, values):
    bad = []
    st = sc.get("status")
    text = card["text"]
    if st == "scored":
        if not _finite(sc.get("logit")):
            bad.append(f"{where}: a scored group has no finite logit")
        elif sc.get("key") != score_key(fp, question, text, "full"):
            bad.append(f"{where}: score key is not that of the exact question and text")
        else:
            values.setdefault(sc["key"], set()).add(sc["logit"])
        if sc.get("basis") != "full_passage":
            bad.append(f"{where}: a whole-passage score with basis {sc.get('basis')!r}")
    elif st == "scored_by_piece":
        bounds = {tuple(tuple(pc["text"]) for pc in m["pieces"]) for m in card["members"]}
        pcs = sc.get("pieces") or []
        if len(bounds) != 1 or [tuple(p["text"]) for p in pcs] != list(next(iter(bounds))):
            bad.append(f"{where}: scored pieces are not the members' own piece boundaries")
        got = []
        for p in pcs:
            a, b = p["text"]
            if p["status"] == "scored":
                if not _finite(p.get("logit")):
                    bad.append(f"{where}: a scored piece has no finite logit")
                    continue
                if p.get("key") != score_key(fp, question, text[a:b], "piece"):
                    bad.append(f"{where}: piece key is not that of the exact piece text")
                values.setdefault(p["key"], set()).add(p["logit"])
                got.append(p["logit"])
            elif p.get("reason") not in PIECE_UNSCORED_REASONS or p.get("logit") is not None:
                bad.append(f"{where}: an unscored piece without an actual reason")
        if not got or sc.get("logit") != max(got):
            bad.append(f"{where}: a piece-scored group's score is not its best piece score")
        if sc.get("basis") != "max_piece_logit" or sc.get("not_equivalent_to_full_passage") is not True:
            bad.append(f"{where}: a piece score is presented as a full-passage score")
    elif st == "not_scored":
        if sc.get("logit") is not None:
            bad.append(f"{where}: a not-scored group carries a number")
        if sc.get("reason") != NOT_SCORED_REASON:
            bad.append(f"{where}: a not-scored group without its recorded reason")
    elif st == "unscored":
        if sc.get("logit") is not None:
            bad.append(f"{where}: an unscored group carries a number")
        if sc.get("reason") not in UNSCORED_REASONS:
            bad.append(f"{where}: an unscored group without an actual reason")
    else:
        bad.append(f"{where}: unknown score status {st!r}")
    return bad


def _order_ok(ranking):
    scored = [r for r in ranking if r["score"].get("logit") is not None]
    unscored = [r for r in ranking if r["score"].get("logit") is None]
    if ranking != scored + unscored:
        return False
    key = [(-r["score"]["logit"], r["pool_index"], r["stable_identity"], r["text_hash"]) for r in scored]
    return key == sorted(key) and [r["pool_index"] for r in unscored] == sorted(r["pool_index"] for r in unscored)


def check(s7, s5, data=None):
    bad = []
    if s7.get("rerank_version") != RERANK_VERSION:
        return [f"unknown rerank version {s7.get('rerank_version')!r}"]
    if s7.get("s5_digest") != digest(s5):
        bad.append("the S5 result differs from the one reranked")
    if s7.get("retrieval") is not s5 and digest(s7.get("retrieval")) != digest(s5):
        bad.append("the carried S5 result was changed")
    if s7.get("state") != s5.get("state") or s7.get("question") != s5.get("question"):
        bad.append("state or question differs from S5's")
    rc = s7.get("rerank_config") or {}
    if _sha_json({k: v for k, v in rc.items() if k not in ("source", "fingerprint")}) != rc.get("fingerprint"):
        bad.append("the configuration fingerprint is not that of the recorded settings")
    fp, q = s7.get("scorer_fingerprint"), s5.get("question")
    values = {}

    if s5.get("state") not in SCORED_STATES:
        if s7.get("searches") or s7.get("overflow_requests"):
            bad.append(f"a {s5.get('state')} request was scored")
        for seg in s7.get("segments", []):
            if any(seg.get(k) for k in LISTS):
                bad.append(f"a {s5.get('state')} request produced evidence")
        return bad

    # 3, 4: searches
    for key, srch in s7["searches"].items():
        if key not in s5["searches"]:
            bad.append(f"ranking for a search S5 did not run: {key[:12]}")
            continue
        pool = s5["searches"][key]["pool"]
        ranking = srch["ranking"]
        if sorted(r["text_hash"] for r in ranking) != sorted(g["text_hash"] for g in pool):
            bad.append(f"{key[:12]}: the ranking is not exactly the pool")
        if [r["rerank_position"] for r in ranking] != list(range(1, len(ranking) + 1)):
            bad.append(f"{key[:12]}: rerank positions are not 1..n")
        if not _order_ok(ranking):
            bad.append(f"{key[:12]}: the ranking is not in the documented order")
        scope = scoring_scope(s5, key)
        resolutions = reference_resolution(pool)
        if srch.get("reference_resolution") != resolutions:
            bad.append(f"{key[:12]}: reference resolution is not the one its pool gives")
        for r in ranking:
            i = r.get("pool_index")
            if not isinstance(i, int) or not 0 <= i < len(pool) or pool[i]["text_hash"] != r["text_hash"]:
                bad.append(f"{key[:12]}: {r['text_hash'][:12]} pool index is wrong")
                continue
            card = pool[i]
            if any(r.get(k) != card.get(k) for k in COPIED):
                bad.append(f"{key[:12]}: {r['text_hash'][:12]} S5 ranks, scores or reasons changed")
            if r.get("members") != [m["entry_id"] for m in card["members"]]:
                bad.append(f"{key[:12]}: {r['text_hash'][:12]} members changed")
            want = [x for x in card["forced_reasons"] if x.get("reason") in MANDATORY_REASONS]
            if r.get("mandatory_reasons") != want or r.get("mandatory") != bool(want):
                bad.append(f"{key[:12]}: {r['text_hash'][:12]} mandatory status is not its S5 reasons")
            bad += _check_score(r["score"], card, q, fp, f"{key[:12]} {r['text_hash'][:12]}", values)
            skipped = r["score"].get("status") == "not_scored"
            if scope is None and skipped:
                bad.append(f"{key[:12]}: {r['text_hash'][:12]} left unscored in a search that needs every score")
            elif scope is not None and (r["text_hash"] in scope) == skipped:
                bad.append(f"{key[:12]}: {r['text_hash'][:12]} " + (
                    "named-document gap evidence was not scored" if skipped else
                    "gap context that supports nothing was scored"))
            want_res = _resolution_of(card, resolutions)
            if r.get("reference_resolution") != want_res or \
                    r.get("retention") != retention_of(r.get("mandatory_reasons") or [], want_res):
                bad.append(f"{key[:12]}: {r['text_hash'][:12]} reference resolution or retention changed")

    # 5, 6, 7: segments
    cfgd = s7.get("rerank_config") or {}
    ob, eb = cfgd.get("ordinary_budget"), cfgd.get("extended_budget")
    s5segs = [(ep["role"], i, s) for ep in s5["endpoints"] if not ep.get("absent")
              for i, s in enumerate(ep.get("segments", []))]
    if [(r, i, s["first"], s["last"], s["status"], s.get("search_key")) for r, i, s in s5segs] != \
            [(g["endpoint_role"], g["segment_index"], g["first"], g["last"], g["status"], g["search_key"])
             for g in s7["segments"]]:
        bad.append("segments do not mirror S5's endpoints and segments")
        return bad
    elig_cfg = EligibilityConfig(s5["config"]["eligibility"])
    named = set(s5.get("named_documents", []))
    for (_, _, s), g in zip(s5segs, s7["segments"]):
        where = f"{g['endpoint_role']}[{g['segment_index']}] {g['first']}"
        key = s.get("search_key")
        if s["status"] not in SEARCHED_STATUSES:
            if any(g.get(k) for k in LISTS) or g.get("requested_overflow"):
                bad.append(f"{where}: an unsearched {s['status']} segment has evidence")
            continue
        if g.get("applicable_rule_support") != s.get("applicable_rule_support"):
            bad.append(f"{where}: applicable-rule support changed")
        if "requested_date" in s and (g.get("requested_date"), g.get("verified_for_requested_date")) != \
                (s["requested_date"], s.get("verified_for_requested_date")):
            bad.append(f"{where}: the snapshot-bound requested date was lost")
        if key not in s7["searches"]:
            if s5["searches"].get(key, {}).get("pool"):
                bad.append(f"{where}: a searched segment's pool was not reranked")
            continue
        ranking = s7["searches"][key]["ranking"]
        cards = {c["text_hash"]: c for c in s5["searches"][key]["pool"]}
        supporting = set(s.get("supporting_groups", []))
        dts = {}
        for d, hs in ((s.get("document_text_support") or {}).get("documents") or {}).items():
            for h in hs:
                dts.setdefault(h, set()).add(int(d))
        pos = {r["text_hash"]: r for r in ranking}
        hs_of = lambda k: [x["text_hash"] for x in g.get(k, [])]   # noqa: E731
        if s["status"] == "supported":
            if hs_of("ordinary_evidence") != [r["text_hash"] for r in ranking[:ob]]:
                bad.append(f"{where}: ordinary evidence is not reranked positions 1..{ob}")
            if hs_of("extended_evidence") != [r["text_hash"] for r in ranking[ob:eb]]:
                bad.append(f"{where}: extended evidence is not reranked positions {ob + 1}..{eb}")
            if g.get("document_text_evidence") or g.get("context_evidence"):
                bad.append(f"{where}: a supported segment carries gap-only lists")
        else:
            if g.get("ordinary_evidence") or g.get("extended_evidence"):
                bad.append(f"{where}: a {s['status']} segment carries applicable-rule evidence")
            want_dt = [r["text_hash"] for r in ranking if r["text_hash"] in dts][:eb]
            want_cx = [r["text_hash"] for r in ranking if r["text_hash"] not in dts][:eb]
            if s["status"] == "snapshot_gap" and (hs_of("document_text_evidence") != want_dt
                                                  or hs_of("context_evidence") != want_cx):
                bad.append(f"{where}: gap document-text or context lists are not S5's groups in order")
        all_items = [(k, x) for k in LISTS for x in g.get(k, [])]
        listed = [x["text_hash"] for _, x in all_items]
        if len(listed) != len(set(listed)):
            bad.append(f"{where}: a group is listed twice")
        ex = s.get("excluded_evidence") or {}
        ex_ids = {u["unit_id"] for u in ex.get("keyword_matches", [])}
        for nd in ex.get("named_documents", []):
            ex_ids |= {u["unit_id"] for u in nd.get("matching_excluded_units", [])}
        for npar in ex.get("named_paragraphs", []):
            ex_ids |= {u["unit_id"] for u in npar.get("excluded_units", [])}
        elig = data.eligible(date.fromisoformat(s["first"]), elig_cfg) if data is not None else None
        for k, x in all_items:
            h = x["text_hash"]
            w2 = f"{where} {k} {h[:12]}"
            if h not in cards or x.get("search_key") != key:
                bad.append(f"{w2}: not a group of this segment's pool")
                continue
            if x.get("card") != cards[h]:
                bad.append(f"{w2}: the card differs from S5's (text, members, pieces or source quality)")
            if x.get("rerank_position") != pos[h]["rerank_position"] or x.get("score") != pos[h]["score"]:
                bad.append(f"{w2}: position or score differs from the search ranking")
            if x.get("supports_applicable_rule") != (h in supporting):
                bad.append(f"{w2}: applicable-rule support is not S5's")
            if s["status"] != "supported" and x.get("supports_applicable_rule"):
                bad.append(f"{w2}: a {s['status']} group is presented as supporting")
            want_dt = sorted(dts.get(h, ())) if s["status"] == "snapshot_gap" else []
            if x.get("document_text_support") != want_dt:
                bad.append(f"{w2}: document-text support is not S5's")
            role = ("applicable_rule" if s["status"] == "supported" else
                    "named_document_text_only" if want_dt else "not_supporting")
            if x.get("evidence_role") != role:
                bad.append(f"{w2}: evidence role {x.get('evidence_role')!r}, not {role!r}")
            reasons = x.get("mandatory_reasons") or []
            if x.get("mandatory") != bool(reasons):
                bad.append(f"{w2}: mandatory flag disagrees with its reasons")
            if pos[h]["mandatory"] and not x.get("mandatory"):
                bad.append(f"{w2}: a requested provision lost its mandatory marker")
            if k == "mandatory_evidence" and not reasons:
                bad.append(f"{w2}: a mandatory-evidence item with no reason")
            if x.get("reference_resolution") != pos[h].get("reference_resolution"):
                bad.append(f"{w2}: reference resolution differs from the search ranking")
            ret = retention_of(reasons, x.get("reference_resolution") or [])
            if x.get("retention") != ret:
                bad.append(f"{w2}: retention {x.get('retention')!r}, not {ret!r}")
            if x.get("resolves_requested_reference") != (ret == "confirmed_provision"):
                bad.append(f"{w2}: an unresolved reference candidate is presented as resolved")
            if not (isinstance(x["card"].get("source_quality"), list)
                    and isinstance(x["card"].get("source_defects"), list)):
                bad.append(f"{w2}: source-quality fields are missing")
            units = {c for m in x["card"]["members"] for c in m["cited_units"]} | \
                    {m["shown_unit_id"] for m in x["card"]["members"]}
            if units & ex_ids:
                bad.append(f"{w2}: excluded units are listed as evidence")
            if elig is not None and any(m["entry_id"] not in elig for m in x["card"]["members"]):
                bad.append(f"{w2}: a listed member is not eligible for the segment")
        top = set(hs_of("ordinary_evidence") + hs_of("extended_evidence")
                  + hs_of("document_text_evidence") + hs_of("context_evidence"))
        for x in g.get("mandatory_evidence", []):
            if x["text_hash"] in top:
                bad.append(f"{where}: mandatory item {x['text_hash'][:12]} is also budgeted")
        for r in ranking:
            if r["mandatory"] and r["text_hash"] not in listed:
                bad.append(f"{where}: requested provision group {r['text_hash'][:12]} did not survive")
        want_rr = [(rr["document_id"], rr["para"], rr["status"], rr["resolves_requested_reference"],
                    rr["groups"]) for rr in reference_resolution(s5["searches"][key]["pool"])]
        got_rr = [(rr.get("document_id"), rr.get("para"), rr.get("status"),
                   rr.get("resolves_requested_reference"), [c["text_hash"] for c in rr.get("candidates", [])])
                  for rr in g.get("requested_references", [])]
        if got_rr != want_rr:
            bad.append(f"{where}: requested references are not the pool's resolution")
        for rr in g.get("requested_references", []):
            for c in rr.get("candidates", []):
                if c["text_hash"] not in listed or c.get("listed_in") is None:
                    bad.append(f"{where}: candidate {c['text_hash'][:12]} of a requested reference was lost")
        for d in named:
            if any(d in r["document_ids"] for r in ranking) and not any(
                    d in pos[h]["document_ids"] for h in listed if h in pos):
                bad.append(f"{where}: named document {d} has no listed group")
        # 8: requested overflow
        for rid in g.get("requested_overflow", []):
            req = next((r for r in s7.get("overflow_requests", []) if r["request_id"] == rid), None)
            if req is None or (req["endpoint_role"], req["segment_index"]) != \
                    (g["endpoint_role"], g["segment_index"]) or req["search_key"] != key:
                bad.append(f"{where}: overflow request {rid} is not this segment's")
                continue
            allowed = {o["text_hash"] for o in s5["searches"][key]["named_overflow"]} | \
                      {o["text_hash"] for o in s5["searches"][key]["fused_overflow"]}
            if not req.get("reason"):
                bad.append(f"{where}: overflow request {rid} has no reason")
            for x in req["groups"]:
                h = x["text_hash"]
                if h not in allowed or h in cards:
                    bad.append(f"{where}: requested group {h[:12]} is not this search's overflow")
                if h in listed:
                    bad.append(f"{where}: requested overflow {h[:12]} entered the evidence lists")
                bad += _check_score(x["score"], x["card"], q, fp, f"{where} overflow {h[:12]}", values)
                if x.get("supports_applicable_rule") != (s["status"] == "supported"):
                    bad.append(f"{where}: requested overflow {h[:12]} support is not the segment's")
                if x.get("mandatory"):
                    bad.append(f"{where}: requested overflow {h[:12]} marked mandatory")
                if data is not None:
                    want = sorted(e for e in (elig or ()) if data.hash_of[e] == h)
                    if [m["entry_id"] for m in x["card"]["members"]] != want:
                        bad.append(f"{where}: requested overflow {h[:12]} members are not its eligible ones")
                    if any(data.text_of.get(m["entry_id"]) != x["card"]["text"] for m in x["card"]["members"]):
                        bad.append(f"{where}: requested overflow {h[:12]} text is not the SearchEntry text")
    for req in s7.get("overflow_requests", []):
        seg = next((g for g in s7["segments"] if (g["endpoint_role"], g["segment_index"]) ==
                    (req["endpoint_role"], req["segment_index"])), None)
        if seg is None or req["request_id"] not in seg.get("requested_overflow", []):
            bad.append(f"overflow request {req['request_id']} belongs to no segment")
    for k, vs in values.items():
        if len(vs) != 1:
            bad.append(f"score key {k[:12]} has different values in different places")
    return bad
