"""Revision 8 of the answer construction (`BUILD8_VERSION`): revision 7 for the roles of `evidence_v4`.

    a = build(Evidence6(gi, labels, relations, names), model_output, done_reason, layer=status_layer2_layer)

A second instance of `answer_build7`. For a passage in the role `unresolved_applicability_evidence`:

- it can still be quoted where no statement was obtained, for reference only and with its open point, as before;
- a statement from it still has the condition of the register, told once and not a second time as "background text";
- in a comparison the open point is told for its own period. Before, a passage quoted for both days showed only the points of the first, and the row under
  "Temporary provisions" did not say which of the two days is open;
- a period for which only such passages are held has the state `time_not_settled`. The reader is told that a text is held and that whether it applied is
  not established, and not that no text is held. If nothing else can be said, that is the reason (`validity_not_settled`).

Everything else is that of revision 7, and an answer without such a passage is the same to the letter except for the version names.
"""
from contextlib import contextmanager

from src.generate import answer_build7 as _B7
from src.generate.evidence_v4 import RULE, UNRESOLVED
from src.retrieve import validity as V

BUILD8_VERSION = "s92-answer-8"
OPEN_TIME = "time_not_settled"
WHY = "Whether the supplied text applied at the time asked about is not established. This is no statement that a rule ended or continued."

S = V._second(_B7)                                          # its own instances of the frozen parts
S.M.BUILD6_VERSION = BUILD8_VERSION
CONTRACT, render_text, sentences = S.CONTRACT, S.render_text, S.sentences
_AB2 = S.M._AB2
_conditions, _cells, _gap = _AB2._conditions, _AB2._cells, _AB2._gap


@contextmanager
def _as_before(ev):
    """For the functions that choose and compare passages: an open passage is one of them, as in revision 7."""
    was = {c: s for c, s in ev.sources.items() if s["role"] == UNRESOLVED}
    ev.sources.update({c: {**s, "role": RULE} for c, s in was.items()})
    try:
        yield
    finally:
        ev.sources.update(was)


def _choosing(f):
    def g(ev, *a, **k):
        with _as_before(ev):
            return f(ev, *a, **k)
    return g


def _with_condition(ev, r):
    told = {f["source"] for f in r["findings"] if f["check"] == "temporary_validity"}
    return _conditions(ev, {**r, "findings": [f for f in r["findings"] if not (f["check"] == "role" and f.get("source") in told and ev.sources[f["source"]]["role"] == UNRESOLVED)]})


def _with_open_time(ev, shown):
    out = _cells(ev, shown)
    for c in out:
        held = [i for i, s in ev.sources.items() if s["role"] == UNRESOLVED and s["segment_id"] in c["_rest"]]
        if c["state"] == "no_rule_text" and held:
            c.update(state=OPEN_TIME, _rule=held)
    return out


def _with_open_gap(ev, c):
    if c["state"] != OPEN_TIME:
        return _gap(ev, c)
    held = list(dict.fromkeys(S.M.AB._source_name(ev.sources[i]) for i in c["_rule"]))
    return {"code": OPEN_TIME, "text": f"{c['period']}: a text is held, and whether it applied then is not established: {'; '.join(held)}. No rule text that is shown to have applied then is held.", "support": c["_rule"]}


S.EX2.select = _choosing(S.EX2.select)
_AB2._evidence_conflicts = _choosing(_AB2._evidence_conflicts)
_AB2._conditions, _AB2._cells, _AB2._gap = _with_condition, _with_open_time, _with_open_gap


def _with_its_period(ev, a, layer):
    """Which of the periods asked about an open point belongs to, where it is not all of them."""
    when = lambda ids: " and ".join(S.M._when(ev, ids))
    limited, told = getattr(ev, "limited", {}), {}
    for x in (layer or {"temporary": []})["temporary"]:
        told.setdefault((x["row_id"], x["text"]), set()).update(x["segment_ids"])
    for x in a["temporary_provisions"]:
        ids = told.get((x["row_id"], x["text"]), set())
        if x["state"] in S.CODE and ids and len(ids) < len(ev.segments):
            x["text"] = f"For {when(ids)}. {x['text']}"
    for x in a["extracts"]:
        rows = {}
        for s in x["sources"]:
            for y in limited.get(s["id"], []):
                rows.setdefault((y["state"], y["condition"]), []).append(s["id"])
        if not rows or len(x["periods"]) < 2:
            continue
        x["reasons"] = [r for r in x["reasons"] if r["code"] not in S.CODE.values()]
        for (state, condition), ids in rows.items():
            mine = {ev.sources[i]["segment_id"] for i in ids}
            x["reasons"].append({"code": S.CODE[state], "text": (f"For {when(mine)}: " if len(mine) < len(x["periods"]) else "") + condition, "sources": ids})
        x["kind"] = S.EX2.KINDS[1] if x["kind"] == S.EX2.KINDS[0] else x["kind"]


def build(ev, output, done_reason, contract=CONTRACT, layer=None):
    a = S.build(ev, output, done_reason, contract, layer)
    _with_its_period(ev, a, layer)
    states = {c["state"] for c in a["cells"]}
    if a["status"] == "not_answered" and OPEN_TIME in states <= {OPEN_TIME, "no_rule_text"} and a["refusal"]["code"] == "no_text_for_asked_group":
        a["refusal"] = {"code": "validity_not_settled", "text": WHY}
    return a
