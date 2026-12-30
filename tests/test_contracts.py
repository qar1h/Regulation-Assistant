"""The Phase 5 shared contracts (src/retrieve/contracts.py): what they accept and what they refuse.

Every refused case names the rule that must refuse it, so a record cannot pass this suite by
failing for some unrelated reason. Corpus files are read, never written, to show the vocabularies
and invariants fit the real data. No unit file is built and no window is computed.

    ./venv/Scripts/python.exe -m tests.test_contracts
"""
import ast
import collections
import dataclasses
import json
import pathlib
import sys
from datetime import date, datetime

sys.path.insert(0, ".")
from src.retrieve import contracts as C                                   # noqa: E402
from src.retrieve.contracts import (                                      # noqa: E402
    CLOSURE_BASES_ALLOWED, SNAPSHOT_DATE, Amendment, AnswerOutput, BoundaryConfidence,
    ChunkGranularity, Claim, CompareAnchor, Comparison, ConfiguredWindow, ContractError, Corpus,
    DateBasis, DateGranularity, DateSource, EffectiveFromSource, EffectiveFromStatus,
    EligibilityConfig, EvidenceCard, ExclusionReason, ExclusionRecord, HistoricalNote, Intent,
    NamedParagraph, Outcome, QueryPlan, QuestionSet, RankedUnit, RefusalCode, RetrievalUnit,
    RunKind, RunRow, Stage, StageRanking, Support, UnitKind, ValidityWindow, WindowEnd)

CONTRACTS = pathlib.Path("src/retrieve/contracts.py")
CFG = EligibilityConfig
RSN = ExclusionReason
D = date


def load(path):
    return [json.loads(l) for l in pathlib.Path(path).open(encoding="utf-8")]


# ---- valid examples, reused by the refusal cases --------------------------------------------

def current_plan(**kw):
    return QueryPlan(**{"intent": Intent.CURRENT, "date_source": DateSource.DEFAULT_SNAPSHOT,
                        "as_of": SNAPSHOT_DATE, "date_granularity": DateGranularity.DAY, **kw})


def pit_plan(**kw):
    return QueryPlan(**{"intent": Intent.POINT_IN_TIME, "date_source": DateSource.EXPLICIT_TEXT,
                        "as_of": D(2025, 7, 1), "date_granularity": DateGranularity.DAY, **kw})


def open_window(start=D(2022, 9, 2), reason=RSN.NOT_YET_IN_FORCE, end=None):
    return ValidityWindow(valid_from=start, start_reason=reason, end=end)


def replaced(on=D(2025, 5, 8), basis=DateBasis.STATED, by=12848):
    return WindowEnd(on=on, reason=RSN.REPLACED_BY, basis=basis, by_document_id=by)


WITHDRAWAL_REF = "DOR.RRC.REC.302/33-01-010/2025-26"


def withdrawn_end(on=D(2025, 11, 28)):
    # No by_document_id: the withdrawing circular RBI/2025-26/100 is BS_CircularIndexDisplay.aspx
    # ?Id=13170, and that Id space is not NotificationUser's (CLAUDE.md §5, C6). Its reference is
    # unambiguous, so it is what the record carries (corrected in S2, decision 5).
    return WindowEnd(on=on, reason=RSN.WITHDRAWN, basis=DateBasis.STATED,
                     reference=WITHDRAWAL_REF)


def unit(**kw):
    """12382 paragraph-level clause, as its chunk record carries it."""
    base = dict(unit_id="12382::clau-8", unit_kind=UnitKind.CHUNK, chunk_id="12382::clau-8",
                document_id=12382, corpus=Corpus.WITHDRAWN, text="Cooling off period ...",
                effective_from=D(2022, 9, 2), effective_from_status=EffectiveFromStatus.STATED,
                effective_from_source=EffectiveFromSource.COMMENCEMENT_DEFAULT, mutable=False,
                text_as_of=D(2022, 9, 2), boundary_confidence=BoundaryConfidence.STRUCTURAL,
                chunk_granularity=ChunkGranularity.CLAUSE, clause_ref="8. Cooling off period")
    base.update(kw)
    return RetrievalUnit(**base)


def span_unit(**kw):
    base = dict(unit_id="12179::clau-9#3.1(d)", unit_kind=UnitKind.PROVISION_SPAN,
                chunk_id="12179::clau-9", document_id=12179, corpus=Corpus.WITHDRAWN,
                text="d) Ceiling on IPO Funding ...", effective_from=D(2022, 4, 1),
                effective_from_status=EffectiveFromStatus.STATED_FOR_THIS_PROVISION,
                effective_from_source=EffectiveFromSource.PROVISION_OVERLAY, mutable=False,
                text_as_of=D(2021, 10, 22), boundary_confidence=BoundaryConfidence.STRUCTURAL,
                chunk_granularity=ChunkGranularity.CLAUSE, clause_ref="3.1", provision="3.1(d)",
                span=(812, 1090))
    base.update(kw)
    return RetrievalUnit(**base)


def ledger(**kw):
    base = dict(unit_id="12382::clau-8", document_id=12382, reason=RSN.WITHDRAWN,
                config=CFG.DATES_ONLY, as_of=SNAPSHOT_DATE, reason_date=D(2025, 11, 28),
                basis=DateBasis.STATED, reference=WITHDRAWAL_REF)
    base.update(kw)
    return ExclusionRecord(**base)


def card(**kw):
    base = dict(card_id="E1", unit_id="12957::clau-60", unit_kind=UnitKind.CHUNK,
                document_id=12957, title="RBI (NBFC - Credit Facilities) Directions, 2025",
                url="https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12957&Mode=0",
                text="The maximum LTV ratio ...", effective_from=D(2025, 11, 28),
                effective_from_status=EffectiveFromStatus.PUBLICATION_DATE_UNKNOWN,
                effective_from_source=EffectiveFromSource.COMMENCEMENT_DEFAULT, in_force=True)
    base.update(kw)
    return EvidenceCard(**base)


def context_card(**kw):
    base = dict(card_id="X1", unit_id="12382::clau-8", document_id=12382, title="Guidelines on "
                "Digital Lending", url="https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12382"
                "&Mode=0", text="Cooling off period ...", effective_from=D(2022, 9, 2),
                effective_from_status=EffectiveFromStatus.STATED, in_force=False, exclusion=ledger())
    base.update(kw)
    return card(**base)


def run_row(**kw):
    base = dict(run_id="r2-dates_only", question_id="TRAP-01", question_set=QuestionSet.MAIN,
                ablation_row="2", run_kind=RunKind.HEADLINE, date_source=DateSource.DEFAULT_SNAPSHOT,
                eligibility_config=CFG.DATES_ONLY, as_of_used=SNAPSHOT_DATE,
                rankings=(StageRanking(stage=Stage.DENSE, units=(
                    RankedUnit(unit_id="12957::clau-60", score=0.71),)),
                    StageRanking(stage=Stage.COMPLEMENT, units=(
                        RankedUnit(unit_id="12382::clau-8", score=0.66),))),
                cards=(card(), context_card()), ledger=(ledger(),))
    base.update(kw)
    return RunRow(**base)


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}"
              + ("" if ok else f": got {str(got)[:300]}, want {str(want)[:200]}"))
        if not ok:
            failures.append(label)

    def refused(label, make, because):
        """`make` must raise ContractError, and the message must contain `because`."""
        try:
            make()
        except ContractError as e:
            ok = because in str(e)
            print(f"  {'ok  ' if ok else 'FAIL'} refuses {label}"
                  + ("" if ok else f": refused for another reason: {e}"))
        else:
            ok = False
            print(f"  FAIL refuses {label}: it was accepted")
        if not ok:
            failures.append(label)

    def accepted(label, make):
        try:
            make()
            print(f"  ok   accepts {label}")
        except ContractError as e:
            print(f"  FAIL accepts {label}: {e}")
            failures.append(label)

    # ------------------------------------------------------------------------------------------
    print("=== decision A: the snapshot date, never the clock ===")
    check("SNAPSHOT_DATE is 2026-09-12", SNAPSHOT_DATE, D(2026, 9, 12))
    tree = ast.parse(CONTRACTS.read_text(encoding="utf-8"))
    clock = sorted({n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                    and n.attr in ("today", "now", "utcnow", "time", "localtime")})
    check("contracts never read the machine's clock", clock, [])
    refused("a default plan dated today", lambda: current_plan(as_of=D(2026, 12, 22)), "snapshot date")
    refused("a default run row dated today", lambda: run_row(as_of_used=D(2026, 12, 22)),
            "snapshot date")

    print("\n=== contracts depend on no model, store or project module ===")
    imported = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imported |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            imported.add("." * n.level + (n.module or "").split(".")[0])
    check("only the standard library is imported", imported - set(sys.stdlib_module_names), set())

    # ------------------------------------------------------------------------------------------
    print("\n=== the withdrawal fixtures match the endpoint and id the data records (S2 decision 5) ===")
    nov = {(e["circular_id"], e["circular_ref"], e["source_url"]) for w in load("data/parsed/withdrawals.jsonl")
           for e in w["events"] if e["withdrawn_on"] == "2025-11-28"}
    check("the November 2025 round is one circular, on the BS_CircularIndexDisplay endpoint",
          nov, {(13170, WITHDRAWAL_REF, "https://www.rbi.org.in/Scripts/BS_CircularIndexDisplay.aspx?Id=13170")})
    check("so the fixtures name it by reference and give no NotificationUser document id (C6)",
          (withdrawn_end().by_document_id, withdrawn_end().reference, ledger().by_document_id, ledger().reference),
          (None, WITHDRAWAL_REF, None, WITHDRAWAL_REF))

    # ------------------------------------------------------------------------------------------
    print("\n=== vocabularies are the spellings already in the data ===")
    chunks = load("data/parsed/chunks.jsonl")
    live = load("data/parsed/live_chunks.jsonl")
    rels = load("data/graph/relationships.jsonl")
    wdr = load("data/parsed/withdrawals.jsonl")
    qs = load("data/eval/questions.jsonl")
    qi = load("data/eval/questions_inferred.jsonl")

    def values(enum):
        return {e.value for e in enum}

    for name, enum in (("effective_from_status", EffectiveFromStatus),
                       ("effective_from_source", EffectiveFromSource),
                       ("boundary_confidence", BoundaryConfidence),
                       ("chunk_granularity", ChunkGranularity)):
        check(f"every chunk's {name} is in the contract",
              {c[name] for c in chunks + live} - values(enum), set())
    check("every relationship date_basis is a DateBasis",
          {r["date_basis"] for r in rels} - values(DateBasis), set())
    check("every withdrawal event's date_basis is a DateBasis",
          {e["date_basis"] for w in wdr for e in w["events"]} - values(DateBasis), set())
    check("every dataset refusal code is a RefusalCode",
          {q["refusal_code"] for q in qs if q.get("refusal_code")} - values(RefusalCode), set())
    check("the dataset never uses the system-side snapshot_gap code",
          any(q.get("refusal_code") == "snapshot_gap" for q in qs), False)

    print("\n=== decision C: which closures each configuration admits ===")
    closing = collections.Counter(DateBasis(r["date_basis"]) for r in rels if r["closes_superseded"])
    check("the data still holds 9 stated, 15 assumed and 37 unavailable closure dates",
          (closing[DateBasis.STATED], closing[DateBasis.ASSUMED_FROM_ISSUE_DATE],
           closing[DateBasis.PUBLICATION_DATE_UNAVAILABLE], sum(closing.values())), (9, 15, 37, 61))
    admitted = {cfg.value: sum(n for b, n in closing.items() if b in CLOSURE_BASES_ALLOWED[cfg])
                for cfg in CFG}
    check("closures admitted per configuration: 0 / 9 / 24 / 61", admitted,
          {"dates_only": 0, "dates_and_graph": 9, "dates_and_graph_assumed_dates": 24,
           "sensitivity_unverified_closures": 61})
    check("every configuration has a closure rule", set(CLOSURE_BASES_ALLOWED), set(CFG))
    # Spelled out, not read from the table: the matrix below would follow a wrong table.
    refused("the default graph configuration closing on an unavailable publication date",
            lambda: ConfiguredWindow(config=CFG.DATES_AND_GRAPH, window=open_window(
                start=D(2020, 1, 1), end=replaced(on=D(2021, 1, 1), by=12669,
                                                  basis=DateBasis.PUBLICATION_DATE_UNAVAILABLE))),
            "may not close")
    refused("the default graph configuration closing on an assumed date",
            lambda: ConfiguredWindow(config=CFG.DATES_AND_GRAPH, window=open_window(
                start=D(2020, 1, 1), end=replaced(on=D(2021, 1, 1),
                                                  basis=DateBasis.ASSUMED_FROM_ISSUE_DATE))),
            "may not close")
    refused("the assumed-date configuration closing on an unavailable publication date",
            lambda: ConfiguredWindow(config=CFG.DATES_AND_GRAPH_ASSUMED, window=open_window(
                start=D(2020, 1, 1), end=replaced(on=D(2021, 1, 1), by=12669,
                                                  basis=DateBasis.PUBLICATION_DATE_UNAVAILABLE))),
            "may not close")
    refused("dates_only closing on a stated replacement",
            lambda: ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window(end=replaced())),
            "may not close")
    for cfg in CFG:
        for basis in (DateBasis.STATED, DateBasis.ASSUMED_FROM_ISSUE_DATE,
                      DateBasis.PUBLICATION_DATE_UNAVAILABLE):
            w = open_window(start=D(2020, 1, 1), end=replaced(on=D(2021, 1, 1), basis=basis))
            make = (lambda c=cfg, w=w: ConfiguredWindow(config=c, window=w))
            if basis in CLOSURE_BASES_ALLOWED[cfg]:
                accepted(f"a {basis.value} closure under {cfg.value}", make)
            else:
                refused(f"a {basis.value} closure under {cfg.value}", make, "may not close")
            mk = (lambda c=cfg, b=basis: ledger(reason=RSN.REPLACED_BY, config=c, basis=b,
                                                reason_date=D(2025, 5, 8), by_document_id=12848))
            if basis not in CLOSURE_BASES_ALLOWED[cfg]:
                refused(f"a {basis.value} replaced_by ledger row under {cfg.value}", mk, "may not close")
    accepted("a withdrawal ending a dates_only window",
             lambda: ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window(end=withdrawn_end())))
    refused("a replaced_by ledger row with no date basis",
            lambda: ledger(reason=RSN.REPLACED_BY, config=CFG.DATES_AND_GRAPH, basis=None,
                           reason_date=D(2025, 5, 8), by_document_id=12848), "date basis")

    # ------------------------------------------------------------------------------------------
    print("\n=== every real chunk fits RetrievalUnit (in memory, no windows, nothing written) ===")
    bad = []
    for corpus, rows in ((Corpus.WITHDRAWN, chunks), (Corpus.LIVE, live)):
        for c in rows:
            try:
                RetrievalUnit(
                    unit_id=c["chunk_id"], unit_kind=UnitKind.CHUNK, chunk_id=c["chunk_id"],
                    document_id=c["document_id"], corpus=corpus, text=c["text"],
                    effective_from=c["effective_from"] and D.fromisoformat(c["effective_from"]),
                    effective_from_status=EffectiveFromStatus(c["effective_from_status"]),
                    effective_from_source=EffectiveFromSource(c["effective_from_source"]),
                    mutable=c["mutable"],
                    text_as_of=c["text_as_of"] and D.fromisoformat(c["text_as_of"]),
                    boundary_confidence=BoundaryConfidence(c["boundary_confidence"]),
                    chunk_granularity=ChunkGranularity(c["chunk_granularity"]),
                    clause_ref=c["clause_ref"])
            except ContractError as e:
                bad.append(f"{c['chunk_id']}: {e}")
    check(f"all {len(chunks) + len(live)} chunks (8,478 withdrawn + 1,001 live) are valid units",
          (len(chunks) + len(live), bad[:3]), (9479, []))

    print("\n=== every question id fits its own set, and only its own ===")
    bad = []
    for q in qs + qi:
        own = QuestionSet(q["set"])
        other = QuestionSet.INFERRED if own is QuestionSet.MAIN else QuestionSet.MAIN
        try:
            run_row(question_id=q["id"], question_set=own)
        except ContractError as e:
            bad.append(f"{q['id']}: {e}")
        try:
            run_row(question_id=q["id"], question_set=other)
            bad.append(f"{q['id']} accepted in the {other.value} set")
        except ContractError:
            pass
    check("200 main and 15 inferred ids", (len(qs), len(qi), bad[:3]), (200, 15, []))

    # ------------------------------------------------------------------------------------------
    print("\n=== QueryPlan ===")
    accepted("a current question on the snapshot date", current_plan)
    accepted("a point-in-time question on a stated day", pit_plan)
    accepted("'in March 2021' as a window, with no day picked", lambda: QueryPlan(
        intent=Intent.POINT_IN_TIME, date_source=DateSource.EXPLICIT_TEXT,
        as_of_window=(D(2021, 3, 1), D(2021, 3, 31)), date_granularity=DateGranularity.MONTH))
    accepted("FY22 as 1 April 2021 to 31 March 2022", lambda: QueryPlan(
        intent=Intent.POINT_IN_TIME, date_source=DateSource.EXPLICIT_TEXT,
        as_of_window=(D(2021, 4, 1), D(2022, 3, 31)),
        date_granularity=DateGranularity.FINANCIAL_YEAR))
    accepted("'what changed since 2019'", lambda: QueryPlan(
        intent=Intent.WHAT_CHANGED, date_source=DateSource.EXPLICIT_TEXT,
        compare=Comparison(anchor=CompareAnchor.DATES, from_date=D(2019, 1, 1),
                           to_date=SNAPSHOT_DATE)))
    accepted("a comparison of two named documents", lambda: QueryPlan(
        intent=Intent.WHAT_CHANGED, date_source=DateSource.RESOLVED_DOCUMENT,
        compare=Comparison(anchor=CompareAnchor.DOCUMENTS, from_date=D(2022, 9, 2)),
        named_documents=(12382, 12848)))
    accepted("timeline mode: what_changed with no anchor", lambda: QueryPlan(
        intent=Intent.WHAT_CHANGED, date_source=DateSource.NONE))
    accepted("a past question with no date, kept as an issue", lambda: QueryPlan(
        intent=Intent.POINT_IN_TIME, date_source=DateSource.NONE,
        plan_issues=("past_tense_without_date",)))
    accepted("a named paragraph and reference", lambda: current_plan(
        named_documents=(12848,), named_paragraphs=(NamedParagraph(document_id=12848, para="6"),),
        references=("DOR.STR.REC.19/21.07.001/2025-26",), entity_types=("NBFC",),
        wants_official_link=True))
    refused("a day and a window together", lambda: pit_plan(
        as_of_window=(D(2025, 7, 1), D(2025, 7, 31))), "exclusive")
    refused("a day with month granularity", lambda: pit_plan(
        date_granularity=DateGranularity.MONTH), "must be 'day'")
    refused("a window that runs backwards", lambda: QueryPlan(
        intent=Intent.POINT_IN_TIME, date_source=DateSource.EXPLICIT_TEXT,
        as_of_window=(D(2021, 3, 31), D(2021, 3, 1)), date_granularity=DateGranularity.MONTH),
        "backwards")
    refused("a window with day granularity", lambda: QueryPlan(
        intent=Intent.POINT_IN_TIME, date_source=DateSource.EXPLICIT_TEXT,
        as_of_window=(D(2021, 3, 1), D(2021, 3, 31)), date_granularity=DateGranularity.DAY),
        "granularity")
    refused("date_source 'none' with a date", lambda: pit_plan(date_source=DateSource.NONE),
            "cannot carry a date")
    refused("a found date that is not there", lambda: QueryPlan(
        intent=Intent.POINT_IN_TIME, date_source=DateSource.EXPLICIT_TEXT), "has none")
    refused("the gold date in a parsed plan", lambda: pit_plan(date_source=DateSource.ORACLE),
            "oracle")
    refused("a comparison on a current question", lambda: current_plan(
        compare=Comparison(anchor=CompareAnchor.DATES, from_date=D(2019, 1, 1),
                           to_date=SNAPSHOT_DATE)), "what_changed")
    refused("a document comparison with one document", lambda: QueryPlan(
        intent=Intent.WHAT_CHANGED, date_source=DateSource.RESOLVED_DOCUMENT,
        compare=Comparison(anchor=CompareAnchor.DOCUMENTS, from_date=D(2022, 9, 2)),
        named_documents=(12382,)), "two named documents")
    refused("a date comparison missing a side", lambda: Comparison(
        anchor=CompareAnchor.DATES, from_date=D(2019, 1, 1)), "both")
    refused("a comparison that runs backwards", lambda: Comparison(
        anchor=CompareAnchor.DATES, from_date=SNAPSHOT_DATE, to_date=D(2019, 1, 1)), "before")
    refused("a paragraph of a document the plan does not name", lambda: current_plan(
        named_paragraphs=(NamedParagraph(document_id=12848, para="6"),)), "not in named_documents")
    refused("a date as a string", lambda: pit_plan(as_of="2025-07-01"), "datetime.date")
    refused("a datetime for a date", lambda: pit_plan(as_of=datetime(2025, 7, 1)), "datetime.date")
    refused("an intent as a plain string", lambda: pit_plan(intent="point_in_time"), "Intent")
    refused("a list where a tuple is required", lambda: current_plan(named_documents=[12848]),
            "tuple")
    refused("a bool as a document id", lambda: current_plan(named_documents=(True,)), "int")
    refused("a non-positive document id", lambda: current_plan(named_documents=(0,)), "positive")
    refused("a repeated named document", lambda: current_plan(named_documents=(12848, 12848)),
            "repeats")

    # ------------------------------------------------------------------------------------------
    print("\n=== ValidityWindow: half-open, and empty only with a reason ===")
    w = open_window(end=replaced())
    check("covers its first day", w.covers(D(2022, 9, 2)))
    check("does not cover the day before", w.covers(D(2022, 9, 1)), False)
    check("does not cover its end day (exclusive)", w.covers(D(2025, 5, 8)), False)
    check("covers the day before its end", w.covers(D(2025, 5, 7)))
    check("an open-ended window covers the snapshot", open_window().covers(SNAPSHOT_DATE))
    never = ValidityWindow(never_reason=RSN.TEXT_NEWER_THAN_DATE)
    check("an empty window covers nothing", (never.is_empty, never.covers(D(2025, 1, 1))),
          (True, False))
    refused("covers() given a string", lambda: w.covers("2024-01-01"), "datetime.date")
    refused("a window with no start and no reason", lambda: ValidityWindow(), "never_reason")
    refused("an empty window that also has dates", lambda: ValidityWindow(
        valid_from=D(2020, 1, 1), never_reason=RSN.START_DATE_UNKNOWN), "no dates")
    refused("'not yet in force' as a reason never to open", lambda: ValidityWindow(
        never_reason=RSN.NOT_YET_IN_FORCE), "cannot make a window empty")
    refused("an open window without a start reason", lambda: ValidityWindow(
        valid_from=D(2020, 1, 1)), "start_reason")
    refused("'withdrawn' as a start reason", lambda: open_window(reason=RSN.WITHDRAWN),
            "start_reason")
    refused("a window that closes before it opens", lambda: open_window(
        start=D(2025, 6, 1), end=replaced(on=D(2025, 5, 8))), "empty window needs never_reason")
    refused("a window that closes the day it opens", lambda: open_window(
        start=D(2025, 5, 8), end=replaced(on=D(2025, 5, 8))), "empty window needs never_reason")
    refused("a replacement that names no document", lambda: WindowEnd(
        on=D(2025, 5, 8), reason=RSN.REPLACED_BY, basis=DateBasis.STATED), "replacing document")
    refused("'not yet in force' as an end", lambda: WindowEnd(
        on=D(2025, 5, 8), reason=RSN.NOT_YET_IN_FORCE, basis=DateBasis.STATED),
        "cannot close a window")
    refused("a partial withdrawal with no later date", lambda: WindowEnd(
        on=D(2025, 11, 28), reason=RSN.PARTIALLY_WITHDRAWN_UNCERTAIN, basis=DateBasis.STATED),
        "uncertain_until")
    accepted("a partial withdrawal between the two rounds", lambda: WindowEnd(
        on=D(2025, 11, 28), reason=RSN.PARTIALLY_WITHDRAWN_UNCERTAIN, basis=DateBasis.STATED,
        uncertain_until=D(2026, 7, 31)))
    refused("uncertain_until on a plain withdrawal", lambda: WindowEnd(
        on=D(2025, 11, 28), reason=RSN.WITHDRAWN, basis=DateBasis.STATED,
        uncertain_until=D(2026, 7, 31)), "uncertain_until")

    print("\n=== ExclusionRecord: the reason agrees with its date ===")
    accepted("a withdrawn unit on the snapshot date", ledger)
    accepted("a unit not yet in force", lambda: ledger(
        unit_id="12848::clau-7", document_id=12848, reason=RSN.NOT_YET_IN_FORCE,
        as_of=D(2025, 10, 2), reason_date=D(2025, 11, 1), basis=None, by_document_id=None,
        sentence="... para 6, which shall come into effect from November 1, 2025 ..."))
    accepted("a stated replacement under the graph configuration", lambda: ledger(
        reason=RSN.REPLACED_BY, config=CFG.DATES_AND_GRAPH, as_of=D(2025, 6, 1),
        reason_date=D(2025, 5, 8), by_document_id=12848))
    accepted("a never-valid unit with no date", lambda: ledger(
        unit_id="7::docu-0", document_id=7, reason=RSN.START_DATE_UNKNOWN, reason_date=None,
        basis=None, by_document_id=None))
    refused("'not yet in force' when it already is", lambda: ledger(
        reason=RSN.NOT_YET_IN_FORCE, reason_date=D(2022, 9, 2)), "needs a later date")
    refused("'text newer' for an older text", lambda: ledger(
        reason=RSN.TEXT_NEWER_THAN_DATE, as_of=D(2026, 9, 20), reason_date=D(2026, 9, 12)),
        "needs a later date")
    refused("'withdrawn' before the withdrawal", lambda: ledger(as_of=D(2024, 1, 1)),
            "cannot rest on the later date")
    refused("'withdrawn' without its date", lambda: ledger(reason_date=None), "must give the date")
    refused("a replacement naming no document", lambda: ledger(
        reason=RSN.REPLACED_BY, config=CFG.DATES_AND_GRAPH, reason_date=D(2025, 5, 8),
        by_document_id=None), "replacing document")
    refused("a unit of another document", lambda: ledger(document_id=12848), "does not belong")

    # ------------------------------------------------------------------------------------------
    print("\n=== RetrievalUnit ===")
    accepted("a stated clause with dates_only and graph windows", lambda: unit(windows=(
        ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window(end=withdrawn_end())),
        ConfiguredWindow(config=CFG.DATES_AND_GRAPH, window=open_window(end=replaced())))))
    accepted("a provision span with its own date", span_unit)
    accepted("a unit with no start date and an empty window", lambda: unit(
        unit_id="7::docu-0", chunk_id="7::docu-0", document_id=7, effective_from=None,
        effective_from_status=EffectiveFromStatus.ISSUE_DATE_UNKNOWN, text_as_of=None,
        chunk_granularity=ChunkGranularity.DOCUMENT, clause_ref=None,
        windows=(ConfiguredWindow(config=CFG.DATES_ONLY, window=ValidityWindow(
            never_reason=RSN.START_DATE_UNKNOWN)),)))
    live_kw = dict(unit_id="12957::clau-60", chunk_id="12957::clau-60", document_id=12957,
                   corpus=Corpus.LIVE, mutable=True, text_as_of=SNAPSHOT_DATE,
                   effective_from=D(2025, 11, 28),
                   effective_from_status=EffectiveFromStatus.PUBLICATION_DATE_UNKNOWN)
    accepted("decision B: a live Direction valid from its text_as_of", lambda: unit(
        **live_kw, windows=(ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window(
            start=SNAPSHOT_DATE, reason=RSN.TEXT_NEWER_THAN_DATE)),)))
    refused("decision B: mutable text valid before its text_as_of", lambda: unit(
        **live_kw, windows=(ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window(
            start=D(2025, 11, 28))),)), "decision B")
    refused("a mutable unit with no text_as_of", lambda: unit(mutable=True, text_as_of=None),
            "text is as of")
    refused("a window opening before the unit's start date", lambda: unit(windows=(
        ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window(start=D(2022, 1, 1))),)),
        "before the unit's start date")
    refused("an open window for a unit with no start date", lambda: unit(
        effective_from=None, effective_from_status=EffectiveFromStatus.ISSUE_DATE_UNKNOWN,
        windows=(ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window()),)),
        "never valid")
    refused("two windows for one configuration", lambda: unit(windows=(
        ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window()),
        ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window()))), "repeats")
    refused("a stated status with no date", lambda: unit(effective_from=None), "contradicts")
    refused("a date with an unknown-date status", lambda: unit(
        effective_from_status=EffectiveFromStatus.ISSUE_DATE_UNKNOWN), "contradicts")
    refused("a clause_ref on a paragraph window", lambda: unit(
        chunk_granularity=ChunkGranularity.PARAGRAPH, boundary_confidence=BoundaryConfidence.NONE),
        "do not invent one")
    refused("clause granularity without boundaries", lambda: unit(
        boundary_confidence=BoundaryConfidence.NONE), "boundaries")
    refused("a chunk unit whose id is not its chunk's", lambda: unit(unit_id="12382::clau-9"),
            "its chunk id")
    refused("a chunk id of another document", lambda: unit(document_id=12848), "does not belong")
    refused("a malformed chunk id", lambda: unit(unit_id="12382-8", chunk_id="12382-8"),
            "<document id>::<kind>-<n>")
    refused("a chunk carrying a provision", lambda: unit(provision="3.1(d)"), "provision spans only")
    refused("a chunk with a provision's status", lambda: unit(
        effective_from_status=EffectiveFromStatus.STATED_FOR_THIS_PROVISION), "provision spans only")
    refused("a span whose id is not chunk#provision", lambda: span_unit(
        unit_id="12179::clau-9#3.1(c)"), "'<chunk id>#<provision>'")
    refused("a span that runs backwards", lambda: span_unit(span=(1090, 812)), "start < end")
    refused("a span with a chunk-level status", lambda: span_unit(
        effective_from_status=EffectiveFromStatus.STATED), "stated_for_this_provision")
    refused("a span not dated by the overlay", lambda: span_unit(
        effective_from_source=EffectiveFromSource.COMMENCEMENT_DEFAULT), "provision overlay")
    refused("a span with no span", lambda: span_unit(span=None), "needs its provision")
    u = unit(windows=(ConfiguredWindow(config=CFG.DATES_ONLY, window=open_window()),))
    check("window(config) finds a computed window and None otherwise",
          (u.window(CFG.DATES_ONLY) is not None, u.window(CFG.DATES_AND_GRAPH)), (True, None))

    # ------------------------------------------------------------------------------------------
    print("\n=== EvidenceCard ===")
    accepted("an in-force E card", card)
    accepted("an X card carrying its ledger record", context_card)
    accepted("a card with every annotation", lambda: card(
        also_in=("12823::clau-6",), entity_scope=("NBFC",), scope_mismatch=True,
        edition_group="nbfc-credit", conflict=True, source_quality=("9773-para-23",),
        amended_after_text=(Amendment(by_document_id=9651, basis=DateBasis.STATED,
                                      amended_on=D(2015, 6, 1), provision="3(ii)(a)"),),
        masked_provisions=("2C(a)",)))
    refused("an X card without its ledger record", lambda: context_card(exclusion=None),
            "ledger record")
    refused("an X card said to be in force", lambda: context_card(in_force=True), "cannot be in force")
    refused("an X card whose record is another unit's", lambda: context_card(
        exclusion=ledger(unit_id="12382::clau-9")), "another unit")
    refused("an E card with a ledger record", lambda: card(exclusion=ledger()), "no ledger record")
    refused("an E card not in force", lambda: card(in_force=False), "use an X card")
    refused("a card id that is neither E nor X", lambda: card(card_id="C1"), "E<n> or X<n>")
    refused("card id E0", lambda: card(card_id="E0"), "E<n> or X<n>")
    refused("also_in naming the card's own unit", lambda: card(also_in=("12957::clau-60",)),
            "not this one")
    refused("a conflict outside an edition group", lambda: card(conflict=True), "edition_group")
    refused("a scope mismatch with no scope", lambda: card(scope_mismatch=True), "entity_scope")
    refused("a stated status with no start date", lambda: card(
        effective_from=None, effective_from_status=EffectiveFromStatus.STATED), "contradicts")

    # ------------------------------------------------------------------------------------------
    print("\n=== RunRow ===")
    accepted("a headline dates_only row", run_row)
    accepted("a vanilla baseline row: no date, no filter, no plan", lambda: RunRow(
        run_id="r1-vanilla", question_id="TRAP-01", question_set=QuestionSet.MAIN, ablation_row="1",
        run_kind=RunKind.HEADLINE, date_source=DateSource.NONE,
        rankings=(StageRanking(stage=Stage.DENSE, units=(RankedUnit(unit_id="12382::clau-8"),)),),
        cards=(card(unit_id="12382::clau-8", document_id=12382, in_force=None),)))
    accepted("a parsed row whose date is the plan's", lambda: run_row(
        ablation_row="5", plan=current_plan()))
    accepted("a stated-closure graph row as headline", lambda: run_row(
        eligibility_config=CFG.DATES_AND_GRAPH, ledger=(ledger(config=CFG.DATES_AND_GRAPH),),
        cards=(card(), context_card(exclusion=ledger(config=CFG.DATES_AND_GRAPH)))))
    asm = ledger(config=CFG.DATES_AND_GRAPH_ASSUMED)
    accepted("the assumed-date configuration under its label", lambda: run_row(
        run_kind=RunKind.LABELLED_ASSUMPTION, eligibility_config=CFG.DATES_AND_GRAPH_ASSUMED,
        ledger=(asm,), cards=(card(), context_card(exclusion=asm))))
    accepted("an oracle-date diagnostic", lambda: run_row(
        run_kind=RunKind.DIAGNOSTIC, date_source=DateSource.ORACLE, as_of_used=D(2025, 7, 1),
        ledger=(ledger(as_of=D(2025, 7, 1), reason=RSN.NOT_YET_IN_FORCE,
                       reason_date=D(2025, 11, 1), unit_id="12848::clau-7", document_id=12848),),
        rankings=(), cards=(card(),)))
    accepted("a wrong answer is still recordable: uncited, dangling and incoherent", lambda: run_row(
        raw_output="{...}", parsed_output=AnswerOutput(
            outcome=Outcome.REFUSE, claims=(
                Claim(text="The cooling-off period is three days.", support=Support.DIRECT,
                      evidence=()),
                Claim(text="Per E9.", support=Support.SECONDARY, evidence=("E9",))),
            historical_note=(HistoricalNote(text="...", evidence=("X1",),
                                            period_from=D(2022, 9, 2), period_to=D(2025, 5, 8)),))))
    refused("the assumed-date configuration as headline", lambda: run_row(
        eligibility_config=CFG.DATES_AND_GRAPH_ASSUMED, ledger=(asm,),
        cards=(card(), context_card(exclusion=asm))), "labelled_assumption")
    sens = ledger(config=CFG.SENSITIVITY_UNVERIFIED)
    for kind in (RunKind.HEADLINE, RunKind.DIAGNOSTIC, RunKind.LABELLED_ASSUMPTION):
        refused(f"the unverified-closure configuration as {kind.value}", lambda k=kind: run_row(
            run_kind=k, eligibility_config=CFG.SENSITIVITY_UNVERIFIED, ledger=(sens,),
            cards=(card(), context_card(exclusion=sens))), "sensitivity")
    refused("the sensitivity label on a default configuration", lambda: run_row(
        run_kind=RunKind.SENSITIVITY), "label only")
    refused("the assumption label on a default configuration", lambda: run_row(
        run_kind=RunKind.LABELLED_ASSUMPTION), "label only")
    refused("a gold date in a headline row", lambda: run_row(
        date_source=DateSource.ORACLE, as_of_used=D(2025, 7, 1), ledger=(), cards=(card(),),
        rankings=()), "diagnostic")
    refused("filter-after-rank: an excluded unit in the dense list", lambda: run_row(
        rankings=(StageRanking(stage=Stage.DENSE, units=(RankedUnit(unit_id="12382::clau-8"),)),)),
        "ranked excluded units")
    refused("filter-after-rank: an excluded unit in the reranked list", lambda: run_row(
        rankings=(StageRanking(stage=Stage.RERANKED, units=(RankedUnit(unit_id="12382::clau-8"),)),)),
        "ranked excluded units")
    refused("a complement hit with no ledger row", lambda: run_row(
        rankings=(StageRanking(stage=Stage.COMPLEMENT, units=(RankedUnit(unit_id="12514::clau-3"),)),)),
        "no ledger row")
    refused("an excluded unit presented as evidence", lambda: run_row(
        cards=(card(unit_id="12382::clau-8", document_id=12382),)), "as evidence")
    refused("a plan whose date the row does not use", lambda: run_row(
        ablation_row="5", plan=pit_plan()), "plan's own date")
    refused("a ledger row under another configuration", lambda: run_row(
        ledger=(ledger(config=CFG.DATES_AND_GRAPH),),
        cards=(card(), context_card(exclusion=ledger(config=CFG.DATES_AND_GRAPH)))),
        "another configuration")
    refused("a ledger row for another date", lambda: run_row(
        ledger=(ledger(as_of=D(2026, 9, 1)),), cards=(card(),),
        rankings=(StageRanking(stage=Stage.COMPLEMENT, units=(RankedUnit(unit_id="12382::clau-8"),)),)),
        "not the run's date")
    refused("an X card dated differently from the run", lambda: run_row(
        cards=(card(), context_card(exclusion=ledger(as_of=D(2026, 9, 1))))), "another date")
    refused("a filter with no date", lambda: run_row(
        date_source=DateSource.NONE, as_of_used=None), "needs a date to filter on")
    refused("exclusions without a filter", lambda: run_row(eligibility_config=None),
            "excludes nothing")
    refused("'none' as date source with a date", lambda: run_row(date_source=DateSource.NONE),
            "cannot carry a date")
    refused("a verified output with no parsed output", lambda: run_row(
        verified_output=AnswerOutput(outcome=Outcome.ANSWER)), "verified from")
    refused("a parse error beside a parsed output", lambda: run_row(
        raw_output="x", parsed_output=AnswerOutput(outcome=Outcome.ANSWER), output_error="bad json"),
        "could not be parsed")
    refused("a stage ranked twice", lambda: run_row(rankings=(
        StageRanking(stage=Stage.DENSE), StageRanking(stage=Stage.DENSE))), "repeats")
    refused("a repeated card id", lambda: run_row(cards=(card(), card())), "repeats")
    refused("a unit ranked twice in one stage", lambda: StageRanking(stage=Stage.DENSE, units=(
        RankedUnit(unit_id="a::b-1"), RankedUnit(unit_id="a::b-1"))), "repeats")
    refused("a malformed ablation row", lambda: run_row(ablation_row="row-2"), "ablation_row")
    refused("negative latency", lambda: run_row(latency_seconds=-1.0), "negative")
    refused("a parsed claim with no stated support", lambda: Claim.from_dict(
        {"text": "x", "evidence": []}), "support")
    gold = {"expected_answer", "evidence", "stale_risk", "historical_comparison", "source_defects",
            "counts_for_staleness", "refusal_code_expected", "rule_state_on_date", "as_of_date"}
    check("a run row has no gold-label field", {f.name for f in dataclasses.fields(RunRow)} & gold,
          set())

    # ------------------------------------------------------------------------------------------
    print("\n=== JSON round trip ===")
    full = run_row(ablation_row="6", plan=current_plan(named_documents=(12848,), named_paragraphs=(
        NamedParagraph(document_id=12848, para="6"),)),
        raw_output="{}", parsed_output=AnswerOutput(outcome=Outcome.ANSWER, as_of_statement="As of "
        "12 September 2026.", claims=(Claim(text="...", support=Support.DIRECT, evidence=("E1",)),)),
        verified_output=AnswerOutput(outcome=Outcome.PARTIAL, limitations=("...",)),
        latency_seconds=12.5)
    samples = [full, span_unit(windows=(ConfiguredWindow(config=CFG.DATES_AND_GRAPH, window=open_window(
        start=D(2022, 4, 1), reason=RSN.PROVISION_NOT_YET, end=withdrawn_end())),)),
        unit(windows=(ConfiguredWindow(config=CFG.DATES_ONLY, window=ValidityWindow(
            never_reason=RSN.TEXT_NEWER_THAN_DATE)),)),
        QueryPlan(intent=Intent.POINT_IN_TIME, date_source=DateSource.EXPLICIT_TEXT,
                  as_of_window=(D(2021, 4, 1), D(2022, 3, 31)),
                  date_granularity=DateGranularity.FINANCIAL_YEAR)]
    for s in samples:
        text = json.dumps(s.to_dict())
        check(f"{type(s).__name__} survives JSON unchanged", type(s).from_dict(json.loads(text)), s)
    check("records are hashable", len({hash(s) for s in samples}), len(samples))
    d = current_plan().to_dict()
    refused("an unknown field", lambda: QueryPlan.from_dict({**d, "question": "..."}), "unknown fields")
    refused("a missing required field", lambda: QueryPlan.from_dict(
        {k: v for k, v in d.items() if k != "intent"}), "intent")
    refused("a date not in YYYY-MM-DD", lambda: QueryPlan.from_dict({**d, "as_of": "12.09.2026"}),
            "YYYY-MM-DD")
    refused("an unpadded date", lambda: QueryPlan.from_dict({**d, "as_of": "2026-9-12"}), "YYYY-MM-DD")
    try:
        QueryPlan.from_dict({**d, "intent": "diff"})
        check("an unknown intent value is refused", False)
    except ValueError:
        check("an unknown intent value is refused", True)
    check("JSON enums are their data spellings", (d["intent"], d["date_source"], d["as_of"]),
          ("current", "default_snapshot", "2026-09-12"))
    check("ContractError is a ValueError", issubclass(ContractError, ValueError))
    check("the module exposes the four contracts", all(hasattr(C, n) for n in (
        "QueryPlan", "RetrievalUnit", "EvidenceCard", "RunRow")))

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    for f in failures:
        print("  -", f)
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
