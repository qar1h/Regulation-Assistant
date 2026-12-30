"""S8-B: revision 2 of the answer construction: checked claims, facts of the records, and quoted evidence (`BUILD2_VERSION`).

    a = build(Evidence2(gi, labels, relations, names), model_output, done_reason, contract)
    text = render_text(a)

| part | from | never from |
|---|---|---|
| `points`, `points_to_confirm` | claims that no check rejected, word for word, the second with their conditions | |
| `record_facts` | relationship and withdrawal records, each with its record ids | the model |
| `cells`, `not_answered` | the evidence: one state for each asked period and group | the model |
| `left_open_by_the_output` | the model's own list, as a proposal | |
| `conflicts` | two sources with the same sentence and another figure (`basis: evidence`), then the model's | |
| `disputed_sources` | the source register, for every supplied passage with a known defect | the model |
| `extracts` | `evidence_extract`, when a part has no usable statement | the model |
| `limitations` | the metadata of the sources that are used | the model |
| `trace` | every text of the model with its findings, the raw output, facts without a record | not for the reader |

**States of a cell:** `stated`, `with_condition`, `part_of_period`, `not_interpreted` (text for the group is supplied, no usable
statement came of it), `scope_open`, `not_for_group`, `no_rule_text`.

**Status.** `answered` means that no known gap was found. It is not used when a cell is open, a start date is only assumed, a
claim was left out, a condition or conflict is open, or the output itself names an open part. An extract never raises it.
`completeness` is `known_gaps` or `not_established`, never "complete". `semantic_support` is always `not_assessed`.

**A text that was too long, cut or malformed says nothing about the evidence**, and the reader is told so. Nothing is repaired or asked again.
Every fact added here names a record or a source; one that cannot is kept in `trace["facts_not_shown"]`.
"""
import collections
import re

from src.generate import answer_build as AB
from src.generate import claim_check as CC
from src.generate import claim_check2 as C2
from src.generate import evidence_extract as EX
from src.generate.model_view4 import NAMES, plain
from src.generate.model_view5 import RULE_ROLES, coverage, group_name

BUILD2_VERSION = "s8-answer-2"
day, span = AB.day, AB.span
VERBS = {"consolidation": "consolidated", "amendment": "amended", "partial_withdrawal": "withdrew part of", "replacement_of_whole_document": "replaced"}
FAILED = {"output_truncated": "The generated output reached its length limit and is not complete, so none of it is shown.",
          "output_interrupted": "The generation was stopped before it ended, so none of its output is shown.",
          "invalid_json": "The generated output could not be read, so none of it is shown.",
          "schema_violation": "The generated output does not have the required form, so none of it is shown."}
REFUSAL = {"no_rule_text_supplied": "No rule text of the time asked about is held for this question.",
           "no_text_for_asked_group": "The supplied rule text is not shown to cover the kind of institution asked about.",
           "scope_unsettled": "Whether the supplied rule text covers the kind of institution asked about is not settled.",
           "source_defect": "The printed text on this point has a known defect, so no single rule is given.",
           "interpretation_unsuccessful": "Rule text for this question is supplied, but no usable statement was obtained from it. This does not mean that the circulars are silent.",
           "no_replacement_in_records": "The supplied records do not show a replacement. This does not mean that there is none."}
WITHHELD = {"mechanical": "left out for a technical reason: too long, or cut by the output format. This says nothing about the circulars.",
            "contradicted": "left out because the cited text or record says something else.",
            "unsupported": "left out because it did not pass the comparison with the cited text.",
            "form": "left out because of its form: it held an internal name or a figure in the wrong place.",
            "unresolved": "left out because the check could not settle it."}
ASSERTS = re.compile(r"\b(?:not|no|none|never|cannot|without|unclear|unknown|missing|lack\w*|absent|silent|only|because)\b|n['’]t\b", re.I)


# ---------------------------------------------------------------- sources and records

class Told:
    """Names, sources and provenance of one request."""

    def __init__(self, ev):
        self.ev, self.name = ev, AB._Names(ev)
        self.in_input = {r["record_id"] for r in ev.gi["records"]}

    def about(self, x):
        return self.name(x) if isinstance(x, int) else str(x)

    def relation(self, rid):
        x = self.ev.relations["records"][rid]
        d = x["date"]
        return {"kind": "relationship_record", "id": rid, "relationship_id": x["relationship_id"], "type": x["type"], "statement_kind": x["statement_kind"], "acting": x["acting"]["document_id"],
                "affected": x["affected"]["document_id"], "pair_identity": x["pair_identity"], "date": d["day"], "date_basis": d["basis"], "date_established": bool(d["established"] and d["day"])}

    def withdrawal(self, r):
        return {"kind": "withdrawal_record", "id": r["record_id"], "relationship_id": None, "type": "withdrawal", "acting": None, "affected": r["document_id"], "date": r["withdrawn_on"], "date_established": bool(r["withdrawn_on"])}

    def source(self, i):
        if i in self.ev.sources:
            return {"kind": "passage", **AB._source(self.ev, i)}
        r = self.ev.records[i]
        if "withdrawn_on" in r:
            p = self.withdrawal(r)
            ref = f"Withdrawal record: {self.name(p['affected'])}, " + (f"withdrawn on {day(p['date'])}" if p["date"] else "date not settled")
        elif i in self.ev.relations["records"]:
            p = self.relation(i)
            # the other circular is not identified, so it is not named as if it were
            other = self.name(p["affected"]) if p["pair_identity"] == "verified" else "an older circular that is not identified with certainty"
            when = f"{day(p['date'])}, " + ("established" if p["date_established"] else "not established") if p["date"] else "not known"
            ref = f"Relationship record {p['relationship_id']}: {self.name(p['acting'])} {VERBS.get(p['type'], 'acted on')} {other}. Date: {when}"
        else:
            p = {"kind": "record", "id": i, "relationship_id": None}
            ref = f"Record of {self.name(r['document_id'])}"
        return {**p, "document_id": p.get("acting") or p.get("affected"), "reference": ref, "title": None, "clause": None, "issued": None, "scope_statement": None}


def _record_facts(ev, T):
    """(is a replacement asked about, facts, facts without a record, open points)."""
    R, t, facts, lost, gaps, done = ev.relations["records"], ev.gi["task"], [], [], [], set()
    asks = t["intent"] == "relationship" or t["wants_official_link"] or CC._REPLACE.search(t["question"]["text"]) is not None
    if not asks:
        return False, [], [], []

    def tell(kind, text, provenance):
        ok = bool(provenance) and all(p["id"] in T.in_input and p.get("pair_identity", "verified") == "verified" for p in provenance)
        (facts if ok else lost).append({"kind": kind, "text": text[0].upper() + text[1:], "provenance": provenance, "records": [p["id"] for p in provenance]})
    for a in ev.relations["assessments"]:
        for r in a["stated_by"]:
            p = T.relation(r)
            tell("replacement", f"{T.name(p['acting'])} replaced {T.name(p['affected'])}" + (f" on {day(p['date'])}." if p["date_established"] else ". The records do not establish the date."), [p])
        for kind, rs in a["other_records"].items():
            ps = [T.relation(r) for r in rs]
            one = len(ps) == 1
            when = f" on {day(ps[0]['date'])}" if one and ps[0]["date_established"] else ""
            note = " The records do not establish the date." if one and not ps[0]["date_established"] else ""
            names = [T.name(p["acting"]) for p in ps]
            tell(kind, f"{', '.join(names[:-1]) + ' and ' if len(names) > 1 else ''}{names[-1]}{' each' if len(names) > 1 else ''} {VERBS.get(kind, 'acted on')} {T.about(a['about'])}{when}."
                 + note + (" The records do not call this a replacement." if one else " The records call none of these a replacement."), ps)
        if not any(f["kind"] == "replacement" and f["provenance"][0]["affected"] == a["about"] for f in facts):
            rs = [r for x in a["other_records"].values() for r in x] + a["pair_not_identified"] + a["withdrawn"]
            gaps.append({"code": "no_replacement_in_records", "text": f"Which circular replaced {T.about(a['about'])}: the supplied records do not show one. This does not mean that there is none.",
                         "support": rs or ["no record is supplied"]})
    if not ev.relations["assessments"]:
        gaps.append({"code": "no_replacement_in_records", "text": "The replacement asked about: no usable record is supplied. This does not mean that there is none.", "support": ["no record is supplied"]})
    for r in ev.gi["records"]:
        if "withdrawn_on" in r and r["document_id"] not in done:
            done.add(r["document_id"])
            who = T.name(r["document_id"])
            tell("withdrawal", f"{who} was withdrawn on {day(r['withdrawn_on'])}. The withdrawal record names no replacement." if r["withdrawn_on"] else f"A withdrawal of {who} is recorded. Its date is not settled.", [T.withdrawal(r)])
    return True, facts, lost, gaps


# ---------------------------------------------------------------- claims

def _sentence(ev, c, text):
    """The source sentence with the same figure, if there is exactly one and it stands in the passage as it is."""
    xs = [s for s in C2._of_the_same_figure(ev, text, [c]) if C2._MARK.search(s) and s in ev.sources[c]["text"] and len(s) <= 700]
    return xs[0] if len(xs) == 1 else None


def _conditions(ev, r):
    out, src = [], [c for c in r["cites"] if c in ev.sources]
    old = [f for f in r["findings"] if f["check"] in ("institution", "role", "atomic", "defect", "edition", "replacement", "record", "withdrawal", "absence")]
    out += AB._conditions(ev, {**r, "findings": old})
    for f in r["findings"]:
        k = f["check"]
        if k == "direction_lost":
            out.append(f"The source gives {f['figure']} as a {'minimum' if f['bound'] == 'low' else 'maximum'}.")
        elif k == "condition_lost":
            q = next(filter(None, (_sentence(ev, c, r["text"]) for c in src)), None)
            out.append("The source has a condition or an exception that this statement leaves out." + (f" It says: \"{q}\"" if q else " Read the clause."))
        elif k == "subject":
            out.append(f"The cited text does not use these words of the question: {', '.join(f['words'])}.")
        elif k == "joined":
            out.append("It joins words of different clauses. Read each source for its own part.")
        elif k == "wording":
            out.append("Most of its words are not in the cited text.")
        elif f not in old:
            out.append("One automatic check left a point of this statement open.")
    return list(dict.fromkeys(out))


# ---------------------------------------------------------------- periods and groups

def _cells(ev, shown):
    """One state for each asked period and group. `shown` are the claims that reach the reader."""
    out = []
    for role, (words, segs) in AB._periods(ev).items():
        for a in ev.asked_groups or [None]:
            ps = [p for p in shown if a is None or (not p["_r"]["groups"] or a["category"] in p["_r"]["groups"])
                  and any(ev.asked_outcome(c, a)["outcome"] == "match" for c in p["_r"]["cites"] if c in ev.sources)]
            of = lambda xs: set().union(*(p["_segs"] for p in xs), set()) & set(segs)
            sure, some = of([p for p in ps if p["_r"]["outcome"] == "consistent"]), of(ps)
            rest = [i for i in segs if i not in some]
            rule = [c for c, s in ev.sources.items() if s["segment_id"] in rest and s["role"] in RULE_ROLES]
            states = {next(st for b, st in coverage(ev, i) if b is a) if a else "covered" if any(ev.sources[c]["segment_id"] == i for c in rule) else "no_text" for i in rest}
            unclear = any(ev.labels[c]["state"] in AB.SCOPE_STATES for c in rule)
            state = "stated" if sure == set(segs) else "with_condition" if not rest else "part_of_period" if some else "no_rule_text" if states == {"no_text"} else \
                "not_interpreted" if "covered" in states else "scope_open" if "part" in states or unclear else "not_for_group"
            out.append({"period": words, "role": role, "group": group_name(a) if a else None, "state": state, "_segs": segs, "_rest": rest, "_rule": rule, "category": a["category"] if a else None})
    return out


def _gap(ev, c):
    who, p = c["group"], c["period"]
    stated = dict.fromkeys(NAMES.get(g["category"], g["raw"]) + (f" ({g['narrowed_by']})" if g["narrowed_by"] else "") for x in c["_rule"] for g in ev.labels[x]["stated_categories"])
    text = {"no_rule_text": f"{p}: no rule text of that time is held.",
            "not_for_group": f"{p}: the supplied rule text is stated for {', '.join(stated) or 'others'}. It is not shown to cover {who}.",
            "scope_open": f"{p}: whether the supplied rule text covers {who} as asked is not settled. Its circulars say whom they cover.",
            "not_interpreted": f"{p}: rule text" + (f" that covers {who}" if who else "") + " is supplied, but no usable statement was obtained from it.",
            "part_of_period": f"Part of the period {p}" + (f", for {who}" if who else "") + ": " + ", ".join(span(ev.segments[i]["first"], ev.segments[i]["last"]) for i in c["_rest"]) + "."}.get(c["state"])
    return text and {"code": c["state"], "text": text, "support": c["_rule"] or c["_rest"]}


def _parts_left_out(ev, items, shown):
    """The words of the question that a rejected claim took from another clause, unless a shown claim speaks of them. Never the claim itself."""
    out, asked = [], C2.terms(ev.question)
    for r in items:
        for f in r["findings"] if r["field"] == "claims" and r["outcome"] == "violation" else []:
            if f["check"] != "subject" or f["outcome"] != "violation":
                continue
            taken = [C2._stem(w) for x in f["words"] for w in x.split()]
            words = [w for w, t in asked.items() if C2._near(t, taken, 5)]
            if words and not any(all(C2._near(asked[w], set(C2.terms(p["text"]).values()), 5) for w in words) for p in shown):
                m = re.search(r"\b" + r"\W+".join(map(re.escape, words)) + r"\b", ev.question, re.I)
                g = {"code": "part_without_statement", "text": f"The part of the question about \"{m[0] if m else ', '.join(words)}\": no statement on it passed the checks. This does not show that the circulars are silent.",
                     "support": [c for c in r["cites"] if c in ev.sources]}
                out += [g] if g["text"] not in [x["text"] for x in out] else []
    return out


def _open_lines(items, shown, gaps, cells, asks):
    """The model's `not_answered` lines that may be shown as proposals. Writes the reason into the others."""
    out = []
    claims = [(set(C2.terms(p["text"]).values()), set(p["_r"]["groups"]), [d for d, _ in CC.dates(p["text"])]) for p in shown]
    for r in items:
        if r["field"] != "not_answered":
            continue
        mine = C2.terms(r["text"]).values()
        groups = set(r["groups"])
        same_cell = [c for c in cells if c["state"] not in ("stated", "with_condition") and c["category"] in groups and (c["period"].lower() in r["text"].lower() or len({x["period"] for x in cells}) == 1)]
        why = "it did not pass the checks" if r["outcome"] == "violation" else "repeats an earlier text" if r["repeats"] else \
            "it says something about the sources, which only the evidence can show" if ASSERTS.search(r["text"]) else \
            "the evidence already shows this gap" if same_cell or (asks and gaps and CC._REPLACE.search(r["text"])) else \
            "a shown statement speaks of all of it" if mine and any(all(C2._near(t, own, 5) for t in mine) and groups <= who and all(any(CC._fits(d, e) for e in when) for d, _ in CC.dates(r["text"]))
                                                                  for own, who, when in claims) else \
            "it is the whole question" if not shown and gaps else None
        r["why_not_shown"] = why
        if why is None:
            out.append(r["text"])
    return out


# ---------------------------------------------------------------- what the evidence itself leaves open

def _limitations(ev, T, used, facts, cells):
    out, W = [], {r["document_id"]: r for r in ev.gi["records"] if r.get("withdrawn_on")}

    def add(code, text, support):
        old = next((x for x in out if (x["code"], x["text"]) == (code, text)), None)
        if old:
            old["support"] += [s for s in support if s not in old["support"]]
        else:
            out.append({"code": code, "text": text, "support": list(support)})
    told = {i for f in facts for i in f["records"]}
    asked = " and ".join(dict.fromkeys(c["period"] for c in cells))
    for c in used:
        s, lb, ref = ev.sources[c], ev.labels[c], AB._source_name(ev.sources[c])
        if ev.start_unestablished(s):
            us = [u for u in s["start_dates"] or [{"start_date_state": "unknown"}] if not u.get("established")]
            why = dict.fromkeys(AB.START[u["start_date_state"]] + (f", {day(u['effective_from'])}" if u["start_date_state"] == "assumed_issue_date" and u.get("effective_from") else "") for u in us)
            add("start_date_not_established", f"The start date of the rule in {ref} is not established: {'; '.join(why)}." + (f" That the rule applied then ({asked}) rests on this." if asked else ""), [c])
        if s["mutable"] is not False:
            at = [day(x) for x in s["text_as_of"] or []]
            add("revised_in_place", f"The text of {ref} is revised in place. " + (f"The text used is that of {', '.join(at)}." if at else "Which version the text shows is not recorded."), [c])
        if lb["state"] in AB.SCOPE_STATES:
            add("scope_not_established", f"{ref}: {AB.SCOPE_STATES[lb['state']]}", [c])
        part = any(g["narrowed_by"] for g in lb["stated_categories"]) and not any(ev.asked_outcome(c, a)["outcome"] == "match" for a in ev.asked_groups)
        if lb["excluded"] or lb["partly"] or lb["limited_to"] or lb["exceptions_not_located"] or part:
            add("scope_has_conditions", f"{ref} covers some institutions only in part or not at all. Its own words are quoted with the source.", [c])
        if s["relationships_identity_unverified"]:
            add("circular_not_identified", f"Some recorded links of {ref} to other circulars are not identified with certainty.", [c])
        if s["documented_amendments"]:
            add("amendment_not_located", f"An amendment of {ref} is recorded. Whether it changed this passage is not known.", [c])
        if s["document_id"] in W and W[s["document_id"]]["record_id"] not in told:
            w = W[s["document_id"]]
            add("withdrawal_record", f"{ref} was withdrawn on {day(w['withdrawn_on'])}.", [w["record_id"]])
    if facts:
        for rid, x in ev.relations["records"].items():
            if x["pair_identity"] != "verified" and rid in T.in_input:
                add("circular_not_identified", f"A record links {T.name(x['acting']['document_id'])} to an older circular that is not identified with certainty. It is not used here.", [rid])
    missing = {}
    for r in ev.gi["records"]:
        if r["role"] in AB.MISSING:
            missing.setdefault(r["role"], {}).setdefault(r["document_id"], []).append(r["record_id"])
    for role, ds in missing.items():
        many, few = len(ds) > 1, sorted(ds)[:8]
        why = AB.MISSING[role] if many else AB.MISSING[role].replace("their", "its").replace("they start", "it starts")
        add("text_not_supplied", f"{len(ds)} related circular{'s are' if many else ' is'} not used: {why} (circular{'s' if many else ''} {', '.join(map(str, few))}"
            + (f" and {len(ds) - len(few)} more" if len(ds) > len(few) else "") + ").", [i for d in ds.values() for i in d])
    same = [c for c in used if ev.sources[c]["edition_group"] is not None]
    if same and any(f["code"] == "coexisting_editions_order_not_established" for f in ev.gi["constraints"]["findings"]):
        add("editions", "Several circulars with the same title are held. Which one took the place of which is not known.", same)
    out.append({"code": "collection", "text": AB.COLLECTION, "support": []})
    return out


def _disputed(ev, T, used):
    """Known defects of supplied passages, from the register alone."""
    out, words = [], EX.subject_words(ev)
    for q in ev.gi["source_quality"]:
        cs = [x["citation_id"] for x in q["affected_citations"] if x["citation_id"] in ev.sources]
        first = list({(ev.sources[c]["document_id"], ev.sources[c]["clause_ref"]): c for c in reversed(cs)}.values())
        near = any(c in used or (words and len(EX._shared(words, f"{ev.sources[c]['text']} {ev.sources[c]['clause_ref'] or ''}")) >= EX.MIN_SHARE * len(words)) for c in cs)
        out.append({"registry_id": q["registry_id"], "status": q["status"], "text": plain(q["description"]), "sources": [T.source(c) for c in first], "affected": cs, "bears_on_the_question": near,
                    "printed": [{"document_id": e["document_id"], "role": e["role"], "quote": e["quote"], "disputed": e["role"] == "printed_text"} for e in q["supporting_evidence"]]})
    return out


def _evidence_conflicts(ev, T, used):
    words, done, out = EX.subject_words(ev), set(), []
    for c, xs in EX.other_figures(ev).items():
        for d, mine, other in xs:
            key = frozenset(((ev.sources[c]["document_id"], mine), (ev.sources[d]["document_id"], other)))
            if key in done or not (c in used or d in used or (words and len(EX._shared(words, mine)) >= EX.MIN_SHARE * len(words))):
                continue
            done.add(key)
            say = lambda i, s: f"{AB._source_name(ev.sources[i])} says: \"{s}\"" if len(s) <= 700 else f"{AB._source_name(ev.sources[i])} gives another figure in its clause \"{ev.sources[i]['clause_ref']}\"."
            out.append({"text": f"{say(c, mine)} {say(d, other)} Which one governs is not shown.", "sources": [T.source(c), T.source(d)], "basis": "evidence"})
    return out


# ---------------------------------------------------------------- the answer

def build(ev, output, done_reason, contract=C2.CONTRACT):
    T = Told(ev)
    ans, failure = C2.read_output(output, done_reason, contract)
    items = C2.check_answer(ev, ans, contract) if ans else []
    asks, facts, lost, gaps = _record_facts(ev, T)
    told = {i for f in facts for i in f["records"]}
    shown, conflicts, withheld = [], [], collections.Counter()
    for r in items:
        why = None
        if r["field"] == "limits":
            why = "a limit written by the model is never shown"
        elif r["field"] != "not_answered":
            if r["outcome"] == "violation":
                why = {"mechanical": "too long or cut: a technical reason", "form": "its form"}.get(r["decision"], f"a check found it {r['decision']}")
                withheld[r["decision"]] += 1
            elif r["repeats"]:
                why = "repeats an earlier text"
            elif r["cites"] and set(r["cites"]) <= told and all(c in ev.relations["records"] or "withdrawn_on" in ev.records[c] for c in r["cites"]):
                why = "the records already say this"
            elif r["field"] == "conflicts" and r["outcome"] != "consistent":
                why = "a conflict with something unresolved is not shown"
                withheld["unresolved"] += 1
        r["why_not_shown"] = why
        if why is None and r["field"] == "claims":
            shown.append({"text": r["text"], "sources": [T.source(c) for c in r["cites"]], "conditions": _conditions(ev, r) if r["outcome"] == "unresolved" else [], "_segs": AB._segments_of(ev, r), "_r": r})
        elif why is None and r["field"] == "conflicts":
            conflicts.append({"text": r["text"], "sources": [T.source(c) for c in r["cites"]], "basis": "output"})
    periods = AB._periods(ev)
    for p in shown:
        p["periods"] = [w for w, ss in periods.values() if p["_segs"] & set(ss)]
    used = list(dict.fromkeys(s["id"] for p in [*shown, *conflicts] for s in p["sources"] if s["id"] in ev.sources))
    cells = [] if asks else _cells(ev, shown)
    gaps += filter(None, (_gap(ev, c) for c in cells))
    gaps += _parts_left_out(ev, items, shown)
    open_ = _open_lines(items, shown, gaps, cells, asks)
    own = _evidence_conflicts(ev, T, used)
    conflicts = own + [c for c in conflicts if not any({s["id"] for s in c["sources"]} <= {s["id"] for s in o["sources"]} for o in own)]
    disputed = _disputed(ev, T, used)

    # quoted evidence for what has no usable statement. Never for a question about records
    forced = set() if asks else {i for i in ev.segments} if failure else {i for r in items if r["field"] == "claims" and r["outcome"] == "violation" for i in r["periods"] or ev.segments}
    wanted = forced | {i for c in cells if c["state"] not in ("stated", "with_condition", "no_rule_text") for i in c["_rest"]}
    chosen = EX.select(ev, [i for i in ev.segments if i in wanted]) if wanted else {"extracts": [], "not_quoted": [], "left_out": []}
    extracts = [x for x in chosen["extracts"] if forced & set(x["periods"]) or not {s["id"] for s in x["sources"]} & set(used)]
    for x in extracts:
        x["periods"] = [w for w, ss in periods.values() if set(x["periods"]) & set(ss)]

    limits = _limitations(ev, T, used, facts, cells)
    reasons = [k for k, on in (
        ("output_failed", failure), ("part_not_answered", gaps), ("statement_left_out", withheld), ("condition_open", any(p["conditions"] for p in shown)), ("conflict", conflicts),
        ("source_defect", any(d["bears_on_the_question"] for d in disputed)), ("start_date_not_established", any(x["code"] == "start_date_not_established" for x in limits)),
        ("open_part_named_by_the_output", open_), ("claim_limit_reached", ans and len(ans["claims"]) == C2.BOUNDS["claims"])) if on]
    something = shown or any(f["kind"] == "replacement" for f in facts)
    status = "output_failed" if failure else "not_answered" if not something else "partly_answered" if reasons else "answered"
    refusal = None
    if failure:
        refusal = {"code": failure["kind"], "text": FAILED[failure["kind"]] + " This says nothing about the circulars."}
    elif status == "not_answered":
        states = {c["state"] for c in cells}
        code = "no_replacement_in_records" if asks else "no_rule_text_supplied" if states <= {"no_rule_text"} else "source_defect" if "source_defect" in reasons else \
            "interpretation_unsuccessful" if "not_interpreted" in states else "scope_unsettled" if "scope_open" in states else "no_text_for_asked_group"
        refusal = {"code": code, "text": REFUSAL[code]}
    for p in shown:
        p.pop("_segs"), p.pop("_r")
    cells = [{k: v for k, v in c.items() if k[0] != "_"} for c in cells]
    return {"answer_version": BUILD2_VERSION, "contract_version": contract, "claim_check_version": C2.CLAIM_CHECK_VERSION, "extract_version": EX.EXTRACT_VERSION,
            "status": status, "status_reasons": reasons, "completeness": "known_gaps" if reasons else "not_established", "semantic_support": "not_assessed", "refusal": refusal,
            "record_facts": [{**f, "sources": [T.source(i) for i in f["records"]]} for f in facts], "points": [p for p in shown if not p["conditions"]], "points_to_confirm": [p for p in shown if p["conditions"]],
            "cells": cells, "conflicts": conflicts, "disputed_sources": disputed, "extracts": extracts, "not_quoted": chosen["not_quoted"], "not_answered": gaps, "left_open_by_the_output": open_,
            "limitations": [{**x, "sources": [T.source(i) for i in x["support"] if i in ev.sources or (i in ev.records and x["code"] != "text_not_supplied")]} for x in limits], "withheld": dict(withheld),
            "trace": {"output": output, "done_reason": done_reason, "output_failure": failure, "items": [{**r, "shown": r["why_not_shown"] is None} for r in items], "facts_not_shown": lost, "passages_left_out": chosen["left_out"]}}


HEAD_OF = {"rule_text_for_asked_group": "Rule text supplied for this question, word for word. It was not turned into an answer here:",
           "reference": "For reference only, word for word. It was not turned into an answer here, and something about it is open:",
           "defective_text": "Text with a known defect, word for word. Do not read the disputed words as the rule. It was not turned into an answer here:"}


def render_text(a):
    """What a reader sees. No id, code or row name of the program."""
    refs, out = {}, [AB.HEADS[a["status"]]]

    def mark(sources):
        ms = [refs.setdefault((s["reference"], s["clause"]), (len(refs) + 1, s))[0] for s in sources]
        return " " + "".join(f"[{n}]" for n in dict.fromkeys(ms)) if ms else ""

    def part(head, lines):
        if lines:
            out.extend(["", head, *lines])
    out += [a["refusal"]["text"]] if a["refusal"] else []
    part("From the records:", [f"- {f['text']}{mark(f['sources'])}" for f in a["record_facts"]])
    part("What the sources state:", [f"- {p['text']}{mark(p['sources'])}" for p in a["points"]])
    part("Only with these conditions:", [ln for p in a["points_to_confirm"] for ln in [f"- {p['text']}{mark(p['sources'])}", *(f"  Condition: {c}" for c in p["conditions"])]])
    part("The sources disagree:", [f"- {c['text']}{mark(c['sources'])}" for c in a["conflicts"]])
    lines = []
    for d in a["disputed_sources"]:
        lines.append(f"- {d['text']} This is not settled, and nothing here corrects it.{mark(d['sources'])}")
        lines += [f"  {'Disputed words, not a rule' if e['disputed'] else 'Compare circular ' + str(e['document_id'])}: \"{e['quote']}\"" for e in d["printed"]]
    part("A supplied text has a known defect:", lines)
    for kind in EX.KINDS:
        lines = []
        for x in (x for x in a["extracts"] if x["kind"] == kind):
            s, d = x["sources"][0], x["dates"]
            start = next((u["effective_from"] for u in d["start_dates"] or [] if u.get("established")), None)
            facts = [f"Supplied for {' and '.join(x['periods'])}." if x["periods"] else "", f"Start date {day(start)}, established." if d["start_established"] and start else "",
                     f"Used here only for dates before {day(d['valid_until'])}." if d["valid_until"] else "", f"The text is that of {', '.join(day(t) for t in d['text_as_of'] or [])}." if d["revised_in_place"] and d["text_as_of"] else ""]
            lines += [f"- {s['reference']}" + (f", \"{s['clause']}\"" if s["clause"] else "") + f".{mark(x['sources'])} " + " ".join(filter(None, facts)), *(f"  Open: {r['text']}" for r in x["reasons"] if r["code"] != "known_defect"), f"  Text: \"{x['text']}\""]
        part(HEAD_OF[kind], lines)
    if a["extracts"] and a["not_quoted"]:
        nq = a["not_quoted"]
        part("Also supplied, not quoted:", [f"- {x['sources'][0]['reference']}" + (f", \"{x['sources'][0]['clause']}\"" if x["sources"][0]["clause"] else "") + f" ({x['characters']:,} characters): {x['why']}.{mark([{**x['sources'][0], 'scope_statement': None}])}" for x in nq[:5]]
             + ([f"- {len(nq) - 5} more passage{'s' if len(nq) > 6 else ''}."] if len(nq) > 5 else []))
    part("Not answered:", [f"- {x['text']}" for x in a["not_answered"]])
    part("Left open by the generated answer. This does not show that the sources are silent:", [f"- {x}" for x in a["left_open_by_the_output"]])
    lines = [f"- {x['text']}{mark(x['sources'])}" for x in a["limitations"]]
    lines += [f"- {n} generated statement{'s were' if n > 1 else ' was'} {WITHHELD[k] if n == 1 else WITHHELD[k].replace('it held', 'they held').replace('because it did', 'because they did').replace('settle it', 'settle them').replace('its form', 'their form')}"
              for k, n in a["withheld"].items()]
    lines.append("- Whether every part of the question is answered was not checked." if a["completeness"] == "not_established" else "- Other parts of the question may be open too. That was not checked.")
    lines.append("- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.")
    part("Limits:", lines)
    part("Sources:", [f"[{n}] {s['reference']}" + (f", \"{s['clause']}\"" if s["clause"] else "") + (f", issued {day(s['issued'])}" if s["issued"] else "")
                      + (f". Whom it covers, in its own words: \"{s['scope_statement']}\"" if s["scope_statement"] else "") for n, s in refs.values()])
    return "\n".join(out)
