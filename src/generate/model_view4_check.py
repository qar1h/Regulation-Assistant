"""S8-B: does the revision-4 text still say what the generation input says? An independent reading.

    problems = check(view, gi, scope_labels2, relation_labels, record_names)

It splits the text with the row reader of `model_view_check` and compares each object with facts taken straight from
the input and the labels. It calls no function of the renderer; it shares only its vocabulary tables, whose
sentences `tests/test_model_view4.py` states again in words. Layer C of the four layers: it cannot see a fact that
was lost before the bundle was built.
"""
import re

from src.generate import model_view4 as T            # vocabulary tables only
from src.generate.model_view_check import _rows
from src.generate.scope_v1 import OVERLAP

_cat = lambda c, a="category", b="detail": c[a] if c.get(b) is None else f"{c[a]}({c[b]})"


def _read(view):
    out, last = {"rows": [], "passages": {}, "cards": [], "cits": {}, "doc": {}, "seg": {}}, None
    for r in _rows(view):
        if r[0] == "passage":
            if r[1] in out["passages"]:
                raise ValueError(f"passage {r[1]} twice")
            out["passages"][r[1]] = r[2]
            continue
        head, rest = r[1][0], r[1][1:]
        h = str(head[0])
        if h == "document" and len(head) == 2:
            out["doc"][head[1]] = rest
        elif h == "document":
            out["seg"][(head[1], head[3])] = rest
        elif h == "passage":
            last = {"p": head[1], "period": head[2], "cells": rest}
            out["cards"].append(last)
        elif re.fullmatch(r"E\d+\.\d+", h):
            out["cits"][h] = {"card": last, "document": head[2], "cells": rest}
        else:
            out["rows"].append(r[1])
    return out


def _groups(name, gs):
    say = lambda g: g["raw"] if g["category"] == "other" else _cat(g)
    return ([[name, *(say(g) for g in gs if not g["narrowed_by"])]] if any(not g["narrowed_by"] for g in gs) else []) + \
        [[name + "_part", say(g), g["narrowed_by"]] for g in gs if g["narrowed_by"]]


def _citation_facts(s, lb, view):
    """What document row, period row and citation row must say together about one citation."""
    v, issue = s["validity"], s["issue_date"]
    day = lambda d: "issue_date" if d is not None and d == issue else d
    out = [["used_from", day(v["valid_from"])]] + ([["used_until", v["valid_until"]]] if v["valid_until"] else [])
    out += [["dates_basis", v["config"]]] if v["config"] != "dates_and_graph" else []
    out += [["revised_in_place", s["mutable"]]] if s["mutable"] is not False else []
    out += [["text_as_of", *(s["text_as_of"] or ["not_recorded"])]] if s["text_as_of"] != [issue] else []
    st = [["start_date", day(u["effective_from"]), "established"] if u["established"] else ["start_date", "not_established", T.START[u["start_date_state"]]] for u in s["start_dates"] or []] \
        or [["start_date", "not_established", T.START["unknown"]]]
    out += st[:1] if all(x == st[0] for x in st) else st
    hist = {}
    for role, how in s["relationship_presentations"]:
        hist.setdefault(T.HISTORY[how], []).append(role)
    out += [["history", h, *r] for h, r in hist.items()]
    out += [[n, len(s[k])] for n, k in (("links_to_circulars_not_identified", "relationships_identity_unverified"), ("amendments_recorded_not_located", "documented_amendments")) if s[k]]
    out += [["edition", next(k for k, g in view["id_map"]["editions"].items() if g == s["edition_group"])]] if s["edition_group"] is not None else []
    if lb["state"].startswith("stated"):
        out += _groups("covers", lb["stated_categories"])
    elif lb["state"] == "unsettled":
        out += [["coverage_unclear", *lb["ambiguity"]], *_groups("mentions", lb["mentioned_categories"])]
    else:
        out += [["coverage_not_stated", *([T.UNKNOWN_SCOPE[lb["absence"]]] if lb["absence"] else [])]]
    out += _groups("does_not_cover", lb["excluded"]) + _groups("covers_only_some_paragraphs_for", lb["partly"])
    out += [["limited_to", lb["limited_to"]]] if lb["limited_to"] else []
    out += [["exception_not_located", *lb["exceptions_not_located"]]] if lb["exceptions_not_located"] else []
    if lb["statement"]:
        out.append(["whose_words", next(i for i, x in view["id_map"]["statements"].items() if (x["chunk_id"], x["quote"]) == (lb["statement"]["chunk_id"], lb["statement"]["quote"]))])
    for c in lb["comparison"]:
        definitional = c["outcome"] == "overlap_not_established" and c["basis"] in OVERLAP.values()
        out.append(["asked_group", _cat(c, "question_category", "question_detail"),
                    "not_shown" if definitional else {"match": "covered", "mismatch": "not_covered", "overlap_not_established": "covered_only_in_part", "scope_not_established": "not_known"}[c["outcome"]]])
    return out


def check(view, gi, labels, relations, names):
    try:
        got = _read(view)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        return [f"the text cannot be read: {e}"]
    bad, name = [], view["id_map"]["periods"]            # printed name -> segment id
    rows = lambda h: [r for r in got["rows"] if r[0][0] == h]

    def same(what, a, b):
        if a != b:
            bad.append(f"{what}: the text has {a!r}, the input {b!r}"[:400])
    sort = lambda xs: sorted(map(repr, xs))
    t, k = gi["task"], gi["constraints"]
    same("question", rows("question"), [[["question", t["question"]["text"]]]])
    asked = rows("asked")[0]
    want = [["asked", t["intent"]], ["date_from", t["date_source"]], *(["group", _cat(i), i["polarity"]] for i in t["institutions"])]
    want += [["names_circular", *t["named_documents"]]] if t["named_documents"] else []
    want += [["names_paragraph", p] for p in t["named_paragraphs"]] + ([["wants_official_link", True]] if t["wants_official_link"] else [])
    want += [["may_also_mean", *(x for x in t["intent_candidates"] if x != t["intent"])]] if set(t["intent_candidates"]) - {t["intent"]} else []
    same("what is asked", sort(asked), sort(want))
    same("asked dates", [r[:2] for r in rows("asked_for")], [[["asked_for", T.PERIOD.get(e["role"], e["role"])], [e["requested"][x] for x in ("start", "end", "granularity")] if e["requested"] else [None]] for e in t["endpoints"]])
    same("periods", [[name.get(r[0][1], "?"), *r[0][2:], r[1][1]] for r in rows("period")],
         [[s["segment_id"], s["first"], s["last"], {"all": "possible", "none": "not_possible"}.get(s["applicable_rule_support"], s["applicable_rule_support"])] for s in t["segments"]])
    same("coverage", [r[0][1:] + (r[1][1:] if len(r) > 1 else []) for r in rows("rule_text_supplied")],
         [[T.PERIOD.get(p["endpoint_role"], p["endpoint_role"]), *(["none"] if "absent" in p else [p["coverage"], p["days"]])] for p in k["period_coverage"]])
    same("comparison", [r[0][1] for r in rows("compare")], [t["compare"]["anchor"]] if t["compare"] else [])
    of_card = {e["card_id"]: [s["citation_id"] for s in e["sources"]] for e in gi["evidence"]}
    notes = [["asked_date", T.DATE_LIMITS[x], [], []] for x in t["date_limits"]]
    notes += [[next((n for n, i in name.items() if i == f["scope"]), "whole_question"), T.NOTES[f["code"]], [c for x in f.get("cards", []) for c in of_card[x]], f.get("records", [])]
              for f in k["findings"] if f["code"] not in T.PROGRAM_ONLY]
    pick = lambda r, n: next((c[1:] for c in r[1:] if c[0] == n), [])
    same("notes", [[r[0][1], r[0][2], pick(r, "sources"), pick(r, "records")] for r in rows("note")], notes)
    cits = {s["citation_id"]: (e, s) for e in gi["evidence"] for s in e["sources"]}
    same("ids that may be cited", [r[0][1:] for r in rows("can_cite")], [list(cits) + [r["record_id"] for r in gi["records"]]])
    same("citations", list(got["cits"]), list(cits))
    same("statements", [[r[0][1], pick(r, "speaks_for"), r[-1]] for r in rows("whom_it_covers")],
         [[i, [x] if (x := {"document": None, "instrument": "only_the_directions_reprinted_there", "item": "only_one_item_of_that_circular"}[st["reach"]]) else [], [st["quote"]]]
          for i, st in view["id_map"]["statements"].items()])
    lab = labels["labels"]
    if {st["quote"] for st in view["id_map"]["statements"].values()} != {lb["statement"]["quote"] for lb in lab.values() if lb["statement"]}:
        bad.append("the statements are not those of the scope labels")
    for c, x in got["cits"].items():
        if c not in cits:
            continue
        e, s = cits[c]
        own = [y for y in x["cells"] if y[0] in ("clause", "heading_excludes", "excludes_only_part", "has_source_warning", "only_characters")]
        doc = got["doc"].get(s["document_id"], [])
        same(f"{c} document", (x["document"], sort(doc[:3])), (s["document_id"], sort([["title", s["title"]], ["refs", s["rbi_ref"], s["dept_ref"]], ["issued", s["issue_date"]]])))
        facts = doc[3:] + got["seg"].get((s["document_id"], x["card"]["period"]), []) + [y for y in x["cells"] if y not in own]
        same(f"{c} facts", sort([y[:3] if y[0] == "asked_group" else y for y in facts]), sort(_citation_facts(s, lab[c], view)))
        ex = lab[c]["passage_exclusion"]
        spans = [p["text_span"] for p in s["pieces"]]
        want = [["clause", s["clause_ref"]]] + ([["heading_excludes", ex["quote"], *map(_cat, ex["categories"])]] if ex else []) + \
            ([["excludes_only_part", ex["subset_qualifier"]]] if ex and ex["subset_qualifier"] else []) + ([["has_source_warning"]] if s["source_quality_warnings"] else []) + \
            [["only_characters", *y] for y in (spans if spans != [[0, len(e["text"])]] else [])]
        same(f"{c} own cells", own, want)
        same(f"{c} passage", (got["passages"].get(x["card"]["p"]), name.get(x["card"]["period"]), x["card"]["cells"][0], ["is_the_paragraph_asked_for"] in x["card"]["cells"]),
             (e["text"], e["segment_id"], [T.ROLES[e["role"]]], bool(e["resolves_requested_reference"])))
    same("other circulars", [[r[0][1], r[1:]] for r in rows("other_circular")],
         [[int(d), [["title", n["title"]], ["refs", n["rbi_ref"], n["dept_ref"]], ["issued", n["issue_date"]]] if n["state"] == "held" else
           [["not_identified" if n["state"] == "identity_not_verified" else "text_not_held"]]] for d, n in names["names"].items()])
    same("withdrawals", rows("withdrawal"), [[["withdrawal", r["record_id"]], ["document", r["document_id"]], ["withdrawn_on", r["withdrawn_on"] or "date_not_settled"], ["names_no_replacement"]]
                                            for r in gi["records"] if "withdrawn_on" in r])
    same("texts not supplied", sorted([name.get(r[0][1], "?"), r[1][0], a] for r in rows("text_not_supplied") for a in r[2]),
         sorted([r["segment_id"], T.NOT_SUPPLIED[r["role"]], f"{r['record_id']}={r['document_id']}"] for r in gi["records"] if "relationship_id" not in r and "withdrawn_on" not in r))
    rel = {r[0][1]: r for r in rows("relationship")}
    same("relationships", list(rel), list(relations["records"]))
    for rid, r in relations["records"].items():
        if rid not in rel:
            continue
        flat, yes, ok = rel[rid], r["establishes_direct_replacement"] == "yes", r["pair_identity"] == "verified"
        a, z, d = r["acting"], r["affected"], r["date"]
        want = [["relationship", rid, "replacement" if r["type"] == "replacement_of_whole_document" else r["type"]],
                [a["document_id"], *([a["reference"]] if a["reference"] else []), *(["issued", a["issue_date"]] if a["issue_date"] else [])],
                [z["document_id"] if ok else "not_identified", *([z["reference"]] if z["reference"] else []), *(["issued", z["issue_date"]] if z["issue_date"] else [])]]
        same(f"{rid} circulars", [flat[0], flat[1][1:], flat[2][1:]], want)
        same(f"{rid} direction", (flat[1][0], flat[2][0]), ("replacing_circular", "replaced_circular") if yes else
             ("later_circular", "earlier_circular") if r["order"] == "acting_is_later" else ("circular", "names_circular"))
        same(f"{rid} replacement", pick(flat, "states_direct_replacement"), [r["establishes_direct_replacement"]])
        same(f"{rid} date", pick(flat, "replacement_date" if yes else "relationship_date"),
             [d["day"], "established"] if d["day"] and d["established"] else ["not_established", *(["assumed", d["day"]] if d["day"] else [])])
        same(f"{rid} kind", pick(flat, "statement_kind"), [] if r["statement_kind"] == "direct_statement" else [r["statement_kind"]])
        same(f"{rid} unknown order", ["order_of_issue_not_known"] in flat, not yes and r["order"] == "not_established")
    same("replacement summaries", [[r[0][1], sort(r[1:])] for r in rows("replacement_summary")],
         [[x["about"], sort([["direct_replacement_stated_by", *x["stated_by"]] if x["stated_by"] else ["no_direct_replacement_shown_by_these_records"],
                             *([n, *rs] for n, rs in x["other_records"].items()), *([["circular_not_identified_in", *x["pair_not_identified"]]] if x["pair_not_identified"] else []),
                             *([["withdrawal_names_no_replacement", *x["withdrawn"]]] if x["withdrawn"] else [])])] for x in relations["assessments"]])
    same("source warnings", [[r[0][1:], [c[-1] for c in r if c[0] == "printed_words"], pick(r, "problem")[:1], pick(r, "status")[:1]] for r in rows("source_warning")],
         [[[x["citation_id"] for x in q["affected_citations"]], [e["quote"] for e in q["supporting_evidence"]], [q["issue_type"]], [q["status"]]] for q in gi["source_quality"]])
    known = {"question", "asked", "asked_for", "period", "rule_text_supplied", "compare", "note", "can_cite", "whom_it_covers", "other_circular", "withdrawal", "text_not_supplied",
             "relationship", "replacement_summary", "source_warning"}
    bad += [f"unknown row {r[0]}" for r in got["rows"] if r[0][0] not in known]
    used = {x["p"] for x in got["cards"]}
    if used != set(got["passages"]) or len(set(got["passages"].values())) != len(got["passages"]):
        bad.append("a passage is unused or printed twice")
    return bad
