"""S8-B: does the compact text still say everything? An independent reader of `model_view`.

    problems = check(view, gi, labels)     # labels only for the corrected view
    problems = check(view, gi, labels, names)   # revision 2
    problems = check(view, gi, labels, names, relations)   # revision 3

`read` turns the TEXT back into facts with its own parser; `expected` takes the same facts straight
from the generation input and the scope labels. They must be equal. Nothing here calls the
renderer, so an omission there shows as a difference here rather than being repeated.

It proves that the information is present and correctly attached. It does not prove that a model
uses it.

**It is one of four layers** (`evidence_validation.py`). It compares the text with the generation input. It
cannot see a fact that was lost before the bundle was built: it passed B01 while 12952's applicability
statement was missing (C78, C79).
"""
import json
import re

from src.generate import model_view as V       # version identifiers and the ledger's constants only
from src.generate.relation_label import check as check_relations
from src.generate.scope_label import check as check_labels
from src.generate.scope_label import check2
from src.generate.scope_v1 import OVERLAP
from src.retrieve.annotate import digest

_OPEN = re.compile(r"<<<(P\d+) (\S+)")
_DEC = json.JSONDecoder()


def _atoms(cell):
    out, i = [], 0
    while i < len(cell):
        if cell[i] == " ":
            i += 1
            continue
        if cell[i] in '"{[':
            v, i = _DEC.raw_decode(cell, i)
            out.append(v)
            continue
        j = cell.find(" ", i)
        j = len(cell) if j < 0 else j
        w = cell[i:j]
        out.append({"null": None, "true": True, "false": False}[w] if w in ("null", "true", "false") else
                   int(w) if w.isdigit() else w)
        i = j
    return out


def _cells(line):
    """Cells of one row; separators inside JSON strings do not count."""
    out, start, i, instr = [], 0, 0, False
    while i < len(line):
        c = line[i]
        if instr:
            i += 2 if c == "\\" else 1
            instr = instr and c != '"'
            continue
        if c == '"':
            instr = True
        elif line.startswith(" | ", i):
            out.append(_atoms(line[start:i]))
            start = i = i + 3
            continue
        i += 1
    return out + [_atoms(line[start:])]


def _rows(view):
    """('row', cells) and ('passage', id, text), in order."""
    text, i = view["text"], 0
    while i <= len(text):
        j = text.find("\n", i)
        j = len(text) if j < 0 else j
        m = _OPEN.fullmatch(text[i:j])
        if m and m[2] == view["key"]:
            close = f"\n{m[1]} {m[2]}>>>"
            k = text.find(close, j)
            if k < 0:
                raise ValueError(f"passage {m[1]} is not closed")
            yield "passage", m[1], text[j + 1:k] if k > j else ""
            i = k + len(close) + 1
        else:
            yield "row", _cells(text[i:j])
            i = j + 1


SHARED = ("valid_from", "validity_basis", "mutable", "text_as_of", "start", "scope", "relationship", "unverified_links",
          "documented_amendments", "edition_group", "applies_to", "mentions", "unsettled_because", "stated_by",
          "exception_not_located", "qualifier", "overlap", "caveat",
          "applies_to_part", "mentions_part", "does_not_apply_to", "does_not_apply_to_part", "partly_applies_to", "partly_applies_to_part",
          "limited_to")


def _key(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, default=str)


def read(view):
    """The facts the text states."""
    f = {"question": None, "task": None, "endpoints": [], "segments": [], "compare": None, "constraints": None, "coverage": [],
         "comparison": None, "findings": [], "documents": {}, "cards": {}, "citations": {}, "records": {}, "names": {}, "source_quality": [], "statements": {}, "assessments": []}
    passages, on_doc, on_seg, raw, last, issued = {}, {}, {}, {}, None, {}

    def once(d, k, v, what):
        if k in d:
            raise ValueError(f"{what} {k} appears twice")
        d[k] = v
    for r in _rows(view):
        if r[0] == "passage":
            once(passages, r[1], r[2], "passage")
            if last is None or f["cards"][last]["passage"] is not None:
                raise ValueError(f"passage {r[1]} stands under no card")
            f["cards"][last]["passage"] = r[1]
            continue
        head, rest = r[1][0], r[1][1:]
        h = head[0]
        if h == "task.question":
            f["question"] = head[1]
        elif h == "task":
            f["task"] = sorted(map(_key, rest))
        elif h == "endpoint":
            f["endpoints"].append([head[1], sorted(map(_key, rest))])
        elif h == "segment":
            f["segments"].append([head[1:], sorted(map(_key, rest))])
        elif h == "compare":
            f["compare"] = [head[1], sorted(map(_key, rest))]
        elif h == "constraints":
            f["constraints"] = sorted(map(_key, rest))
        elif h == "coverage":
            f["coverage"].append([head[1:], sorted(map(_key, rest))])
        elif h == "comparison":
            f["comparison"] = [head[1], sorted(map(_key, rest))]
        elif h == "finding":
            ref, part = None, True
            for c in rest:
                if c[0] == "refusal_code_candidate":
                    ref = c[1]
                elif c[0] == "partial_answer_possible":
                    part = c[1]
                else:
                    x, into = {"scope": c[0]}, None
                    for a in c[1:]:
                        if a in ("cards", "records"):
                            into = x.setdefault(a, [])
                        elif isinstance(a, dict):
                            x.update(a)
                        else:
                            into.append(a)
                    f["findings"].append(_key({"code": head[1], "severity": head[2], "refusal": ref, "partial": part, **x}))
        elif h == "document" and len(head) == 2:
            once(f["documents"], head[1], sorted(map(_key, [c for c in rest if c[0] not in SHARED])), "document")
            on_doc[head[1]] = [c for c in rest if c[0] in SHARED]
            issued[head[1]] = next(c[1] for c in rest if c[0] == "issued")
        elif h == "document":
            if head[2] != "in":
                raise ValueError(f"document row {head}")
            once(on_seg, (head[1], head[3]), rest, "document row")
        elif h == "record_document":
            once(f["names"], head[1], rest, "record document")
        elif h == "card":
            d = {c[0]: c[1] for c in rest}
            once(f["cards"], head[1], {"segment": head[2], "role": d["role"], "passage": d.get("passage"),
                                       "resolves": d.get("resolves_requested_reference", False)}, "card")
            last = head[1]
        elif re.fullmatch(r"E\d+\.\d+", str(h)):
            if head[1] != "document" or last is None:
                raise ValueError(f"citation row {head}")
            once(raw, h, (last, head[2], rest), "citation")
        elif h == "applicability":
            covers = [c[1] for c in rest if c[0] == "covers"]
            text = [c for c in rest if c[0] != "covers"]
            if len(text) != 1 or len(text[0]) != 1:
                raise ValueError(f"applicability row {head}")
            once(f["statements"], head[1], [covers[0] if covers else "document", text[0][0]], "applicability statement")
        elif h == "replacement_evidence":
            f["assessments"].append([head[1], sorted(map(_key, rest))])
        elif h == "relationship" and len(head) == 3:
            once(f["records"], head[1], sorted([_key(["type", head[2]])] + [
                _key(["link", view["id_map"]["links"][c[1]]] if c[0] == "link" else c) for c in rest]), "record")
        elif h == "relationship":
            once(f["records"], head[1], sorted(_key(["link", view["id_map"]["links"][c[1]]] if c[0] == "link" else c) for c in rest), "record")
        elif h in ("excluded", "withdrawal"):
            role = rest[0][1]
            for a in rest[1]:
                rid, doc = a.split("=")
                once(f["records"], rid, [h, role, head[1], int(doc) if doc.isdigit() else None], "record")
        elif h == "source_quality":
            f["source_quality"].append(head[1])
        else:
            raise ValueError(f"unknown row {head}")
    for c, (card, doc, rest) in raw.items():
        seg, levels = f["cards"][card]["segment"], [on_doc[doc], on_seg.get((doc, f["cards"][card]["segment"]), []), rest]
        mine = [x for lv in levels for x in lv]
        own = {"clause": [x for x in rest if x[0] == "clause"][0][1],
               "warnings": [w for x in rest if x[0] == "source_quality_warnings" for w in x[1:]],
               "pieces": [x[1:] for x in rest if x[0] == "piece"],
               "exclusion": [x for x in rest if x[0] in ("passage_excludes", "excludes_only_part")]}
        for n in ("source_quality_warnings", "piece", "passage_excludes"):
            if any(x[0] == n for lv in levels[:2] for x in lv):
                raise ValueError(f"{n} is printed for a whole document")
        facts = []
        for x in mine:
            if x[0] not in SHARED:
                if x[0] not in ("clause", "source_quality_warnings", "piece", "passage_excludes", "excludes_only_part"):
                    raise ValueError(f"unknown cell {x}")
                continue
            if x[0] in ("unverified_links", "documented_amendments"):
                x = [x[0], *sorted(view["id_map"]["links"][i] for i in x[1:])]
            elif x[0] == "edition_group":
                x = [x[0], view["id_map"]["edition_groups"][x[1]]]
            elif x[0] == "relationship":
                facts += [_key(["relationship", role, x[1]]) for role in x[2:]]
                continue
            if x[0] in ("valid_from", "start"):
                x = [issued[doc] if a == "issue_date" else a for a in x]
            facts.append(_key(x))
        f["citations"][c] = {"card": card, "document": doc, "segment": seg, "facts": sorted(facts), **own}
    for c in f["cards"].values():
        c["text"] = passages[c["passage"]]
    used = {c.pop("passage") for c in f["cards"].values()}
    if used != set(passages) or len(set(passages.values())) != len(passages):
        raise ValueError("a passage is unused or printed twice")
    f["findings"].sort()
    return f


def _cat(c, name="category", detail="detail"):
    return c[name] if c.get(detail) is None else f"{c[name]}({c[detail]})"


def _groups(name, gs):
    """The cells one list of groups must give: whole groups together, a limited group alone with its limit."""
    say = lambda g: g["raw"] if g["category"] == "other" else _cat(g)
    whole = [say(g) for g in gs if g["narrowed_by"] is None]
    return ([[name, *whole]] if whole else []) + [[name + "_part", say(g), g["narrowed_by"]] for g in gs if g["narrowed_by"] is not None]


def _expected_scope3(lb, statement_id):
    state = lb["state"]
    out = _groups("applies_to", lb["stated_categories"]) if state.startswith("stated") else \
        [["applies_to", "unsettled"]] + _groups("mentions", lb["mentioned_categories"]) if state == "unsettled" else [["applies_to", "not_stated", lb["absence"]]]
    out += _groups("does_not_apply_to", lb["excluded"]) + _groups("partly_applies_to", lb["partly"])
    for name, x in (("limited_to", [lb["limited_to"]] if lb["limited_to"] else []), ("unsettled_because", lb["ambiguity"]),
                    ("exception_not_located", lb["exceptions_not_located"]), ("stated_by", [statement_id] if statement_id else [])):
        if x:
            out.append([name, *x])
    # An overlap is printed with its reason when two categories overlap by definition; the other reasons repeat the groups above.
    return out + [["overlap", _cat(c, "question_category", "question_detail"), c["basis"]] for c in lb["comparison"]
                  if c["outcome"] == "overlap_not_established" and c["basis"] in OVERLAP.values()]


def _expected_statements(labels):
    """{(first chunk, quotation): id}, in the order of the citations."""
    seen = {}
    for lb in labels.values():
        if lb["statement"]:
            k = (lb["statement"]["chunk_id"], lb["statement"]["quote"])
            if k not in seen:
                same = sum(x[0] == k[0] for x in seen)
                seen[k] = k[0] if not same else f"{k[0]}/{same + 1}"
    return seen


def _expected_relation(g, r):
    """One relationship row: circulars and dates from the label, period and link from the generation input."""
    later = r["order"] == "acting_is_later"
    a, z, ok = r["acting"], r["affected"], g["pair_identity_verified"]
    out = [["type", r["type"]], ["later_document" if later else "acting_document", g["identities"]["superseding"], a["reference"], a["issue_date"]],
           ["earlier_document" if later else "affected_document", g["identities"]["superseded"] if ok else None, z["reference"], z["issue_date"]]]
    out += [] if later else [["order", r["order"]]]
    num = g["identities"]["superseded"]
    out.append(["pair_identity", "verified" if ok else "not_verified", g["identities"]["superseded_identity"]] + ([] if ok or num is None else ["page_number", num]))
    out.append(["establishes_direct_replacement", r["establishes_direct_replacement"]])
    d = r["date"]
    out.append(["dated", None] if d["day"] is None else ["dated", d["day"], d["basis"], "established" if d["established"] else "not_established"])
    out += [] if r["statement_kind"] == "direct_statement" else [["statement_kind", r["statement_kind"]]]
    at = [["at", p["endpoint_role"], p["relative_to_segment"], p["presentation"]] for p in g["per_endpoint"]]
    return sorted(map(_key, out + [["link", g["relationship_id"]]] + ([] if at == [["at", "undated", "no_requested_date", "no_requested_date"]] else at)))


def _expected_assessment(x):
    out = [["direct_replacement", x["direct_replacement"], *x["stated_by"]]] + [[t, *rs] for t, rs in x["other_records"].items()]
    out += [[n, *x[k]] for n, k in (("pair_not_identified", "pair_not_identified"), ("withdrawal_names_no_replacement", "withdrawn")) if x[k]]
    return [x["about"], sorted(map(_key, out))]


def _expected_citation(e, s, lb, whole=False, ids=None):
    v, facts = s["validity"], []
    facts.append(["valid_from", v["valid_from"], "valid_until", v["valid_until"]])
    if v["config"] != "dates_and_graph":
        facts.append(["validity_basis", v["config"]])
    if s["mutable"] is not False:
        facts.append(["mutable", s["mutable"]])
    if s["text_as_of"] != [s["issue_date"]]:
        facts.append(["text_as_of", None] if s["text_as_of"] is None else ["text_as_of", *s["text_as_of"]] if s["text_as_of"]
                     else ["text_as_of", "none_recorded"])
    if s["start_dates"] is None:
        facts.append(["start", "unknown"])
    else:
        st = [[u["effective_from"], "established"] if u["established"] else [u["effective_from"], "not_established", u["start_date_state"]]
              for u in s["start_dates"]]
        facts += [["start", *st[0]]] if all(x == st[0] for x in st) else \
            [["start", u["unit_id"], *x] for u, x in zip(s["start_dates"], st)]
    sc = ["scope", s["scope"]["status"]]
    for q in s["scope"]["question_comparison"]:
        sc += [q["question_category"], q["outcome"]]
    facts.append(sc)
    facts += [["relationship", role, how] for role, how in s["relationship_presentations"]]
    for name, field in (("unverified_links", "relationships_identity_unverified"), ("documented_amendments", "documented_amendments")):
        if s[field]:
            facts.append([name, *sorted(s[field])])
    if s["edition_group"] is not None:
        facts.append(["edition_group", s["edition_group"]])
    excl = []
    if lb is not None and ids is not None:
        facts += _expected_scope3(lb, lb["statement"] and ids[(lb["statement"]["chunk_id"], lb["statement"]["quote"])])
    elif lb is not None:
        if lb["state"] in ("stated", "stated_with_passage_exclusion"):
            facts.append(["applies_to", *(_cat(c) for c in lb["stated_categories"])])
        else:
            facts.append(["applies_to", "unsettled" if lb["state"] == "unsettled" else "not_stated"])
        for name, vals in (("mentions", [_cat(c) for c in lb["mentioned_categories"]]), ("unsettled_because", lb["ambiguity"]),
                           ("exception_not_located", lb["exceptions_not_located"]), ("qualifier", lb["qualifiers"])):
            if vals:
                facts.append([name, *vals])
        if lb["statement"]:
            facts.append(["stated_by", lb["statement"]["chunk_id"], lb["statement"]["quote"]] if whole else
                         ["stated_by", lb["statement"]["chunk_id"],
                          *(c["raw"] for c in lb["stated_categories"] + lb["mentioned_categories"])])
        for c in lb["comparison"]:
            if c["outcome"] == "overlap_not_established":
                facts.append(["overlap", _cat(c, "question_category", "question_detail"), c["basis"]])
            if c.get("caveat"):
                facts.append(["caveat", c["question_category"], c["caveat"]])
    if lb is not None:
        ex = lb["passage_exclusion"]
        if ex:
            excl.append(["passage_excludes", ex["quote"], *(_cat(c) for c in ex["categories"])])
            if ex["subset_qualifier"]:
                excl.append(["excludes_only_part", ex["subset_qualifier"]])
    ps = [[p["piece_id"], *p["text_span"]] for p in s["pieces"]]
    return {"card": e["card_id"], "document": s["document_id"], "segment": e["segment_id"], "facts": sorted(map(_key, facts)),
            "clause": s["clause_ref"], "warnings": s["source_quality_warnings"],
            "pieces": [] if ps == [[f"{s['citation_id']}:p1", 0, len(e["text"])]] else ps, "exclusion": excl}


def expected(gi, labels=None, names=None, third=False, relations=None):
    """The same facts, taken directly from the generation input and the scope labels."""
    t, c = gi["task"], gi["constraints"]
    task = [["intent", t["intent"]], ["date_source", t["date_source"]]]
    if t["intent_candidates"] != [t["intent"]]:
        task.append(["intent_candidates", *t["intent_candidates"]])
    for k in ("date_limits", "named_documents"):
        if t[k]:
            task.append([k, *t[k]])
    task += [["institution", *(x for x in (i["category"], i["detail"], i["polarity"]) if x is not None)] for i in t["institutions"]]
    task += [["named_paragraph", p] for p in t["named_paragraphs"]]
    if t["wants_official_link"]:
        task.append(["wants_official_link", True])
    ends = []
    for e in t["endpoints"]:
        x = [["requested", *([e["requested"][k] for k in ("start", "end", "granularity")] if e["requested"] else [None])]]
        x += [[k, e[k]] for k in ("absent", "detail") if e[k] is not None]
        x += [["snapshot_bound", e["snapshot_bound"]]] if e["snapshot_bound"] is not False else []
        x += [["provenance", e["provenance"]]] if e["provenance"] != {"date_source": t["date_source"]} else []
        ends.append([e["role"], sorted(map(_key, x))])
    segs = [[[s["segment_id"], s["first"], s["last"]], sorted(map(_key, [
        ["status", s["status"]], ["applicable_rule_support", s["applicable_rule_support"]]] + (
        [["verified_for_requested_date", s["verified_for_requested_date"]]] if s["verified_for_requested_date"] is not None else [])))]
        for s in t["segments"]]
    cmp_ = None
    if t["compare"] is not None:
        req = {e["role"]: e["requested"] for e in t["endpoints"]}
        x = [[k, v] for k, v in t["compare"].items() if k not in ("anchor", "from_period", "to_period") and v not in (None, False)]
        x += [[k, t["compare"].get(k)] for k, r in (("from_period", "compare_from"), ("to_period", "compare_to"))
              if k in t["compare"] and t["compare"][k] != req.get(r)]
        cmp_ = [t["compare"]["anchor"], sorted(map(_key, x))]
    cov = [[[p["endpoint_role"], p["coverage"]], sorted(map(_key, [["absent", p["absent"]]] if "absent" in p else
            [["days", p["days"]]] + [[k, v] for k, v in p["days_by_structural_status"].items()]))] for p in c["period_coverage"]]
    comp = None
    if c["comparison"] is not None:
        k = c["comparison"]
        x = [[a, b] for a, b in k.get("sides", {}).items()] + ([["documents", *k["documents"]]] if "documents" in k else [])
        x += [["detail", k["detail"]]] if k["detail"] != V.COMPARISON_DETAIL else []
        comp = [k["state"], sorted(map(_key, x))]
    recs = {}
    for r in gi["records"]:
        if "relationship_id" in r and relations is not None:
            recs[r["record_id"]] = _expected_relation(r, relations["records"][r["record_id"]])
        elif "relationship_id" in r:
            i = r["identities"]
            recs[r["record_id"]] = sorted(map(_key, [
                ["role", r["role"]], ["pair_identity_verified", r["pair_identity_verified"]], ["superseding", i["superseding"]],
                ["superseded", i["superseded"], i["superseded_identity"]], ["both_resolved", i["both_resolved"]],
                ["evidence_kind", r["evidence_kind"]], ["superseded_endpoint_check", r["superseded_endpoint_check"]],
                ["link", r["relationship_id"]]] + [["at", p["endpoint_role"], p["relative_to_segment"], p["presentation"]]
                                                   for p in r["per_endpoint"]]))
        elif "withdrawn_on" in r:
            recs[r["record_id"]] = ["withdrawal", r["role"], r["withdrawn_on"], r["document_id"]]
        else:
            recs[r["record_id"]] = ["excluded", r["role"], r["segment_id"], r["document_id"]]
    lab = labels["labels"] if labels else {}
    ids = _expected_statements(lab) if third else None
    reach = {(lb["statement"]["chunk_id"], lb["statement"]["quote"]): lb["statement"].get("reach") for lb in lab.values() if lb["statement"]}
    docs = {s["document_id"]: sorted(map(_key, [["title", s["title"]], ["refs", s["rbi_ref"], s["dept_ref"]],
                                                ["issued", s["issue_date"]], ["corpus", s["corpus"]]]))
            for e in gi["evidence"] for s in e["sources"]}
    return {
        "question": t["question"]["text"], "task": sorted(map(_key, task)), "endpoints": ends, "segments": segs, "compare": cmp_,
        "constraints": sorted(map(_key, [["sufficiency_status", c["sufficiency_status"]],
                                         ["partial_answer_possible", c["partial_answer_possible"]],
                                         ["refusal_code_candidates", *c["refusal_code_candidates"]],
                                         ["limitation_codes", *c["limitation_codes"]]])),
        "coverage": cov, "comparison": comp,
        "findings": sorted(_key({"code": x["code"], "severity": x["severity"], "refusal": x["refusal_code_candidate"],
                                 "partial": x["partial_answer_possible"],
                                 **{k: x[k] for k in ("scope", "cards", "records", "document_id", "para", "candidates") if k in x}})
                           for x in c["findings"]),
        "documents": docs,
        "cards": {e["card_id"]: {"segment": e["segment_id"], "role": e["role"], "resolves": e["resolves_requested_reference"],
                                 "text": e["text"]} for e in gi["evidence"]},
        "citations": {s["citation_id"]: _expected_citation(e, s, lab.get(s["citation_id"]), names is not None, ids) for e in gi["evidence"] for s in e["sources"]},
        "names": {int(d): [["title", n["title"]], ["refs", n["rbi_ref"], n["dept_ref"]], ["issued", n["issue_date"]]]
                  if n["state"] == "held" else [[n["state"]]] for d, n in (names["names"] if names else {}).items()},
        "statements": {i: ["document" if reach[k] == "document" else "only_the_directions_reprinted_there", k[1]] for k, i in (ids or {}).items()},
        "assessments": [_expected_assessment(x) for x in relations["assessments"]] if relations is not None else [],
        "records": recs, "source_quality": [_expected_disclosure(q) for q in gi["source_quality"]]}


def _expected_disclosure(q):
    a, i = q["affected_source"], q["interpretation"]
    d = {"registry_id": q["registry_id"], "affected_citations": [x["citation_id"] for x in q["affected_citations"]],
         "document_id": a["document_id"], "provision": a["provision"], "clause_ref": a["clause_ref"], "span": a["span"],
         "span_note": a["span_note"], "rest_of_document": a["rest_of_document"], "issue_type": q["issue_type"], "status": q["status"],
         "status_note": q["status_note"], "description": q["description"], "version_restriction": q["version_restriction"]["applies"],
         "disclose": i.get("disclose"), "never": i.get("never"), "prefer": i.get("prefer"),
         "supplies_no_answer": i.get("supplies_no_answer"), "applies_to": q["applies_to"],
         "supporting_evidence": [{k: e[k] for k in ("role", "document_id", "instrument", "quote") if k in e}
                                 for e in q["supporting_evidence"]]}
    return {k: v for k, v in d.items() if v is not None}


def check(view, gi, labels=None, names=None, relations=None):
    """[] when the view states every fact of the input, correctly attached, and nothing else."""
    bad = []
    second = view.get("view_version") == V.VIEW2_VERSION
    full = view.get("view_version") == V.VIEW3_VERSION
    third = full or view.get("view_version") == V.VIEW3_SCOPE_ONLY
    corrected = second or third or view.get("view_version") == V.VIEW_VERSION
    if (second or third) is not (names is not None):
        return ["revisions 2 and 3, and only they, are checked with their record names"]
    if full is not (relations is not None):
        return ["revision 3, and only revision 3, is checked with its relationship labels"]
    if not corrected and view.get("view_version") != V.CONTROL_VERSION:
        return [f"view version {view.get('view_version')!r}"]
    if view["production_eligible"] is not (corrected and view["view_version"] != V.VIEW3_SCOPE_ONLY):
        bad.append("production eligibility does not follow from the version")
    if corrected and labels is None:
        return bad + ["a corrected view must be checked with its scope labels"]
    if corrected:
        bad += check2(labels, gi) if third else check_labels(labels, gi)
    if relations is not None:
        bad += check_relations(relations, gi)
    if view["generation_input_digest"] != digest(gi):
        bad.append("the view names another generation input")
    if any(view["key"] in e["text"] for e in gi["evidence"]):
        bad.append("the passage key occurs in a passage")
    want = expected(gi, labels if corrected else None, names, third, relations)
    if not corrected and "applies_to" in {x[0] for r in _safe_rows(view) for x in r}:
        bad.append("the control view carries a scope label")
    try:
        got = read(view)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        return bad + [f"the text cannot be read back: {e!r}"[:300]]
    for part, w in want.items():
        g = got[part]
        if g == w:
            continue
        if isinstance(w, dict):
            bad += [f"{part} {k}: text says {str(g.get(k))[:160]}, input says {str(w.get(k))[:160]}"
                    for k in list(w) + [x for x in g if x not in w] if g.get(k) != w.get(k)]
        else:
            bad.append(f"{part}: text says {str(g)[:160]}, input says {str(w)[:160]}")
    for c, m in view["id_map"]["citations"].items():
        s = next((x for e in gi["evidence"] for x in e["sources"] if x["citation_id"] == c), None)
        units = None if s is None or s["start_dates"] is None else [u["unit_id"] for u in s["start_dates"]]
        if s is None or (m["document_id"], m["page_identity"], m["unit_ids"]) != (s["document_id"], s["page_identity"], units):
            bad.append(f"id map: {c} is mapped to another source")
    said = {lb["statement"]["chunk_id"]: {"clause_ref": lb["statement"]["clause_ref"], "quote": lb["statement"]["quote"]}
            for lb in (labels["labels"] if corrected else {}).values() if lb["statement"]}
    if third:
        said = {i: next(lb["statement"] for lb in labels["labels"].values() if lb["statement"] and (lb["statement"]["chunk_id"], lb["statement"]["quote"]) == k)
                for k, i in _expected_statements(labels["labels"]).items()}
    if view["id_map"]["statements"] != said:
        bad.append("id map: an applicability statement differs from the scope labels")
    if set(view["id_map"]["citations"]) != set(want["citations"]):
        bad.append("id map: citations missing")
    return bad


def _safe_rows(view):
    try:
        return [[c for c in r[1] if c] for r in _rows(view) if r[0] == "row"]
    except (ValueError, KeyError, IndexError):
        return []
