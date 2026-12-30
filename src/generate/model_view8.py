"""The input text of revision 8 (`VIEW8_VERSION`): revision 7, in which a passage with an open time is not called rule text.

    view = render(gi, labels, relations, names, layer);  problems = check(view, gi, labels, relations, names, layer)

Instructions and format are frozen and explain four names for a passage. Of these `background_only` is the one that "cannot" state the rule of a period.
A passage in the role `unresolved_applicability_evidence` (`evidence_v4`) is written under that name; the note of revision 7 beside it says that whether
it applied at this time is not established. No other word of the text changes. The claims are checked against the evidence with its real role.
"""
from src.generate import model_view7 as V7
from src.generate.evidence_v4 import PAST, UNRESOLVED

VIEW8_VERSION = "s92-model-view-8"
Evidence6 = V7.Evidence6


def _as_written(gi):
    return {**gi, "evidence": [{**e, "role": PAST} if e["role"] == UNRESOLVED else e for e in gi["evidence"]]}


def render(gi, labels, relations, names, layer):
    return {**V7.render(_as_written(gi), labels, relations, names, layer), "view_version": VIEW8_VERSION}


def check(view, gi, labels, relations, names, layer):
    bad = [] if view["view_version"] == VIEW8_VERSION else [f"view version {view['view_version']!r}"]
    noted = {c for x in view["added"]["rows"] if " | sources " in x for c in x.rsplit(" | sources ", 1)[1].split()}
    bad += [f"{s['citation_id']}: its open time is not told" for e in gi["evidence"] if e["role"] == UNRESOLVED for s in e["sources"] if s["citation_id"] not in noted]
    return bad + V7.check({**view, "view_version": V7.VIEW7_VERSION}, _as_written(gi), labels, relations, names, layer)
