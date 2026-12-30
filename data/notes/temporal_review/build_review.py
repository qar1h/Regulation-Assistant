"""Write the records of the temporary-validity review of 29 December 2026.

The judgements below were made by an agent from the saved pages. **No person has checked them, and nothing here is applied.**
The program only attaches sources: it takes each wording of the inventory, finds it on the saved page, copies its sentence from the
page, and stops if a wording has no judgement, if a judgement matches no wording, or if a quotation is not on the page.

Writes in handoff/ :  1-source-first/ (no judgement in it)   and   2-compare-after/ (records, proposals, summary counts).

    guarded.sh review data/notes/temporal_review/build_review.py [--check]
"""
import collections, hashlib, json, pathlib, re, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); import pagetext as T
sys.path.insert(0, str(T.ROOT))
from src.parse.measure_temporal_status import WIDE
READER = "agent (Claude), 2026-12-29; not checked by a person"
KINDS = {"temporary_provision": "a rule or permission that the source gives for a limited time", "extension": "a later document prolongs a temporary provision",
         "historical": "tells of a measure or period that was over or is only reported", "compliance_deadline": "a day by which something must be done; the duty lasts after it",
         "reporting_period": "a period or date of an account or return, or the first period for which a lasting duty applies", "transitional": "steps or a grace period on the way to a lasting rule that the same passage gives, or treatment of an old stock",
         "permanent": "no limit of a rule: a word or date that only sounds like one (also: the date up to which a compilation is current)", "unresolved": "called temporary or limited, but the end is not in any source held"}
ORDER = ["temporary_provision", "extension", "unresolved", "transitional", "historical", "compliance_deadline", "reporting_period", "permanent"]

# ---------------------------------------------------------------- judgements: (documents, chunk or None, wording, kind, sub-kind, reason)
W = lambda s: re.compile(s, re.I)
AMENDED = {1699: "names the version of the 1998 Directions that is amended", 10422: "names the version of the Directions that is amended", 10336: "names the version of the Directions that is amended",
           709: "names the version of the 1998 Directions that is discussed", 9012: "page heading: the text includes amendments up to this day", 9080: "page heading: the text includes amendments up to this day",
           9079: "page heading: the text includes amendments up to this day", 8985: "page heading: the text includes amendments up to this day", 9082: "page heading: the text includes amendments up to this day",
           9833: "page heading: the text includes amendments up to this day", 1113: "page heading: the text includes amendments up to this day"}
PH = {9829, 9820, 9774, 9080}
J = [
 # live Directions
 ({12981}, "clau-46", W("temporary"), "permanent", "ordinary word", "'temporary liquidity constraints' describes the state of another lender that triggers an exception. The exception itself has no end."),
 ({12981, 13002, 13028, 13124, 13156}, None, W("sunset"), "unresolved", "end stated in a document not held", "The paragraph permits relief 'as specified under' the Trade Relief Measures Directions of 14 November 2025 and says that those contain a sunset clause. It gives no date, and those Directions are not in the corpus, so the last day cannot be stated and it cannot be said whether the relief had ended on 12 September 2026."),
 ({12977, 12952}, None, W("ending March 31, 2022"), "temporary_provision", "limited concession", "For security receipts held on 24 September 2021 the shortfall may be spread over five financial years, 'from FY 2021-22 till FY 2025-26'. This is a concession with its own end; valuation itself is not limited."),
 ({13156, 13124}, None, W("till June 06,? 2017"), "transitional", "treatment of an old stock", "The older ratios and risk weights apply to loans sanctioned until that day. The date selects loans. The treatment lasts as long as such loans exist, and the passage gives the general table beside it."),
 ({13156, 13124}, None, W("up to March 31, 2023"), "transitional", "treatment of an old stock", "The date selects loans: those sanctioned from 16 October 2020 to 31 March 2023 carry these risk weights. The window for new loans was over before the Directions were issued, and the treatment of the loans has no stated end. Cutting it would remove a rule that still applies to them."),
 ({13156, 13124}, None, W("temporary"), "unresolved", "called temporary, no end given", "Finance against fertilizer subsidy receivables is 'allowed as a purely temporary measure', with no date in this or any held document. The words stand in the text held as of 12 September 2026, so there is no ground to call it ended."),
 # 417
 ({417}, None, W("ending 30 September 2001"), "transitional", "trial run before the lasting system", "Sets a trial period before the system becomes fully operational. The lasting duty is in the next sentence."),
 ({417}, None, W("ending 31 March 2002"), "compliance_deadline", "start of full operation", "The guidelines 'should be fully operational by' this year end. The duty lasts after it."),
 ({417}, "clau-28", W("temporary|till March 31, 2002"), "temporary_provision", "limited discretion", "The discretion to work with a higher limit for 1-30/31 day mismatches is 'intended for a temporary period, i.e. till March 31, 2002'. The 15% limit itself has no end."),
 # corporate governance forms
 ({9819, 9775, 11137}, None, W("temporarily"), "permanent", "ordinary word", "A declaration form asks about regulators' orders that are 'temporarily stayed'. It describes a court order, not a rule of the Reserve Bank."),
 # micro finance
 ({9012, 8195}, None, W("special dispensation"), "transitional", "treatment of an old stock", "Assets existing on 1 January 2012 count as qualifying assets, run off on maturity and cannot be renewed. This ends asset by asset. The source gives no calendar end, and none is worked out here."),
 ({9012, 8195}, None, W("up to March 2017"), "temporary_provision", "limited concession, last step not clear", "Provisions on the Andhra Pradesh portfolio are added back to owned funds for the capital ratio, in steps that shrink over five years. The concession is limited, but the text and its Annex 3 do not settle the first day without it."),
 ({9012}, None, W("till March 31, 2014"), "historical", "earlier value told", "'The margin cap ... was 12 per cent till March 31, 2014'. The rule in force follows in the next sentence."),
 ({8195}, None, W("till March 31, 2014"), "transitional", "dated step, next value in the same passage", "The cap 'would be 12% till March 31, 2014. However, with effect from 1st April, 2014' other caps apply. The passage gives both periods itself, as in 9623 clause 4 of the first review, so nothing is left standing wrongly."),
 # phased definitions
 (PH, None, W("ending March 31, 201[678]"), "transitional", "phased steps to a lasting rule", "One value for each financial year, and the last holds 'for the financial year ending March 31, 2018 and thereafter'. Every step and the lasting rule stand in the same passage."),
 ({9829, 9080, 9830}, None, W("ending March 2014"), "reporting_period", "first period of a lasting duty", "Disclosure is required 'with effect from' this financial year. The date starts the duty."),
 ({9829, 9820, 9080, 9830}, None, W("cease to be applicable"), "permanent", "condition switched off for a class of loans", "A condition on the repayment period 'will cease to be applicable on any loan' covered by the circular. This removes a condition for a class of loans at once. It is no end by time."),
 # miscellaneous instructions, systemically important companies
 ({5073}, "clau-15", None, "reporting_period", "first return of a yearly duty", "'The first such return may be submitted for the year ending March 31, 2007'; the return is due every year."),
 ({5073}, "clau-19", None, "reporting_period", "first period of a lasting duty", "Additional disclosures are required 'from the year ending March 31, 2009'."),
 ({5073}, "clau-20", None, "historical", "earlier deadline told", "Tells that companies 'were advised' to have the 2001 guidelines in operation by the year ending March 31, 2002."),
 ({5073}, "clau-21", None, "reporting_period", "first period of a lasting duty", "Compilation of the returns starts 'with effect from the period ending September 30, 2008'."),
 ({5073}, "clau-23", None, "unresolved", "called temporary, no end given", "Restates the permission of 4716 to raise short-term foreign currency borrowings 'as a temporary measure'. The conditions are in Press Release 2008-2009/602, which is not held. No end is given."),
 ({5073}, "clau-25", None, "temporary_provision", "scheme with an end stated elsewhere", "Paragraph 32 restates the liquidity scheme of 4845. The word 'temporary' itself describes liquidity mismatches. The limit follows from 4845, to which the paragraph refers for details, and which ends the scheme in three steps."),
 ({5073}, "clau-26", None, "temporary_provision", "scheme with an end stated elsewhere", "Second half of paragraph 32: conditions, and 'The SPV will purchase the short term papers'. Same limit, from 4845."),
 ({5073}, "clau-27", None, "permanent", "ordinary word", "'temporary fluctuations' of a company's size. The rule for such a company has no end by date."),
 ({8160, 9005, 9835}, None, W("ending March 31, 2007"), "reporting_period", "first return of a yearly duty", "'The first such return was to be submitted for the year ending March 31, 2007'; the return is due every year."),
 ({8160, 9005}, None, W("ending March 31, 2009"), "reporting_period", "first period of a lasting duty", "Additional disclosures are required 'from the year ending March 31, 2009'."),
 ({8160, 9005, 9835}, None, W("temporary"), "permanent", "ordinary word", "'temporary fluctuations' of a company's size. The rule for such a company has no end by date."),
 # miscellaneous instructions, all companies
 ({7394, 5845, 5072}, None, W("upto June 30, 20(12|10|09)"), "permanent", "date of a compilation", "Says which instructions were collected in the circular: those issued up to this day. It ends no rule."),
 ({7394}, None, W("temporary"), "permanent", "ordinary word", "'temporary parking of idle funds' describes a use of bank deposits."),
 ({7394, 5845, 5072}, None, W("ending March 31, 2009"), "reporting_period", "first period of a lasting duty", "The treatment of deferred tax applies 'with effect from the accounting year ending March 31, 2009'."),
 # wave 3
 ({1113}, None, W("ending (March 31, 1998|December 31, 2002)"), "reporting_period", "first return of a recurring duty", "The return is due 'commencing from' this half-year or quarter, and again for each later one."),
 ({231}, None, W("ending"), "reporting_period", "first return of a recurring duty", "The half-yearly return is due 'commencing from the half year ending March 31, 1998'."),
 ({199}, None, W("expired"), "historical", "statutory period told", "Tells that the three years which the RBI Act gave to reach the minimum owned funds 'has since expired on January 10, 2000'. The circular sets the rule that follows from it."),
 ({12823, 12670, 12476, 12280, 12218, 9843, 8994, 8115, 7395}, None, W("up to"), "permanent", "date of a compilation", "The covering letter says that the Master Circular collects instructions issued up to this day. It ends no rule."),
 ({6586, 5063, 5092, 5089, 5082, 8162, 8168, 7323, 5809, 9838}, None, W("up to (30th )?June"), "permanent", "date of a compilation", "Says up to which day the Master Circular was brought up to date. It ends no rule."),
 ({6574, 5804, 6565, 5811, 6576, 5805, 6585, 5806, 7322, 7403, 7409, 7410}, None, W("up ?to June 30"), "permanent", "date of a compilation", "Title of the reproduced notification 'as amended up to' this day. It ends no rule."),
 (set(AMENDED), None, W("up ?to"), "permanent", "date of a version", None),
 ({1330}, None, W("ending 31 March 2002"), "historical", "earlier deadline told", "Tells of the 2001 guidelines. The page is a draft for comments (`regulatory_status.jsonl`), and no part of it is a rule."),
 ({1330}, None, W("ending (April 30|March 31), 2009"), "reporting_period", "first period of a proposed duty", "First month or year of a proposed duty to report. The page is a draft for comments (`regulatory_status.jsonl`), and no part of it is a rule."),
 ({4395}, None, W("ending March 31, 2009|ending September 30, 2008"), "reporting_period", "first period of a lasting duty", "First period for which the disclosure or the return is required."),
 ({4395}, None, W("ending March 31, 2002"), "historical", "earlier deadline told", "Tells that companies 'were advised' to have the 2001 guidelines in operation by the year ending March 31, 2002."),
 ({9824, 10622, 9068, 8162}, None, W("ending March 31, 2013"), "reporting_period", "first return of a yearly duty", "A yearly review 'every year starting from the year ending March 31, 2013'."),
 ({12382}, None, W("till November 30, 2022"), "transitional", "grace period before a lasting duty", "Lenders get time until this day to bring existing loans into line. The same sentence gives the duty that holds afterwards."),
 ({5809, 8168}, None, W("for a period of ten years"), "permanent", "length of a duty", "Records are kept for ten years from a transaction or from the end of a relationship. Each record has its own period; the rule has no end."),
 ({9828, 9079}, None, W("till March 31, 2016"), "transitional", "interim rule, next rule in the same passage", "Until this day unrated asset finance companies may renew deposits. The sentence before it says what holds 'thereafter'. The same text was judged so in the first review (9623 clause 4)."),
 ({3618}, None, W("ending 31st March 2001"), "reporting_period", "first period of a lasting duty", "From this accounting year the return uses the balance sheet of the same date."),
 ({12179}, None, W("for a period of five years"), "permanent", "length of a duty", "A company classified in the Upper Layer stays under its rules for at least five years 'from its classification'. The period runs for each company; the rule has no end."),
]

# ---------------------------------------------------------------- confirmed temporary provisions
P = [
 {"provision_id": "TP-1", "document_id": 417, "chunks": ["417::clau-28"], "scope": "part of paragraph 7.6: its last two sentences", "whole_document": False,
  "what": "a non-banking company may work with a mismatch limit above 15% for 1-30/31 days if its Board approves it",
  "quotes": [(417, "If an NBFC, in view of its current asset -liability profile and the consequential structural mismatches, needs higher tolerance level, it could operate with higher limit sanctioned by its Board / Management Committee giving specific reasons on the need for such higher limit. The discretion to allow a higher tolerance level is intended for a temporary period, i.e. till March 31, 2002.")],
  "commencement": {"date": "2001-06-27", "basis": "assumed: the issue date. The document states no commencement"}, "last_applicable_day": "2002-03-31", "last_day_basis": "stated", "first_ineligible_day": "2002-04-01",
  "end_state": "stated", "applies_to": "NBFCs with assets of Rs. 100 crore, or public deposits of Rs. 20 crore or more, on their audited balance sheet as of 31 March 2001 (paragraph 2)",
  "conditions": ["approval by the Board or Management Committee", "specific reasons for the need"], "extensions_found": [],
  "looked_for_extensions": "the words of the provision in all 294 parsed texts (only 417 holds them) and asset-liability titles in the three withdrawal lists (none is a later circular to non-banking companies about this limit)",
  "uncertainty": "Whether RBI prolonged the discretion in a document that is not held is not known. Later circulars on the subject for this group (5072, 5845, 7394) speak of the system without this discretion, which proves nothing about its end.", "part_that_stands": "the rest of paragraph 7.6, with the 15% limit"},
 {"provision_id": "TP-2", "document_id": 12952, "chunks": ["12952::clau-2.15"], "scope": "part of paragraph 83: items (i) and (iii) of the proviso", "whole_document": False,
  "what": "an NBFC may spread the valuation shortfall on security receipts that it held on 24 September 2021 over five financial years",
  "quotes": [(12952, "may be provided over a five-year period starting with the financial year ending March 31, 2022 – i.e. from FY 2021-22 till FY 2025-26"), (12952, "Provided that in respect of valuation of investment in SRs outstanding in the books of NBFCs, as on September 24, 2021, the following treatment shall be applicable"),
             (12952, "the provisioning made in each of the financial years in compliance of sub-clause (a) above is not less than one fifth of the required provisioning on this count")],
  "commencement": {"date": "2021-04-01", "basis": "computed: first day of FY 2021-22, the first year named. The Directions that now carry the text are of 28 November 2025"}, "last_applicable_day": "2026-03-31", "last_day_basis": "computed: the last day of FY 2025-26, the last year named. The source names the year, not the day", "first_ineligible_day": "2026-04-01",
  "end_state": "stated", "applies_to": "NBFCs, for security receipts outstanding in their books on 24 September 2021", "conditions": ["at least one fifth of the required provisioning in each financial year", "a plan approved by the board", "later valuation strictly by the Directions"],
  "extensions_found": [], "looked_for_extensions": "the page held was updated by RBI on 1 July 2026, after the last year named, and the proviso is the same as in the version of 28 November 2025 (`live_versions/12952_209.html`). No extension there. The older circular 'Provisioning Requirement for Investment in Security Receipts (SRs)' of 28 June 2022 (Id 12346) is in the official list and not held",
  "uncertainty": "The accounts of FY 2025-26 are closed after 31 March 2026, so an entry for that year can still be made later. Item (iii) speaks of 'sub-clause (a)', which does not exist in this numbering; it is read as item (i).", "part_that_stands": "items (ii) and (iv) of the proviso and all other paragraphs of the passage"},
 {"provision_id": "TP-3", "document_id": 12977, "chunks": ["12977::clau-2.14"], "scope": "part of paragraph 82: items (i) and (iii) of the proviso", "whole_document": False,
  "what": "an All India Financial Institution may spread the valuation shortfall on security receipts that it held on 24 September 2021 over five financial years",
  "quotes": [(12977, "may be provided over a five-year period starting with the financial year ending March 31, 2022 – i.e. from FY 2021-22 till FY 2025-26"), (12977, "Provided that in respect of valuation of investment in SRs outstanding in the books of AIFIs, as on September 24, 2021, the following treatment shall be applicable"),
             (12977, "the provisioning made in each of the financial years in compliance of sub-clause (a) above is not less than one fifth of the required provisioning on this count")],
  "commencement": {"date": "2021-04-01", "basis": "computed: first day of FY 2021-22, the first year named. The Directions that now carry the text are of 28 November 2025"}, "last_applicable_day": "2026-03-31", "last_day_basis": "computed: the last day of FY 2025-26, the last year named. The source names the year, not the day", "first_ineligible_day": "2026-04-01",
  "end_state": "stated", "applies_to": "All India Financial Institutions, for security receipts outstanding in their books on 24 September 2021", "conditions": ["at least one fifth of the required provisioning in each financial year", "a plan approved by the board", "later valuation strictly by the Directions"],
  "extensions_found": [], "looked_for_extensions": "the page as held on 12 September 2026 shows no update date and prints the proviso unchanged. No older version of it is held",
  "uncertainty": "As for 12952. In addition no version after 31 March 2026 is dated on this page.", "part_that_stands": "items (ii) and (iv) of the proviso and all other paragraphs of the passage"},
 {"provision_id": "TP-4", "document_id": 5073, "chunks": ["5073::clau-25", "5073::clau-26"], "scope": "the whole of paragraph 32", "whole_document": False,
  "what": "a special purpose vehicle buys short-term paper of systemically important non-deposit taking companies",
  "quotes": [(5073, "The Government of India has approved a scheme for providing liquidity support to eligible NBFCs-ND-SI through a Special Purpose Vehicle (SPV) for meeting the temporary liquidity mismatches in the operations."),
             (5073, "The SPV will purchase the short term papers from eligible NBFCs-ND-SI to meet temporary liquidity mismatches. (Details are given in DNBS (PD) CC.No.136 /03.10.001/2008-09 dated February 18, 2009 )"),
             (4845, "The facility would not be available for any paper issued after March 31, 2009 and the SPV would cease to make fresh purchases after June 30, 2009 and would recover all dues by September 30, 2009.")],
  "commencement": {"date": "2009-02-18", "basis": "issue date of 4845, the circular restated. 5073 is of 1 July 2009"}, "last_applicable_day": "2009-09-30", "last_day_basis": "stated in 4845, not in 5073: the last of its three steps, as in the registered row of 4845", "first_ineligible_day": None,
  "end_state": "not_established", "applies_to": "NBFCs-ND-SI that meet the three conditions of the paragraph", "conditions": ["capital ratio as per the guidelines", "net profit in the two preceding years", "net non-performing assets of not more than 5 percent"],
  "extensions_found": [], "looked_for_extensions": "the scheme's words and the number CC.No.136 in all 294 parsed texts; the title in the withdrawal lists. 5825 (1 July 2010) and 8160 (1 July 2013) name the circular in their list only and no longer describe the scheme",
  "uncertainty": "5073 is dated 1 July 2009, one day after purchases were to stop, and says 'will purchase'. Either the text was out of date when issued, or the dates had been moved by a document that is not held. The sources held do not decide this.", "part_that_stands": "all other paragraphs of 5073"},
 {"provision_id": "TP-5", "document_id": 8195, "chunks": ["8195::clau-8.1"], "scope": "part of the note on capital adequacy: the add-back for the Andhra Pradesh portfolio", "whole_document": False,
  "what": "a micro finance company may add provisions on its Andhra Pradesh portfolio back to owned funds when it works out its capital ratio",
  "quotes": [(8195, "This add-back would be progressively reduced by 20 per cent each year i.e. up to March 2017."), (8195, "there shall be progressive reduction in such recognition of the provisions for AP portfolio equally over a period of 5 years"), (8195, "2016-17 -19 20 1 18 17 100 20 2017-18 -2 0 -2 15 17 100 0")],
  "commencement": {"date": "2013-03-31", "basis": "stated: 'as on March 31, 2013'"}, "last_applicable_day": "2017-03-31", "last_day_basis": "computed from 'up to March 2017'; Annex 3 still adds back 20 for 2016-17", "first_ineligible_day": None,
  "end_state": "not_established", "applies_to": "NBFC-MFIs with provisions on a portfolio in Andhra Pradesh", "conditions": ["no write-back or phased provisioning", "15 per cent on the portfolio as described in the note"],
  "extensions_found": [], "looked_for_extensions": "the words of the provision in all 294 parsed texts. 9012 repeats it, 9913 refers to it. The later editions (2015-16, updated 20 April 2016) are in the official list and not held",
  "uncertainty": "The text says 'up to March 2017'; Annex 3 shows 20 for 2016-17 and nothing for 2017-18. Whether the last 20 per cent held during FY 2017-18, until the next balance sheet, is not said.", "part_that_stands": "the 15 per cent ratio and the rest of the note"},
 {"provision_id": "TP-6", "document_id": 9012, "chunks": ["9012::clau-7"], "scope": "item c. of the note on capital adequacy: the add-back for the Andhra Pradesh portfolio", "whole_document": False,
  "what": "a micro finance company may add provisions on its Andhra Pradesh portfolio back to owned funds when it works out its capital ratio",
  "quotes": [(9012, "This add-back would be progressively reduced by 20 per cent each year i.e. up to March 2017."), (9012, "there shall be progressive reduction in such recognition of the provisions for AP portfolio equally over a period of 5 years"), (9012, "2016-17 -19 20 1 18 17 100 20 2017-18 -2 0 -2 15 17 100 0")],
  "commencement": {"date": "2013-03-31", "basis": "stated: 'as on March 31, 2013'"}, "last_applicable_day": "2017-03-31", "last_day_basis": "computed from 'up to March 2017'; Annex 3 still adds back 20 for 2016-17", "first_ineligible_day": None,
  "end_state": "not_established", "applies_to": "NBFC-MFIs with provisions on a portfolio in Andhra Pradesh", "conditions": ["no write-back or phased provisioning", "15 per cent on the portfolio as described in the note"],
  "extensions_found": [], "looked_for_extensions": "as for 8195", "uncertainty": "As for 8195. The page holds amendments up to 25 May 2015.", "part_that_stands": "the 15 per cent ratio and the rest of the note"},
]
U = [
 {"case_id": "UN-1", "documents": [12981, 13002, 13028, 13124, 13156], "chunks": ["12981::clau-50", "13002::clau-55", "13028::clau-66", "13124::clau-145", "13156::clau-155"], "quote": "The Directions inter alia include a defined sunset clause for the measures.",
  "missing": "Reserve Bank of India (Trade Relief Measures) Directions, 2025, dated 14 November 2025, and any later change to them", "why_it_matters": "the text is offered as a rule on 12 September 2026, and the relief may have ended before that day"},
 {"case_id": "UN-2", "documents": [13124, 13156], "chunks": ["13124::clau-159", "13156::clau-169"], "quote": "It is clarified that the facility is being allowed as a purely temporary measure",
  "missing": "a source that gives an end. The official list names older circulars titled 'Financing of Fertiliser Subsidy Receivables' (1992 to 1994) without a link; they are not held", "why_it_matters": "little: RBI printed the permission again in the Directions of 28 November 2025, updated 15 July 2026"},
 {"case_id": "UN-3", "documents": [5073], "chunks": ["5073::clau-23"], "quote": "have been permitted, as a temporary measure, to raise foreign currency short term borrowings under the approval route",
  "missing": "RBI Press Release 2008-2009/602 of 31 October 2008 and any later one that ended the measure", "why_it_matters": "the permission is offered as a rule until 28 November 2025. 5825 (1 July 2010) no longer holds the paragraph, which is a sign but gives no day"},
]
OBS = {
 8195: ["'at 12% for the year 2011-2012 only. Thereafter they have to maintain CRAR at 15%': a limited value outside the scan's wordings. The same passage gives the next value.", "'Rs.2 crore till further notice' for the North Eastern Region: open-ended, no end stated."],
 9012: ["'at 12% for the year 2011-2012 only. Thereafter they have to maintain CRAR at 15%': a limited value outside the scan's wordings. The same passage gives the next value.", "'Rs.2 crore till further notice' for the North Eastern Region: open-ended, no end stated."],
 5073: ["Paragraph 25 defers the capital ratios of 12 and 15 per cent to 31 March 2010 and 31 March 2011. That moves a deadline to comply and is no end of a rule. The deferring circular (CC.No.138 of 24 April 2009) is not held."],
 4395: ["Paragraph 4 sets the ratios for 31 March 2009 and 31 March 2010. 5073 tells that both were deferred by a year. This is an amendment of a deadline, outside this review."],
 12179: ["Government companies 'will not be placed in the Upper Layer till further notice': open-ended, no end stated."],
 8168: ["Reports on CD 'as presently required till further notice': open-ended, no end stated."],
}

# ---------------------------------------------------------------- sources
load = lambda n: [json.loads(x) for x in (T.ROOT / "data/parsed" / n).read_text(encoding="utf-8").splitlines() if x.strip()]
docs = {d["id"]: d for f in ("documents.jsonl", "live_documents.jsonl") for d in load(f)}
chunks = {c["chunk_id"]: c for f in ("chunks.jsonl", "live_chunks.jsonl") for c in load(f)}
entries = [json.loads(x) for x in (T.ROOT / "data/index/v3/search_entries.jsonl").read_text(encoding="utf-8").splitlines()]
n_entries = collections.Counter(e["document_id"] for e in entries)
inv = json.loads((T.ROOT / "data/notes/temporal_review_inventory.json").read_text(encoding="utf-8"))["inventory"]
sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()


def sentence(t, s, e, limit=420):
    a = max((m.end() for m in re.finditer(r"(?<![A-Z]\.)(?<!No)(?<!Rs)(?<!viz)(?<!i\.e)[.;:]\s+(?=[A-Z0-9(\"'])", t[max(0, s - limit):s])), default=0) + max(0, s - limit)
    m = re.search(r"(?<!No)(?<!Rs)(?<!viz)(?<!i\.e)[.;]\s+(?=[A-Z0-9(\"'])", t[e:e + limit])
    return a, e + (m.start() + 1 if m else min(limit, len(t) - e))


def located(quote_doc, quote):
    hits = T.find(quote_doc, quote)
    if not hits:
        raise SystemExit(f"quotation not on the page of {quote_doc}: {quote[:80]}")
    s, e = hits[0]
    return {"document_id": quote_doc, "quote": T.page(quote_doc)[0][s:e], "page": T.page(quote_doc)[2], "page_sha256": T.page(quote_doc)[1], "characters_in_page_text": [s, e], "times_on_page": len(hits)}


def judge(i, chunk, wording):
    hit = [j for j in J if i in j[0] and (j[1] is None or chunk == f"{i}::{j[1]}") and (j[2] is None or j[2].search(wording))]
    if not hit:
        raise SystemExit(f"no judgement: {i} {chunk} {wording}")
    used.add(J.index(hit[0]))
    k, sub, why = hit[0][3:]
    return k, sub, why or f"'{wording}' {AMENDED[i]}. It ends no rule."


used, records, packet = set(), [], []
for x in inv:
    i, d = x["document_id"], docs[x["document_id"]]
    text, page_sha, page_path = T.page(i)
    rows, blind = [], []
    for c in (c for c in chunks.values() if c["document_id"] == i):
        for m in WIDE.finditer(c["text"]):
            w = " ".join(m[0].split())
            got = T.find(i, c["text"][max(0, m.start() - 90):m.end() + 40]) or T.find(i, c["text"][max(0, m.start() - 30):m.end()]) or T.find(i, m[0])
            if not got:
                raise SystemExit(f"wording not on the page: {i} {w}")
            s0, e0 = got[0]
            near = [p for p in T.find(i, m[0]) if s0 <= p[0] and p[1] <= e0 + 1] or T.find(i, m[0])
            before = len(T.squash(c["text"][max(0, m.start() - 90):m.start()]))
            s, e = min(near, key=lambda p: abs(len(T.squash(text[s0:p[0]])) - before))
            a, b = sentence(text, s, e)
            kind, sub, why = judge(i, c["chunk_id"], w)
            rows.append({"n": len(rows) + 1, "chunk_id": c["chunk_id"], "wording": w, "at": [s, e], "kind": kind, "sub_kind": sub, "reason": why, "source_sentence": text[a:b], "sentence_at": [a, b], "sentence_in_parsed_passage": T.squash(text[a:b]) in T.squash(c["text"])})
            blind.append({"n": len(blind) + 1, "chunk_id": c["chunk_id"], "wording": w, "at": [s, e], "passage_at": [max(0, s - 900), min(len(text), e + 900)], "passage": text[max(0, s - 900):e + 900]})
    if [(r["chunk_id"], r["wording"]) for r in rows] != [(h["chunk_id"], h["wording"]) for h in x["hits"]]:
        raise SystemExit(f"{i}: wordings differ from the inventory")
    kinds = {r["kind"] for r in rows}
    ref = {"document_id": i, "official_reference": d["dept_ref"], "rbi_ref": d["rbi_ref"], "title": d["title"], "issue_date": d["issue_date"], "issue_date_source": d["issue_date_source"], "url": d["url"], "page": page_path, "page_sha256": page_sha, "live": x["live"], "revised_page": d["mutable"], "wave": x["wave"]}
    records.append({**ref, "category": next(k for k in ORDER if k in kinds), "kinds": dict(sorted(collections.Counter(r["kind"] for r in rows).items())), "search_entries_now": n_entries[i],
                    "temporary_provisions": [p["provision_id"] for p in P if p["document_id"] == i], "unresolved_cases": [u["case_id"] for u in U if i in u["documents"]], "observations": OBS.get(i, []), "wordings": rows, "read_by": READER,
                    "limits": "judged on the wordings of the inventory and the text around them; the rest of the document was not read line by line"})
    packet.append({**ref, "characters_of_page_text": len(text), "wordings": blind})
if set(range(len(J))) - used:
    raise SystemExit(f"judgements without a wording: {[J[k][:3] for k in set(range(len(J))) - used]}")
if {r["document_id"] for r in records if "temporary_provision" in r["kinds"]} != {p["document_id"] for p in P} or {i for u in U for i in u["documents"]} != {r["document_id"] for r in records if "unresolved" in r["kinds"]}:
    raise SystemExit("provisions or open cases do not match the judgements")

provisions = [{**{k: v for k, v in p.items() if k != "quotes"}, "official_reference": docs[p["document_id"]]["dept_ref"], "title": docs[p["document_id"]]["title"], "evidence": [located(*q) for q in p["quotes"]],
               "effect_so_far": "none: proposed only", "read_by": READER} for p in P]
unresolved = [{**{k: v for k, v in u.items() if k != "quote"}, "evidence": [located(i, u["quote"]) for i in u["documents"]], "state": "unresolved; neither permanent nor ended", "read_by": READER} for u in U]

# ---------------------------------------------------------------- proposed registry rows
by_chunk = collections.defaultdict(list)
for e in entries:
    by_chunk[e["chunk_id"]].append(e)
window = lambda c: [{"entry_id": e["entry_id"], "eligible": next(w["intervals"] for w in e["windows"] if w["config"] == "dates_and_graph")} for e in by_chunk[c]]
SPANS = {"417::clau-28": [("7.6-higher-limit", "If an NBFC, in view of its current", "till March 31, 2002.")],
         "12952::clau-2.15": [("83-proviso-i", "(i) The difference between the carrying value", "till FY 2025-26."), ("83-proviso-iii", "(iii) NBFCs concerned shall put in place", "required provisioning on this count.")],
         "12977::clau-2.14": [("82-proviso-i", "(i) The difference between the carrying value", "till FY 2025-26."), ("82-proviso-iii", "(iii) AIFIs concerned shall put in place", "required provisioning on this count.")],
         "8195::clau-8.1": [("ap-add-back", "5 For the calculation of CRAR, the provisioning", "phased provisioning is permissible.")], "9012::clau-7": [("ap-add-back", "5 c. For the calculation of CRAR", "phased provisioning is permissible.")]}
changes, new_texts = [], []
for p in provisions:
    for c in p["chunks"]:
        t = chunks[c]["text"]
        cut = []
        for name, a, b in SPANS.get(c, []):
            s = t.index(a); e = t.index(b, s) + len(b)
            cut.append((name, s, e))
        entry = by_chunk[c][0] if by_chunk[c] else None
        usable = entry is not None
        whole = not cut
        applied = "not_applied" if not usable else "chunk_end" if whole else "pending_embedding"
        rest = None
        if usable and cut:
            segs, at = [], entry["source_segments"][0][0]
            for _, s, e in cut:
                segs.append([at, s]); at = e
            segs.append([at, entry["source_segments"][-1][1]])
            segs = [g for g in segs if g[1] > g[0]]
            rest = "".join(t[a:b] for a, b in segs)          # as build_search_entries joins them: nothing trimmed
            new_texts.append({"chunk_id": c, "source_segments": segs, "characters": len(rest), "expected_text_sha256": sha(rest), "expected_text": rest, "eligible_from": "2002-04-01" if c.startswith("417") else "2026-09-12 (first day for which the page's text is held)",
                              "whole_text_after_the_change": "eligible until 2002-03-31" if c.startswith("417") else "never eligible: its last day lies before the first day for which the page's text is held"})
        for name, s, e in cut or [(None, None, None)]:
            changes.append({"change_id": f"PC-{len(changes) + 1:02d}", "action": "add a row", "row_id": c + (f"#{name}" if name else ""), "from": p["provision_id"], "document_id": p["document_id"], "official_reference": p["official_reference"], "chunk_id": c,
                            "scope": "chunk" if whole else "provision", "start_char": s, "end_char": e, "text": None if s is None else t[s:e], "end_state": p["end_state"], "last_day": p["last_applicable_day"], "last_day_basis": p["last_day_basis"],
                            "valid_until_if_accepted": {"2002-03-31": "2002-04-01", "2026-03-31": "2026-04-01", "2009-09-30": "2009-10-01", "2017-03-31": "2017-04-01"}[p["last_applicable_day"]], "applied": applied, "evidence": p["evidence"],
                            "eligibility_now": window(c), "expected_effect": {"chunk_end": "the entry is no longer eligible after the last day", "not_applied": "none: the document has no search entry (a revised page of a withdrawn circular is never eligible). The row is a record",
                                                                              "pending_embedding": "none until the shortened text has an embedding; then the lapsed words are no longer offered after the last day"}[applied],
                            "not_affected": p["part_that_stands"], "shortened_text_needed": applied == "pending_embedding", "new_embedding_needed": applied == "pending_embedding", "open_question": p["uncertainty"]})
for u in unresolved:
    for ev, c in zip(u["evidence"], [next(c for c in u["chunks"] if c.startswith(f"{i}::")) for i in u["documents"]]):
        if T.squash(ev["quote"]) not in T.squash(chunks[c]["text"]):
            raise SystemExit(f"{c}: quotation not in the parsed passage")
        changes.append({"change_id": f"PC-{len(changes) + 1:02d}", "action": "add a row", "row_id": c, "from": u["case_id"], "document_id": ev["document_id"], "official_reference": docs[ev["document_id"]]["dept_ref"], "chunk_id": c, "scope": "chunk", "start_char": None, "end_char": None, "text": None,
                        "end_state": "no_date_in_source", "last_day": None, "last_day_basis": None, "valid_until_if_accepted": None, "applied": "not_applied", "evidence": [ev], "eligibility_now": window(c),
                        "expected_effect": "no change of eligibility; a reader can be told that the measure is limited and that its end is not held, as for 4716", "not_affected": "everything", "shortened_text_needed": False, "new_embedding_needed": False, "open_question": "missing: " + u["missing"]})
questions = [{"entry": "4845::docu-0", "registered_as": "stated, last day 2009-09-30", "question": "5073 (1 July 2009) still says that the SPV 'will purchase', one day after 4845 ends the purchases. Should the end of 4845 be `not_established` as proposed here for 5073?", "effect_on_eligibility": "none: both states end on the same day; only the reason shown to the reader differs", "change_proposed": "none without a further source"},
             {"entry": "4716::docu-0", "registered_as": "no_date_in_source", "question": "none: the row proposed for 5073 paragraph 30 has the same state", "effect_on_eligibility": "none", "change_proposed": "none"},
             {"entry": "9623::clau-4 (read and not registered)", "registered_as": "stays whole, because the passage gives both periods", "question": "none: 9079 and 9828 hold the same text and are judged the same way", "effect_on_eligibility": "none", "change_proposed": "none"}]
docs_by = collections.Counter(r["category"] for r in records); words_by = collections.Counter(w["kind"] for r in records for w in r["wordings"])
units = sum(c["applied"] == "pending_embedding" for c in changes)
whole_kept = sum(n["chunk_id"].startswith("417") for n in new_texts)
summary = {"what": "review of the 76 candidate documents for temporary validity; by an agent, not checked by a person, nothing applied", "documents": len(records), "wordings": sum(len(r["wordings"]) for r in records),
           "places_on_the_pages": len({(r["document_id"], *w["at"]) for r in records for w in r["wordings"]}), "passages": len({w["chunk_id"] for r in records for w in r["wordings"]}), "category_rule": "a document has the first category of this list that one of its wordings has: " + " > ".join(ORDER), "kinds": KINDS,
           "documents_by_category": {k: {"count": docs_by[k], "documents": [r["document_id"] for r in records if r["category"] == k]} for k in ORDER}, "wordings_by_kind": {k: words_by[k] for k in ORDER},
           "reconciled": {"documents": f"{' + '.join(str(docs_by[k]) for k in ORDER)} = {sum(docs_by.values())}", "wordings": f"{' + '.join(str(words_by[k]) for k in ORDER)} = {sum(words_by.values())}", "same_ids_as_inventory": sorted(r["document_id"] for r in records) == sorted(x["document_id"] for x in inv)},
           "documents_without_any_search_entry": [r["document_id"] for r in records if not r["search_entries_now"]], "temporary_provisions": len(provisions), "extensions": 0, "unresolved_cases": len(unresolved),
           "proposed_rows": {"all": len(changes), "documents": sorted({c["document_id"] for c in changes}), **dict(collections.Counter(c["applied"] for c in changes))},
           "estimate_for_a_next_index": {"basis": "worked out from the entries of index revision 3 without running a model; the builder may differ", "entries_now": len(entries), "entries_expected": len(entries) + whole_kept, "new_provision_units": units, "new_embeddings": len(new_texts),
                                         "entries_that_only_end_earlier": [c["row_id"] for c in changes if c["applied"] == "chunk_end"], "texts": [{k: v for k, v in n.items() if k != "expected_text"} for n in new_texts],
                                         "eligible_on_the_snapshot_2026_09_12": "1,001 before and after in number; two of them with a shortened text (12952, 12977)"}}

dump = lambda v: json.dumps(v, ensure_ascii=False, indent=1) + "\n"
lines = lambda v: "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in v)
template = [{"document_id": r["document_id"], "category": None, "wordings": [{"n": w["n"], "chunk_id": w["chunk_id"], "wording": w["wording"], "kind": None, "reason": None, "last_day": None, "first_day_out": None, "date_basis": None} for w in r["wordings"]], "notes": None} for r in packet]
OUT = {"1-source-first/source_packet.jsonl": lines(packet), "1-source-first/judgement_template.jsonl": lines(template), "2-compare-after/review_records.jsonl": lines(records), "2-compare-after/temporary_provisions.json": dump(provisions),
       "2-compare-after/unresolved_cases.json": dump(unresolved), "2-compare-after/proposed_registry_changes.json": dump({"status": "PROPOSED. Not applied to data/parsed/temporary_validity.jsonl", "registry_now": {"path": "data/parsed/temporary_validity.jsonl", "sha256": sha((T.ROOT / "data/parsed/temporary_validity.jsonl").read_bytes()), "rows": 10},
       "existing_rows_changed": 0, "changes": changes, "expected_shortened_texts": new_texts, "questions_about_reviewed_entries": questions}), "2-compare-after/summary.json": dump(summary)}
bad = 0
for name, text in OUT.items():
    f = HERE / "handoff" / name
    if "--check" in sys.argv:
        ok = f.exists() and f.read_text(encoding="utf-8") == text
        bad += not ok; print("ok     " if ok else "DIFFERS", name)
    else:
        f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text, encoding="utf-8", newline="\n")
print(dump({k: v for k, v in summary.items() if k != "kinds"}))
print("sentences not wholly inside the parsed passage:", [(r["document_id"], w["n"]) for r in records for w in r["wordings"] if not w["sentence_in_parsed_passage"]])
sys.exit(bool(bad))
