"""S9: revision 7 of the answer construction (`BUILD7_VERSION`): revision 6 on `claim_check5` and `status_layer2`.

    a = build(Evidence6(gi, labels, relations, names), model_output, done_reason, layer=status_layer2_layer)

A second instance of `answer_build6`. Three things are new, all for passages whose validity is not settled:

- a statement that rests on one is shown under "Only with these conditions", with the condition from the register; the existing reason
  `condition_open` makes the answer partial. It is never shown as a plain statement;
- a quotation of one has the open point `temporary_validity_not_established` (or `temporary_period_over`) beside it, and is no longer
  called plain rule text for the asked group. As before, **a quotation never raises a status**;
- the row under "Temporary provisions" carries `steps`, `continues` and `supporting_sources`, so that each stated day can be followed to
  its quotation and to the official address of the page.

Everything else is that of revision 6, and an answer without such a passage is the same to the letter except for the version names.
"""
from types import SimpleNamespace

from src.generate import answer_build6 as _B6
from src.generate import claim_check5 as C5
from src.generate import evidence_extract2 as _EX2
from src.generate.claim_check3 import revised

BUILD7_VERSION = "s9-answer-7"
CONTRACT = C5.CONTRACT
EX2 = revised(_EX2)                                        # its own instance: the wrapped `reasons` must not reach S8-C
_reasons = EX2.EX.reasons
CODE = {"validity_unresolved": "temporary_validity_not_established", "own_end_passed": "temporary_period_over"}


def _with_validity(ev, c, figures):
    return _reasons(ev, c, figures) + [{"code": CODE[x["state"]], "text": x["condition"], "sources": [c]} for x in getattr(ev, "limited", {}).get(c, [])]


EX2.EX = SimpleNamespace(**{**vars(EX2.EX), "reasons": _with_validity})
M = revised(_B6, EX2=EX2, BUILD6_VERSION=BUILD7_VERSION)
M._AB2.C2 = C5.C2
_conditions, _status_part = M._AB2._conditions, M._status_part


def _with_condition(ev, r):
    mine = [f for f in r["findings"] if f["check"] == "temporary_validity"]
    return list(dict.fromkeys([f["condition"] for f in mine] + (_conditions(ev, {**r, "findings": [f for f in r["findings"] if f not in mine]}) if len(mine) < len(r["findings"]) else [])))


def _with_sources(ev, a, layer):
    _status_part(ev, a, layer)
    rows = {(x["row_id"], x["text"]): x for x in (layer or {"temporary": []})["temporary"]}
    for x in a["temporary_provisions"]:
        y = rows[x["row_id"], x["text"]]
        x.update({k: y.get(k, []) for k in ("steps", "continues", "annual", "supporting_sources")})


M._AB2._conditions, M._status_part = _with_condition, _with_sources
render_text, sentences = M.render_text, M.sentences


def build(ev, output, done_reason, contract=CONTRACT, layer=None):
    ev.limited = C5.limited(layer)
    return M.build(ev, output, done_reason, contract, layer)
