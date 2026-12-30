"""S8-B: a provisional answer from checked claims and the authoritative evidence (`ANSWER_BUILD_VERSION`).

    a = build(Evidence(gi, labels, relations, names), model_output, done_reason)
    text = render_text(a)

| part | from |
|---|---|
| `points` | the claims without a finding, word for word |
| `points_to_confirm` | the claims with something unresolved, word for word, each with its conditions |
| `record_facts` | relationships and withdrawals, told from the records and never from the model |
| `not_answered` | periods and asked groups without a claim (from the evidence), then the model's own list |
| `limitations` | assumed start dates, texts revised in place, missing texts, scope, defects, open links, the collection |
| `conflicts` | the model's conflicts that passed the checks |
| `trace` | every text of the model with its findings, the raw output and why it failed. Not for the reader |

- A withheld text is not shown, not even with a warning, and nothing is put in its place.
- Nothing is repaired and nothing is asked again. An output that is cut or malformed fails as a whole; only the record
  facts, which do not come from the model, are still told.
- `status`: `answered`, `partly_answered`, `not_answered`, `output_failed`. **`answered` means only that no known gap was
  found**: `completeness` and `semantic_support` are always `not_assessed`. A part of the question that the model
  overlooks, other than a period or a group, is not noticed.
- A comparison is never computed here. Two periods are set side by side, and a missing one is named.
"""
from datetime import date

from src.generate import claim_check as CC
from src.generate.answer_contract import ANSWER2_VERSION
from src.generate.model_view4 import NAMES, plain

ANSWER_BUILD_VERSION = "s8-answer-1"
PERIODS = {"as_of": "asked_date", "compare_from": "first_period", "compare_to": "second_period"}
SCOPE_STATES = {"not_stated": "The circular does not say whom it covers.", "unsettled": "Whom the circular covers is not clear from its words."}
START = {"assumed_issue_date": "it is assumed from the issue date", "restated_from_older_instrument": "the printed start date belongs to an older text",
         "multiple_dates_not_resolved": "the circular gives several dates", "publication_date_unknown": "it starts on publication, and that date is not given",
         "unparsed_commencement_clause": "its start clause could not be read", "unknown": "no date is known"}
MISSING = {"excluded_legal_end": "their text ended before the period asked about", "excluded_not_yet": "they start after the period asked about",
           "excluded_start_unknown": "their start date is not known", "unavailable_historical_content": "their text of that time is not held"}
COLLECTION = ("This answer rests only on the circulars held here. It is not a finding that a rule is or was legally in force, and a circular that is not "
              "held cannot be reported.")
LEVELS = ("none", "with_a_condition", "stated")


def day(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def span(first, last):
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    if a == b:
        return day(first)
    if (a.year, a.month) == (b.year, b.month) and a.day == 1 and (b.day >= 30 or (b.month == 2 and b.day >= 28)):
        return f"{a:%B %Y}"
    return f"{day(first)} to {day(last)}"


def _group(c):
    return NAMES.get(c, "this group")


def _source_name(s):
    return s["rbi_ref"] or s["dept_ref"] or s["title"] or f"circular {s['document_id']}"


class _Names:
    """How the answer names a circular: its own reference, else the reference in the record, else its number."""

    def __init__(self, ev):
        self.d = {}
        for d, n in ev.names.items():
            self.d[int(d)] = n["rbi_ref"] or n["dept_ref"] or n["title"]
        for s in ev.sources.values():
            self.d[s["document_id"]] = _source_name(s)
        for r in ev.relations["records"].values():
            for x in (r["acting"], *([r["affected"]] if r["pair_identity"] == "verified" else [])):
                self.d[x["document_id"]] = self.d.get(x["document_id"]) or x["reference"]

    def __call__(self, d):
        n = self.d.get(d)
        return f"{n} (circular {d})" if n else f"circular {d}"


def _periods(ev):
    """{role: (words, segment ids)}; the words are the requested period, never a part of it."""
    out = {}
    for e in ev.gi["task"]["endpoints"]:
        segs = [i for i in ev.segments if i.split("[")[0] == e["role"]]
        if e["requested"] and segs:
            out[e["role"]] = (span(e["requested"]["start"], e["requested"]["end"]), segs)
    return out


def _scope_note(ev, c, groups):
    lb = ev.labels[c]
    if lb["state"] in SCOPE_STATES:
        return SCOPE_STATES[lb["state"]]
    stated = list(dict.fromkeys(_group(g["category"]) if g["category"] in NAMES else g["raw"] for g in lb["stated_categories"]))
    narrowed = [g["narrowed_by"] for g in lb["stated_categories"] if g["narrowed_by"] and (not groups or g["category"] in groups)]
    note = f"The circular is stated for {', '.join(stated)}." if stated else "The circular does not say whom it covers."
    return note + (f" It limits this: \"{narrowed[0]}\"." if narrowed else "")


def _conditions(ev, r):
    """Plain sentences for what is unresolved about one claim."""
    out = []
    for f in r["findings"]:
        c = f.get("source")
        out.append({
            "institution": lambda: _scope_note(ev, c, r["groups"]) + (" The sentence itself names no group." if not r["groups"] else ""),
            "role": lambda: "This is the named circular's own text. It is not shown to be a general rule." if ev.sources[c]["role"] == "document_specific_evidence"
            else "This is background text. It is not shown to be the rule on the asked date.",
            "atomic": lambda: "It joins facts of more than one period or text. Read each source for its own part.",
            "defect": lambda: "The printed provision has a known defect; see the limits below.",
            "edition": lambda: f"{_source_name(ev.sources[f['other']])} has the same sentence with another figure. Which one governs is not shown.",
            "replacement": lambda: "Which circulars this replacement concerns was not checked.",
            "record": lambda: "One of the two circulars is not identified with certainty.",
            "withdrawal": lambda: "A withdrawal is recorded for only some of these circulars.",
            "absence": lambda: "It says only that the supplied texts do not state something.",
            "wording": lambda: "Most of its words are not in the cited text."}[f["check"]]())
    return list(dict.fromkeys(out))


def _source(ev, c):
    if c in ev.sources:
        s = ev.sources[c]
        return {"id": c, "document_id": s["document_id"], "reference": _source_name(s), "title": s["title"], "clause": s["clause_ref"], "issued": s["issue_date"],
                "scope_statement": (ev.labels[c]["statement"] or {}).get("quote")}
    r = ev.records[c]
    d = r.get("document_id") or ev.relations["records"][c]["acting"]["document_id"]
    return {"id": c, "document_id": d, "reference": ("withdrawal record" if "withdrawn_on" in r else "relationship record") + f" for circular {d}", "title": None, "clause": None, "issued": None, "scope_statement": None}


def _segments_of(ev, r):
    """The segments that a claim speaks for: those of its sources, and others in which every source is the same usable text."""
    own = set(r["periods"])
    return own | {i for i, s in ev.segments.items() if r["periods"] and i.split("[")[0] in {p.split("[")[0] for p in own} and all(
        (v := ev.sources[c]["validity"])["valid_from"] and v["valid_from"] <= s["first"] and (v["valid_until"] is None or s["last"] < v["valid_until"]) for c in r["cites"] if c in ev.sources)}


def _record_facts(ev, name):
    """[{text, records}] and the open question of a relationship request."""
    R, facts, open_, done = ev.relations["records"], [], [], set()
    t = ev.gi["task"]
    asks = t["intent"] == "relationship" or t["wants_official_link"] or CC._REPLACE.search(t["question"]["text"]) is not None
    if asks:
        for a in ev.relations["assessments"]:
            for r in a["stated_by"]:
                x = R[r]
                when = f" on {day(x['date']['day'])}" if x["date"]["established"] and x["date"]["day"] else ""
                facts.append({"text": f"{name(x['acting']['document_id'])} replaced {name(x['affected']['document_id'])}{when}.", "records": [r]})
            for kind, rs in a["other_records"].items():
                word = {"consolidation": "consolidated", "amendment": "amended", "partial_withdrawal": "withdrew part of"}.get(kind, "acted on")
                who = [name(R[r]["acting"]["document_id"]) for r in rs]
                facts.append({"text": f"{', '.join(who)} {word} {name(a['about']) if isinstance(a['about'], int) else a['about']}. The records do not call this a replacement.", "records": list(rs)})
            if not a["stated_by"]:
                about = name(a["about"]) if isinstance(a["about"], int) else a["about"]
                open_.append(f"Which circular replaced {about}: the supplied records do not show one. This does not mean that there is none.")
        if not ev.relations["assessments"]:
            open_.append("The replacement asked about: no usable record is supplied. This does not mean that there is none.")
    for r in ev.gi["records"]:
        if asks and r.get("withdrawn_on") and r["document_id"] not in done:
            done.add(r["document_id"])
            facts.append({"text": f"{name(r['document_id'])} was withdrawn on {day(r['withdrawn_on'])}. The withdrawal record names no replacement.", "records": [r["record_id"]]})
    facts = [{**f, "text": f["text"][0].upper() + f["text"][1:]} for f in facts]
    return asks, facts, open_


def _limitations(ev, used, facts, name):
    """Everything the evidence itself leaves open about the sources that are shown. Never taken from the model."""
    out = []

    def add(code, text, sources=()):
        if (code, text) not in [(x["code"], x["text"]) for x in out]:
            out.append({"code": code, "text": text, "sources": list(sources)})
    W = {r["document_id"]: r["withdrawn_on"] for r in ev.gi["records"] if r.get("withdrawn_on")}
    told = {i for f in facts for i in f["records"]}
    for c in used:
        s, ref = ev.sources[c], _source_name(ev.sources[c])
        if ev.start_unestablished(s):
            why = dict.fromkeys(START[u["start_date_state"]] for u in s["start_dates"] or [{"start_date_state": "unknown"}] if not u.get("established"))
            add("start_date_not_established", f"The start date of the rule in {ref} is not established: {'; '.join(why)}.", [c])
        if s["mutable"] is not False:
            at = [day(x) for x in s["text_as_of"] or []]
            add("revised_in_place", f"The text of {ref} is revised in place. " + (f"The text used is that of {', '.join(at)}." if at else "Which version the text shows is not recorded."), [c])
        lb = ev.labels[c]
        if lb["state"] in SCOPE_STATES:
            add("scope_not_established", f"{ref}: {SCOPE_STATES[lb['state']]}", [c])
        if lb["excluded"] or lb["partly"] or lb["limited_to"] or lb["exceptions_not_located"] or any(g["narrowed_by"] for g in lb["stated_categories"]):
            add("scope_has_conditions", f"{ref} covers some institutions only in part or not at all. Its own words are quoted with the source.", [c])
        if s["relationships_identity_unverified"]:
            add("circular_not_identified", f"Some recorded links of {ref} to other circulars are not identified with certainty.", [c])
        if s["documented_amendments"]:
            add("amendment_not_located", f"An amendment of {ref} is recorded. Whether it changed this passage is not known.", [c])
        if s["document_id"] in W:
            add("withdrawal_record", f"{ref} was withdrawn on {day(W[s['document_id']])}.", [c])
    for q in ev.gi["source_quality"]:
        cs = [x["citation_id"] for x in q["affected_citations"] if x["citation_id"] in used]
        if cs:
            words = " ".join(f"{'Printed there' if e['document_id'] == q['affected_source']['document_id'] else 'Printed in circular ' + str(e['document_id'])}: \"{e['quote']}\"" for e in q["supporting_evidence"])
            add("source_defect", f"{plain(q['description'])} {words}", cs)
    for r in ev.gi["records"]:
        x = ev.relations["records"].get(r["record_id"])
        if x and facts is not None and x["pair_identity"] != "verified" and (facts or not used):
            add("circular_not_identified", f"A record links {name(x['acting']['document_id'])} to an older circular that is not identified with certainty. It is not used here.")
        if x and r["record_id"] in told and x["establishes_direct_replacement"] == "yes" and not x["date"]["established"]:
            add("date_of_replacement_not_established", "The date of the replacement is not established.")
    missing = {}
    for r in ev.gi["records"]:
        if r["role"] in MISSING:
            missing.setdefault(r["role"], set()).add(r["document_id"])
    for role, ds in missing.items():
        add("text_not_supplied", f"{len(ds)} related circular{'s are' if len(ds) > 1 else ' is'} not used: {MISSING[role] if len(ds) > 1 else MISSING[role].replace('their', 'its').replace('they start', 'it starts')}.")
    if any(f["code"] == "coexisting_editions_order_not_established" for f in ev.gi["constraints"]["findings"]) and any(ev.sources[c]["edition_group"] is not None for c in used):
        add("editions", "Several circulars with the same title are held. Which one took the place of which is not known.")
    add("collection", COLLECTION)
    return out


def build(ev, output, done_reason):
    name, periods, reasons = _Names(ev), _periods(ev), []
    ans, problems = CC.read_output(output, done_reason)
    items = CC.check_answer(ev, ans) if ans else []
    points, confirm, conflicts, notes, theirs, withheld, trace = [], [], [], [], [], 0, []
    for r in items:
        shown, why = True, None
        if r["outcome"] == "violation":
            shown, why = False, "a check found a violation"
        elif r["repeats"]:
            shown, why = False, "repeats an earlier text"
        elif r["outcome"] == "unresolved" and r["field"] != "claims":
            shown, why = False, "a note with something unresolved is not shown"
        withheld += not shown and not r["repeats"]
        trace.append({**r, "shown": shown, "why_not_shown": why})
        if not shown:
            continue
        if r["field"] == "claims":
            segs = _segments_of(ev, r)
            p = {"text": r["text"], "periods": [w for w, ss in periods.values() if segs & set(ss)], "sources": [_source(ev, c) for c in r["cites"]], "_segs": segs, "_r": r}
            if r["outcome"] == "consistent":
                points.append(p)
            else:
                confirm.append({**p, "conditions": _conditions(ev, r)})
        elif r["field"] == "conflicts":
            conflicts.append({"text": r["text"], "sources": [_source(ev, c) for c in r["cites"]]})
        else:
            (notes if r["field"] == "limits" else theirs).append(r["text"])

    asks, facts, open_ = _record_facts(ev, name)
    missing = [{"text": x, "basis": "evidence"} for x in open_]
    support = {}
    if not asks:
        cov = {p["endpoint_role"]: p.get("coverage", "none") for p in ev.gi["constraints"]["period_coverage"]}
        for role, (words, segs) in periods.items():
            of = lambda ps: set().union(*(p["_segs"] for p in ps), set()) & set(segs)
            sure, some = of(points), of(points + confirm)
            support[PERIODS.get(role, role)] = "stated" if sure == set(segs) else "with_a_condition" if some == set(segs) else "for_part_of_it" if some else "none"
            if not some:
                missing.append({"text": f"{words}: " + ("no rule text of that time is held." if cov.get(role) == "none" else "no supported statement was found."), "basis": "evidence"})
            elif some != set(segs):
                missing.append({"text": "Part of the period " + words + ": " + ", ".join(span(ev.segments[i]["first"], ev.segments[i]["last"]) for i in segs if i not in some) + ".", "basis": "evidence"})
            here = [p for p in points + confirm if p["_segs"] & set(segs)]
            groups = {g["category"]: any(ev.compare(c, g["category"], g["detail"])["outcome"] == "match" for p in here for c in p["_r"]["cites"] if c in ev.sources) for g in ev.asked}
            if here and groups and not any(groups.values()):
                missing.append({"text": f"{words}: a rule that is shown to cover {' or '.join(dict.fromkeys(_group(g) for g in groups))} in general.", "basis": "evidence"})
    seen = [CC._stems(x["text"]) for x in missing]
    for t in theirs:
        mine = CC._stems(t)
        if not any(mine and len(mine & s) >= 0.8 * len(mine) for s in seen) or not missing:
            missing.append({"text": t, "basis": "model"})
    used = list(dict.fromkeys(s["id"] for p in [*points, *confirm, *conflicts] for s in p["sources"] if s["id"] in ev.sources))
    limits = _limitations(ev, used, facts, name) + [{"code": "note_of_the_model", "text": t, "sources": []} for t in notes]

    reasons += [k for k, on in (
        ("output_failed", ans is None), ("text_withheld", withheld), ("condition_open", confirm), ("part_not_answered", missing), ("conflict", conflicts),
        ("claim_limit_reached", ans and len(ans["claims"]) == CC.BOUNDS["claims"])) if on]
    told = any("replaced" in f["text"] for f in facts) if asks else False
    if ans is None:
        status = "output_failed"
    elif asks and not told and not points:
        status = "not_answered"
    elif not asks and not points and not confirm:
        status = "not_answered"
    else:
        status = "partly_answered" if reasons else "answered"
    refusal = None
    if status in ("not_answered", "output_failed"):
        codes = ev.gi["constraints"]["refusal_code_candidates"]
        refusal = {"code": "output_failed" if ans is None else codes[0] if codes else "insufficient_evidence",
                   "text": "The answer could not be read, so none of it is shown." if ans is None else "The supplied circulars do not support an answer to this question."}
    for p in points + confirm:
        p.pop("_segs"), p.pop("_r")
    return {"answer_version": ANSWER_BUILD_VERSION, "contract_version": ANSWER2_VERSION, "claim_check_version": CC.CLAIM_CHECK_VERSION, "status": status, "status_reasons": reasons,
            "completeness": "not_assessed", "semantic_support": "not_assessed", "refusal": refusal, "record_facts": facts, "points": points, "points_to_confirm": confirm,
            "conflicts": conflicts, "not_answered": missing, "limitations": limits, "period_support": support, "withheld": withheld,
            "trace": {"output": output, "done_reason": done_reason, "output_problems": problems, "items": trace}}


HEADS = {"answered": "Answer", "partly_answered": "Partial answer", "not_answered": "Not answered", "output_failed": "No answer"}


def render_text(a):
    """What a reader sees. No id, code or row name of the program; withheld texts are counted, not described."""
    refs, out = {}, [HEADS[a["status"]]]

    def mark(sources):
        return " " + "".join(f"[{refs.setdefault((s['reference'], s['clause']), (len(refs) + 1, s))[0]}]" for s in sources) if sources else ""
    out += [a["refusal"]["text"]] if a["refusal"] else []
    if a["record_facts"]:
        out += ["", "From the records:"] + [f"- {f['text']}" for f in a["record_facts"]]
    if a["points"]:
        out += ["", "What the sources state:"] + [f"- {p['text']}{mark(p['sources'])}" for p in a["points"]]
    if a["points_to_confirm"]:
        out += ["", "Only with these conditions:"]
        for p in a["points_to_confirm"]:
            out += [f"- {p['text']}{mark(p['sources'])}"] + [f"  Condition: {c}" for c in p["conditions"]]
    if a["conflicts"]:
        out += ["", "The sources disagree:"] + [f"- {c['text']}{mark(c['sources'])}" for c in a["conflicts"]]
    if a["not_answered"]:
        out += ["", "Not answered:"] + [f"- {x['text']}" for x in a["not_answered"]]
    out += ["", "Limits:"] + [f"- {x['text']}" for x in a["limitations"]]
    if a["withheld"]:
        out.append(f"- {a['withheld']} generated statement{'s were' if a['withheld'] > 1 else ' was'} left out because the evidence does not support {'them' if a['withheld'] > 1 else 'it'}.")
    out.append("- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.")
    if refs:
        out += ["", "Sources:"] + [f"[{n}] {s['reference']}" + (f", \"{s['clause']}\"" if s["clause"] else "") + (f", issued {day(s['issued'])}" if s["issued"] else "")
                                   + (f". Whom it covers, in its own words: \"{s['scope_statement']}\"" if s["scope_statement"] else "") for n, s in refs.values()]
    return "\n".join(out)
