"""Revision 5 of the generation component (`COMPONENT_VERSION`): `component4` with `model_view9`, so that the model reads how each dated action of a scheme stood.
Evidence roles, instructions, format, options, statement checks, answer and outcomes are those of revision 4.
"""
from src.generate import component2 as _C2
from src.generate import component4 as _C4
from src.generate import model_view9 as V9
from src.generate import status_layer3 as SL3
from src.retrieve import validity as V

COMPONENT_VERSION = "s94-generation-5"
VERSIONS = {**_C4.VERSIONS, "component": COMPONENT_VERSION, "view": V9.VIEW9_VERSION}

S = V._second(_C2, COMPONENT_VERSION=COMPONENT_VERSION, VERSIONS=VERSIONS, SL2=SL3)
S._M = _C2.revised(_C2._C1, COMPONENT_VERSION=COMPONENT_VERSION, VERSIONS=VERSIONS, Generation=_C2.Generation, CheckFailed=_C2.CheckFailed, AB6=_C4.S._M.AB6, C4=_C2.C5, E2=_C4.E5, V6=V9, ST6=SL3)
MODEL, OPTIONS, OUTCOMES, KIND, Generation, CheckFailed, NOT_A_REASON = S.MODEL, S.OPTIONS, S.OUTCOMES, S.KIND, S.Generation, S.CheckFailed, S.NOT_A_REASON
prepare, from_input, not_asked, conclude, unsupported, failed, interrupted, skipped, sha = S.prepare, S.from_input, S.not_asked, S.conclude, S.unsupported, S.failed, S.interrupted, S.skipped, S.sha
