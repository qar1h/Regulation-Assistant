"""S8-B r7.2: revision 4 of the answer construction (`BUILD4_VERSION`): C104 and C105, on the checks of `claim_check3`.

    a = build(Evidence2(gi, labels, relations, names), model_output, done_reason, contract)
    text = render_text(a)

The answer is built by the frozen modules of r7.1, as second instances that use the corrected checks. Then two things are decided anew.

**Open parts named by the model** (`open_parts`):

| result | what the reader sees | status |
|---|---|---|
| `established` | nothing: the answer has it | no effect |
| `open` | listed as left open, as before | partial |
| `not_determined` | a limit: it could not be determined whether the statements answer this part | partial, reason `coverage_not_determined`; alone it is no *known* gap |

**`temporal_certainty`** has a `state`, and `start_dates_established` is null when nothing was assessed:

| state | when |
|---|---|
| `not_applicable` | the question is about records, and no passage is used |
| `not_assessed` | no passage is used: no claim was shown, or the output failed |
| `established`, `assumed`, `unresolved` | the same for every used passage: stated by the source; taken from the issue date; several dates, or none known |
| `mixed` | used passages of more than one of these kinds; `sources` and `established_sources` name them |

What an assumed start does to the status is unchanged (`answer_build3`).
"""
from src.generate import answer_build as AB1
from src.generate import answer_build2 as AB21
from src.generate import answer_build3 as AB31
from src.generate import claim_check3 as C3
from src.generate import evidence_extract as EX1
from src.generate import open_parts as OP

BUILD4_VERSION = "s8-answer-4"
AB = C3.revised(AB1, CC=C3.CC)
EX = C3.revised(EX1, CC=C3.CC, C2=C3.C2)
AB2 = C3.revised(AB21, AB=AB, CC=C3.CC, C2=C3.C2, EX=EX)
AB3 = C3.revised(AB31, AB=AB, AB2=AB2, C2=C3.C2)
render_text = AB2.render_text
FROM_ISSUE_DATE = {"assumed_issue_date", "restated_from_older_instrument"}
# the two outcomes of the r7 rule that rested on shared words, or on none
_AGAIN = {None, "a shown statement speaks of all of it"}


def _open_parts(ev, a):
    items = a["trace"]["items"]
    if not any(r["field"] == "claims" and r["shown"] for r in items) and not a["record_facts"]:
        return
    left, doubt = [], []
    for r in items:
        if r["field"] != "not_answered" or r["why_not_shown"] not in _AGAIN:
            continue
        result, why = OP.judge(ev, r["text"], items, a["record_facts"])
        r["coverage"] = result
        r["why_not_shown"] = {OP.OPEN: None, OP.ESTABLISHED: why, OP.NOT_DETERMINED: f"told as uncertain: {why}"}[result]
        r["shown"] = result == OP.OPEN
        (left if result == OP.OPEN else doubt if result == OP.NOT_DETERMINED else []).append(r["text"])
    a["left_open_by_the_output"] = left
    if doubt:
        T, used = AB2.Told(ev), list(dict.fromkeys(c for r in items if r["field"] == "claims" and r["shown"] for c in r["cites"]))
        a["limitations"][-1:-1] = [{"code": "coverage_not_determined", "text": f"It could not be determined whether the statements above answer a part that the generated answer calls open: \"{x}\".", "support": used, "sources": [T.source(c) for c in used]} for x in doubt]
    reasons = [x for x in a["status_reasons"] if x != "open_part_named_by_the_output"] + ["open_part_named_by_the_output"] * bool(left) + ["coverage_not_determined"] * bool(doubt)
    a["status_reasons"], a["completeness"] = reasons, "known_gaps" if set(reasons) - {"coverage_not_determined"} else "not_established"
    if a["status"] in ("answered", "partly_answered"):
        a["status"] = "partly_answered" if reasons else "answered"


def _certainty(ev, a):
    rows = a["temporal_certainty"]["sources"]
    of = {r["source"]: "assumed" if set(r["states"]) <= FROM_ISSUE_DATE else "unresolved" for r in rows}
    used = [s["id"] for p in [*a["points"], *a["points_to_confirm"], *a["conflicts"]] for s in p["sources"] if s["id"] in ev.sources]
    sure = [c for c in dict.fromkeys(used) if c not in of]
    kinds = {*of.values(), *(["established"] if sure else [])}
    state = kinds.pop() if len(kinds) == 1 else "mixed" if kinds else "not_applicable" if ev.gi["task"]["intent"] == "relationship" else "not_assessed"
    a["temporal_certainty"] = {"state": state, "start_dates_established": None if state in ("not_applicable", "not_assessed") else state == "established", "established_sources": sure, "sources": rows}


def build(ev, output, done_reason, contract=C3.CONTRACT):
    a = AB3.build(ev, output, done_reason, contract)
    a["answer_version"] = BUILD4_VERSION
    if a["status"] != "output_failed":
        _open_parts(ev, a)
    _certainty(ev, a)
    return a
