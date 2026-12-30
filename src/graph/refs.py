"""When do two reference strings name the same instrument?

RBI writes one notification as DFC.118/DG(SPT)-98 and DFC.118/DG(SPT)/98. The
old comparison (substring of a whitespace-stripped string) called the first "on
the official list" and the second "absent" (corrections.md C19).

`instrument_key` compares the parts that identify an instrument instead:

    notification   number, signing officer, year      N:118/DGSPT/1998
    circular       department, number, file, year     C:DNBS/134/3.10.1/2008
"""
import pathlib
import re
from collections import defaultdict

import pandas as pd

from ..parse.normalize import normalize_ref

LISTS = ["withdrawn_dor", "withdrawn_dos", "withdrawn_rra2"]

_RBI = re.compile(r"^(?:NO\.?)?RBI/?(?:(\d{4})-\d{2,4}/(\d+)|(\d+)/(\d{4})-\d{2,4})")
_NOTIFICATION = re.compile(
    r"(\d{1,4})(?:DATED)?[/.\-]*((?:PCGM|CGM|GM|DG|ED))\W*([A-Z]{1,5})\W*((?:19|20)?\d{2})(?!\d)")
_CIRCULAR = re.compile(r"^(.*?)([SM]?\d+)\W*/(.*)/\W*(\d{4}|\d{2})-+\d{1,4}")
_DEPT = re.compile(r"DNBS|DNBR|DNBC|DBOD|DBR|DPSS|DOR|DOS|IECD|IECS|RPCD|UBD")

# RBI prints "DNBS. 1920/DG (VL)-2007 dated February 22, 2007" in doc 6727 for
# the Deposit Accepting Prudential Norms Directions, 2007. The official list has
# that title, date and signatory as DNBS.192; there is no 1920.
MISPRINTS = {"N:1920/DGVL/2007": "N:192/DGVL/2007"}


def _year(y):
    return y if len(y) == 4 else ("19" if int(y) > 40 else "20") + y


def _file_code(s):
    parts = re.findall(r"[A-Z]+|\d+", s)
    return ".".join(str(int(p)) if p.isdigit() else p for p in parts)


def instrument_key(ref):
    """Identity of the instrument a reference names, or None if it names none."""
    if not ref:
        return None
    s = normalize_ref(str(ref))
    rbi = _RBI.match(s)
    if rbi:
        s = s[rbi.end():]
    m = _NOTIFICATION.search(s)
    if m:
        key = f"N:{int(m[1])}/{m[2]}{m[3]}/{_year(m[4])}"
        return MISPRINTS.get(key, key)
    m = _CIRCULAR.match(s)
    if m:
        dept = _DEPT.search(m[1])
        dept = dept[0] if dept else re.sub(r"[^A-Z]|NO\b", "", m[1])
        return f"C:{dept}/{m[2].lstrip('0')}/{_file_code(m[3])}/{_year(m[4])}"
    if rbi:
        return f"RBI:{rbi[1] or rbi[4]}/{rbi[2] or rbi[3]}"
    return None


def page_identity(url):
    """(endpoint, id) of an RBI page, or None.

    The number alone does not name a document: NotificationUser.aspx?Id=456 is a
    2001 bank circular and bs_viewcontent.aspx?Id=456 is an NBFC notification.
    Host and letter case vary for the same page, so they are ignored.
    """
    m = re.search(r"([A-Za-z_]+\.aspx)\?(?:[^#]*&)?id=(\d+)", str(url), re.I)
    return (m[1].lower(), int(m[2])) if m else None


class OfficialList:
    """RBI's withdrawal lists. They say what died, never what replaced it."""

    def __init__(self, rows):
        self.ids, self.by_key = set(), defaultdict(list)
        for r in rows:
            i = r.get("doc_id")
            i = None if i is None or pd.isna(i) else int(i)
            if i is not None:
                self.ids.add(i)
            key, date = instrument_key(r.get("circular_number")), r.get("date_iso")
            if key:
                self.by_key[key].append((i, None if pd.isna(date) else str(date)))

    @classmethod
    def load(cls):
        frames = [pd.read_csv(p) for n in LISTS
                  if (p := pathlib.Path(f"data/lists/{n}.csv")).exists()]
        return cls(pd.concat(frames, ignore_index=True).to_dict("records"))

    def _rows(self, ref, date):
        """RBI reuses numbers: CC.No.8/SCRC/10.30.000/2007-08 is two circulars.
        Where both sides give a date, the dates must agree."""
        return [(i, d) for i, d in self.by_key.get(instrument_key(ref), ())
                if not date or not d or d == date]

    def match(self, doc_id, ref, date=None):
        """How the list confirms the withdrawal: "doc_id", "reference" or ""."""
        if doc_id is not None and doc_id in self.ids:
            return "doc_id"
        return "reference" if self._rows(ref, date) else ""

    def resolve(self, ref, date=None):
        """The one document id the list gives for this reference, else None."""
        ids = {i for i, _ in self._rows(ref, date) if i is not None}
        return ids.pop() if len(ids) == 1 else None
