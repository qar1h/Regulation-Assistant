"""Eligibility, revision 2: document status (C91) and temporary ends (C92), on the same engine.

`eligibility.py` and `contracts.py` are part of the frozen r7.3 record and are not edited. This module is a second instance of
that engine (`_second`, the pattern of `claim_check3.revised`) that knows two more facts. There is one set of rules: every rule
of `eligibility.py` still runs, in its order, and only the documents named in two files can come out differently.

| Fact | File | Rule | Reason |
|---|---|---|---|
| the document is a draft for comments | `data/graph/regulatory_status.jsonl` | never eligible, in every configuration | `not_operative_draft` |
| its status was read and is not settled | same | never eligible until it is settled | `regulatory_status_unresolved` |
| the source gave the provision for a limited time | `data/parsed/temporary_validity.jsonl` | not eligible from the first day after the last one | `temporary_period_ended` |
| ... and says that the last day may be changed | same | the same date, another reason | `temporary_end_not_established` |

- A status is not a date: it is checked first and holds in every configuration.
- A temporary end is a date that the source states, so it needs no graph and also holds under `dates_only`. It is not a
  withdrawal and not a replacement, and it ends one chunk or one provision, not the document.
- A draft keeps its text, its unit and its record. It has no search entry, so it cannot be ranked. The excluded lookup finds it
  when the question names it or uses its words, as kind `not_operative`.
- Every other true reason is kept in `also_excluded_by`: a draft that was later withdrawn has both.
- A temporary **provision** goes through the provision overlay: its own unit, and cut from its chunk after its end. It starts
  with its chunk, on the chunk's own date basis. A row that is `pending_embedding` changes nothing and is flagged.

`UNITS`, `ENTRIES` and `ExcludedLookup` are the unit builder, the entry builder and the excluded lookup on this engine.

    python -m tests.test_validity
"""
import importlib.util
import json
import pathlib
from dataclasses import dataclass, replace
from datetime import date
from enum import Enum

from src.index import build_search_entries as _bse
from src.index import build_units as _bu
from src.retrieve import contracts as C
from src.retrieve import eligibility as EL
from src.retrieve import excluded as _ex

VALIDITY_VERSION = "s1-validity-2"
ROOT, CONFIGS, DEFAULT_CONFIG, EligibilityError = EL.ROOT, EL.CONFIGS, EL.DEFAULT_CONFIG, EL.EligibilityError
STATUS_FILE, TEMPORARY_FILE = "data/graph/regulatory_status.jsonl", "data/parsed/temporary_validity.jsonl"


def _second(module, **names):
    """A second instance of a frozen module with some of its names replaced. The module itself is not touched."""
    spec = importlib.util.find_spec(module.__name__)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    unknown = [n for n in names if not hasattr(m, n)]
    if unknown:
        raise ValueError(f"{module.__name__} has no {unknown}")
    vars(m).update(names)
    return m


# ---------------------------------------------------------------- reasons and records

class Reason(str, Enum):
    """The reasons that `contracts.ExclusionReason` does not have. A record holds a member of one or of the other."""
    NOT_OPERATIVE_DRAFT = "not_operative_draft"
    STATUS_UNRESOLVED = "regulatory_status_unresolved"
    TEMPORARY_PERIOD_ENDED = "temporary_period_ended"
    TEMPORARY_END_NOT_ESTABLISHED = "temporary_end_not_established"


STATUS_REASONS = {"draft_for_consultation": Reason.NOT_OPERATIVE_DRAFT, "unresolved": Reason.STATUS_UNRESOLVED}
TEMPORARY_REASONS = {"stated": Reason.TEMPORARY_PERIOD_ENDED, "not_established": Reason.TEMPORARY_END_NOT_ESTABLISHED}
_ENDS = frozenset(TEMPORARY_REASONS.values())
_NEVER = frozenset(STATUS_REASONS.values())


def reason_of(v):
    if isinstance(v, (C.ExclusionReason, Reason)):
        return v
    for enum in (C.ExclusionReason, Reason):
        if v in {x.value for x in enum}:
            return enum(v)
    raise C.ContractError(f"unknown reason {v!r}")


def _normal(record, *names):
    for n in names:
        v = getattr(record, n)
        if v is not None:
            object.__setattr__(record, n, tuple(map(reason_of, v)) if isinstance(v, tuple) else reason_of(v))


@dataclass(frozen=True)
class WindowEnd(C.WindowEnd):
    reason: str

    def __post_init__(self):
        _normal(self, "reason")
        if isinstance(self.reason, C.ExclusionReason):
            return super().__post_init__()
        C._check_types(self)
        if self.reason not in _ENDS:
            C._fail(self, f"{self.reason.value!r} cannot close a window")
        if self.by_document_id is None or self.uncertain_until is not None:
            C._fail(self, "a temporary end names the document that states it, and has one date")
        C._doc_id(self, "by_document_id", self.by_document_id)


@dataclass(frozen=True)
class ValidityWindow(C.ValidityWindow):
    start_reason: str | None = None
    end: WindowEnd | None = None
    never_reason: str | None = None

    def __post_init__(self):
        _normal(self, "start_reason", "never_reason")
        if self.never_reason not in _NEVER:
            return super().__post_init__()
        C._check_types(self)
        if self.valid_from or self.start_reason or self.end:
            C._fail(self, "an empty window (never_reason) has no dates or other reasons")


@dataclass(frozen=True)
class ConfiguredWindow(C.ConfiguredWindow):
    window: ValidityWindow


@dataclass(frozen=True)
class ExclusionRecord(C.ExclusionRecord):
    reason: str

    def __post_init__(self):
        _normal(self, "reason")
        super().__post_init__()                 # the old rules test for the old reasons by membership
        if self.reason in _ENDS and (self.reason_date is None or self.reason_date > self.as_of or self.by_document_id is None):
            C._fail(self, f"{self.reason.value!r} needs a date that has passed and the document that states it")


@dataclass(frozen=True)
class RetrievalUnit(C.RetrievalUnit):
    windows: tuple[ConfiguredWindow, ...] = ()

    def __post_init__(self):
        kept = self.effective_from_status
        inherits = (self.unit_kind is C.UnitKind.PROVISION_SPAN and "temporary_provision" in self.flags
                    and kept not in C.PROVISION_STATUSES)
        if inherits:
            # A temporary provision has its own end and its chunk's start. The frozen record knows only provisions with their
            # own start; every other check of it is run, and the true basis is put back.
            own = C.EffectiveFromStatus.START_UNKNOWN if self.effective_from is None else C.EffectiveFromStatus.STATED_FOR_THIS_PROVISION
            object.__setattr__(self, "effective_from_status", own)
        super().__post_init__()
        object.__setattr__(self, "effective_from_status", kept)


@dataclass(frozen=True)
class CutSpan(C.CutSpan):
    reasons: tuple[str, ...]

    def __post_init__(self):
        _normal(self, "reasons")
        super().__post_init__()


@dataclass(frozen=True)
class SearchEntry(C.SearchEntry):
    cut: tuple[CutSpan, ...] = ()


# ---------------------------------------------------------------- facts

@dataclass(frozen=True)
class Status:
    status: str
    registry_id: str
    sentence: str | None = None


@dataclass(frozen=True)
class TemporaryEnd:
    on: date                         # the first day after the last supported one
    reason: Reason
    basis: C.DateBasis
    by_document_id: int
    reference: str | None = None
    sentence: str | None = None


@dataclass(frozen=True)
class UnitFacts(EL.UnitFacts):
    regulatory_status: Status | None = None
    temporary: TemporaryEnd | None = None
    temporary_undated: bool = False          # called temporary, and the source gives no end
    temporary_pending: bool = False          # a temporary provision inside it is not applied yet

    @property
    def flags(self):
        s = self.regulatory_status.status if self.regulatory_status else None
        more = {"draft_for_consultation": s == "draft_for_consultation", "regulatory_status_unresolved": s == "unresolved",
                "temporary_provision": self.temporary is not None and self.unit_kind is C.UnitKind.PROVISION_SPAN,
                "temporary_text": self.temporary is not None and self.unit_kind is C.UnitKind.CHUNK,
                "temporary_without_established_end": self.temporary_undated or bool(
                    self.temporary and self.temporary.reason is Reason.TEMPORARY_END_NOT_ESTABLISHED),
                "temporary_provision_not_applied": self.temporary_pending}
        return super().flags + tuple(k for k, v in more.items() if v)


ENGINE = _second(EL, WindowEnd=WindowEnd, ValidityWindow=ValidityWindow, ConfiguredWindow=ConfiguredWindow, ExclusionRecord=ExclusionRecord,
                 UnitFacts=UnitFacts, EligibilityError=EligibilityError)
_never0, _ends0, _reasons0, _change_dates0 = ENGINE._never, ENGINE._ends, ENGINE._reasons, ENGINE.change_dates


def _status_reason(f):
    return STATUS_REASONS.get(f.regulatory_status.status) if f.regulatory_status else None


def _never(f):
    return _status_reason(f) or _never0(f)


def _order(on, reason):
    """Earliest first. On one day: the provision's own end, then a replacement, then a withdrawal."""
    return on, 0 if reason in _ENDS else 1 if reason is C.ExclusionReason.REPLACED_BY else 2


def _ends(f, config):
    t = f.temporary
    mine = [] if t is None else [WindowEnd(on=t.on, reason=t.reason, basis=t.basis, by_document_id=t.by_document_id, reference=t.reference)]
    return sorted(_ends0(f, config) + mine, key=lambda e: _order(e.on, e.reason))


def _reasons(f, d, config):
    def rec(reason, **kw):
        return ExclusionRecord(unit_id=f.unit_id, document_id=f.document_id, reason=reason, config=config, as_of=d, **kw)

    s = _status_reason(f)
    rows = _reasons0(replace(f, regulatory_status=None), d, config)
    t = f.temporary
    if t is not None and d >= t.on and _never0(f) is None:
        ends = [r for r in rows if r.reason in C.END_REASONS]
        ends.append(rec(t.reason, reason_date=t.on, basis=t.basis, by_document_id=t.by_document_id, reference=t.reference, sentence=t.sentence))
        rows = sorted(ends, key=lambda r: _order(r.reason_date, r.reason)) + [r for r in rows if r.reason not in C.END_REASONS]
    return ([rec(s, reference=f.regulatory_status.registry_id, sentence=f.regulatory_status.sentence)] if s else []) + rows


def change_dates(f):
    return sorted({*_change_dates0(f), *([f.temporary.on] if f.temporary else [])})


def _rows(path):
    return [json.loads(x) for x in pathlib.Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


class Sources(ENGINE.Sources):
    """The parsed files, plus the two that hold the new facts. Nothing is written."""

    def __init__(self, root=ROOT):
        super().__init__(root)
        root = pathlib.Path(root)
        self.attach({r["document_id"]: r for r in _rows(root / STATUS_FILE)}, _rows(root / TEMPORARY_FILE))

    def attach(self, statuses, temporary):
        self.statuses, self.temporary_rows = {}, temporary
        self.temporary_ends, self.temporary_undated, self.temporary_pending = {}, set(), set()
        for d, r in statuses.items():
            if r["status"] not in ("operative", *STATUS_REASONS):
                raise EligibilityError(f"document {d}: unknown status {r['status']!r}")
            if d not in self.documents and d not in self.live_documents:
                raise EligibilityError(f"a status names document {d}, which is in no corpus")
            quote = next((e["quote"] for e in r.get("evidence", []) if e["role"] == "page_heading"), None)
            self.statuses[d] = Status(r["status"], r["registry_id"], quote)
        for r in temporary:
            cid, how = r["chunk_id"], r["applied"]
            if how == "chunk_end":
                if cid in self.temporary_ends:
                    raise EligibilityError(f"{cid}: two temporary ends")
                self.temporary_ends[cid] = self._end(r)
            elif how == "provision_unit":
                if self.replaced_by_provision(cid) or cid in self.unlocated:
                    raise EligibilityError(f"{r['row_id']}: its chunk already has another overlay that cannot share it")
                rs = self.spans.setdefault(cid, [])
                if any(r["start_char"] < x["end_char"] and x["start_char"] < r["end_char"] for x in rs):
                    raise EligibilityError(f"{r['row_id']}: provision spans overlap")
                rs.append({**r, "temporary": True, "evidence": {"sentence": self._sentence(r)}, "_row": r})
            elif how == "pending_embedding":
                self.temporary_pending.add(cid)
            elif how == "not_applied":
                self.temporary_undated.add(cid)
            else:
                raise EligibilityError(f"{r['row_id']}: unknown overlay action {how!r}")

    @staticmethod
    def _sentence(r):
        return (r["extensions"] or r["evidence"])[-1]["quote"]

    def _end(self, r):
        return TemporaryEnd(on=date.fromisoformat(r["valid_until"]), reason=TEMPORARY_REASONS[r["end_state"]], basis=C.DateBasis(r["date_basis"]),
                            by_document_id=r["end_stated_in"], reference=r["end_reference"], sentence=self._sentence(r))

    def facts(self, chunk, corpus, unit_id=None):
        cid = chunk["chunk_id"]
        return replace(super().facts(chunk, corpus, unit_id), regulatory_status=self.statuses.get(chunk["document_id"]),
                       temporary=self.temporary_ends.get(cid), temporary_undated=cid in self.temporary_undated,
                       temporary_pending=cid in self.temporary_pending)

    def span_facts(self, chunk, corpus, span):
        parent = self.facts(chunk, corpus)
        if span.get("temporary"):
            own = self._end(span["_row"])
            span = {**span, "effective_from": parent.effective_from.isoformat() if parent.effective_from else None,
                    "effective_from_status": parent.effective_from_status.value}
        else:
            own = parent.temporary
        return replace(super().span_facts(chunk, corpus, span), regulatory_status=parent.regulatory_status, temporary=own)


vars(ENGINE).update(_never=_never, _ends=_ends, _reasons=_reasons, change_dates=change_dates, Sources=Sources)
window, windows, decide, decide_range, present = ENGINE.window, ENGINE.windows, ENGINE.decide, ENGINE.decide_range, ENGINE.present

UNITS = _second(_bu, RetrievalUnit=RetrievalUnit, Sources=Sources, windows=windows, EligibilityError=EligibilityError)
ENTRIES = _second(_bse, CutSpan=CutSpan, RetrievalUnit=RetrievalUnit, SearchEntry=SearchEntry, Shown=ENGINE.Shown, Sources=Sources,
                  change_dates=change_dates, present=present, windows=windows, EligibilityError=EligibilityError)


# ---------------------------------------------------------------- excluded evidence

KIND = {**_ex.KIND, Reason.NOT_OPERATIVE_DRAFT: "not_operative", Reason.STATUS_UNRESOLVED: "status_unresolved",
        Reason.TEMPORARY_PERIOD_ENDED: "legal_end", Reason.TEMPORARY_END_NOT_ESTABLISHED: "text_unavailable"}
STATEMENT = {**_ex.STATEMENT,
             "not_operative": "a draft that RBI published for comments. It never applied to anybody. It may show what RBI proposed, never a rule",
             "status_unresolved": "the source does not settle whether this was issued as an instrument or as a draft, so it supports no rule"}
OF_REASON = {
    Reason.TEMPORARY_PERIOD_ENDED: ("the source gave this for a limited time, which had ended on this date; it may support a statement about that "
                                    "period, never about the rule in force on this date. This is no withdrawal and no replacement",
                                    ["temporary_period_claim"]),
    Reason.TEMPORARY_END_NOT_ESTABLISHED: ("the last day that the source states had passed, and the source says that it may be changed. Whether this "
                                           "still applied on this date is not established", []),
    Reason.NOT_OPERATIVE_DRAFT: (STATEMENT["not_operative"], ["what_the_draft_proposed"]),
    Reason.STATUS_UNRESOLVED: (STATEMENT["status_unresolved"], [])}
EXCLUDED = _second(_ex, KIND=KIND, STATEMENT=STATEMENT, el=ENGINE, bse=ENTRIES)


class ExcludedLookup(EXCLUDED.ExcludedLookup):
    def unit_record(self, unit_id, as_of, config, *a, **kw):
        rec = super().unit_record(unit_id, as_of, config, *a, **kw)
        r = reason_of(rec["decision"]["reason"])
        if r in OF_REASON:
            rec["statement"], rec["may_support"] = OF_REASON[r][0], list(OF_REASON[r][1])
        return rec
