"""The input text of revision 9 (`VIEW9_VERSION`): revision 8, with a note that says how each dated action of a scheme stood.

Circular 4845 has three: paper could be issued, the vehicle could buy it, dues had to be recovered. The note of revision 8 said only that one provision is
limited in time. So a reader of February 2010 could take the open recovery for an open permission to buy. Here the note names each action as still open, over
or not started. It still gives no day: a day that is not in a cited text would only be withheld by the statement check, and the answer tells the days itself.

Only a passage with several dated actions of which one is open is written in another way (`status_layer3`). Instructions, format and all other rows are unchanged.
"""
from src.generate import model_view7 as _V7
from src.generate import model_view8 as _V8
from src.retrieve import validity as V

VIEW9_VERSION = "s94-model-view-9"
WORDS = {"open": "still open", "passed": "over", "not_started": "not started yet", "within_the_period": "ended within the time asked about"}


class _Told(str):
    """The whole note, in the place of a state that has a fixed one."""


class _Notes(dict):
    def get(self, key, default=None):
        return str(key[0]) if isinstance(key[0], _Told) else super().get(key, default)


def note(x):
    stand = "; ".join(f"{s['what']}: {WORDS[s['standing']]}" for s in x["steps"])
    return f"These sources describe a scheme with separate dated actions. At this time, {stand}. An open action does not keep another one open. Whether the other terms applied unchanged is not established."


def _by_action(layer):
    return {**layer, "temporary": [{**x, "state": _Told(note(x))} if x.get("kind") == "steps" and x["part_of_the_passage"] else x for x in layer["temporary"]]}


_S = V._second(_V8)
_S.V7 = V._second(_V7)
_V6 = _S.V7.V6
_V6.TEMPORARY = _Notes(_V6.TEMPORARY)
_rows = _V6.rows
_V6.rows = lambda layer, view: _rows(_by_action(layer), view)
Evidence6 = _S.Evidence6


def render(gi, labels, relations, names, layer):
    return {**_S.render(gi, labels, relations, names, layer), "view_version": VIEW9_VERSION}


def check(view, gi, labels, relations, names, layer):
    bad = [] if view["view_version"] == VIEW9_VERSION else [f"view version {view['view_version']!r}"]
    if view["added"]["rows"] != _V6.rows(layer, view):
        bad.append("the notes are not those of the status layer")
    return bad + _S.check({**view, "view_version": _S.VIEW8_VERSION}, gi, labels, relations, names, layer)
