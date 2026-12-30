"""Build data/parsed/temporary_validity_v2.jsonl: the temporary-validity register after the independent review (S9).

Revision 1 (`build_temporary_validity.py`, frozen) stays as it is and is read here. This revision adds what the review of 29 December
2026 established (`data/notes/temporal_review/independent/`), and keeps two things apart that revision 1 could not:

| `applied` | what it is | effect on eligibility |
|---|---|---|
| `chunk_end`, `provision_unit` | **a confirmed end**: the source gives the last day, or names the financial year that it closes | not eligible from the first day after |
| `qualified` | the passage is limited in time, and an end that could be enforced is **not** established, or the passage tells its own end and its successor together | **none**. `standing` says how the passage stands on a date, and generation must say so |
| `recorded` | true, and of no use to a reader of the passage beyond its own words | none |

A `qualified` row has `qualification`:

- `certainty`: `unresolved` (nobody may present the passage as applying without a condition) or `confirmed_ended` (its own words end it).
- `settled_through`: the last day up to which nothing about it is open. None: open from the start.
- `steps`: things with a last day of their own, each with a quotation and where it stands. **They are never joined into one expiry.**
- `continues`: duties and permissions that go on afterwards, each with a quotation.
- `annual`: the steps of the Andhra Pradesh add-back, which the source gives by year and never by day.

A supporting page (`validity_sources.jsonl`) is evidence for a date. It is never text to answer from.

    python -m src.parse.build_temporary_validity_v2            # verify and write
    python -m src.parse.build_temporary_validity_v2 --check    # verify and compare
"""
import copy
import hashlib
import json
import pathlib
import re
import sys
from datetime import date, timedelta

from src.parse import build_temporary_validity as B1
from src.parse import build_validity_sources as VS

ROOT = B1.ROOT
OUT = ROOT / "data" / "parsed" / "temporary_validity_v2.jsonl"
OVERLAY_VERSION = "temporary-validity-2"
REVIEW = "data/notes/temporal_review/independent/proposed-registry-reconciliation.json"
APPLIED = ("chunk_end", "provision_unit", "qualified", "recorded")
CERTAINTY = {"unresolved": "validity_unresolved", "confirmed_ended": "own_end_passed"}
NOW_APPLIED = ("11442::docu-0#2-3", "11949::clau-2#2.2-last-sentence")      # waited for an embedding in revision 1, embedded for index 3
REPLACED = ("4845::docu-0", "4716::docu-0")                                 # another disposition after the review
OWN = "passage"                                                            # a step that the passage itself states

# ---------------------------------------------------------------- steps that several rows share
_Q2 = "liquidity-2009-second-extension"
SCHEME = [
    {"what": "issue of paper that the scheme could buy", "last_day": "2009-09-30", "source_id": _Q2,
     "quote": "was extended for eligible papers issued by NBFCs up to September 30, 2009"},
    {"what": "fresh purchases by the special purpose vehicle", "last_day": "2009-12-31", "source_id": _Q2,
     "quote": "The SPV will cease to make fresh purchases after December 31, 2009"},
    {"what": "recovery of all dues", "last_day": "2010-03-31", "source_id": _Q2, "quote": "will recover all dues by March 31, 2010"}]
_Q1 = "liquidity-2009-first-extension"
SCHEME_EARLIER = [
    {"stage": "as issued", "document_id": 4845, "last_days": ["2009-03-31", "2009-06-30", "2009-09-30"],
     "quote": "The facility would not be available for any paper issued after March 31, 2009 and the SPV would cease to make fresh purchases after June 30, 2009 "
              "and would recover all dues by September 30, 2009"},
    {"stage": "first extension", "source_id": _Q1, "last_days": ["2009-06-30", "2009-09-30", "2009-12-31"],
     "quote": "was extended for any paper issued up to June 30, 2009. Accordingly, the SPV would cease to make fresh purchases after September 30, 2009 and would "
              "recover all dues by December 31, 2009"}]
TRADE = {
    "certainty": "unresolved", "kind": "referred_instrument", "settled_through": "2025-12-31",
    "steps": [
        {"what": "moratorium or deferment, for instalments and interest falling due", "first_day": "2025-09-01", "last_day": "2025-12-31", "source_id": "trade-2025",
         "quote": "falling due between September 1, 2025 and December 31, 2025"},
        {"what": "the longer credit period of up to 450 days, for export credit disbursed", "last_day": "2026-06-30", "source_id": "trade-2026",
         "earlier_last_day": "2026-03-31", "quote": "an enhanced credit period of up to 450 days for pre-shipment and post-shipment export credit disbursed till June 30, 2026"}],
    "continues": [
        {"what": "repayment of a funded interest term loan", "source_id": "trade-2025", "quote": "after March 31, 2026, but not later than September 30, 2026"},
        {"what": "write-back or adjustment of the general provision", "source_id": "trade-2025",
         "quote": "shall be either written back or adjusted against the provisions required for all other borrower accounts by June 30, 2026"},
        {"what": "liquidation of packing credit", "source_id": "trade-2026", "quote": "In respect of packing credit facilities already availed by exporters on or before the "
         "date of issuance of these Directions, where dispatch of goods could not take place, a RE may allow liquidation of such facilities"},
        {"what": "realisation and repatriation of export proceeds", "source_id": "trade-2026-release", "quote": "the above relaxations shall continue to remain in force"}],
    "why": "The passage only refers to other Directions, which give each measure its own dates. Credit disbursed in time keeps its longer period afterwards."}
ANNUAL = [{"year": y, "per_cent": p} for y, p in (("2012-13", 100), ("2013-14", 80), ("2014-15", 60), ("2015-16", 40), ("2016-17", 20), ("2017-18", 0))]
_AP = {"certainty": "unresolved", "kind": "month_only", "settled_through": "2017-02-28", "steps": [], "annual": ANNUAL,
       "why": "The source says \"up to March 2017\" and gives yearly percentages in its Annex 3. It gives no day, and none is set here."}
_NO_END = {"certainty": "unresolved", "kind": "no_end_in_source", "settled_through": None, "steps": []}
_FERT = {**_NO_END, "why": "The source calls the permission a purely temporary measure and gives no end. The 60 days limit each financing, not the permission."}
_FX = {**_NO_END, "why": "The source calls the permission a temporary measure and gives no end. It rests on a press release that is not held. The monthly return is a "
                         "duty of its own and is not touched by this."}
_AFC = {"certainty": "confirmed_ended", "kind": "own_last_day", "settled_through": "2016-03-31",
        "steps": [{"what": "renewal of existing deposits by an asset finance company without the rating", "last_day": "2016-03-31", "source_id": OWN,
                   "quote": "In the intervening period, i.e. till March 31, 2016"}],
        "continues": [{"what": "after that day, no renewal and no fresh deposits without the rating", "source_id": OWN,
                       "quote": "Those AFCs that do not get a minimum investment grade rating by March 31, 2016, shall not renew existing deposits or accept fresh deposits thereafter"}],
        "why": "The passage gives the period and the rule after it together, so its text is kept whole."}


def _mfi(quote):
    return {"certainty": "confirmed_ended", "kind": "own_last_day", "settled_through": "2014-03-31",
            "steps": [{"what": "the single margin cap of 12 per cent for all sizes", "last_day": "2014-03-31", "source_id": OWN, "quote": quote}],
            "continues": [{"what": "from 1 April 2014, a cap by size of company", "source_id": OWN, "quote": "with effect from 1st April, 2014 margin caps as defined by "
                           "Malegam Committee may not exceed 10 per cent for large MFIs"}],
            "why": "The passage gives the old cap and the new one together, so its text is kept whole."}


def _sr(row, primary, who, ref):
    """Item (i) of the proviso on security receipts: the last financial year is named, and the day is worked out from it."""
    return {"row_id": row, "primary_id": primary, "scope": "provision", "provision": row.partition("#")[2], "last_day": "2026-03-31", "end_state": "stated",
            "date_basis": "stated", "applied": "provision_unit",
            "span_starts_with": "(i) The difference between the carrying value of such SRs", "span_ends_with": "i.e. from FY 2021-22 till FY 2025-26.",
            "stated_period": {"wording": "i.e. from FY 2021-22 till FY 2025-26", "last_financial_year": "2025-26", "basis": "computed_from_a_stated_financial_year",
                              "note": "the same item says that the first of these years ends on March 31, 2022, so each ends on 31 March"},
            "evidence": [{"quote": "may be provided over a five-year period starting with the financial year ending March 31, 2022 – i.e. from FY 2021-22 till FY 2025-26."}],
            "note": f"The option of {who} to spread the provision ended with {ref}. Items (ii) to (iv), the valuation rule and the text before them stand. "
                    "Provisions made in those years stay governed by it."}


def _sr_plan(row, primary, who):
    return {"row_id": row, "primary_id": primary, "scope": "provision", "provision": row.partition("#")[2], "applied": "qualified",
            "span_starts_with": f"(iii) {who} concerned shall put in place a board approved plan", "span_ends_with": "required provisioning on this count.",
            "evidence": [{"quote": "in each of the financial years in compliance of sub-clause (a) above is not less than one fifth of the required provisioning on this count"}],
            "qualification": {"certainty": "confirmed_ended", "kind": "concerns_ended_period", "settled_through": "2026-03-31", "steps": [],
                              "why": "The plan concerns the provisions of the financial years 2021-22 to 2025-26. It stays in the text as a record of what was required."},
            "note": "Kept in the searchable text by decision of the review. It is not an option that starts now."}


def _span_row(row, start, end, quote, qualification, note, *, primary=None, records=(), applied="qualified"):
    return {"row_id": row, "primary_id": primary, "review_records": list(records), "scope": "provision", "provision": row.partition("#")[2], "applied": applied,
            "span_starts_with": start, "span_ends_with": end, "evidence": [{"quote": quote}], **({"qualification": qualification} if qualification else {}), "note": note}


def _whole(row, quote, qualification, note, *, primary=None, records=()):
    return {"row_id": row, "primary_id": primary, "review_records": list(records), "scope": "chunk", "applied": "qualified", "evidence": [{"quote": quote}],
            "qualification": qualification, "note": note}


_SCHEME_Q = {"certainty": "unresolved", "kind": "steps", "steps": SCHEME, "earlier_steps": SCHEME_EARLIER,
             "why": "RBI reported these days in its review of October 2009. The circulars that extended the scheme were not found, so no day is used as an end of the passage."}
_AFC_ARGS = ("In the intervening period, i.e. till March 31, 2016", "till they obtain an investment grade rating",
             "In the intervening period, i.e. till March 31, 2016, unrated Asset Finance Companies or those with a sub-investment grade rating shall only renew the existing "
             "deposits on maturity, and shall not accept fresh deposits, till they obtain an investment grade rating")
_FERT_ARGS = ("(1) The bank is permitted to finance subsidy receivable", "do not depend on the banks for finance against subsidy.",
              "It is clarified that the facility is being allowed as a purely temporary measure")
_FX_ARGS = ("Systemically Important Non-Deposit taking NBFCs (NBFCs-ND-SI) have been permitted", "RBI Press Release: 2008-2009/602 dated October 31, 2008",
            "have been permitted, as a temporary measure, to raise foreign currency short term borrowings")

ENTRIES = [
    # ---- confirmed ends
    {"row_id": "417::clau-28#7.6-higher-limit", "primary_id": "PC-01", "scope": "provision", "provision": "7.6-higher-limit", "last_day": "2002-03-31", "end_state": "stated",
     "date_basis": "stated", "applied": "provision_unit", "span_starts_with": "If an NBFC, in view of its current asset -liability profile",
     "span_ends_with": "intended for a temporary period, i.e. till March 31, 2002.",
     "evidence": [{"quote": "The discretion to allow a higher tolerance level is intended for a temporary period, i.e. till March 31, 2002."}],
     "note": "Only the discretion to run a higher limit ended. The ordinary limit of 15 per cent in the same paragraph stands."},
    _sr("12952::clau-2.15#83-proviso-i", "PC-02", "NBFCs", "the financial year 2025-26"),
    _sr("12977::clau-2.14#82-proviso-i", "PC-04", "All India Financial Institutions", "the financial year 2025-26"),
    # ---- qualified, no end enforced
    _sr_plan("12952::clau-2.15#83-proviso-iii", "PC-03", "NBFCs"),
    _sr_plan("12977::clau-2.14#82-proviso-iii", "PC-05", "AIFIs"),
    _whole("4845::docu-0", SCHEME_EARLIER[0]["quote"], {**_SCHEME_Q, "settled_through": "2009-03-31",
           "passage_says": "The passage itself still gives the days as first issued: 31 March, 30 June and 30 September 2009."},
           "Revision 1 ended the whole passage after 30 September 2009. The review rejected that: the scheme was extended twice and has three different days.",
           records=["4845-scheme-schedule"]),
    *(_whole(f"5073::clau-{i}", q, {**_SCHEME_Q, "settled_through": "2009-09-30", "passage_says": "The passage itself gives no day."},
             "Paragraph 32 restates the scheme of 4845. The proposed end was rejected.", primary=p)
      for i, p, q in ((25, "PC-06", "has approved a scheme for providing liquidity support to eligible NBFCs-ND-SI through a Special Purpose Vehicle"),
                      (26, "PC-07", "The SPV will purchase the short term papers from eligible NBFCs-ND-SI to meet temporary liquidity mismatches."))),
    *(_span_row(f"{c}#ap-add-back", s, "An illustration of this has been provided in Annex-3 .",
                "This add-back would be progressively reduced by 20 per cent each year i.e. up to March 2017.", _AP,
                "The next sentence, the ban on write-back and on phased provisioning, is not limited in time and is not marked.", primary=p)
      for c, p, s in (("8195::clau-8.1", "PC-08", "5 For the calculation of CRAR, the provisioning made towards AP portfolio"),
                      ("9012::clau-7", "PC-09", "5 c. For the calculation of CRAR, the provisioning made towards AP portfolio"))),
    *(_whole(c, "The Directions inter alia include a defined sunset clause for the measures.", TRADE,
             "A reference to other Directions. The whole reference stays, and no common end is set.", primary=p,
             records=["trade-2025-effective-period", "trade-2026-disbursals", "trade-packing-credit", "trade-follow-on-duties"])
      for c, p in (("12981::clau-50", "PC-10"), ("13002::clau-55", "PC-11"), ("13028::clau-66", "PC-12"), ("13124::clau-145", "PC-13"), ("13156::clau-155", "PC-14"))),
    *(_span_row(f"{c}#fertilizer", *_FERT_ARGS, _FERT, "The rule against other subsidy receivables follows in the same item. It is not temporary and is not marked.", primary=p)
      for c, p in (("13124::clau-159", "PC-15"), ("13156::clau-169", "PC-16"))),
    _span_row("5073::clau-23#permission", *_FX_ARGS, _FX, "Paragraph 30 restates 4716.", primary="PC-17"),
    _span_row("4716::docu-0#permission", *_FX_ARGS, _FX, "Revision 1 recorded the whole circular. Only the permission is temporary."),
    *(_span_row(f"{c}#renewal", *_AFC_ARGS, _AFC, n, records=["afc-renewal-only"])
      for c, n in (("9623::clau-4", "The amending notification itself."), ("9079::clau-10", "A later copy of the directions, never eligible."),
                   ("9828::clau-7", "A later copy of the directions, never eligible."))),
    *(_span_row(f"{c}#margin-cap", s, "till March 31, 2014.", q, _mfi(q), "A historical value and its successor in one paragraph.", records=["mfi-margin-cap-transition"])
      for c, s, q in (("8195::clau-9", "The margin cap for all NBFCs irrespective of their size would be", "The margin cap for all NBFCs irrespective of their size would be 12 % per cent till March 31, 2014."),
                      ("9012::clau-9", "The margin cap for all NBFCs irrespective of their size was", "The margin cap for all NBFCs irrespective of their size was 12 per cent till March 31, 2014."))),
    _span_row("11624::docu-0#frontloading", "It has been decided that, with immediate effect, banks will be permitted to reckon", "on August 1 and December 1, 2019.",
              "will form part of general FALLCR as and when the increase in FALLCR takes place as per original schedule on August 1 and December 1, 2019",
              {"certainty": "confirmed_ended", "kind": "own_last_day", "settled_through": "2019-11-30",
               "steps": [{"what": "the extra liquidity allowance kept only for new credit to NBFCs and housing finance companies (its first half joined the general allowance on 1 August 2019)",
                          "last_day": "2019-11-30", "first_day_after": "2019-12-01", "source_id": OWN,
                          "quote": "will form part of general FALLCR as and when the increase in FALLCR takes place as per original schedule on August 1 and December 1, 2019"}],
               "why": "The passage gives the early start and the general rule that follows it together, so its text is kept whole."},
              "It carries out the plan of 4 April 2019 and has nothing to do with the chain of 11396 and 11442.", records=["2019-fallcr-frontloading"]),
    # ---- recorded only
    _span_row("8176::clau-7#existing-business", "companies which apply for CoR within the stipulated time", "till the disposal of their application by RBI.",
              "may continue to carry on the existing business till the disposal of their application by RBI", None,
              "It ends for each company with RBI's own decision. There is no common day.", records=["cic-continuation"], applied="recorded"),
    _span_row("9931::docu-0#return-2015", "Further, Non-deposit taking NBFCs with assets of Rs. 50- 500 crore", "(to avoid duplication).",
              "are not required to submit the annual return for the year ending March 2015 (to avoid duplication)", None,
              "It is about one return, for the year ending March 2015, and says so itself.", records=["first-annual-return-exemption"], applied="recorded"),
]


class Context(B1.Context):
    """The withdrawn documents of revision 1, the live Directions, and the supporting pages for quotations only."""

    @classmethod
    def load(cls, root=ROOT):
        rows = lambda name: [json.loads(x) for x in (pathlib.Path(root) / "data/parsed" / name).read_text(encoding="utf-8").splitlines() if x.strip()]
        live = rows("live_documents.jsonl")
        c = cls({d["id"]: d for d in rows("documents.jsonl") + live}, {x["chunk_id"]: x for x in rows("chunks.jsonl") + rows("live_chunks.jsonl")}, root)
        c.live, c.sources, c.supporting = {d["id"] for d in live}, {s["source_id"]: s for s in VS.build(root=root)}, VS.pages(root=root)
        return c

    def path(self, d):
        return f"data/raw/{'live' if d in self.live else 'circulars'}/{d}.html"

    def page(self, d):
        if d not in self._pages:
            raw = (self.root / self.path(d)).read_bytes()
            self._pages[d] = (hashlib.sha256(raw).hexdigest(), VS.page_text(raw))
        return self._pages[d]


def _last_of(fy):
    m = re.fullmatch(r"(\d{4})-(\d{2})", fy)
    return f"20{m[2]}-03-31" if m and int(m[2]) == (int(m[1]) + 1) % 100 else None


def _quoted(x, ctx, cid):
    """The words of a step or duty are in the page that it names."""
    q, sid = VS.ws(x["quote"]), x.get("source_id")
    if sid and sid != OWN:
        return sid in ctx.supporting and q in ctx.supporting[sid]
    d = x.get("document_id") or ctx.chunks[cid]["document_id"]
    return q in VS.ws(ctx.documents[d]["text"]) and q in ctx.page(d)[1]


def _verify_cut(e, ctx):
    bad = B1.verify(e, ctx)
    p = e.get("stated_period") or {}
    if p.get("basis") == "computed_from_a_stated_financial_year":
        quote = " ".join(VS.ws(x["quote"]) for x in e["evidence"])
        if f"till FY {p['last_financial_year']}" in quote and "financial year ending March 31, 2022" in quote and _last_of(p["last_financial_year"]) == e["last_day"]:
            bad = [b for b in bad if not b.endswith(f"no source gives the last day {e['last_day']}")]
        else:
            bad.append(f"{e['row_id']}: {e['last_day']} is not the end of the financial year that the source names")
    return bad


def _verify_marked(e, ctx):
    rid, cid = e["row_id"], e["row_id"].partition("#")[0]
    if cid not in ctx.chunks:
        return [f"{rid}: no such chunk"]
    d, bad, q = ctx.chunks[cid]["document_id"], [], e.get("qualification")
    if e.get("last_day") or e.get("end_state"):
        bad.append(f"{rid}: a row that enforces nothing may not carry a last day of its own")
    if (e["scope"] == "provision") != ("#" in rid) or (e["scope"] == "provision" and B1._span(e, ctx.chunks[cid]["text"]) is None):
        bad.append(f"{rid}: the span cannot be located")
    bad += [f"{rid}: not found word for word: {x['quote'][:60]!r}" for x in e["evidence"] if not B1._in_source(ctx, d, x["quote"], cid)]
    if (q is None) != (e["applied"] == "recorded"):
        bad.append(f"{rid}: a qualified row needs a qualification, and a recorded one has none")
    if q is None:
        return bad
    if q["certainty"] not in CERTAINTY or not q["why"]:
        bad.append(f"{rid}: unknown certainty, or no reason")
    if (q["settled_through"] is None) != (q["kind"] == "no_end_in_source"):
        bad.append(f"{rid}: settled_through and kind do not agree")
    for s in q["steps"]:
        after = s.get("first_day_after")
        if not _quoted(s, ctx, cid):
            bad.append(f"{rid}: {s['source_id']} does not say {s['quote'][:60]!r}")
        if B1._written(after or s["last_day"]) not in VS.ws(s["quote"]) or (after and date.fromisoformat(after) != date.fromisoformat(s["last_day"]) + timedelta(days=1)):
            bad.append(f"{rid}: the words of a step do not give {s['last_day']}")
        if s.get("first_day") and B1._written(s["first_day"]) not in VS.ws(s["quote"]):
            bad.append(f"{rid}: the words of a step do not give {s['first_day']}")
    for s in q.get("earlier_steps", []):
        if not _quoted(s, ctx, cid) or any(B1._written(x) not in VS.ws(s["quote"]) for x in s["last_days"]):
            bad.append(f"{rid}: the earlier schedule {s['stage']!r} is not in its source")
    bad += [f"{rid}: {s['source_id']} does not say {s['quote'][:60]!r}" for s in q.get("continues", []) if not _quoted(s, ctx, cid)]
    if q.get("annual"):
        page = ctx.page(d)[1]
        table = page[page.rfind("Calculation of CRAR after making provisions on AP portfolio"):]
        got = _annual(table)
        if got[:len(q["annual"])] != [(a["year"], a["per_cent"]) for a in q["annual"]]:
            bad.append(f"{rid}: the yearly percentages are not those of the annex")
    return bad


def _annual(table):
    """[(year, per cent added back)] of the annex: each row is a year, its figures, and the percentage as its last number."""
    parts = re.split(r"\b(\d{4}-\d{2})\b", table[:table.find(" Total ")])
    out = []
    for year, figures in zip(parts[1::2], parts[2::2]):
        n = re.findall(r"-?\d+", figures)
        out.append((year, int(n[-1])))
    return out


def verify(e, ctx):
    if e["applied"] not in APPLIED:
        return [f"{e['row_id']}: unknown applied"]
    if e["applied"] in ("qualified", "recorded"):
        return _verify_marked(e, ctx)
    d = ctx.chunks[e["row_id"].partition("#")[0]]["document_id"]
    return _verify_cut({**e, "evidence": [{"document_id": d, **x} for x in e["evidence"]]}, ctx)


def _against_the_review(rows, review):
    """The accepted reconciliation decides which rows may end anything. A row here that goes further than it is refused."""
    want = {p["row_id"]: (p["last_day"], p["first_ineligible_day"], p["chunk_source_span"], p["text"]) for p in review["primary_rows"] if p["eligibility_changes"]}
    got = {r["row_id"]: (r["last_day"], r["valid_until"], [r["start_char"], r["end_char"]], r["text"]) for r in rows if r["revision"] == 2 and r["valid_until"]}
    return [] if got == want else [f"the ends that are new here are not those of the accepted review: {sorted(set(got) ^ set(want)) or 'other days or words'}"]


def build(ctx=None, entries=None, review=None):
    ctx, entries = ctx or Context.load(), ENTRIES if entries is None else entries
    review = review or json.loads((ROOT / REVIEW).read_text(encoding="utf-8"))
    bad = [b for e in entries for b in verify(e, ctx)]
    if bad:
        raise ValueError("; ".join(bad))
    extra = {"primary_id": None, "review_records": [], "qualification": None, "revision": 1}
    rows = []
    for r in B1.build():
        if r["row_id"] in REPLACED:
            continue
        r = {**r, **extra, "overlay_version": OVERLAY_VERSION}
        if r["row_id"] in NOW_APPLIED:
            r["applied"] = "provision_unit"
        if r["document_id"] == 11925:
            r["review_records"] = ["2020-sls-trust-scheme"]
        rows.append(r)
    for e in entries:
        cid = e["row_id"].partition("#")[0]
        d, text, q = ctx.chunks[cid]["document_id"], ctx.chunks[cid]["text"], copy.deepcopy(e.get("qualification"))
        a, b = B1._span(e, text) if e["scope"] == "provision" else (None, None)
        for s in (q["steps"] + q.get("continues", []) + q.get("earlier_steps", []) if q else []):
            sid = s.get("source_id")
            s["stated_by"] = "the passage itself" if sid == OWN else ctx.sources[sid]["cite"] + f" ({_day(ctx.sources[sid]['published'])})" if sid else f"{ctx.documents[s['document_id']]['dept_ref']}"
        last = e.get("last_day")
        used = sorted({s["source_id"] for s in (q["steps"] + q.get("continues", []) + q.get("earlier_steps", []) if q else []) if s.get("source_id") not in (None, OWN)})
        rows.append({
            "overlay_version": OVERLAY_VERSION, "revision": 2, "row_id": e["row_id"], "document_id": d, "chunk_id": cid, "scope": e["scope"], "provision": e.get("provision"),
            "start_char": a, "end_char": b, "text": None if a is None else text[a:b], "end_kind": "temporary_period", "end_state": e.get("end_state") or (q or {}).get("certainty") or "recorded",
            "last_day": last, "valid_until": (date.fromisoformat(last) + timedelta(days=1)).isoformat() if last else None, "date_basis": e.get("date_basis", "unknown"),
            "end_stated_in": d if last else None, "end_reference": ctx.documents[d]["dept_ref"] or ctx.documents[d]["rbi_ref"] if last else None,
            "stated_period": e.get("stated_period"), "evidence": [{"document_id": d, **x} for x in e["evidence"]], "extensions": [], "applied": e["applied"], "note": e["note"],
            "qualification": q, "primary_id": e.get("primary_id"), "review_records": e.get("review_records", []),
            "supporting_sources": [{k: ctx.sources[s][k] for k in ("source_id", "path", "sha256", "url")} for s in used],
            "raw_pages": [{"path": ctx.path(d), "sha256": ctx.page(d)[0]}],
            "verification": "each quotation was compared with the parsed text and the saved page. Two agents read it independently and the architecture review accepted the "
                            "reconciliation; no person has validated it as regulation"})
    ids = [r["row_id"] for r in rows]
    bad = _against_the_review(rows, review) + (["a row is given twice"] if len(set(ids)) != len(ids) else [])
    if bad:
        raise ValueError("; ".join(bad))
    return rows


# ---------------------------------------------------------------- how a qualified row stands on a date

def _day(d):
    d = date.fromisoformat(d)
    return f"{d.day} {d.strftime('%B')} {d.year}"


def _step(s, lo, hi):
    first, last = s.get("first_day"), s["last_day"]
    if hi.isoformat() <= last and (not first or lo.isoformat() >= first):
        return "open"
    if lo.isoformat() > last:
        return "passed"
    if first and hi.isoformat() < first:
        return "not_started"
    return "within_the_period"


def standing(row, lo, hi):
    """What a reader must be told about a qualified passage on the dates from `lo` to `hi`. It decides no eligibility.

    `state`: `in_its_period` (nothing is open), `validity_unresolved`, or `own_end_passed`. `text` is the condition, or None in its period."""
    q = row["qualification"]
    settled = q["settled_through"]
    if settled and hi.isoformat() <= settled:
        return {"state": "in_its_period", "steps": [{**s, "standing": _step(s, lo, hi)} for s in q["steps"]], "text": None}
    state = CERTAINTY[q["certainty"]]
    steps = [{**s, "standing": _step(s, lo, hi)} for s in q["steps"]]
    words = {"open": "was still open", "passed": "had passed", "not_started": "had not started", "within_the_period": "fell within the dates asked about"}
    parts = [f"{s['what']}: the last day was {_day(s['last_day'])} according to {s['stated_by']}, and it {words[s['standing']]}" for s in steps]
    what = "One provision of this passage" if row["scope"] == "provision" else "This passage"
    head = (f"{what} is limited in time, and whether it applied on the dates asked about is not established." if state == "validity_unresolved"
            else f"{what} is about a period that had ended by the dates asked about." if not settled or lo.isoformat() > settled
            else f"{what} is about a period that ended within the dates asked about.")
    return {"state": state, "steps": steps, "text": " ".join(x for x in (head, q["why"], ("Stated days: " + "; ".join(parts) + ".") if parts else "", q.get("passage_says", "")) if x)}


def main():
    text = B1.render(build())
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("the file is current" if same else "the file differs from its builder")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {text.count(chr(10))} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
