"""S8-B: the compact text a generator reads (`VIEW_VERSION`), made from the authoritative input.

    v = render(gi, labels)          # production candidate: scope labels required
    v = render_control(gi)          # experimental control: keeps the C75 scope loss on purpose
    problems = model_view_check.check(v, gi, labels)

`gi` is an `s8-generation-input-2` object and stays the authority: the bundle, the generation
input and the id map serve the verifier and the trace. The view only changes what a model reads.

**Form.** One row per line; cells are separated by ` | `, atoms by a space. Every string taken from
a source or from the user (question, title, references, clause, quotation) is a JSON string in
double quotes, so a line break, a quote or a separator inside it cannot end the cell. Regulatory
text stands alone, unescaped and unaltered:

    <<<P1 7c1e
    (exact passage)
    P1 7c1e>>>

The key (`7c1e`) is chosen so that it occurs nowhere in the input. A passage can therefore contain
`>>>`, `P1>>>`, a false card line or a chat marker, and still cannot end its own block.

**Merging.** A passage is printed once, under the first card that uses it; a later card names it.
A date equal to the document's issue date is written `issue_date`. The scope label gives the group,
the source's own words for it and the clause; `id_map.statements` keeps the whole sentence. A fact that is equal for
all citations of a document stands on the `document` row; equal within each segment only, on a
`document ... in <segment>` row; otherwise on the citation row. It is never on two levels. Warnings,
passage exclusions and pieces always stay on the citation. Citations, cards, segments and records
are never merged, even with identical text.

**Nothing leaves silently.** `LEDGER` gives every field of the generation input a class. An unknown
field, a `constant` that changed or a `derived` value that cannot be derived raises
`ModelViewError`. `id_map` keeps what the short ids (`L<n>` links, `G<n>` edition groups) stand for,
and each citation's document, units and page identity.

**Revision 2** (`render2`, `VIEW2_VERSION`) corrects two losses of revision 1, which stays as declared:

- `stated_by` gives the source's whole applicability sentence. Revision 1 gave only the group's words,
  so B01 lost "registered under Section 29A of the NHB Act, 1987".
- a `record_document` row names each document that only records name (`record_names.py`).

**Revision 3** (`render3`, `VIEW3_VERSION`) carries two corrections, each from its own versioned side object:

- *scope* (`s8-scope-label-2`): an `applicability` row quotes each statement once and whole; the document or
  citation row names it in `stated_by` and lists the groups included, excluded and partly covered. A group
  that the source limits stands in a `..._part` cell with the limiting words. `applies_to not_stated` gives the
  kind of unknown. Not printed because they follow from printed facts: `qualifier` (it is in the quotation,
  checked here), `caveat`, and an overlap whose basis repeats the listed groups.
- *relationships* (`s8-relation-label-1`): a row starts with its type and names the later and the earlier
  circular; a `replacement_evidence` row says what the supplied records establish. `role`, `both_resolved` and
  the endpoint check follow from `pair_identity` and its basis (checked by `relation_label.check`).

`render3(..., relations=None)` gives the scope correction alone, for comparison only.
"""
import hashlib
import json
import re

from src.generate.evidence import BOUNDARY
from src.generate.record_names import RECORD_NAMES_VERSION, wanted
from src.generate.scope_label import SCOPE_LABEL_VERSION
from src.generate.relation_label import RELATION_LABEL_VERSION
from src.generate.relation_label import check as check_relations
from src.generate.scope_label import SCOPE_LABEL2_VERSION, check2
from src.generate.scope_label import check as check_labels
from src.generate.scope_v1 import OVERLAP
from src.retrieve.annotate import digest

VIEW_VERSION = "s8-model-view-1"
VIEW2_VERSION = "s8-model-view-2"
VIEW3_VERSION = "s8-model-view-3"
VIEW3_SCOPE_ONLY = "s8-model-view-3-scope-only"
CONTROL_VERSION = "s8-model-view-1-control-c75"
CONTROL_PURPOSE = ("experimental control only, not eligible for production: it keeps the scope-information loss of "
                   "s8-generation-input-2 (C75), so that the effect of the layout can be separated from the effect of "
                   "the scope label")
INPUT_VERSION = "s8-generation-input-2"

LEDGER_CLASSES = {
    "shown": "printed with each item it belongs to",
    "merged": "printed once for all the items that share it",
    "mapped": "printed as a short id; the id map gives the original",
    "derived": "not printed: follows from printed facts; the derivation is checked before rendering",
    "default": "printed only when it differs from the value the layout states",
    "constant": "not printed: one fixed value, checked; a rule in the instructions states what it means",
    "trace": "not printed: serves the trace or the verifier, not the answer"}


def _led(cls, prefix, names):
    return {prefix + n: cls for n in names.split()}


LEDGER = {
    **_led("trace", "", "generation_input_version bundle_digest not_built_here[]"), **_led("constant", "", "boundary"),
    **_led("constant", "task.", "question.content_type"), **_led("shown", "task.", "question.text intent date_source date_limits[]"),
    **_led("default", "task.", "intent_candidates[] named_documents[] named_paragraphs[].* wants_official_link"),
    **_led("shown", "task.institutions[].", "category detail polarity"),
    **_led("shown", "task.endpoints[].", "role requested.start requested.end requested.granularity"),
    **_led("default", "task.endpoints[].", "absent provenance.* snapshot_bound detail"),
    **_led("shown", "task.segments[].", "segment_id first last status applicable_rule_support"),
    **_led("default", "task.segments[].", "verified_for_requested_date"),
    **_led("shown", "task.compare.", "anchor"), **_led("default", "task.compare.", "*"),
    **_led("shown", "evidence[].", "card_id segment_id role"), **_led("merged", "evidence[].", "text"),
    **_led("trace", "evidence[].", "band"), **_led("derived", "evidence[].", "supports_applicable_rule"),
    **_led("default", "evidence[].", "resolves_requested_reference"), **_led("constant", "evidence[].", "content_type"),
    **_led("shown", "evidence[].sources[].", "citation_id document_id clause_ref source_quality_warnings[]"),
    **_led("constant", "evidence[].sources[].", "content_type"),
    **_led("merged", "evidence[].sources[].", "title rbi_ref dept_ref issue_date corpus validity.valid_from validity.valid_until "
           "start_dates[].effective_from start_dates[].start_date_state scope.status scope.question_comparison[].question_category "
           "scope.question_comparison[].outcome relationship_presentations[][]"),
    **_led("default", "evidence[].sources[].", "validity.config mutable text_as_of[] pieces[].piece_id pieces[].text_span[]"),
    **_led("derived", "evidence[].sources[].", "start_dates_state start_dates[].established"),
    **_led("mapped", "evidence[].sources[].", "page_identity[] start_dates[].unit_id relationships_identity_unverified[] "
           "documented_amendments[] edition_group"),
    **_led("shown", "records[].", "record_id document_id identities.superseding identities.superseded identities.superseded_identity "
           "identities.both_resolved evidence_kind pair_identity_verified superseded_endpoint_check per_endpoint[].endpoint_role "
           "per_endpoint[].relative_to_segment per_endpoint[].presentation"),
    **_led("merged", "records[].", "role segment_id withdrawn_on"), **_led("derived", "records[].", "kind"),
    **_led("mapped", "records[].", "relationship_id"),
    **_led("shown", "source_quality[].", "registry_id issue_type status status_note affected_source.document_id "
           "affected_source.clause_ref affected_source.provision affected_source.span affected_source.span_note "
           "affected_source.rest_of_document affected_citations[].citation_id description supporting_evidence[].document_id "
           "supporting_evidence[].quote supporting_evidence[].role supporting_evidence[].instrument version_restriction.applies "
           "interpretation.disclose interpretation.never[] interpretation.prefer interpretation.supplies_no_answer applies_to"),
    **_led("trace", "source_quality[].", "registry_version content_type affected_source.title affected_source.rbi_ref "
           "affected_source.dept_ref affected_source.issue_date affected_source.url affected_source.unit_ids[] "
           "affected_source.chunk_id affected_citations[].document_id affected_citations[].matched_units[] "
           "supporting_evidence[].content_type supporting_evidence[].unit_id supporting_evidence[].raw_link.* "
           "supporting_evidence[].instrument_unit_id version_restriction.document_mutable version_restriction.text_as_of "
           "interpretation.silently_correct affects.* provenance.*"),
    **_led("shown", "constraints.", "sufficiency_status partial_answer_possible limitation_codes[] refusal_code_candidates[]"),
    **_led("constant", "constraints.", "semantic_sufficiency roles_that_support_applicable_rule[] roles_limited_to_named_document[]"),
    **_led("derived", "constraints.", "allowed_citation_ids[]"),
    **_led("merged", "constraints.findings[].", "code severity"),
    **_led("shown", "constraints.findings[].", "scope cards[] records[] document_id para candidates.* candidates[]"),
    **_led("default", "constraints.findings[].", "refusal_code_candidate partial_answer_possible"),
    **_led("trace", "constraints.findings[].", "resolvable_by_retrieval"),
    **_led("shown", "constraints.period_coverage[].", "endpoint_role days days_by_structural_status.* coverage absent"),
    **_led("derived", "constraints.period_coverage[].", "requested.start requested.end requested.granularity segments"),
    **_led("constant", "constraints.period_coverage[].", "note"),
    **_led("shown", "constraints.comparison.", "state sides.* documents[]"), **_led("derived", "constraints.comparison.", "anchor"),
    **_led("default", "constraints.comparison.", "detail"),
}
# Revision 3 shows the relationship label in place of these fields; `relation_label.check` ties the two together.
LEDGER3_CHANGES = {
    **_led("derived", "records[].", "role identities.both_resolved superseded_endpoint_check pair_identity_verified"),
    **_led("mapped", "records[].", "evidence_kind identities.superseding identities.superseded"),
    **_led("default", "records[].", "per_endpoint[].endpoint_role per_endpoint[].relative_to_segment per_endpoint[].presentation")}
_OPAQUE = tuple(k[:-2] for k in LEDGER if k.endswith(".*"))

COVERAGE_NOTE = "days with supporting evidence of the segment's kind; not a claim that the evidence answers the question"
COMPARISON_DETAIL = "old and new values must each come from their own side's evidence"      # rule 6
KIND = {"excluded_legal_end": "legal_end", "excluded_not_yet": "not_yet", "excluded_start_unknown": "start_unknown",
        "unavailable_historical_content": "text_unavailable"}
LABEL_KEYS = ("applies_to", "stated_by", "exception_not_located", "qualifier", "mentions", "unsettled_because",
              "overlap", "caveat", "passage_excludes", "excludes_only_part")
PLAIN = re.compile(r"[A-Za-z0-9_.:\[\]()/&'-]+")
RESERVED = ("null", "true", "false")


class ModelViewError(RuntimeError):
    """The input cannot be rendered without losing or inventing something."""


def _need(cond, why):
    if not cond:
        raise ModelViewError(why)


def _dumps(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def _atom(v):
    if isinstance(v, _Raw):
        return str(v)
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str) and PLAIN.fullmatch(v) and v not in RESERVED and not v.isdigit():
        return v
    return _dumps(v)


def _row(*cells):
    return " | ".join(" ".join(_atom(a) for a in c) for c in cells if c)


class _Raw(str):
    """An atom that is already encoded."""


def _q(s):
    """A string copied from a source or the user: always a JSON string, never a bare word."""
    return None if s is None else _Raw(_dumps(s))


def unlisted(gi):
    """Paths of the generation input that `LEDGER` does not know."""
    bad = set()

    def walk(o, p):
        if p in _OPAQUE:
            return
        if isinstance(o, dict) and o:
            for k, v in o.items():
                walk(v, f"{p}.{k}" if p else k)
        elif isinstance(o, list) and o:
            for v in o:
                walk(v, p + "[]")
        elif isinstance(o, (dict, list)) or o is None:
            if p not in LEDGER and not any(k.startswith((p + ".", p + "[]")) for k in LEDGER):
                bad.add(p)
        elif p not in LEDGER and p.rsplit(".", 1)[0] + ".*" not in LEDGER:
            bad.add(p)
    walk(gi, "")
    return sorted(bad)


def _key(gi):
    """Four hex characters that occur nowhere in the input, so no passage can close its own block."""
    blob, seed = _dumps(gi), digest({k: v for k, v in gi.items() if k != "bundle_digest"})
    for i in range(100000):
        k = hashlib.sha256(f"{seed}:{i}".encode()).hexdigest()[:4]
        if k not in blob:
            return k
    raise ModelViewError("no free passage key")


class _Ids(dict):
    """Short ids in order of first use."""

    def __init__(self, letter):
        super().__init__()
        self.letter = letter

    def of(self, name):
        return self.setdefault(name, f"{self.letter}{len(self) + 1}")


def _category(c):
    return c["category"] if c["detail"] is None else f"{c['category']}({c['detail']})"


def _day(d, s):
    return "issue_date" if d is not None and d == s["issue_date"] else d


def _start(s):
    if s["start_dates"] is None:
        _need(s["start_dates_state"] == "unknown", f"{s['citation_id']}: start dates state")
        return [["start", "unknown"]]
    _need(s["start_dates_state"] == "present" and s["start_dates"], f"{s['citation_id']}: start dates state")
    out = []
    for u in s["start_dates"]:
        _need(u["established"] == (u["start_date_state"] == "established"), f"{s['citation_id']}: established flag")
        out.append([_day(u["effective_from"], s)] + (["established"] if u["established"] else ["not_established", u["start_date_state"]]))
    if all(x == out[0] for x in out):
        return [["start", *out[0]]]
    return [["start", u["unit_id"], *x] for u, x in zip(s["start_dates"], out)]


def _shared(s, lb, links, groups, whole=False, sids=None):
    """The facts of one citation that may be printed once for several: name -> cells."""
    v, sc = s["validity"], s["scope"]
    text = [["mutable", s["mutable"]]] if s["mutable"] is not False else []
    if s["text_as_of"] is None:
        text.append(["text_as_of", None])
    elif s["text_as_of"] != [s["issue_date"]]:
        text.append(["text_as_of", *(s["text_as_of"] or ["none_recorded"])])
    by = {}
    for role, how in s["relationship_presentations"]:
        by.setdefault(how, []).append(role)
    out = {
        "validity": [["valid_from", _day(v["valid_from"], s), "valid_until", v["valid_until"]]]
        + ([["validity_basis", v["config"]]] if v["config"] != "dates_and_graph" else []),
        "text": text, "start": _start(s),
        "scope": [["scope", sc["status"], *(x for c in sc["question_comparison"] for x in (c["question_category"], c["outcome"]))]],
        "relationships": [["relationship", how, *roles] for how, roles in by.items()],
        "unverified": [["unverified_links", *(links.of(x) for x in s["relationships_identity_unverified"])]]
        if s["relationships_identity_unverified"] else [],
        "amendments": [["documented_amendments", *(links.of(x) for x in s["documented_amendments"])]]
        if s["documented_amendments"] else [],
        "edition": [["edition_group", groups.of(s["edition_group"])]] if s["edition_group"] is not None else []}
    if lb is not None:
        out["applies"], out["overlap"] = _label_cells(lb, whole) if sids is None else _label_cells3(lb, sids)
    return out


def _statement_ids(lab):
    """One id for each distinct applicability statement: the chunk it starts in, numbered if two start in one."""
    out, per = {}, {}
    for lb in lab.values():
        st = lb["statement"]
        if st and (st["chunk_id"], st["quote"]) not in out:
            n = per[st["chunk_id"]] = per.get(st["chunk_id"], 0) + 1
            out[(st["chunk_id"], st["quote"])] = st["chunk_id"] + (f"/{n}" if n > 1 else "")
    return out


def _group_cells(name, groups):
    atom = lambda g: _q(g["raw"]) if g["category"] == "other" else _category(g)
    whole = [atom(g) for g in groups if not g["narrowed_by"]]
    return ([[name, *whole]] if whole else []) + [[name + "_part", atom(g), _q(g["narrowed_by"])] for g in groups if g["narrowed_by"]]


def _label_cells3(lb, sids):
    if lb["state"] in ("stated", "stated_with_passage_exclusion"):
        cells = _group_cells("applies_to", lb["stated_categories"])
    elif lb["state"] == "unsettled":
        cells = [["applies_to", "unsettled"], *_group_cells("mentions", lb["mentioned_categories"])]
    else:
        cells = [["applies_to", "not_stated", lb["absence"]]]
    cells += _group_cells("does_not_apply_to", lb["excluded"]) + _group_cells("partly_applies_to", lb["partly"])
    if lb["limited_to"]:
        cells.append(["limited_to", _q(lb["limited_to"])])
    if lb["ambiguity"]:
        cells.append(["unsettled_because", *map(_q, lb["ambiguity"])])
    if lb["exceptions_not_located"]:
        cells.append(["exception_not_located", *map(_q, lb["exceptions_not_located"])])
    if lb["statement"]:
        quote = re.sub(r"\s+", " ", lb["statement"]["quote"]).lower()
        _need(all(x in quote for x in lb["qualifiers"]), "a qualifier is not in the quotation")
        cells.append(["stated_by", sids[(lb["statement"]["chunk_id"], lb["statement"]["quote"])]])
    return cells, [["overlap", _category({"category": c["question_category"], "detail": c.get("question_detail")}), _q(c["basis"])]
                   for c in lb["comparison"] if c["outcome"] == "overlap_not_established" and c["basis"] in OVERLAP.values()]


def _label_cells(lb, whole=False):
    cells = [["applies_to", *([_category(c) for c in lb["stated_categories"]] or
                              ["unsettled" if lb["state"] == "unsettled" else "not_stated"])]]
    if lb["mentioned_categories"]:
        cells.append(["mentions", *(_category(c) for c in lb["mentioned_categories"])])
    if lb["ambiguity"]:
        cells.append(["unsettled_because", *map(_q, lb["ambiguity"])])
    if lb["statement"]:
        cells.append(["stated_by", lb["statement"]["chunk_id"], _q(lb["statement"]["quote"])] if whole else
                     ["stated_by", lb["statement"]["chunk_id"],
                      *(_q(c["raw"]) for c in lb["stated_categories"] + lb["mentioned_categories"])])
    if lb["exceptions_not_located"]:
        cells.append(["exception_not_located", *map(_q, lb["exceptions_not_located"])])
    if lb["qualifiers"]:
        cells.append(["qualifier", *map(_q, lb["qualifiers"])])
    over = []
    for c in lb["comparison"]:
        if c["outcome"] == "overlap_not_established":
            over.append(["overlap", _category({"category": c["question_category"], "detail": c.get("question_detail")}), _q(c["basis"])])
        if c.get("caveat"):
            over.append(["caveat", c["question_category"], _q(c["caveat"])])
    return cells, over


def _exclusion_cells(lb):
    ex = (lb or {}).get("passage_exclusion")
    if not ex:
        return []
    return [["passage_excludes", _q(ex["quote"]), *(_category(c) for c in ex["categories"])]] + \
           ([["excludes_only_part", _q(ex["subset_qualifier"])]] if ex["subset_qualifier"] else [])


def _task_rows(t):
    _need(t["question"]["content_type"] == "user_question", "question content type")
    rows = [_row(["task.question", _q(t["question"]["text"])])]
    rows.append(_row(
        ["task"], ["intent", t["intent"]],
        ["intent_candidates", *t["intent_candidates"]] if t["intent_candidates"] != [t["intent"]] else None,
        ["date_source", t["date_source"]], ["date_limits", *t["date_limits"]] if t["date_limits"] else None,
        *(["institution", i["category"], *([i["detail"]] if i["detail"] is not None else []), i["polarity"]] for i in t["institutions"]),
        ["named_documents", *t["named_documents"]] if t["named_documents"] else None,
        *(["named_paragraph", p] for p in t["named_paragraphs"]),
        ["wants_official_link", True] if t["wants_official_link"] else None))
    for e in t["endpoints"]:
        r = e["requested"]
        rows.append(_row(
            ["endpoint", e["role"]], ["requested", r["start"], r["end"], r["granularity"]] if r else ["requested", None],
            ["absent", e["absent"]] if e["absent"] is not None else None,
            ["provenance", e["provenance"]] if e["provenance"] != {"date_source": t["date_source"]} else None,
            ["snapshot_bound", e["snapshot_bound"]] if e["snapshot_bound"] is not False else None,
            ["detail", _q(e["detail"])] if e["detail"] is not None else None))
    for s in t["segments"]:
        rows.append(_row(["segment", s["segment_id"], s["first"], s["last"]], ["status", s["status"]],
                         ["applicable_rule_support", s["applicable_rule_support"]],
                         ["verified_for_requested_date", s["verified_for_requested_date"]]
                         if s["verified_for_requested_date"] is not None else None))
    c = t["compare"]
    if c is not None:
        ends = {e["role"]: e["requested"] for e in t["endpoints"]}
        same = {"from_period": ends.get("compare_from"), "to_period": ends.get("compare_to")}
        rows.append(_row(["compare", c["anchor"]], *(
            [k, v] for k, v in c.items()
            if k != "anchor" and (v != same[k] if k in same else v is not None and v is not False))))
    return rows


def _constraint_rows(gi):
    c, t = gi["constraints"], gi["task"]
    _need(c["semantic_sufficiency"] == "not_assessed", "semantic sufficiency")
    _need(c["roles_that_support_applicable_rule"] == ["applicable_rule_evidence"]
          and c["roles_limited_to_named_document"] == ["document_specific_evidence"], "role rules")
    rows = [_row(["constraints"], ["sufficiency_status", c["sufficiency_status"]],
                 ["partial_answer_possible", c["partial_answer_possible"]],
                 ["refusal_code_candidates", *c["refusal_code_candidates"]], ["limitation_codes", *c["limitation_codes"]])]
    ends = {e["role"]: e["requested"] for e in t["endpoints"]}
    for p in c["period_coverage"]:
        if "absent" in p:
            rows.append(_row(["coverage", p["endpoint_role"], p["coverage"]], ["absent", p["absent"]]))
            continue
        n = sum(s["segment_id"].startswith(p["endpoint_role"] + "[") for s in t["segments"])
        _need(p["requested"] == ends.get(p["endpoint_role"]) and p["segments"] == n and p["note"] == COVERAGE_NOTE, "period coverage")
        rows.append(_row(["coverage", p["endpoint_role"], p["coverage"]], ["days", p["days"]],
                         *([k, v] for k, v in p["days_by_structural_status"].items())))
    k = c["comparison"]
    if k is not None:
        _need(k["anchor"] == (t["compare"] or {}).get("anchor"), "comparison anchor")
        rows.append(_row(["comparison", k["state"]], *([a, b] for a, b in k.get("sides", {}).items()),
                         ["documents", *k["documents"]] if "documents" in k else None,
                         ["detail", _q(k["detail"])] if k["detail"] != COMPARISON_DETAIL else None))
    by = {}
    for f in c["findings"]:
        by.setdefault((f["code"], f["severity"], f["refusal_code_candidate"], f["partial_answer_possible"]), []).append(f)
    for (code, sev, ref, part), fs in by.items():
        cells = []
        for f in fs:
            x = [f["scope"]]
            for n in ("cards", "records"):
                if n in f:
                    x += [n, *f[n]]
            rest = {n: f[n] for n in ("document_id", "para", "candidates") if n in f}
            cells.append(x + ([rest] if rest else []))
        rows.append(_row(["finding", code, sev], ["refusal_code_candidate", ref] if ref is not None else None,
                         ["partial_answer_possible", part] if part is not True else None, *cells))
    return rows


def _record_rows(records, links):
    rows, by = [], {}
    for r in records:
        if "relationship_id" in r:
            i = r["identities"]
            rows.append(_row(
                ["relationship", r["record_id"]], ["role", r["role"]], ["pair_identity_verified", r["pair_identity_verified"]],
                ["superseding", i["superseding"]], ["superseded", i["superseded"], i["superseded_identity"]],
                ["both_resolved", i["both_resolved"]], ["evidence_kind", r["evidence_kind"]],
                ["superseded_endpoint_check", r["superseded_endpoint_check"]], ["link", links.of(r["relationship_id"])],
                *(["at", p["endpoint_role"], p["relative_to_segment"], p["presentation"]] for p in r["per_endpoint"])))
        elif "withdrawn_on" in r:
            by.setdefault(("withdrawal", r["role"], r["withdrawn_on"]), []).append(r)
        else:
            _need(KIND.get(r["role"]) == r["kind"], f"{r['record_id']}: role {r['role']} with kind {r['kind']}")
            by.setdefault(("excluded", r["role"], r["segment_id"]), []).append(r)
    for (head, role, x), rs in by.items():
        rows.append(_row([head, x], ["role", role], [_Raw(f"{r['record_id']}={r['document_id']}") for r in rs]))
    return rows


def _relation_rows(records, R, links):
    rows = []
    for r in records:
        if "relationship_id" not in r:
            continue
        x = R["records"][r["record_id"]]
        new, old = ("later_document", "earlier_document") if x["order"] == "acting_is_later" else ("acting_document", "affected_document")
        ok, a, z, d = x["pair_identity"] == "verified", x["acting"], x["affected"], x["date"]
        periods = [["at", p["endpoint_role"], p["relative_to_segment"], p["presentation"]] for p in r["per_endpoint"]]
        rows.append(_row(
            ["relationship", r["record_id"], x["type"]], [new, a["document_id"], _q(a["reference"]), a["issue_date"]],
            [old, z["document_id"] if ok else None, _q(z["reference"]), z["issue_date"]],
            ["order", x["order"]] if x["order"] != "acting_is_later" else None,
            ["pair_identity", x["pair_identity"], x["identity_basis"], *([] if ok or z["document_id"] is None else ["page_number", z["document_id"]])],
            ["establishes_direct_replacement", x["establishes_direct_replacement"]],
            ["dated", d["day"], *([d["basis"], "established" if d["established"] else "not_established"] if d["day"] else [])],
            ["statement_kind", x["statement_kind"]] if x["statement_kind"] != "direct_statement" else None,
            ["link", links.of(r["relationship_id"])],
            *([] if periods == [["at", "undated", "no_requested_date", "no_requested_date"]] else periods)))
    for x in R["assessments"]:
        rows.append(_row(
            ["replacement_evidence", _q(x["about"]) if isinstance(x["about"], str) else x["about"]], ["direct_replacement", x["direct_replacement"], *x["stated_by"]],
            *([t, *rs] for t, rs in x["other_records"].items()),
            ["pair_not_identified", *x["pair_not_identified"]] if x["pair_not_identified"] else None,
            ["withdrawal_names_no_replacement", *x["withdrawn"]] if x["withdrawn"] else None))
    return rows


def _disclosure(q):
    a = q["affected_source"]
    return {"registry_id": q["registry_id"], "affected_citations": [x["citation_id"] for x in q["affected_citations"]],
            "document_id": a["document_id"],
            **{k: a[k] for k in ("provision", "clause_ref", "span", "span_note", "rest_of_document") if a[k] is not None},
            **{k: q[k] for k in ("issue_type", "status", "status_note", "description")},
            "supporting_evidence": [{k: e[k] for k in ("role", "document_id", "instrument", "quote") if k in e}
                                    for e in q["supporting_evidence"]],
            "version_restriction": q["version_restriction"]["applies"],
            **{k: q["interpretation"][k] for k in ("disclose", "never", "prefer", "supplies_no_answer") if k in q["interpretation"]},
            "applies_to": q["applies_to"]}


def _render(gi, labels, names=None, third=False, relations=None):
    _need(gi.get("generation_input_version") == INPUT_VERSION, f"generation input {gi.get('generation_input_version')!r}")
    bad = unlisted(gi)
    _need(not bad, f"fields the ledger does not know: {bad}")
    _need(gi["boundary"] == BOUNDARY, "the boundary statement changed")
    key, links, groups = _key(gi), _Ids("L"), _Ids("G")
    lab = labels["labels"] if labels else {}
    cits = [(e, s) for e in gi["evidence"] for s in e["sources"]]
    sids = _statement_ids(lab) if third else None
    shared = {s["citation_id"]: _shared(s, lab.get(s["citation_id"]), links, groups, names is not None, sids) for _, s in cits}

    # where each shared fact goes: the document, the document within a segment, or the citation
    docs = {}
    for e, s in cits:
        docs.setdefault(s["document_id"], []).append((e["segment_id"], s))
    on_doc, on_seg, on_cit = {}, {}, {s["citation_id"]: [] for _, s in cits}
    for d, xs in docs.items():
        for name in shared[xs[0][1]["citation_id"]]:
            val = [(seg, s["citation_id"], shared[s["citation_id"]][name]) for seg, s in xs]
            segs = {}
            for seg, _, v in val:
                segs.setdefault(seg, []).append(v)
            if all(v == val[0][2] for _, _, v in val):
                on_doc.setdefault(d, []).extend(val[0][2])
            elif all(v == vs[0] for vs in segs.values() for v in vs):
                for seg, vs in segs.items():
                    on_seg.setdefault((d, seg), []).extend(vs[0])
            else:
                for _, c, v in val:
                    on_cit[c].extend(v)

    rows = _task_rows(gi["task"]) + _constraint_rows(gi)
    for d, xs in docs.items():
        s = xs[0][1]
        meta = [[x[k] for k in ("title", "rbi_ref", "dept_ref", "issue_date", "corpus", "page_identity")] for _, x in xs]
        _need(all(m == meta[0] for m in meta), f"document {d} has different metadata on two citations")
        rows.append(_row(["document", d], ["title", _q(s["title"])], ["refs", _q(s["rbi_ref"]), _q(s["dept_ref"])],
                         ["issued", s["issue_date"]], ["corpus", s["corpus"]], *on_doc.get(d, [])))
        rows += [_row(["document", d, "in", seg], *cells) for (x, seg), cells in on_seg.items() if x == d and cells]

    if third:
        reach = {sids[(st["chunk_id"], st["quote"])]: st["reach"] for lb in lab.values() for st in [lb["statement"]] if st}
        rows += [_row(["applicability", i], ["covers", "only_the_directions_reprinted_there"] if reach[i] != "document" else None, [_q(quote)])
                 for (_, quote), i in sids.items()]

    passages, cmap = {}, {}
    for e in gi["evidence"]:
        _need(e["content_type"] == "source_text", f"{e['card_id']} content type")
        _need(e["supports_applicable_rule"] == (e["role"] == "applicable_rule_evidence"), f"{e['card_id']}: support does not follow from role")
        new = e["text"] not in passages
        p = passages.setdefault(e["text"], f"P{len(passages) + 1}")
        rows.append(_row(["card", e["card_id"], e["segment_id"]], ["role", e["role"]], None if new else ["passage", p],
                         ["resolves_requested_reference", True] if e["resolves_requested_reference"] else None))
        for s in e["sources"]:
            c = s["citation_id"]
            _need(s["content_type"] == "citation_metadata", f"{c} content type")
            whole = [{"piece_id": f"{c}:p1", "text_span": [0, len(e["text"])]}]
            rows.append(_row([c, "document", s["document_id"]], ["clause", _q(s["clause_ref"])], *on_cit[c],
                             *_exclusion_cells(lab.get(c)),
                             ["source_quality_warnings", *s["source_quality_warnings"]] if s["source_quality_warnings"] else None,
                             *(["piece", x["piece_id"], *x["text_span"]] for x in (s["pieces"] if s["pieces"] != whole else []))))
            cmap[c] = {"document_id": s["document_id"], "page_identity": s["page_identity"], "passage": p,
                       "unit_ids": None if s["start_dates"] is None else [u["unit_id"] for u in s["start_dates"]]}
        if new:
            rows.append(f"<<<{p} {key}\n{e['text']}\n{p} {key}>>>")
    rows += [_row(["record_document", int(d)], *([["title", _q(n["title"])], ["refs", _q(n["rbi_ref"]), _q(n["dept_ref"])],
                                                  ["issued", n["issue_date"]]] if n["state"] == "held" else [[n["state"]]]))
             for d, n in (names or {}).items()]
    if relations is not None:
        rows += _relation_rows(gi["records"], relations, links)
    rows += _record_rows([r for r in gi["records"] if relations is None or "relationship_id" not in r], links)
    rows += [_row(["source_quality", _disclosure(q)]) for q in gi["source_quality"]]
    ids = [e["card_id"] for e in gi["evidence"]] + list(cmap) + [p["piece_id"] for _, s in cits for p in s["pieces"]] + \
          [r["record_id"] for r in gi["records"]]
    _need(gi["constraints"]["allowed_citation_ids"] == sorted(ids), "allowed_citation_ids are not exactly the ids present")
    return {"key": key, "text": "\n".join(rows),
            "id_map": {"links": {v: k for k, v in links.items()}, "edition_groups": {v: k for k, v in groups.items()},
                       "citations": cmap,
                       "statements": {lb["statement"]["chunk_id"]: {k: lb["statement"][k] for k in ("clause_ref", "quote")}
                                      for lb in lab.values() if lb["statement"]} if not third else
                       {sids[(st["chunk_id"], st["quote"])]: dict(st) for lb in lab.values() for st in [lb["statement"]] if st}},
            "generation_input_digest": digest(gi), "bundle_digest": gi["bundle_digest"]}


def render(gi, labels):
    """The production candidate. Refuses to run without a scope label for every citation."""
    _need(isinstance(labels, dict) and "labels" in labels, "a production view needs scope labels (C75)")
    bad = check_labels(labels, gi)
    _need(not bad, f"scope labels: {bad[:3]}")
    return {"view_version": VIEW_VERSION, "production_eligible": True, "purpose": "model-facing input",
            "scope_label_version": SCOPE_LABEL_VERSION, **_render(gi, labels)}


def render2(gi, labels, names):
    """Revision 2 of the production candidate: whole applicability sentences and record names."""
    _need(isinstance(names, dict) and names.get("record_names_version") == RECORD_NAMES_VERSION
          and list(names["names"]) == [str(d) for d in wanted(gi)], "revision 2 needs the names of exactly this input's record documents")
    bad = check_labels(labels, gi)
    _need(not bad, f"scope labels: {bad[:3]}")
    return {"view_version": VIEW2_VERSION, "production_eligible": True, "purpose": "model-facing input",
            "scope_label_version": SCOPE_LABEL_VERSION, "record_names_version": RECORD_NAMES_VERSION,
            **_render(gi, labels, names["names"])}


def render3(gi, labels, relations, names):
    """Revision 3 of the production candidate. `relations=None`: the scope correction alone, for comparison only."""
    _need(isinstance(names, dict) and names.get("record_names_version") == RECORD_NAMES_VERSION
          and list(names["names"]) == [str(d) for d in wanted(gi)], "revision 3 needs the names of exactly this input's record documents")
    _need(isinstance(labels, dict) and "labels" in labels, "revision 3 needs scope labels of revision 2")
    bad = check2(labels, gi) if labels.get("scope_label_version") == SCOPE_LABEL2_VERSION else ["scope labels of another revision"]
    bad += check_relations(relations, gi) if relations is not None else []
    _need(not bad, f"labels: {bad[:3]}")
    return {"view_version": VIEW3_VERSION if relations is not None else VIEW3_SCOPE_ONLY, "production_eligible": relations is not None,
            "purpose": "model-facing input" if relations is not None else "comparison only: the scope correction without the relationship correction",
            "scope_label_version": SCOPE_LABEL2_VERSION, "record_names_version": RECORD_NAMES_VERSION,
            "relation_label_version": RELATION_LABEL_VERSION if relations is not None else None,
            **_render(gi, labels, names["names"], third=True, relations=relations)}


def render_control(gi):
    """The compact layout with the original scope-information loss. Experiments only."""
    return {"view_version": CONTROL_VERSION, "production_eligible": False, "purpose": CONTROL_PURPOSE,
            "scope_label_version": None, **_render(gi, None)}
