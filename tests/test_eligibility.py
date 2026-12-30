"""Temporal eligibility (src/retrieve/eligibility.py), the units file and gold reachability.

Synthetic cases pin each rule; corpus cases show the rules on the real data; the gold check runs
the S1 reachability report over all 200 questions. Two rules are then removed in memory to show
the named checks notice. Nothing is written: units are rebuilt in memory and compared with
`data/index/units.jsonl` byte for byte.

    ./venv/Scripts/python.exe -m tests.test_eligibility
"""
import ast
import collections
import dataclasses
import json
import pathlib
import sys
from datetime import date, timedelta

sys.path.insert(0, ".")
from src.index import build_units                                          # noqa: E402
from src.parse.chunk import core_text                                       # noqa: E402
from src.retrieve import eligibility as E                                   # noqa: E402
from src.retrieve.contracts import (SNAPSHOT_DATE, ContractError, Corpus,   # noqa: E402
                                    DateBasis, EffectiveFromSource, EffectiveFromStatus,
                                    EligibilityConfig, ExclusionReason, RetrievalUnit,
                                    UnitKind)
from src.retrieve.eligibility import (Closure, EligibilityError, Sources,   # noqa: E402
                                      UnitFacts, Withdrawal, closure_from_relationship,
                                      decide, decide_range, window)

CFG = EligibilityConfig
RSN = ExclusionReason
D = date
UNITS = pathlib.Path("data/index/units.jsonl")


def facts(**kw):
    """An immutable withdrawn-corpus clause: start 2022-09-02, withdrawn 2025-11-28."""
    base = dict(unit_id="12382::clau-8", document_id=12382, corpus=Corpus.WITHDRAWN,
                effective_from=D(2022, 9, 2), effective_from_status=EffectiveFromStatus.STATED,
                effective_from_source=EffectiveFromSource.COMMENCEMENT_DEFAULT, mutable=False,
                text_as_of=D(2022, 9, 2), issue_date=D(2022, 9, 2),
                withdrawal=Withdrawal(first_on=D(2025, 11, 28), last_on=D(2025, 11, 28),
                                      first_reference="DOR.RRC.REC.302/33-01-010/2025-26",
                                      last_reference="DOR.RRC.REC.302/33-01-010/2025-26",
                                      basis=DateBasis.STATED, multi_instrument=False))
    base.update(kw)
    return UnitFacts(**base)


def closure(basis, on=D(2025, 5, 8), by=12848):
    return Closure(by_document_id=by, on=on, basis=basis, reference="RBI/2025-26/36")


def rel(**kw):
    base = dict(closes_superseded=True, relation_type="replaces", scope="whole",
                attribution="direct", superseding_id=12848, date_basis="stated",
                closing_date="2025-05-08", effective_from="2025-05-08",
                superseding_issue_date="2025-05-08", superseding_ref="RBI/2025-26/36")
    base.update(kw)
    return base


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}"
              + ("" if ok else f": got {str(got)[:300]}, want {str(want)[:200]}"))
        if not ok:
            failures.append(label)

    def reason(f, d, cfg=E.DEFAULT_CONFIG):
        r = decide(f, d, cfg)
        return r.reason.value if r.reason else "eligible"

    # ------------------------------------------------------------------------------------------
    print("=== dates: before, during and after a document's life ===")
    f = facts()
    check("before its effective date: not_yet_in_force", reason(f, D(2022, 9, 1)), "not_yet_in_force")
    check("on its effective date: eligible", reason(f, D(2022, 9, 2)), "eligible")
    check("after its effective date: eligible", reason(f, D(2024, 6, 1)), "eligible")
    check("on its withdrawal date: withdrawn", reason(f, D(2025, 11, 28), CFG.DATES_ONLY), "withdrawn")
    check("after its withdrawal date: withdrawn", reason(f, D(2026, 3, 1), CFG.DATES_ONLY), "withdrawn")
    ex = decide(f, D(2022, 9, 1)).exclusion
    check("not_yet rests on the start date", ex.reason_date, D(2022, 9, 2))
    ex = decide(f, D(2026, 3, 1), CFG.DATES_ONLY).exclusion
    check("withdrawn rests on the withdrawal date and names the circular",
          (ex.reason_date, ex.basis, ex.reference), (D(2025, 11, 28), DateBasis.STATED,
                                                     "DOR.RRC.REC.302/33-01-010/2025-26"))
    check("a withdrawal names no document id (13170 is another endpoint's Id space, C6)",
          ex.by_document_id, None)
    w = window(f, CFG.DATES_ONLY)
    check("window is [start, withdrawal)", (w.valid_from, w.end.on, w.end.reason),
          (D(2022, 9, 2), D(2025, 11, 28), RSN.WITHDRAWN))
    multi = facts(withdrawal=Withdrawal(first_on=D(2025, 11, 28), last_on=D(2026, 7, 31),
                                        first_reference="DOR", last_reference="DoS",
                                        basis=DateBasis.STATED, multi_instrument=True))
    check("multi-instrument page: partially withdrawn between the rounds",
          reason(multi, D(2026, 1, 1)), "partially_withdrawn_uncertain")
    check("multi-instrument page: withdrawn once the last round is reached",
          (reason(multi, D(2026, 7, 31)), decide(multi, D(2026, 8, 1)).exclusion.reason_date),
          ("withdrawn", D(2026, 7, 31)))
    check("multi-instrument window ends at the first round, uncertain until the last",
          (window(multi, CFG.DATES_ONLY).end.on, window(multi, CFG.DATES_ONLY).end.uncertain_until),
          (D(2025, 11, 28), D(2026, 7, 31)))
    check("decide() refuses a string date", _raises(lambda: decide(f, "2024-01-01"), ContractError))

    print("\n=== replacements: only a whole, direct replacement on an admitted basis closes ===")
    stated = facts(closures=(closure(DateBasis.STATED),))
    check("stated replacement closes under dates_and_graph", reason(stated, D(2025, 6, 1)), "replaced_by")
    ex = decide(stated, D(2025, 6, 1)).exclusion
    check("the ledger row names the replacement, its date and basis, and the configuration",
          (ex.by_document_id, ex.reason_date, ex.basis, ex.config),
          (12848, D(2025, 5, 8), DateBasis.STATED, CFG.DATES_AND_GRAPH))
    check("stated replacement does not close under dates_only", reason(stated, D(2025, 6, 1), CFG.DATES_ONLY),
          "eligible")
    assumed = facts(closures=(closure(DateBasis.ASSUMED_FROM_ISSUE_DATE),))
    check("assumed-date replacement does NOT close under the default", reason(assumed, D(2025, 6, 1)),
          "eligible")
    check("... and is disclosed as withheld there",
          [c.basis for c in decide(assumed, D(2025, 6, 1)).closures_withheld],
          [DateBasis.ASSUMED_FROM_ISSUE_DATE])
    check("assumed-date replacement closes under dates_and_graph_assumed_dates",
          (reason(assumed, D(2025, 6, 1), CFG.DATES_AND_GRAPH_ASSUMED),
           decide(assumed, D(2025, 6, 1), CFG.DATES_AND_GRAPH_ASSUMED).exclusion.basis),
          ("replaced_by", DateBasis.ASSUMED_FROM_ISSUE_DATE))
    unavailable = facts(closures=(closure(DateBasis.PUBLICATION_DATE_UNAVAILABLE, by=12669),))
    for cfg in (CFG.DATES_ONLY, CFG.DATES_AND_GRAPH, CFG.DATES_AND_GRAPH_ASSUMED):
        check(f"unavailable-date replacement does not close under {cfg.value}",
              reason(unavailable, D(2025, 6, 1), cfg), "eligible")
    check("unavailable-date replacement closes under sensitivity_unverified_closures",
          (reason(unavailable, D(2025, 6, 1), CFG.SENSITIVITY_UNVERIFIED),
           decide(unavailable, D(2025, 6, 1), CFG.SENSITIVITY_UNVERIFIED).exclusion.basis),
          ("replaced_by", DateBasis.PUBLICATION_DATE_UNAVAILABLE))
    both = facts(closures=(closure(DateBasis.STATED, on=D(2025, 11, 28)),))
    check("a replacement on the withdrawal day is the primary reason",
          reason(both, D(2025, 11, 28)), "replaced_by")
    check("... and the withdrawal is kept beside it",
          [r.reason for r in decide(both, D(2025, 11, 28)).also_excluded_by], [RSN.WITHDRAWN])

    c, why = closure_from_relationship(rel())
    check("a stated whole-document replacement becomes a closure", (c.on, c.basis, why),
          (D(2025, 5, 8), DateBasis.STATED, None))
    for label, kw, want in (
            ("a consolidation", dict(relation_type="consolidates"), "relation_type_consolidates"),
            ("an amendment", dict(relation_type="amends", scope="part"), "relation_type_amends"),
            ("a partial withdrawal", dict(relation_type="partially_withdraws"),
             "relation_type_partially_withdraws"),
            ("a replacement of unspecified scope", dict(scope="unspecified"), "scope_unspecified"),
            ("a partial-scope replacement", dict(scope="part"), "scope_part"),
            ("a quoted (reprinted) replacement", dict(attribution="reprinted"), "attribution_reprinted"),
            ("'replaces' without closes_superseded", dict(closes_superseded=False), "does_not_close"),
            ("an inherited date basis", dict(date_basis="inherited_from_older_instrument"),
             "basis_inherited_from_older_instrument"),
            ("a stated basis with no closing date", dict(closing_date=None), "stated_without_closing_date"),
            ("an assumed date that is not the issue date",
             dict(date_basis="assumed_from_issue_date", effective_from="2025-06-01"), "unassumable_date"),
            ("no superseding document", dict(superseding_id=None), "no_superseding_document")):
        check(f"{label} never closes, even marked closes_superseded",
              closure_from_relationship(rel(closes_superseded=kw.pop("closes_superseded", True), **kw)),
              (None, want))

    print("\n=== mutable text, incomplete pages, PDF shells, unknown starts ===")
    live = facts(unit_id="12957::clau-60", document_id=12957, corpus=Corpus.LIVE, mutable=True,
                 effective_from=D(2025, 11, 28), text_as_of=SNAPSHOT_DATE, withdrawal=None,
                 effective_from_status=EffectiveFromStatus.PUBLICATION_DATE_UNKNOWN)
    check("mutable text before text_as_of: text_newer_than_date", reason(live, D(2026, 9, 11)),
          "text_newer_than_date")
    check("... resting on text_as_of", decide(live, D(2026, 1, 1)).exclusion.reason_date, SNAPSHOT_DATE)
    check("mutable text on text_as_of: eligible", reason(live, SNAPSHOT_DATE), "eligible")
    check("mutable text after text_as_of: eligible", reason(live, D(2026, 12, 1)), "eligible")
    late = facts(mutable=True, text_as_of=D(2026, 9, 6))
    check("mutable text captured after its withdrawal: never eligible",
          window(late, CFG.DATES_ONLY).never_reason, RSN.TEXT_NEWER_THAN_DATE)
    check("... before the capture date the reason is text_newer, from it withdrawn",
          (reason(late, D(2024, 1, 1)), reason(late, SNAPSHOT_DATE)),
          ("text_newer_than_date", "withdrawn"))
    check("... and its old issue date does not open it", reason(late, D(2023, 1, 1)),
          "text_newer_than_date")
    for label, kw, want in (("a PDF shell", dict(excluded_pdf_shell=True), RSN.EXCLUDED_PDF_SHELL),
                            ("an incomplete page", dict(content_incomplete=True), RSN.CONTENT_INCOMPLETE),
                            ("no start date", dict(effective_from=None,
                             effective_from_status=EffectiveFromStatus.ISSUE_DATE_UNKNOWN),
                             RSN.START_DATE_UNKNOWN),
                            ("an unparsed clause", dict(
                                effective_from_status=EffectiveFromStatus.UNPARSED_CLAUSE),
                             RSN.START_DATE_UNKNOWN)):
        u = facts(**kw)
        check(f"{label}: never eligible on any date or configuration",
              {window(u, c).never_reason for c in E.CONFIGS}
              | {decide(u, d, c).reason for c in E.CONFIGS for d in (D(2000, 1, 1), D(2024, 1, 1))},
              {want})
    retro = facts(effective_from_status=EffectiveFromStatus.UNPARSED_CLAUSE, retrospective=True)
    # S1 opened such a clause on the issue date. S2 withdrew that (decision 4, C38): a
    # "retrospective" sentence does not say when the rest of the document began.
    check("an unparsed clause stays never eligible even when marked retrospective (S2 decision 4)",
          ({reason(retro, d, c) for c in E.CONFIGS for d in (D(2022, 9, 1), D(2022, 9, 2), D(2024, 1, 1))},
           "start_from_issue_date_clause_unparsed" in E.FLAGS),
          ({"start_date_unknown"}, False))
    check("a mutable unit with no text_as_of is refused",
          _raises(lambda: facts(mutable=True, text_as_of=None), EligibilityError))
    check("a withdrawn-corpus unit with no withdrawal is refused",
          _raises(lambda: facts(withdrawal=None), EligibilityError))

    print("\n=== snapshot, clock and date ranges ===")
    check("the current-rule date is the snapshot", E.CURRENT_RULE_DATE, SNAPSHOT_DATE)
    check("decide_current uses the snapshot", decide(live, SNAPSHOT_DATE), E.decide_current(live))
    tree = ast.parse(pathlib.Path("src/retrieve/eligibility.py").read_text(encoding="utf-8"))
    clock = sorted({n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                    and n.attr in ("today", "now", "utcnow", "time", "localtime")})
    check("eligibility never reads the machine's clock", clock, [])
    check("date_context marks the snapshot gap and later dates",
          [E.date_context(d) for d in (D(2025, 11, 27), D(2025, 11, 28), SNAPSHOT_DATE, D(2026, 12, 1))],
          [None, "snapshot_gap", "snapshot", "after_snapshot"])
    check("a month is its whole calendar month", E.calendar_month(2024, 2), (D(2024, 2, 1), D(2024, 2, 29)))
    check("a year is its whole calendar year", E.calendar_year(2022), (D(2022, 1, 1), D(2022, 12, 31)))
    r = decide_range(stated, *E.calendar_year(2025))
    check("a year crossing a replacement is 'partly', split at the change; the later "
          "withdrawal does not split it again because the replacement stays the primary reason",
          (r.coverage, [(s.first, s.last, s.eligible, s.reason) for s in r.segments]),
          ("partly", [(D(2025, 1, 1), D(2025, 5, 7), True, None),
                      (D(2025, 5, 8), D(2025, 12, 31), False, RSN.REPLACED_BY)]))
    check("a month wholly inside the window is 'throughout'",
          decide_range(f, *E.calendar_month(2024, 3)).coverage, "throughout")
    check("a month before the start is 'never'", decide_range(f, *E.calendar_month(2021, 3)).coverage, "never")
    check("a backwards range is refused",
          _raises(lambda: decide_range(f, D(2024, 2, 1), D(2024, 1, 1)), ContractError))

    # ------------------------------------------------------------------------------------------
    print("\n=== the real corpus ===")
    src = Sources()
    chunks = list(build_units.read_chunks())
    F = {c["chunk_id"]: src.facts(c, corpus) for corpus, c in chunks}
    # S2: provision span facts, keyed by unit id; a whole-chunk provision replaces its chunk's.
    for corpus, c in chunks:
        for r in src.spans.get(c["chunk_id"], ()):
            F[r["row_id"]] = src.span_facts(c, corpus, r)
        if src.replaced_by_provision(c["chunk_id"]):
            del F[c["chunk_id"]]
    by_doc = collections.defaultdict(list)
    for f_ in F.values():
        by_doc[f_.document_id].append(f_)

    def doc_reasons(doc, d, cfg=E.DEFAULT_CONFIG):
        return collections.Counter(reason(x, d, cfg) for x in by_doc[doc])

    check("12382 in force on 2024-06-01", doc_reasons(12382, D(2024, 6, 1)), {"eligible": 16})
    check("12382 closed by 12848 on 2025-06-01 under the graph (stated date)",
          (doc_reasons(12382, D(2025, 6, 1)), decide(by_doc[12382][0], D(2025, 6, 1)).exclusion.by_document_id),
          ({"replaced_by": 16}, 12848))
    check("12382 under dates_only is eligible on 2025-06-01: cannot_apply_from is never used",
          (doc_reasons(12382, D(2025, 6, 1), CFG.DATES_ONLY), src.withdrawals[12382]["cannot_apply_from"]),
          ({"eligible": 16}, "2025-05-08"))
    p6 = F["12848::clau-7"]
    check("12848 para 6 (clau-7): not_yet on 2025-10-02, in force 2025-11-01, withdrawn 2025-12-01",
          (reason(p6, D(2025, 10, 2)), reason(p6, D(2025, 11, 1)), reason(p6, D(2025, 12, 1))),
          ("not_yet_in_force", "eligible", "withdrawn"))
    check("12848 para 17 (clau-18): not_yet on 2025-05-16", reason(F["12848::clau-18"], D(2025, 5, 16)),
          "not_yet_in_force")
    check("3662: an assumed closure (by 4294, 2008-07-01) is withheld by default",
          (doc_reasons(3662, D(2009, 1, 1)), doc_reasons(3662, D(2009, 1, 1), CFG.DATES_AND_GRAPH_ASSUMED)),
          ({"eligible": 23}, {"replaced_by": 23}))
    check("10949: the unavailable-date closure (12669) applies only to the sensitivity run",
          [doc_reasons(10949, D(2024, 6, 1), c) for c in E.CONFIGS],
          [{"eligible": 4}] * 3 + [{"replaced_by": 4}])
    check("1113 (mutable, consolidated and reprinted into other texts) is never eligible",
          {window(x, c).never_reason for x in by_doc[1113] for c in E.CONFIGS}, {RSN.TEXT_NEWER_THAN_DATE})
    check("documents 7, 8, 228, 231, 1330 have no start date: never eligible",
          {window(x, c).never_reason for d in (7, 8, 228, 231, 1330) for x in by_doc[d] for c in E.CONFIGS},
          {RSN.START_DATE_UNKNOWN})
    check("12030 and 12550 (rules only in a PDF): never eligible",
          {window(x, c).never_reason for d in (12030, 12550) for x in by_doc[d] for c in E.CONFIGS},
          {RSN.CONTENT_INCOMPLETE})
    shells = {d for d, doc in src.documents.items() if doc["excluded"] or doc["is_pdf_shell"]}
    check("the 6 PDF shells have no chunks, so no units", (len(shells), shells & set(by_doc)), (6, set()))
    check("225 (unparsed clause; its 'retrospective' sentence closes item A(4)(i) only) is never "
          "eligible: S1's issue-date rule is withdrawn (S2 decision 4)",
          ({reason(x, d, c) for x in by_doc[225] for c in E.CONFIGS
            for d in (D(2000, 1, 1), D(2000, 1, 12), D(2000, 1, 13), D(2010, 1, 1))}, len(by_doc[225])),
          ({"start_date_unknown"}, 24))
    check("6857 (amended by 9651 in 2015, multi-instrument) is not closed by the amendment",
          {reason(x, D(2016, 1, 1), c) for x in by_doc[6857] for c in E.CONFIGS}, {"eligible"})
    check("... and is partially withdrawn between the two rounds", doc_reasons(6857, D(2026, 1, 1)),
          {"partially_withdrawn_uncertain": 41})
    check("the 11 multi-instrument pages", sorted({x.document_id for x in F.values()
                                                   if "multi_instrument_page" in x.flags}),
          [224, 532, 1343, 3099, 3232, 4243, 5322, 6727, 6857, 8028, 9180])
    print("\n=== the withdrawing circular's document id (S2 review, step 5; C40) ===")
    check("only a NotificationUser URL naming the same id gives a source id",
          [E.withdrawal_source_id(e) for e in (
              {"circular_id": 13663, "source_url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13663&Mode=0"},
              {"circular_id": 13170, "source_url": "https://www.rbi.org.in/Scripts/BS_CircularIndexDisplay.aspx?Id=13170"},
              {"circular_id": 13663, "source_url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13664&Mode=0"},
              {"circular_id": 13663, "source_url": None})], [13663, None, None, None])
    ends = collections.Counter()
    for x in F.values():
        for cfg in E.CONFIGS:
            e = window(x, cfg).end
            if e is not None and e.reason is not RSN.REPLACED_BY:
                ends[(e.on.isoformat(), e.reason.value, e.by_document_id)] += 1
    check("withdrawal ends: the July round names 13663, the November round (another Id space) names none",
          sorted({k for k in ends}), [("2025-11-28", "partially_withdrawn_uncertain", None),
                                      ("2025-11-28", "withdrawn", None), ("2026-07-31", "withdrawn", 13663)])
    dec = decide(by_doc[6857][0], D(2026, 8, 1))
    check("a multi-instrument page: fully withdrawn on 2026-07-31 by 13663, partially from 2025-11-28 by no id",
          (dec.reason, dec.exclusion.reason_date, dec.exclusion.by_document_id,
           decide(by_doc[6857][0], D(2026, 1, 1)).exclusion.by_document_id),
          (RSN.WITHDRAWN, D(2026, 7, 31), 13663, None))
    check("13663 is the announcement only: not a corpus document, not in any relationship",
          (13663 in src.documents or 13663 in src.live_documents,
           sum(13663 in (r.get("superseding_id"), r.get("superseded_id")) for r in src.relationships)), (False, 0))
    check("the July round's withdrawal dates are unchanged: every 2026-07-31 end is that event's date",
          sorted({x.withdrawal.last_on.isoformat() for x in F.values()
                  if x.withdrawal and x.withdrawal.last_source_id == 13663}), ["2026-07-31"])
    check("the 7 chunks marked 'unknown' still get their withdrawal events",
          {reason(F[c["chunk_id"]], SNAPSHOT_DATE) for _, c in chunks if c["status"] == "unknown"},
          {"withdrawn"})

    closed = {cfg: {x.document_id for x in F.values() if (w_ := window(x, cfg)).end
                    and not w_.is_empty and w_.end.reason is RSN.REPLACED_BY} for cfg in E.CONFIGS}
    check("documents closed under each configuration",
          [sorted(closed[c]) for c in E.CONFIGS],
          [[], [4494, 5278, 8899, 12382, 12514],
           [3662, 4294, 4494, 5064, 5278, 7395, 8115, 8899, 8994, 10622, 12382, 12514],
           [3662, 4294, 4494, 5064, 5278, 7395, 8115, 8899, 8994, 10622, 10949, 12382, 12514]])
    wd = {d: w for d, w in src.withdrawals.items() if w["earlier_replacement"]}
    check("closures agree with withdrawals.earlier_replacement (15 documents)",
          {d: (src.closures[d][0].by_document_id, src.closures[d][0].on.isoformat(),
               src.closures[d][0].basis.value) for d in wd},
          {d: (w["earlier_replacement"]["superseding_id"], w["earlier_replacement"]["date"],
               w["earlier_replacement"]["date_basis"]) for d, w in wd.items()})
    from src.graph.refs import instrument_key
    bad = []
    for i, r in enumerate(src.relationships):
        cl, _ = closure_from_relationship(r)
        if cl and r["superseded_id"] in src.documents:
            doc = src.documents[r["superseded_id"]]
            keys = {instrument_key(doc["dept_ref"]), instrument_key(doc["rbi_ref"])} - {None}
            if r["superseded_key"] not in keys:
                bad.append((r["superseded_id"], r["superseded_key"], keys))
    # The id join is backed by a reference for all but six, each explained:
    #   231, 2961  the page prints no reference (231 has no issue date; 2961 is a PDF shell)
    #   4494, 8994 documents.jsonl holds another instrument's number (C21, a Phase 1 parser
    #              defect); 8994's page prints DBOD.BP.BC.No.10/21.04.172/2014-15, as the edge says
    #   5278, 8899 named by notification number, the page by circular number; reviewed by hand
    check("every applied closure names its document by reference too, except six explained ones",
          sorted(b[0] for b in bad), [231, 2961, 4494, 5278, 8899, 8994])
    check("... and those six came from the official list or a reviewed reading, never a bare id",
          sorted({r["superseded_id_source"] for r in src.relationships if closure_from_relationship(r)[0]
                  and r["superseded_id"] in {b[0] for b in bad}}), ["official_list", "reviewed"])
    check("no closing relationship is refused, and none names a bs_viewcontent page",
          src.refused_closures, [])
    only_weak = {r["superseded_id"] for r in src.relationships if r["superseded_id"] in src.documents} \
        - {r["superseded_id"] for r in src.relationships if closure_from_relationship(r)[0]}
    check(f"the {len(only_weak)} documents acted on only by consolidations, amendments, reprints, "
          "partial withdrawals or unspecified scope are closed under no configuration",
          only_weak & set().union(*closed.values()), set())
    check("... among them a consolidated (2036), an unspecified-scope (8162) and a partially "
          "withdrawn (12030) document", {2036, 8162, 12030} <= only_weak, True)

    print("\n=== current rules on the snapshot ===")
    snap = collections.Counter((x.corpus, decide(x, SNAPSHOT_DATE, c).eligible)
                               for x in F.values() for c in E.CONFIGS)
    check("no withdrawn-corpus unit is eligible on the snapshot under any configuration",
          snap[(Corpus.WITHDRAWN, True)], 0)
    check("every live unit is eligible on the snapshot under every configuration",
          snap[(Corpus.LIVE, True)], 1001 * 4)
    check("no live unit is eligible the day before the snapshot",
          {reason(x, SNAPSHOT_DATE - timedelta(days=1)) for x in F.values() if x.corpus is Corpus.LIVE},
          {"text_newer_than_date"})

    print("\n=== decisions agree with windows on every change date, every unit, every configuration ===")
    n, errors = 0, []
    for x in F.values():
        days = {SNAPSHOT_DATE, D(2026, 1, 1), D(1997, 1, 1)}
        for cd in E.change_dates(x):
            days |= {cd - timedelta(days=1), cd, cd + timedelta(days=1)}
        for d in days:
            for cfg in E.CONFIGS:
                try:
                    dec = decide(x, d, cfg)       # raises if decision and window disagree
                    n += 1
                    if dec.exclusion and dec.exclusion.config is not cfg:
                        errors.append(f"{x.unit_id} {d}: ledger row under another configuration")
                except (EligibilityError, ContractError) as e:
                    errors.append(f"{x.unit_id} {d} {cfg.value}: {e}")
    check(f"{n:,} decisions, all consistent", errors[:3], [])

    print("\n=== data/index/units.jsonl ===")
    units, rejected, _ = build_units.build()
    # 9,479 chunks: 9,477 chunk units (229's 2(1) and 2(6) are replaced by their provision units)
    # plus 5 provision units.
    check("every chunk became its unit(s); none rejected", (len(units), rejected), (9482, []))
    check("the saved file equals a fresh build, byte for byte",
          UNITS.read_text(encoding="utf-8") == build_units.serialise(units))
    saved = [RetrievalUnit.from_dict(json.loads(l)) for l in UNITS.open(encoding="utf-8")]
    check("every saved row is a valid RetrievalUnit and round-trips", saved, units)
    chunk_by_id = {c["chunk_id"]: (corpus, c) for corpus, c in chunks}
    want_ids = []
    for _, c in chunks:
        if not src.replaced_by_provision(c["chunk_id"]):
            want_ids.append(c["chunk_id"])
        want_ids += [r["row_id"] for r in sorted(src.spans.get(c["chunk_id"], ()), key=lambda r: r["start_char"])]
    check("unit ids are the chunk ids in file order, withdrawn then live, each chunk's provision "
          "units after it", [u.unit_id for u in saved], want_ids)
    chunk_units = [u for u in saved if u.unit_kind is UnitKind.CHUNK]
    span_units = [u for u in saved if u.unit_kind is UnitKind.PROVISION_SPAN]
    check("chunk units: unit id is the chunk id", [u.unit_id for u in chunk_units if u.unit_id != u.chunk_id], [])
    check("unit text is core_text(chunk), a suffix of the chunk text",
          [u.unit_id for u in chunk_units if u.text != core_text(chunk_by_id[u.unit_id][1])
           or not chunk_by_id[u.unit_id][1]["text"].endswith(u.text)], [])
    check("corpus, document id and dates are the chunk's",
          [u.unit_id for u in chunk_units if (u.corpus, u.document_id, u.effective_from and u.effective_from.isoformat(),
                                              u.text_as_of and u.text_as_of.isoformat(), u.clause_ref)
           != (chunk_by_id[u.unit_id][0], chunk_by_id[u.unit_id][1]["document_id"],
               chunk_by_id[u.unit_id][1]["effective_from"], chunk_by_id[u.unit_id][1]["text_as_of"],
               chunk_by_id[u.unit_id][1]["clause_ref"])], [])
    check("provision units: text is exactly the parent chunk's characters, inside its core text",
          [u.unit_id for u in span_units if chunk_by_id[u.chunk_id][1]["text"][u.span[0]:u.span[1]] != u.text
           or u.span[0] < chunk_by_id[u.chunk_id][1]["overlap_chars"]], [])
    check("provision units: corpus, document, mutability and text date are the parent's; the start "
          "is the overlay's",
          [u.unit_id for u in span_units if (u.corpus, u.document_id, u.mutable,
                                             u.text_as_of and u.text_as_of.isoformat(), u.clause_ref)
           != (chunk_by_id[u.chunk_id][0], chunk_by_id[u.chunk_id][1]["document_id"],
               chunk_by_id[u.chunk_id][1]["mutable"], chunk_by_id[u.chunk_id][1]["text_as_of"],
               chunk_by_id[u.chunk_id][1]["clause_ref"])], [])
    check("the five provision units and their starts",
          sorted((u.unit_id, u.effective_from and u.effective_from.isoformat(), u.effective_from_status.value)
                 for u in span_units),
          [("12179::clau-9#3.1(d)", "2022-04-01", "stated_for_this_provision"),
           ("12567::clau-4#2C(a)", None, "start_unknown"),
           ("12721::clau-2.2#I(f)(ii)", None, "start_unknown"),
           ("229::clau-16#2(6)", None, "start_unknown"),
           ("229::clau-2#2(1)", None, "start_unknown")])
    check("each unit has one window per configuration",
          {tuple(w.config for w in u.windows) for u in saved}, {tuple(E.CONFIGS)})
    check("saved windows equal the eligibility module's",
          [u.unit_id for u in saved if u.windows != E.windows(F[u.unit_id])], [])
    check("no graph edge is copied into a unit (no supersedes / superseded_by field)",
          {"supersedes", "superseded_by", "effective_to"} & {f.name for f in dataclasses.fields(RetrievalUnit)},
          set())
    check("flags are only the documented ones", {fl for u in saved for fl in u.flags} - set(E.FLAGS), set())
    check("overlap_removed marks exactly the chunks with overlap",
          sum("overlap_removed" in u.flags for u in saved),
          sum(1 for _, c in chunks if c["overlap_chars"]))

    # ------------------------------------------------------------------------------------------
    print("\n=== gold reachability over the 200 questions ===")
    from src.eval import gold_reachability as G
    qs, results, idx = G.build_report()
    main_rows = results[E.DEFAULT_CONFIG]
    gated = [r for r in main_rows if r["gated"]]
    check("every gold passage is found in a unit of its own document",
          [r["question"] for r in main_rows if not r["units"]], [])
    check("gated checks: 274 of 276 behave as required (S1: 273; PIT-30 passes through its provision unit)",
          (sum(r["result"] == "pass" for r in gated), len(gated)), (274, 276))
    fails = sorted((r["question"], r["role"], r["klass"]) for r in main_rows if r["result"] == "fail")
    check("the non-passing passages are exactly the known, explained ones", fails, [
        ("DIFF-15", "after", "check_semantics"), ("DIFF-15", "both", "check_semantics"),
        ("HIST-08", "answer", "unavailable_historical_text"),
        ("HIST-11", "answer", "unavailable_historical_text"),
        ("PIT-11", "supporting", "check_semantics")])
    check("no failure is unexplained (likely_implementation_defect)",
          [r for r in main_rows if r["klass"] == "likely_implementation_defect"], [])
    check("every non-passing question has a reviewer note", sorted({q for q, _, _ in fails} - set(G.NOTES)), [])
    cur = [r for r in main_rows if r["category"] in ("current_rule_trap", "current_rule_control")]
    check("current rules: every answer passage eligible on the snapshot",
          {r["result"] for r in cur if r["role"] == "answer"}, {"pass"})
    check("current rules: every stale passage excluded on the snapshot (76)",
          ({r["result"] for r in cur if r["role"] == "stale"}, sum(r["role"] == "stale" for r in cur)),
          ({"pass"}, 76))
    check("current rules: stale passages are excluded as withdrawn or replaced, never for want of text",
          {x for r in cur if r["role"] == "stale" for x in r["reasons"]}, {"withdrawn", "replaced_by"})
    nyet = [r for r in main_rows if r["expect"] == "not_yet"]
    check("not_yet passages (8) excluded as not_yet_in_force",
          (len(nyet), {x for r in nyet for x in r["reasons"]}, {r["result"] for r in nyet}),
          (8, {"not_yet_in_force"}, {"pass"}))
    ended = [r for r in main_rows if r["expect"] == "ended"]
    check("the withdrawn passage (PIT-04) excluded as withdrawn",
          [(r["question"], r["reasons"], r["result"]) for r in ended], [("PIT-04", ["withdrawn"], "pass")])
    pit30 = next(r for r in main_rows if r["question"] == "PIT-30")
    check("PIT-30 on 2022-05-01: the chunk is not yet in force (2022-10-01) and its 3.1(d) unit is, so "
          "the passage is shown through the span",
          (pit30["result"], pit30["shown"], pit30["units"],
           [(x["unit_id"], x["eligible"], x["reason"]) for x in pit30["decisions"]]),
          ("pass", True, ["12179::clau-9", "12179::clau-9#3.1(d)"],
           [("12179::clau-9", False, "not_yet_in_force"), ("12179::clau-9#3.1(d)", True, None)]))
    check("all four configurations give the same gold results",
          {cfg: sorted((r["question"], r["role"], r["result"]) for r in results[cfg]) for cfg in E.CONFIGS}
          == {cfg: sorted((r["question"], r["role"], r["result"]) for r in main_rows) for cfg in E.CONFIGS})
    s2 = G.s2_cases(idx, qs)
    check("S2 cases: every provision-dated gold passage is hidden the day before its start and shown on "
          "it, except CTRL-33 (live text, usable only from the snapshot)",
          sorted({(c["question"], c["shown_day_before"], c["shown_on_start"]) for c in s2
                  if (c["shown_day_before"], c["shown_on_start"]) != (False, True)}),
          [("CTRL-33", False, False)])
    check("S2 cases: which overlay rows and which rule closed the S1 exposures",
          sorted({(c["question"], tuple(c["overlay_rows"]), c["c35_finds_it"]) for c in s2 if c["overlay_rows"]}),
          [("PIT-09", ("480::para-1#on-and-from-2001-11-01",), False),
           ("PIT-10", ("1080::para-1#on-and-from-2003-03-04",), False),
           ("PIT-11", ("1080::para-1#on-and-from-2003-03-04",), False),
           ("PIT-30", ("12179::clau-9#3.1(d)",), True), ("TRAP-21", ("12179::clau-9#3.1(d)",), True)])
    check("the saved report is current", G.REPORT_MD.read_text(encoding="utf-8"), G.render(qs, results, idx))

    # ------------------------------------------------------------------------------------------
    print("\n=== the named checks notice a rule put back wrong (in memory) ===")
    orig = E.allowed_closures
    E.allowed_closures = lambda f, config: f.closures            # every basis closes everywhere
    try:
        check("with the closure gate removed, the S0 contract refuses the default's assumed-date "
              "ledger row (a second, independent guard)",
              _raises(lambda: doc_reasons(3662, D(2009, 1, 1)), ContractError))
        check("... and the default's window for 3662 would close on the assumed date",
              window(by_doc[3662][0], CFG.DATES_AND_GRAPH).end.reason, RSN.REPLACED_BY)
        check("... which ConfiguredWindow refuses too",
              _raises(lambda: E.windows(by_doc[3662][0]), ContractError))
    finally:
        E.allowed_closures = orig
    check("restored: 3662 eligible again under the default", doc_reasons(3662, D(2009, 1, 1)), {"eligible": 23})
    orig_start = E._start
    E._start = lambda f: (f.effective_from, RSN.NOT_YET_IN_FORCE)   # mutable rule dropped
    try:
        caught = _raises(lambda: decide(late, D(2024, 1, 1)), EligibilityError)
        check("with the mutable rule dropped from the window, decide() reports the disagreement", caught)
    finally:
        E._start = orig_start

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    for f_ in failures:
        print("  -", f_)
    return not failures


def _raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    return False


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
