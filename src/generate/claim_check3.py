"""S8-B r7.2: revision 3 of the claim check. Two changes to the frozen checks, both of C102 (`CLAIM_CHECK_VERSION`).

    ev = Evidence2(gi, scope_labels2, relation_labels, record_names)
    ans, failure = read_output(text, done_reason, contract)
    items = check_answer(ev, ans, contract)

**1. A year before a comma.** The frozen pattern refused a year with any comma behind it, so "in 2010, but" was compared as
a plain figure. Now only a comma, a full stop, a hyphen or a slash *inside* a figure or reference refuses it ("2,010",
"2010-11"). The wider pattern would also take amounts and numbers of circulars that look like a year, so four digits are no
year with a currency before them, a unit behind them, or inside a reference or the label of a clause or circular.

**2. A relationship that is not identified** (`identity`). The record says that one of its two circulars is not identified
with certainty. A claim that states this relationship as a fact is a violation: a condition printed beside the sentence
does not take back what it says. A claim that itself calls the link uncertain stays `unresolved`, as before.

**How.** `claim_check` and `claim_check2` are frozen. `revised` loads a second, private instance of a module and replaces
the names given; the frozen instance, and with it r6 to r7.1, does not change. The texts of the claims are never changed.

**Limits.** "2060 or more" without currency or unit is read as a year. "Uncertain" is a closed list of words
(`_UNCERTAIN`): another honest wording is withheld, and the program still tells the uncertain link from the record.
"""
import importlib.util
import re

from src.generate import claim_check as CC1
from src.generate import claim_check2 as C21

CLAIM_CHECK_VERSION = "s8-claim-check-3"


def revised(module, **names):
    """A second instance of a frozen module with some of its names replaced. The module itself is not touched."""
    spec = importlib.util.find_spec(module.__name__)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    unknown = [n for n in names if not hasattr(m, n)]
    if unknown:
        raise ValueError(f"{module.__name__} has no {unknown}")
    vars(m).update(names)
    return m


# ---------------------------------------------------------------- years

_YEAR = re.compile(r"(?<![\d/.])(?<!\d[,-])(?<![A-Z]-)(?P<y>(?:19|20)\d{2})(?![\d/]|[-.,]\d)")
_MONEY = re.compile(r"(?:₹|\bRs\.?|\bINR|\brupees)\s*$", re.I)
_COUNTED = re.compile(r"\s*(?:per\s?cent(?:age)?|percent|%|crores?|lakhs?|days|months|years|times|quarters|weeks|hours)(?![\w-])", re.I)


class _BareYear:
    """Stands in the place of the frozen pattern: `finditer` is all that the frozen reader uses."""

    @staticmethod
    def finditer(text):
        named = [m.span() for rx in (CC1._REF, CC1._LABEL) for m in rx.finditer(text)]
        for m in _YEAR.finditer(text):
            if not (_MONEY.search(text[:m.start()]) or _COUNTED.match(text[m.end():]) or any(a <= m.start() and m.end() <= b for a, b in named)):
                yield m


CC = revised(CC1, _DATES=[*CC1._DATES[:-1], (_BareYear, False)])
dates, numbers = CC.dates, CC.numbers


# ---------------------------------------------------------------- relationships that are not identified

_UNCERTAIN = re.compile(r"\b(?:may|might|possibly|perhaps|probably|apparently)\b|\bun(?:identified|certain|verified|confirmed|clear)\b|\bnot\s+(?:been\s+)?(?:\w+ly\s+)?(?:identified|verified|confirmed|certain|established)\b", re.I)

_LINK = re.compile(r"\b(?:circulars?|links?|linked|records?|relation\w*|identity|consolidat\w*|amend\w*|withdr\w*)\b", re.I)
_DATE = re.compile(r"\b(?:dates?|dated|when|timing|year|day)\b", re.I)


def _told_as_uncertain(text):
    """Is it the link that is called uncertain, and not only its date or the missing replacement?"""
    return any(_UNCERTAIN.search(p) and _LINK.search(p) and not _DATE.search(p) and not CC1._REPLACE.search(p) for p in re.split(r"[;,.:]\s+", text))


def check_item(ev, field, text, cites=(), contract=C21.CONTRACT):
    r = _check_item(ev, field, text, cites, contract)
    loose = [c for c in r["cites"] if c in ev.relations["records"] and ev.relations["records"][c]["pair_identity"] != "verified"]
    if field != "claims" or not loose or _told_as_uncertain(text):
        return r
    found = r["findings"] + [{"check": "identity", "outcome": "violation", "why": f"{', '.join(loose)} does not identify one of the two circulars with certainty; the claim gives the link as a fact"}]
    return {**r, "findings": found, "outcome": "violation", "decision": C2._decision(found)}


C2 = revised(C21, CC=CC, CLAIM_CHECK_VERSION=CLAIM_CHECK_VERSION)
_check_item = C2.check_item
C2.check_item = check_item                                      # `check_answer` of this instance asks this one
CONTRACT, OLD_CONTRACT, BOUNDS = C2.CONTRACT, C2.OLD_CONTRACT, C2.BOUNDS
Evidence2, read_output, check_answer, quantities = C2.Evidence2, C2.read_output, C2.check_answer, C2.quantities
