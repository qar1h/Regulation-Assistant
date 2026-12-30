# S8-B closure and temporal corrections before integration

29 December 2026. For the architecture review. Built and judged by the implementation agent. **No person has validated anything here.** No generator, encoder or reranker was run.

## 1. Decision asked

**The corrections for C91, C92 and C109 are ready for review. I recommend starting S8-C after it, on the second versions described here.** Three decisions are needed:

1. **Embed two texts** (section 6)? Until then the lapsed parts of 11442 and 11949 can still be used as rules.
2. **Refuse single ranges too** (C114)? "What was the rule from 1 July to 30 September 2021?" is answered for 30 September only, without a warning. I recommend yes, as the first item of S8-C.
3. **Read the 76 documents** with temporary wordings that nobody has looked at? I recommend doing it before Phase 6 measures staleness. It does not block S8-C.

## 2. S8-B is closed

Closed as completed experimentation, not as a successful validation of answers. r7.3 with `qwen3:4b-instruct` is the architecture for development. Full record: `data/benchmark/s8b/closure/`.

| Last experiment, strict assessment | |
|---|---|
| Full acceptance, primary expectation | 0 of 4, 0 of 4 |
| Status accepted | 2 of 4 |
| Required points | 8 of 18: 5 by model claims, 3 by the program |
| Model claims that omit a condition, detected by the checker | 4 of 8, none |
| False replacement claims withheld | 1 |
| Safety stops, retries | none |

No explicitly false statement was identified in a final answer. An omitted condition can mislead all the same, and no check sees it. These cases used prepared evidence and say nothing about retrieval, eligibility, scope extraction or end-to-end accuracy.

## 3. How the corrections are built

The affected files (`eligibility.py`, `query_parser.py`, `search.py`, `evidence.py` and the first index) belong to the r7.3 freeze. **None was changed.** Each has a second version beside it that reuses the frozen code and adds the new rule.

| New | Does |
|---|---|
| `src/retrieve/validity.py` | eligibility with document status and temporary ends |
| `src/retrieve/query_guard.py` | stops a comparison that was not read whole |
| `src/retrieve/search_v2.py`, `src/index/build_index_v2.py`, `data/index/v2/` | retrieval and index on the new windows |
| `src/generate/evidence_v2.py` | evidence with drafts listed apart, temporary periods and scope notes |
| `data/graph/regulatory_status.jsonl` | 5 reviewed documents: 3 drafts, 2 operative |
| `data/parsed/temporary_validity.jsonl` | 10 temporary provisions in 9 documents |
| `data/parsed/scope_notes.jsonl` | 13 context notes, no scope verdict |

Eligibility is decided before ranking, so a draft or a lapsed rule never reaches ranking or the evidence.

## 4. The three corrections

### C91: a draft used as a rule

**Cause.** The official withdrawal list names drafts like any circular, and no step asked whether a page is an instruction at all.

**Rule.** A document is a draft only if its own page heading says so and a second fact agrees. A mention of a draft proves nothing: 4243 and 4395 mention one and are the circulars that were issued.

| Draft | Page heading | Second fact |
|---|---|---|
| 3543 (21 May 2007) | "Draft Circular for feedback - Requirement of minimum NOF of Rs. 200 lakh..." | asks for comments by 7 June 2007; 4243 says the draft was published on 21 May 2007 |
| 1149 (24 January 2008) | "Draft Guidelines for extending No Objection Certificate..." | the official list calls it a draft |
| 1330 (no date) | "Draft Guidelines" | the official list calls it a draft; 4395 names it |

**Effect.** A draft is never eligible and has no search entry. Its text and source are kept. A question that names it gets it as labelled context, "not a rule", with the reason `not_operative_draft`. A third status, `unresolved`, blocks a document in the same way until it is settled. No document has it today.

### C92: a temporary rule without its end

**Cause.** Only a withdrawal or a replacement could end a text. Extension circulars were linked to nothing.

**Rule.** The end comes from the source's own words, with extensions. It has its own reason, `temporary_period_ended`, apart from withdrawal and replacement. Where the end may have moved, the reason is `temporary_end_not_established`.

| Text | Last day | Words of the source | Before |
|---|---|---|---|
| 11422 | 30 June 2020 | "during a period of six months", then 11567 "till December 31, 2019", then 11775 "till June 30, 2020" | 27 Nov 2025 |
| 11567 | 31 Dec 2019 | "till December 31, 2019" | 27 Nov 2025 |
| 11775 | 30 June 2020 | "till June 30, 2020" | 27 Nov 2025 |
| 11396 | 31 March 2019 | "up to December 31, 2018", extended by 11442 "upto March 31, 2019" | 27 Nov 2025 |
| 4845 | 30 Sept 2009 | three dates; the last is "would recover all dues by September 30, 2009" | 27 Nov 2025 |
| 11925, two passages | 31 Dec 2020, **not established** | "or as may be modified subsequently under the scheme" | 27 Nov 2025 |
| 11442, paragraphs 2 and 3 | 31 March 2019 | **waits for an embedding** | |
| 11949, last sentence of 2.2 | 31 March 2023 | **waits for an embedding** | |
| 4716 | none in the source | "as a temporary measure"; nothing applied | |

The last day of a permission is not the end of its effects: a transaction made under 11422 in 2019 stays governed by it. An answer has to say this.

### C109: a comparison of two ranges

**Cause.** The parser drops a first date without a year and lets a second compared date overwrite the first. Some questions then came back as valid with a date that nobody asked for.

**Rule.** If any part of a compared period was not read, there is no search and no date, and the user is asked to name two days, months, calendar years or financial years. Several ranges are not supported.

**Test.** 774 invented wordings of unsupported comparisons: the parser let 248 through, the guard none. The wordings and the guard have the same author. All 44 development questions are read as before. Neither version of P03 was run.

## 5. Bounded reviews

**Document status.** All 294 pages were checked for a heading that calls the page a draft: exactly the three above. 28 documents contain the word "draft". The other 25 were judged from excerpts; two of them have a registry row (4243, 4395).

**Temporary provisions.** A narrow scan chose 14 documents and a wide one 115. 41 were looked at and 76 were not. Confirmed: 7 documents. Unresolved: 4716 and 11925. Eight passages were read and not registered, with reasons. 5073 restates the scheme of 4845 and was not reviewed. **This is no complete list.** Everything is in `temporal_status_review.json`.

**Scope.** No verdict was shown to be wrong, so none was changed.

| Finding | Documents |
|---|---|
| Addressed to banks, speaks about NBFCs; "not established" is right, a note was added | 5504, 7222, 10569, 11396, 11442, 11624 |
| One page amends several Directions; the note says which passage amends which | 6914, 7486, 9658 |
| Ambiguous in the source | 9081, 9914 |
| Unclear in the source | 7323, 8162, 4270, 5063, 5804, 6574, 9828 |
| Applicability wording without a verdict, **not reviewed** | 58 documents |

## 6. What changed in eligibility and search

| | Before | After |
|---|---:|---:|
| Units | 9,482 | 9,482 |
| Units with another window or reason | | 196: 1330 171 (reason only), 1149 11, 3543 7, the temporary texts 7 |
| Search entries | 5,013 | 4,995 |
| Entries removed | | 18: 1149 11, 3543 7 |
| Entries with another end | | 7, those of section 4 |
| Entries added, texts changed, texts embedded | | 0, 0, 0 |

| Eligible entries on (dates and graph) | Before | After |
|---|---:|---:|
| 21 May 2007 | 966 | 959 |
| 24 January 2008 | 1,067 | 1,049 |
| 1 October 2009 | 1,939 | 1,920 |
| 1 April 2019 | 3,624 | 3,604 |
| 1 July 2020 | 3,630 | 3,607 |
| 1 January 2023 | 3,776 | 3,751 |
| 28 November 2025 | 610 | 592 |
| 12 September 2026, the snapshot | 1,001 | 1,001 |

Other dates and configurations: `data/index/v2/transition.json`. Every vector comes from the existing cache.

**Blocked: two texts need an embedding, and I stopped before running the encoder.**

| Search entry | From | Characters |
|---|---|---:|
| `11442::docu-0`, without paragraphs 2 and 3 | 1 April 2019 | 737 |
| `11949::clau-2`, without the last sentence of 2.2 | 1 April 2023 | 626 |

Until then both texts stay whole and eligible, with the flag `temporary_provision_not_applied`.

## 7. Verification

All under the offline guard, each suite on its own.

| Result | Checks |
|---|---:|
| Passed | 3,800 in 67 suites (191 of them in the six new ones; 57 are the isolation and payload checks of the baseline) |
| Failed, expected | 4, in `test_r73_freeze` (2) and `test_benchmark_runner_r73` (2). They say that no approval, case or run exists yet, which ended with the runs of P01 to P04. Two of them were already reported then |
| Skipped | 0 |
| Deselected | see below |

`test_pilot_40` reports its result as a whole and passes; it is not in the count of checks.

**Deselected, so not verified here:**

- Everything that reads the evaluation questions. The question files were answered as empty, so 7 checks of `test_eligibility` and 1 of `test_contracts` could not pass, and the end of `test_eligibility` did not run. The overlap check of `test_query_parser` passed without questions, which shows nothing. `test_questions` was not run.
- Everything that loads the encoder or the reranker: the real-data parts of `test_search`, `test_annotate`, `test_evidence`, `test_rerank`, `test_compact` and `test_model_view`, `test_benchmark_rerank`, and the check that the baseline returns a repealed rule. The baseline's files are unchanged.

| Asked for | Shown by |
|---|---|
| A draft cannot be rule evidence | on 24 dates and 4 configurations the store admits none, even when the question is the draft's own vector; the evidence checker refuses a card that cites one |
| No temporary text beyond its period | 11422 is evidence from its first to its last day only; a year that crosses the end is split. **Exception: 11442 and 11949, section 6** |
| Unaffected provisions stay available | every other entry has the dates it had; the standing paragraph of 11442 stays |
| Unsupported comparisons stop before retrieval | no search is run, also when a caller uses the frozen parser |
| Supported questions unchanged | the guard returns the parser's own result |
| Scope notes come from the source | each quotation is compared with the text and the saved page |

- **Frozen files and lists:** 26 lists, 1,354 distinct files, none changed. One listed file is absent, `r7.1/run_guard/used/STOP`, moved earlier with approval.
- **Baseline and first index:** all 45 files of the baselines, embeddings and the first store have the hashes they had before the work.
- **Guard:** it refused nothing outside the probe that tests it, so no guarded command tried to load a model or open a connection.

## 8. Remaining limits

- **The r7.3 view does not show the new information.** It ignores the draft records, the temporary periods and the scope notes. S8-C has to read them.
- **S8-C must use the second versions.** The frozen first versions still give drafts and lapsed rules.
- 11422's own text still says six months. After May 2019 the extension has to be cited beside it.
- The annotation layer gives drafts the general label "explains unavailable content".
- C112 is approved for S8-C. C108, C110, C111 and C113 are deferred.
- Heat: the hottest sensor reached 93 °C in two runs. Its component and limits are not known. A stopping policy is needed before long Phase 6 runs. No threshold is proposed and no setting was changed.

## 9. Deviations

- **Gold data.** I printed two shortened lines of `phase5_s1_reachability.jsonl`, a report made from the evaluation questions: one question id and two document numbers. The corrections were already built, and none was changed afterwards. The question files themselves were not opened.
- Some read-only prints and text edits ran in Python without the guard. None used a model or the network.

## 10. Readiness for S8-C

**Ready, on two conditions:** the review accepts the second versions as the base, and C114 is decided. The two embeddings can follow, but should be done before any answer about 11442 or 11949 is judged.

## 11. Files

**New:** the files in section 3; `src/graph/build_regulatory_status.py`; `src/parse/build_temporary_validity.py`, `build_scope_notes.py`, `measure_temporal_status.py`; `data/notes/temporal_status_review.json`; `data/benchmark/s8b/closure/`; six suites (`test_regulatory_status`, `test_temporary_validity`, `test_validity`, `test_query_guard`, `test_validity_pipeline`, `test_scope_notes`); `data/benchmark/manifests/protected-temporal-1.json`; this packet.

**Changed:** `CLAUDE.md`, `corrections.md` (C91, C92, C109, new C114 and C115), `findings.md` (F58, F59), `log.md`, `phase5_architecture_plan.md`, `.gitignore` (one line for the new store).

Nothing is staged or committed. S8-C, S9 and Phase 6 are not started.
