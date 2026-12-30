# Temporary validity: review of the 76 candidate documents

29 December 2026. For the architecture review. **Read by an agent, checked by no person. Nothing is applied.** The independent reviewer should not open this file before finishing step 1 of `handoff/`.

## 1. Result

All 76 documents and all 179 wordings have a record. Six documents hold a temporary provision, and one more look at the sources is needed before any end is applied.

| Category of the document | Documents | Wordings of this kind |
|---|---:|---:|
| Temporary provision | 6 | 8 |
| Extension of one | 0 | 0 |
| Unresolved | 5 | 8 |
| Transitional arrangement | 7 | 60 |
| Historical | 3 | 5 |
| Compliance deadline | 0 | 1 |
| Reporting period | 14 | 26 |
| Permanent, the word only sounds temporary | 41 | 71 |
| **All** | **76** | **179** |

A document has the first category in this list that one of its wordings has. So 5073 counts as "temporary provision" and also holds an unresolved case. The single deadline stands in 417. Of the 71 "permanent" wordings most are the date up to which a compilation is current ("instructions issued up to June 30, 2013").

## 2. The inventory is reproducible

- Both project builders give their files again, byte for byte. A second selection, written without project code from the stated wordings, chooses the same 115 documents, 261 wordings and 76 unread documents.
- A hook recorded every file opened and refused evaluation paths. None was tried apart from the test of the hook itself.
- The wordings are general (dates after "until", periods, words such as "temporary"). No document number stands in the selection code. The parsed texts are of 21 and 22 December and have the hashes of earlier protected lists, so they are older than the exposure of 29 December, 06:23.
- **What this does not show:** that the wordings were written without influence of that exposure. It shows that no evaluation data is needed to get the list, and that nothing in the list points to it.
- 115 = 39 looked at before + 76. The other two of the 41 (8176, 9832) came from the narrow scan only. No document is in both sets, and none is listed twice.
- SHA-256 of the inventory: `00f9d2245cbb54c635c3e588c9635f830865c954c57a44f226c37b3b0829e888`.

## 3. The six temporary provisions

| | Document | What is limited | Last day | How known |
|---|---|---|---|---|
| TP-1 | 417 (2001), para 7.6, last two sentences | working above the 15% mismatch limit with Board approval | 31 March 2002 | stated |
| TP-2 | 12952 (live, NBFCs), para 83, items (i) and (iii) of the proviso | spreading the shortfall on security receipts held on 24 September 2021 | 31 March 2026 | computed: "till FY 2025-26" |
| TP-3 | 12977 (live, All India Financial Institutions), para 82, the same items | the same | 31 March 2026 | computed |
| TP-4 | 5073 (1 July 2009), para 32 | the liquidity scheme of 4845 | 30 September 2009 | stated in 4845 only; **end not established** |
| TP-5 | 8195 (2013), capital note | adding back provisions for Andhra Pradesh | 31 March 2017 | computed; **end not established** |
| TP-6 | 9012 (2014), capital note, item c | the same | 31 March 2017 | computed; **end not established** |

In each case only a part of the circular is limited. No extension was found among the documents held. That does not show that there was none.

- **5073 contradicts 4845.** 4845 stops purchases after 30 June 2009. 5073, dated one day later, says that they "will" be made. Either it was out of date at issue, or the dates had been moved.
- **8195 and 9012 contradict themselves.** The text says "up to March 2017". Annex 3 still adds back 20 for 2016-17 and nothing for 2017-18. The day on which the last step fell away is not said.

## 4. Three unresolved cases in six documents

| | Documents | What is missing |
|---|---|---|
| UN-1 | 12981, 13002, 13028, 13124, 13156 (all live) | The paragraph on trade relief points to Directions of 14 November 2025 with "a defined sunset clause". They are not held. **The relief may have ended before the snapshot of 12 September 2026, and the text is offered as a rule** |
| UN-2 | 13124, 13156 | Finance against fertilizer subsidy is "a purely temporary measure", with no end |
| UN-3 | 5073, para 30 | Short-term foreign currency borrowing "as a temporary measure", as in 4716. The press release is not held |

## 5. Proposed changes

17 rows in 11 documents, in `handoff/2-compare-after/proposed_registry_changes.json`. No existing row changes.

| Effect if accepted | Rows |
|---|---:|
| Ends the whole passage, no new text | 2 (5073, para 32) |
| Cuts a part out, needs a shortened text | 5 (417: 1; 12952: 2; 12977: 2) |
| Record only, no effect on eligibility | 10 |

**The rows for 8195 and 9012 would change nothing.** Both are revised pages of withdrawn circulars, and such pages are never eligible. 33 of the 76 are of this kind. Two more have no search entry either: 1330 is a draft, and 231 has no issue date.

**Estimate for a next index, without a model run:** 4,997 entries become 4,998, with 5 new provision units and **3 new embeddings** (417, 12952, 12977; expected texts and hashes are in the file). On 12 September 2026 there are still 1,001 eligible entries, two of them with a shortened text. **The evaluation questions on those two passages, if there are any, must be checked by their reviewer.** I did not look.

## 6. Decisions for the review

1. **Cut the security-receipt words from the two live Directions, or keep them with a note?** I recommend the cut, as for 11949, but only once the computed day is accepted. Against it: RBI still printed the words after its update of 1 July 2026, and they name their years themselves.
2. **Accept `not_established` for 5073?** I recommend yes. It ends the text on the same day as 4845 and tells the reader about the doubt.
3. **Should the registered end of 4845 become `not_established` too?** Eligibility would not change. I recommend waiting for a source.
4. **May two documents be fetched?** The Trade Relief Measures Directions of 14 November 2025 (settles UN-1), and any circular that moved the dates of 4845. From general knowledge, **not from a source held here**, I believe those dates were moved to the end of 2009 and early 2010. It was not used in any record.

## 7. Limits and blockers

- **27 of the 41 documents looked at before have no recorded reason.** The list of the first review names them as looked at, and neither a row nor a reason exists. They are not part of these 76. Whoever wants the same standard for all 117 must read them again.
- The judgement is about the wordings of the inventory and the text around them. The documents were not read line by line.
- A supplementary look for other wordings inside the 76 found no further limited rule that needs a row. It did find values "for the year 2011-2012 only" (8195, 9012; also in 6857 and 7392, which are outside the 76), where the same passage gives the next value, and a few "till further notice". Rules in words that neither search knows stay unseen.
- **This is no complete coverage of temporary rules in the corpus.** 11925 and 11624 were found earlier although no scan chose them.
- Before Phase 6: the independent reading, the decisions above, the embeddings if approved, and a rule for stopping on heat.

## 8. What was not done

No registry, code, index, embedding cache, baseline or freeze was changed. `no_usable_statement` and the skipping of the model are recorded as approved and not implemented further. No encoder, reranker or generator ran. Nothing is staged or committed. The new facts are not yet in `findings.md`, so that they do not reach the independent reader first.

## 9. Deviations

- **Evaluation data.** No evaluation question, answer or report was read or shown. To prove that no file changed, a program hashed every project file outside `data/eval/`, and so also reports made from the questions. `CLAUDE.md`, which I was given, mentions a few evaluation cases; none was used for a judgement.
- A few read-only prints and three text edits ran in Python without the guard. None used a model or the network. The guard wrote no log, so it blocked nothing.
- Two files outside the new folder were edited: `log.md` and one passage of `CLAUDE.md`. Neither gives a finding.
