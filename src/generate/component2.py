"""S9: revision 2 of the generation component (`COMPONENT_VERSION`): the two pure halves, on the reviewed register, and the rule for not asking.

    p = prepare(bundle, registry, known, names, text_of)    # the request, or `p["skip"]` with the reason why nobody is asked
    r = conclude(p, Generation(...))                        # one of the eight outcomes of S8-C
    unsupported(s5), failed(stage, error), interrupted(why) # outcomes without an evidence bundle

A second instance of `component` (S8-C, frozen) with the parts of S9 in the place of its own: `evidence_v3`, `status_layer2`, `model_view7`,
`claim_check5` and `answer_build7`. Outcomes, instructions, output format and options are unchanged. `Component.ask` is not offered here:
the order of the stages belongs to `src/pipeline.py` alone.

**When the model is not asked (`skip`).** Only when a check of the evidence shows that no admissible statement could come out, or when the
question cannot be searched. The reason is one of:

| code | meaning |
|---|---|
| `clarification_required` | a date or period was not read whole, or the question is no question |
| `period_not_covered` | the whole time asked about is after the snapshot or in the future |
| `no_date_given` | the question needs a time and gives none |
| `nothing_citable` | the evidence has no text and no record that may be cited |
| `no_admissible_evidence` | no text is supplied, and no relationship or withdrawal record either |

A withdrawal or relationship record is admissible evidence, for a question about relationships above all: then the model is asked. **None
of these is a reason to skip**: low similarity (no score is read here), incomplete evidence, one part of several that can be answered, a
scope or a validity that is not settled, a conflict, a known defect. `NOT_A_REASON` says so and a test holds it. A skipped question is a
question: `counts_in_the_denominators` is always True.
"""
from src.generate import answer_build7 as AB7
from src.generate import claim_check5 as C5
from src.generate import component as _C1
from src.generate import evidence_v3 as E3
from src.generate import model_view7 as V7
from src.generate import status_layer as _SL1
from src.generate import status_layer2 as SL2
from src.generate.claim_check3 import revised

COMPONENT_VERSION = "s9-generation-2"
MODEL, OPTIONS, OUTCOMES, KIND, Generation, CheckFailed = _C1.MODEL, _C1.OPTIONS, _C1.OUTCOMES, _C1.KIND, _C1.Generation, _C1.CheckFailed
VERSIONS = {**_C1.VERSIONS, "component": COMPONENT_VERSION, "answer_build": AB7.BUILD7_VERSION, "view": V7.VIEW7_VERSION, "status_layer": SL2.STATUS_LAYER2_VERSION, "claim_check": C5.CLAIM_CHECK_VERSION,
            "evidence_layer": E3.EVIDENCE_LAYER_VERSION}
SKIP = {"clarification_required": "The question could not be read with certainty, so nothing was searched and nobody was asked.",
        "period_not_covered": "The whole time asked about lies after the texts that are held.",
        "no_date_given": "The question gives no time, and no answer without a time is built.",
        "nothing_citable": "The checked evidence has no text and no record that may be cited.",
        "no_admissible_evidence": "The checked evidence has no text, and no relationship or withdrawal record."}
NOT_A_REASON = ("low_similarity", "incomplete_evidence", "only_one_part_answerable", "uncertain_applicability", "unresolved_validity", "conflicting_evidence", "known_source_defect")
_OF_UNSUPPORTED = {"needs_clarification": "clarification_required", "invalid_input": "clarification_required", "period_not_covered": "period_not_covered", "no_date_given": "no_date_given"}

_M = revised(_C1, COMPONENT_VERSION=COMPONENT_VERSION, VERSIONS=VERSIONS, Generation=Generation, CheckFailed=CheckFailed, AB6=AB7, C4=C5, E2=E3, V6=V7, ST6=SL2)


def skipped(code, checked):
    return {"code": code, "text": SKIP[code], "checked": checked, "counts_in_the_denominators": True}


def _skip(p):
    """Why the model is not asked, or None. It reads what is there, never how well it fits."""
    gi, cite = p["evidence"]["generation_input"], p["can_cite"]
    records = [r["record_id"] for r in gi["records"] if "relationship_id" in r or "withdrawn_on" in r]
    checked = {"texts": len(gi["evidence"]), "relationship_and_withdrawal_records": records, "may_be_cited": len(cite)}
    if not gi["evidence"] and not records:
        return skipped("no_admissible_evidence", checked)
    if not cite:
        return skipped("nothing_citable", checked)
    return None


def prepare(bundle, registry, known, names, text_of=None):
    p = _M.prepare(bundle, registry, known, names, text_of)
    return _checked({**p, "skip": _skip(p)})


def _empty_layer():
    body = {"temporary": [], "drafts": [], "scope_notes": []}
    return {"status_layer_version": SL2.STATUS_LAYER2_VERSION, **body, "sha256": _SL1._digest(body)}


def from_input(given, layer=None):
    """From a saved input, as in S8-C. Without a layer nothing is known about the time limits of its passages."""
    p = _M.from_input(given, layer or _empty_layer())
    return _checked({**p, "skip": _skip(p)})


def _checked(p):
    if p.pop("worth_asking") != (p["skip"] is None):
        raise CheckFailed("the two readings of the evidence do not agree on whether to ask the model")
    return p


def not_asked(p):
    """The `Generation` for a question that is skipped."""
    return Generation("not_called", code=p["skip"]["code"], detail=p["skip"]["text"])


def conclude(p, generation, trace=None):
    if (generation.state == "not_called") != (p["skip"] is not None):
        raise CheckFailed("a generation without a request, or a request without a generation")
    r = _M.conclude(p, generation, trace)
    r["skipped"] = p["skip"]
    return r


def unsupported(s5):
    r = _M._unsupported(s5)
    if r is not None:
        r["skipped"] = skipped(_OF_UNSUPPORTED[r["code"]], {"retrieval_state": s5["state"]})
    return r


def failed(stage, error):
    return {**_M._failed(stage, error), "skipped": None}


sha = _C1._sha


def interrupted(why):
    text = f"The component is stopped after a safety event: {why}. A person must decide before it goes on." + _C1._NOT_EVIDENCE
    r = _M._result("safety_interruption", text, "component_stopped", None, [{"part": "failure", "text": text, "written_by": "program", "sources": [], "support": ["safety event"]}], {"versions": VERSIONS, "model_called": False})
    return {**r, "skipped": None}
