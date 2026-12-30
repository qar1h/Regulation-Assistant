"""S8-A scope correction (`src/generate/scope.py`, `s8-scope-3`, C78 and C86). No model is loaded.

    python -m tests.test_scope

Synthetic Directions for each rule, then the real corpus against the scope audits, whose verdicts were typed
from the source text before they were compared with the extractor.
"""
import sys

from src.generate import evidence_validation as EVV
from src.generate import scope as SC
from src.generate import scope_v2 as S2


def q(cat, detail=None):
    return {"category": cat, "detail": detail, "raw": cat}


def index(*texts, windows=None, spans=None, heads=None, title="x", doc=700):
    """One document; each text is a chunk."""
    ch = [{"chunk_id": f"{doc}::clau-{i}", "document_id": doc, "clause_ref": (heads or {}).get(i), "part_index": 1, "n_parts": 1,
           "overlap_chars": 0, "text": t} for i, t in enumerate(texts)]
    return SC.ScopeIndex(ch, {doc: {"title": title, "issue_date": "2030-01-01", "text_as_of": "2030-01-01"}}, windows=windows, spans=spans)


def rec(ix, *cats, chunk=9, doc=700, clause=None, **k):
    return ix.member_scope(doc, f"{doc}::clau-{chunk}", clause, [q(*c) if isinstance(c, tuple) else q(c) for c in cats], **k)


def names(entries):
    return [(e["raw"] if e["category"] == "other" else e["category"] + (f"({e['detail']})" if e["detail"] else "")) + ("*" if e["narrowed_by"] else "")
            for e in entries]


def out(r):
    return [c["outcome"] for c in r["question_comparison"]]


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(name)

    print("where a statement may stand")
    s = "These Directions shall be applicable to Housing Finance Companies."
    for name, ix in (("under an unexpected heading", index("Preamble.", s, "Rule.", heads={1: "Introduction"})),
                     ("without any heading", index("Preamble.", "Rule 1. Short. " + s + " 4. Next."))):
        r = rec(ix, "hfc")
        check(name, (r["status"], names(r["categories"]), out(r)), ("explicit_applicable", ["hfc"], ["match"]))
    r = rec(index("Preamble.", "Housing Finance Companies must report quarterly.", title="Housing Finance Companies Directions, 2030"), "hfc")
    check("a title and a mention establish nothing",
          (r["status"], r["title_establishes_scope"], out(r), [t["category"] for t in r["title_mentions"]]), ("not_established", False, ["scope_not_established"], ["hfc"]))

    print("lists, exclusions, conditions")
    lst = ("These Directions shall be applicable to the following Non-Banking Financial Companies (hereinafter collectively referred to as ‘NBFCs’), for all "
           "layers unless specified otherwise : (i) NBFC-MFI registered with the RBI under the provisions of the RBI Act, 1934; (ii) HFC registered with the RBI "
           "under the provisions of the NHB Act, 1987; These Directions are not applicable for the following: (i) MGC registered with RBI; (ii) CIC registered with "
           "the RBI; (iii) 1 [NBFC holding Certificate of Registration as ‘Type I NBFC’]. Note: The applicability is in line with other Directions. C. Definitions 4. Terms.")
    ix = index(lst)
    r = rec(ix, "nbfc", "hfc", "cic", ("nbfc", "mfi"), "bank")
    check("included groups", names(r["categories"]), ["nbfc(mfi)", "hfc"])
    check("excluded groups, one of them only part of NBFCs", names(r["excluded"]), ["MGC", "cic", "nbfc*"])
    check("general NBFCs overlap; HFC and MFI match; CIC excluded; a bank is another group", out(r),
          ["overlap_not_established", "match", "mismatch", "match", "mismatch"])
    check("the qualifier is kept", r["qualifiers"], ["unless specified otherwise"])
    check("the quotation is the source's own words, whole, and stops before the definitions",
          (r["source"]["quote"] in lst, r["source"]["quote"].startswith("These Directions shall"), r["source"]["quote"].endswith("other Directions.")), (True,) * 3)
    r = rec(index("These Directions shall apply to -", "(a) every housing finance company;", "(b) a residuary non-banking company.",
                  "(ii) These Directions shall not apply to a housing finance company being a Government company.", "2. Definitions. x"), "hfc")
    check("a list split over chunks is read to its end", (names(r["categories"]), names(r["excluded"])), (["hfc", "residuary non-banking company"], ["hfc*"]))
    check("...an exclusion of part of the group is a caveat, not a mismatch", (out(r), "being a Government company" in r["question_comparison"][0]["caveat"]), (["match"], True))
    r = rec(index("These Directions, except directions contained in Chapter IX, shall be applicable to Housing Finance Companies registered under Section 29A of the "
                  "NHB Act, 1987. 4. The Directions contained in Chapter IX shall be applicable to auditors of HFCs. C. Applicability of other directions 5. x"), "hfc")
    check("Section 29A stays in the quotation and does not narrow the group; the exception and the Chapter IX sentence are kept",
          (names(r["categories"]), out(r), r["unlocated_exceptions"], "Section 29A of the NHB Act, 1987" in r["source"]["quote"],
           "auditors of HFCs" in r["source"]["quote"]), (["hfc"], ["match"], ["directions contained in Chapter IX"], True, True))
    r = rec(index("These Directions shall apply to every non-banking financial company having an asset size of Rs. 500 crore and above."), "nbfc")
    check("a condition on size narrows the group: general NBFCs are not a match", (names(r["categories"]), out(r)), (["nbfc*"], ["overlap_not_established"]))
    r = rec(index("These Directions shall apply to every non-banking financial company, except Primary Dealers."), "nbfc")
    check("an exception by name", (names(r["categories"]), names(r["excluded"]), out(r), "Primary Dealers" in r["question_comparison"][0]["caveat"]),
          (["nbfc"], ["Primary Dealers"], ["match"], True))
    r = rec(index("These Directions shall not apply to Housing Finance Companies."), "hfc", "nbfc")
    check("only an exclusion: it answers for the excluded group and settles nothing else", (r["status"], out(r)),
          ("ambiguous_or_mixed", ["mismatch", "scope_not_established"]))
    r = rec(index("These Directions shall be applicable to following NBFC: (i) HFC registered with the RBI. (2) These Directions shall be partly applicable to the "
                  "following NBFC as provided below: (i) Paragraph 21(2), but no other provision of these Directions, shall be applicable to CIC registered with the RBI. "
                  "C. Definitions x"), "cic", "hfc")
    check("partly applicable is neither a match nor a mismatch", (names(r["partly"]), out(r)), (["cic"], ["overlap_not_established", "match"]))
    r = rec(index("These Directions shall be applicable to Commercial Banks. For the purpose of these Directions, ‘Commercial Banks’ means banking companies (other than "
                  "Small Finance Banks and Local Area Banks). C. Definitions 4. x"), ("bank", "small_finance_bank"), ("bank", "commercial_bank"))
    check("a definition that takes a group out", (names(r["excluded"]), out(r)), (["bank(small_finance_bank)", "bank(local_area_bank)"], ["mismatch", "match"]))
    r = rec(index("These Directions shall be applicable to Housing Finance Companies and Small Finance Banks."), "nbfc", ("bank", "small_finance_bank"), "hfc")
    check("several groups; HFC against an NBFC question stays an overlap", out(r), ["overlap_not_established", "match", "match"])
    r = rec(index("The Directions shall apply to every auditor of a non-banking financial company."), "nbfc")
    check("auditors of NBFCs are not NBFCs", (names(r["categories"]), out(r)), (["auditor of a non-banking financial company"], ["scope_not_established"]))
    r = rec(index("These Directions shall be applicable to All India Financial Institutions (hereinafter ‘AIFIs’) viz. EXIM Bank and NABARD."), "nbfc", "bank")
    check("a group outside the vocabulary is named, never guessed into it", (r["status"], names(r["categories"]), out(r)),
          ("explicit_applicable", ["All India Financial Institutions"], ["scope_not_established"] * 2))

    print("local statements are never promoted")
    for name, t in (("chapter", "The Directions in this Chapter shall apply to Housing Finance Companies."),
                    ("part", "The directions in Part A will be applicable to all loan transfers undertaken by the NBFC."),
                    ("provision", "The provisions of paragraph 18 of these Directions shall not apply to an NBFC-MFI."),
                    ("provision, 'nothing contained'", "Nothing contained in paragraphs 4 to 8 of these directions shall be applicable to a Housing Finance Company."),
                    ("a kind of loan", "These Directions shall also be applicable to all loans offered on Debit Card."),
                    ("exposures of a bank", "The Directions shall not apply to the derivative exposures of the bank."),
                    ("a quoted insertion", 'In paragraph 1 a new clause shall be inserted, namely, - "(iv) These directions shall not apply to a Housing Finance Company."'),
                    ("a circular's account of another", "It was stated therein that the guidelines would be applicable to all NBFCs.")):
        r = rec(index("Preamble.", t), "hfc", "nbfc")
        check(name, (r["status"], r["categories"], out(r)), ("not_established", [], ["scope_not_established"] * 2))
    r = rec(index("These Directions shall be applicable to Commercial Banks.\n", "Part A. 9. Transfers.", "These directions shall apply only to NBFCs mentioned in paragraph 12(4)."), "nbfc")
    check("a second statement inside a Part does not disturb the document's own", (names(r["categories"]), out(r), r["other_statements"]), (["bank(commercial_bank)"], ["mismatch"], 1))
    r = rec(index("These Directions shall be applicable to Commercial Banks.", "7. Reports are due.", "These Directions shall apply to Housing Finance Companies."), "hfc")
    check("two statements for the whole document that differ settle nothing", (r["status"], out(r)), ("ambiguous_or_mixed", ["scope_not_established"]))

    print("two instruments on one page; two documents")
    ix = index("To all NBFCs. Dear Sir, Please see the enclosed Directions.", "These Directions shall be known as the A Directions, 2030. (2) These Directions shall apply to every "
               "Housing Finance Company.", "3. Rule.", "These Directions shall be known as the B Directions, 2031.", "2. These Directions shall apply to every Core Investment Company.", "3. Rule.")
    check("each reprinted Direction keeps its own statement, and the covering letter gets none",
          [names(rec(ix, "hfc", chunk=c)["categories"]) for c in (0, 2, 5)], [[], ["hfc"], ["cic"]])
    check("...and says why", rec(ix, "hfc", chunk=0)["absence"], "statement_is_for_another_instrument_on_the_page")
    a = {"chunk_id": "701::clau-0", "document_id": 701, "clause_ref": None, "part_index": 1, "text": s}
    b = {"chunk_id": "702::clau-0", "document_id": 702, "clause_ref": None, "part_index": 1, "text": "A later version, without a statement."}
    two = SC.ScopeIndex([a, b], {701: {"title": "x", "issue_date": "2030-01-01"}, 702: {"title": "x", "issue_date": "2031-01-01"}})
    r1, r2 = rec(two, "hfc", doc=701, chunk=0), rec(two, "hfc", doc=702, chunk=0)
    check("a statement never crosses to another document or version, and names its own",
          (out(r1), out(r2), r1["source"]["document_version"]), (["match"], ["scope_not_established"], {"document_id": 701, "text_as_of": None, "issue_date": "2030-01-01"}))

    print("eligibility")
    w = lambda a_, b_: [{"valid_from": a_, "valid_until": b_}]
    W = {"700::clau-0": w("2031-01-01", None), "700::clau-9": w("2030-01-01", None)}
    ix = index(s, windows=W)
    val = {"config": "dates_and_graph", "valid_from": "2030-01-01", "valid_until": None}
    r = rec(ix, "hfc", validity=val, segment=("2030-06-01", "2030-06-30"))
    check("a statement not yet valid on the date supplies no scope", (r["status"], r["source"], r["absence"], out(r)),
          ("not_established", None, "statement_not_eligible_for_this_period", ["scope_not_established"]))
    check("...and supplies it once valid", out(rec(ix, "hfc", validity=val, segment=("2031-06-01", "2031-06-30"))), ["match"])
    ix = index(s, windows={"700::clau-0": w("2030-01-01", None)}, spans={"700::clau-0": [(0, 40, None)]})
    check("a statement inside a masked provision supplies no scope", rec(ix, "hfc", validity=val, segment=("2030-06-01", "2030-06-30"))["absence"], "statement_not_eligible_for_this_period")
    r = rec(index(s, windows={"700::clau-0": w("2030-01-01", "2032-01-01")}), "hfc", validity={**val, "valid_until": "2032-01-01"}, segment=("2035-01-01", "2035-01-01"))
    check("text of a named document outside its period keeps its own statement", out(r), ["match"])

    print("a heading with its groups and no verb")
    r = rec(index("consolidates the instructions on Bank Finance. Application To all Scheduled Commercial Banks (except Regional Rural Banks ). Structure 1. Introduction."), "nbfc", "bank")
    check("'Application To all ...' is the document's own statement", (r["status"], names(r["categories"]), names(r["excluded"]), out(r), r["source"]["quote"]),
          ("explicit_applicable", ["bank(commercial_bank)"], ["bank(regional_rural_bank)"], ["mismatch", "overlap_not_established"],
           "Application To all Scheduled Commercial Banks (except Regional Rural Banks )."))
    for t in ("Application for Registration as NBFC-MFIs All existing NBFCs must seek registration.", "An application to all banks was sent by the company."):
        check(f"not a statement: {t[:34]!r}", rec(index(t), "nbfc")["source"], None)

    print("an exclusion that stands in a later Part")
    part = "PART I - PRELIMINARY 1. Short title. PART II - DEPOSITS 3. "
    r = rec(index(part + "The provisions contained in these directions shall not apply to a Mutual Benefit Financial Company; Provided that its application is not rejected."), "nbfc")
    check("'these directions shall not apply to X' is read there, and settles nothing", (r["status"], names(r["excluded"]), names(r["categories"]), out(r)),
          ("ambiguous_or_mixed", ["Mutual Benefit Financial Company"], [], ["scope_not_established"]))
    check("a statement of whom they cover is still not promoted from a later Part",
          rec(index(part + "These Directions shall apply only to Housing Finance Companies mentioned in paragraph 9."), "hfc")["absence"],
          "wording_present_no_document_statement_found")
    check("nor is an exclusion from that Part alone",
          rec(index(part + "The provisions contained in this Part shall not apply to Housing Finance Companies."), "hfc")["absence"],
          "wording_present_no_document_statement_found")

    print("unknown: three different things")
    check("no word about applicability at all", rec(index("Preamble. Reports are due."), "hfc")["absence"], "no_applicability_wording_in_text")
    check("wording that settles nothing", rec(index("The rules may apply to loans."), "hfc")["absence"], "wording_present_no_document_statement_found")
    check("statement found: no absence", rec(index(s), "hfc")["absence"], None)

    print("revision 3: four defects that audit 2 confirmed (C86)")
    r = rec(index("The Bank introduced the PCA Framework in 2030. The Framework has since been reviewed and it has been decided to extend the same to Government NBFCs "
                  "(except those in Base Layer) with effect from October 1, 2031, based on the audited financials."), "nbfc", "hfc")
    check("12543's form: 'decided to extend the same to X' is the document's statement", (r["status"], names(r["categories"]), names(r["excluded"]), out(r)),
          ("explicit_applicable", ["nbfc*"], ["nbfc*"], ["overlap_not_established"] * 2))
    check("...the limits are kept", ([g["narrowed_by"] for g in r["categories"] + r["excluded"]], "October 1, 2031" in (r["source"] or {"quote": ""})["quote"]), (["Government", "in Base Layer"], True))
    for t in ("It has been decided to extend the above reduction in risk weight to all Infrastructure Finance Companies.",
              "It has been decided that the modifications shall also be, mutatis mutandis, made applicable to NBFCs."):
        check(f"one provision that is extended is not the document's scope: {t[27:52]!r}", rec(index(t), "nbfc")["source"], None)
    r = rec(index("Application i) The instructions, contained in the master circular, are applicable to all NBFCs.",
                  "II. Guidelines. These guidelines are equally applicable to NBFCs."), "nbfc")
    check("8168's form: 'the instructions, contained in the master circular'", (r["status"], names(r["categories"]), out(r)), ("explicit_applicable", ["nbfc"], ["match"]))
    r = rec(index("These Directions shall not apply to a non-banking financial company being a Core Investment Company referred to in the Core Investment Companies (Reserve Bank) "
                  "Directions, 2011 (hereinafter referred to as CIC Directions), which is not a systemically important Core Investment Company."), "cic")
    check("a CIC that is excluded only if not systemically important is one group, with its condition",
          ([g["category"] for g in r["excluded"]], "not a systemically important" in (r["excluded"][0]["narrowed_by"] or "")), (["cic"], True))
    comp = ["This master circular consolidates the instructions issued to date.", "1. Framework of 2006 A. Capital ratio of 12 per cent.",
            "E. Scope of application The guidelines contained in this circular are applicable to the NBFCs as specified in the relevant paragraphs except the categories mentioned below: "
            "i) Primary Dealers are subject to a separate set of regulations.", "2. Supervision Returns are due monthly."]
    ix = index(*comp, heads={1: "1. Framework of 2006", 2: "E. Scope of application", 3: "2. Supervision"})
    got = [rec(ix, "nbfc", chunk=c) for c in range(4)]
    check("a compilation: 'this circular' inside one item speaks for that item only", [bool(x["source"]) for x in got], [False, True, True, False])
    check("...and the other passages say why", (got[3]["absence"], got[1]["source"]["reach"]), ("statement_is_for_another_item_of_the_page", "item"))
    ix = index(*comp)
    check("...without numbered headings it reaches no further than its own passage", [bool(rec(ix, "nbfc", chunk=c)["source"]) for c in range(4)], [False, False, True, False])
    check("in an ordinary circular the same words speak for the page", rec(index("A new framework.", comp[2]), "nbfc", chunk=0)["source"]["reach"], "document")

    print("the real corpus against both audits (audit 2 replaces audit 1 for the documents it read)")
    src = EVV.Sources.load()
    aud, ix = src.audits, SC.ScopeIndex.load()
    res = EVV.extraction(sorted(aud), ix, src)
    pick = lambda v: [d for d, r in res.items() if r["verdict"] == v]
    check("no statement of the audits is missed", pick("missed"), [])
    check("no statement where the audits have none", pick("false_positive"), [])
    check("groups, exclusions, quotation, reach and status as in the audits", [(d, res[d]["differences"]) for d in pick("differs")], [])
    check("every verdict now comes from an excerpt of the source, none from the extractor's own output",
          (len(aud), len(pick("agrees_with_source_excerpt")), len(pick("agrees_with_extractor_reading"))), (len(aud), len(aud), 0))
    check("every document with a statement has been read", sorted(d for d in ix.statements if d not in aud), [])
    old = EVV.extraction(sorted(aud), S2.ScopeIndex.load(), src)
    check("revision 2, frozen, still has the confirmed defects", sorted(d for d, r in old.items() if r["verdict"] in ("missed", "false_positive", "differs")),
          [5073, 5825, 6585, 7409, 8160, 8168, 9005, 9830, 9835, 12543])
    items = {d: [c for c in ix.statements[d][0]["covers"]] for d in (5073, 5825, 8160, 9005, 9835)}
    check("the five compilations: item 1 where its headings are numbered, else the statement's own passages",
          {d: (c[0].split("::")[1], c[-1].split("::")[1]) for d, c in items.items()},
          {5073: ("clau-11", "clau-13"), 5825: ("para-9", "para-10"), 8160: ("clau-3", "clau-11"), 9005: ("clau-3", "clau-11"), 9835: ("clau-3", "clau-10")})
    r = ix.member_scope(12952, "12952::clau-2.15", None, [q("nbfc"), q("hfc"), q("cic")])
    check("12952 (B01): general NBFCs overlap, HFCs match, CICs are excluded", out(r), ["overlap_not_established", "match", "mismatch"])
    check("12952's Part-level 'only to NBFCs mentioned in paragraph 12(4)' did not disturb it", r["status"], "explicit_applicable")
    print(f"\n{'FAILED: ' + str(len(failures)) + ' ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
