"""S8-B: the input text of revision 5 (`VIEW5_VERSION`): revision 4, with the two general remarks on institutions made exact.

    view = render(gi, scope_labels2, relation_labels, record_names)
    problems = check(view, gi, scope_labels2, relation_labels, record_names)

`model_view4.py` is frozen and does the rendering. Two things in its text misled (C93):

1. "These sources are stated for other kinds of institution than the one asked about" stood beside a source as soon as
   *one* of the asked groups did not match, and named no group. Now each asked group and period gets its own line, and only
   if no rule text of that period covers the group.
2. A circular "for companies that do X" was `covered_only_in_part`, also when the question itself is about companies that
   do X. Then the asked group is `covered`.

`view["changes"]` lists every replaced line. The check puts the old lines back, lets the revision-4 checker read the result,
and compares the new lines with the scope labels.
"""
import re

from src.generate import model_view4 as V4
from src.generate.claim_check2 import Evidence2

VIEW5_VERSION = "s8-model-view-5"
RULE_ROLES = ("applicable_rule_evidence", "document_specific_evidence")
GENERAL = tuple(V4._atom(V4._q(V4.NOTES[k])) for k in ("institution_scope_mismatch", "institution_scope_not_established_for_any_card"))
GAP = {"not_shown": "No rule text supplied for this period is shown to cover {}.", "part": "The rule text supplied for this period covers only a part of {}. See covers_part."}


def group_name(i):
    n = V4.NAMES.get(i["category"]) or i.get("raw") or i["category"]
    return f"{n} ({i['detail']})" if i.get("detail") else n


def coverage(ev, segment):
    """[(asked group, "covered" | "part" | "not_shown" | "no_text")] for the rule text of one part of a period."""
    cs = [c for c, s in ev.sources.items() if s["segment_id"] == segment and s["role"] in RULE_ROLES]
    out = []
    for a in ev.asked_groups:
        got = {ev.asked_outcome(c, a)["outcome"]: c for c in cs}
        part = [c for c in cs if ev.asked_outcome(c, a)["outcome"] != "mismatch" and any(g["category"] == a["category"] for g in ev.labels[c]["stated_categories"])]
        out.append((a, "no_text" if not cs else "covered" if "match" in got else "part" if part else "not_shown"))
    return out


def _outside(lines):
    """Indexes of the lines that this program wrote: not those between <<<P and P>>>."""
    out, inside = [], None
    for i, ln in enumerate(lines):
        if inside:
            inside = None if ln == inside + ">>>" else inside
        elif re.fullmatch(r"<<<P\d+ \S+", ln):
            inside = ln[3:]
        else:
            out.append(i)
    return out


def render(gi, labels, relations, names):
    view = V4.render(gi, labels, relations, names)
    ev = Evidence2(gi, labels, relations, names)
    seg = view["id_map"]["periods"]
    lines, new, changes, done = view["text"].split("\n"), [], [], set()
    ours = set(_outside(lines))
    for i, ln in enumerate(lines):
        now = [ln]
        if i in ours and ln.startswith("note ") and any(g in ln for g in GENERAL):
            period = ln.split(" ")[1]
            now = [] if period in done or period not in seg else [
                f"note {period} {V4._atom(V4._q(GAP[st].format(group_name(a))))} | sources " + " ".join(c for c, s in ev.sources.items() if s["segment_id"] == seg[period] and s["role"] in RULE_ROLES)
                for a, st in coverage(ev, seg[period]) if st in GAP]
            done.add(period)
        elif i in ours and " covered_only_in_part" in ln:
            m = re.match(r"document (\d+)(?: in (\S+))? |(E\d+\.\d+) ", ln)
            cs = [m[3]] if m and m[3] else [c for c, s in ev.sources.items() if m and s["document_id"] == int(m[1]) and (not m[2] or s["segment_id"] == seg.get(m[2]))]
            for a in ev.asked_groups:
                if cs and all(ev.asked_outcome(c, a)["outcome"] == "match" for c in cs):
                    who = V4._category({"category": a["category"], "detail": a["detail"]})
                    now = [now[0].replace(f"asked_group {who} covered_only_in_part", f"asked_group {who} covered")]
        if now != [ln]:
            changes.append({"at": len(new), "now": len(now), "was": ln})
        new += now
    return {**view, "view_version": VIEW5_VERSION, "based_on": V4.VIEW4_VERSION, "text": "\n".join(new), "changes": changes}


# ---------------------------------------------------------------- an independent reading

def _undo(view):
    lines = view["text"].split("\n")
    for c in reversed(view["changes"]):
        lines[c["at"]:c["at"] + c["now"]] = [c["was"]]
    return {**view, "text": "\n".join(lines), "view_version": V4.VIEW4_VERSION}


def check(view, gi, labels, relations, names):
    """Problems, as text. It reads the labels itself and uses neither `render` nor `coverage`."""
    bad = V4.check(_undo(view), gi, labels, relations, names)
    lines, lab, q = view["text"].split("\n"), labels["labels"], re.sub(r"\s+", " ", gi["task"]["question"]["text"]).lower()
    lines = [lines[i] for i in _outside(lines)]
    same_part = lambda lb, cat: any(g["category"] == cat and g["narrowed_by"] and re.sub(r"\s+", " ", g["narrowed_by"]).lower() in q for g in lb["stated_categories"])
    state = {}
    for e in gi["evidence"]:
        for s in e["sources"]:
            lb = lab[s["citation_id"]]
            for x in lb["comparison"]:
                ok = x["outcome"] == "match" or (x["outcome"] == "overlap_not_established" and same_part(lb, x["question_category"]))
                some = any(g["category"] == x["question_category"] for g in lb["stated_categories"])
                if e["role"] in RULE_ROLES:
                    state.setdefault((e["segment_id"], x["question_category"]), []).append("covered" if ok else "part" if some else "not_shown")
    if any(g in ln for g in GENERAL for ln in lines):
        bad.append("a general remark on institutions is still there")
    had = {c["was"].split(" ")[1] for c in view["changes"] if c["was"].startswith("note ")}
    periods = {v: k for k, v in view["id_map"]["periods"].items()}
    want = []
    for (seg, cat), xs in state.items():
        if periods[seg] in had and "covered" not in xs:
            want.append((periods[seg], cat, "part" if "part" in xs else "not_shown"))
    got = []
    for ln in lines:
        for kind, t in GAP.items():
            head, tail = t.split("{}")
            m = re.fullmatch(rf'note (\S+) "{re.escape(head)}(.+?){re.escape(tail)}" \| sources .+', ln)
            if m:
                cat = next((k for k, n in V4.NAMES.items() if m[2].startswith(n)), m[2])
                got.append((m[1], cat, kind))
    asked = {a["category"] for a in Evidence2(gi, labels, relations, names).asked_groups}
    if sorted(got) != sorted(w for w in want if w[1] in asked):
        bad.append(f"the group notes are {sorted(got)}, the labels say {sorted(want)}")
    for c in view["changes"]:
        now = view["text"].split("\n")[c["at"]:c["at"] + c["now"]]
        if c["was"].startswith("note "):
            if not any(g in c["was"] for g in GENERAL):
                bad.append(f"another note was changed: {c['was']}")
            continue
        for who in re.findall(r"asked_group (\S+) covered_only_in_part", c["was"]):
            if f"asked_group {who} covered_only_in_part" in now[0]:
                continue
            m = re.match(r"document (\d+) |(E\d+\.\d+) ", c["was"])
            cs = [m[2]] if m[2] else [s["citation_id"] for e in gi["evidence"] for s in e["sources"] if s["document_id"] == int(m[1])]
            if not all(same_part(lab[x], who.split("(")[0]) for x in cs):
                bad.append(f"{who} is given as covered without the condition in the question")
        if re.sub(r"covered_only_in_part", "covered", c["was"]) != re.sub(r"covered_only_in_part", "covered", now[0]):
            bad.append("more than the group state was changed in a row")
    return bad
