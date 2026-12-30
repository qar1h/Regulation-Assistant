"""S8-B r7.1: revision 3 of the answer construction. One change: what a start date that is not established does (`BUILD3_VERSION`).

    a = build(Evidence2(gi, labels, relations, names), model_output, done_reason, contract)
    text = render_text(a)

r7 called every answer partial as soon as a used source had an assumed start date. But how complete an answer is and how
certain its dates are, are two things. `answer_build2` (frozen) builds the answer; this module decides, for each used
source whose start is not established, what that means for the question. It reads only what is already there: the intent of
the question, the periods, the role of the source and the state of its start date.

| effect | when | status |
|---|---|---|
| `disclosed_assumption` | the question is about the present rule; the start is assumed from the issue date, printed for an older text, or on a publication day not given; and the circular was issued before the day asked about | no effect: the answer can be complete under the assumption, which is told |
| `material` | the question is about a past date or compares periods: that the rule applied then rests on the start | partial |
| `asked` | the question asks when the rule started | partial, and the date is listed as not answered |
| `not_determined` | anything else, such as several printed dates or no known date | partial, and the answer says that the effect could not be determined |

An unestablished start is always told, whatever its effect. The word for the question about a start date is one narrow
pattern (`_STARTS`), beside the intent that the query parser found; a form it does not know is read as an ordinary question.
"""
import re

from src.generate import answer_build as AB
from src.generate import answer_build2 as AB2
from src.generate import claim_check2 as C2
from src.generate.model_view5 import RULE_ROLES

BUILD3_VERSION = "s8-answer-3"
EFFECTS = ("disclosed_assumption", "not_determined", "material", "asked")            # the last one present decides for a limitation
REASONS = {"material": "application_rests_on_unestablished_start", "not_determined": "start_date_effect_not_determined", "asked": "asked_start_date_not_established"}
ASSUMABLE = {"assumed_issue_date", "restated_from_older_instrument", "publication_date_unknown"}
_RULE = r"(?:rules?|circulars?|directions?|instructions?|requirements?|provisions?|guidelines|norms?|limits?|ceilings?|orders?|notifications?)"
_STARTS = re.compile(
    r"\b(?:when|since\s+when|(?:from|on|since)\s+(?:what|which)\s+(?:date|day))\b[^?.;]{0,140}?\b(?:c[ao]me\s+into\s+(?:force|effect)|(?:takes?|took|taken)\s+effect|(?:be|been|become|became|is|was|are|were)\s+effective)\b"
    rf"|\b(?:when|(?:from|on)\s+(?:what|which)\s+(?:date|day))\b[^?.;]{{0,80}}?\b{_RULE}\b[^?.;]{{0,40}}?\b(?:commenced?|start(?:ed)?\s+to\s+apply|beg[ai]n\s+to\s+apply)\b"
    r"|\b(?:effective|commencement)\s+date\b|\bdate\s+of\s+(?:commencement|effect)\b", re.I)
_TAIL = " That the rule applied then"
render_text = AB2.render_text


def asks_for_start(question):
    return _STARTS.search(question) is not None


def _states(s):
    return {u["start_date_state"] for u in s["start_dates"] or [{"start_date_state": "unknown", "established": False}] if not u.get("established")}


def effect(ev, c):
    """(effect, why) of the unestablished start of source `c`."""
    s, t = ev.sources[c], ev.gi["task"]
    first = ev.segments[s["segment_id"]]["first"]
    if t["intent"] != "relationship" and asks_for_start(ev.question):
        return "asked", "the question asks when the rule started"
    if t["intent"] in ("point_in_time", "what_changed") and s["role"] == "applicable_rule_evidence":
        return "material", "that the rule applied at the time asked about rests on its start"
    if t["intent"] == "current" and _states(s) <= ASSUMABLE and s["issue_date"] and s["issue_date"] < first:
        return "disclosed_assumption", "the question is about the present rule, and the circular was issued before the day asked about"
    return "not_determined", "the intent, the role and the state of the start date do not settle it"


def _sources(ev, a):
    used = [s["id"] for p in [*a["points"], *a["points_to_confirm"], *a["conflicts"]] for s in p["sources"] if s["id"] in ev.sources]
    if ev.gi["task"]["intent"] != "relationship" and asks_for_start(ev.question):       # asked for, so told even if no claim is left
        used += [c for c, s in ev.sources.items() if s["role"] in RULE_ROLES and (not ev.asked_groups or any(ev.asked_outcome(c, g)["outcome"] == "match" for g in ev.asked_groups))]
    return [c for c in dict.fromkeys(used) if ev.start_unestablished(ev.sources[c])]


def build(ev, output, done_reason, contract=C2.CONTRACT):
    a = AB2.build(ev, output, done_reason, contract)
    a["answer_version"] = BUILD3_VERSION
    rows = []
    for c in _sources(ev, a):
        s, (e, why) = ev.sources[c], effect(ev, c)
        rows.append({"source": c, "reference": AB._source_name(s), "states": sorted(_states(s)), "assumed_day": s["validity"]["valid_from"] if "assumed_issue_date" in _states(s) else None, "effect": e, "why": why})
    a["temporal_certainty"] = {"start_dates_established": not rows, "sources": rows}
    if a["status"] == "output_failed" or not rows:
        return a
    of = {r["source"]: r["effect"] for r in rows}
    for x in a["limitations"]:
        if x["code"] != "start_date_not_established":
            continue
        e = max((of[c] for c in x["support"]), key=EFFECTS.index)
        asked = " and ".join(dict.fromkeys(w for w, _ in AB._periods(ev).values()))
        x["effect"] = e
        x["text"] = x["text"].split(_TAIL)[0] + {
            "material": x["text"][len(x["text"].split(_TAIL)[0]):], "asked": " The question asks for this date, and an assumption does not answer it.",
            "disclosed_assumption": f" This answer assumes that it had started by {asked}.", "not_determined": f" Whether this changes the answer for {asked} could not be determined."}[e]
    names = {}
    for r in rows:
        if r["effect"] == "asked":
            names.setdefault((r["reference"], r["assumed_day"]), []).append(r["source"])
    a["not_answered"] += [{"code": REASONS["asked"], "text": f"When the rule in {ref} started: no source establishes the date." + (f" The issue date, {AB.day(d)}, is only an assumption." if d else ""), "support": cs} for (ref, d), cs in names.items()]
    # the status, without r7's rule that any unestablished start makes an answer partial
    reasons = [x for x in a["status_reasons"] if x != "start_date_not_established"] + [REASONS[e] for e in REASONS if e in of.values()]
    a["status_reasons"], a["completeness"] = reasons, "known_gaps" if reasons else "not_established"
    if a["status"] in ("answered", "partly_answered"):
        a["status"] = "partly_answered" if reasons else "answered"
    return a
