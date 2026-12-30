"""S9: revision 5 of the claim check (`CLAIM_CHECK_VERSION`): a statement that rests on a passage whose validity is not settled is `unresolved`.

    ev.limited = limited(layer)          # {citation id: the open rows of the status layer}; without it this is revision 4
    items = check_answer(ev, ans, contract)

Every finding of `claim_check4` stays. One is new, `temporary_validity`, for a claim or a conflict that cites such a passage:

- the whole passage is limited in time: always;
- one provision of it is: when the statement holds a figure that only the provision has, or when the rest of the passage does not have
  more of its words than the provision. **In doubt the statement gets the condition.** It never makes a statement wrong and never
  makes one right.

Limits: shared words, not meaning. A statement about the rest that borrows its words from the provision gets the condition without need.
"""
from src.generate import claim_check4 as _C4
from src.generate.claim_check3 import revised

CLAIM_CHECK_VERSION = "s9-claim-check-5"
C4 = revised(_C4)
CC, C2 = C4.CC, C4.C2
C2.CLAIM_CHECK_VERSION = CLAIM_CHECK_VERSION
_check_item = C2.check_item
OPEN = ("validity_unresolved", "own_end_passed")


def limited(layer):
    out = {}
    for x in (layer or {"temporary": []})["temporary"]:
        if x["state"] in OPEN:
            for c in x["citation_ids"]:
                out.setdefault(c, []).append(x)
    return out


def _rests_on(text, passage, marked):
    """Does the statement speak of the marked words of the passage, or can that not be told?"""
    if not marked:
        return True
    one = lambda s: " ".join(s.split())
    passage, marked = one(passage), one(marked)
    rest = passage.replace(marked, "\n")
    q, a, b = C2.quantities(text), C2.quantities(marked), C2.quantities(rest)
    if any(C2._shares({x}, a) and not C2._shares({x}, b) for x in q):
        return True
    mine = C2.terms(text).values()
    has = lambda s: sum(C2._near(t, set(C2.terms(s).values()), 5) for t in mine)
    return has(marked) >= max((has(s) for s in C2.sentences(rest)), default=0)


def check_item(ev, field, text, cites=(), contract=C4.CONTRACT):
    r = _check_item(ev, field, text, cites, contract)
    rows = getattr(ev, "limited", {})
    if field not in ("claims", "conflicts") or not rows:
        return r
    found = list(r["findings"])
    for c in r["cites"]:
        for x in rows.get(c, []):
            if _rests_on(text, ev.sources[c]["text"], x["marked_text"]):
                found.append({"check": "temporary_validity", "outcome": "unresolved", "why": f"{c}: whether this passage applied at that time is not settled ({x['row_id']})", "source": c, "row_id": x["row_id"], "state": x["state"],
                              "condition": x["condition"]})
    return {**r, "findings": found, "outcome": "violation" if r["outcome"] == "violation" else "unresolved" if found else "consistent", "decision": C2._decision(found)}


C2.check_item = check_item                      # `check_answer` of this instance asks this one
CONTRACT = C4.CONTRACT
Evidence2, read_output, check_answer = C2.Evidence2, C2.read_output, C2.check_answer
