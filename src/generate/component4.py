"""Revision 4 of the generation component (`COMPONENT_VERSION`): `component3` with `evidence_v5` and `status_layer3`, so that a passage with several dated actions
is withdrawn as rule text only after the last of them. Request, instructions, format, options, statement checks and outcomes are unchanged.
"""
from src.generate import component2 as _C2
from src.generate import component3 as _C3
from src.generate import evidence_v5 as E5
from src.generate import status_layer3 as SL3
from src.retrieve import validity as V

COMPONENT_VERSION = "s93-generation-4"
VERSIONS = {**_C3.VERSIONS, "component": COMPONENT_VERSION, "status_layer": SL3.STATUS_LAYER3_VERSION, "evidence_layer": E5.EVIDENCE_LAYER_VERSION}

S = V._second(_C2, COMPONENT_VERSION=COMPONENT_VERSION, VERSIONS=VERSIONS, SL2=SL3)
S._M = _C2.revised(_C2._C1, COMPONENT_VERSION=COMPONENT_VERSION, VERSIONS=VERSIONS, Generation=_C2.Generation, CheckFailed=_C2.CheckFailed, AB6=_C3.AB8, C4=_C2.C5, E2=E5, V6=_C3.V8, ST6=SL3)
MODEL, OPTIONS, OUTCOMES, KIND, Generation, CheckFailed, NOT_A_REASON = S.MODEL, S.OPTIONS, S.OUTCOMES, S.KIND, S.Generation, S.CheckFailed, S.NOT_A_REASON
prepare, from_input, not_asked, conclude, unsupported, failed, interrupted, skipped, sha = S.prepare, S.from_input, S.not_asked, S.conclude, S.unsupported, S.failed, S.interrupted, S.skipped, S.sha
