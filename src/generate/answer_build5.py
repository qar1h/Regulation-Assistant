"""S8-B r7.3: revision 5 of the answer construction: `answer_build4`, unchanged, on the number reader of `claim_check4` (`BUILD5_VERSION`).

    a = build(Evidence2(gi, labels, relations, names), model_output, done_reason, contract)
    text = render_text(a)

Two places have to know about numbers that are not read:

- the condition that a reader sees beside such a claim names the expression;
- an open part is not called answered while the passage holds such an expression and the claims do not (`open_parts`).

The policy for open parts, start dates and the status is that of r7.2.
"""
from src.generate import answer_build as AB1
from src.generate import answer_build2 as AB21
from src.generate import answer_build3 as AB31
from src.generate import answer_build4 as AB41
from src.generate import claim_check4 as C4
from src.generate import evidence_extract as EX1
from src.generate import open_parts as OP1
from src.generate.claim_check3 import revised

BUILD5_VERSION = "s8-answer-5"
_named = {"CC": C4.CC, "C2": C4.C2}
AB, EX = revised(AB1, CC=C4.CC), revised(EX1, **_named)
AB2 = revised(AB21, AB=AB, EX=EX, **_named)
AB3 = revised(AB31, AB=AB, AB2=AB2, C2=C4.C2)
OP = revised(OP1, AB=AB, C3=C4, **_named)
_AB4 = revised(AB41, AB=AB, EX=EX, AB2=AB2, AB3=AB3, C3=C4, OP=OP, BUILD4_VERSION=BUILD5_VERSION)
_conditions, _left_out = AB2._conditions, OP._left_out


def _with_expressions(ev, r):
    mine = [f for f in r["findings"] if f["check"] == "number_not_read"]
    return _conditions(ev, {**r, "findings": [f for f in r["findings"] if f not in mine]}) + [f"The number \"{f['expression']}\" could not be compared with the source. Read the source for it." for f in mine]


def _left_out_or_unread(claims, source, whole):
    said = {C4._plain(x) for t in claims for x in C4.unread(t)}
    return any(C4._plain(x) not in said for x in C4.unread(source)) or _left_out(claims, source, whole)


AB2._conditions, OP._left_out = _with_expressions, _left_out_or_unread
build, render_text = _AB4.build, AB2.render_text
