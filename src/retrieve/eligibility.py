"""Temporal eligibility: may this exact text be presented as in force on date D?

Stage S1 of `data/notes/phase5_architecture_plan.md`. Everything here is deterministic and reads
only the parsed source files. No model, index, network or clock is involved.

Two layers:

- `Sources` reads the parsed files once and turns a chunk into `UnitFacts`: every date and status
  the rules need, each taken from the file that owns it.
- Pure functions over `UnitFacts`:
  - `window(facts, config)` is the unit's validity window, `[valid_from, valid_until)`. The index
    stores it, and at query time it is a single range test, applied before any ranking.
  - `decide(facts, as_of, config)` is the explained decision for one date. It returns the ledger
    row (`ExclusionRecord`) with the reason, the date the reason rests on and its basis, plus every
    other reason that also holds. For every date, `decide(...).eligible == window(...).covers(...)`.
  - `decide_range(facts, start, end, config)` splits a date range (a month, a year) wherever the
    unit's eligibility changes, so no range is treated as if one state held throughout.

The rules, in the order a reader should apply them:

| # | Rule | Source | Ledger reason |
|---|---|---|---|
| 1 | The document is a PDF shell | `documents.excluded` / `is_pdf_shell` | `excluded_pdf_shell` (never) |
| 2 | The page holds only an introduction and a PDF link | `content_incomplete` | `content_incomplete` (never) |
| 3 | No start date, or a commencement clause that could not be resolved | chunk `effective_from`, `effective_from_status` | `start_date_unknown` (never) |
| 3a | A provision span whose own start is unknown | `provision_spans.jsonl` | `provision_start_unknown` (never) |
| 4 | Not yet in force | chunk `effective_from` (including 12848's paragraph overrides); a span's own date | `not_yet_in_force`; `provision_not_yet` for a span |
| 4a | The chunk holds a provision with a later stated start that cannot be located (Tier B) | `provision_spans.jsonl` `parent_start_raised` | `provision_date_unlocated` |
| 5 | Mutable text: we hold the text as of `text_as_of` and nothing earlier | `mutable`, `text_as_of` | `text_newer_than_date` |
| 6 | Withdrawn, from the FIRST withdrawal event | `withdrawals.jsonl` `events` | `withdrawn`, or `partially_withdrawn_uncertain` between the two rounds for the 11 multi-instrument pages |
| 7 | Closed by a whole-document replacement, only if the configuration admits its date basis | `relationships.jsonl` | `replaced_by` |

Rule 3 notes. A null start date is never valid (7, 8, 228, 231, 1330). `unparsed_clause` (one
document, 225) is never valid either. S1 opened 225 on its issue date because its record is marked
retrospective; S2 withdrew that exception (decision 4, corrections C38). The "retrospective"
sentence closes item A(4)(i) only and is not the circular's commencement clause, so it says nothing
about when the rest of 225 began.

Rules 3a, 4 and 4a notes (S2, the provision overlay `data/parsed/provision_spans.jsonl`). A
provision span is a retrieval unit for part of a chunk (`<chunk_id>#<provision>`). It takes every
document-level fact from its parent (withdrawal, closures, mutability, PDF state) and only its start
from the overlay: `stated_for_this_provision` with the printed date, or `start_unknown`, which is
never eligible. A chunk whose provision has a later stated date that cannot be located (480, 1080 and
four others, all Tier B) keeps its own date but is not eligible before the provision's date: the
start is only ever moved later, and the ledger says why. A whole-chunk provision (229's paragraphs
2(1) and 2(6)) replaces its chunk unit. `present()` decides which text is shown on a date so that
no text appears twice and no ineligible span is shown inside an eligible parent.

Rule 6 notes. The withdrawal date is the first event's, never `cannot_apply_from`: that field
already folds in the six stated graph closures, which would bring the graph into the date-only
configuration (plan §4.B). For a withdrawal, `by_document_id` is the withdrawing circular, and only
when the event's own source URL is `NotificationUser.aspx` with that same Id: the July 2026 circular,
13663 (C40). The November 2025 circular is `BS_CircularIndexDisplay.aspx?Id=13170`, and Id spaces of
different endpoints are not shared (CLAUDE.md §5, C6), so its field stays empty. The reference is
recorded for both. The id names the announcement only: it is never a withdrawn document, a
replacement, or a corpus document.

Rule 7 notes (approved closure correction, plan §6.1). A relationship closes a document only if it
is `replaces`, `scope: whole`, `attribution: direct` and `closes_superseded: true`, and its date
basis is admitted by `CLOSURE_BASES_ALLOWED[config]`:

| configuration | closes on |
|---|---|
| `dates_only` | nothing |
| `dates_and_graph` (default) | the 9 stated dates (`closing_date`) |
| `dates_and_graph_assumed_dates` | + the 15 dates assumed from the replacement's issue date |
| `sensitivity_unverified_closures` | + the 37 relationships whose publication date is not shown (12669's issue date, the earliest it can be) |

Consolidations, amendments, reprinted (quoted) replacements, partial withdrawals and replacements of
unspecified scope never close a document. A relationship is joined to a corpus document by id only
when the document is a `NotificationUser.aspx` page, the endpoint every relationship id names.
Graph edges are never copied into chunk or unit metadata (F11): a closure lives only in the window
of the configuration that admits it.

When several reasons hold on one date, the primary one is chosen so that it is true whatever text
we hold: end reasons first (earliest first; a replacement before a withdrawal on the same day),
then start reasons (`not_yet_in_force` or `provision_not_yet`, then `provision_date_unlocated`,
then `text_newer_than_date`). All of them are kept in `Decision.also_excluded_by`. This order is
S1's, unchanged by S2 (decision 3).

What this does not do: the snapshot-gap refusal (D17, a query-stage rule; `Decision.date_context`
marks the dates), amendments (S6), and query parsing (S3).

    ./venv/Scripts/python.exe -m tests.test_eligibility
"""
import calendar
import json
import pathlib
import re
from dataclasses import dataclass
from datetime import date, timedelta

from .contracts import (CLOSURE_BASES_ALLOWED, NEVER_REASONS, SNAPSHOT_DATE, ConfiguredWindow,
                        ContractError, Corpus, DateBasis, EffectiveFromSource,
                        EffectiveFromStatus, EligibilityConfig, ExclusionReason, ExclusionRecord,
                        UnitKind, ValidityWindow, WindowEnd)

ROOT = pathlib.Path(__file__).resolve().parents[2]
PARSED = ROOT / "data" / "parsed"
GRAPH = ROOT / "data" / "graph"

CFG = EligibilityConfig
RSN = ExclusionReason
DEFAULT_CONFIG = CFG.DATES_AND_GRAPH
CONFIGS = tuple(CFG)
CURRENT_RULE_DATE = SNAPSHOT_DATE
"""A current-rule question is decided on the snapshot date, never on the machine's date."""

FIRST_ROUND = date(2025, 11, 28)
"""The Department of Regulation withdrawal round (F12). From this date until the snapshot, the
November round's documents are withdrawn and the live text we hold is not yet ours: plan D17."""

CLOSING_BASES = frozenset({DateBasis.STATED, DateBasis.ASSUMED_FROM_ISSUE_DATE,
                           DateBasis.PUBLICATION_DATE_UNAVAILABLE})

FLAGS = {
    "overlap_removed": "the unit's text is the chunk's core text; the overlap repeated from the "
                       "previous part was removed (core_text)",
    "multi_instrument_page": "the page holds instruments withdrawn on two dates; the unit is "
                             "excluded from the first",
    "retrospective": "the commencement record says the text applied retrospectively",
    "effective_before_issue": "the start date is earlier than the issue date: the rule was "
                              "applied backwards",
    "issue_date_unknown": "the start date is known but the issue date is not",
    "commencement_complex": "the commencement sentence dates some paragraphs separately and was "
                            "not parsed into overrides; see provision_spans.jsonl for what S2 applied",
    "provision_span": "the unit is one provision inside its parent chunk, with its own start "
                      "(provision_spans.jsonl)",
    "replaces_chunk_unit": "the provision is the whole chunk; this unit stands in for the chunk unit",
    "contains_dated_provision": "the chunk holds a provision span with its own start; on dates the "
                                "span is not eligible it is cut from the text shown for the chunk",
    "provision_date_unlocated": "the chunk holds a provision with a later stated start whose "
                                "boundaries cannot be fixed (Tier B); the chunk waits for that date",
}


class EligibilityError(ValueError):
    """The source data describes a state the rules cannot represent."""


def _d(s):
    return date.fromisoformat(s) if s else None


# ---------------------------------------------------------------------------------------------
# Facts
# ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Withdrawal:
    """The document's withdrawal events, reduced to what eligibility needs."""
    first_on: date
    last_on: date
    first_reference: str
    last_reference: str
    basis: DateBasis
    multi_instrument: bool
    first_source_id: int | None = None   # the withdrawing circular's NotificationUser id, if any
    last_source_id: int | None = None

    def __post_init__(self):
        if self.last_on < self.first_on:
            raise EligibilityError(f"withdrawal events run backwards: {self}")
        if self.multi_instrument != (self.first_on < self.last_on):
            raise EligibilityError(f"a multi-instrument page has two withdrawal dates: {self}")


@dataclass(frozen=True)
class Closure:
    """A whole-document replacement that may end the document's validity, if the configuration
    admits its date basis."""
    by_document_id: int
    on: date
    basis: DateBasis
    reference: str | None


@dataclass(frozen=True)
class UnitFacts:
    unit_id: str
    document_id: int
    corpus: Corpus
    effective_from: date | None
    effective_from_status: EffectiveFromStatus
    effective_from_source: EffectiveFromSource
    mutable: bool
    text_as_of: date | None
    issue_date: date | None = None
    excluded_pdf_shell: bool = False
    content_incomplete: bool = False
    retrospective: bool = False
    commencement_complex: bool = False
    commencement_sentence: str | None = None
    withdrawal: Withdrawal | None = None
    closures: tuple[Closure, ...] = ()
    overlap_removed: bool = False
    unit_kind: UnitKind = UnitKind.CHUNK
    provision: str | None = None
    provision_sentence: str | None = None             # the overlay's evidence for a span's start
    replaces_chunk_unit: bool = False
    contains_dated_provision: bool = False
    unlocated_provision_start: date | None = None     # rule 4a
    unlocated_provision_sentence: str | None = None

    def __post_init__(self):
        if (self.unit_kind is UnitKind.PROVISION_SPAN) != (self.provision is not None):
            raise EligibilityError(f"{self.unit_id}: a provision span, and only one, names its provision")
        if self.unit_kind is UnitKind.PROVISION_SPAN and self.unlocated_provision_start is not None:
            raise EligibilityError(f"{self.unit_id}: a located span has no unlocated start")
        if (self.unlocated_provision_start is not None and self.effective_from is not None
                and self.unlocated_provision_start <= self.effective_from):
            raise EligibilityError(f"{self.unit_id}: an unlocated provision start must be later "
                                   f"than the chunk's own")
        if self.mutable and self.text_as_of is None:
            raise EligibilityError(f"{self.unit_id}: mutable text with no text_as_of")
        if self.corpus is Corpus.WITHDRAWN and self.withdrawal is None:
            raise EligibilityError(f"{self.unit_id}: a withdrawn-corpus unit has no withdrawal")

    @property
    def flags(self):
        f = []
        if self.overlap_removed:
            f.append("overlap_removed")
        if self.withdrawal and self.withdrawal.multi_instrument:
            f.append("multi_instrument_page")
        if self.retrospective:
            f.append("retrospective")
        if self.effective_from and self.issue_date and self.effective_from < self.issue_date:
            f.append("effective_before_issue")
        if self.effective_from and self.issue_date is None:
            f.append("issue_date_unknown")
        if self.commencement_complex:
            f.append("commencement_complex")
        if self.unit_kind is UnitKind.PROVISION_SPAN:
            f.append("provision_span")
        if self.replaces_chunk_unit:
            f.append("replaces_chunk_unit")
        if self.contains_dated_provision:
            f.append("contains_dated_provision")
        if self.unlocated_provision_start is not None:
            f.append("provision_date_unlocated")
        return tuple(f)


def closure_from_relationship(rel):
    """(Closure, None) when the relationship may close its superseded document under some
    configuration, else (None, why not). The checks are explicit so that `replaces` alone, or
    `closes_superseded` alone, is never enough."""
    if not rel.get("closes_superseded"):
        return None, "does_not_close"
    if rel.get("relation_type") != "replaces":
        return None, f"relation_type_{rel.get('relation_type')}"
    if rel.get("scope") != "whole":
        return None, f"scope_{rel.get('scope')}"
    if rel.get("attribution") != "direct":
        return None, f"attribution_{rel.get('attribution')}"
    if not isinstance(rel.get("superseding_id"), int):
        return None, "no_superseding_document"
    basis = DateBasis(rel["date_basis"])
    if basis not in CLOSING_BASES:
        return None, f"basis_{basis.value}"
    if basis is DateBasis.STATED:
        on = _d(rel.get("closing_date"))
        if on is None:
            return None, "stated_without_closing_date"
    else:
        # Assumed: the replacement's issue date. Unavailable: the issue date of a text that takes
        # effect on publication, the earliest the publication can be.
        on = _d(rel.get("effective_from"))
        if on is None or rel.get("effective_from") != rel.get("superseding_issue_date"):
            return None, "unassumable_date"
    return Closure(by_document_id=rel["superseding_id"], on=on, basis=basis,
                   reference=rel.get("superseding_ref")), None


def _endpoint(url):
    m = re.search(r"([A-Za-z_]+\.aspx)\?", str(url or ""))
    return m[1].lower() if m else None


def withdrawal_source_id(event):
    """The withdrawing circular's NotificationUser document id, or None.

    Only an event whose source URL is `NotificationUser.aspx?Id=<circular_id>` gives one: the id
    must be the one the URL names, never rebuilt from `circular_id` alone (CLAUDE.md §5, C6)."""
    url = str(event.get("source_url") or "")
    m = re.search(r"[?&]Id=(\d+)", url, re.I)
    if _endpoint(url) == "notificationuser.aspx" and m and int(m[1]) == event.get("circular_id"):
        return event["circular_id"]
    return None


class Sources:
    """The parsed files eligibility reads. Nothing is written."""

    def __init__(self, root=ROOT):
        root = pathlib.Path(root)

        def rows(path):
            p = root / path
            return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]

        self.documents = {d["id"]: d for d in rows("data/parsed/documents.jsonl")}
        self.live_documents = {d["id"]: d for d in rows("data/parsed/live_documents.jsonl")}
        overlap = set(self.documents) & set(self.live_documents)
        if overlap:
            raise EligibilityError(f"documents in both corpora: {sorted(overlap)}")
        self.commencement = {c["doc_id"]: c for f in ("commencement", "live_commencement")
                             for c in rows(f"data/parsed/{f}.jsonl")}
        self.withdrawals = {w["document_id"]: w for w in rows("data/parsed/withdrawals.jsonl")}
        self.relationships = rows("data/graph/relationships.jsonl")

        self.closures = {}
        self.refused_closures = []        # (relationship index, why) for closes_superseded rows
        for i, rel in enumerate(self.relationships):
            c, why = closure_from_relationship(rel)
            if c is None:
                if rel.get("closes_superseded"):
                    self.refused_closures.append((i, why))
                continue
            doc = self.documents.get(rel.get("superseded_id"))
            if doc is None:
                continue                  # the replaced instrument is not in the corpus
            if _endpoint(doc["url"]) != "notificationuser.aspx":
                self.refused_closures.append((i, "id_space_mismatch"))
                continue
            self.closures.setdefault(doc["id"], []).append(c)
        self.closures = {k: tuple(sorted(v, key=lambda c: (c.on, c.by_document_id)))
                         for k, v in self.closures.items()}

        # The S2 provision overlay. Rows that change nothing (`not_applied`) are kept for the
        # record only.
        self.provision_rows = rows("data/parsed/provision_spans.jsonl")
        self.spans = {}                   # chunk_id -> [span rows that become units]
        self.unlocated = {}               # chunk_id -> the latest unlocated provision row
        for r in self.provision_rows:
            if r["applied"] in ("provision_unit", "replaces_chunk_unit"):
                self.spans.setdefault(r["chunk_id"], []).append(r)
            elif r["applied"] == "parent_start_raised":
                old = self.unlocated.get(r["chunk_id"])
                if old is None or r["effective_from"] > old["effective_from"]:
                    self.unlocated[r["chunk_id"]] = r
            elif r["applied"] != "not_applied":
                raise EligibilityError(f"{r['row_id']}: unknown overlay action {r['applied']!r}")
        for cid, rs in self.spans.items():
            whole = [r for r in rs if r["applied"] == "replaces_chunk_unit"]
            if whole and len(rs) > 1:
                raise EligibilityError(f"{cid}: a whole-chunk provision cannot share its chunk")
            if cid in self.unlocated:
                raise EligibilityError(f"{cid}: located and unlocated provisions in one chunk")
            ordered = sorted(rs, key=lambda r: r["start_char"])
            for a, b in zip(ordered, ordered[1:]):
                if b["start_char"] < a["end_char"]:
                    raise EligibilityError(f"{cid}: provision spans overlap")

    def document(self, doc_id):
        return self.documents.get(doc_id) or self.live_documents[doc_id]

    def withdrawal(self, doc_id):
        w = self.withdrawals.get(doc_id)
        if w is None:
            return None
        events = sorted(w["events"], key=lambda e: e["withdrawn_on"])
        if not events:
            raise EligibilityError(f"document {doc_id} has a withdrawal record with no event")
        bases = {e["date_basis"] for e in events}
        if len(bases) != 1:
            raise EligibilityError(f"document {doc_id}: withdrawal events on mixed bases {bases}")
        first, last = events[0], events[-1]
        return Withdrawal(first_on=_d(first["withdrawn_on"]), last_on=_d(last["withdrawn_on"]),
                          first_reference=first["circular_ref"], last_reference=last["circular_ref"],
                          basis=DateBasis(bases.pop()),
                          multi_instrument=first["withdrawn_on"] != last["withdrawn_on"],
                          first_source_id=withdrawal_source_id(first),
                          last_source_id=withdrawal_source_id(last))

    def replaced_by_provision(self, chunk_id):
        """True when a whole-chunk provision unit stands in for this chunk's unit."""
        return any(r["applied"] == "replaces_chunk_unit" for r in self.spans.get(chunk_id, ()))

    def span_facts(self, chunk, corpus, span):
        """Facts of a provision span: the parent's, with the start taken from the overlay row."""
        parent = self.facts(chunk, corpus)
        if span["chunk_id"] != chunk["chunk_id"]:
            raise EligibilityError(f"{span['row_id']} is not a span of {chunk['chunk_id']}")
        status = EffectiveFromStatus(span["effective_from_status"])
        return UnitFacts(
            unit_id=span["row_id"], document_id=parent.document_id, corpus=corpus,
            effective_from=_d(span["effective_from"]), effective_from_status=status,
            effective_from_source=EffectiveFromSource.PROVISION_OVERLAY,
            mutable=parent.mutable, text_as_of=parent.text_as_of, issue_date=parent.issue_date,
            excluded_pdf_shell=parent.excluded_pdf_shell, content_incomplete=parent.content_incomplete,
            retrospective=parent.retrospective, commencement_complex=parent.commencement_complex,
            commencement_sentence=parent.commencement_sentence, withdrawal=parent.withdrawal,
            closures=parent.closures, overlap_removed=False,
            unit_kind=UnitKind.PROVISION_SPAN, provision=span["provision"],
            provision_sentence=span["evidence"]["sentence"],
            replaces_chunk_unit=span["applied"] == "replaces_chunk_unit")

    def facts(self, chunk, corpus, unit_id=None):
        doc_id = chunk["document_id"]
        if corpus is Corpus.WITHDRAWN and doc_id not in self.documents:
            raise EligibilityError(f"{chunk['chunk_id']}: document {doc_id} is not in documents.jsonl")
        if corpus is Corpus.LIVE and doc_id not in self.live_documents:
            raise EligibilityError(f"{chunk['chunk_id']}: document {doc_id} is not a live document")
        doc = self.document(doc_id)
        com = self.commencement.get(doc_id, {})
        withdrawal = self.withdrawal(doc_id)
        if corpus is Corpus.LIVE and withdrawal is not None:
            raise EligibilityError(f"live document {doc_id} has a withdrawal record")
        return UnitFacts(
            unit_id=unit_id or chunk["chunk_id"], document_id=doc_id, corpus=corpus,
            effective_from=_d(chunk["effective_from"]),
            effective_from_status=EffectiveFromStatus(chunk["effective_from_status"]),
            effective_from_source=EffectiveFromSource(chunk["effective_from_source"]),
            mutable=bool(chunk["mutable"]), text_as_of=_d(chunk["text_as_of"]),
            issue_date=_d(doc.get("issue_date")),
            excluded_pdf_shell=bool(doc.get("excluded") or doc.get("is_pdf_shell")),
            content_incomplete=bool(doc.get("content_incomplete") or chunk.get("content_incomplete")),
            retrospective=bool(com.get("retrospective")),
            commencement_complex=bool(com.get("commencement_complex")),
            commencement_sentence=com.get("sentence") or None,
            withdrawal=withdrawal,
            closures=self.closures.get(doc_id, ()) if corpus is Corpus.WITHDRAWN else (),
            overlap_removed=bool(chunk.get("overlap_chars")),
            contains_dated_provision=any(r["applied"] == "provision_unit"
                                         for r in self.spans.get(chunk["chunk_id"], ())),
            unlocated_provision_start=_d((self.unlocated.get(chunk["chunk_id"]) or {}).get("effective_from")),
            unlocated_provision_sentence=(self.unlocated.get(chunk["chunk_id"]) or {}).get("evidence", {})
            .get("sentence"))


# ---------------------------------------------------------------------------------------------
# Windows
# ---------------------------------------------------------------------------------------------

def _never(f):
    """Rules 1 to 3: a reason the unit can never be presented as in force, or None."""
    if f.excluded_pdf_shell:
        return RSN.EXCLUDED_PDF_SHELL
    if f.content_incomplete:
        return RSN.CONTENT_INCOMPLETE
    if f.effective_from is None:
        return (RSN.PROVISION_START_UNKNOWN if f.unit_kind is UnitKind.PROVISION_SPAN
                else RSN.START_DATE_UNKNOWN)
    if f.effective_from_status is EffectiveFromStatus.UNPARSED_CLAUSE:
        return RSN.START_DATE_UNKNOWN
    return None


def _not_yet(f):
    return RSN.PROVISION_NOT_YET if f.unit_kind is UnitKind.PROVISION_SPAN else RSN.NOT_YET_IN_FORCE


def _start(f):
    """Rules 4, 4a and 5: (first date the text may be used, reason for dates before it). On a
    tie the earlier rule in the order names the start."""
    start, reason = f.effective_from, _not_yet(f)
    if f.unlocated_provision_start is not None and f.unlocated_provision_start > start:
        start, reason = f.unlocated_provision_start, RSN.PROVISION_DATE_UNLOCATED
    if f.mutable and f.text_as_of > start:
        start, reason = f.text_as_of, RSN.TEXT_NEWER_THAN_DATE
    return start, reason


def allowed_closures(f, config):
    return tuple(c for c in f.closures if c.basis in CLOSURE_BASES_ALLOWED[config])


def _ends(f, config):
    """Rules 6 and 7: every WindowEnd that applies under the configuration."""
    ends = []
    w = f.withdrawal
    if w is not None:
        if w.multi_instrument:
            ends.append(WindowEnd(on=w.first_on, reason=RSN.PARTIALLY_WITHDRAWN_UNCERTAIN,
                                  basis=w.basis, by_document_id=w.first_source_id,
                                  reference=w.first_reference, uncertain_until=w.last_on))
        else:
            ends.append(WindowEnd(on=w.first_on, reason=RSN.WITHDRAWN, basis=w.basis,
                                  by_document_id=w.first_source_id, reference=w.first_reference))
    for c in allowed_closures(f, config):
        ends.append(WindowEnd(on=c.on, reason=RSN.REPLACED_BY, basis=c.basis,
                              by_document_id=c.by_document_id, reference=c.reference))
    # Earliest first; on the same day the replacement is the more specific fact.
    return sorted(ends, key=lambda e: (e.on, e.reason is not RSN.REPLACED_BY))


def window(f, config):
    never = _never(f)
    if never is not None:
        return ValidityWindow(never_reason=never)
    start, start_reason = _start(f)
    ends = _ends(f, config)
    end = ends[0] if ends else None
    if end is not None and end.on <= start:
        if start_reason in NEVER_REASONS:
            # Mutable text captured after the document had already ended.
            return ValidityWindow(never_reason=start_reason)
        raise EligibilityError(f"{f.unit_id}: under {config.value} it ends on {end.on} "
                               f"({end.reason.value}) before it starts on {start}")
    return ValidityWindow(valid_from=start, start_reason=start_reason, end=end)


def windows(f):
    return tuple(ConfiguredWindow(config=c, window=window(f, c)) for c in CONFIGS)


# ---------------------------------------------------------------------------------------------
# Decisions
# ---------------------------------------------------------------------------------------------

def date_context(d):
    """Where a date sits against the corpus's own limits. Informational: S1 excludes nothing
    for it. The snapshot-gap refusal (plan D17) belongs to the query and answer stages."""
    if d > SNAPSHOT_DATE:
        return "after_snapshot"
    if d == SNAPSHOT_DATE:
        return "snapshot"
    if d >= FIRST_ROUND:
        return "snapshot_gap"
    return None


@dataclass(frozen=True)
class Decision:
    """The explained answer for one unit, one date and one configuration."""
    unit_id: str
    document_id: int
    as_of: date
    config: EligibilityConfig
    eligible: bool
    window: ValidityWindow
    exclusion: ExclusionRecord | None = None          # the primary ledger row
    also_excluded_by: tuple[ExclusionRecord, ...] = ()
    start_basis: EffectiveFromStatus | None = None    # how the start date is known
    closures_withheld: tuple[Closure, ...] = ()       # would close here under a broader config
    flags: tuple[str, ...] = ()
    date_context: str | None = None

    @property
    def reason(self):
        return self.exclusion.reason if self.exclusion else None

    def to_dict(self):
        return {
            "unit_id": self.unit_id, "document_id": self.document_id,
            "as_of": self.as_of.isoformat(), "config": self.config.value,
            "eligible": self.eligible,
            "reason": self.reason.value if self.reason else None,
            "exclusion": self.exclusion.to_dict() if self.exclusion else None,
            "also_excluded_by": [r.to_dict() for r in self.also_excluded_by],
            "window": self.window.to_dict(),
            "start_basis": self.start_basis.value if self.start_basis else None,
            "closures_withheld": [{"by_document_id": c.by_document_id, "on": c.on.isoformat(),
                                   "basis": c.basis.value, "reference": c.reference}
                                  for c in self.closures_withheld],
            "flags": list(self.flags), "date_context": self.date_context,
        }


def _reasons(f, d, config):
    """Every ledger row that holds on date d, primary first."""
    def rec(reason, reason_date=None, basis=None, by=None, reference=None, sentence=None):
        return ExclusionRecord(unit_id=f.unit_id, document_id=f.document_id, reason=reason,
                               config=config, as_of=d, reason_date=reason_date, basis=basis,
                               by_document_id=by, reference=reference, sentence=sentence)

    never = _never(f)
    if never is not None:
        sentence = (f.commencement_sentence if never is RSN.START_DATE_UNKNOWN else
                    f.provision_sentence if never is RSN.PROVISION_START_UNKNOWN else None)
        return [rec(never, sentence=sentence)]

    ends = []
    w = f.withdrawal
    if w is not None and d >= w.first_on:
        if w.multi_instrument and d < w.last_on:
            ends.append(rec(RSN.PARTIALLY_WITHDRAWN_UNCERTAIN, w.first_on, w.basis,
                            by=w.first_source_id, reference=w.first_reference))
        else:
            on, ref, by = ((w.last_on, w.last_reference, w.last_source_id) if w.multi_instrument
                           else (w.first_on, w.first_reference, w.first_source_id))
            ends.append(rec(RSN.WITHDRAWN, on, w.basis, by=by, reference=ref))
    for c in allowed_closures(f, config):
        if c.on <= d:
            ends.append(rec(RSN.REPLACED_BY, c.on, c.basis, by=c.by_document_id,
                            reference=c.reference))
    ends.sort(key=lambda r: (r.reason_date, r.reason is not RSN.REPLACED_BY))

    starts = []
    if d < f.effective_from:
        starts.append(rec(_not_yet(f), f.effective_from, sentence=f.provision_sentence
                          if f.unit_kind is UnitKind.PROVISION_SPAN else f.commencement_sentence))
    if f.unlocated_provision_start is not None and d < f.unlocated_provision_start:
        starts.append(rec(RSN.PROVISION_DATE_UNLOCATED, f.unlocated_provision_start,
                          sentence=f.unlocated_provision_sentence))
    if f.mutable and d < f.text_as_of:
        starts.append(rec(RSN.TEXT_NEWER_THAN_DATE, f.text_as_of))
    return ends + starts


def decide(f, d, config=DEFAULT_CONFIG):
    if type(d) is not date:
        raise ContractError(f"decide() needs a datetime.date, got {d!r}")
    w = window(f, config)
    reasons = _reasons(f, d, config)
    eligible = not reasons
    if eligible != w.covers(d):
        raise EligibilityError(f"{f.unit_id} on {d} under {config.value}: the decision "
                               f"({eligible}) and the window ({w.covers(d)}) disagree")
    withheld = tuple(c for c in f.closures
                     if c.on <= d and c.basis not in CLOSURE_BASES_ALLOWED[config])
    return Decision(unit_id=f.unit_id, document_id=f.document_id, as_of=d, config=config,
                    eligible=eligible, window=w,
                    exclusion=reasons[0] if reasons else None,
                    also_excluded_by=tuple(reasons[1:]),
                    start_basis=f.effective_from_status, closures_withheld=withheld,
                    flags=f.flags, date_context=date_context(d))


def decide_current(f, config=DEFAULT_CONFIG):
    """A current-rule question: decided on the snapshot date."""
    return decide(f, CURRENT_RULE_DATE, config)


# ---------------------------------------------------------------------------------------------
# Presentation: a chunk and its provision spans, shown without duplication (S2)
# ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Cut:
    """A provision span removed from a shown text, and why. Metadata only (decision D-S3c): no
    note, marker or date is put into the text in its place."""
    unit_id: str
    provision: str
    span: tuple[int, int]               # [start, end) in the parent chunk's `text`
    reason: ExclusionReason
    reason_date: date | None = None     # the date the reason rests on, e.g. the span's own start


@dataclass(frozen=True)
class Shown:
    """One text that may be presented as in force on `as_of`.

    `text` is the unit's own text with every ineligible span cut out: exactly the concatenation of
    `segments`, offsets into the parent chunk's `text` field. `masked` names the provision units cut
    from it and `cuts` says why. Nothing generated is ever inserted into `text`.
    """
    unit_id: str
    chunk_id: str
    as_of: date
    text: str
    masked: tuple[str, ...] = ()
    segments: tuple[tuple[int, int], ...] = ()
    cuts: tuple[Cut, ...] = ()


def present(parent, spans, d, config=DEFAULT_CONFIG, overlap=0):
    """The texts of one chunk that may be shown on date d: the documented S2 rule, with S4's
    decision D-S3c (cut, never annotate).

    `parent` is `(RetrievalUnit, UnitFacts)` for the chunk unit, or None when a whole-chunk
    provision replaces it. `spans` are `(RetrievalUnit, UnitFacts)` for the chunk's provision
    units. `overlap` is the chunk's `overlap_chars`: spans are offsets into the chunk's text, the
    parent unit's text is the chunk's core text.

    Each character is shown through at most one unit:

    - parent eligible: the parent is shown, and every span that is not eligible on d is cut out of
      it. An eligible span is not shown again on its own, because its text is already there.
    - parent not eligible (or replaced): each eligible span is shown on its own; nothing else.

    So an item can never borrow its parent's date (cut when it is not in force), and the rest of a
    chunk can never borrow an item's date (12179: on 2022-05-01 only item (d) is shown).

    The cut text is what dense search, BM25, the reranker and the evidence card all see
    (`src/index/build_search_entries.py`). A note in its place would put words such as
    "provision" into BM25, and a note carrying the date would make the text change every day.
    """
    out = []
    span_dec = [(u, decide(f, d, config)) for u, f in spans]
    if parent is not None:
        pu, pf = parent
        pd = decide(pf, d, config)
        if pd.eligible:
            lo, hi = overlap, overlap + len(pu.text)
            cuts = []
            for u, dec in sorted(span_dec, key=lambda x: x[0].span[0]):
                if dec.eligible:
                    continue
                a, b = u.span
                if a < lo or b > hi or pu.text[a - overlap:b - overlap] != u.text:
                    raise EligibilityError(f"{u.unit_id}: span is not at {u.span} in {pu.unit_id}")
                if cuts and a < cuts[-1].span[1]:
                    raise EligibilityError(f"{u.unit_id}: overlaps another span of {pu.unit_id}")
                cuts.append(Cut(u.unit_id, u.provision, (a, b), dec.reason,
                                dec.exclusion.reason_date))
            segments, pos = [], lo
            for c in cuts:
                if c.span[0] > pos:
                    segments.append((pos, c.span[0]))
                pos = c.span[1]
            if hi > pos:
                segments.append((pos, hi))
            text = "".join(pu.text[a - overlap:b - overlap] for a, b in segments)
            return (Shown(pu.unit_id, pu.chunk_id, d, text,
                          tuple(sorted(c.unit_id for c in cuts)), tuple(segments), tuple(cuts)),)
    for u, dec in sorted(span_dec, key=lambda x: x[0].span[0]):
        if dec.eligible:
            out.append(Shown(u.unit_id, u.chunk_id, d, u.text, (), (tuple(u.span),)))
    return tuple(out)


# ---------------------------------------------------------------------------------------------
# Date ranges (a month or a year, never collapsed to one day)
# ---------------------------------------------------------------------------------------------

def calendar_month(year, month):
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def calendar_year(year):
    return date(year, 1, 1), date(year, 12, 31)


@dataclass(frozen=True)
class Segment:
    first: date                 # inclusive
    last: date                  # inclusive
    eligible: bool
    reason: ExclusionReason | None


@dataclass(frozen=True)
class RangeDecision:
    """A unit's eligibility over [start, end], both inclusive.

    `coverage` is `throughout`, `never` or `partly`. `partly` means the unit's state changes
    inside the range: a later stage must answer per segment, not as if one state held. A unit
    eligible throughout does not mean the rule was unchanged: another unit may start or end
    inside the range. Splitting an answer is the answer stage's job, not this one's.
    """
    unit_id: str
    start: date
    end: date
    config: EligibilityConfig
    segments: tuple[Segment, ...]

    @property
    def coverage(self):
        states = {s.eligible for s in self.segments}
        return "partly" if len(states) == 2 else ("throughout" if states == {True} else "never")


def change_dates(f):
    """Every date on which some rule can switch for this unit."""
    out = {f.effective_from, f.text_as_of, f.unlocated_provision_start}
    if f.withdrawal:
        out |= {f.withdrawal.first_on, f.withdrawal.last_on}
    out |= {c.on for c in f.closures}
    return sorted(x for x in out if x is not None)


def decide_range(f, start, end, config=DEFAULT_CONFIG):
    if type(start) is not date or type(end) is not date:
        raise ContractError("decide_range() needs datetime.date bounds")
    if end < start:
        raise ContractError(f"range runs backwards: {start} to {end}")
    cuts = [start] + [x for x in change_dates(f) if start < x <= end]
    segments = []
    for i, first in enumerate(cuts):
        last = cuts[i + 1] - timedelta(days=1) if i + 1 < len(cuts) else end
        dec = decide(f, first, config)
        if segments and (segments[-1].eligible, segments[-1].reason) == (dec.eligible, dec.reason):
            segments[-1] = Segment(segments[-1].first, last, dec.eligible, dec.reason)
        else:
            segments.append(Segment(first, last, dec.eligible, dec.reason))
    return RangeDecision(unit_id=f.unit_id, start=start, end=end, config=config,
                         segments=tuple(segments))
