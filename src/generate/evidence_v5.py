"""The evidence roles of `evidence_v4` on `status_layer3` (`EVIDENCE_LAYER_VERSION`): a passage with several dated actions is `unresolved_applicability_evidence`
only when none of them was still open. While one is open it stays rule text with its condition, as a passage with one limited provision does.

A second instance. The roles, the judgement of the evidence and the checks are those of `evidence_v4`.
"""
from src.generate import evidence_v4 as _E4
from src.generate import status_layer3 as SL3
from src.retrieve import validity as V

EVIDENCE_LAYER_VERSION = "s93-evidence-roles-2"
_S = V._second(_E4, SL2=SL3, EVIDENCE_LAYER_VERSION=EVIDENCE_LAYER_VERSION)
_S._M.EVIDENCE_LAYER_VERSION = EVIDENCE_LAYER_VERSION            # the frozen layer writes it into the bundle
RULE, UNRESOLVED, PAST = _S.RULE, _S.UNRESOLVED, _S.PAST
registries, qualified, scope_index = _S.registries, _S.qualified, _S.scope_index
prepare, check, role_problems = _S.prepare, _S.check, _S.role_problems
SU = _S.SU


def settle(bundle, qualified, s5):
    _S.SU = SU
    return _S.settle(bundle, qualified, s5)
