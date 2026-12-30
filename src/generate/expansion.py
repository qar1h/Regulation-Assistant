"""S8-A: bounded, targeted evidence expansion (`EXPANSION_VERSION`, `s8-expansion-2`).

    broker = Broker(evidence_cfg, data, graph, registry, annotate_cfg)
    broker.opportunities(bundle, result)                 # what could be asked for, per segment
    # pool remainder (S5 or S7): an expansion layer beside the unchanged result
    layer = broker.request_pool(result, "as_of[0]", [h1], reason="...", layer=None)
    # S5 overflow: the same layer
    layer = broker.request_s5(s5, "as_of[0]", [h2], reason="...", layer=layer)
    # S7 overflow: the existing RerankRun.request_overflow, then a fresh S6 annotation
    s7_result, ann = broker.request_s7(run, "as_of[0]", [h3], reason="...", layer=layer)
    bundle = evidence.prepare(result, ann, scope, evidence_cfg, expansion=layer)

**No autonomous loop.** Nothing here decides to expand: a caller names the segment, the groups
and a reason. There is no method that inspects evidence and requests more on its own.

**Bounded** (`config.yaml` `retrieve.evidence.expansion`, approved 2026-12-23): per segment at most
`max_requests_per_segment` requests (1), per request at most `max_groups_per_request` groups (3),
and across the whole question at most `max_groups_per_question` additional group occurrences (12).
A request counts against the segment it names, whichever mechanism serves it (this layer or S7's
`request_overflow`). Mandatory evidence is selected by S5/S7 and is independent of these limits.

**Sources, in order** (`SOURCES`):

1. **Pool remainder** (`pool_remainder`, `named_document_remaining`): groups already in the
   segment's own S5 pool that no list holds. For S5 these are fused positions past the budget and
   forced groups not selected; for S7 they are reranked positions past the budget (9 to 30) and any
   forced candidate not selected. They are taken as they are: the S5 pool card is copied, an S7
   group keeps its S7 score and rerank position, and nothing is rescored, re-ranked or re-checked for
   eligibility (it is the segment's own validated pool).
2. **Overflow** (`named_overflow`, `fused_overflow`): groups beyond the pool. S5 overflow cards are
   built by `rerank.overflow_card` with the existing eligibility check and are not scored; S7
   overflow goes through `RerankRun.request_overflow` unchanged (scored by the same scorer).

Overflow is refused while unrequested pool-remainder groups of the segment remain, unless the
request is **targeted**: `target={"kind": <one of TARGET_KINDS>, "detail": "..."}` names the specific
missing source, provision or edition that justifies going past the pool.

Expanded groups enter the bundle as band `requested_expansion`, never ordinary, extended or
mandatory, and never count against a budget. A snapshot-gap expansion never supports a general
rule. A group must belong to the named segment's own search (no cross-segment expansion), and a
group already listed or already requested in that segment is refused (no duplicates).
"""
import copy
from datetime import date

from src.retrieve import annotate as A
from src.retrieve.annotate import digest
from src.retrieve.contracts import EligibilityConfig
from src.retrieve.rerank import overflow_card
from src.retrieve.search import eligible_key

EXPANSION_VERSION = "s8-expansion-2"
POOL_SOURCES = ("pool_remainder", "named_document_remaining")
OVERFLOW_SOURCES = ("named_overflow", "fused_overflow")
SOURCES = POOL_SOURCES + OVERFLOW_SOURCES
TARGET_KINDS = ("missing_source", "missing_provision", "missing_edition")
S7_LISTS = ("ordinary_evidence", "extended_evidence", "mandatory_evidence", "document_text_evidence",
            "context_evidence")


class ExpansionError(RuntimeError):
    """A request outside the segment's own search, over a limit, out of order or without a reason."""


def _kind(result):
    if "rerank_version" in result:
        return "s7", result["retrieval"]
    if "handoff_version" in result:
        return "s5", result
    raise ExpansionError("not an S5 handoff or an S7 rerank result")


def base_digest(result):
    """What an expansion layer is bound to. S5: the handoff. S7: its S5 input and its rankings,
    which S7's own `request_overflow` never changes (it appends separate request records)."""
    kind, s5 = _kind(result)
    if kind == "s5":
        return digest(result)
    return digest({"s5_digest": result["s5_digest"], "searches": result["searches"]})


def _segments(s5):
    for ep in s5.get("endpoints", []):
        if ep.get("absent"):
            continue
        for i, s in enumerate(ep.get("segments", [])):
            yield f"{ep['role']}[{i}]", ep["role"], i, s


def _parse_sid(segment_id):
    role, _, rest = segment_id.partition("[")
    return role, int(rest.rstrip("]"))


def _new_layer(result):
    kind, _ = _kind(result)
    return {"expansion_version": EXPANSION_VERSION, "base_kind": kind, "base_digest": base_digest(result),
            "requests": [], "relationships": {}, "documents": {}}


class Broker:
    def __init__(self, cfg, data, graph, registry, annotate_cfg):
        self.cfg, self.data, self.graph, self.registry, self.acfg = cfg, data, graph, registry, annotate_cfg

    # bounds ----------------------------------------------------------------------------------
    def _used(self, result, layer):
        """{(role, idx): [requested hashes]} over this layer and S7's own overflow requests."""
        out = {}
        for r in (layer or {}).get("requests", []):
            out.setdefault((r["endpoint_role"], r["segment_index"]), []).append(
                [g["text_hash"] for g in r["groups"]])
        if "rerank_version" in result:
            for r in result.get("overflow_requests", []):
                out.setdefault((r["endpoint_role"], r["segment_index"]), []).append(
                    [g["text_hash"] for g in r["groups"]])
        return out

    def _budget(self, result, layer, role, idx, hashes, reason):
        if not isinstance(reason, str) or not reason.strip():
            raise ExpansionError("an expansion request needs a reason")
        hashes = list(dict.fromkeys(hashes))
        if not hashes:
            raise ExpansionError("an expansion request names no group")
        used = self._used(result, layer)
        mine = used.get((role, idx), [])
        if len(mine) >= self.cfg.expansion_max_requests_per_segment:
            raise ExpansionError(f"the segment already used its {self.cfg.expansion_max_requests_per_segment} "
                                 "expansion request(s)")
        if len(hashes) > self.cfg.expansion_max_groups_per_request:
            raise ExpansionError(f"{len(hashes)} groups asked; at most {self.cfg.expansion_max_groups_per_request}")
        total = sum(len(g) for reqs in used.values() for g in reqs)
        if total + len(hashes) > self.cfg.expansion_max_groups_per_question:
            raise ExpansionError(f"{total} additional groups already requested for this question; "
                                 f"{len(hashes)} more exceed {self.cfg.expansion_max_groups_per_question}")
        already = {h for g in mine for h in g}
        dup = [h for h in hashes if h in already]
        if dup:
            raise ExpansionError(f"already requested in this segment: {[h[:12] for h in dup]}")
        return hashes

    @staticmethod
    def _target(target):
        if target is None:
            return None
        if not isinstance(target, dict) or target.get("kind") not in TARGET_KINDS \
                or not isinstance(target.get("detail"), str) or not target["detail"].strip():
            raise ExpansionError(f"a target needs a kind in {TARGET_KINDS} and a detail")
        return {"kind": target["kind"], "detail": target["detail"]}

    # what each segment holds -----------------------------------------------------------------
    def _segment(self, result, segment_id):
        kind, s5 = _kind(result)
        found = next(((r, i, s) for sid, r, i, s in _segments(s5) if sid == segment_id), None)
        if found is None:
            raise ExpansionError(f"no segment {segment_id}")
        role, idx, seg = found
        if seg["status"] not in ("supported", "snapshot_gap") or not seg.get("search_key"):
            raise ExpansionError(f"segment {segment_id} was not searched or supports nothing")
        return kind, s5, role, idx, seg

    def pool_remainder(self, result, segment_id):
        """[(text_hash, source)] in the order the segment ranked them: the pool groups no list of
        the segment holds. S5: fused order, then forced groups; S7: rerank position."""
        kind, s5, role, idx, seg = self._segment(result, segment_id)
        key = seg["search_key"]
        pool = s5["searches"][key]["pool"]
        named = set(s5.get("named_documents", []))
        if kind == "s5":
            from src.generate.evidence import _s5_selection
            items, remaining = _s5_selection(s5, seg, self.cfg)
            listed = {it["card"]["text_hash"] for it in items}
            ndr = {h for hs in remaining.values() for h in hs}
            order = sorted(((c["fused_rank"] if c["origin"] == "fused" else 10 ** 6, i), c) for i, c in enumerate(pool))
            seq = [c["text_hash"] for _, c in order]
        else:
            s7seg = next(s for s in result["segments"]
                         if (s["endpoint_role"], s["segment_index"]) == (role, idx))
            listed = {x["text_hash"] for name in S7_LISTS for x in s7seg.get(name, [])}
            ndr = {h for hs in s7seg.get("named_document_remaining", {}).values() for h in hs}
            seq = [r["text_hash"] for r in result["searches"][key]["ranking"]]
        out = []
        for h in seq:
            if h in listed:
                continue
            src = "named_document_remaining" if h in ndr else "pool_remainder"
            if src == "named_document_remaining" and not any(
                    m["document_id"] in named for c in pool if c["text_hash"] == h for m in c["members"]):
                raise ExpansionError(f"group {h[:12]} is a named-document remainder without a named member")
            out.append((h, src))
        return out

    def opportunities(self, bundle, result=None):
        """Per segment, the groups a caller may ask for, in their upstream order. A list, not a
        decision: nothing is requested here. With `result`, the pool-remainder hashes are listed."""
        out = []
        kind = bundle["inputs"]["kind"]
        for seg in bundle["segments"]:
            ov = seg.get("overflow_available")
            if not ov:
                continue
            pr = None
            if result is not None:
                try:
                    pr = [{"text_hash": h, "source": s} for h, s in self.pool_remainder(result, seg["segment_id"])]
                except ExpansionError:
                    pr = []
            out.append({"segment_id": seg["segment_id"], "status": seg["status"],
                        "available": dict(ov),
                        "pool_unlisted": seg.get("pool_unlisted"),
                        "pool_unlisted_expandable": True,
                        "pool_remainder": pr,
                        "order": "pool remainder first (already ranked, not rescored); overflow only "
                                 "after it, or with a targeted justification (missing source, "
                                 "provision or edition)",
                        "may_support_applicable_rule": seg["status"] == "supported",
                        "sources_allowed": list(SOURCES),
                        "overflow_scored": kind == "s7",
                        "budget": {"max_requests": self.cfg.expansion_max_requests_per_segment,
                                   "max_groups_per_request": self.cfg.expansion_max_groups_per_request,
                                   "max_groups_per_question": self.cfg.expansion_max_groups_per_question,
                                   "status": self.cfg.expansion_status}})
        return out

    def _overflow_order(self, result, layer, segment_id, hashes, target):
        """Overflow only after the segment's pool remainder, unless targeted."""
        if target is not None:
            return
        role, idx = _parse_sid(segment_id)
        asked = {h for g in self._used(result, layer).get((role, idx), []) for h in g} | set(hashes)
        left = [h for h, _ in self.pool_remainder(result, segment_id) if h not in asked]
        if left:
            raise ExpansionError(f"{len(left)} pool-remainder group(s) of {segment_id} come before overflow; "
                                 "request them first, or give a targeted justification")

    # pool remainder (S5 and S7) --------------------------------------------------------------
    def request_pool(self, result, segment_id, text_hashes, reason, layer=None, target=None):
        """Pool-remainder groups of one segment, as they are: never rescored or re-ranked."""
        kind, s5, role, idx, seg = self._segment(result, segment_id)
        layer = copy.deepcopy(layer) if layer else _new_layer(result)
        if layer["base_digest"] != base_digest(result) or layer.get("base_kind") != kind:
            raise ExpansionError("the layer was made for another result")
        target = self._target(target)
        hashes = self._budget(result, layer, role, idx, text_hashes, reason)
        avail = dict(self.pool_remainder(result, segment_id))
        bad = [h for h in hashes if h not in avail]
        if bad:
            raise ExpansionError(f"not pool remainder of {segment_id}: {[h[:12] for h in bad]}")
        key = seg["search_key"]
        pool = {c["text_hash"]: c for c in s5["searches"][key]["pool"]}
        ranking = ({r["text_hash"]: r for r in result["searches"][key]["ranking"]} if kind == "s7" else {})
        named = set(s5.get("named_documents", []))
        doc_text = {}
        for d, hs in ((seg.get("document_text_support") or {}).get("documents") or {}).items():
            for h in hs:
                doc_text.setdefault(h, []).append(int(d))
        cfg = EligibilityConfig(s5["config"]["eligibility"])
        first, last = date.fromisoformat(seg["first"]), date.fromisoformat(seg["last"])
        ctx = A._Ctx(self.graph, self.registry, self.acfg, cfg)
        supporting = set(seg.get("supporting_groups") or [])
        groups = []
        for p, h in enumerate(hashes, 1):
            card = copy.deepcopy(pool[h])
            dt = sorted(doc_text.get(h, [])) if seg["status"] == "snapshot_gap" else []
            role_ = ("applicable_rule" if seg["status"] == "supported" else
                     "named_document_text_only" if dt else "not_supporting")
            sup = h in supporting
            rk = ranking.get(h)
            copied = {"request_position": p, "supports_applicable_rule": sup, "evidence_role": role_,
                      "mandatory": False}
            ann = A._group(ctx, "requested_expansion", card, first, last, copied)
            groups.append({"text_hash": h, "overflow_source": avail[h], "request_position": p,
                           "supports_applicable_rule": sup, "evidence_role": role_,
                           "document_text_support": dt, "scored": False,
                           "rescored": False,
                           "score": copy.deepcopy(rk["score"]) if rk else None,
                           "rerank_position": rk["rerank_position"] if rk else None,
                           "pool_index": next(i for i, c in enumerate(s5["searches"][key]["pool"])
                                              if c["text_hash"] == h),
                           "card": card, "annotation": ann})
        return self._append(layer, role, idx, key, reason, target, hashes, groups, ctx,
                            "pool order as ranked upstream; S7 scores and positions copied, never rescored")

    def _append(self, layer, role, idx, key, reason, target, hashes, groups, ctx, ranking):
        layer["requests"].append({"request_id": len(layer["requests"]) + 1, "endpoint_role": role,
                                  "segment_index": idx, "search_key": key, "reason": reason,
                                  "target": target, "budget_status": self.cfg.expansion_status,
                                  "requested": hashes, "groups": groups, "ranking": ranking})
        layer["relationships"].update(copy.deepcopy(ctx.rels))
        layer["documents"].update(copy.deepcopy(ctx.docs))
        layer["relationships"] = dict(sorted(layer["relationships"].items()))
        layer["documents"] = dict(sorted(layer["documents"].items()))
        return layer

    # S7 overflow -------------------------------------------------------------------------------
    def request_s7(self, run, segment_id, text_hashes, reason, layer=None, target=None):
        """S7 overflow through the existing `RerankRun.request_overflow` (scored), then a fresh S6
        annotation. `layer`: this question's expansion layer, counted against the same limits."""
        role, idx = _parse_sid(segment_id)
        seg = next((s for s in run.result["segments"] if (s["endpoint_role"], s["segment_index"]) == (role, idx)), None)
        if seg is None:
            raise ExpansionError(f"no segment {segment_id}")
        if layer is not None and layer["base_digest"] != base_digest(run.result):
            raise ExpansionError("the layer was made for another result")
        target = self._target(target)
        hashes = self._budget(run.result, layer, role, idx, text_hashes, reason)
        search = run.s5["searches"][seg["search_key"]] if seg.get("search_key") else None
        if search is None:
            raise ExpansionError(f"segment {segment_id} was not searched")
        overflow = {o["text_hash"] for o in search["named_overflow"]} | {o["text_hash"] for o in search["fused_overflow"]}
        bad = [h for h in hashes if h not in overflow]
        if bad:
            raise ExpansionError(f"not overflow of this segment's search: {[h[:12] for h in bad]}")
        self._overflow_order(run.result, layer, segment_id, hashes, target)
        note = f" [targeted: {target['kind']}: {target['detail']}]" if target else ""
        run.request_overflow(role, idx, hashes, f"S8 expansion ({self.cfg.expansion_status} limits): {reason}{note}")
        return run.result, A.annotate(run.result, self.graph, self.registry, self.acfg)

    # S5 overflow -------------------------------------------------------------------------------
    def request_s5(self, s5, segment_id, text_hashes, reason, layer=None, target=None):
        if "handoff_version" not in s5:
            raise ExpansionError("request_s5 takes an S5 handoff")
        kind, _, role, idx, seg = self._segment(s5, segment_id)
        layer = copy.deepcopy(layer) if layer else _new_layer(s5)
        if layer["base_digest"] != base_digest(s5):
            raise ExpansionError("the layer was made for another handoff")
        target = self._target(target)
        hashes = self._budget(s5, layer, role, idx, text_hashes, reason)
        key = seg["search_key"]
        search = s5["searches"][key]
        named = set(s5.get("named_documents", []))
        allowed = {}
        for o in search["named_overflow"]:
            allowed.setdefault(o["text_hash"], ("named_overflow", o))
        for o in search["fused_overflow"]:
            allowed.setdefault(o["text_hash"], ("fused_overflow", o))
        bad = [h for h in hashes if h not in allowed]
        if bad:
            raise ExpansionError(f"not overflow of this segment's search: {[h[:12] for h in bad]}")
        self._overflow_order(s5, layer, segment_id, hashes, target)
        cfg = EligibilityConfig(s5["config"]["eligibility"])
        first, last = date.fromisoformat(seg["first"]), date.fromisoformat(seg["last"])
        elig = self.data.eligible(first, cfg)
        if elig != self.data.eligible(last, cfg) or eligible_key(elig) != key:
            raise ExpansionError("the loaded entries do not give this segment's eligible set")
        ctx = A._Ctx(self.graph, self.registry, self.acfg, cfg)
        groups = []
        for p, h in enumerate(hashes, 1):
            source, rec = allowed[h]
            members = sorted(e for e in elig if self.data.hash_of[e] == h)
            if not members:
                raise ExpansionError(f"group {h[:12]} has no eligible member")
            if source == "named_overflow" and members != sorted(rec["members"]):
                raise ExpansionError(f"group {h[:12]} members differ from S5's record")
            card = overflow_card(self.data, h, members, cfg, first, last, source, rec)
            dt = sorted(d for d in {m["document_id"] for m in card["members"]} & named
                        if all(m["corpus"] == "withdrawn" for m in card["members"] if m["document_id"] == d))
            dt = dt if seg["status"] == "snapshot_gap" else []
            role_ = ("applicable_rule" if seg["status"] == "supported" else
                     "named_document_text_only" if dt else "not_supporting")
            copied = {"request_position": p, "supports_applicable_rule": seg["status"] == "supported",
                      "evidence_role": role_, "mandatory": False}
            ann = A._group(ctx, "requested_overflow", card, first, last, copied)
            groups.append({"text_hash": h, "overflow_source": source, "request_position": p,
                           "supports_applicable_rule": seg["status"] == "supported", "evidence_role": role_,
                           "document_text_support": dt, "scored": False, "rescored": False,
                           "score": None, "rerank_position": None, "pool_index": None,
                           "card": card, "annotation": ann})
        return self._append(layer, role, idx, key, reason, target, hashes, groups, ctx,
                            "request order; not scored, never an ordinary position")
