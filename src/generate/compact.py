"""S8-B: lossless compaction of the S8-A generation input (`COMPACT_VERSION`).

    c = compact(gi)             # smaller JSON object, same information
    gi2 = expand(c)             # exactly the generation input again
    problems = check(c, gi)     # [] when lossless and well formed

The generation input (`generation_input.build`, `s8-generation-input-2`) repeats three things:
identical passage text (the same entry in two segments or comparison sides is two cards), the
same document's metadata on every citation of it, and empty or constant fields. The compact form
stores each once and nothing else changes:

- `passages`: each distinct text once, `P<n>` in order of first use. A card names its passage; the
  card itself, its id, segment, band, role and every citation stay separate.
- `documents`: per document id, the fields that are a property of the document (title, references,
  issue date, page identity, corpus). Compaction refuses if two citations of one id disagree.
- defaults: constant or empty values a source or card may omit (`SOURCE_DEFAULTS`,
  `CARD_DEFAULTS`), and `allowed_citation_ids`, which is exactly the ids present; `expand` puts
  them back. Field order is a property of the version (`CARD_FIELDS`, `SOURCE_FIELDS`,
  `CONSTRAINT_FIELDS`); compaction refuses an input in another layout. `RULE` states all of this
  once, for the prompt, rather than in every instance.

What compaction never does: merge citation identities, segments, comparison sides or records;
drop a card, piece, warning, scope outcome or graph annotation; paraphrase, trim or re-encode
text. Source-specific fields (validity, start dates, pieces, scope, relationship presentations,
unverified relationship ids, documented amendments, source-quality warnings, edition group,
mutability) stay on the source. `task`, `records`, `source_quality` and `constraints` are carried
unchanged.

`check` proves it: `expand(c)` must equal the original exactly (values and key order), and the
compact object must be well formed on its own (each passage used, no duplicate passage, ids
unique, source text only in `passages`). Character savings are measured here; token savings are
measured separately with a tokenizer (S8-B report), since the two are not the same thing.
"""
import copy
import json

from src.retrieve.annotate import digest

COMPACT_VERSION = "s8-compact-2"   # -2 (2026-12-24): carries the source_quality channel of s8-generation-input-2
DOC_FIELDS = ("title", "rbi_ref", "dept_ref", "issue_date", "page_identity", "corpus")
SOURCE_DEFAULTS = {"content_type": "citation_metadata", "start_dates_state": "present", "mutable": False,
                   "scope": {"status": "not_established", "question_comparison": []},
                   "relationship_presentations": [], "relationships_identity_unverified": [],
                   "documented_amendments": [], "source_quality_warnings": [], "edition_group": None}
CARD_DEFAULTS = {"content_type": "source_text", "resolves_requested_reference": False}
# Field order of s8-generation-input-2 (cards and sources as in -1), a property of the version, not of an instance.
CARD_FIELDS = ("card_id", "segment_id", "band", "role", "supports_applicable_rule", "resolves_requested_reference",
               "content_type", "text", "sources")
SOURCE_FIELDS = ("citation_id", "content_type", "document_id", "title", "rbi_ref", "dept_ref", "issue_date",
                 "clause_ref", "corpus", "page_identity", "validity", "start_dates", "start_dates_state",
                 "mutable", "text_as_of", "pieces", "scope", "relationship_presentations",
                 "relationships_identity_unverified", "documented_amendments", "source_quality_warnings",
                 "edition_group")
CONSTRAINT_FIELDS = ("sufficiency_status", "semantic_sufficiency", "partial_answer_possible", "findings",
                     "period_coverage", "comparison", "limitation_codes", "allowed_citation_ids",
                     "refusal_code_candidates", "roles_that_support_applicable_rule",
                     "roles_limited_to_named_document")
CONSTRAINT_FIELDS_DERIVED = ("allowed_citation_ids",)
RULE = ("a card's text is passages[passage]; a source's title, references, issue date, page identity and "
        "corpus are documents[document_id]; an omitted card or source field takes its default; "
        "allowed_citation_ids are every card, citation, piece and record id present")
TOP_ORDER = ("generation_input_version", "bundle_digest", "boundary", "task", "evidence", "records",
             "source_quality", "constraints", "not_built_here")


class CompactError(RuntimeError):
    """The generation input cannot be compacted without loss."""


def _dumps(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def compact(gi):
    if list(gi) != list(TOP_ORDER):
        raise CompactError(f"unexpected generation input keys {list(gi)}")
    passages, by_text, docs = {}, {}, {}
    ev = []
    if tuple(gi["constraints"]) != CONSTRAINT_FIELDS:
        raise CompactError(f"unexpected constraint fields {list(gi['constraints'])}")
    if gi["constraints"]["allowed_citation_ids"] != _allowed(gi["evidence"], gi["records"]):
        raise CompactError("allowed_citation_ids are not exactly the ids present")
    for e in gi["evidence"]:
        if tuple(e) != CARD_FIELDS:
            raise CompactError(f"card {e['card_id']} has another field order")
        t = e["text"]
        if t not in by_text:
            by_text[t] = f"P{len(by_text) + 1}"
            passages[by_text[t]] = t
        out = {}
        for k, v in e.items():
            if k == "text":
                out["passage"] = by_text[t]
            elif k == "sources":
                continue
            elif k in CARD_DEFAULTS and v == CARD_DEFAULTS[k]:
                continue
            else:
                out[k] = copy.deepcopy(v)
        srcs = []
        for s in e["sources"]:
            if tuple(s) != SOURCE_FIELDS:
                raise CompactError(f"{s['citation_id']} has another field order")
            d = str(s["document_id"])
            meta = {k: s[k] for k in DOC_FIELDS}
            if d in docs and docs[d] != meta:
                raise CompactError(f"document {d} has different metadata on {s['citation_id']}")
            docs.setdefault(d, copy.deepcopy(meta))
            srcs.append({k: copy.deepcopy(v) for k, v in s.items()
                         if k not in DOC_FIELDS and not (k in SOURCE_DEFAULTS and v == SOURCE_DEFAULTS[k])})
        out["sources"] = srcs
        ev.append(out)
    return {"compact_version": COMPACT_VERSION, "generation_input_version": gi["generation_input_version"],
            "bundle_digest": gi["bundle_digest"], "generation_input_digest": digest(gi),
            "boundary": gi["boundary"], "task": copy.deepcopy(gi["task"]),
            "passages": passages, "documents": docs, "evidence": ev,
            "records": copy.deepcopy(gi["records"]), "source_quality": copy.deepcopy(gi["source_quality"]),
            "constraints": {k: copy.deepcopy(v) for k, v in gi["constraints"].items()
                            if k not in CONSTRAINT_FIELDS_DERIVED},
            "not_built_here": copy.deepcopy(gi["not_built_here"])}


def _allowed(evidence, records):
    return sorted([e["card_id"] for e in evidence] + [s["citation_id"] for e in evidence for s in e["sources"]]
                  + [p["piece_id"] for e in evidence for s in e["sources"] for p in s["pieces"]]
                  + [r["record_id"] for r in records])


def expand(c):
    ev = []
    for e in c["evidence"]:
        out = {}
        for k in CARD_FIELDS:
            if k == "text":
                out[k] = c["passages"][e["passage"]]
            elif k == "sources":
                srcs = []
                for s in e["sources"]:
                    meta = c["documents"][str(s["document_id"])]
                    srcs.append({f: copy.deepcopy(meta[f] if f in DOC_FIELDS else
                                                  s[f] if f in s else SOURCE_DEFAULTS[f])
                                 for f in SOURCE_FIELDS})
                out[k] = srcs
            else:
                out[k] = copy.deepcopy(e[k] if k in e else CARD_DEFAULTS[k])
        ev.append(out)
    derived = {"allowed_citation_ids": _allowed(ev, c["records"])}
    cons = {k: copy.deepcopy(c["constraints"][k] if k in c["constraints"] else derived[k])
            for k in CONSTRAINT_FIELDS}
    return {"generation_input_version": c["generation_input_version"], "bundle_digest": c["bundle_digest"],
            "boundary": c["boundary"], "task": copy.deepcopy(c["task"]), "evidence": ev,
            "records": copy.deepcopy(c["records"]), "source_quality": copy.deepcopy(c["source_quality"]),
            "constraints": cons,
            "not_built_here": copy.deepcopy(c["not_built_here"])}


def _ordered_equal(a, b):
    """Equal values and equal key order at every level."""
    if isinstance(a, dict) and isinstance(b, dict):
        return list(a) == list(b) and all(_ordered_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_ordered_equal(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def check(c, gi):
    """[] when `c` is a well-formed, lossless compaction of `gi`."""
    bad = []
    if c.get("compact_version") != COMPACT_VERSION:
        bad.append("compact_version")
    try:
        back = expand(c)
    except (KeyError, TypeError) as e:
        return bad + [f"cannot expand: {e!r}"]
    if not _ordered_equal(back, gi):
        for k in TOP_ORDER:
            if not _ordered_equal(back.get(k), gi.get(k)):
                bad.append(f"expansion differs from the generation input in {k}")
        if not any(x.startswith("expansion differs") for x in bad):
            bad.append("expansion differs from the generation input")
    if c.get("generation_input_digest") != digest(gi):
        bad.append("generation_input_digest does not name this generation input")
    used = [e.get("passage") for e in c["evidence"]]
    for p in c["passages"]:
        if p not in used:
            bad.append(f"passage {p} is not used by any card")
    if len(set(c["passages"].values())) != len(c["passages"]):
        bad.append("a passage text is stored twice")
    cards = [e["card_id"] for e in c["evidence"]]
    cits = [s["citation_id"] for e in c["evidence"] for s in e["sources"]]
    if len(set(cards)) != len(cards) or len(set(cits)) != len(cits):
        bad.append("card or citation ids are not unique")
    if "allowed_citation_ids" in c["constraints"]:
        bad.append("allowed_citation_ids are stored, not derived")
    for e in c["evidence"]:
        if not e["sources"]:
            bad.append(f"card {e['card_id']} has no source")
        for s in e["sources"]:
            if str(s["document_id"]) not in c["documents"]:
                bad.append(f"{s['citation_id']} names a document without metadata")
    # Same channels as `evidence_check.check_generation_input`: metadata (titles, clause labels)
    # may coincide with a passage that is only a heading.
    other = _dumps({k: c[k] for k in ("task", "records", "constraints")})
    for p, t in c["passages"].items():
        if len(t.strip()) >= 40 and t.strip()[:200] in other:
            bad.append(f"text of {p} appears outside passages")
    return bad


def sizes(gi, c):
    """Characters of the minified JSON, whole and evidence only. Not tokens."""
    g, k = len(_dumps(gi)), len(_dumps(c))
    return {"generation_input_chars": g, "compact_chars": k, "saving_chars": g - k,
            "saving_share": round((g - k) / g, 4) if g else 0.0,
            "evidence_text_chars": sum(len(e["text"]) for e in gi["evidence"]),
            "distinct_passage_chars": sum(len(t) for t in c["passages"].values()),
            "cards": len(gi["evidence"]), "passages": len(c["passages"])}
