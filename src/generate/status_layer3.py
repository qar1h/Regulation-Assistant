"""The status layer for a passage with several dated actions (`STATUS_LAYER3_VERSION`): `status_layer2`, in which such a passage is open as a whole only when
none of its actions was still running.

`settled_through` of circular 4845 is 31 March 2009: the day up to which nothing at all is open about it, because the circular itself first gave that day. It
was read as the day after which nothing is established. The register says otherwise: according to RBI's review of October 2009 paper could be issued until
30 September 2009, purchases ran until 31 December 2009, and recovery was due by 31 March 2010.

So for a row of the kind `steps`, while at least one action was open on all dates asked about:

- the row is told as a **part** of the passage that is limited in time, as for a single provision. The passage stays rule text, with the note and the condition;
- the condition says that the scheme was still running, and which actions were open or over, each with its own day and source. It still says that it is not
  established whether the other terms applied unchanged, because the circulars that extended the scheme are not held.

Nobody gets an end date here, and the register is unchanged. Rows of every other kind are told as before.
"""
from src.generate import status_layer2 as _SL2
from src.parse import build_temporary_validity_v2 as B2
from src.retrieve import validity as V

STATUS_LAYER3_VERSION = "s93-status-layer-3"
WHOLE = "This passage is limited in time, and whether it applied on the dates asked about is not established."
PART = "This passage is limited in time. The scheme was still running on the dates asked about, for the actions that are named as open below. Whether its other terms applied unchanged then is not established."


def running(row, s):
    """Was at least one dated action of this passage open on all dates asked about?"""
    return row["qualification"]["kind"] == "steps" and any(x["standing"] == "open" for x in s["steps"])


def standing(row, lo, hi):
    s = B2.standing(row, lo, hi)
    if s["state"] == "validity_unresolved" and running(row, s):
        if not s["text"].startswith(WHOLE):
            raise ValueError(f"{row['row_id']}: the condition has another beginning")
        s["text"] = PART + s["text"][len(WHOLE):]
    return s


_M = V._second(_SL2, STATUS_LAYER2_VERSION=STATUS_LAYER3_VERSION, standing=standing)
_all = _M._held


def _held(bundle, qualified):
    return [(c, ci, {**r, "scope": "dated_actions"} if running(r, s) else r, s) for c, ci, r, s in _all(bundle, qualified)]


_M._held = _held
OPEN_STATES, _rows, build, check, empty, day = _M.OPEN_STATES, _M._rows, _M.build, _M.check, _M.empty, _M.day
STATUS_LAYER2_VERSION = STATUS_LAYER3_VERSION                    # the name under which the component asks for it
