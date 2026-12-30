"""S3 query understanding (src/retrieve/query_parser.py, query_dates.py, query_refs.py).

Three parts:

1. The development phrasings (`data/eval/dev_phrasings.jsonl`): hand-written questions, separate
   from the 200 evaluation questions and the 15 inferred ones, each with its expected parse.
   Only the fields a row names are compared, and lists are compared exactly. The file is never
   rewritten: an approved decision that changes an expectation is a row of
   `dev_phrasings_revisions.jsonl` (old value, new value, reason, decision), applied on top.
2. Targeted checks, each with an adversarial counterpart: what a date is for, precision, bounds,
   references, provisions, institutions, the UI date, the snapshot, malformed input.
3. Contract and hygiene checks: the new records refuse impossible states, the parser reads no
   clock and imports no model or network code, output is deterministic and survives a JSON
   round trip, the question text is never altered.

Corpus files are read, never written. No index, model or network is used.

    ./venv/Scripts/python.exe -m tests.test_query_parser
"""
import ast
import json
import pathlib
import sys
from datetime import date

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")
from src.retrieve import query_dates as qd                                  # noqa: E402
from src.retrieve import query_refs as qr                                   # noqa: E402
from src.retrieve.contracts import (                                        # noqa: E402
    CORPUS_START, FIRST_ROUND_DATE, SNAPSHOT_DATE, Bound, BoundOperator, CompareAnchor,
    Comparison, ContractError, DateGranularity, DateLimit, DateRole, DateSource, Intent, Issue,
    ParsedQuery, ParseStatus, Period, Polarity, QueryPlan, ReferenceKind, TemporalMention)
from src.retrieve.query_parser import load_change_dates, parse            # noqa: E402

D = date
G = DateGranularity
REF = D(2026, 12, 23)
FAILED = []
PASSED = [0]


def check(name, got, want):
    if got == want:
        PASSED[0] += 1
        print(f"  ok    {name}")
    else:
        FAILED.append(name)
        print(f"  FAIL  {name}\n        got  {got!r}\n        want {want!r}")


def refused(name, fn, fragment):
    try:
        fn()
    except ContractError as e:
        check(name, fragment in str(e), True) if fragment in str(e) else check(
            name, str(e), f"...{fragment}...")
        return
    check(name, "accepted", "refused")


def P(q, **kw):
    kw.setdefault("reference_date", REF)
    return parse(q, **kw)


def roles(r):
    return [(m.text, m.role) for m in r.temporal]


def issues(r):
    """The distinct issue codes, sorted (one code may be raised for several mentions)."""
    return sorted({a.issue.value for a in r.ambiguities})


# ---------------------------------------------------------------------------------------------
# 1. Development phrasings
# ---------------------------------------------------------------------------------------------

def _actual(r):
    p = r.plan
    pd = p.to_dict() if p else {}
    return {
        "status": r.status.value,
        "intent": p.intent.value if p else None,
        "intent_candidates": [i.value for i in r.intent_candidates],
        "date_source": pd.get("date_source"),
        "as_of": pd.get("as_of"),
        "as_of_window": pd.get("as_of_window"),
        "date_granularity": pd.get("date_granularity"),
        "compare": pd.get("compare"),
        "named_documents": pd.get("named_documents", []),
        "named_paragraphs": [[x["document_id"], x["para"]] for x in pd.get("named_paragraphs", [])],
        "references": pd.get("references", []),
        "entity_types": pd.get("entity_types", []),
        "wants_official_link": pd.get("wants_official_link"),
        "wants_source_link": pd.get("wants_source_link"),
        "institutions": [[i.category.value, i.polarity.value] for i in r.institutions],
        "roles": [[m.text, m.role.value] for m in r.temporal],
        "limits": sorted(l.value for l in r.date_limits),
        "issues": issues(r),
        "ui_conflict": r.ui_conflict,
    }


def dev_set():
    print("\n=== development phrasings ===")
    rows = [json.loads(l) for l in pathlib.Path("data/eval/dev_phrasings.jsonl").open(encoding="utf-8")]
    check("44 rows, unique ids", (len(rows), len({r["id"] for r in rows})), (44, 44))
    gold = {json.loads(l)["question"].strip().lower()
            for f in ("data/eval/questions.jsonl", "data/eval/questions_inferred.jsonl")
            for l in pathlib.Path(f).open(encoding="utf-8")}
    check("no development question repeats an evaluation question",
          [r["id"] for r in rows if r["question"].strip().lower() in gold], [])
    revisions = [json.loads(l) for l in
                 pathlib.Path("data/eval/dev_phrasings_revisions.jsonl").open(encoding="utf-8")]
    by_id = {r["id"]: r for r in rows}
    stale = []
    for v in revisions:                     # each revision states the value it replaces
        row = by_id[v["id"]]
        where = row["expected"] if v["field"] in row["expected"] else row
        if where.get(v["field"]) != v["old"]:
            stale.append(v["revision"])
        where[v["field"]] = v["new"]
    check("every revision names the original value it replaces", stale, [])
    check("every revision gives a reason and a decision",
          [v["revision"] for v in revisions if not (v["reason"].strip() and v["decision"].strip())], [])
    for row in rows:
        r = parse(row["question"], reference_date=D.fromisoformat(row["reference_date"]),
                  ui_date=D.fromisoformat(row["ui_date"]) if row["ui_date"] else None)
        got = _actual(r)
        exp = dict(row["expected"])
        for k in ("limits", "issues"):
            if k in exp:
                exp[k] = sorted(exp[k])
        if "compare" in exp and exp["compare"] is not None and got["compare"] is not None:
            got_cmp = {k: got["compare"].get(k) for k in exp["compare"]}
            got = {**got, "compare": got_cmp}
        diff = {k: (got.get(k), v) for k, v in exp.items() if got.get(k) != v}
        check(f"{row['id']} {row['group']}: {row['question'][:60]}", diff, {})


# ---------------------------------------------------------------------------------------------
# 2. Targeted checks
# ---------------------------------------------------------------------------------------------

def intents():
    print("\n=== intents ===")
    check("current: 'current'", P("What is the current CRAR for NBFCs?").plan.intent, Intent.CURRENT)
    check("current: plain present tense", P("What is the LTV ratio for gold loans?").plan.intent,
          Intent.CURRENT)
    check("point in time: a past date", P("What was the LTV ratio on 1 June 2014?").plan.intent,
          Intent.POINT_IN_TIME)
    check("point in time: present tense with a past date",
          P("What is the LTV ratio in March 2019?").plan.intent, Intent.POINT_IN_TIME)
    check("an explicit date equal to the snapshot is current",
          P("What is the rule on 12 September 2026?").plan.intent, Intent.CURRENT)
    check("what changed: 'what changed'", P("What changed for HFCs in 2019?").plan.intent,
          Intent.WHAT_CHANGED)
    check("what changed: 'versus'", P("LTV in 2015 versus 2022").plan.intent, Intent.WHAT_CHANGED)
    check("what changed: no dates is timeline mode",
          (lambda p: (p.intent, p.compare, p.date_source))(P("How have the gold loan rules evolved?").plan),
          (Intent.WHAT_CHANGED, None, DateSource.NONE))
    check("relationship: 'superseded by'",
          P("Was the 2022 circular superseded by the 2025 Directions?").plan.intent, Intent.RELATIONSHIP)
    check("relationship: 'which ... replaced'",
          P("Which directions replaced RBI/2025-26/36?").plan.intent, Intent.RELATIONSHIP)
    check("adversarial: 'change in control' is not a what-changed question",
          P("What approvals are needed for a change in control of an NBFC?").plan.intent, Intent.CURRENT)
    check("adversarial: 'replacement' of loans without a document is not a relationship",
          P("What are the rules on replacing a borrower's gold collateral?").plan.intent, Intent.CURRENT)
    r = P("Which circular superseded the 2022 guidelines, and what is the difference?")
    check("both intents strongly: no plan, both candidates",
          (r.plan, r.status, r.intent_candidates),
          (None, ParseStatus.NEEDS_CLARIFICATION, (Intent.RELATIONSHIP, Intent.WHAT_CHANGED)))
    check("relationship wording plus a weak change verb stays relationship",
          P("Which circular replaced the Guidelines on Digital Lending, which were amended in 2023?").plan.intent,
          Intent.RELATIONSHIP)


def dates():
    print("\n=== dates and precision ===")
    def window(q, **kw):
        p = P(q, **kw).plan
        return (p.as_of, p.as_of_window, p.date_granularity)
    check("day: '8th May, 2025'", window("What applied on 8th May, 2025?"), (D(2025, 5, 8), None, G.DAY))
    check("day: 'October 22 , 2009' (space before comma)",
          window("What applied on October 22 , 2009?"), (D(2009, 10, 22), None, G.DAY))
    check("day: 'June 30,2013' (no space after comma)",
          window("What applied on June 30,2013?"), (D(2013, 6, 30), None, G.DAY))
    check("day: RBI's misspelling 'Febraury 10, 2022'",
          window("What applied on Febraury 10, 2022?"), (D(2022, 2, 10), None, G.DAY))
    check("day: '15/03/2021' (only day-first is possible)",
          window("What applied on 15/03/2021?"), (D(2021, 3, 15), None, G.DAY))
    check("month: 'Sept 2022' is the whole month",
          window("What applied in Sept 2022?"), (None, (D(2022, 9, 1), D(2022, 9, 30)), G.MONTH))
    check("month: February 2024 ends on the 29th",
          window("What applied in February 2024?"), (None, (D(2024, 2, 1), D(2024, 2, 29)), G.MONTH))
    check("year: the whole calendar year",
          window("What applied during 2017?"), (None, (D(2017, 1, 1), D(2017, 12, 31)), G.YEAR))
    check("financial year: FY22 is 1 April 2021 to 31 March 2022",
          window("What applied in FY22?"), (None, (D(2021, 4, 1), D(2022, 3, 31)), G.FINANCIAL_YEAR))
    check("financial year: '2021-22'",
          window("What applied in 2021-22?"), (None, (D(2021, 4, 1), D(2022, 3, 31)), G.FINANCIAL_YEAR))
    check("financial year: 'financial year 2018-2019'",
          window("What applied in financial year 2018-2019?"),
          (None, (D(2018, 4, 1), D(2019, 3, 31)), G.FINANCIAL_YEAR))
    check("year span '2015-2017' is a range of whole years",
          window("What applied in 2015-2017?"), (None, (D(2015, 1, 1), D(2017, 12, 31)), G.RANGE))
    check("adversarial: '2021-2022' could be a financial year or two years",
          issues(P("What applied in 2021-2022?")), ["ambiguous_financial_year"])
    check("adversarial: 'FY 2022' (ending or starting in 2022?)",
          issues(P("What applied in FY 2022?")), ["ambiguous_financial_year"])
    check("adversarial: 31 April does not exist", issues(P("What applied on 31 April 2020?")),
          ["invalid_calendar_date"])
    check("adversarial: 29 February 2100 (not a leap year)",
          issues(P("What applies on 29 February 2100?")), ["invalid_calendar_date"])
    check("adversarial: '13/13/2020' is no date", issues(P("What applied on 13/13/2020?")),
          ["invalid_calendar_date"])
    check("adversarial: '05/06/2021' could be 5 June or 6 May",
          issues(P("What applied on 05/06/2021?")), ["ambiguous_numeric_date"])
    check("same-number day and month is not ambiguous", window("What applied on 05/05/2021?"),
          (D(2021, 5, 5), None, G.DAY))
    for q, why in (("What applied in mid-2022?", "partial period"),
                   ("What applied at the beginning of 2020?", "partial period"),
                   ("What applied in H1 2023?", "half year"),
                   ("What applied in the second quarter of 2021?", "quarter")):
        check(f"unsupported, never read as the year: {why}",
              (issues(P(q)), P(q).plan.as_of_window), (["unsupported_date_expression"], None))
    check("relative: 'three months ago' is not resolved",
          issues(P("What was the rule three months ago?")), ["relative_date_unsupported"])
    check("relative: 'last month' uses the supplied reference date",
          window("What was the rule last month?", reference_date=D(2026, 3, 15)),
          (None, (D(2026, 2, 1), D(2026, 2, 28)), G.MONTH))
    check("relative: '10 days ago'", window("What was the rule 10 days ago?", reference_date=D(2021, 1, 5)),
          (D(2020, 12, 26), None, G.DAY))
    check("relative: 'this financial year' in January belongs to the previous April",
          window("What applies this financial year?", reference_date=D(2024, 1, 10)),
          (None, (D(2023, 4, 1), D(2024, 3, 31)), G.FINANCIAL_YEAR))


def roles_checks():
    print("\n=== what a date is for ===")
    check("issue date identifies a document",
          roles(P("What did the circular dated 5 January 2022 require in March 2023?")),
          [("5 January 2022", DateRole.DOCUMENT_ISSUE), ("March 2023", DateRole.AS_OF)])
    check("'the 2022 guidelines' identifies a document",
          roles(P("Do the 2022 guidelines still apply?")), [("2022", DateRole.DOCUMENT_ISSUE)])
    check("...and is not the as-of date", P("Do the 2022 guidelines still apply?").plan.date_source,
          DateSource.DEFAULT_SNAPSHOT)
    check("same year, different job: 'in 2022' asks for the rule then",
          roles(P("What did the guidelines require in 2022?")), [("2022", DateRole.AS_OF)])
    check("a reporting period is a subject",
          roles(P("What was due for the half-year ended 30 September 2019?")),
          [("30 September 2019", DateRole.SUBJECT_PERIOD)])
    check("a compliance deadline is a subject",
          roles(P("Must lenders comply by 31 March 2026?")),
          [("31 March 2026", DateRole.SUBJECT_PERIOD)])
    check("same expression, different job: 'by 2019' as a bound",
          roles(P("What had changed by 2019?")), [("2019", DateRole.BOUND)])
    check("a date printed with a reference",
          roles(P("Is RBI/2025-26/36 dated May 8, 2025 in force?")),
          [("May 8, 2025", DateRole.REFERENCE_DATE)])
    check("a date inside a reference is not read at all",
          roles(P("What does DOR.STR.REC.19/21.07.001/2025-26 say?")), [])
    check("a date inside a title is not read",
          roles(P("What does the Reserve Bank of India (Digital Lending) Directions, 2025 say?")), [])
    r = P("Under the circular of 2 September 2022, what was the rule in 2024?")
    check("multiple dates, not a comparison", (r.plan.intent, r.plan.compare, r.plan.as_of_window),
          (Intent.POINT_IN_TIME, None, (D(2024, 1, 1), D(2024, 12, 31))))
    check("'under the 2025 Directions' identifies a document",
          roles(P("What is the cooling-off period under the 2025 Directions?")),
          [("2025", DateRole.DOCUMENT_ISSUE)])
    r = P("How did the 2015 master circular differ from the 2022 one?")
    check("'the 2022 one' identifies a document; two such sides are not a date comparison",
          (roles(r), r.plan.compare, "comparison_documents_unresolved" in issues(r)),
          ([("2015", DateRole.DOCUMENT_ISSUE), ("2022", DateRole.DOCUMENT_ISSUE)], None, True))
    check("'the 2022 version' identifies an edition",
          roles(P("What did the rule say in the 2022 version?")), [("2022", DateRole.DOCUMENT_ISSUE)])
    check("lower-case 'may' before a year is the verb", roles(P("What may 2021 rules require?")), [])
    check("...but '15 may 2021' is a date", P("What applied on 15 may 2021?").plan.as_of, D(2021, 5, 15))
    r = P("What were the norms between April and June 2021?")
    check("two months sharing one year form a range",
          (r.plan.as_of_window, r.plan.date_granularity), ((D(2021, 4, 1), D(2021, 6, 30)), G.RANGE))
    check("a shared year across a year end is not guessed",
          issues(P("What were the norms from November to February 2022?")),
          ["unsupported_date_expression"])
    check("'go up' is change wording",
          P("How much did the LTV limit go up from 60% to 75% in 2020?").plan.intent, Intent.WHAT_CHANGED)
    r = P("What was the limit in 2014 and 2016?")
    check("two requested dates with no relation wording ask for clarification",
          (r.status, issues(r)), (ParseStatus.NEEDS_CLARIFICATION, ["multiple_as_of_dates"]))
    r = P("What was the limit 15 June 2016?")
    check("a lone date with no cue is read as the date, and the reading is disclosed",
          (r.plan.as_of, issues(r)), (D(2016, 6, 15), ["date_role_inferred"]))
    r = P("What was the limit 2016?")
    check("a bare four-digit number with no date word is not read as a year (it may be an amount)",
          (r.temporal, issues(r)), ((), ["past_tense_without_date"]))


def bounds_and_comparisons():
    print("\n=== bounds and comparisons ===")
    m = P("What has changed after March 2022?").temporal[0]
    check("'after' excludes the anchor month", (m.bound.start, m.bound.end, m.bound.inclusive),
          (D(2022, 4, 1), None, False))
    m = P("What had changed since March 2022?").temporal[0]      # C48: past perfect keeps the bound
    check("'since' includes the anchor month", (m.bound.start, m.bound.end, m.bound.inclusive),
          (D(2022, 3, 1), None, True))
    m = P("What changed before 15 June 2020?").temporal[0]
    check("'before' ends the day before", (m.bound.start, m.bound.end, m.bound.inclusive),
          (None, D(2020, 6, 14), False))
    m = P("What changed until 2020?").temporal[0]
    check("'until' runs through the anchor year", (m.bound.start, m.bound.end, m.bound.inclusive),
          (None, D(2020, 12, 31), True))
    # Was "What has changed since 2019?", then "What changed since 2019?": present perfect and
    # plain simple past now imply the present (C44 refined, C48), so the open-ended case is the
    # past perfect, which does not say how far it runs.
    c = P("What had changed since 2019?").plan.compare
    check("open-ended comparison keeps one side only",
          (c.from_period, c.to_date, c.to_period, c.open_ended), (qd.year(2019), None, None, True))
    r = P("What was the rule after 2020?")
    check("a bound with no comparison names no date to answer for",
          (r.plan.as_of, r.plan.as_of_window, issues(r)), (None, None, ["open_bound_without_comparison"]))
    c = P("What changed between 1 April 2020 and 2023?").plan.compare
    check("mixed precision sides keep their own precision",
          (c.from_date, c.from_period, c.to_period), (D(2020, 4, 1), None, qd.year(2023)))
    r = P("What changed from 2024 to 2019?")
    check("'from ... to' running backwards is not swapped", issues(r), ["date_range_reversed"])
    r = P("Compare 2024 with 2019.")
    check("a symmetric comparison written latest first is put in date order, and says so",
          (r.plan.compare.from_period, r.plan.compare.to_period, issues(r)),
          (qd.year(2019), qd.year(2024), ["comparison_reordered"]))
    r = P("What changed between 2021 and March 2021?")
    check("overlapping sides are not two dates to compare", issues(r), ["comparison_periods_overlap"])
    check("no comparison is reduced to one day",
          P("What changed between 2022 and 2025?").plan.as_of, None)


def references():
    print("\n=== references ===")
    r = P("What does Id=12848 say?")
    check("Id=12848", r.plan.named_documents, (12848,))
    check("'document 12179'", P("What does document 12179 say?").plan.named_documents, (12179,))
    for q in ("Is the limit Rs 12,848 crore?", "Is the limit 12848 per cent?",
              "What does RBI/2025-26/36 say about 12848 borrowers?", "Section 12848 of the Act",
              "What applied in 2025?", "What does para 12848 say?"):
        check(f"no document id in: {q}",
              [x for x in P(q).references if x.kind is ReferenceKind.DOCUMENT_ID], [])
    r = P("See NotificationUser.aspx?Id=455 and bs_viewcontent.aspx?Id=455")
    check("endpoint decides the document (CLAUDE.md section 5)",
          [(x.kind, x.document_ids) for x in r.references],
          [(ReferenceKind.DOCUMENT_ID, ()), (ReferenceKind.URL, (455,))])
    r = P("What does document 99999 say?")
    check("an id not in the corpus is kept but named nowhere",
          (r.plan.named_documents, issues(r)), ((), ["reference_not_in_corpus"]))
    r = P("Is DNBS(PD)CC.NO.344./03.02.001/2013-14 in force?")
    check("RBI's own typo in a reference still resolves (8173)", r.plan.named_documents, (8173,))
    raw = P("Is dor.str.rec.19 relevant?").references
    check("adversarial: a lower-case fragment is not a reference", raw, ())
    r = P("What does RBI/2025-26/36 say?")
    check("raw and normalised kept apart", (r.references[0].raw, r.references[0].normalised),
          ("RBI/2025-26/36", "RBI:2025/36"))
    idx = qr.default_index()
    shared = next(t for t, ids in idx.by_title.items() if len(ids) > 1)
    title = " ".join(shared)
    r = P(f"What does {title} say?")
    check("a title shared by several documents names none of them",
          (r.plan.named_documents, "title_ambiguous" in issues(r)), ((), True))
    check("a partial title is not resolved",
          P("What do the Digital Lending Directions say?").plan.named_documents, ())

    # every corpus reference resolves to its own document when written in a sentence
    import json as _j
    miss, n = [], 0
    for f in ("data/parsed/documents.jsonl", "data/parsed/live_documents.jsonl"):
        for line in pathlib.Path(f).open(encoding="utf-8"):
            d = _j.loads(line)
            for fld in ("dept_ref", "rbi_ref"):
                ref = d.get(fld)
                if not ref or (fld == "dept_ref" and qr.instrument_key(ref) is None):
                    continue
                n += 1
                found, _ = qr.extract_references(f"What does {ref} say?", idx)
                if not any(d["id"] in x.document_ids for x in found):
                    miss.append((d["id"], ref))
    check(f"all {n} corpus references are found and matched to their document", miss, [])


def provisions():
    print("\n=== provisions ===")
    r = P("What do paragraphs 5.3 and 9.3 of Id=12256 say?")
    check("a list of paragraphs", [(x.label, x.document_id) for x in r.provisions],
          [("5.3", 12256), ("9.3", 12256)])
    check("...named in the plan", [(p.document_id, p.para) for p in r.plan.named_paragraphs],
          [(12256, "5.3"), (12256, "9.3")])
    r = P("What does para 2C(a) of document 12567 say?")
    check("lettered paragraph", [x.label for x in r.provisions], ["2C(a)"])
    r = P("What does item I(f)(ii) of the Annex in document 12721 say?")
    check("item with roman and sub-items", [x.label for x in r.provisions], ["I(f)(ii)"])
    r = P("Compare para 6 of Id=12848 with Id=12382.")
    check("a provision with two documents is not attached",
          ([x.document_id for x in r.provisions], r.plan.named_paragraphs,
           "provision_document_ambiguous" in issues(r)), ([None], (), True))
    check("adversarial: 'Regulations 2016' gives no provision 2016",
          [x.label for x in P("What do the Regulations 2016 say?").provisions], [])
    check("adversarial: a percentage is not a provision",
          P("Is the ceiling 20 per cent of Tier 1 capital?").provisions, ())


def institutions():
    print("\n=== institution scope ===")
    def inst(q):
        return [(i.category.value, i.polarity.value, i.detail) for i in P(q).institutions]
    check("positive categories", inst("Do the rules apply to NBFCs and HFCs?"),
          [("nbfc", "positive", None), ("hfc", "positive", None)])
    check("excluded list carries through 'and'", inst("All NBFCs other than HFCs and CICs"),
          [("nbfc", "positive", None), ("hfc", "excluded", None), ("cic", "excluded", None)])
    check("contrast with 'than'", inst("Is the limit higher for NBFCs than for banks?"),
          [("nbfc", "positive", None), ("bank", "contrast", None)])
    check("'Reserve Bank of India' is not a bank category", inst("What did the Reserve Bank of India say?"), [])
    check("'non-banking' is not a bank", inst("non-banking financial companies"),
          [("nbfc", "positive", None)])
    check("NBFC sub-type kept", inst("Rules for NBFC-MFIs"), [("nbfc", "positive", "mfis")])
    check("adversarial: lower-case 'hfc' inside a word is not a category", inst("hfcl sells cables"), [])
    r = P("What are the rules for NBFCs except HFCs?")
    check("only positive categories are scope hints, and nothing is excluded from the plan",
          r.plan.entity_types, ("nbfc",))


def ui_and_snapshot():
    print("\n=== UI date and snapshot ===")
    r = P("What is the limit?", ui_date=D(2020, 1, 1))
    check("no text date: UI date used", (r.plan.date_source, r.plan.as_of, r.plan.intent),
          (DateSource.UI, D(2020, 1, 1), Intent.POINT_IN_TIME))
    r = P("What is the limit?", ui_date=SNAPSHOT_DATE)
    check("UI date on the snapshot is a current question", r.plan.intent, Intent.CURRENT)
    r = P("What was the limit?", ui_date=D(2020, 1, 1))
    check("past tense with a UI date uses it, with no clarification",
          (r.status, r.plan.as_of), (ParseStatus.OK, D(2020, 1, 1)))
    r = P("What was the limit in 2018?", ui_date=D(2018, 6, 1))
    check("UI date inside the text year: no conflict", r.ui_conflict, False)
    r = P("What was the limit in 2018?", ui_date=D(2019, 6, 1))
    check("UI date outside the text year: conflict, text wins",
          (r.ui_conflict, r.plan.as_of_window), (True, (D(2018, 1, 1), D(2018, 12, 31))))
    r = P("What had changed since 2019?", ui_date=D(2021, 1, 1))       # C48: was "What changed"
    check("UI date inside an open-ended side: no conflict", r.ui_conflict, False)
    r = P("What has changed since 2019?", ui_date=D(2021, 1, 1))
    check("UI date between 2019 and the implied present side: a conflict, as for two years",
          r.ui_conflict, True)
    r = P("What changed between 2019 and 2021?", ui_date=D(2020, 6, 1))
    check("UI date between two compared years: a conflict (it is neither side)", r.ui_conflict, True)
    r = P("Which circular replaced RBI/2022-23/111?", ui_date=D(2020, 6, 1))
    check("relationship ignores the UI date and says so",
          (r.plan.date_source, issues(r)), (DateSource.NONE, ["ui_date_not_applicable"]))
    r = P("What is the current rule?", reference_date=SNAPSHOT_DATE)
    check("current on the snapshot day: no limitation", r.date_limits, ())
    r = P("What is the current rule?", reference_date=D(2027, 2, 1))
    check("current after the snapshot: limited, still the snapshot",
          (r.plan.as_of, r.date_limits), (SNAPSHOT_DATE, (DateLimit.CURRENT_AFTER_SNAPSHOT,)))
    r = P("What is the rule on 1 October 2026?")
    check("after the snapshot, before the clock: not clamped, flagged",
          (r.plan.as_of, r.date_limits, r.unsupported_dates),
          (D(2026, 10, 1), (DateLimit.AFTER_SNAPSHOT,), (DateLimit.AFTER_SNAPSHOT,)))
    r = P("What is the rule on 1 October 2026?", reference_date=D(2026, 9, 20))
    check("the same date after the clock is future, not merely beyond the snapshot",
          r.date_limits, (DateLimit.FUTURE,))
    r = P("What applied in 2026?")
    check("a year straddling snapshot and clock is flagged on each side",
          set(r.date_limits), {DateLimit.PARTLY_FUTURE, DateLimit.PARTLY_AFTER_SNAPSHOT,
                               DateLimit.SNAPSHOT_GAP})
    r = P("What applied on 1 January 1990?")
    check("before the corpus", r.date_limits, (DateLimit.BEFORE_CORPUS,))
    check("today and now are the snapshot, not the clock",
          P("What is the rule today?", reference_date=D(2030, 1, 1)).plan.as_of, SNAPSHOT_DATE)


def malformed():
    print("\n=== malformed input ===")
    for q in ("", "   ", None, 42, "????", "x" * 5000, "What is\x00 this"):
        r = parse(q, reference_date=REF)
        check(f"invalid: {q!r:.20}", (r.status, r.plan, issues(r)),
              (ParseStatus.INVALID_INPUT, None, ["invalid_input"]))
    refused("no reference date: the parser has no clock", lambda: parse("x y", reference_date=None),
            "reference_date is required")
    refused("a datetime is not a date", lambda: parse("What applies?", reference_date=REF,
                                                       ui_date=__import__("datetime").datetime(2020, 1, 1)),
            "datetime.date")


def segmentation():
    print("\n=== segmentation ===")
    p = qd.year(2022)
    check("no change inside: one segment", qd.segment_period(p, [D(2021, 5, 1), D(2023, 1, 1)]),
          ((D(2022, 1, 1), D(2022, 12, 31)),))
    check("a change on 1 Oct splits the year",
          qd.segment_period(p, [D(2022, 10, 1)]),
          ((D(2022, 1, 1), D(2022, 9, 30)), (D(2022, 10, 1), D(2022, 12, 31))))
    check("a change on the first day does not split", qd.segment_period(p, [D(2022, 1, 1)]),
          ((D(2022, 1, 1), D(2022, 12, 31)),))
    r = P("What changed between 2021 and 2022?", change_dates=[D(2022, 4, 1)])
    check("comparison sides are segmented separately",
          [(s.role, s.split) for s in r.segmentation],
          [(DateRole.COMPARE_FROM, False), (DateRole.COMPARE_TO, True)])
    check("a single day has nothing to segment",
          P("What applied on 1 May 2022?", change_dates=[D(2022, 5, 1)]).segmentation, ())
    real = load_change_dates()
    r = P("What were the NBFC rules in 2022?", change_dates=real)
    check("on the real collection, 2022 splits where the eligible set changes",
          r.segmentation[0].split, True)
    check("...including 1 October 2022 (12179's framework)",
          any(a == D(2022, 10, 1) for a, _ in r.segmentation[0].segments), True)


def contracts_checks():
    print("\n=== contract records ===")
    from src.retrieve import eligibility
    check("FIRST_ROUND_DATE equals the eligibility engine's", FIRST_ROUND_DATE, eligibility.FIRST_ROUND)
    first = min(json.loads(l)["effective_from"] or "9999"
                for l in pathlib.Path("data/parsed/chunks.jsonl").open(encoding="utf-8"))
    check("CORPUS_START is the earliest chunk start", CORPUS_START.isoformat(), first)
    refused("a month that is not whole", lambda: Period(D(2021, 3, 1), D(2021, 3, 30), G.MONTH),
            "not a complete month")
    refused("a 'year' that is one day", lambda: Period(D(2021, 1, 1), D(2021, 1, 1), G.YEAR),
            "not a complete year")
    refused("a financial year starting in January",
            lambda: Period(D(2021, 1, 1), D(2021, 12, 31), G.FINANCIAL_YEAR), "not a complete")
    refused("a backwards period", lambda: Period(D(2021, 3, 1), D(2021, 2, 1), G.RANGE), "backwards")
    refused("a 'since' that fills in an end",
            lambda: Bound(BoundOperator.SINCE, qd.year(2019), D(2019, 1, 1), SNAPSHOT_DATE), "gives")
    refused("a 'before' that includes its anchor",
            lambda: Bound(BoundOperator.BEFORE, qd.year(2019), None, D(2019, 12, 31)), "gives")
    refused("a comparison side as both a day and a period",
            lambda: Comparison(CompareAnchor.DATES, from_date=D(2019, 1, 1), from_period=qd.year(2019),
                               to_date=D(2021, 1, 1)), "not both")
    refused("an open-ended comparison with both sides",
            lambda: Comparison(CompareAnchor.DATES, from_period=qd.year(2019),
                               to_period=qd.year(2021), open_ended=True), "exactly one side")
    refused("overlapping periods", lambda: Comparison(
        CompareAnchor.DATES, from_period=qd.year(2021), to_period=qd.month(2021, 3)), "no overlap")
    check("existing S0 form still accepted: two days",
          Comparison(CompareAnchor.DATES, from_date=D(2019, 1, 1), to_date=SNAPSHOT_DATE).has_dates, True)
    p = P("What changed between 2022 and 2025?")
    check("a plan with period sides passes QueryPlan validation", p.plan.date_source,
          DateSource.EXPLICIT_TEXT)
    refused("ParsedQuery: ok with a blocking issue", lambda: ParsedQuery(**{
        **{f: getattr(P("What was the rule on 03/04/2021?"), f)
           for f in ParsedQuery.__dataclass_fields__}, "status": ParseStatus.OK}), "blocking")


def hygiene():
    print("\n=== determinism, round trip, hygiene ===")
    qs = [json.loads(l)["question"] for l in pathlib.Path("data/eval/dev_phrasings.jsonl").open(encoding="utf-8")]
    a = [parse(q, reference_date=REF).to_dict() for q in qs]
    b = [parse(q, reference_date=REF).to_dict() for q in qs]
    check("same input, same output (44 dev questions, twice)", a == b, True)
    rt = [ParsedQuery.from_dict(json.loads(json.dumps(x))).to_dict() for x in a]
    check("JSON round trip is lossless", rt == a, True)
    check("the question is never altered, and is the search text",
          [x["question"] for x in a if x["status"] != "invalid_input"],
          [q for q, x in zip(qs, a) if x["status"] != "invalid_input"])
    r = P("What changed for RBI/2025-26/36 para 6 in 2025?")
    check("search text keeps dates, numbers and references", r.search_text,
          "What changed for RBI/2025-26/36 para 6 in 2025?")
    banned_calls = {"today", "now", "utcnow", "time"}
    banned_mods = {"requests", "urllib", "http", "socket", "ollama", "transformers",
                   "sentence_transformers", "torch", "openai", "anthropic", "qdrant_client"}
    found = []
    for f in ("query_parser.py", "query_dates.py", "query_refs.py"):
        tree = ast.parse(pathlib.Path("src/retrieve", f).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr in banned_calls and isinstance(
                    node.value, ast.Name) and node.value.id in ("date", "datetime", "time"):
                found.append(f"{f}: {node.value.id}.{node.attr}")
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [n.name for n in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                found += [f"{f}: import {n}" for n in names if n.split(".")[0] in banned_mods]
    check("no clock, model or network in the parser modules", found, [])



# ---------------------------------------------------------------------------------------------
# 4. S3 final review: targeted regressions for each approved decision
# ---------------------------------------------------------------------------------------------

def review_contract():
    print("\n=== review 1: the downstream contract loses nothing ===")
    r = P("What applied on 03/04/2022?")
    check("a clarification has a plan with no date at all",
          (r.status, r.plan.date_source, r.plan.as_of, r.plan.as_of_window, r.plan.compare),
          (ParseStatus.NEEDS_CLARIFICATION, DateSource.NONE, None, None, None))
    refused("...and retrieval_plan() refuses it", r.retrieval_plan, "not retrievable")
    check("...the plan says it needs clarification by itself", r.plan.needs_clarification, True)
    r = P("What was the rule on 1 April 2022 and on 03/04/2022?")
    check("a valid date beside a blocking one does not reach the plan",
          (r.status, r.plan.date_source, r.plan.as_of), (ParseStatus.NEEDS_CLARIFICATION,
                                                          DateSource.NONE, None))
    check("...but stays in the mentions", [m.text for m in r.temporal if m.period], ["1 April 2022"])
    check("...and the basis says it was read and not used", r.date_basis.startswith(
        "none: needs clarification; read but not used"), True)
    r = P("Which circular replaced RBI/2023-24/41 and what changed?")
    refused("an intent conflict has no plan to retrieve", r.retrieval_plan, "not retrievable")
    refused("invalid input has no plan to retrieve", P("   ").retrieval_plan, "not retrievable")
    r = P("What was the LTV ratio on 1 November 2026?")
    check("an unsupported requested date stays in the plan, with its limit",
          (r.retrieval_plan().as_of, r.plan.date_limits, r.plan.unsupported_dates),
          (D(2026, 11, 1), (DateLimit.AFTER_SNAPSHOT,), (DateLimit.AFTER_SNAPSHOT,)))
    r = P("What is the current CRAR?", ui_date=D(2023, 6, 1))
    check("a UI conflict travels in the plan", r.plan.plan_issues, ("ui_date_conflict",))
    check("the current-after-snapshot limit travels in the plan", r.plan.date_limits,
          (DateLimit.CURRENT_AFTER_SNAPSHOT,))
    r = P("What is the limit on 1 April 2022 for gold loans?")
    check("an ok parse hands its plan to retrieval", r.retrieval_plan() is r.plan, True)
    r = P("What does 1 April 2022 say for gold loans")
    check("an inferred date role travels in the plan", "date_role_inferred" in r.plan.plan_issues, True)

    cur = dict(intent=Intent.CURRENT, date_source=DateSource.DEFAULT_SNAPSHOT,
               as_of=SNAPSHOT_DATE, date_granularity=G.DAY)
    refused("a plan with a blocking issue and a date", lambda: QueryPlan(
        **cur, plan_issues=("ambiguous_numeric_date",)), "carries no date")
    refused("a point-in-time plan with no date and nothing blocking", lambda: QueryPlan(
        intent=Intent.POINT_IN_TIME, date_source=DateSource.NONE), "must carry its date")
    refused("an unknown plan issue", lambda: QueryPlan(**cur, plan_issues=("made_up",)),
            "unknown plan issue")
    refused("snapshot_bound without the requested day's limit", lambda: QueryPlan(
        intent=Intent.CURRENT, date_source=DateSource.SNAPSHOT_BOUND, as_of=SNAPSHOT_DATE,
        date_granularity=G.DAY), "after_snapshot or future")
    refused("snapshot_bound on another day", lambda: QueryPlan(
        intent=Intent.CURRENT, date_source=DateSource.SNAPSHOT_BOUND, as_of=D(2026, 12, 23),
        date_granularity=G.DAY, date_limits=(DateLimit.AFTER_SNAPSHOT,)), "answered at")
    refused("an implied present side that is not the snapshot", lambda: Comparison(
        anchor=CompareAnchor.DATES, from_period=qd.year(2019), to_date=D(2026, 12, 23),
        to_implied_present=True), "implied present side")
    refused("an implied present side not disclosed in the plan", lambda: QueryPlan(
        intent=Intent.WHAT_CHANGED, date_source=DateSource.EXPLICIT_TEXT,
        compare=Comparison(anchor=CompareAnchor.DATES, from_period=qd.year(2019),
                           to_date=SNAPSHOT_DATE, to_implied_present=True)), "disclosed")
    good = P("What is the current CRAR?")
    refused("a parse whose plan drops its date limits", lambda: ParsedQuery.from_dict(
        {**good.to_dict(), "plan": {**good.plan.to_dict(), "date_limits": []}}), "same date limits")
    refused("a requested date that cannot be read is never an as-of mention", lambda: TemporalMention(
        text="03/04/2022", span=(0, 10), role=DateRole.AS_OF, problem=Issue.AMBIGUOUS_NUMERIC_DATE),
        "cannot carry a problem")
    check("an unreadable reference date keeps its role, with no period", TemporalMention(
        text="03/04/2022", span=(0, 10), role=DateRole.REFERENCE_DATE,
        problem=Issue.AMBIGUOUS_NUMERIC_DATE).period, None)


def review_since():
    print("\n=== review 2: present-oriented 'since' (C44 refined) ===")
    for q, side in (("What has changed since 2019?", qd.year(2019)),
                    ("How have the digital lending rules changed since 2022?", qd.year(2022)),
                    ("How have capital requirements changed since April 2021?", qd.month(2021, 4))):
        r = P(q)
        c = r.plan.compare
        check(f"implied present: {q}",
              (r.status, c.from_period, c.to_date, c.to_implied_present, c.open_ended,
               issues(r), r.plan.date_limits),
              (ParseStatus.OK, side, SNAPSHOT_DATE, True, False, ["implied_present_endpoint"],
               (DateLimit.CURRENT_AFTER_SNAPSHOT,)))
        check(f"...the start keeps its precision and the end is never called explicit: {q}",
              ("implied" in r.date_basis and "not supplied by the user" in r.date_basis,
               [m.role for m in r.temporal]), (True, [DateRole.COMPARE_FROM]))
    r = P("What has changed since 2019?", reference_date=SNAPSHOT_DATE)
    check("read on the snapshot day, no post-snapshot limitation", r.plan.date_limits, ())
    r = P("What has changed since 1 September 2026?")
    check("a day side in the snapshot gap is kept and flagged",
          (r.plan.compare.from_date, sorted(l.value for l in r.date_limits)),
          (D(2026, 9, 1), ["current_after_snapshot", "snapshot_gap"]))
    r = P("Compare the 2019 rules with")
    check("'Compare the 2019 rules with...' asks for the other side",
          (r.status, r.plan.compare, issues(r)),
          (ParseStatus.NEEDS_CLARIFICATION, None, ["comparison_endpoint_missing"]))
    r = P("Compare the rules since 2019 with")
    check("two-sided wording with a 'since' side is not given an implied end",
          (r.status, r.plan.compare, issues(r)),
          (ParseStatus.NEEDS_CLARIFICATION, None, ["comparison_endpoint_missing"]))
    r = P("What regulations were introduced after 2019?")
    m = r.temporal[0]
    check("'introduced after 2019' is one-sided, not a comparison",
          (r.plan.intent is Intent.WHAT_CHANGED, r.plan.compare, m.role, m.bound.start, m.bound.end),
          (False, None, DateRole.BOUND, D(2020, 1, 1), None))
    for q in ("What had changed since 2019?", "What did change since 2019?",
              "What has changed from 2019?", "What has changed since 2026?"):
        c = P(q).plan.compare
        check(f"not enough to imply the present, stays open ended: {q}",
              (c.open_ended, c.to_date, c.to_implied_present), (True, None, False))


def review_present():
    print("\n=== review 3: current, today, future and snapshot ===")
    r = P("What are the current KYC rules?")
    check("A. 'current' uses the snapshot with the limitation",
          (r.plan.intent, r.plan.date_source, r.plan.as_of, r.plan.date_limits),
          (Intent.CURRENT, DateSource.DEFAULT_SNAPSHOT, SNAPSHOT_DATE,
           (DateLimit.CURRENT_AFTER_SNAPSHOT,)))
    r = P("What are the KYC rules today?")
    m = r.temporal[0]
    check("B. 'today' is the reference day, requested",
          (m.text, m.role, m.period, m.limits), ("today", DateRole.AS_OF, qd.day(REF),
                                                  (DateLimit.AFTER_SNAPSHOT,)))
    check("B. ...answered at the snapshot only as snapshot_bound, flagged unsupported",
          (r.plan.intent, r.plan.date_source, r.plan.as_of, r.plan.unsupported_dates),
          (Intent.CURRENT, DateSource.SNAPSHOT_BOUND, SNAPSHOT_DATE, (DateLimit.AFTER_SNAPSHOT,)))
    check("B. ...and the basis says it is not verified for the day",
          "not verified for 2026-12-23" in r.date_basis, True)
    r = P("What are the KYC rules as on date?")
    check("B. 'as on date' is today", r.plan.date_source, DateSource.SNAPSHOT_BOUND)
    r = P("What are the KYC rules today?", reference_date=SNAPSHOT_DATE)
    check("B. 'today' on the snapshot day is the snapshot, from the text",
          (r.plan.date_source, r.plan.as_of, r.plan.date_limits),
          (DateSource.EXPLICIT_TEXT, SNAPSHOT_DATE, ()))
    r = P("What are the KYC rules today?", reference_date=D(2026, 5, 1))
    check("B. 'today' before the snapshot is a point in time, in the gap",
          (r.plan.intent, r.plan.as_of, r.plan.date_limits),
          (Intent.POINT_IN_TIME, D(2026, 5, 1), (DateLimit.SNAPSHOT_GAP,)))
    r = P("What are the KYC rules now?")
    check("'now' stays current", (r.plan.date_source, r.plan.date_limits),
          (DateSource.DEFAULT_SNAPSHOT, (DateLimit.CURRENT_AFTER_SNAPSHOT,)))
    r = P("What was the LTV ratio on 1 November 2026?")
    check("C. 1 November 2026 kept, unsupported, not substituted",
          (r.plan.as_of, r.plan.date_source, r.plan.unsupported_dates),
          (D(2026, 11, 1), DateSource.EXPLICIT_TEXT, (DateLimit.AFTER_SNAPSHOT,)))
    r = P("What will the LTV ratio be on 1 January 2027?")
    check("D. 1 January 2027 kept, future and unsupported",
          (r.plan.as_of, r.plan.unsupported_dates), (D(2027, 1, 1), (DateLimit.FUTURE,)))
    r = P("What were the rules in 2026?")
    check("E. a period crossing the snapshot is kept whole, its later part flagged",
          (r.plan.as_of_window, sorted(l.value for l in r.date_limits)),
          ((D(2026, 1, 1), D(2026, 12, 31)),
           ["partly_after_snapshot", "partly_future", "snapshot_gap"]))
    r = P("What was the rule on 1 March 2026?")
    check("the snapshot gap warning stays", r.plan.date_limits, (DateLimit.SNAPSHOT_GAP,))
    # C48: a "today" side read after the snapshot follows the standalone "today" policy. It was
    # the reference day (REF) as the plan's to_date; it is now retrieved at the snapshot, with
    # the requested day kept apart and its after_snapshot limit attached.
    r = P("How have the rules changed between 2019 and today?")
    check("'today' as a comparison side is snapshot-bound, the requested day kept, flagged",
          (r.plan.compare.to_date, r.plan.compare.to_snapshot_bound,
           r.plan.compare.to_requested_date, r.plan.compare.to_implied_present,
           DateLimit.AFTER_SNAPSHOT in r.date_limits), (SNAPSHOT_DATE, True, REF, False, True))
    r = P("How does the LTV rule today differ from 2021?")
    check("'today ... differ from 2021' compares 2021 with the snapshot, requested day kept",
          (r.plan.compare.from_period, r.plan.compare.to_date, r.plan.compare.to_requested_date),
          (qd.year(2021), SNAPSHOT_DATE, REF))


def review_ui():
    print("\n=== review 4: a historical UI date ===")
    r = P("What was the cooling-off period?", ui_date=D(2023, 6, 1))
    check("past tense with a UI date is historical on the UI date",
          (r.status, r.plan.intent, r.plan.date_source, r.plan.as_of),
          (ParseStatus.OK, Intent.POINT_IN_TIME, DateSource.UI, D(2023, 6, 1)))
    r = P("What was the cooling-off period?")
    check("...without a UI date it asks when",
          (r.status, issues(r)), (ParseStatus.NEEDS_CLARIFICATION, ["past_tense_without_date"]))
    r = P("What is the current cooling-off period?", ui_date=D(2023, 6, 1))
    check("explicit current wording wins over a historical UI date, and the conflict is kept",
          (r.plan.intent, r.plan.as_of, r.ui_conflict, issues(r)),
          (Intent.CURRENT, SNAPSHOT_DATE, True, ["ui_date_conflict"]))


def review_refs():
    print("\n=== review 5: references in any case ===")
    idx = qr.default_index()
    r = P("What does dor.str.rec.19/21.07.001/2025-26 say?")
    ref = r.references[0]
    check("a lower-case department reference resolves, raw kept as typed",
          (ref.kind, ref.raw, ref.normalised, ref.document_ids),
          (ReferenceKind.DEPARTMENT_REFERENCE, "dor.str.rec.19/21.07.001/2025-26",
           "C:DOR/19/21.7.1/2025", (12848,)))
    check("...and the year inside it is not read as a date", r.temporal, ())
    r = P("Is circular no. dor.str.rec.19/21.07.001/2025-26 still in force?")
    check("a word in front ('no.') does not hide the reference",
          [x.raw for x in r.references], ["dor.str.rec.19/21.07.001/2025-26"])
    r = P("What does dbod.bp.bc.no.6/21.04.172/2013-14 require?")
    check("a lower-case reference that names two documents stays ambiguous",
          (r.references[0].document_ids, r.plan.named_documents, issues(r)),
          ((8115, 8994), (), ["reference_ambiguous"]))
    r = P("What does Notification dfc.117/dg(spt)/98 say?")
    check("a lower-case notification number is found, with its key",
          [(x.kind, x.normalised) for x in r.references],
          [(ReferenceKind.NOTIFICATION_REFERENCE, "N:117/DGSPT/1998")])
    check("an ordinary word before the numbers is not a department code",
          P("What did the 19/21.07.001/2025-26 change?").references, ())
    r = P("What does dor.str.rec.19/21.07.001/2025-26 dated May 8, 2025 say?")
    check("a reference's date keeps the reference_date role",
          [(m.text, m.role) for m in r.temporal], [("May 8, 2025", DateRole.REFERENCE_DATE)])
    r = P("Is 12.5 per cent in 2019 the limit under dor.str.rec.19/21.07.001/2025-26?")
    check("percentages and years are not references or ids",
          ([x.raw for x in r.references], r.plan.named_documents),
          (["dor.str.rec.19/21.07.001/2025-26"], (12848,)))
    r = P("What is at notificationuser.aspx?id=12848 and bs_viewcontent.aspx?id=456?")
    check("lower-case page addresses keep the endpoint in their identity",
          [(x.kind, x.document_ids) for x in r.references],
          [(ReferenceKind.DOCUMENT_ID, (12848,)), (ReferenceKind.URL, (456,))])
    miss, n = [], 0
    for f in ("data/parsed/documents.jsonl", "data/parsed/live_documents.jsonl"):
        for line in pathlib.Path(f).open(encoding="utf-8"):
            d = json.loads(line)
            for fld in ("dept_ref", "rbi_ref"):
                ref = d.get(fld)
                if not ref or (fld == "dept_ref" and qr.instrument_key(ref) is None):
                    continue
                n += 1
                up, _ = qr.extract_references(f"What does {ref} say?", idx)
                lo, _ = qr.extract_references(f"what does {ref.lower()} say?", idx)
                if ([(x.kind, x.normalised, x.document_ids) for x in up]
                        != [(x.kind, x.normalised, x.document_ids) for x in lo]):
                    miss.append((d["id"], ref))
    check(f"all {n} corpus references give the same identity and documents in lower case",
          miss, [])


def review_numeric():
    print("\n=== review 6: numeric user dates ===")
    for text, want in (("25/04/2022", D(2022, 4, 25)), ("2022-04-03", D(2022, 4, 3)),
                       ("3 April 2022", D(2022, 4, 3)), ("04/13/2022", D(2022, 4, 13)),
                       ("04.04.2022", D(2022, 4, 4))):
        r = P(f"What applied on {text}?")
        check(f"unambiguous: {text}", (r.status, r.plan.as_of), (ParseStatus.OK, want))
    for text in ("03/04/2022", "03-04-2022", "03.04.2022"):
        r = P(f"What applied on {text}?")
        check(f"ambiguous, asks: {text}", (r.status, r.plan.as_of, issues(r)),
              (ParseStatus.NEEDS_CLARIFICATION, None, ["ambiguous_numeric_date"]))
    r = P("Under circular DOR.STR.REC.19/21.07.001/2025-26 dated 03.04.2022, what is the limit?")
    m = r.temporal[0]
    check("an ambiguous date printed with a reference keeps its role and does not block",
          (r.status, m.role, m.period, m.problem, issues(r)),
          (ParseStatus.OK, DateRole.REFERENCE_DATE, None, Issue.AMBIGUOUS_NUMERIC_DATE,
           ["non_requested_date_unresolved"]))
    r = P("What does the circular dated 03.04.2022 say about gold loans?")
    check("...and so does one that identifies a document",
          (r.status, r.temporal[0].role), (ParseStatus.OK, DateRole.DOCUMENT_ISSUE))
    r = P("What was due for the quarter ended 03/04/2022?", ui_date=D(2022, 6, 1))
    check("...and one that is the rule's subject",
          (r.status, r.temporal[0].role, r.plan.as_of),
          (ParseStatus.OK, DateRole.SUBJECT_PERIOD, D(2022, 6, 1)))
    r = P("What changed between 03/04/2022 and 2024?")
    check("an ambiguous comparison side blocks", (r.status, r.plan.compare),
          (ParseStatus.NEEDS_CLARIFICATION, None))
    from src.parse.extract_html import parse_date
    # src/graph/extract_relations.py reads annex-table dates with parse_date(..., dayfirst=True)
    check("RBI's annex-table dates are still read day first (source convention unchanged)",
          parse_date("02.09.2022", dayfirst=True), "2022-09-02")


def review_links():
    print("\n=== review 7: replacement, RBI's own statement, a link ===")
    for q in ("Which circular replaced the Guidelines on Digital Lending?",
              "Was RBI/2023-24/41 replaced by another circular?",
              "What superseded RBI/2023-24/41?",
              "RBI/2023-24/41 was superseded by which circular?"):
        r = P(q)
        check(f"identifying a replacement sets neither flag: {q}",
              (r.plan.intent, r.plan.wants_official_link, r.plan.wants_source_link),
              (Intent.RELATIONSHIP, False, False))
    for q in ("Did RBI officially name the replacement for RBI/2023-24/41?",
              "According to RBI, which circular replaced RBI/2023-24/41?",
              "Was the replacement of RBI/2023-24/41 explicitly stated?",
              "Did the RBI document which circular replaced RBI/2023-24/41?",
              "Is RBI/2023-24/41 on the withdrawal list?"):
        r = P(q)
        check(f"asking whether RBI documented it: {q}",
              (r.plan.wants_official_link, r.plan.wants_source_link), (True, False))
    for q in ("Give me the link to the circular that replaced RBI/2023-24/41",
              "Where can I find the official source for RBI/2023-24/41?",
              "What is the URL of the Digital Lending Directions?"):
        r = P(q)
        check(f"asking for a link: {q}",
              (r.plan.wants_official_link, r.plan.wants_source_link), (False, True))
    check("'linked to' is not a link request",
          P("Is the gold loan rate linked to the repo rate?").plan.wants_source_link, False)


def corrections_s5():
    """C48: the targeted S3 corrections made at the start of S5 (2026-12-23)."""
    print("\n=== C48: S3 corrections at the start of S5 ===")
    # A. Simple-past "since" implies the present, like the present perfect.
    for q in ("What changed since 2019?", "What has changed since 2019?",
              "What changed for NBFCs since April 2021?"):
        r = P(q)
        c = r.plan.compare
        check(f"A. implied present, full starting period kept: {q}",
              (r.status, c.open_ended, c.to_date, c.to_implied_present, c.to_snapshot_bound,
               c.from_period.granularity, issues(r), r.plan.date_limits),
              (ParseStatus.OK, False, SNAPSHOT_DATE, True, False,
               (G.MONTH if "April" in q else G.YEAR), ["implied_present_endpoint"],
               (DateLimit.CURRENT_AFTER_SNAPSHOT,)))
        check(f"A. ...never described as user-supplied: {q}",
              "not supplied by the user" in r.date_basis, True)
    r = P("What changed since 2019?", reference_date=SNAPSHOT_DATE)
    check("A. read on the snapshot day, no limitation", r.plan.date_limits, ())
    for q in ("What had changed since 2019?", "What did change since 2019?"):
        r = P(q)
        check(f"A. past perfect / emphatic past keeps the later side unresolved: {q}",
              (r.plan.compare.open_ended, r.plan.compare.to_date, issues(r)),
              (True, None, ["open_ended_comparison"]))
    r = P("What changed since 2019 until 2022?")
    check("A. a second written endpoint is not overridden by the implied present",
          r.plan.compare is None or not r.plan.compare.to_implied_present, True)

    # B. Present-oriented comparison endpoints.
    for q in ("Compare the 2019 rules with the current rules",
              "Compare the 2019 rules with the current requirements.",
              "How do the current requirements differ from 2019?",
              "What is the difference between the rules in 2019 and now?"):
        r = P(q)
        c = r.plan.compare
        check(f"B. current side is the snapshot, as for a standalone current question: {q}",
              (r.status, c.from_period, c.to_date, c.to_snapshot_bound, c.to_implied_present,
               r.plan.date_limits),
              (ParseStatus.OK, qd.year(2019), SNAPSHOT_DATE, False, False,
               (DateLimit.CURRENT_AFTER_SNAPSHOT,)))
    r = P("Compare the 2019 rules with today's rules")
    c = r.plan.compare
    check("B. 'today' side: retrieved at the snapshot, requested day kept, unsupported flagged",
          (c.to_date, c.to_snapshot_bound, c.to_requested_date, r.plan.unsupported_dates,
           [(m.text, m.role, m.period) for m in r.temporal if m.role is DateRole.COMPARE_TO]),
          (SNAPSHOT_DATE, True, REF, (DateLimit.AFTER_SNAPSHOT,),
           [("today's", DateRole.COMPARE_TO, qd.day(REF))]))
    check("B. ...and the basis says the snapshot does not verify the requested day",
          "not verified for 2026-12-23" in r.date_basis, True)
    r = P("Compare the 2019 rules with today's rules", reference_date=SNAPSHOT_DATE)
    check("B. 'today' on the snapshot day is the snapshot itself, not bound",
          (r.plan.compare.to_date, r.plan.compare.to_snapshot_bound, r.plan.date_limits),
          (SNAPSHOT_DATE, False, ()))
    r = P("Compare the rules in 2019 with the rules on 1 December 2026")
    c = r.plan.compare
    check("B. an explicit calendar date after the snapshot stays as written and unsupported",
          (c.to_date, c.to_snapshot_bound, c.to_requested_date, r.plan.unsupported_dates),
          (D(2026, 12, 1), False, None, (DateLimit.AFTER_SNAPSHOT,)))
    r = P("Compare the rules on current accounts in 2019 with 2023")
    check("B. 'current accounts' is not a comparison side",
          (r.plan.compare.from_period, r.plan.compare.to_period,
           [m.text for m in r.temporal]), (qd.year(2019), qd.year(2023), ["2019", "2023"]))
    for q in ("Compare the 2019 rules on current assets with",
              "Compare the 2019 rules on current liabilities with"):
        r = P(q)
        check(f"B. a financial term does not supply the missing side: {q}",
              (r.status, issues(r)), (ParseStatus.NEEDS_CLARIFICATION, ["comparison_endpoint_missing"]))
    r = P("What are the rules for current accounts?", ui_date=D(2023, 6, 1))
    check("B. 'current accounts' is not current wording: the UI date applies, no conflict",
          (r.plan.intent, r.plan.date_source, r.plan.as_of, r.ui_conflict),
          (Intent.POINT_IN_TIME, DateSource.UI, D(2023, 6, 1), False))
    r = P("What is the current ratio requirement?", ui_date=D(2023, 6, 1))
    check("B. 'current ratio' is a financial term", (r.plan.as_of, r.ui_conflict), (D(2023, 6, 1), False))
    r = P("What is the current LTV?", ui_date=D(2023, 6, 1))
    check("B. ...while 'current LTV' still asks for the current rule and records the conflict",
          (r.plan.intent, r.plan.as_of, r.ui_conflict), (Intent.CURRENT, SNAPSHOT_DATE, True))
    r = P("What are the current rules for gold loans?")
    check("B. a rule question's 'current rules' is not turned into a comparison side",
          (r.plan.intent, r.plan.compare, [m.role for m in r.temporal]), (Intent.CURRENT, None, []))
    refused("B. contract: a snapshot-bound side needs the requested day",
            lambda: Comparison(anchor=CompareAnchor.DATES, from_period=qd.year(2019),
                               to_date=SNAPSHOT_DATE, to_snapshot_bound=True), "requested day")
    refused("B. contract: a snapshot-bound side is the snapshot day",
            lambda: Comparison(anchor=CompareAnchor.DATES, from_period=qd.year(2019),
                               to_date=REF, to_snapshot_bound=True, to_requested_date=REF),
            "snapshot day")
    refused("B. contract: the requested day belongs to a bound side only",
            lambda: Comparison(anchor=CompareAnchor.DATES, from_period=qd.year(2019),
                               to_date=SNAPSHOT_DATE, to_requested_date=REF), "snapshot-bound side only")
    refused("B. contract: a plan with a snapshot-bound side carries the requested day's limit",
            lambda: QueryPlan(intent=Intent.WHAT_CHANGED, date_source=DateSource.EXPLICIT_TEXT,
                              compare=Comparison(anchor=CompareAnchor.DATES,
                                                 from_period=qd.year(2019), to_date=SNAPSHOT_DATE,
                                                 to_snapshot_bound=True, to_requested_date=REF)),
            "after_snapshot or future limit")
    r = P("Compare the 2019 rules with today's rules")
    check("B. JSON round trip keeps the bound side", ParsedQuery.from_dict(
        json.loads(json.dumps(r.to_dict()))) == r, True)

    # C. Ambiguous dates beside references stay unresolved; no document is chosen.
    r = P("What does DBOD.BP.BC.No.6/21.04.172/2013-14 dated 01.07.2013 say?")
    check("C. ambiguous reference: both candidates kept, none named, the date left unread",
          (r.status, r.plan.named_documents, r.references[0].document_ids,
           [(m.role, m.period, m.problem) for m in r.temporal], issues(r)),
          (ParseStatus.OK, (), (8115, 8994),
           [(DateRole.REFERENCE_DATE, None, Issue.AMBIGUOUS_NUMERIC_DATE)],
           ["non_requested_date_unresolved", "reference_ambiguous"]))
    r = P("What does DBOD.BP.BC.No.6/21.04.172/2013-14 dated July 1, 2013 say?")
    check("C. even a readable date does not pick one of two matching documents",
          (r.plan.named_documents, issues(r)), ((), ["reference_ambiguous"]))
    r = P("What does DOR.STR.REC.19/21.07.001/2025-26 dated 05.08.2025 require?")
    check("C. a unique reference resolves; its ambiguous date stays unread and does not block",
          (r.status, r.plan.named_documents, issues(r)),
          (ParseStatus.OK, (12848,), ["non_requested_date_unresolved"]))

    # D. Issue-date listing stays unsupported: no new intent or issue-date field.
    r = P("Which circulars were issued in 2019?")
    check("D. 'which circulars were issued in 2019' is not a retrieval intent",
          (r.status, r.plan.intent in tuple(Intent), r.plan.as_of, r.plan.as_of_window,
           [m.role for m in r.temporal]),
          (ParseStatus.NEEDS_CLARIFICATION, True, None, None, [DateRole.DOCUMENT_ISSUE]))
    check("D. the intent vocabulary is unchanged", sorted(i.value for i in Intent),
          ["current", "point_in_time", "relationship", "what_changed"])


def main():
    dev_set()
    intents()
    dates()
    roles_checks()
    bounds_and_comparisons()
    references()
    provisions()
    institutions()
    ui_and_snapshot()
    malformed()
    segmentation()
    contracts_checks()
    hygiene()
    review_contract()
    review_since()
    review_present()
    review_ui()
    review_refs()
    review_numeric()
    review_links()
    corrections_s5()
    print(f"\n{PASSED[0]} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED:\n  " + "\n  ".join(FAILED))
        sys.exit(1)


if __name__ == "__main__":
    main()
