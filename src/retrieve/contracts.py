"""Phase 5 shared contracts: the records the temporal pipeline's stages pass to each other.

Stage S0 of `data/notes/phase5_architecture_plan.md`. This module defines shapes and rejects
states that cannot be true. It computes nothing: no eligibility rule, no window, no closure,
no parsing, no ranking, no generation. Those are S1 onward, and they produce these records.

| Record | What it is | Written by | Read by |
|---|---|---|---|
| `QueryPlan` | What a question asks: intent, date or window, named documents | S3 query parser | eligibility, retrieval, run rows |
| `RetrievalUnit` | One searchable text with one validity window per configuration | S1 `build_units` (S2 adds provision spans) | S4 index, S5 search |
| `EvidenceCard` | **Legacy** (S0). One unit as first planned. Kept unchanged; the authoritative evidence contract is S8-A's `s8-evidence-1` (`src/generate/evidence.py`), approved 2026-12-23 | S0 only | nothing new |
| `RunRow` | Everything one run did for one question, without gold labels | S9 run harness | Phase 6 evaluator |

Supporting records: `ValidityWindow` (with `WindowEnd`), `ConfiguredWindow`, `ExclusionRecord`
(one ledger row), `Amendment`, `Comparison`, `NamedParagraph`, `AnswerOutput` (with `Claim`,
`HistoricalNote`) and `StageRanking`.

Approved decisions this module holds fixed:

- **A. Snapshot date.** `SNAPSHOT_DATE` is 2026-09-12. Nothing here reads the machine's clock.
  A plan or run row whose date comes from the default must carry exactly this date.
- **B. Mutable text.** A mutable unit's window may not open before its `text_as_of`.
- **C. Closure dates.** A replacement can end a window only under a configuration that admits
  its date basis (`CLOSURE_BASES_ALLOWED`): stated dates in the default graph configuration;
  assumed dates only in the labelled assumed-date configuration; unavailable publication dates
  only in the sensitivity configuration. A run row under either of the last two cannot be a
  headline row.
- **D. Baseline independence.** `src/baseline/` may not import this module.
  `tests/test_baseline_naivety.py` enforces that.

Conventions:

- Dates are `datetime.date`, never strings and never `datetime`. They are ISO strings only in
  JSON (`to_dict` / `from_dict`).
- Document ids are positive `int`s. Unit ids are the chunk id (`12848::clau-7`), or for a
  provision span the chunk id, `#`, and the provision (`12179::clau-9#3.1(d)`).
- Windows are half-open: `[valid_from, valid_until)`. A missing end means open-ended.
- Vocabularies are `str` enums whose values are the spellings already in the data.
- Records are frozen. Sequences are tuples. There are no dict fields, so every record is
  hashable, picklable and compared by value.
- Validation rejects states that cannot be true. It does not reject wrong answers. A run row
  must be able to record an uncited claim or a stale citation, because recording those is what
  the run is for. Checks V1 to V7 belong to the S8 verifier.

    ./venv/Scripts/python.exe -m tests.test_contracts
"""
import calendar
import dataclasses
import re
import types as _types
import typing
from dataclasses import dataclass, field, fields
from datetime import date, datetime, timedelta
from enum import Enum

SNAPSHOT_DATE = date(2026, 9, 12)
"""The date our copy of the live Directions was taken. Decision A: the default "current" date."""

FIRST_ROUND_DATE = date(2025, 11, 28)
"""The November 2025 withdrawal. From this date to the day before SNAPSHOT_DATE the corpus holds
no text as it stood (plan D17). Equals `eligibility.FIRST_ROUND`; `test_query_parser` checks it."""

CORPUS_START = date(1998, 1, 31)
"""The earliest start date any chunk carries (document 229, retrospective). Dates before it
cannot be answered from the corpus."""


class ContractError(ValueError):
    """A record describes a state that cannot be true."""


# ---------------------------------------------------------------------------------------------
# Vocabularies
# ---------------------------------------------------------------------------------------------

class Intent(str, Enum):
    CURRENT = "current"
    POINT_IN_TIME = "point_in_time"
    WHAT_CHANGED = "what_changed"
    RELATIONSHIP = "relationship"          # "which circular replaced X": a graph lookup first


class DateSource(str, Enum):
    """Where a query's date came from."""
    DEFAULT_SNAPSHOT = "default_snapshot"  # no date in the question: SNAPSHOT_DATE
    EXPLICIT_TEXT = "explicit_text"
    UI = "ui"
    RESOLVED_DOCUMENT = "resolved_document"
    ORACLE = "oracle"                      # the gold date, diagnostic runs only (plan D2)
    NONE = "none"                          # no date could be established
    # S3 review: the question asked for a day after the snapshot ("today", read on 23 December
    # 2026). `as_of` is SNAPSHOT_DATE because that is the latest text held, and the plan's
    # `date_limits` say the requested day is beyond it. Evidence retrieved this way is bounded
    # at the snapshot and must never be presented as verified for the requested day.
    SNAPSHOT_BOUND = "snapshot_bound"


class DateGranularity(str, Enum):
    DAY = "day"
    MONTH = "month"
    YEAR = "year"
    FINANCIAL_YEAR = "financial_year"
    RANGE = "range"                        # S3: an explicit span between two stated ends


class CompareAnchor(str, Enum):
    DATES = "dates"
    DOCUMENTS = "documents"


class Corpus(str, Enum):
    """Which parsed file a unit came from."""
    WITHDRAWN = "withdrawn"                # data/parsed/chunks.jsonl
    LIVE = "live"                          # data/parsed/live_chunks.jsonl


class UnitKind(str, Enum):
    CHUNK = "chunk"
    PROVISION_SPAN = "provision_span"      # S2: part of a chunk with its own start date


class EffectiveFromStatus(str, Enum):
    """How a start date is known. Only STATED and STATED_FOR_THIS_PROVISION are established
    by the source; every other value is an assumption or an absence (CLAUDE.md §9, F10)."""
    STATED = "stated"
    ASSUMED_ISSUE_DATE = "assumed_issue_date"
    RESTATED = "restated"
    MULTIPLE = "multiple"
    ISSUE_DATE_UNKNOWN = "issue_date_unknown"
    PUBLICATION_DATE_UNKNOWN = "publication_date_unknown"
    UNPARSED_CLAUSE = "unparsed_clause"
    STATED_FOR_THIS_PROVISION = "stated_for_this_provision"   # provision spans (plan §5)
    START_UNKNOWN = "start_unknown"                           # provision spans (plan §5)


ESTABLISHED_START = frozenset({EffectiveFromStatus.STATED,
                               EffectiveFromStatus.STATED_FOR_THIS_PROVISION})
NO_START_DATE = frozenset({EffectiveFromStatus.ISSUE_DATE_UNKNOWN,
                           EffectiveFromStatus.START_UNKNOWN})
PROVISION_STATUSES = frozenset({EffectiveFromStatus.STATED_FOR_THIS_PROVISION,
                                EffectiveFromStatus.START_UNKNOWN})


class EffectiveFromSource(str, Enum):
    COMMENCEMENT_DEFAULT = "commencement_default"
    COMMENCEMENT_OVERRIDE = "commencement_override"
    PROVISION_OVERLAY = "provision_overlay"   # S2: data/parsed/provision_spans.jsonl


class BoundaryConfidence(str, Enum):
    STRUCTURAL = "structural"
    DETECTED = "detected"
    NONE = "none"


class ChunkGranularity(str, Enum):
    CLAUSE = "clause"
    PARAGRAPH = "paragraph"
    DOCUMENT = "document"


class DateBasis(str, Enum):
    """How a relationship's or withdrawal's date is known. Values as in relationships.jsonl
    and withdrawals.jsonl."""
    STATED = "stated"
    MULTIPLE_STATED = "multiple_stated"
    ASSUMED_FROM_ISSUE_DATE = "assumed_from_issue_date"
    PUBLICATION_DATE_UNAVAILABLE = "publication_date_unavailable"
    INHERITED_FROM_OLDER_INSTRUMENT = "inherited_from_older_instrument"
    UNKNOWN = "unknown"


class EligibilityConfig(str, Enum):
    """One validity window per unit per configuration (plan §4.B, §6.1)."""
    DATES_ONLY = "dates_only"                                  # ablation row 2: no graph
    DATES_AND_GRAPH = "dates_and_graph"                        # row 3: stated closures only
    DATES_AND_GRAPH_ASSUMED = "dates_and_graph_assumed_dates"  # labelled: + assumed dates
    SENSITIVITY_UNVERIFIED = "sensitivity_unverified_closures"  # labelled: + unavailable dates


CLOSURE_BASES_ALLOWED = {
    EligibilityConfig.DATES_ONLY: frozenset(),
    EligibilityConfig.DATES_AND_GRAPH: frozenset({DateBasis.STATED}),
    EligibilityConfig.DATES_AND_GRAPH_ASSUMED: frozenset({
        DateBasis.STATED, DateBasis.ASSUMED_FROM_ISSUE_DATE}),
    EligibilityConfig.SENSITIVITY_UNVERIFIED: frozenset({
        DateBasis.STATED, DateBasis.ASSUMED_FROM_ISSUE_DATE,
        DateBasis.PUBLICATION_DATE_UNAVAILABLE}),
}
"""Decision C: which closure date bases may end a window under each configuration. A
replacement statement alone does not prove the date it took effect, so the default graph
configuration admits only stated dates."""

LABELLED_CONFIGS = frozenset({EligibilityConfig.DATES_AND_GRAPH_ASSUMED,
                              EligibilityConfig.SENSITIVITY_UNVERIFIED})


class ExclusionReason(str, Enum):
    """Ledger reasons (plan §4.B, §5). Nothing is excluded without one."""
    EXCLUDED_PDF_SHELL = "excluded_pdf_shell"
    CONTENT_INCOMPLETE = "content_incomplete"
    START_DATE_UNKNOWN = "start_date_unknown"
    NOT_YET_IN_FORCE = "not_yet_in_force"
    TEXT_NEWER_THAN_DATE = "text_newer_than_date"
    WITHDRAWN = "withdrawn"
    PARTIALLY_WITHDRAWN_UNCERTAIN = "partially_withdrawn_uncertain"
    REPLACED_BY = "replaced_by"
    PROVISION_NOT_YET = "provision_not_yet"
    PROVISION_START_UNKNOWN = "provision_start_unknown"
    PROVISION_DATE_UNLOCATED = "provision_date_unlocated"


_R = ExclusionReason
NEVER_REASONS = frozenset({_R.EXCLUDED_PDF_SHELL, _R.CONTENT_INCOMPLETE, _R.START_DATE_UNKNOWN,
                           _R.PROVISION_START_UNKNOWN, _R.TEXT_NEWER_THAN_DATE})
START_REASONS = frozenset({_R.NOT_YET_IN_FORCE, _R.TEXT_NEWER_THAN_DATE, _R.PROVISION_NOT_YET,
                           _R.PROVISION_DATE_UNLOCATED})
END_REASONS = frozenset({_R.WITHDRAWN, _R.PARTIALLY_WITHDRAWN_UNCERTAIN, _R.REPLACED_BY})
_FUTURE_DATED = frozenset({_R.NOT_YET_IN_FORCE, _R.PROVISION_NOT_YET, _R.TEXT_NEWER_THAN_DATE})
_PAST_DATED = frozenset({_R.WITHDRAWN, _R.PARTIALLY_WITHDRAWN_UNCERTAIN, _R.REPLACED_BY})


class Support(str, Enum):
    DIRECT = "direct"          # the card is the instrument that sets the rule
    SECONDARY = "secondary"    # it restates or relies on it (R4)


class Outcome(str, Enum):
    ANSWER = "answer"
    PARTIAL = "partial"
    REFUSE = "refuse"


class RefusalCode(str, Enum):
    """The dataset's `refusal_code` values, plus the system-side `snapshot_gap` (plan D17)."""
    TEXT_ONLY_IN_PDF = "text_only_in_pdf"
    EFFECTIVE_DATE_UNKNOWN = "effective_date_unknown"
    EARLIER_TEXT_NOT_HELD = "earlier_text_not_held"
    CURRENT_RULE_OUTSIDE_CORPUS = "current_rule_outside_corpus"
    AMBIGUOUS_RELATIONSHIP = "ambiguous_relationship"
    NO_OFFICIAL_MAPPING = "no_official_mapping"
    SNAPSHOT_GAP = "snapshot_gap"


class Stage(str, Enum):
    DENSE = "dense"
    BM25 = "bm25"
    FUSED = "fused"
    RERANKED = "reranked"
    COMPLEMENT = "complement"   # search over EXCLUDED units: context only, never evidence


class QuestionSet(str, Enum):
    MAIN = "main"            # data/eval/questions.jsonl, 200
    INFERRED = "inferred"    # data/eval/questions_inferred.jsonl, 15; scored separately


class RunKind(str, Enum):
    HEADLINE = "headline"
    DIAGNOSTIC = "diagnostic"                    # e.g. oracle dates (plan D2)
    LABELLED_ASSUMPTION = "labelled_assumption"  # DATES_AND_GRAPH_ASSUMED
    SENSITIVITY = "sensitivity"                  # SENSITIVITY_UNVERIFIED


# ---------------------------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------------------------

def _fail(record, msg):
    raise ContractError(f"{type(record).__name__}: {msg}")


_HINTS = {}


def _hints(cls):
    if cls not in _HINTS:
        _HINTS[cls] = typing.get_type_hints(cls)
    return _HINTS[cls]


def _check_types(record):
    """Every field holds a value of its annotated type. Enums must be enum members, dates
    must be `date` and not `datetime`, ints must not be bools, sequences must be tuples."""
    hints = _hints(type(record))
    for f in fields(record):
        _check_value(record, f.name, hints[f.name], getattr(record, f.name))


def _check_value(record, name, tp, v):
    origin, args = typing.get_origin(tp), typing.get_args(tp)
    if origin in (typing.Union, _types.UnionType):
        if v is None and type(None) in args:
            return
        (inner,) = [a for a in args if a is not type(None)]
        return _check_value(record, name, inner, v)
    if origin is tuple:
        if not isinstance(v, tuple):
            _fail(record, f"{name} must be a tuple, got {type(v).__name__}")
        if len(args) == 2 and args[1] is Ellipsis:
            for x in v:
                _check_value(record, name, args[0], x)
        else:
            if len(v) != len(args):
                _fail(record, f"{name} must have {len(args)} items")
            for a, x in zip(args, v):
                _check_value(record, name, a, x)
        return
    if tp is date:
        if type(v) is not date:
            _fail(record, f"{name} must be a datetime.date, got {type(v).__name__} {v!r}")
        return
    if tp is int:
        if type(v) is not int:
            _fail(record, f"{name} must be an int, got {type(v).__name__} {v!r}")
        return
    if tp is float:
        if type(v) not in (int, float):
            _fail(record, f"{name} must be a number, got {type(v).__name__}")
        return
    if not isinstance(v, tp):
        _fail(record, f"{name} must be {tp.__name__}, got {type(v).__name__} {v!r}")


def _text(record, name, v):
    if not v.strip():
        _fail(record, f"{name} must not be empty")


def _doc_id(record, name, v):
    if v <= 0:
        _fail(record, f"{name} must be a positive document id, got {v}")


def _unique(record, name, values):
    seen = set()
    for x in values:
        if x in seen:
            _fail(record, f"{name} repeats {x!r}")
        seen.add(x)


_CHUNK_ID = re.compile(r"(\d+)::[a-z]+-[\w.\-]+")


def _chunk_doc(record, chunk_id):
    m = _CHUNK_ID.fullmatch(chunk_id)
    if not m:
        _fail(record, f"chunk id {chunk_id!r} is not '<document id>::<kind>-<n>'")
    return int(m.group(1))


def _unit_id(record, unit_id, unit_kind):
    """Checks a unit id's form and returns its document id."""
    if unit_kind is UnitKind.CHUNK:
        return _chunk_doc(record, unit_id)
    chunk_id, sep, provision = unit_id.partition("#")
    if not sep or not provision:
        _fail(record, f"a provision span's id must be '<chunk id>#<provision>', got {unit_id!r}")
    return _chunk_doc(record, chunk_id)


# ---------------------------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------------------------

def _to_json(v):
    if isinstance(v, Enum):
        return v.value
    if isinstance(v, date):
        return v.isoformat()
    if dataclasses.is_dataclass(v):
        return {f.name: _to_json(getattr(v, f.name)) for f in fields(v)}
    if isinstance(v, tuple):
        return [_to_json(x) for x in v]
    return v


def _from_json(tp, v):
    origin, args = typing.get_origin(tp), typing.get_args(tp)
    if origin in (typing.Union, _types.UnionType):
        if v is None:
            return None
        (inner,) = [a for a in args if a is not type(None)]
        return _from_json(inner, v)
    if origin is tuple:
        if not isinstance(v, list):
            raise ContractError(f"expected a JSON list, got {v!r}")
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_from_json(args[0], x) for x in v)
        return tuple(_from_json(a, x) for a, x in zip(args, v, strict=True))
    if tp is date:
        if not (isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)):
            raise ContractError(f"expected a YYYY-MM-DD date, got {v!r}")
        return date.fromisoformat(v)
    if isinstance(tp, type) and issubclass(tp, Enum):
        return tp(v)
    if dataclasses.is_dataclass(tp):
        return tp.from_dict(v)
    return v


class _Record:
    """JSON round trip shared by every record. Unknown keys are refused, so a file written
    under a different contract fails loudly instead of losing fields."""

    def to_dict(self):
        return _to_json(self)

    @classmethod
    def from_dict(cls, d):
        if not isinstance(d, dict):
            raise ContractError(f"{cls.__name__}: expected a JSON object")
        names = {f.name for f in fields(cls)}
        unknown = set(d) - names
        if unknown:
            raise ContractError(f"{cls.__name__}: unknown fields {sorted(unknown)}")
        hints = _hints(cls)
        try:
            return cls(**{k: _from_json(hints[k], v) for k, v in d.items()})
        except TypeError as e:          # a required field is missing
            raise ContractError(f"{cls.__name__}: {e}") from None


# ---------------------------------------------------------------------------------------------
# Query plan (S3)
# ---------------------------------------------------------------------------------------------

class DateLimit(str, Enum):
    """Where a requested date sits against what the corpus holds. Flags, not refusals: the
    answer stage words them (plan 4.A, D15, D17)."""
    CURRENT_AFTER_SNAPSHOT = "current_after_snapshot"   # "current" asked after the snapshot date
    AFTER_SNAPSHOT = "after_snapshot"        # beyond the snapshot, not yet in the future
    PARTLY_AFTER_SNAPSHOT = "partly_after_snapshot"
    FUTURE = "future"                        # after the reference date: nobody can know yet
    PARTLY_FUTURE = "partly_future"
    SNAPSHOT_GAP = "snapshot_gap"            # 28 Nov 2025 to the day before the snapshot (D17)
    BEFORE_CORPUS = "before_corpus"          # before the earliest start date we hold


UNSUPPORTED_LIMITS = frozenset({DateLimit.AFTER_SNAPSHOT, DateLimit.PARTLY_AFTER_SNAPSHOT,
                                DateLimit.FUTURE, DateLimit.PARTLY_FUTURE})
"""Requested dates the corpus cannot represent. They are reported as requested, never clamped to
the snapshot."""


class Issue(str, Enum):
    """Everything the parser could not settle, or settled by an assumption worth disclosing.
    The first group blocks: the question needs clarification before it can be planned."""
    # blocking
    INVALID_INPUT = "invalid_input"
    PAST_TENSE_WITHOUT_DATE = "past_tense_without_date"
    INTENT_CONFLICT = "intent_conflict"
    INVALID_CALENDAR_DATE = "invalid_calendar_date"
    AMBIGUOUS_NUMERIC_DATE = "ambiguous_numeric_date"
    AMBIGUOUS_FINANCIAL_YEAR = "ambiguous_financial_year"
    UNSUPPORTED_DATE_EXPRESSION = "unsupported_date_expression"
    RELATIVE_DATE_UNSUPPORTED = "relative_date_unsupported"
    DATE_RANGE_REVERSED = "date_range_reversed"
    MULTIPLE_AS_OF_DATES = "multiple_as_of_dates"
    OPEN_BOUND_WITHOUT_COMPARISON = "open_bound_without_comparison"
    COMPARISON_ENDPOINT_MISSING = "comparison_endpoint_missing"
    COMPARISON_PERIODS_OVERLAP = "comparison_periods_overlap"
    # informational
    IMPLIED_PRESENT_ENDPOINT = "implied_present_endpoint"   # "how has X changed since 2019?"
    NON_REQUESTED_DATE_UNRESOLVED = "non_requested_date_unresolved"  # a reference/issue/subject
    #                                    date that cannot be read; it selects no date, so it
    #                                    does not block
    UI_DATE_CONFLICT = "ui_date_conflict"
    UI_DATE_NOT_APPLICABLE = "ui_date_not_applicable"
    DATE_ROLE_INFERRED = "date_role_inferred"
    COMPARISON_REORDERED = "comparison_reordered"
    OPEN_ENDED_COMPARISON = "open_ended_comparison"
    COMPARISON_DOCUMENTS_UNRESOLVED = "comparison_documents_unresolved"
    REFERENCE_AMBIGUOUS = "reference_ambiguous"
    REFERENCE_NOT_IN_CORPUS = "reference_not_in_corpus"
    TITLE_AMBIGUOUS = "title_ambiguous"
    PROVISION_WITHOUT_DOCUMENT = "provision_without_document"
    PROVISION_DOCUMENT_AMBIGUOUS = "provision_document_ambiguous"


BLOCKING_ISSUES = frozenset({
    Issue.INVALID_INPUT, Issue.PAST_TENSE_WITHOUT_DATE, Issue.INTENT_CONFLICT,
    Issue.INVALID_CALENDAR_DATE, Issue.AMBIGUOUS_NUMERIC_DATE, Issue.AMBIGUOUS_FINANCIAL_YEAR,
    Issue.UNSUPPORTED_DATE_EXPRESSION, Issue.RELATIVE_DATE_UNSUPPORTED,
    Issue.DATE_RANGE_REVERSED, Issue.MULTIPLE_AS_OF_DATES, Issue.OPEN_BOUND_WITHOUT_COMPARISON,
    Issue.COMPARISON_ENDPOINT_MISSING, Issue.COMPARISON_PERIODS_OVERLAP})


@dataclass(frozen=True)
class NamedParagraph(_Record):
    document_id: int
    para: str

    def __post_init__(self):
        _check_types(self)
        _doc_id(self, "document_id", self.document_id)
        _text(self, "para", self.para)


@dataclass(frozen=True)
class Period(_Record):
    """A complete calendar period, both ends inclusive (S3). A month is the whole month, a year
    the whole year, a financial year 1 April to 31 March: the first day never stands in for the
    period. `RANGE` is an explicit span between two stated ends and any `start <= end` is valid.
    """
    start: date
    end: date
    granularity: DateGranularity

    def __post_init__(self):
        _check_types(self)
        s, e, g = self.start, self.end, self.granularity
        if e < s:
            _fail(self, f"period runs backwards: {s} to {e}")
        if g is DateGranularity.DAY:
            ok = s == e
        elif g is DateGranularity.MONTH:
            ok = (s.day == 1 and (e.year, e.month) == (s.year, s.month)
                  and e.day == calendar.monthrange(s.year, s.month)[1])
        elif g is DateGranularity.YEAR:
            ok = s == date(s.year, 1, 1) and e == date(s.year, 12, 31)
        elif g is DateGranularity.FINANCIAL_YEAR:
            ok = s == date(s.year, 4, 1) and e == date(s.year + 1, 3, 31)
        else:
            ok = True
        if not ok:
            _fail(self, f"{s} to {e} is not a complete {g.value} period")

    @property
    def window(self):
        return (self.start, self.end)


class BoundOperator(str, Enum):
    BEFORE = "before"      # strictly earlier than the anchor period: ends the day before it starts
    AFTER = "after"        # strictly later than the anchor period: starts the day after it ends
    SINCE = "since"        # from the start of the anchor period, which is included
    UNTIL = "until"        # through the end of the anchor period, which is included


@dataclass(frozen=True)
class Bound(_Record):
    """A one-sided temporal expression ("before March 2022", "since 2019"). The side the user
    did not give stays `None`: it is never filled with the snapshot, today or any other
    date. `anchor` is the full period the user named, and `start`/`end` the closed side that
    results, so the boundary and whether it is included are both preserved."""
    operator: BoundOperator
    anchor: Period
    start: date | None = None
    end: date | None = None

    def __post_init__(self):
        _check_types(self)
        a, op = self.anchor, self.operator
        want = {BoundOperator.BEFORE: (None, a.start - _ONE_DAY),
                BoundOperator.AFTER: (a.end + _ONE_DAY, None),
                BoundOperator.SINCE: (a.start, None),
                BoundOperator.UNTIL: (None, a.end)}[op]
        if (self.start, self.end) != want:
            _fail(self, f"{op.value} {a.start}..{a.end} gives start/end {want}, "
                        f"got {(self.start, self.end)}")

    @property
    def inclusive(self):
        """Whether the anchor period itself is inside the bound."""
        return self.operator in (BoundOperator.SINCE, BoundOperator.UNTIL)


_ONE_DAY = timedelta(days=1)


@dataclass(frozen=True)
class Comparison(_Record):
    """The two sides of a what-changed question. `anchor` DATES compares two dates or periods;
    DOCUMENTS compares two resolved documents (named in the plan's `named_documents`), whose
    dates may be unknown.

    A side is a day (`from_date`/`to_date`) or a complete period (`from_period`/`to_period`),
    never both: a comparison of 2022 with 2025 holds two whole years, not two chosen days.
    `open_ended` means the question gave one side only and the other stays absent: it is not
    invented.

    `to_implied_present` (S3 review, C44 refined) marks a to side the user did not write but
    the wording implies: a present-tense or present-perfect "since" question ("How have the
    rules changed since 2022?") compares with the present. The present is bounded by the
    corpus, so the side is SNAPSHOT_DATE, and the flag says it was implied by the wording and
    is not an explicitly supplied endpoint. The answer must say so, and must disclose
    `current_after_snapshot` when the plan carries it.

    `to_snapshot_bound` (S3 correction B, 2026-12-23) marks a to side the user wrote as "today"
    when the reference day is after the snapshot: the same policy as a standalone "today". The
    side is retrieved at SNAPSHOT_DATE, the latest text held, and `to_requested_date` keeps the
    day actually asked for. The plan carries that day's `after_snapshot` (or `future`) limit:
    snapshot evidence never verifies the requested day. An explicit calendar date after the
    snapshot is never bound this way; it stays as written and unsupported.
    """
    anchor: CompareAnchor
    from_date: date | None = None
    to_date: date | None = None
    from_period: Period | None = None
    to_period: Period | None = None
    open_ended: bool = False
    to_implied_present: bool = False
    to_snapshot_bound: bool = False
    to_requested_date: date | None = None

    def __post_init__(self):
        _check_types(self)
        if self.to_snapshot_bound:
            if (self.anchor is not CompareAnchor.DATES or self.open_ended or self.to_implied_present
                    or self.to_period is not None or self.to_date != SNAPSHOT_DATE):
                _fail(self, "a snapshot-bound side is the snapshot day of a two-sided date "
                            f"comparison: to_date {SNAPSHOT_DATE}, no to_period, not open ended, "
                            "not implied")
            if self.to_requested_date is None or not self.to_requested_date > SNAPSHOT_DATE:
                _fail(self, "a snapshot-bound side keeps the requested day, which is after the "
                            "snapshot")
        elif self.to_requested_date is not None:
            _fail(self, "to_requested_date belongs to a snapshot-bound side only")
        if self.to_implied_present and (self.anchor is not CompareAnchor.DATES or self.open_ended
                                        or self.to_period is not None
                                        or self.to_date != SNAPSHOT_DATE):
            _fail(self, "an implied present side is the snapshot day of a two-sided date "
                        f"comparison: to_date {SNAPSHOT_DATE}, no to_period, not open ended")
        for side in ("from", "to"):
            if getattr(self, f"{side}_date") and getattr(self, f"{side}_period"):
                _fail(self, f"the {side} side is a day or a period, not both")
        have_from, have_to = self.span("from") is not None, self.span("to") is not None
        if self.open_ended:
            if self.anchor is not CompareAnchor.DATES:
                _fail(self, "only a date comparison is open ended")
            if have_from == have_to:
                _fail(self, "an open-ended comparison has exactly one side")
        elif self.anchor is CompareAnchor.DATES and not (have_from and have_to):
            _fail(self, "a date comparison needs both sides (a date or a period each)")
        if have_from and have_to:
            f, t = self.span("from"), self.span("to")
            if not f[1] < t[0]:
                _fail(self, f"the from side {f[0]}..{f[1]} must be before the to side "
                            f"{t[0]}..{t[1]}, with no overlap")

    def span(self, side):
        """(first day, last day) of a side, or None when the side is absent."""
        d, p = getattr(self, f"{side}_date"), getattr(self, f"{side}_period")
        return (d, d) if d else ((p.start, p.end) if p else None)

    @property
    def has_dates(self):
        return any((self.from_date, self.to_date, self.from_period, self.to_period))


@dataclass(frozen=True)
class QueryPlan(_Record):
    """What a question asks, as the S3 rule-based parser reads it (plan §4.A).

    A day is `as_of`. A month, year or financial year is `as_of_window` (first and last day,
    inclusive) and never collapses to a day: picking the first day would invent a date. A
    what-changed question carries `compare`, or neither, which means timeline mode.

    The question's text is deliberately not a field: interactive queries are stored as a hash
    plus the plan (plan §8), so the plan itself must not carry the text.

    **Safety (S3 review).** The plan alone must never let a later stage retrieve on a date the
    user did not ask for:

    - a plan with any blocking issue in `plan_issues` carries no date at all (`date_source`
      NONE, no `as_of`, no window, no dated comparison): a question that needs clarification
      cannot be read as a request for the current rule;
    - a current or point-in-time plan without a blocking issue always carries its date;
    - `date_limits` travel with the plan, so `after_snapshot`, `future`, `snapshot_gap` and
      `current_after_snapshot` cannot be lost by reading the plan without the `ParsedQuery`;
    - `SNAPSHOT_BOUND` (only for "today" after the snapshot) must carry `after_snapshot` or
      `future`: the snapshot stands in for a requested day only with that limit attached.
      An explicit date after the snapshot is never moved: it stays as written.

    **Three different relationship requests** (S3 review, item 7). They are kept apart:

    - identifying a replacement ("which circular replaced X?", "replaced by") is the intent
      `relationship`. Every replacement the answer states must still be supported by a graph
      edge or quoted text; neither flag below relaxes that;
    - `wants_official_link`: the question asks whether **RBI itself** documented the
      relationship ("did RBI officially name the replacement?", "according to RBI",
      "explicitly stated"). The answer must say which source states it (annex link, repeal
      banner, quoted prose) and must not present an inferred link as RBI's own;
    - `wants_source_link`: the question asks for a link, URL or the official source page.
    """
    intent: Intent
    date_source: DateSource
    as_of: date | None = None
    as_of_window: tuple[date, date] | None = None
    date_granularity: DateGranularity | None = None
    compare: Comparison | None = None
    named_documents: tuple[int, ...] = ()
    named_paragraphs: tuple[NamedParagraph, ...] = ()
    references: tuple[str, ...] = ()
    entity_types: tuple[str, ...] = ()
    wants_official_link: bool = False
    plan_issues: tuple[str, ...] = ()
    date_limits: tuple[DateLimit, ...] = ()
    wants_source_link: bool = False

    @property
    def blocking_issues(self):
        return tuple(i for i in self.plan_issues if Issue(i) in BLOCKING_ISSUES)

    @property
    def needs_clarification(self):
        return bool(self.blocking_issues)

    @property
    def unsupported_dates(self):
        return tuple(l for l in self.date_limits if l in UNSUPPORTED_LIMITS)

    def __post_init__(self):
        _check_types(self)
        known = {i.value for i in Issue}
        for i in self.plan_issues:
            if i not in known:
                _fail(self, f"unknown plan issue {i!r}")
        _unique(self, "date_limits", self.date_limits)
        dated = bool(self.as_of or self.as_of_window or (self.compare and self.compare.has_dates))
        if self.blocking_issues:
            if self.date_source is not DateSource.NONE or dated:
                _fail(self, f"blocking issue {self.blocking_issues[0]!r}: a plan that needs "
                            "clarification carries no date, so it cannot be retrieved as if "
                            "one were settled")
        if self.date_source is DateSource.SNAPSHOT_BOUND:
            if self.as_of != SNAPSHOT_DATE:
                _fail(self, f"a snapshot-bound plan is answered at {SNAPSHOT_DATE}")
            if not {DateLimit.AFTER_SNAPSHOT, DateLimit.FUTURE} & set(self.date_limits):
                _fail(self, "a snapshot-bound plan must carry the after_snapshot or future "
                            "limit of the day actually asked for")
        for d in self.named_documents:
            _doc_id(self, "named_documents", d)
        _unique(self, "named_documents", self.named_documents)
        for p in self.named_paragraphs:
            if p.document_id not in self.named_documents:
                _fail(self, f"paragraph {p.para} names document {p.document_id}, "
                            "which is not in named_documents")
        for name in ("references", "entity_types", "plan_issues"):
            for s in getattr(self, name):
                _text(self, name, s)

        if self.as_of is not None and self.as_of_window is not None:
            _fail(self, "as_of and as_of_window are exclusive: a day or a window, not both")
        if self.as_of is not None and self.date_granularity is not DateGranularity.DAY:
            _fail(self, "as_of is a day, so date_granularity must be 'day'")
        if self.as_of_window is not None:
            start, end = self.as_of_window
            if not start <= end:
                _fail(self, f"as_of_window runs backwards: {start} to {end}")
            if self.date_granularity in (None, DateGranularity.DAY):
                _fail(self, "as_of_window needs a month, year or financial_year granularity")
        if self.as_of is None and self.as_of_window is None and self.date_granularity is not None:
            _fail(self, "date_granularity is set but there is no date")

        if self.date_source is DateSource.ORACLE:
            _fail(self, "the parser never sees the gold date; oracle belongs to run rows only")
        if self.compare is not None and self.compare.to_implied_present and not any(
                i == Issue.IMPLIED_PRESENT_ENDPOINT.value for i in self.plan_issues):
            _fail(self, "an implied present side is disclosed in plan_issues")
        if (self.compare is not None and self.compare.to_snapshot_bound
                and not {DateLimit.AFTER_SNAPSHOT, DateLimit.FUTURE} & set(self.date_limits)):
            _fail(self, "a snapshot-bound comparison side must carry the after_snapshot or "
                        "future limit of the day actually asked for")
        if self.date_source is DateSource.DEFAULT_SNAPSHOT and self.as_of != SNAPSHOT_DATE:
            _fail(self, f"a default date must be the snapshot date {SNAPSHOT_DATE}, got {self.as_of}")
        if self.date_source is DateSource.NONE and (self.as_of or self.as_of_window):
            _fail(self, "date_source 'none' cannot carry a date")
        if (self.date_source not in (DateSource.NONE, DateSource.DEFAULT_SNAPSHOT)
                and not (self.as_of or self.as_of_window or
                         (self.compare and self.compare.has_dates))):
            _fail(self, f"date_source {self.date_source.value!r} says a date was found, "
                        "but the plan has none")

        if self.compare is not None:
            if self.intent is not Intent.WHAT_CHANGED:
                _fail(self, "only a what_changed plan carries a comparison")
            if self.compare.anchor is CompareAnchor.DOCUMENTS and len(self.named_documents) < 2:
                _fail(self, "a document comparison needs two named documents")
        if (not self.blocking_issues and self.intent in (Intent.CURRENT, Intent.POINT_IN_TIME)
                and not (self.as_of or self.as_of_window)):
            _fail(self, f"a {self.intent.value} plan with no blocking issue must carry its date")


# ---------------------------------------------------------------------------------------------
# Parsed query (S3): the plan plus everything the parser found and everything it could not settle
# ---------------------------------------------------------------------------------------------
#
# `QueryPlan` is the one record later stages read to decide what to retrieve. `ParsedQuery`
# wraps it with what the plan deliberately does not hold: the question text (a plan is stored
# without it, plan section 8), every temporal expression with the role it played, references and
# institution hints with their original wording, and the ambiguities. The parser decides nothing
# about eligibility: it prepares a request.

class DateRole(str, Enum):
    """What a date in the question is FOR. Only AS_OF, COMPARE_FROM, COMPARE_TO, RANGE_START,
    RANGE_END and BOUND ask for a rule on that date; every other role is the question's subject
    or a way to identify a document, and never selects the as-of date."""
    AS_OF = "as_of"
    COMPARE_FROM = "compare_from"
    COMPARE_TO = "compare_to"
    RANGE_START = "range_start"
    RANGE_END = "range_end"
    BOUND = "bound"                        # before / after / since / until
    CURRENT = "current"                    # now, today, currently
    DOCUMENT_ISSUE = "document_issue"      # "the circular issued in 2022": identifies a document
    REFERENCE_DATE = "reference_date"      # the date printed with a reference: "... dated 2.9.2022"
    SUBJECT_PERIOD = "subject_period"      # a reporting period or compliance deadline
    UNRESOLVED = "unresolved"              # found, but invalid or unsupported: see `problem`


REQUESTED_ROLES = frozenset({DateRole.AS_OF, DateRole.COMPARE_FROM, DateRole.COMPARE_TO,
                             DateRole.RANGE_START, DateRole.RANGE_END, DateRole.BOUND,
                             DateRole.CURRENT})
NON_REQUESTED_ROLES = frozenset({DateRole.DOCUMENT_ISSUE, DateRole.REFERENCE_DATE,
                                 DateRole.SUBJECT_PERIOD})


class ParseStatus(str, Enum):
    OK = "ok"
    NEEDS_CLARIFICATION = "needs_clarification"
    INVALID_INPUT = "invalid_input"


@dataclass(frozen=True)
class Ambiguity(_Record):
    issue: Issue
    detail: str
    span: tuple[int, int] | None = None
    candidates: tuple[str, ...] = ()

    def __post_init__(self):
        _check_types(self)
        _text(self, "detail", self.detail)

    @property
    def blocking(self):
        return self.issue in BLOCKING_ISSUES


@dataclass(frozen=True)
class TemporalMention(_Record):
    """One date expression found in the question, with the role it plays. A mention with
    `period` is a complete period (never its first day); with `bound` a one-sided expression;
    with neither, `problem` says why it could not be resolved."""
    text: str
    span: tuple[int, int]
    role: DateRole
    period: Period | None = None
    bound: Bound | None = None
    is_current: bool = False
    cue: str | None = None                 # the wording that decided the role
    problem: Issue | None = None
    limits: tuple[DateLimit, ...] = ()

    def __post_init__(self):
        _check_types(self)
        _text(self, "text", self.text)
        if not 0 <= self.span[0] < self.span[1]:
            _fail(self, f"bad span {self.span}")
        if self.period and self.bound:
            _fail(self, "a mention is a period or a bound, not both")
        resolved = self.period is not None or self.bound is not None
        # S3 review: a date that cannot be read (03/04/2022) keeps its role when the words say it
        # only identifies a document or names the rule's subject. It selects no date, so it
        # carries its problem and no period, and does not block. A requested date that cannot be
        # read is UNRESOLVED, and blocks.
        if self.role is DateRole.UNRESOLVED and self.problem is None:
            _fail(self, "an unresolved mention carries its problem")
        if self.problem is not None and self.role not in (DateRole.UNRESOLVED, *NON_REQUESTED_ROLES):
            _fail(self, f"a {self.role.value} mention cannot carry a problem: a requested date "
                        "that cannot be read is unresolved")
        if self.problem is not None and resolved:
            _fail(self, "a mention with a problem has no period or bound")
        if self.role is DateRole.BOUND and self.bound is None:
            _fail(self, "a bound mention needs its bound")
        if self.role is not DateRole.BOUND and self.bound is not None:
            _fail(self, "only a bound mention carries a bound")
        if (self.role not in (DateRole.UNRESOLVED, DateRole.CURRENT, DateRole.BOUND)
                and not self.period and self.problem is None):
            _fail(self, f"a {self.role.value} mention needs its period")
        if self.is_current and self.role is not DateRole.CURRENT and self.role not in (
                DateRole.COMPARE_FROM, DateRole.COMPARE_TO):
            _fail(self, "is_current belongs to current expressions and comparison endpoints")


class ReferenceKind(str, Enum):
    DOCUMENT_ID = "document_id"            # "Id=12848", "document 12848"
    RBI_REFERENCE = "rbi_reference"        # RBI/2025-26/36
    DEPARTMENT_REFERENCE = "department_reference"      # DOR.STR.REC.19/21.07.001/2025-26
    NOTIFICATION_REFERENCE = "notification_reference"  # DFC.117/DG(SPT)/98
    TITLE = "title"
    URL = "url"                            # an RBI page address that names a different endpoint


@dataclass(frozen=True)
class Reference(_Record):
    """A regulatory identifier as written (`raw`) and as compared (`normalised`). `document_ids`
    are the corpus documents it matches: none (not found), one (resolved) or several (ambiguous:
    nothing is chosen for the user)."""
    kind: ReferenceKind
    raw: str
    normalised: str
    span: tuple[int, int]
    document_ids: tuple[int, ...] = ()

    def __post_init__(self):
        _check_types(self)
        _text(self, "raw", self.raw)
        _text(self, "normalised", self.normalised)
        for d in self.document_ids:
            _doc_id(self, "document_ids", d)
        _unique(self, "document_ids", self.document_ids)

    @property
    def resolved(self):
        return len(self.document_ids) == 1


class ProvisionKind(str, Enum):
    PARAGRAPH = "paragraph"
    CLAUSE = "clause"
    SUB_CLAUSE = "sub_clause"
    ANNEX = "annex"
    APPENDIX = "appendix"
    CHAPTER = "chapter"
    SECTION = "section"
    REGULATION = "regulation"
    SCHEDULE = "schedule"
    ITEM = "item"


@dataclass(frozen=True)
class ProvisionRef(_Record):
    """A paragraph, clause, annex or similar as written (`raw`) and as compared (`label`:
    "3.1(d)", "III"). `document_id` is set only when the question names exactly one document,
    and is otherwise None: a provision number alone does not say which document it is in."""
    kind: ProvisionKind
    raw: str
    label: str
    span: tuple[int, int]
    document_id: int | None = None

    def __post_init__(self):
        _check_types(self)
        _text(self, "raw", self.raw)
        _text(self, "label", self.label)
        if self.document_id is not None:
            _doc_id(self, "document_id", self.document_id)


class Category(str, Enum):
    BANK = "bank"
    NBFC = "nbfc"
    HFC = "hfc"
    CIC = "cic"


class Polarity(str, Enum):
    POSITIVE = "positive"      # the question is about this category
    EXCLUDED = "excluded"      # "other than NBFCs", "not for banks"
    CONTRAST = "contrast"      # "versus NBFCs", "unlike banks"


@dataclass(frozen=True)
class InstitutionMention(_Record):
    """A company category the question mentions. It is a scope hint only: naming a category does
    not show that any regulation applies to it, and nothing is excluded because of it."""
    category: Category
    raw: str
    span: tuple[int, int]
    polarity: Polarity = Polarity.POSITIVE
    detail: str | None = None              # a sub-type: small_finance_bank, urban_cooperative_bank

    def __post_init__(self):
        _check_types(self)
        _text(self, "raw", self.raw)


@dataclass(frozen=True)
class EndpointSegments(_Record):
    """One requested date or period split where the eligible collection changes inside it
    (plan 4.A, "the filter is evaluated at both ends of the window"). Each segment is a
    closed day range; more than one means the answer must be given per segment."""
    role: DateRole
    segments: tuple[tuple[date, date], ...]

    def __post_init__(self):
        _check_types(self)
        if not self.segments:
            _fail(self, "an endpoint has at least one segment")
        for a, b in self.segments:
            if b < a:
                _fail(self, f"segment {a}..{b} runs backwards")
        for (_, b), (c, _) in zip(self.segments, self.segments[1:]):
            if c != b + _ONE_DAY:
                _fail(self, "segments must be consecutive and gap-free")

    @property
    def split(self):
        return len(self.segments) > 1


@dataclass(frozen=True)
class ParsedQuery(_Record):
    """What the S3 parser returns. `question` is the original text, unchanged, and is also the
    text for dense and keyword search: every date, number and reference stays in it, because the
    reference tokens are what BM25 matches. `plan` is None only for an invalid input or an
    intent conflict, where no single intent can be named without guessing.
    """
    question: str
    reference_date: date
    status: ParseStatus
    intent_candidates: tuple[Intent, ...]
    plan: QueryPlan | None = None
    ui_date: date | None = None
    ui_conflict: bool = False
    date_basis: str = ""
    temporal: tuple[TemporalMention, ...] = ()
    date_limits: tuple[DateLimit, ...] = ()
    references: tuple[Reference, ...] = ()
    provisions: tuple[ProvisionRef, ...] = ()
    institutions: tuple[InstitutionMention, ...] = ()
    ambiguities: tuple[Ambiguity, ...] = ()
    segmentation: tuple[EndpointSegments, ...] = ()

    def __post_init__(self):
        _check_types(self)
        blocking = [a for a in self.ambiguities if a.blocking]
        if self.status is ParseStatus.INVALID_INPUT:
            if self.plan is not None or self.intent_candidates:
                _fail(self, "an invalid input has no plan and no intent")
            if not any(a.issue is Issue.INVALID_INPUT for a in self.ambiguities):
                _fail(self, "an invalid input says so in its ambiguities")
            return
        if self.status is ParseStatus.OK and blocking:
            _fail(self, f"status ok with blocking ambiguity {blocking[0].issue.value!r}")
        if self.status is ParseStatus.NEEDS_CLARIFICATION and not blocking:
            _fail(self, "needs_clarification without a blocking ambiguity")
        if self.plan is None:
            if len(self.intent_candidates) < 2:
                _fail(self, "no plan without two competing intents: do not force one")
        else:
            if self.intent_candidates != (self.plan.intent,):
                _fail(self, "a plan's intent is the only intent candidate")
            if set(self.plan.plan_issues) != {a.issue.value for a in self.ambiguities}:
                _fail(self, "the plan's issues are exactly the ambiguities' issues")
            if self.plan.date_limits != self.date_limits:
                _fail(self, "the plan carries the same date limits as the parse")
        if self.ui_conflict and self.ui_date is None:
            _fail(self, "a UI conflict needs a UI date")
        if self.ui_conflict != any(a.issue is Issue.UI_DATE_CONFLICT for a in self.ambiguities):
            _fail(self, "ui_conflict and the ui_date_conflict ambiguity go together")
        for r in self.references:
            if r.kind is ReferenceKind.DOCUMENT_ID and not _text_ok(self.question, r.span):
                _fail(self, "a reference's span lies outside the question")
        for t in self.temporal:
            if not _text_ok(self.question, t.span):
                _fail(self, "a mention's span lies outside the question")

    @property
    def search_text(self):
        """The text to search with: the question itself, unchanged."""
        return self.question

    @property
    def needs_clarification(self):
        return self.status is not ParseStatus.OK

    @property
    def unsupported_dates(self):
        return tuple(l for l in self.date_limits if l in UNSUPPORTED_LIMITS)

    def retrieval_plan(self):
        """The plan, for a stage that is about to retrieve. Refuses a parse that needs
        clarification or is invalid: such a question has no settled date or intent, and must be
        answered with a clarification request, never with a default-date retrieval. This is
        the one entry point S5 uses (plan section 4.A, "S5 usage contract")."""
        if self.status is not ParseStatus.OK or self.plan is None:
            codes = sorted({a.issue.value for a in self.ambiguities if a.blocking})
            raise ContractError(f"ParsedQuery: status {self.status.value}; not retrievable "
                                f"until clarified ({', '.join(codes) or 'no plan'})")
        return self.plan


def _text_ok(question, span):
    return 0 <= span[0] < span[1] <= len(question)


# ---------------------------------------------------------------------------------------------
# Validity windows and the ledger (shapes for S1; nothing here computes them)
# ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class WindowEnd(_Record):
    """Why and when a window closes. `basis` says how the date is known, so an assumed or
    unavailable date can never pass as stated."""
    on: date
    reason: ExclusionReason
    basis: DateBasis
    by_document_id: int | None = None      # the replacement, or the withdrawing circular
    reference: str | None = None           # e.g. DOR.RRC.REC.302/33-01-010/2025-26
    uncertain_until: date | None = None    # multi-instrument pages: the last withdrawal date

    def __post_init__(self):
        _check_types(self)
        if self.reason not in END_REASONS:
            _fail(self, f"{self.reason.value!r} cannot close a window")
        if self.by_document_id is not None:
            _doc_id(self, "by_document_id", self.by_document_id)
        if self.reason is _R.REPLACED_BY and self.by_document_id is None:
            _fail(self, "replaced_by must name the replacing document")
        if self.reason is _R.PARTIALLY_WITHDRAWN_UNCERTAIN:
            if self.uncertain_until is None or not self.on < self.uncertain_until:
                _fail(self, "partially_withdrawn_uncertain needs a later uncertain_until date")
        elif self.uncertain_until is not None:
            _fail(self, "uncertain_until belongs to partially_withdrawn_uncertain only")


@dataclass(frozen=True)
class ValidityWindow(_Record):
    """`[valid_from, end.on)`: the dates on which a unit's text may be presented as in force.

    A window that can never open has `never_reason` and no dates. A window that opens has a
    `start_reason`, the ledger reason for any date before `valid_from`.
    """
    valid_from: date | None = None
    start_reason: ExclusionReason | None = None
    end: WindowEnd | None = None
    never_reason: ExclusionReason | None = None

    def __post_init__(self):
        _check_types(self)
        if self.never_reason is not None:
            if self.never_reason not in NEVER_REASONS:
                _fail(self, f"{self.never_reason.value!r} cannot make a window empty")
            if self.valid_from or self.start_reason or self.end:
                _fail(self, "an empty window (never_reason) has no dates or other reasons")
            return
        if self.valid_from is None:
            _fail(self, "a window with no start must say why with never_reason; "
                        "a unit with no start date is never treated as valid")
        if self.start_reason not in START_REASONS:
            _fail(self, "an open window needs a start_reason for dates before valid_from")
        if self.end is not None and not self.valid_from < self.end.on:
            _fail(self, f"window closes on {self.end.on}, not after it opens on "
                        f"{self.valid_from}; an empty window needs never_reason")

    @property
    def is_empty(self):
        return self.never_reason is not None

    @property
    def valid_until(self):
        """Exclusive end date, or None when open-ended."""
        return self.end.on if self.end else None

    def covers(self, d):
        """The range test the index applies: valid_from <= d < valid_until."""
        if type(d) is not date:
            raise ContractError(f"covers() needs a datetime.date, got {d!r}")
        if self.is_empty:
            return False
        return self.valid_from <= d and (self.end is None or d < self.end.on)


def _check_closure_allowed(record, config, reason, basis):
    """Decision C, enforced wherever a configuration meets a replacement."""
    if reason is not _R.REPLACED_BY:
        return
    if basis is None:
        _fail(record, "replaced_by must carry its date basis")
    if basis not in CLOSURE_BASES_ALLOWED[config]:
        _fail(record, f"configuration {config.value!r} may not close a document on a "
                      f"{basis.value!r} date (allowed: "
                      f"{sorted(b.value for b in CLOSURE_BASES_ALLOWED[config]) or 'none'})")


@dataclass(frozen=True)
class ConfiguredWindow(_Record):
    config: EligibilityConfig
    window: ValidityWindow

    def __post_init__(self):
        _check_types(self)
        if self.window.end is not None:
            _check_closure_allowed(self, self.config, self.window.end.reason,
                                   self.window.end.basis)


@dataclass(frozen=True)
class ExclusionRecord(_Record):
    """One ledger row: a unit excluded on `as_of` under `config`, and why (plan §6.3).

    `reason_date` is the date the reason rests on: the start date for not_yet_in_force,
    `text_as_of` for text_newer_than_date, the withdrawal or closure date for the past-dated
    reasons.
    """
    unit_id: str
    document_id: int
    reason: ExclusionReason
    config: EligibilityConfig
    as_of: date
    reason_date: date | None = None
    basis: DateBasis | None = None
    by_document_id: int | None = None
    reference: str | None = None
    sentence: str | None = None            # e.g. the commencement sentence

    def __post_init__(self):
        _check_types(self)
        _doc_id(self, "document_id", self.document_id)
        kind = UnitKind.PROVISION_SPAN if "#" in self.unit_id else UnitKind.CHUNK
        if _unit_id(self, self.unit_id, kind) != self.document_id:
            _fail(self, f"unit {self.unit_id} does not belong to document {self.document_id}")
        if self.by_document_id is not None:
            _doc_id(self, "by_document_id", self.by_document_id)
        d = self.reason_date
        if self.reason in _FUTURE_DATED | _PAST_DATED and d is None:
            _fail(self, f"{self.reason.value!r} must give the date it rests on")
        if self.reason in _FUTURE_DATED and not d > self.as_of:
            _fail(self, f"{self.reason.value!r} on {self.as_of} needs a later date, got {d}")
        if self.reason in _PAST_DATED and not d <= self.as_of:
            _fail(self, f"{self.reason.value!r} on {self.as_of} cannot rest on the later date {d}")
        if self.reason is _R.REPLACED_BY and self.by_document_id is None:
            _fail(self, "replaced_by must name the replacing document")
        _check_closure_allowed(self, self.config, self.reason, self.basis)


# ---------------------------------------------------------------------------------------------
# Retrieval unit (S1, S2)
# ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class RetrievalUnit(_Record):
    """One searchable text: a chunk, or (from S2) a located provision span inside one.

    Carries the text because the index embeds it and a span's text exists nowhere else. Fields
    copied from the chunk are the ones that decide or explain eligibility, plus the tier fields
    §11 reports by. Era, title and references are joined from documents by `document_id`.

    `chunk_id` is the source chunk: the unit itself for a chunk, the parent for a span.
    `windows` holds one window per configuration. S1 fills it; it may be empty until then.
    """
    unit_id: str
    unit_kind: UnitKind
    chunk_id: str
    document_id: int
    corpus: Corpus
    text: str
    effective_from: date | None
    effective_from_status: EffectiveFromStatus
    effective_from_source: EffectiveFromSource
    mutable: bool
    text_as_of: date | None
    boundary_confidence: BoundaryConfidence
    chunk_granularity: ChunkGranularity
    clause_ref: str | None = None
    provision: str | None = None
    span: tuple[int, int] | None = None    # [start_char, end_char) in the parent chunk's text
    windows: tuple[ConfiguredWindow, ...] = ()
    flags: tuple[str, ...] = ()

    def __post_init__(self):
        _check_types(self)
        _doc_id(self, "document_id", self.document_id)
        _text(self, "text", self.text)
        if _unit_id(self, self.unit_id, self.unit_kind) != self.document_id:
            _fail(self, f"unit {self.unit_id} does not belong to document {self.document_id}")
        if _chunk_doc(self, self.chunk_id) != self.document_id:
            _fail(self, f"chunk {self.chunk_id} does not belong to document {self.document_id}")

        if self.unit_kind is UnitKind.CHUNK:
            if self.unit_id != self.chunk_id:
                _fail(self, "a chunk unit's id is its chunk id")
            if self.provision is not None or self.span is not None:
                _fail(self, "provision and span belong to provision spans only")
            if self.effective_from_status in PROVISION_STATUSES:
                _fail(self, f"{self.effective_from_status.value!r} belongs to provision spans only")
            if self.effective_from_source is EffectiveFromSource.PROVISION_OVERLAY:
                _fail(self, "a chunk's date does not come from the provision overlay")
        else:
            if self.provision is None or self.span is None:
                _fail(self, "a provision span needs its provision and its span")
            if self.unit_id != f"{self.chunk_id}#{self.provision}":
                _fail(self, f"a provision span's id is '<chunk id>#<provision>', got {self.unit_id}")
            start, end = self.span
            if not 0 <= start < end:
                _fail(self, f"span must satisfy 0 <= start < end, got {self.span}")
            if self.effective_from_status not in PROVISION_STATUSES:
                _fail(self, "a provision span's status is stated_for_this_provision or start_unknown")
            if self.effective_from_source is not EffectiveFromSource.PROVISION_OVERLAY:
                _fail(self, "a provision span's date comes from the provision overlay")

        if (self.effective_from is None) != (self.effective_from_status in NO_START_DATE):
            _fail(self, f"effective_from {self.effective_from} contradicts status "
                        f"{self.effective_from_status.value!r}")
        if self.mutable and self.text_as_of is None:
            _fail(self, "a mutable unit must say which date its text is as of")
        if self.chunk_granularity is not ChunkGranularity.CLAUSE and self.clause_ref is not None:
            _fail(self, f"a {self.chunk_granularity.value} chunk has no clause_ref; do not invent one")
        if (self.chunk_granularity is ChunkGranularity.CLAUSE
                and self.boundary_confidence is BoundaryConfidence.NONE):
            _fail(self, "clause granularity needs detected or structural boundaries")
        for s in self.flags:
            _text(self, "flags", s)

        _unique(self, "windows", [w.config for w in self.windows])
        for cw in self.windows:
            w = cw.window
            if self.effective_from is None and not w.is_empty:
                _fail(self, f"{cw.config.value}: a unit with no start date is never valid")
            if w.is_empty:
                continue
            if self.effective_from is not None and w.valid_from < self.effective_from:
                _fail(self, f"{cw.config.value}: window opens {w.valid_from}, before the "
                            f"unit's start date {self.effective_from}")
            if self.mutable and w.valid_from < self.text_as_of:
                _fail(self, f"{cw.config.value}: mutable text as of {self.text_as_of} "
                            f"cannot be valid from {w.valid_from} (decision B)")

    def window(self, config):
        """This unit's window under `config`, or None if S1 has not computed it."""
        for cw in self.windows:
            if cw.config is config:
                return cw.window
        return None


# ---------------------------------------------------------------------------------------------
# Search entry (S4): the exact text ranking, reranking and evidence cards may see
# ---------------------------------------------------------------------------------------------

class EntryVariant(str, Enum):
    WHOLE_UNIT = "whole_unit"    # the shown unit's own text, unchanged
    SPANS_CUT = "spans_cut"      # the shown chunk unit's text with ineligible provision spans cut out
    # Several provision spans eligible together while their parent is not: their texts in source
    # order, nothing between them. Each part keeps its own unit, provision and source offsets.
    PROVISIONS_COMBINED = "provisions_combined"


_HEX64 = re.compile(r"[0-9a-f]{64}")


def text_sha256(text):
    """The text hash every search entry and the embedding cache use: SHA-256 of the UTF-8 bytes,
    with no normalisation of any kind."""
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Interval(_Record):
    """`[valid_from, valid_until)`; a missing end means open-ended."""
    valid_from: date
    valid_until: date | None = None

    def __post_init__(self):
        _check_types(self)
        if self.valid_until is not None and not self.valid_from < self.valid_until:
            _fail(self, f"interval is empty or runs backwards: {self.valid_from} to {self.valid_until}")

    def covers(self, d):
        return self.valid_from <= d and (self.valid_until is None or d < self.valid_until)


@dataclass(frozen=True)
class EntryWindows(_Record):
    """The dates on which an entry is the text shown, under one configuration. Several intervals
    are allowed (a text can stop and start again), but they are sorted, disjoint and never
    adjacent: two adjacent intervals of one text are one interval."""
    config: EligibilityConfig
    intervals: tuple[Interval, ...] = ()

    def __post_init__(self):
        _check_types(self)
        for a, b in zip(self.intervals, self.intervals[1:]):
            if a.valid_until is None or not a.valid_until < b.valid_from:
                _fail(self, f"{self.config.value}: intervals overlap, touch or are unsorted: "
                            f"{a.valid_from}..{a.valid_until} then {b.valid_from}..{b.valid_until}")

    def covers(self, d):
        return any(i.covers(d) for i in self.intervals)


@dataclass(frozen=True)
class CutSpan(_Record):
    """A provision span cut out of an entry's text because it is not eligible on the entry's
    dates. Metadata only: nothing about it, not even a marker, is in the searchable text."""
    unit_id: str
    provision: str
    span: tuple[int, int]                    # [start, end) in the parent chunk's `text`
    reasons: tuple[ExclusionReason, ...]     # why it is not shown, over the entry's dates

    def __post_init__(self):
        _check_types(self)
        _unit_id(self, self.unit_id, UnitKind.PROVISION_SPAN)
        if not 0 <= self.span[0] < self.span[1]:
            _fail(self, f"span must satisfy 0 <= start < end, got {self.span}")
        if not self.reasons:
            _fail(self, "a cut span must say why it is not shown")
        _unique(self, "reasons", self.reasons)


@dataclass(frozen=True)
class SearchEntry(_Record):
    """One text that dense search, BM25, the reranker and the evidence card all see, with the
    dates on which it is the text of its chunk (plan §5, decisions D-S3a to D-S3c).

    - `shown_unit_id` is the retrieval unit cited: the chunk unit, or a provision span unit shown
      on its own. Identical texts from different units are different entries: their citations,
      provenance and windows stay apart. They share an embedding through `text_hash`.
    - `text` is exactly the concatenation of `source_segments`, slices of the parent chunk's
      `text` field (whose SHA-256 is `source_text_hash`). It holds no generated annotation.
    - `cut` lists the provision spans removed from a `spans_cut` entry, with their reasons.
    - `included_provisions` lists provision units whose whole text is inside this entry.
    - `provisions_combined`: two or more provision spans shown together while their parent is not
      eligible. `included_provisions` are the parts **in source order**, `source_segments[i]` is the
      exact span of part i, and `shown_unit_id` is the first part. Cite `cited_units`, never
      `shown_unit_id` alone. The parts are joined with nothing between them, as at a cut (C42).
    - **Boundaries.** An entry with more than one segment is not one continuous quotation:
      `pieces()` gives each piece's place in `text` and in the source, and its unit. A card must
      present the pieces as separate passages.
    - `windows` holds, per configuration, the intervals on which this is the text shown. An entry
      with no interval under any configuration is never written (D-S3a).
    """
    entry_id: str
    variant: EntryVariant
    shown_unit_id: str
    shown_unit_kind: UnitKind
    chunk_id: str
    document_id: int
    corpus: Corpus
    text: str
    text_hash: str
    source_text_hash: str
    source_segments: tuple[tuple[int, int], ...]
    windows: tuple[EntryWindows, ...]
    included_provisions: tuple[str, ...] = ()
    cut: tuple[CutSpan, ...] = ()
    clause_ref: str | None = None

    def __post_init__(self):
        _check_types(self)
        _doc_id(self, "document_id", self.document_id)
        _text(self, "text", self.text)
        if _unit_id(self, self.shown_unit_id, self.shown_unit_kind) != self.document_id:
            _fail(self, f"unit {self.shown_unit_id} does not belong to document {self.document_id}")
        if _chunk_doc(self, self.chunk_id) != self.document_id:
            _fail(self, f"chunk {self.chunk_id} does not belong to document {self.document_id}")
        own_chunk = self.shown_unit_id.partition("#")[0]
        if own_chunk != self.chunk_id:
            _fail(self, f"unit {self.shown_unit_id} is not a unit of chunk {self.chunk_id}")
        for name in ("text_hash", "source_text_hash"):
            if not _HEX64.fullmatch(getattr(self, name)):
                _fail(self, f"{name} must be a lowercase SHA-256 hex digest")
        if self.text_hash != text_sha256(self.text):
            _fail(self, "text_hash is not the SHA-256 of text")

        combined = self.variant is EntryVariant.PROVISIONS_COMBINED
        if self.variant is EntryVariant.WHOLE_UNIT:
            if self.cut:
                _fail(self, "a whole_unit entry cuts nothing")
            if self.entry_id != self.shown_unit_id:
                _fail(self, f"a whole_unit entry's id is its unit id, got {self.entry_id!r}")
        elif combined:
            parts = self.included_provisions
            if self.cut:
                _fail(self, "a provisions_combined entry shows no parent, so it cuts nothing from one")
            if self.shown_unit_kind is not UnitKind.PROVISION_SPAN:
                _fail(self, "a provisions_combined entry shows provision spans")
            if len(parts) < 2:
                _fail(self, "a provisions_combined entry combines at least two provision spans")
            if self.shown_unit_id != parts[0]:
                _fail(self, "a provisions_combined entry's shown unit is its first part")
            if len(self.source_segments) != len(parts):
                _fail(self, "a provisions_combined entry has exactly one source segment per part")
            want = f"{self.chunk_id}|provisions:{','.join(parts)}"
            if self.entry_id != want:
                _fail(self, f"a provisions_combined entry's id is {want!r}, got {self.entry_id!r}")
        else:
            if not self.cut:
                _fail(self, "a spans_cut entry must name what it cut")
            if self.shown_unit_kind is not UnitKind.CHUNK:
                _fail(self, "only a chunk unit has provision spans to cut")
            want = f"{self.shown_unit_id}|minus:{','.join(sorted(c.unit_id for c in self.cut))}"
            if self.entry_id != want:
                _fail(self, f"a spans_cut entry's id is {want!r}, got {self.entry_id!r}")
        for c in self.cut:
            if c.unit_id.partition("#")[0] != self.chunk_id:
                _fail(self, f"cut span {c.unit_id} is not in chunk {self.chunk_id}")
        _unique(self, "cut", [c.unit_id for c in self.cut])
        _unique(self, "included_provisions", self.included_provisions)
        if set(self.included_provisions) & {c.unit_id for c in self.cut}:
            _fail(self, "a provision cannot be both included and cut")

        for m in self.included_provisions:
            _unit_id(self, m, UnitKind.PROVISION_SPAN)
            if m.partition("#")[0] != self.chunk_id:
                _fail(self, f"included provision {m} is not in chunk {self.chunk_id}")
        if not self.source_segments:
            _fail(self, "an entry must trace to at least one source segment")
        segs = self.source_segments
        # Two parts of a combined entry may touch (two adjacent provisions); the pieces of one
        # unit's text are always separated by what was cut.
        apart = (lambda s, t: s[1] <= t[0]) if combined else (lambda s, t: s[1] < t[0])
        if any(not 0 <= a < b for a, b in segs) or any(
                not apart(s, t) for s, t in zip(segs, segs[1:])):
            _fail(self, f"source segments must be non-empty, sorted, disjoint and separated by "
                        f"what was cut: {segs}")
        if sum(b - a for a, b in self.source_segments) != len(self.text):
            _fail(self, "the source segments' lengths do not add up to the text's")
        for c in self.cut:
            for a, b in self.source_segments:
                if a < c.span[1] and c.span[0] < b:
                    _fail(self, f"cut span {c.unit_id} overlaps a retained segment")

        _unique(self, "windows", [w.config for w in self.windows])
        if not any(w.intervals for w in self.windows):
            _fail(self, "an entry that is never shown under any configuration is not searchable")

    def window(self, config):
        for w in self.windows:
            if w.config is config:
                return w
        return EntryWindows(config=config)

    @property
    def cited_units(self):
        """The retrieval units this entry's text comes from, in source order."""
        if self.variant is EntryVariant.PROVISIONS_COMBINED:
            return self.included_provisions
        return (self.shown_unit_id,)

    @property
    def continuous(self):
        """True when the text is one unbroken passage of the source."""
        return len(self.source_segments) == 1

    def pieces(self):
        """((unit_id, (source start, end), (text start, end)), ...): where each passage sits.
        Passages are separate: a card must never join two of them into one quotation."""
        out, pos = [], 0
        for i, (a, b) in enumerate(self.source_segments):
            unit = (self.included_provisions[i] if self.variant is EntryVariant.PROVISIONS_COMBINED
                    else self.shown_unit_id)
            out.append((unit, (a, b), (pos, pos + b - a)))
            pos += b - a
        return tuple(out)

    def covers(self, d, config):
        if type(d) is not date:
            raise ContractError(f"covers() needs a datetime.date, got {d!r}")
        return self.window(config).covers(d)


# ---------------------------------------------------------------------------------------------
# Evidence card (S5 to S8)
# ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Amendment(_Record):
    """A later instrument that amends the card's document (plan §6.2). It never closes it."""
    by_document_id: int
    basis: DateBasis
    amended_on: date | None = None
    provision: str | None = None

    def __post_init__(self):
        _check_types(self)
        _doc_id(self, "by_document_id", self.by_document_id)


_CARD_ID = re.compile(r"[EX][1-9]\d*")


@dataclass(frozen=True)
class EvidenceCard(_Record):
    """LEGACY (S0), kept unchanged. The authoritative evidence contract is `s8-evidence-1`
    (`src/generate/evidence.py`, approved 2026-12-23); new code must not produce this record.
    Its `in_force` field predates the rule that eligibility is never a legal finding.

    One unit as the generator sees it (plan §4.H) and the evaluator scores it (§7).

    `E` cards are eligible evidence. `X` cards are excluded units from the complement search:
    context, never evidence of a current rule, so each carries its ledger record.

    `in_force` is for the run's single as-of date; None when the run has none (timeline mode,
    or no eligibility configuration). `window` is the unit's window under the run's
    configuration. `effective_from_status` is the date basis R4 asks for: only
    stated values may be presented as fact.

    `scope_mismatch` is None until the S6 entity-scope annotation has run.
    """
    card_id: str
    unit_id: str
    unit_kind: UnitKind
    document_id: int
    title: str
    url: str
    text: str
    effective_from: date | None
    effective_from_status: EffectiveFromStatus
    effective_from_source: EffectiveFromSource
    in_force: bool | None = None
    window: ValidityWindow | None = None
    rbi_ref: str | None = None
    dept_ref: str | None = None
    issue_date: date | None = None
    clause_ref: str | None = None
    commencement_sentence: str | None = None
    exclusion: ExclusionRecord | None = None
    also_in: tuple[str, ...] = ()
    entity_scope: tuple[str, ...] = ()
    scope_mismatch: bool | None = None
    edition_group: str | None = None
    conflict: bool = False
    amended_after_text: tuple[Amendment, ...] = ()
    source_quality: tuple[str, ...] = ()
    masked_provisions: tuple[str, ...] = ()
    flags: tuple[str, ...] = ()

    def __post_init__(self):
        _check_types(self)
        if not _CARD_ID.fullmatch(self.card_id):
            _fail(self, f"card id must be E<n> or X<n>, got {self.card_id!r}")
        _doc_id(self, "document_id", self.document_id)
        if _unit_id(self, self.unit_id, self.unit_kind) != self.document_id:
            _fail(self, f"unit {self.unit_id} does not belong to document {self.document_id}")
        for name in ("title", "url", "text"):
            _text(self, name, getattr(self, name))
        if (self.effective_from is None) != (self.effective_from_status in NO_START_DATE):
            _fail(self, f"effective_from {self.effective_from} contradicts status "
                        f"{self.effective_from_status.value!r}")

        if self.is_context:
            if self.exclusion is None:
                _fail(self, "an X card is an excluded unit and must carry its ledger record")
            if self.exclusion.unit_id != self.unit_id:
                _fail(self, "the ledger record is for another unit")
            if self.in_force is True:
                _fail(self, "an excluded unit cannot be in force")
        else:
            if self.exclusion is not None:
                _fail(self, "an E card is eligible evidence and has no ledger record")
            if self.in_force is False:
                _fail(self, "an E card must be in force on the run's date; use an X card")

        if self.unit_id in self.also_in:
            _fail(self, "also_in lists other units with the same text, not this one")
        _unique(self, "also_in", self.also_in)
        if self.scope_mismatch and not self.entity_scope:
            _fail(self, "a scope mismatch needs the card's entity_scope")
        if self.conflict and self.edition_group is None:
            _fail(self, "a conflict is between editions, so it needs an edition_group")

    @property
    def is_context(self):
        return self.card_id.startswith("X")


# ---------------------------------------------------------------------------------------------
# Answer output and run row (S8, S9)
# ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Claim(_Record):
    """No default for `support`: a claim whose support was never stated must not pass as
    direct."""
    text: str
    support: Support
    evidence: tuple[str, ...]           # card ids; may be empty, and V1 then fails it

    def __post_init__(self):
        _check_types(self)


@dataclass(frozen=True)
class HistoricalNote(_Record):
    text: str
    evidence: tuple[str, ...] = ()
    period_from: date | None = None
    period_to: date | None = None

    def __post_init__(self):
        _check_types(self)
        if self.period_from and self.period_to and self.period_to < self.period_from:
            _fail(self, f"period runs backwards: {self.period_from} to {self.period_to}")


@dataclass(frozen=True)
class AnswerOutput(_Record):
    """The answer contract (plan §4.H). Checked for form only: a wrong, uncited or incoherent
    answer is a result to record, not an invalid record. The S8 verifier judges it."""
    outcome: Outcome
    as_of_statement: str | None = None
    claims: tuple[Claim, ...] = ()
    historical_note: tuple[HistoricalNote, ...] = ()
    conflicts_disclosed: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    refusal_code: RefusalCode | None = None

    def __post_init__(self):
        _check_types(self)


@dataclass(frozen=True)
class RankedUnit(_Record):
    unit_id: str
    score: float | None = None

    def __post_init__(self):
        _check_types(self)
        _text(self, "unit_id", self.unit_id)


@dataclass(frozen=True)
class StageRanking(_Record):
    stage: Stage
    units: tuple[RankedUnit, ...] = ()

    def __post_init__(self):
        _check_types(self)
        _unique(self, f"{self.stage.value} ranking", [u.unit_id for u in self.units])


_MAIN_ID = re.compile(r"(TRAP|CTRL|PIT|DIFF|HIST|UNA)-\d+")
_INFERRED_ID = re.compile(r"INF-\d+")
_ABLATION_ROW = re.compile(r"\d+[a-z]?")


@dataclass(frozen=True)
class RunRow(_Record):
    """Everything one run did for one question: the evaluator's input (plan §7).

    It holds no gold label, expected answer or stale-risk field: the evaluator joins those
    from the question files by `question_id`. `as_of_used` and `date_source` record the date
    the run actually used, which rows before query parsing set without a plan (plan D2).
    `ledger` is an excerpt: the exclusions the run looked at, not every excluded unit.
    """
    run_id: str
    question_id: str
    question_set: QuestionSet
    ablation_row: str
    run_kind: RunKind
    date_source: DateSource
    eligibility_config: EligibilityConfig | None = None
    plan: QueryPlan | None = None
    as_of_used: date | None = None
    rankings: tuple[StageRanking, ...] = ()
    cards: tuple[EvidenceCard, ...] = ()
    ledger: tuple[ExclusionRecord, ...] = ()
    raw_output: str | None = None
    parsed_output: AnswerOutput | None = None
    verified_output: AnswerOutput | None = None
    output_error: str | None = None
    latency_seconds: float | None = None

    def __post_init__(self):
        _check_types(self)
        _text(self, "run_id", self.run_id)
        pattern = _MAIN_ID if self.question_set is QuestionSet.MAIN else _INFERRED_ID
        if not pattern.fullmatch(self.question_id):
            _fail(self, f"{self.question_id!r} is not a {self.question_set.value} question id; "
                        "inferred and confirmed questions are never combined")
        if not _ABLATION_ROW.fullmatch(self.ablation_row):
            _fail(self, f"ablation_row must look like '2' or '1b', got {self.ablation_row!r}")
        self._check_labels()
        self._check_dates()
        self._check_filter_before_rank()
        if self.verified_output is not None and self.parsed_output is None:
            _fail(self, "a verified output needs the parsed output it was verified from")
        if self.output_error is not None and (self.parsed_output or self.raw_output is None):
            _fail(self, "output_error means the raw output could not be parsed")
        if self.latency_seconds is not None and self.latency_seconds < 0:
            _fail(self, "latency cannot be negative")

    def _check_labels(self):
        """Decision C and plan D2: a labelled configuration or an oracle date never yields
        a headline row, and each labelled configuration says what it is."""
        cfg, kind = self.eligibility_config, self.run_kind
        if cfg is EligibilityConfig.DATES_AND_GRAPH_ASSUMED and kind is not RunKind.LABELLED_ASSUMPTION:
            _fail(self, "the assumed-date configuration must be labelled labelled_assumption")
        if cfg is EligibilityConfig.SENSITIVITY_UNVERIFIED and kind is not RunKind.SENSITIVITY:
            _fail(self, "the unverified-closure configuration must be labelled sensitivity")
        if kind is RunKind.LABELLED_ASSUMPTION and cfg is not EligibilityConfig.DATES_AND_GRAPH_ASSUMED:
            _fail(self, "labelled_assumption is the assumed-date configuration's label only")
        if kind is RunKind.SENSITIVITY and cfg is not EligibilityConfig.SENSITIVITY_UNVERIFIED:
            _fail(self, "sensitivity is the unverified-closure configuration's label only")
        if kind is RunKind.HEADLINE and self.date_source is DateSource.ORACLE:
            _fail(self, "a run given the gold date is diagnostic, never headline")

    def _check_dates(self):
        if self.date_source is DateSource.DEFAULT_SNAPSHOT and self.as_of_used != SNAPSHOT_DATE:
            _fail(self, f"a default date must be the snapshot date {SNAPSHOT_DATE}")
        if self.date_source is DateSource.SNAPSHOT_BOUND and self.as_of_used != SNAPSHOT_DATE:
            _fail(self, f"a snapshot-bound run is filtered at the snapshot date {SNAPSHOT_DATE}")
        if self.date_source is DateSource.NONE and self.as_of_used is not None:
            _fail(self, "date_source 'none' cannot carry a date")
        p = self.plan
        if p is not None and (self.as_of_used != p.as_of or self.date_source is not p.date_source):
            _fail(self, "a run with a plan uses the plan's own date and date source")
        if self.eligibility_config is None:
            if self.ledger or any(c.is_context for c in self.cards):
                _fail(self, "a run with no eligibility configuration excludes nothing")
        elif self.as_of_used is None and not (p and (p.as_of_window or p.compare)):
            _fail(self, "an eligibility configuration needs a date to filter on")
        for rec in self.ledger:
            if rec.config is not self.eligibility_config:
                _fail(self, f"ledger row for {rec.unit_id} is under another configuration")
            if self.as_of_used is not None and rec.as_of != self.as_of_used:
                _fail(self, f"ledger row for {rec.unit_id} is for {rec.as_of}, "
                            f"not the run's date {self.as_of_used}")

    def _check_filter_before_rank(self):
        """Nothing excluded is ranked with eligible text (plan §3, rule 1). Checked when the
        run used a single date; a window run's split evaluation is not represented yet."""
        _unique(self, "rankings", [r.stage for r in self.rankings])
        _unique(self, "cards", [c.card_id for c in self.cards])
        if self.as_of_used is None:
            return
        excluded = {rec.unit_id for rec in self.ledger}
        for r in self.rankings:
            ids = {u.unit_id for u in r.units}
            if r.stage is Stage.COMPLEMENT:
                stray = ids - excluded
                if stray:
                    _fail(self, f"complement search ranked units with no ledger row: {sorted(stray)}")
            elif ids & excluded:
                _fail(self, f"{r.stage.value} ranked excluded units: {sorted(ids & excluded)}")
        for c in self.cards:
            if not c.is_context and c.unit_id in excluded:
                _fail(self, f"card {c.card_id} presents excluded unit {c.unit_id} as evidence")
            if c.is_context and c.exclusion.as_of != self.as_of_used:
                _fail(self, f"card {c.card_id}'s exclusion is for another date")

    def ranking(self, stage):
        for r in self.rankings:
            if r.stage is stage:
                return r
        return None
