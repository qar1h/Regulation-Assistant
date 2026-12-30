"""Evidence preparation with a role of its own for a passage whose applicability is not established (review of 30 December 2026).

A second instance of `evidence_v2` on the register of `evidence_v3`. Eligibility says which texts may be looked at for a day. **It is no finding that
a rule applied.** So a passage that is limited in time, and whose end is not settled for the days asked about, no longer keeps the role of rule text:

| `role` | `supports_applicable_rule` | when | what the model reads |
|---|---|---|---|
| `applicable_rule_evidence` | yes | the passage is in its settled time, or only one provision of it is open | `rule_text_for_this_period`, with a note where a provision is open |
| `unresolved_applicability_evidence` | no | the **whole** passage is limited in time, and whether it applied then is not established | `background_only`, and the note that says so |
| `historical_context` | no | the whole passage is about a period that its own words had ended | `background_only` |

The passage stays found, cited and quotable: nothing here changes the search, the eligibility or the selection, and nobody gets an end date. The dated
actions of such a passage stay in the status layer, each with its own day. The judgement of the evidence (`sufficiency`) is made again, because an open
passage is no support. Where the same words also stand in a settled source, that source keeps the role, and the open one its note.

`role_problems` finds a role that does not follow from the register. `check` runs it after the checks of before.
"""
import types

from src.generate import evidence as EV
from src.generate import evidence_check as EC
from src.generate import evidence_v2 as _E2
from src.generate import evidence_v3 as E3
from src.generate import status_layer2 as SL2
from src.generate import sufficiency as SU
from src.retrieve import validity as V

EVIDENCE_LAYER_VERSION = "s92-evidence-roles-1"
RULE, UNRESOLVED, PAST = "applicable_rule_evidence", "unresolved_applicability_evidence", "historical_context"
ROLE_OF = {"validity_unresolved": UNRESOLVED, "own_end_passed": PAST}
registries, qualified, scope_index = E3.registries, E3.qualified, E3.scope_index


def _open_cards(bundle, qualified):
    """{card id: role} for the cards of which every source is a whole passage with an open or an ended time."""
    states = {}
    for c, ci, r, s in SL2._held(bundle, qualified):
        if r["scope"] == "chunk":
            states.setdefault(c["card_id"], {}).setdefault(ci["citation_id"], set()).add(s["state"])
    out = {}
    for c in bundle["cards"]:
        mine = states.get(c["card_id"], {})
        if c["citations"] and all(ci["citation_id"] in mine for ci in c["citations"]):
            out[c["card_id"]] = UNRESOLVED if any("validity_unresolved" in x for x in mine.values()) else PAST
    return out


def settle(bundle, qualified, s5):
    """The bundle with the roles that follow from the register, and judged again if one changed."""
    roles = _open_cards(bundle, qualified)
    changed = [c for c in bundle["cards"] if c["role"] == RULE and c["card_id"] in roles]
    for c in changed:
        c.update(role=roles[c["card_id"]], supports_applicable_rule=False)
    if changed:
        bundle["sufficiency"] = SU.assess(bundle, s5)
    return bundle


def role_problems(bundle, qualified):
    """Problems, as text: rule text that is not settled, or an open role without a reason."""
    roles, bad = _open_cards(bundle, qualified), []
    for c in bundle["cards"]:
        want = roles.get(c["card_id"])
        if want and (c["role"] == RULE or c["supports_applicable_rule"]):
            bad.append(f"N: {c['card_id']} is presented as rule text, and whether it applied then is not established")
        if c["role"] == UNRESOLVED and want != UNRESOLVED:
            bad.append(f"N: {c['card_id']} is called open, and the register does not say so")
        if c["supports_applicable_rule"] and c["role"] != RULE:
            bad.append(f"N: {c['card_id']} supports a rule in the role {c['role']}")
    return bad


_M = V._second(_E2, registries=registries, EVIDENCE_LAYER_VERSION=EVIDENCE_LAYER_VERSION)
_prepare, _check = _M.prepare, _M.check


def prepare(result, ann, scope, cfg, expansion=None, known=None):
    b = _prepare(result, ann, scope, cfg, expansion, known)
    return settle(b, qualified(), result["retrieval"] if b["inputs"]["kind"] == "s7" else result)


# The frozen checker prepares the bundle again and compares, and it knows the roles by name.
_M._EC = V._second(EC, EV=types.SimpleNamespace(**{**vars(EV), "prepare": prepare, "CARD_ROLES": (*EV.CARD_ROLES, UNRESOLVED)}))


def check(bundle, result, ann, scope, cfg, expansion=None, known=None):
    return _check(bundle, result, ann, scope, cfg, expansion, known) + role_problems(bundle, qualified())
