"""Revision 3 of the generation component (`COMPONENT_VERSION`): `component2` with the evidence roles of `evidence_v4`.

A second instance. The request, its instructions, format and options, the checks of the statements, the outcomes and the rule for not asking are those of
revision 2. New are three parts: `evidence_v4` (a passage whose time is open is no rule text), `model_view8` (the model reads it as `background_only`)
and `answer_build8` (the reader is told that a text is held and what is open about it).
"""
from src.generate import answer_build8 as AB8
from src.generate import component2 as _C2
from src.generate import evidence_v4 as E4
from src.generate import model_view8 as V8
from src.retrieve import validity as V

COMPONENT_VERSION = "s92-generation-3"
VERSIONS = {**_C2.VERSIONS, "component": COMPONENT_VERSION, "answer_build": AB8.BUILD8_VERSION, "view": V8.VIEW8_VERSION, "evidence_layer": E4.EVIDENCE_LAYER_VERSION}

S = V._second(_C2, COMPONENT_VERSION=COMPONENT_VERSION, VERSIONS=VERSIONS)
S._M = _C2.revised(_C2._C1, COMPONENT_VERSION=COMPONENT_VERSION, VERSIONS=VERSIONS, Generation=_C2.Generation, CheckFailed=_C2.CheckFailed, AB6=AB8, C4=_C2.C5, E2=E4, V6=V8, ST6=_C2.SL2)
MODEL, OPTIONS, OUTCOMES, KIND, Generation, CheckFailed, NOT_A_REASON = S.MODEL, S.OPTIONS, S.OUTCOMES, S.KIND, S.Generation, S.CheckFailed, S.NOT_A_REASON
prepare, from_input, not_asked, conclude, unsupported, failed, interrupted, skipped, sha = S.prepare, S.from_input, S.not_asked, S.conclude, S.unsupported, S.failed, S.interrupted, S.skipped, S.sha
