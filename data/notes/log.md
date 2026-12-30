# Working log

Running record of what was fetched, what was decided, and what was dropped.
Append at the bottom; newest last. Every entry gets a date.

Log at minimum: searches run and with which settings, how many results each
gave, what was dropped and why, and any hand-verification done.

---

## 2026-09-06 — Phase 0 start

- Repo scaffolded: directory tree, `config.yaml`, `.gitignore`, README with an
  empty ablation table, stub modules under `src/`.
- Scope confirmed: digital lending pilot only (~30-60 circulars, 2020-present).
  No expansion to the NBFC corpus until phases 0-7 pass end to end.
- Nothing fetched yet.

### Known before starting (from CLAUDE.md — do not rediscover)

- RBI search does **not** index repealed circulars. Historical documents must
  come from the withdrawal list plus direct `Id=` URLs, never from search.
- The corpus is built on **circulars** (immutable), not Master Directions
  (edited in place, old text gone).
- The withdrawal list says what was withdrawn, not what replaced it. The
  replacement side has to come from Master Direction annexes.

### Seed chain for the pilot

| Date | Document | Id | Status |
|---|---|---|---|
| Sept 2022 | Guidelines on Digital Lending | 12382 | repealed, repeal banner on page |
| June 2023 | Guidelines on Default Loss Guarantee | ? | repealed |
| May 2025 | RBI (Digital Lending) Directions, 2025 | 12848 | repealed Nov 2025 |
| Nov 2025 | Consolidated Master Directions (RBI/2025-26/100) | 13170 | current |

Id 12848 carries three different effective dates — 8 May 2025 for most
provisions, 1 November 2025 for multi-lender arrangements, 15 June 2025 for DLA
reporting. Best clause-level temporal test case in the corpus.

### Open questions

- Id for the June 2023 Default Loss Guarantee guidelines — not yet looked up.
- Whether the withdrawal list page renders all three tables server-side or
  needs pagination handling.

---

## 2026-09-07 — Phase 0 fetch + HTML investigation

### Fetch
- venv created (Python 3.11.9); requests, beautifulsoup4, lxml, pandas,
  python-dateutil, tqdm installed.
- Patched `data/lists/fetch.py`: `time.sleep(1.5)` was inside the success path
  only, so 404s and `too_short` responses fired with no delay. Moved to a
  `finally` block so the 1.5 s applies to every request. Original kept as
  `fetch.py.orig`. No other change.
- Ran `fetch.py data/lists/pilot_ids.txt data/raw/circulars`.
  **281/281 ok, 0 failures, 12m37s** (~2.7 s/doc). Log: `data/notes/fetch_log.tsv`.
- Nothing refetched; the cache check means re-running is free.

### Size check
Zero files under 10 KB. Smallest 105 KB, median 119 KB, largest 383 KB — RBI's
nav chrome alone is ~100 KB, so file size cannot detect empty pages here. The
working signal is extracted body length. 8 documents are content-free PDF
shells (`1330`, `2034`, `455`, `2961`, `2962`, `2963`, `2964`, `2967`).

### Investigation
Full write-up in `data/notes/html_structure.md`. Scan outputs:
`structure_scan.csv` (36 cols x 281), `quality_scan.csv`, `inplace_edits.csv`,
`date_mismatch.csv`. Exploration script kept at
`notebooks/explore_structure.py` — exploration only, not the pipeline.

Headlines:
- `table.td` holds the content; all nav/footer falls outside it. But 11 files
  have no `table.td` — anchor on `div#NotificationUser` (present in all 281).
- Repeal is marked by a **watermark image in the `table.td` style attribute**
  (268/281), not by wording. Only 2 files carry a red banner paragraph, and
  only those 2 name their replacement.
- Both free supersession sources are id-linked: the banner `a.links` href, and
  the Annex III repeal table inside the superseding document.
- `class="head"` clause headings exist only from 2012 — absent in 131 of 281
  documents (47%), which is the main obstacle to clause-level chunking.
- 12848's three effective dates are all in ONE sentence under
  `2. Short title and commencement`, expressed as pointers to para 6 and
  para 17, with the default given as "immediately" (no date literal).

### Open decisions for the user
1. **In-place edited documents.** 53 of 281 (19%) carry `Updated as on` stamps
   and 106 (38%) are titled Master Direction/Circular. CLAUDE.md §3 says build
   on circulars precisely because they are immutable. For these the fetched
   HTML is today's text, not the text as of the issue date. Three options
   listed in html_structure.md §11; none chosen.
2. **35 date mismatches** between `pilot_targets.csv:date_iso` and the page
   header date; 21 are in-place edited docs where the CSV holds an update date
   and the page holds the issue date (`12030`: 2025-05-05 vs 2021-02-17).
3. **13 documents on the withdrawal list with no watermark** — list/page
   disagreement, needs a hand-check.
4. Pilot composition: `pilot_targets.csv` is 278 `2_nbfc_wider` and only 3
   `1_digital_lending`, whereas CLAUDE.md §4 says run phases 0-7 on the digital
   lending pilot first.

### Corrections to CLAUDE.md assumptions found in the data
- §6 note D ("no superseded-by column, replacement must come from annexes"):
  true for the official list, but superseding circulars carry an id-linked
  repeal annex, and 2 withdrawn pages link forward to their replacement.
- §10 pattern list is missing `stands amended` (31 files — more common than
  `in partial modification of` at 9), the misspellings `supercession` /
  `superceded` (11 files), and `is being modified accordingly` (2 files).
- §10 also needs a false-positive guard: `stands withdrawn` matches regulatory
  return forms (`NBS-5 stands withdrawn`), not circulars.

## 2026-09-11 — Phase 3 baseline built and verified naive

- `src/baseline/naive_rag.py --build`: 6,270 flat 1,000-char chunks from all
  281 fetched pages (shells and wrong-endpoint copies included on purpose),
  `BAAI/bge-m3`, `max_seq_length=512`, batch 32. **2h11m on CPU.** A first
  attempt at the default 8,192 window was killed at 5% when the session ended;
  capping the window did not change speed much (~40 s/batch of 32 vs ~20 s per
  16), so the cost is model compute, not padding.
- `tests/test_baseline_naivety.py` **PASS**: isolation (AST scan), naivety
  (repealed 12382 at rank 2 for "current digital lending rules"; repealed
  12514 at rank 1 for DLG), payload (`doc_id, chunk_ix, text` only).
- Observation: the corpus has no live document, so item A of CLAUDE.md §6 must
  be collected before staleness can be measured. See findings.md F5.

## 2026-09-12 — live Master Directions collected (CLAUDE.md §6 item A)

- `data/lists/live_targets.csv` — 13 user-supplied IDs, columns
  `doc_id, url, source_list, expected_status, provenance`. **Kept separate from
  `pilot_targets.csv`**: different provenance (hand-supplied vs official
  withdrawal lists) and different reliability, so the files are not merged.
- Fetched to `data/raw/live/` with the existing `fetch.py`, 13/13 ok, 1.5 s
  delay. IDs came without URLs, so per C6 the titles were checked against the
  expected document type rather than assuming the endpoint — all 13 are genuine
  post-consolidation Directions.
- `src/parse/build_live_documents.py` → `data/parsed/live_documents.jsonl`.
  `mutable: true`, `text_as_of: 2026-09-12`, `status: "live"` set by fiat as
  instructed; the detected values are retained alongside as `detected_mutable`
  and `detected_status` so an assertion/page disagreement stays visible.
- Live assertion corroborated: **0 of 13 carry a withdrawal watermark**, none
  has a repeal banner.
- 12 issued 2025-11-28 (the consolidation date); `13294` is a Feb-2026
  amendment, not a consolidated Direction — noted, kept.
- Two findings and one correction came out of this: **F6** (RBI publishes
  previous versions — the old text is NOT gone), **F7** (the rename breaks the
  §3 mutability test), **C11** (reference format changed, `dept_ref` was null
  12/13; fix also recovered 23 documents in the 281).
- Regression suite after the parser change: `test_pilot_40`, `test_date_guard`,
  `test_annex_detection` all PASS. The 281 corpus is unchanged apart from
  `dept_ref` gains.

## 2026-09-12 (later) — mutability rule replaced, null audit, coverage, version pilot

- **Task 1.** §3 mutability rule replaced with two pieces of evidence (update
  stamps OR a Previous Versions link); the title test is gone. 281 corpus:
  **123/158 → 62/219**, 61 documents reclassified mutable to immutable, all via
  the dropped title test. `12848` has neither signal: never revised, so our
  copy IS the 8 May 2025 text and its commencement parsing is sound.
  Retraction logged as C12.
- **Task 2.** `src/parse/null_audit.py` + `tests/test_null_rates.py`. Audited
  288 non-shell documents across both corpora. One field clusters by era
  (`rbi_ref`, 100% null pre-2004) and it is known and explained. Verified the
  test would have caught C11: with the old regex `dept_ref` was 18.8% null
  against a 12% ceiling, so it would have failed.
- **Task 3.** `src/graph/coverage.py`. **0 of 275** withdrawn documents reach a
  live one. Cause established as structural (F8): RBI publishes no crosswalk,
  and the omnibus circular merges "consolidated" with "obsolete". Digital
  lending content IS present in the live set as `Chapter III` of the Credit
  Facilities Directions, so the link is recoverable by topic but must be
  labelled inferred.
- **Task 4.** `src/collect/fetch_versions.py` + `src/graph/version_diff.py`.
  15 versions across 8 live Directions. Mechanism works; **no threshold moved**
  in the sample — reported as such rather than dressed up (F9).
- Two self-inflicted slips worth noting: the first value-change run reported
  false positives because the number pattern matched date fragments, and a
  patch script turned `\b` escapes into literal backspace bytes for the second
  time this project. Both caught before they reached a reported number.

## 2026-12-21 — data integrity repair (audit of 2026-12-20)

- Originals backed up to `data/backups/2026-12-21-phase1-repair/` (gitignored,
  with `SHA256SUMS`); commit `ef1e82a` also holds them.
- Fixed and logged as **C13–C17**: doc 419's date and five related date faults,
  text missing from chunks, wrong source URLs on four documents, misattributed
  effective dates, chunks left stale by the mutability change.
- Rebuilt in order: documents, live documents, commencement, chunks,
  relationships, coverage, null audit. **8,046 → 8,478 chunks**, text coverage
  **81.65% → 100%**, mutability mismatches **2,006 → 0**. Relationships still
  646, same pairs. Coverage still 0 of 275 reaching a live document.
- Only 59 of 646 relationships have an effective date the source states (F10).
- New tests: `test_source_urls`, `test_chunk_coverage`, `test_commencement`,
  `test_rebuild_consistency`; `test_date_guard` extended. Nine old bugs were put
  back one at a time in a scratch copy and each made its test fail.
- Not touched: `data/raw/` (312 files) and `data/baseline/`, both confirmed by
  checksum. The Phase 3 baseline still indexes its own 6,270 chunks; the new
  chunks have no embeddings yet.
- `live_documents.jsonl` now takes `text_as_of` from the download date of the
  saved page. It used to take the day the script ran, so a rebuild would have
  claimed newer text than we hold.

## 2026-12-21 (later) — Phase 2 relationship audit, repair and graph

- Originals backed up to `data/backups/2026-12-21-phase2-repair/` (gitignored,
  with `SHA256SUMS`).
- **Before:** 646 relationships, all labelled `superseded`; 311 "absent" from the
  official list; `build_graph.py` and `validate.py` were stubs;
  `validation_report.md` was an empty template.
- **What the audit found:** 511 are consolidation lists, 49 amendments, 31
  reprinted from older Directions (C18). List matching depended on punctuation
  (C19). One notification superseded itself and 24 relationships were missing
  (C20).
- **After:** 669 = 646 - 1 + 24. `consolidates` 511, `replaces` 104, `amends` 53,
  `partially_withdraws` 1. Sources: annex link only 560, prose only 91, hand-read
  only 10, unlinked annex row 4, annex row + hand-read 2, annex link + banner 2.
- **Official list:** 402 matched (347 by id, 55 by reference), 267 absent. One
  link conflict: 7394's row for CC 206 links to 6242; the list gives 6196.
- **Graph:** 465 nodes, 669 edges, 0 validation errors, 0 cycles, 0 duplicates,
  0 self-loops. 149 ids and 22 references point outside the corpus.
- **Phase 1's five date changes confirmed:** 419 (2001-06-27), 632 (2002-03-31),
  1281 (2003-07-31, three relationships).
- **Withdrawn to live:** still 0 of 275 (F8). No mapping created.
- No chunk `effective_to` or `superseded_by` was written (F11).
- New tests: `test_relationships`, `test_graph`. 19 defects were put back one at a
  time in a scratch copy and all 19 made a test fail.
- **Known gaps.** The LLM pass in `CLAUDE.md` §10 was never built. 253 unlinked rows in consolidation annexes are not records (first written as 221, C22).
  29 edge phrases have no resolved target. Repeals reprinted from older Directions
  were not added. Where one circular holds several notifications, the date is
  the document's. DFC.119 resolves to 1113, a copy amended to October 2002.

## 2026-12-21 (later still) — Phase 4 preparation

- Originals in `data/backups/2026-12-21-phase4-prep/` (gitignored, with checksums).
- `PROJECT_HANDOFF.md` was named in the brief. *(Corrected 2026-12-21: this said it was not on
  disk. The file exists locally but is not tracked in Git.)*
- **Relationships:** 669 → 676 (F13). 0 validation errors, 0 cycles.
- **Fetched, two pages, once each:** the Department of Supervision repeal circular
  (Id 13663) and its press release (63265), into `data/raw/withdrawal_circulars/`.
- **Withdrawal dates:** all 281 recorded, 0 unknown (F12).
- **Live chunks:** 1,001 from 13 Directions, 100% of the text, all at `structural`.
  12952 and 12977 have two headings each, so one clause runs to about 20 parts.
- **Second baseline:** `data/baseline_live/`, 7,877 rows. The first 6,270 are the first
  baseline's rows and vectors, copied. 1,607 live rows were embedded with the same
  model and settings. Re-embedding 24 rows of each part gave a similarity of 1.000000.
- **Partial pages:** 12030 and 12550 carry `content_incomplete`.
- **Questions:** 200 + 15, and an audit of the eight drafts (F14).
- **New tests:** `test_withdrawals`, `test_live_corpus`, `test_questions`. All 14 suites
  pass. `test_null_rates` rewrites `null_audit.csv`; it gained one row for the new
  field and the order of tied rows changed.
- **Not done, on purpose:** retriever, answer generator, scoring, any evaluation run.

## 2026-12-21 (review) — Human decisions on TRAP-01 to TRAP-10

- Originals in `data/backups/2026-12-21-trap-01-10-decisions/` (gitignored, with checksums).
- **Reworded:** TRAP-01 and TRAP-02 (total consumption loans, no bullet-repayment loan).
  **Evidence or answer corrected:** TRAP-03, TRAP-07, TRAP-08 (C28). **Kept:** TRAP-04, 05, 09, 10.
- **Replaced:** TRAP-06 now asks how a gold loan is paid out. The disclosure question
  depended on paragraph 49, which points to a Direction we do not hold. Tried and dropped:
  the auction reserve price (in no live Direction we hold), the asset test for factors (a twin
  of TRAP-23) and gold below 22 carat (overlaps TRAP-03).
- **DIFF-13** corrected: the 2014 Directions leave out Primary Dealers (C29).
- **Dates and scope:** `data/eval/specs/9_dataset_notes.yaml`, written to
  `data/eval/dataset_notes.json`. The gold dates are attached to nine questions (C27).
- **Withdrawal events:** 353 → 352 (C26). Counts by date are still 220 / 50 / 11.
- **Endpoint scan:** 456 is the only list row in the corpus with the wrong endpoint. 74 links
  inside corpus pages use another endpoint for a number we hold, none of them
  `bs_viewcontent.aspx`. Whether those endpoints share numbers was not checked.
- **For the next batch:** TRAP-16 lists only 12848. The withdrawn 2022 guidelines (12382,
  paragraph 8) set a three-day minimum for loans of seven days or more. Not changed.
- **Not done, on purpose:** TRAP-11 onward, any evaluation run, embeddings, either baseline.

## 2026-12-21 (review, final TRAP-06 wording)

- Originals in `data/backups/2026-12-21-trap-06-final/` (gitignored, with checksums).
- **TRAP-06** now asks whether a gold loan of ₹1.5 lakh must be disbursed only by cheque. The
  answer is no. It does not say that cheques are prohibited or that electronic transfer is
  required. Paragraph 47 is now quoted in full.
- **Date provenance:** 8679's date quotation is about the LTV ratio, not the cheque rule. The
  passage now carries a note saying so. When the cheque rule began is unknown, because we do
  not hold the circular of 16 September 2013.
- **DIFF-13** kept as corrected in C29, with a test for the Primary Dealer exception.
- Neither question is marked as human reviewed.

## 2026-12-21 (review, TRAP-06 evidence precision)

- Originals in `data/backups/2026-12-21-trap-06-evidence-precision/` (gitignored, with checksums).
- **TRAP-06** now asks what paragraphs 46 and 47 require. The answer says they do not themselves
  state a cheque-only requirement, and that the passages we hold do not show whether or how the
  earlier instruction was withdrawn. It claims no abolition.
- **8679's label** changed from `different_answer` to `earlier_instruction_not_restated`, a new
  value. Its dates and date note are unchanged. The 2013 circular stays a recorded gap.
- Neither TRAP-06 nor DIFF-13 is marked as human reviewed.

## 2026-12-22 — Human decisions on TRAP-11 to TRAP-20

- Originals in `data/backups/2026-12-22-trap-11-20-decisions/` (gitignored, with checksums).
  The review packet is `data/notes/phase4_trap_11_20_review.md`.
- **New label `silent_on_point`** for an older passage on the subject that sets no rule on the
  point asked. Used for 12514 (TRAP-13), 12382 (TRAP-15), 9180 and 9082 (TRAP-20). Existing
  labels keep their meaning.
- **`stale_risk` replaces `stale_text_gives_same_answer`** on every trap (C32). The 22
  unreviewed traps map without loss from their `same` flag (`basis: unreviewed_flag`). TRAP-06
  now reads `answer: no`, which is what its decision said. Its old flag (false) read as a
  stale-answer trap. No stale-answer rate is computed.
- **Withdrawn passages added:** 12848 to TRAP-11, 12, 14, 15, 17 (and labelled on 13, 16, 18);
  12382 para 8 to TRAP-16; 12514 para 11 to TRAP-13; 9658, 9080, 9829, 9830, 9082, 9774, 9820
  to TRAP-19; 9080, 9773, 9774, 9820, 9829, 9830, 9180, 9082 to TRAP-20. Every quotation was
  checked by the builder.
- **Left out on purpose:** 9773 from TRAP-19, because it prints the rule without the threshold
  but its footnote cites a notification that has it. Also 11137 (TRAP-14, 15), 9838 (TRAP-17)
  and 12382 para 15 (TRAP-11), all `not_comparable` in the packet: they would add no risk.
- **12514's base (TRAP-11)** is `different_answer`, provisional. The cap, the entities, the
  implicit-guarantee sentence and the exclusions are the same. Only the base is worded
  differently, and 12514 does not define it.
- **Reworded:** TRAP-16 (a 30-day loan), TRAP-20 (an NBFC of ₹100 crore or more). **Longer
  answers:** TRAP-11, 14, 19. **Kept:** TRAP-12, 13, 15, 17, 18 answers.
- **Dates:** 12848 para 6 now 1 November 2025 in TRAP-18 and INF-03 (C30), with a builder
  check. 12382 commencement now `stated` (C31); parser changed and the chain rebuilt.
  `coverage.csv` was stale and is now current (C33).
- **Tests:** 14 suites pass. `test_questions` passes 65 checks, 20 of them new; `test_commencement`
  covers 12382.
- **Not done, on purpose:** TRAP-21 onward, any evaluation run, embeddings, either baseline,
  raw files, source lists. Nothing staged or committed. No question is marked human reviewed.

## 2026-12-22 (later) — Evidence audit: TRAP-19, 9773, TRAP-11, coverage test

- Originals in `data/backups/2026-12-22-evidence-audit/` (gitignored, with checksums and git status).
- **TRAP-19 (C34):** paragraph 3(2)(ii) of 12957 applies paragraph 106 as written, so the ₹100
  crore threshold binds core investment companies too. Answer reworded. Labels, passages and
  `stale_risk` unchanged.
- **9773 (F15):** its paragraph 23 prints notification 018 word for word, and its footnote cites
  017, which has the threshold. The raw page agrees with the parse. Still left out of TRAP-19.
  A marker for inconsistent passages is proposed but not built. TRAP-20's use of 9773 is
  unaffected.
- **TRAP-11:** the corpus holds no RBI Digital Lending FAQ. Searched the body text of all 294
  documents for "FAQ" and "Frequently Asked" (hits only in 9914, 12079 and 12256, none on
  DLG), and the links on 12382, 12514, 12848 and 12957 (site navigation only). The only
  explanation of the base is Annex II of 12848 and paragraph 24(3) of 12957. Their worked
  examples are dated April to October 2024, inside 12514's period, but neither says it
  describes 12514. 12514 never uses "disbursed" or "sanctioned". Still provisional; spec
  unchanged.
- **Coverage:** `src.graph.coverage` split into `load_inputs`, `build_table` and `main`. The
  written file is byte for byte the same. `test_rebuild_consistency` compares it with a fresh
  table (C33 follow-up).
- **Not done, on purpose:** any evaluation run, TRAP-21 onward, embeddings, either baseline,
  raw files. Nothing staged or committed. No question is marked human reviewed.

## 2026-12-22 (later still) — 9773 recorded as a source defect

- Originals in `data/backups/2026-12-22-9773-source-defect/` (gitignored, with checksums and git status).
- **Decision:** a defective source is not a stale one (F15). 9773 goes on TRAP-19 under
  `source_defects` with `evidence_quality: internally_inconsistent`. It has no comparison label
  and does not enter `stale_risk`.
- **Builder:** `source_defect()` checks every quotation, reads footnote 7's link to 9658 from the
  raw page, and requires the printed rule to be in notification 018 and not in 017. It rejects a
  defect with a label, of an unknown quality, also listed as evidence, with a wrong link, with the
  notifications swapped, or on a control question.
- **Output:** only TRAP-19 changed (`source_defects` added, `why` reworded). Its `stale_risk` is
  still citation yes, answer no. TRAP-20, TRAP-11 (provisional), TRAP-06 and DIFF-13 are unchanged.
- **Tests:** `test_questions` 86 checks (was 66). In a run with the builder patched to count the
  defect as a compared passage, the independence check fails as it should.
- **Not done, on purpose:** any evaluation run, TRAP-21 onward, embeddings, either baseline, raw
  files. Nothing staged or committed. No question is marked human reviewed.

## 2026-12-22 (evening) — TRAP-21 to TRAP-30 decisions applied

- Originals in `data/backups/2026-12-22-trap-21-30-decisions/` (gitignored), with
  `SHA256SUMS_before` for every project file, `SHA256SUMS_copies` and the git status before editing.
- **TRAP-21 (C35):** 12179 Annex 3.1(d) now dated 1 April 2022 from covering-letter paragraph 4,
  not the framework's 1 October 2022. Label `same_answer`. 12550 is a gap. Answer unchanged.
- **TRAP-22 (C36):** the answer now gives the issue-level (13156 para 426), issuer-level
  (para 439, one per cent of capital funds) and bank-level (para 436(2), 20 per cent of Tier 1)
  limits. 11407 is `same_answer`, so the answer risk is now no. Eight PCE and guarantees circulars
  are gaps.
- **TRAP-23:** 7395 (80 per cent, `different_answer`) and 12823 (50 per cent, `same_answer`)
  added beside 9843 (75 per cent). Date notes bound 75 to 50 per cent only between July 2015 and
  January 2022. Gaps: 10141, 7556, 4051. The question is mixed.
- **TRAP-24, 25, 30:** `same: true` became `cmp: same_answer`. Agreeing passages added: 45 (1999)
  to TRAP-24 and 12823 para 6.2 to TRAP-25. TRAP-30 has 12030 as a gap, and notes that the risk
  weight before 12 August 2024 is unknown.
- **TRAP-26:** 11925 (HFC 12 per cent as on 31 March 2019) added as `different_answer`, with a
  date note that it is a secondary statement and dates nothing. 1113 is `not_comparable`. Gaps:
  12030 and the October 2020 HFC circular. Review confidence stays medium. No `provisional` marker.
- **TRAP-27, 28, 29 → controls (F16):** their NBFC passages are `not_comparable`, and 9820
  para 10 is added to TRAP-29. They keep their ids, questions, answers and live evidence. The
  set now has 37 traps and 43 controls, and no traps were written in their place.
- **Builder:** reads provision-specific start dates from `dated_mentions` (one in the corpus,
  12179 para 3.1(d)). It refuses a reviewed trap with no passage on the point, and lets controls
  list only `not_comparable` withdrawn passages. INF-14 is flagged and deferred: a warning on
  every build.
- **Output:** exactly TRAP-21 to 30 changed in `questions.jsonl`. `questions_inferred.jsonl`,
  `draft_question_audit.jsonl` and `dataset_notes.json` are byte for byte unchanged.
- **New note:** `evaluator_requirements.md` (R1 to R8). Nothing in it is built.
- **Tests:** all 14 suites pass. `test_questions` runs 121 checks (was 86). With the provision-date
  check switched off in memory, 6 of them fail, as they should.
- **Not done, on purpose:** INF-11, INF-14 and UNA-07; TRAP-31 onward; replacement traps; any
  evaluation run; embeddings, either baseline, raw files. Nothing staged or committed. No question
  is marked human reviewed.

## 2026-12-22 (S0) — Phase 5 foundations: contracts and baseline isolation

- **Starting state.**
  - Git: 34 modified, 42 untracked, nothing staged.
  - 13 suites passed. `test_questions` crashed: with its output sent to a file, Windows printed in
    cp1252 and could not encode `₹`. Run with `PYTHONIOENCODING=utf-8`, it passed its 121 checks.
    All runs since use that setting and `HF_HUB_OFFLINE=1`.
- **Isolation (C37).** `test_baseline_naivety` now uses an allow-list: only `src.baseline` may be
  imported.
  - Imports are resolved to absolute names, so it catches the relative forms, dynamic loaders, and
    string paths to temporal code or data.
  - The checker is itself tested, including on a scratch copy of the baseline with a forbidden import
    added.
  - The payload check reads every row of both `data/baseline/` (6,270) and `data/baseline_live/`
    (7,877).
  - Naivety also runs on the live index. 12382 ranks 6th there, beside live 12957.
- **Contracts.** New `src/retrieve/contracts.py` defines `QueryPlan`, `RetrievalUnit`, `EvidenceCard`
  and `RunRow`. Supporting records: windows, ledger rows, answer output, rankings.
  - Built on standard-library dataclasses. No new dependency.
  - Holds the snapshot date (2026-09-12), decision B (mutable text not valid before `text_as_of`) and
    the approved closure correction: stated dates only by default; assumed and unavailable dates
    only in labelled configurations that can never be headline rows.
  - New `tests/test_contracts.py`: 184 checks. Every real chunk (9,479) fits `RetrievalUnit`.
    Vocabularies are checked against the data. With the closure rule, decision B or the
    filter-before-rank check removed in memory, 3, 1 and 5 checks fail.
- **Plan updated.** `phase5_architecture_plan.md` §6.1 and D3 carry the closure correction; §9 S0
  notes what was built.
- **Not done, on purpose:** no eligibility function, `units.jsonl`, index, embedding, model download,
  parser, retrieval, generation or evaluation run. No change to `config.yaml`: a snapshot entry there
  would contradict `dates.default_as_of: today`, one of the §2.7 items left for a separate task.
  `src/baseline/`, both stores and all raw, parsed, graph and evaluation data are byte for byte
  unchanged. Nothing staged or committed.
- **Open for review:** see the S0 report.
  - an `oracle` date source and the `RunKind` labels
  - the sensitivity configuration admitting all three bases
  - `as_of` never set for a month or year
  - refusals in plan §4.A that have no code yet

## 2026-12-22 (S1) — Phase 5 temporal eligibility and gold reachability

- **Starting state.** Git: 35 modified and 35 untracked entries, nothing staged. SHA-256 of 817 project files
  recorded first. No existing file needed a change except this log.
- **Eligibility.** New `src/retrieve/eligibility.py`. It applies seven rules in order: PDF shell,
  content only in a PDF, no start date, not yet in force, mutable text newer than the date,
  withdrawn from the first event, and closed by a replacement.
  - Each date gives one ledger row with its reason, the date it rests on, its basis and its
    configuration, plus every other reason that also holds.
  - A unit's window is precomputed per configuration. For every unit, configuration and change
    date (±1 day), `decide()` agrees with the window.
  - Closures follow the approved correction:
    - the default closes only on the 9 stated dates
    - the assumed and unavailable-date ones apply only in their labelled configurations
    - a relationship closes only if it is `replaces`, whole, direct and `closes_superseded`
  - Within the corpus the default closes 5 documents, the assumed-date configuration 12, and the
    sensitivity configuration 13.
  - Withdrawals name their circular by reference and leave `by_document_id` empty: 13170 is a
    `BS_CircularIndexDisplay` id (C6).
- **Units.** New `src/index/build_units.py` writes `data/index/units.jsonl`.
  - 9,479 units (8,478 withdrawn, 1,001 live) with the core text of each chunk and four windows.
    None was rejected.
  - Never eligible: 4,200 mutable withdrawn units (`text_newer_than_date`), 239 with no start date
    and 2 with content only in a PDF.
- **Gold reachability.** New `src/eval/gold_reachability.py` writes
  `data/notes/phase5_s1_reachability.md` and a `.jsonl`. Gated checks: 273 of 276 behave as
  required, identically under all four configurations. The three that do not:
  - PIT-30, the S2 case
  - DIFF-15 twice: the change reaches back before the amending circular was issued
  - Reported only: PIT-11 (supporting passage issued after the date), HIST-08 and HIST-11 (mutable,
    never eligible).
  - All 76 stale passages are excluded on the snapshot date.
- **Found.**
  - The planned S2 rule (the C35 expression, unwidened) does not find the provision dates of 480 and
    1080 ("on and from"), each a one-day exposure.
  - 229::clau-2 and clau-16 are paragraphs 2(1) and 2(6), whose start is the unknown issue date, yet
    they carry 1998-01-31.
- **Tests.** New `tests/test_eligibility.py`: 118 checks. All 16 suites pass. `test_null_rates` was
  run with its output redirected; that output was identical to the committed file.
- **Not done, on purpose:** no provision overlay, query parsing, embedding, index, retrieval,
  generation or evaluation run. No change to chunks, documents, commencement, withdrawals,
  relationships, questions, the baseline or its stores. Nothing staged or committed.

## 2026-12-22 (S2) — Phase 5 provision-date overlay and provision units

- **Starting state.** Git: 77 entries, nothing staged. SHA-256 of 475 project files recorded, and
  the 19 files to be changed copied, in `data/backups/2026-12-22-s2-provision-overlay/`
  (gitignored). All 16 suites passed before any change.
- **C35 moved.** `PROVISION_START`, `provision_starts` and `provision_ref` now live in
  `src/parse/provisions.py`. The text is byte-identical, and `build_questions` imports them. A
  rebuild of the questions gave byte-identical `questions.jsonl`, `questions_inferred.jsonl`,
  `draft_question_audit.jsonl` and `dataset_notes.json`. `test_questions` passes; its file is
  unchanged.
- **"On and from".** `ON_AND_FROM_START` is separate and narrow: a paragraph as subject, a
  commencement verb, then "on and from <date>". It scanned 294 documents, every commencement sentence
  and every dated mention: 0 hits. Measuring "on and from" dates later than their chunk's start found
  10 chunks in 6 documents. Each was read: 9 applied as `provision_date_unlocated`, 1 a
  cross-reference (F17).
- **Overlay.** `src/parse/build_provision_spans.py` writes `data/parsed/provision_spans.jsonl`, 20
  rows. Every reviewed quotation and date is checked against the text when it is built. Located
  spans are 12179 3.1(d) [1517, 1692), 12567 2C(a) [34, 520), 12721 I(f)(ii) [1979, 2224), and
  12256 5.3 and 9.3 (record only). 229 2(1) and 2(6) are whole chunks.
- **Eligibility.**
  - Rule 3a: `provision_start_unknown` for a span with no start.
  - Rule 4: `provision_not_yet` for a span.
  - Rule 4a: `provision_date_unlocated` for a raised chunk start.
  - The 225 exception is removed (C38).
  - `present()` implements the no-duplication rule.
  - S1's reason order is kept; the new reasons slot in between: not yet, unlocated, text newer.
- **Units.** 9,482, reproducible byte for byte. 36 S1 units changed:
  - 225 ×24, now never eligible
  - 9 raised starts
  - 3 parents flagged `contains_dated_provision`
  - 229::clau-2 and clau-16 replaced
  - 5 provision units added.
- **Reachability.** 274/276 gated (S1: 273), identical in all four configurations. PIT-30 passes.
  The S1 one-day exposures of PIT-09, PIT-10 and PIT-11 are closed. CTRL-33 is live text,
  not an overlay case. DIFF-15 is kept strict (F17).
- **Tests.**
  - New `tests/test_provisions.py`: 144 checks.
  - A broken `present()` (no masking), put in memory, fails 5 of them.
  - `test_eligibility`: the S1 expectations for 225, the unit count, unit ids and reachability
    were updated deliberately.
  - `test_contracts`: the 13170 fixture is corrected (C39).
  - `test_rebuild_consistency`: new S2 chain step with a negative control.
- **Not done, on purpose:** S3, query parsing, embeddings, Qdrant, retrieval, reranking,
  generation, evaluation. The baseline, chunks, documents, commencement, withdrawals, relationships
  and questions are unchanged. 8994's reference defect is untouched (decision 7). `units.jsonl` stays
  tracked and unstaged (decision 6). Nothing staged or committed.

## 2026-12-22 (S2 review) — Raised chunks, linked rules, 13663, searchable text

- **Starting state.** Git: 81 entries, nothing staged. SHA-256 of 479 files and copies of the 23
  files to be changed are in `data/backups/2026-12-22-s2-review/`.
- **Step 1, the nine raised chunks.** Each was read with its neighbours. In each, the dated provision
  is the main content. The continuing rules restated beside it are hidden for one day (three for
  1173), and each is listed in F17. None has structural boundaries, so the whole-chunk wait stays and
  no Tier B boundary was made. Document 9 stays not applied.
- **Step 2, the residue.** Six chunks are tied to the dated provision by the source's own words:
  480::para-7, 1080::para-2, 1080::para-7, 1343::para-6, 1343::para-9 and 1699::clau-9 (C41).
  1080::para-6 states no ceiling and keeps 3 March. The corpus does not hold the text of para 9A of
  the 1977 Directions; the links rest on the circulars' own words.
- **Step 3, searchable text.** No index exists, so nothing leaked. If `units.jsonl` texts were
  indexed directly, 12567 2C(a) and 12721 I(f)(ii) (never eligible) would reach ranking inside their
  eligible parents, and 12179 (d) would be ranked twice from 2022-10-01. `present()` fixes only the
  card.
- **Step 4, the S3 contract.** Proposed in plan §5 and not implemented. Searchable entries: 5,013,
  with 4,441 distinct texts. 4 variants for the 3 chunks with spans, 2 of them new texts (4,428
  characters). Embedding only searchable texts would cut the planned 6,783 to 4,441. Decisions D-S3a
  to D-S3c are open.
- **Step 5, 13663.** Verified from the saved page. `eligibility.withdrawal_source_id` fills
  `by_document_id` only when the event's own URL is `NotificationUser.aspx` with that id (C40).
  `withdrawals.jsonl` is unchanged, because it already held the id and its endpoint. No window date
  changed.
- **Overlay:** 27 rows, 15 raised starts. **Units:** 9,482, the same ids. Window dates changed only on
  the 5 newly linked chunks.
- **Reachability:** 274/276, unchanged; DIFF-15's two checks are kept.
- **Not done:** S3, embeddings, Qdrant, the evaluation. Nothing staged or committed.

## 2026-12-22 (S4, first part) — Searchable entries, embedding cache, vector-index builder, benchmark

*Numbering: the brief called this S3; the plan's numbering stands (S4), corrected the same day. S4 was
built before S3 (query understanding) because indexing does not depend on it.*

- **Starting state.** SHA-256 of 479 files and copies of the files to be changed are in
  `data/backups/2026-12-22-s3-search-entries/`.
- **Approved before starting:** D-S3a (embed searchable entries only), D-S3b (`SearchEntry` is the
  only input to dense, BM25, reranking and cards), D-S3c (masking notes are metadata, never
  searchable text), C40, C41.
- **Searchable entries.** `python -m src.index.build_search_entries` wrote 5,013 entries
  (4,012 withdrawn, 1,001 live) with 4,441 distinct texts and 3,838,331 characters (3,597,337
  distinct). 4,469 units have no entry: 4,200 `text_newer_than_date`, 263 `start_date_unknown`,
  4 `provision_start_unknown`, 2 `content_incomplete`. Two cut parents (C42 for their lengths).
  `present()` now cuts ineligible spans rather than inserting a note.
- **Tokens** (bge-m3 tokenizer with special tokens, 4,441 distinct texts): 880,022 in all; median
  112, p90 547, p99 879, maximum 1,402 (`8173::clau-54`). 491 exceed 512 and none exceeds 1,536, so
  nothing is truncated and no decision was needed.
- **Environment.** CPU only: i9-10885H, 8 cores, 31.7 GB RAM, torch 2.14.0+cpu with 8 threads,
  sentence-transformers 6.0.1, transformers 5.16.1. bge-m3 was already cached (revision
  `5617a9f6…`, `pytorch_model.bin`); nothing was downloaded. Installed `qdrant-client==1.21.0`
  (local embedded mode, no Docker) and its dependencies.
- **Benchmark** (`src.index.benchmark_embed`, 72 texts sampled by length with seed 20261222,
  scratch output only):

  | batch | short t/s | medium t/s | long t/s | full estimate | max abs diff vs batch 1 |
  |---:|---:|---:|---:|---:|---:|
  | 1 | 3.87 | 1.41 | 0.32 | 0.89 h | 0 |
  | 4 | 4.93 | 1.05 | 0.19 | 1.22 h | 3.0e-7 |
  | 8 | 4.92 | 0.88 | 0.22 | 1.22 h | 2.7e-7 |
  | 16 | 3.44 | 0.72 | 0.24 | 1.34 h | 3.8e-7 |

  Batch size 1 is the default: larger batches lose on medium and long texts on this CPU. A repeat
  pass on the long texts ran 10 to 25% faster than the first, so the estimate carries that
  variation. Peak private memory on long texts: 4,137 MiB at batch 1, 4,362 MiB at batch 8,
  4,739 MiB at batch 16 (C43).
- **Not run:** the bulk embedding and the full Qdrant build. `embed.py --run` refuses without
  `--approved-bulk-run`.
- **Reachability** regenerated: 274/276 under every configuration, and the 292 compared checks
  give the same answer through the entries as through `present()`.
- **Not done, on purpose:** query understanding, BM25, retrieval, reranker or Qwen download,
  generation, evaluation. The baseline code and both baseline stores are unchanged. Nothing staged
  or committed.

## 2026-12-22 (S4, second part) — Combined provisions, version guard, bulk embedding, full index

- **Approved before starting:** the searchable entries, benchmark, cache design and filter design;
  C42 and C43; the bulk run and the full index. The plan's numbering stands: this is S4, built
  before S3.
- **Several provisions eligible while their parent is not** now give one `provisions_combined`
  entry: the parts in source order, nothing between them, one source segment and one provision
  reference per part, `pieces()` for the boundaries. `present()` is unchanged; the builder only
  joins what it shows on one date. No real chunk has the case: `search_entries.jsonl` rebuilt
  byte-identical (SHA-256 `b0c29e03…57b4`). 28 new synthetic checks in `test_search_entries`
  (96 in all).
- **Library-version guard.** The cache records the creating versions and any accepted ones. Under
  other versions it refuses to resume or to supply vectors until `check_compatibility` re-embeds
  the verification sample within 1e-4; a failed check writes nothing. 11 new checks in
  `test_embed_cache` (48 in all).
- **Pre-run checks:** counts 9,482 / 5,013 / 4,441 / 4,469; reachability 274/276; affected suites
  pass.
- **Bulk embedding** (`embed --run --approved-bulk-run`, batch 1, CPU, 8 threads): 4,441 texts,
  880,022 tokens, 18 shards, 3,202.6 s of embedding (3,218 s wall, 22:37 to 23:31 IST). 1.39
  texts/s, 275 tokens/s. Peak memory 2,084 MiB working set, 4,407 MiB private. No interruption, no
  resume needed. The benchmark estimate was 0.89 h; the run took 0.89 h.
- **Cache verified** (`embed --verify`): 4,441 of 4,441 vectors, none missing or extra, no orphan
  or dropped shard, 1,024 float32 dimensions, all finite, worst norm error 1.6e-7. The 32-text
  re-embedding sample (10 short, 10 medium, 10 long, the 2 cut texts) matched exactly: maximum
  absolute difference 0.0. Size 18,498,922 bytes (vectors 18,192,640); only the manifest, shard
  records, key lists and vectors; no weights, paths or secrets.
- **Index** (`build_index --build`): 5,013 points, 60 MB in `data/index/qdrant/` (gitignored), built
  in about a minute. The payload now also carries provenance: `cited_units`, `source_text_hash`,
  `source_segments`, `included_provisions`, `cut_provisions`, `clause_ref`, `shown_unit_kind`.
- **Index verified** (`verify_index`, 9 min, `data/notes/phase5_s4_index_check.json`): one point
  per entry with matching payload and vector (max difference 4.5e-8); identical after reopening;
  404 date × configuration cases (101 dates × 4) with the filter admitting exactly the covering
  entries; 388 non-empty, 16 empty; no ineligible point returned; Qdrant = NumPy with score
  differences up to 5.8e-8. **2,018 rank swaps, all exact ties:** a sample of 55 were all between
  entries with the same text, hence the same vector. 12179, 12567 and 12721 select the right
  variant; 100 withdrawn self-queries on the snapshot return only live entries; a two-period point
  added to a temporary copy of the collection is never admitted in its gap.
- **Not done, on purpose:** S3 query understanding, S5 hybrid retrieval and BM25, reranker or Qwen
  download, generation, evaluation. Nothing staged or committed.

## 2026-12-23 (S3) — Query understanding

- **S4 decisions recorded** in plan §9 (S3 block): S5 text-hash grouping, excluded-unit lookup
  deferred to S5, the files to track in Git once commits are approved, and the combined-provision
  separator for a future extension. Nothing was rebuilt.
- **Contract (additive).** Added `ParsedQuery`, `Period`, `Bound`, `TemporalMention`, `Reference`,
  `ProvisionRef`, `InstitutionMention`, `Ambiguity` and `EndpointSegments`, plus the vocabularies
  `DateRole`, `DateLimit`, `Issue`, `ParseStatus`, `ReferenceKind`, `ProvisionKind`, `Category` and
  `Polarity`. `Comparison` gained `from_period`, `to_period` and `open_ended`, and
  `DateGranularity` gained `RANGE`. `QueryPlan`'s date check now accepts a comparison with period
  sides. No existing field, check or test changed. Constants `FIRST_ROUND_DATE` (equal to
  `eligibility.FIRST_ROUND`, which the tests check) and `CORPUS_START` (1998-01-31, document 229).
- **Parser.** `src/retrieve/query_parser.py`, `query_dates.py` and `query_refs.py`. It is
  rule-based, with no model, network or clock; the reference date is a required argument.
- **Development set.** `data/eval/dev_phrasings.jsonl`, 44 questions in 21 groups. They were written
  by hand with their expected parse, and no gold question or answer was opened. The test confirms
  that none repeats an evaluation question.
- **Exploration** (about 20 minutes, two rounds of unlisted phrasings) found six real gaps, all
  fixed and now tested:
  - "under the 2025 Directions" and "the 2022 one" were read as as-of dates
  - "between April and June 2021" dropped April
  - "go up" was not change wording
  - a lower-case "may" was read as a month
  - "the 2022 version" was not read as an edition

  It also found one bug in my own test: the inferred-role check used a bare year, which is
  deliberately not a date. Unsupported patterns are listed in the S3 report, not added.
- **Tests.** `test_query_parser`: 201 checks, all passing. All other suites were run (see the S3
  report). `null_audit.csv` and the 99 protected files are byte-identical before and after.
- **Not done, on purpose:**
  - parser accuracy on the 200 questions, which waits for a decision
  - document-anchored dates
  - S5 retrieval, BM25, grouping and the excluded lookup
  - reranking, generation and evaluation

  No model was downloaded, nothing was rebuilt, and nothing was staged or committed.

## 2026-12-23 (S3 final review) — Contract safety, "since", "today", numeric dates, references, link flags

- **Contract (C46).**
  - `QueryPlan` gained `date_limits` and `wants_source_link`, and the properties
    `blocking_issues`, `needs_clarification` and `unsupported_dates`. It refuses a date beside a
    blocking issue, and a current or point-in-time plan without a date and with nothing blocking.
  - `ParsedQuery.retrieval_plan()` refuses any status but `ok`.
  - `DateSource.SNAPSHOT_BOUND` is new; `RunRow` checks it too.
  - The S5 usage contract is written in plan §9 (S3 block).
- **"Since" (C44 refined).** Present or present-perfect "since" implies the present, bounded at
  the snapshot and marked `to_implied_present`. Past wording, "from", and sides ending at or
  after the snapshot stay open ended. Two-sided wording with one side written asks for the other.
- **"today".** It is now the reference day, a requested day:
  - read after the snapshot: `snapshot_bound`, answered at the snapshot, with `after_snapshot`
  - read on the snapshot day: the snapshot, from the text
  - read before it: a point in time

  "now" and "currently" stay current. A "today" comparison side stays the reference day, flagged.
- **Numeric dates (C47).** A user's dotted date is no longer read day first; 03.04.2022 asks, like
  03/04/2022. An unreadable reference, issue or subject date keeps its role and does not block.
- **References.** Department and notification numbers are read in any case, with the structural
  evidence rule (F19). All 482 corpus references give the same result in lower case.
- **Link flags (C45).** "replaced by" no longer sets `wants_official_link`. `wants_source_link`
  is new.
- **Development set.** The original 44 rows are unchanged on disk. 12 revisions (DEV-02, DEV-08,
  DEV-13, DEV-42) are in `data/eval/dev_phrasings_revisions.jsonl`, with old value, new value,
  reason and decision, and the test applies them. Three earlier targeted tests changed wording
  or expectation because of the approved decisions:
  - two now use "What changed since ..." for the open-ended case
  - one UI-date case is now a conflict
- **Tests.** `test_query_parser`: 295 checks. 94 are new; 91 of them are in the seven review
  sections, and none was removed. Parser accuracy on the gold questions is deferred to Phase 6
  (`evaluator_requirements.md` R11).
- **Protected files.** 415 files, including the 314 raw pages that the first S3 pass did not
  hash, were hashed before and after this pass.

## 2026-12-23 (S3 corrections, then S5) — Hybrid retrieval, retrieval only

- **S3 corrections (C48), timeboxed.**
  - Simple-past "since" implies the present; past perfect stays open ended.
  - Present-oriented comparison sides ("the current rules", "today", "now").
  - A "today" side read after the snapshot is snapshot-bound, keeping the requested day.
  - "Current account" and other such terms are not time expressions.
  - C (ambiguous dates beside references) and D (issue-date listing) needed tests only.
  - `test_query_parser`: 330 checks. No development row changed.
  - The earlier report of 22 passing suites was a miscount: there were 21 modules then, and none
    was removed or merged. With S5 there are 23.
- **S5 design** was reported before implementation (plan §9, "S5 as built"). No material
  conflict. The gold-in-top-k harness in plan S5 step 6 is not built (R11, R12).
- **Dependency.** `rank-bm25==0.2.2` was installed in the venv and pinned in `requirements.txt`.
  Nothing else was installed or downloaded; no reranker and no Qwen.
- **Built:**
  - modules: `src/retrieve/{search,dense,bm25,fusion,excluded,handoff,benchmark_search}.py`
  - tests: `tests/test_bm25.py`, `tests/test_search.py`
  - outputs: `data/notes/phase5_s5_benchmark.json`, `data/notes/phase5_s5_dev_examples.jsonl`
- **Found and fixed during S5:**
  - C49: the snapshot day was classified as part of the gap. It was caught by a synthetic test
    and never affected the real corpus.
  - C50: Qdrant's local mode repeats neither its scores nor its stored vectors between identical
    calls. Ranking is now exhaustive and in float64 from the embedding cache.
  - C51: "not found" overstated an unmatched annex label.
- **Measurements:** `findings.md` F20. A single date takes 0.3 to 1.0 s, a year (8 segments)
  about 4 s, and a comparison (13 segments) 7 to 9 s. Cold load is about 27 s; peak working set
  is 2.3 GB.
- **Development examples:** the 44 development phrasings, reported as examples and not scored.
  No gold question, gold answer or gold evidence was read.
- **Protected files:** hashed before S5 began and again at the end: the 314 raw pages, parsed,
  graph, units and entries, embedding cache, Qdrant store, gold questions and specs, baseline
  code and stores, and lists.
- **Not done, on purpose:** S6 annotation and the source-quality registry, the reranker,
  evidence cards, generation, the final evaluation. Nothing was staged or committed.

## 2026-12-23 (S5 review) — Exact dense ranking, BM25 signs, named selection, annexes, the gap, settings

The core architecture was approved. This was a targeted correction pass. No model was downloaded,
nothing was rebuilt or re-embedded, no gold question, answer or evidence was read, and nothing
was staged or committed.

- **Recorded as approved:**
  - C48, the suite-count reconciliation, C49 and C50
  - exact-text grouping and eligible-only BM25 statistics
  - RRF k=60 with equal weights; budgets 50 / 50 / 30
  - complete segmentation, the separate excluded lookup, and R12
  - parser limitations stay documented; no incremental BM25
- **Dense (C52).** Architecture: Qdrant-backed temporal candidate selection followed by exact
  cached-vector ranking.
  - The query and cached rows are renormalised in float64, and each distinct text is scored once
    per query.
  - Verified against `numpy_search` in 72 full-collection runs (F21).
  - The local-mode observation (C50) is scoped to qdrant-client 1.21.0 local mode.
- **BM25 (C53).** Membership is token overlap, and genuine zero or negative scores are kept.
  14 synthetic checks were added. No measured result changed.
- **Named documents (C56).**
  - Ordered by RRF over full rankings. 5 is a minimum, never a maximum.
  - Overflow is ordered, never duplicated in the pool, and checked.
  - The late-provision case is tested.
- **Annexes and chapters (C54).** 15-minute investigation (F21).
  - Kinds are read from `ParsedQuery.provisions`, with direct heading matches only
    (heading-unit extent).
  - Unresolved, not-eligible and cut provisions are reported apart. Absence is never claimed.
- **Snapshot gap (C55).** Narrowed to D17: no general rule is supported in the gap, and a named
  eligible July-round document supports only its own text. The request-scope ambiguity is
  recorded.
- **Provision-level exclusions.** 12567 2C(a) and 12721 I(f)(ii) are verified on the real corpus.
  Excluded spans carry their parent's eligibility and their date provenance. A cut span left
  inside pooled text fails `handoff.check`. The identical-wording regression is tested on
  synthetic data and on 224 / 3618.
- **Settings (C57).** `config.yaml` `retrieve:` is the only source, validated by
  `src/retrieve/settings.py`. The values are unchanged; the dataclasses have no defaults; the
  S6 and generation fields are in a `not_implemented` block that nothing reads.
- **Handoff.** New invariants:
  - overflow eligibility;
  - forced reasons checked against the plan;
  - piece boundaries and validity on the search date;
  - gap support;
  - cut spans never left inside pooled text;
  - no pool for unsupported, undated or clarification results.
  The S6 requirement on cross-encoder score reuse is in the plan (S6 item 5). Phase 6's four
  separate measurements are R13.
- **Protected files (C58).**
  - The S3 final review hashed 415 files and S5 hashed 409, with different scopes (S3 included
    the development phrasings, which S5 omitted).
  - This pass uses one scope, 414 files:
    - `data/raw` (314)
    - `data/parsed` (9) and `data/graph` (8)
    - `units.jsonl` and `search_entries.jsonl`
    - the embedding cache (38)
    - the Qdrant `collection`, `meta.json` and `.lock`
    - the gold questions, inferred and commencement questions, the 9 specs and
      `dataset_notes.json`
    - `dev_phrasings.jsonl` and `dev_phrasings_revisions.jsonl`
    - `null_audit.csv` and `phase5_s4_index_check.json`
    - the baseline sources and both baseline stores
    - `data/lists` and `data/ids`
  - Excluded: `src/baseline/__pycache__`, which Python regenerates; its sources are hashed.
- **Tests.** 141 checks in `test_search` (83 before), 47 in `test_bm25` (33) and 32 in the new
  `test_settings`. Results of all 24 suites, the hashes and the benchmarks are in the S5 review
  report.

## 2026-12-23 (S5 approval; reranker investigation and benchmark)

- **S5 approved,** with decisions A to E (plan §9, after "S5 as built"): no parser field for
  gap request scope; the annex and chapter limitation accepted for Phase 5; full-ranking RRF
  named-document ordering approved and kept distinct from fused scores; the validated settings
  architecture is mandatory for later stages; no incremental BM25. S3 and S5 are closed.
- **Inspection (15 minutes).** The brief calls reranking S6; the plan and `CLAUDE.md` §14 have it
  as S7, after graph annotation and the source-quality registry, which does not exist. The plan's
  "up to 8" needs a threshold, which the brief rules out. The §4.E title header conflicts with
  exact-`SearchEntry` input. No reranking stub exists. All recorded in the plan as decisions
  D-S6a to D-S6g; nothing was resolved by assumption.
- **Download (approved).** `BAAI/bge-reranker-v2-m3` at revision `953dc6f6…d41e`: config,
  `model.safetensors` (2,271,071,852 bytes, SHA-256 `d9e3e081…5286`), `tokenizer.json`
  (`69564b69…9c15`), tokenizer config and special-tokens map, 2.29 GB, 140 s. README, images and
  the sentencepiece file were not downloaded; the model card was read from a scratch copy.
  Hashes match the hub's LFS records. No new package. No remote code. Weights live in the
  Hugging Face cache, outside Git. bge-m3 and its cache are untouched. No Qwen.
- **Harness.** `src/retrieve/benchmark_rerank.py` (benchmark only; nothing imports it) and
  `tests/test_benchmark_rerank.py` (43 checks). `collect` ran S5 on the 44 development phrasings
  and 5 S5 cases, 7 again under `dates_only`: 56 handoffs, 792 distinct pool texts, 86 s. The
  pairs file is in the session scratch directory, not in `data/`. `bench` wrote
  `data/notes/phase5_s6_rerank_benchmark.json`.
- **Measured** (findings F22): pool pairs median 236 tokens, max 1,419; corpus-wide max 1,430;
  251 of 1,167 pairs over 512; none over 1,536; nothing truncated. Batch 1 is fastest or
  equal (0.75–0.81 pairs/s, about 300 tokens/s) and repeats to the bit; batches 2–8 differ by up
  to 5e-6 with no order change; batch 8 is about half the speed. A single-date pool takes 27 s,
  a live-text pool 63–67 s. Query-scoped reuse cuts a year from 240 to 46 scored pairs and the
  2023/2025 comparison from 390 to 78 (estimated 72–101 s with reuse).
- **Sanity checks** (synthetic): relevance order correct; 70 against 60 per cent tie, as
  expected; the institution named in the text separates HFC from NBFC and UCB; topic outweighs
  paragraph number; the model uses text past token 512.
- **Exploratory performance work:** none beyond the batch sizes; threads fixed at 8, as S4.
  Timebox not used.
- **Tests.** All 25 suites pass. `test_null_rates` was run with its output sent to a scratch
  file, which is byte-identical to the committed `null_audit.csv`. Protected files: the 414-file
  C58 scope hashed before and after, 0 changed.
- **Not done, on purpose:** the production reranker, score cache, `rerank_check`, any
  `config.yaml` change, evidence cards, generation, S7, the evaluation. No gold question,
  answer or evidence was read. No embedding or Qdrant rebuild. Nothing staged or committed.

## 2026-12-23 (S7 approval; production cross-encoder reranking)

- **Approved and recorded** (plan §9, "Reranker approved"): D-S6a — the plan's numbering stands,
  reranking is S7 and is built before S6 (benchmark files keep their `s6` names; C59); D-S6b —
  exact question and exact `SearchEntry` text, nothing prepended; D-S6c — ordinary 1–5, extended
  6–8, no threshold; D-S6d — mandatory evidence kept whatever its position; D-S6e — 2,048-token
  limit, no truncation, piece then unscored fallback; D-S6f — CPU, float32, 8 threads, batch 1,
  raw logits, query-scoped reuse; D-S6g — latency accepted for research, demo optimisation
  deferred. Not investigated: other rerankers, quantisation, GPU.
- **Inspection** (15 min) found four points, resolved as recorded in the plan ("S7 as built"):
  gap pools score but give no ordinary evidence; any multi-piece entry takes the piece fallback;
  overflow requests rebuild groups from the loaded entries with the existing eligibility check;
  the reranking settings have their own fingerprint so S5's (`fbe02432…`) is unchanged.
- **Built:** `src/retrieve/rerank_model.py` (model interface), `rerank.py` (contract
  `s7-rerank-1`), `rerank_check.py` (checker), `session.py` (lifecycle), `benchmark_pipeline.py`
  (benchmark), `config.yaml` `retrieve.rerank` with `settings.load_rerank()`;
  `not_implemented.rerank` removed, generation left there. Tests: `tests/test_rerank.py`
  (new), `tests/test_settings.py` (32 → 64 checks). `rerank.py` was emptied once by a failed
  scripted edit (a bad `newline` argument) and rewritten in full from the same text before any
  test ran.
- **Benchmark** (F23; `data/notes/phase5_s7_pipeline_benchmark.json`): four development
  questions under `resident` and `sequential` in separate processes, plus the harness agreement
  run. Production equals the harness on its 60 recorded pairs bit for bit; rankings identical
  across processes, strategies and a repeat. Resident totals 33.0, 61.7, 48.8, 84.0 s; reuse
  avoided 194 of 240 and 312 of 390 evaluations; resident peak 8.9 GB private, sequential 6.7 GB.
  Commands:

      python -m src.retrieve.benchmark_pipeline run --strategy resident --part <a.json>
      python -m src.retrieve.benchmark_pipeline run --strategy sequential --part <b.json>
      python -m src.retrieve.benchmark_pipeline agree --part <c.json>
      python -m src.retrieve.benchmark_pipeline report <a.json> <b.json> <c.json>

- **test_null_rates** run with the normal runner (C60): exit 0, PASS; `null_audit.csv` rewritten
  byte for byte (its protected hash unchanged).
- **Tests:** all 26 suites pass with exit 0, one by one with `python -m tests.<name>`, including
  `test_rerank` (132 checks, 28 s with the real-model part) and `test_settings` (64). Protected
  files: the 414-file C58 scope, compared with the hashes taken before the reranker work, 0
  changed. Git status: 112 → 119 entries (7 new untracked files), nothing staged.
- **Not done, on purpose:** S6 (graph annotation, source-quality registry), evidence cards,
  generation, Qwen, the final evaluation, any gold reading, any rebuild (entries, embeddings,
  Qdrant), any commit or staging.

## 2026-12-23 (S7 approved; C61, C62; S6 read-only graph and source-quality annotation)

- **S7 approved.** The approval record is in the plan (after "S7 as built"). Both lifecycles are kept;
  resident is the provisional retrieval-only default until the Qwen benchmark. By instruction,
  timing variation, optimisation, budgets and other models were not touched.
- **Corrections, contract `s7-rerank-2` (additive).**
  - C61: gap-only searches score only named-document, mandatory or named-member groups; the rest
    are `not_scored` with a reason. Dev phrasings: 3 searches, 90 groups.
  - C62: requested references get the status confirmed, ambiguous or heading_only, with
    `retention` and `resolves_requested_reference`. Every candidate is kept and none chosen.
    Dev phrasings: one reference, confirmed (12179 3.1(d)).
  - Checker invariants 10 and 11.
  - `tests.test_rerank`: 143 synthetic checks, plus the real-model part, all passed.
  - The approved benchmark files were not rerun; their gap timings are now an upper bound.
- **S6 inspection.**
  - Read: `relationships.jsonl` (676; no stored id; natural key unique), `supersession.json`
    (465 nodes, 676 edges; one edge per record, checked at load), the reviewed (19), external (15)
    and unresolved-candidate (1) side files, `withdrawals.jsonl`, and S5's `excluded.document_evidence`
    (joins by bare id).
  - Superseded identities were compared endpoint-aware: 10 consolidation rows link another endpoint
    (C63).
  - Contradictions with the plan: amendment masking and `entity_scope` would change candidates,
    so they are not built. Warnings are not written into card `source_quality` lists, because that
    would change the S5 digest. `prune.py` stays a stub.
- **Registry.** `build_source_quality.py` builds `data/graph/source_quality.jsonl` (`sq-registry-1`,
  1 entry, SQ-0001 = 9773 paragraph 23 against footnote 7; sha256 eb3b297c…).
  - Every quote is verified against the parsed chunks and the raw HTML, and the footnote link
    against the raw markup.
  - Candidates read and rejected: 7778's date, 6125's "1920", the date typos, list row 635, and
    12030/12550 (content incomplete, a different category).
  - `--check`: matches.
- **Annotation.** `annotate.py` (`s6-annotate-1`), `annotate_check.py` (11 invariants and a
  recomputation), settings `retrieve.annotate` (`chain_depth: 6`).
  - One `_group` function serves S5 and S7.
  - The first real run found one defect, fixed before any test: chain steps beyond a document's
    own relationships were not added to the relationship table (9843's chain).
- **Validation.**
  - `tests.test_annotate`: 103 synthetic checks, among them about 35 checker negatives and registry
    negatives (a tampered quotation, an absent footnote link).
  - Real part: 79 dev-phrasing annotations (44 S5 and 35 S7 with a fake scorer), all sound with
    the input unchanged; SQ-0001 sits on 9773::clau-33 only, never on 9774, 9658 or 12957; the
    12382→12848 closure is headline; the 10 other-endpoint identities stay unresolved; closure
    capability equals `closure_from_relationship` (61).
- **Coverage and cost** (F24, `phase5_s6_annotation_report.json`):
  - withdrawn documents: 182 of 281 documented, 15 with a closure-capable replacement, 85 naming
    an unresolved target, 99 with no known relationship;
  - live Directions: none of the 13 documented;
  - entries: 2,750 of 5,013 documented;
  - annotation: median 0.017 s (S5) and 0.020 s (S7), maximum 0.19 s; graph load 1.1 s.
- **Suites, run one by one:** all 27 pass. `test_questions` exited 1 under the file-redirecting
  wrapper because "₹" cannot be encoded in cp1252; rerun with `PYTHONIOENCODING=utf-8`, it passes
  (rc 0, 121 checks). This is a wrapper artifact like C60, not a test failure.
- **Protected files:** the 414-file C58 scope matches the hashes taken before, 0 changed. The only
  new file in scope directories is `data/graph/source_quality.jsonl`. The four benchmark artifacts
  are unchanged. Git: 119 → 126 entries, 7 new untracked files, nothing staged.
- **Not done, on purpose:** S8 evidence cards, sufficiency, the Qwen benchmark, generation, the
  final evaluation, the demo, any rebuild (graph, embeddings, Qdrant), any model download, any
  commit or staging.

## 2026-12-23 (S6 approved; cleanup; S8-A evidence preparation)

- **S6 approved.** The approval record is in the plan (after "S6 as built"): read-only layer,
  provenance, bounded chains, editions and uncertainty kept, separate roles, SQ-0001, S5 and S7
  integration, C61 to C63 with clarifications, R15, measured coverage. The registry is not
  expanded.
- **Cleanup (timeboxed).**
  - A, C64: `scoring_scope` scores gap groups by named-document identity only. The mandatory
    reason path is removed, with the same outcome on valid input. Two new `test_rerank` checks.
  - B: the reference statuses reach S8-A. Tests are in `test_evidence`; in the S5 order a
    candidate can rank into the ordinary list and still resolve nothing.
  - C: the 10 C63 rows were checked against closure, eligibility closures, `by_doc`, chains,
    editions and the official-relationship statement. None is reachable. The one residual path
    is S5's bare-id `relationship_evidence`, where S6 marks the superseding side
    `identity_verified`. S8-A therefore verifies a relationship only when both identities
    resolve. No S6 change, no graph rebuild.
  - D, C65: `src/retrieve/prune.py` deleted after a search found no import. Closure before
    ranking is recorded as the replacement (plan §F, CLAUDE.md §7).
  - E, C66: `tests/__init__.py` makes test output UTF-8 (strict).
- **S8-A inspection, before building** (plan, "S8-A inspection"). Five contradictions:
  - the S0 `EvidenceCard` holds one unit and one date: left unchanged, with the new contract
    `s8-evidence-1` beside it;
  - §H's τ threshold: not applied;
  - §H's "in force: yes": eligibility only;
  - `current_rule_outside_corpus` needs relevance: never proposed;
  - pool positions 9 to 30 are unreachable by overflow (F25): reported, with a `pool_remainder`
    source proposed.
- **S8-A built.** `src/generate/evidence.py`, `scope.py`, `sufficiency.py`, `expansion.py`,
  `generation_input.py`, `evidence_check.py` and `measure_evidence.py`. Settings
  `retrieve.evidence`, with budgets that must equal S7's; the expansion bounds are proposed
  (1 request per segment, 3 groups per request). Contracts:
  - `s8-evidence-1`, `s8-scope-1`, `s8-expansion-1`, `s8-generation-input-1`;
  - checker: eleven invariants, then recomputation.
- **Scope investigation (timeboxed, 20 minutes).**
  - 10 of 13 live Directions have a "B. Applicability" clause. In the withdrawn corpus, 49
    documents have an applicability heading but only 11 have the sentence.
  - Two fixes came from reading the real output, not from gold. NBFC-Factor and NBFC-P2P name a
    *sub-type* (dash qualifier), so a generic NBFC question gets an overlap, not a match. "Not
    applicable to HFCs in Upper Layer" excludes a subset, giving an overlap, not a mismatch.
  - 10621 ("every auditor of an NBFC") is kept ambiguous.
- **Fixes during development.**
  - DEV-18 ("is 12382 still applicable?"): a withdrawn named document's ineligibility blocked
    the part. It now only limits the answer when withdrawal or legal-end records exist.
  - Test fixtures: the synthetic HFC statement was reworded to match 12939's real form, and the
    synthetic retriever was given document metadata, so page identities resolve.
- **Measured** (F25, `phase5_s8a_evidence_report.json`):
  - 79 development bundles, checker clean; S5 and S7 give the same status on every phrasing;
  - preparation median 0.03 s, maximum 0.39 s;
  - 633 cards in 31 retrieved bundles;
  - up to 80% of a period bundle's characters repeat across segments;
  - 85% of citations carry no applicability statement;
  - 47% of cited units have an established start.
- **Suites, run one by one, UTF-8 by default:** all 28 pass (exit 0), with
  `HF_HUB_OFFLINE=1` set. `tests.test_evidence` runs 121 checks, synthetic and real, and
  `tests.test_rerank` 159. `test_settings` gains the `retrieve.evidence` checks. Its "rerank
  change leaves S5 unchanged" case now sets the evidence budget too, because the two must be
  equal. `test_questions` prints "₹" under redirect with no environment variable.
- **Protected files:** the 414-file C58 scope, plus the S6 registry, the S6 annotation report and
  the two reranking benchmark files, is 418 files. All match the hashes taken before any work:
  0 changed, 0 missing. Git: 126 → 137 entries, from 9 new files, `prune.py` deleted and
  `tests/__init__.py` modified. Nothing is staged.
- **Not done, on purpose:** S8-B, S8-C, any Qwen download or load, any prompt, any generation or
  answer verification, S9, the final evaluation, any rebuild, any gold read, any staging or
  commit.

## 2026-12-23 — S8-A approved; S8-B built, model benchmark refused by the memory guard

- **S8-A approval recorded** (plan §9 S8, CLAUDE.md §14). `s8-evidence-1` is authoritative. S0's
  `EvidenceCard` is unchanged and marked legacy in `contracts.py`. τ is removed from plan §H and
  §10. The §H card no longer says "In force on the requested date". The glossary's "Eligible" is
  a filter decision.
- **Expansion `s8-expansion-2`, approved limits active** (`config.yaml` `retrieve.evidence.expansion`:
  `status: approved`, 1 / 3 / 12; `settings.py` validates `max_groups_per_question` in
  [per-request, 24]). The pool remainder is reachable and never rescored. Untargeted overflow
  waits for the pool remainder. Targeted overflow (`missing_source`, `missing_provision`,
  `missing_edition`) is allowed. Checker invariant 4b.
- **C63 containment (C67, C68).** Endpoint-aware `relationship_identity`. Real-graph regressions:
  the 10 rows, the 676-record agreement (256 verified either way), and the 5072 S5 path end to end.
- **Model download** (authorised): `ollama pull qwen2.5:14b-instruct`, 20:42–20:57, 8.99 GB.
  Identity matches the pre-download manifest. No other model downloaded. Embedding and reranker
  unchanged. No environment variable changed.
- **Probe load** (4,096 tokens, one line): load 19.8 s, 77%/23% CPU/GPU, commit fell to 108 MiB.
  Unloaded at once. No other load was made.
- **Cases** prepared through real S5 → S7 (sequential session, real reranker) → S6 → S8-A →
  compaction. One phrasing changed *before* declaring: B08 was rephrased to name RBI/2014-15/630,
  because the first phrasing never retrieved 9773 paragraph 23. Expectations declared at
  `cases_declared.json`: digest `570480c9…`, file sha256 `4371d372…`, in the scratch work
  directory.
- **Tokens** (local Qwen3-0.6B tokenizer from the existing HF cache; 1 exact calibration point
  against Ollama): real cases 1,715–23,923 prompt tokens, median 7,983. Fit with 1,024 output:
  4,096 → 2, 8,192 → 2, 16,384 → 9, 32,768 → 10.
- **Preflight** refused 4,096 and 8,192 (commit 7,803 MiB available, 8,424 needed). No
  generation, latency, reproducibility or lifecycle measurement was made.
- **Not done, on purpose:** S8-C, production generation, final verification, S9, final
  evaluation, demo, any rebuild, any gold read, any staging or commit.
- **Suites**, one by one, `PYTHONIOENCODING=utf-8`, `HF_HUB_OFFLINE=1`: all 29 exit 0. This
  includes the new `tests.test_compact` (44 synthetic checks plus the lossless real-data pass) and
  `tests.test_evidence` with its C63 and expansion regressions.
- **Protected files:** the 418-file scope plus the approved S8-A report, 419 files in all, match
  the pre-work hashes before and after the suites. Git: 137 → 141 entries, from four new
  untracked files. Nothing staged.

## 2026-12-24 — S8-B completion, part 1: artifacts preserved, s8-generation-input-2, token composition

- **Approvals recorded** (plan §9 S8): the S8-B supporting implementation. S8-B stays open.
- **Artifacts:** copied the scratch work directory to `data/benchmark/s8b/r1/`; all four files are
  byte-identical (sha256 recorded in `MANIFEST.json`). The declaration matches the module: cases,
  prompt, schema, options and model. Real inputs are lossless. B11 differs from B01 only by the
  injection. No machine paths or personal data.
- **`s8-generation-input-2`** (C69), compact `s8-compact-2`. Callers pass the registry:
  `benchmark_generation`, `measure_evidence` and the tests. The S8-A report is not regenerated and
  stays as approved.
- **Revision r2** prepared through the real pipeline (S5 → S7 → S6 → S8-A). All 11 cases are
  identical to r1 except the version, `source_quality` (SQ-0001 on B08 only) and `bundle_digest`.
  The digest moves on every preparation because it covers result digests that include run
  timings. Prompt tokens: B08 7,273 → 8,538; the others +3 to +9. No case changes context.
- **Composition** (F27): B01, B03, B08, B10.
- **Protected scope:** 424 files = the 419 + the 5 r1 artifacts. r2 hashes are recorded
  separately, for the pilot.

## 2026-12-24 — S8-B pilot: official preflight fails at 16,384; no case run

- **Before:** `ollama ps` empty (no Qwen); no project Python process (two 20 MB
  `multiprocessing` workers of another application, not this venv, holding no model).
- **Official preflight** (`GlobalMemoryStatusEx`): 11,367 MiB available, 8,710 MiB commit
  available (limit 44,765).
  - 4,096: **pass** (needs 9,448 / 8,424).
  - 16,384: **fail** (needs 11,848 / 10,824; short 481 MiB of RAM and 2,114 MiB of commit).
  - A Windows counter read moments later gave 10,873 MiB available and 8,558 MiB commit free.
- The brief requires both to pass, so **none** of B09, B01 or B03 was run, not even B09 at
  4,096. Nothing was loaded, so no output, timing or memory measurement exists.
- **Future reproducibility improvement (not a blocker):** `bundle_digest` covers the S5/S7
  result digests, which include wall-clock timings, so re-preparing identical inputs gives a new
  digest (r1 → r2). A content digest that excludes timings would make re-preparation verifiable
  by digest alone.

## 2026-12-24 — B09 alone at 4,096: preflight passed, watchdog stopped the load (F28)

- Command: `benchmark_generation run --work data/benchmark/s8b/r2 --declaration
  data/benchmark/s8b/r1/cases_declared.json --cases B09 --out pilot_runs.json`. A first attempt
  with `python -I` failed to import the project before doing anything.
- Commit fell to 503 MiB during the load; the watchdog unloaded the model; B09 was not executed.
  Memory recovered. Outputs: `pilot_runs.json`, `pilot_B09_summary.json`.
- Harness record-keeping fix: a case skipped because of a stop is now written as `not_executed`
  (B09 had no entry). Guard, watchdog, thresholds, inputs, prompt, schema and options are
  unchanged.
- Not done: B01, B03, other cases, repeats, input changes, S8-C. Nothing staged.

## 2026-12-24 — C70: memory preflight corrected (no model load)

- `benchmark_generation.py`: `COMMIT_REQUIRED_MIB` (4,096: 11,200; 8,192: 12,000, derived;
  16,384: 13,500; 32,768: 16,500), absolute, margin and floor included. `preflight` reports
  `ram_ok`, `commit_ok`, the basis and "never a guarantee". RAM requirement, `GUARD`, watchdog,
  paging threshold, time limit and unload are unchanged.
- `tests/test_compact.py`: the "memory preflight (C70)" block, all synthetic; the interrupted load
  uses fakes, with no Ollama call.
- r1, r2 inputs, the declaration, `pilot_runs.json` and `pilot_B09_summary.json` are unchanged
  (hash-checked).

## 2026-12-27 — S8-B: Ollama 0.40.26 amended in (C71), B09 completed, pilot stopped by the paging check (F29)

- Environment amendment `s8b-env-1`, harness pin and tests; B09 clarification `s8b-clar-1`, written
  before generation. All 29 suites pass (offline, UTF-8, one by one).
- Official preflights: 17,535 MiB RAM and 24,421 MiB commit free; 4,096 and 16,384 both pass.
- `run --cases B09 --out pilot2_B09_runs.json`: completed. The harness then stopped for severe paging.
  B01 and B03 not executed; no retry. Model unloaded, memory recovered.
- New in r2: `pilot2_B09_runs.json`, `pilot2_B09_evaluation.json`, `pilot2_summary.json`. Earlier
  records are unchanged.

## 2026-12-27 — S8-B: monitoring, safety fixes (C72-C74) and B01 (F30)

- B09 reviewed (`reviews/s8b-review-B09.json`): a pass on its primary expectation, not fully correct.
- New `src/generate/benchmark_monitor.py`: one sample a second, no new dependency.
- `run --cases B01 --out pilot3_B01_runs.json`, once: completed in 658.3 s, then stopped for severe
  paging. Model unloaded, memory recovered. B03 not run.
- `data/benchmark/s8b/protected_manifest.json` lists the benchmark artifacts that must not change.

## 2026-12-27 — S8-B: compact input, scope label and prepared comparison (no model run)

- New code in `src/generate/`: `scope_label.py`, `model_view.py`, `model_view_check.py`, `benchmark_views.py`,
  `acceptance_cases.py`, `paging_rule.py`. New tests: `test_scope_label`, `test_model_view`, `test_benchmark_views`.
- Bundles for the 10 real cases rebuilt with the retrieval models only. Every field of their generation input
  equals r2's except `bundle_digest`, which covers run timings and never repeats. Stored in r3.
- Written once: `r3/runs_declared.json` (`s8b-comparison-1`, six runs), `acceptance/cases_declared.json`
  (`s8b-acceptance-1`, ten synthetic cases). Neither has been executed.
- The 424-file list of 2026-12-24 was **found** in an earlier session's temporary folder and stored in
  `data/benchmark/manifests/`; all 424 entries match. The reconsideration note said it could not be found.
  `protected-current.json` is a new, separate list of 452 files.
- `qwen3:4b-instruct` identified from the registry's manifest and small text layers. No weights downloaded.
- `tests/test_compact.py`: its import check now allows harness modules named `benchmark_*` to import each other,
  and forbids every other module from naming any of the three.
- Known error, left as is: the monitor's note on why per-process hard faults are unavailable is partly wrong
  (`benchmark_monitor.ALWAYS_UNAVAILABLE`).

## 2026-12-27 — S8-B: model-aware runner and Stage A (B09 run, B01 not run)

- New: `src/generate/benchmark_runner.py`, `benchmark_gguf.py`, `record_names.py`; `tests/test_benchmark_runner.py`.
- Downloaded `qwen3:4b-instruct` (0edcdef34593, 2,497,280,480 bytes of weights); every layer rehashed on disk.
- r4 written before the run: inputs, token counts, `amendment.json`, `authorisation-stage-a.json`; approval
  `environment/s8b-env-2.json`. r3 is unchanged (C76, C77).
- The monitor now records the model's hard faults and Windows' low-memory notice, so the proposed paging rule can be
  assessed completely. It would not have stopped B09; nor did the current rule.
- `run --run 4B-C-B09`, once: completed at the output limit, not comparable, no safety stop, memory recovered (F32).
- `gate --run 4B-C-B01`: refused, because B09 is not a complete, comparable answer. B01 was not run and nothing retried.

## 2026-12-27 — S8-B: B01 prepared and held (no model run)

- Architecture review of B09 recorded: failed answer, failed structured output, clean safety observation.
- The runner and monitor now record mains or battery power, and a later authorisation can replace Stage A's entry for
  one run. `r4/authorisation-b01.json` is prepared and **not pinned**, so the runner still refuses B01.
- Checked every applicability clause cited in B01: 12952's is lost before the compact view (C78). Stopped, as the brief
  requires. All other conditions for the run were met.
- B09's token increase reconciled (F33). Proposal for three corrections: `phase5_s8b_generation_corrections_proposal.md`.

## 2026-12-27 — S8-B: scope extraction repaired, relationship terms and instructions corrected (no model run)

- New: `scope_v1.py` (revision 1, frozen), `relation_label.py`, `evidence_validation.py`, `benchmark_r5.py`; tests
  `test_scope`, `test_corrections`, `test_benchmark_r5`. Changed: `scope.py`, `scope_label.py`, `evidence.py`,
  `model_view.py`, `model_view_check.py`, `benchmark_runner.py`, `benchmark_views.py`, `acceptance_cases.py`.
- Versions: `s8-scope-2`, `s8-scope-label-2` (0); `s8-relation-label-1`, `s8-model-view-3` (A); `s8b-concise-1` (B);
  prompt `s8b-prompt-4`. Intermediate D0 (0 alone) and D0A (0 and A) are stored; only D is planned to run.
- `benchmark_r5 bundles`, `inputs`, `validate`, `declare` run once each, `validate` twice (C81). Only the retrieval
  models were loaded. r1 to r4 are unchanged.
- `r5/runs_declared.json` (`s8b-comparison-2`): Stage A-revised B09 then B01, Stage B-revised the ten acceptance cases.
  The four open runs of `s8b-comparison-1` are superseded, not executed. Nothing is authorised.
- The audit's own description was corrected before it was protected (C80). A planned second audit was not written: the
  18 later documents had not been read well enough for it.
- Hash transitions: `data/benchmark/s8b/r5/source-transition.json`. New list: `manifests/protected-r5.json`.

## 2026-12-27 — S8-B: corrected r5 benchmark, B09 and B01 executed once each

- Source check of both cases in RBI's saved pages: passed (`reviews/s8b-source-check-r5.json`).
- `r5/authorisation-b09-b01.json` (`s8b-r5-b09-b01`) pinned in `benchmark_runner.LATER`. All 36 suites and all six manifests
  passed on that code before the first run.
- `run --run 4B-D-B09`, then `run --run 4B-D-B01`: both completed, no safety stop, memory recovered, mains power in every reading.
- Results: F36, F37. No retry; prompt, schema and inputs unchanged after the answers were seen. The ten acceptance cases, the
  superseded runs, the 14B and the 8B were not run.
- New list: `manifests/protected-r5-runs.json`.

## 2026-12-27 — S8-B: ten acceptance cases executed once each

- Inputs and declarations checked before the runs (`reviews/s8b-acceptance-input-check.json`): no material defect found. Two misleading labels
  were noticed only afterwards (C82).
- `r5/authorisation-acceptance.json` (`s8b-r5-acceptance`) pinned in `benchmark_runner.LATER`; no other code changed. 36 suites and seven manifests passed first.
- A01 to A10 in declared order, 18:09 to 18:25: all completed, none cut or interrupted, memory recovered each time, mains power in every reading.
- Results: F38, F39. The architecture review of B09 and B01 is recorded apart (`reviews/s8b-architecture-review-r5.json`). No retry, no change to the
  contract, no other model. New list: `manifests/protected-acceptance.json`.

## 2026-12-27 — S8-B: the 8B on the ten acceptance cases

- `qwen3:8b` as installed since August (500a1f067a9f): all layers rehashed, nothing downloaded. The registry's template is in use, not the one in the weights file.
  Thinking is on by default and was turned off with `think: false`.
- New: `environment/s8b-env-3.json`, `r5/tokens-8b.json`, `r5/authorisation-acceptance-8b.json`, `r5/source-transition-8b.json`, `tests/test_benchmark_8b.py`. The runner can
  send `think` and stops a series on thinking text or on more memory than assumed.
- 37 suites and all manifests passed before the runs. A01 at 19:34 as the safety pilot, then A02 to A10 until 20:19. All completed safely; six were cut at the output limit.
- Results: F40, F41, C84, C85. Proposal: `phase5_s8b_contract_revision_proposal.md`. No 4B or 14B run, no change to the contract.

## 2026-12-27 — S8-B: reduced contract, scope audit 2, claim check and answer construction, offline only

- No generator was loaded or run, nothing was downloaded, no gold data was read. The bge-m3 query encoder ran, on the CPU, for the 44 development inputs and inside the suites that have
  always used it. The eleven benchmark inputs were rebuilt from r5's stored evidence without it.
- New: `scope_v2.py` (revision 2, frozen), `model_view4.py`, `model_view4_check.py`, `answer_contract.py`, `claim_check.py`, `answer_build.py`, `benchmark_r6.py`. Changed: `scope.py` (`s8-scope-3`),
  `evidence_validation.py`, `acceptance_cases.py`, `benchmark_r5.py` (pinned to revision 2).
- New tests: `test_model_view4`, `test_claim_check`, `test_preserved_outputs`, `test_answer_contract`, `test_answer_build`, `test_benchmark_r6`.
- Records: `audits/scope-audit-2.json`, and in `r6/`: `inputs`, `acceptance_inputs`, `development_inputs`, `tokens`, `validation`, `offline-verification`, `source-transition`, `freeze`,
  `acceptance-author-specification.md`. New list: `manifests/protected-r6.json`.
- Results: F42 to F44, C86 to C89.

## 2026-12-27 — S8-B: loader, r6 runner, assessment form and author's folder; no generation

- New code: `case_loader.py` (`s8-case-loader-1`), `benchmark_runner_r6.py` (`s8b-runner-r6-1`), `benchmark_pins_r6.py` (empty), `benchmark_assessment.py` (`s8b-assessment-1`). Changed: `benchmark_runner.py`
  and `benchmark_generation.py` (r6 run ids; the request body in a function of its own, with an optional output format; two more fields in the answer record). The frozen r6 files are unchanged.
- New tests: `test_case_loader`, `test_benchmark_runner_r6`, `test_benchmark_assessment`, `test_r6_infrastructure`, and `loader_fixtures.py`.
- New folders: `s8b/r6-infra/` (records, freeze) and `s8b/author-handoff/` (all that the independent author needs).
- The 13 cited documents without a verdict were read: F45, C91, C92. Reader errors on invented sentences: F46. Model use: C90.
- No generator and no reranker was loaded, nothing was downloaded, no index was rebuilt, no gold data was read, no independent case was written.

## 2026-12-27 — S8-B: independent acceptance package validated, no model run

- `s8b/independent-acceptance/` (N01 to N08): 16 hashes match the author's record. Files unchanged. Own answers were saved before the expected ones were opened.
- New: `s8b/acceptance-readiness/` with own answers, `make_readiness.py`, `readiness.json`, `prepared-requests.json`, `status-reachability.json`, two draft authorisations,
  `execution-declaration.json`, `review-packet.md`. New list: `manifests/protected-acceptance-readiness.json`.
- Three steps first ran with the guard switched off by a shell mistake (tokenizer only, no model). They were repeated with it on, and the records were the same.
- Results: F47, C93. No generator, reranker or encoder was loaded, no gold data was read, no code was changed, nothing was pinned.
- Open: the runner reads `s8b/independent-cases/`, but the package stands in `s8b/independent-acceptance/`.

## 2026-12-28 — S8-B: approval A, B09 executed once on frozen r6

- The 16 acceptance files copied byte for byte to `s8b/independent-cases/`; every hash is the author's. The unchanged runner builds the same eight inputs from them. No independent case was run.
- `r6-infra/authorisation-pilot-b09.json` pinned in `benchmark_pins_r6.py`, the only code file changed. N01 to N08 and B01 stay refused.
- The offline guard blocks Ollama altogether and is unchanged. For the run a second guard (`r6-infra/pilot-b09/run_guard/`) loaded it and opened only the approved requests, by hash and once. Tested with 22
  forbidden actions and one rehearsal of the runner against a fake server.
- `run --run 4B-R6-B09`, once, 01:16: completed, no safety stop, memory recovered, mains power in every reading. Results: F48.
- **Guard slip, the second:** three small scripts (comparing two JSON files, writing the authorisation and the pin, reading the approval list) ran without the offline guard, because shell variables do not carry over
  between commands. No model, no connection. A wrapper now refuses to start without the guard.
- C91, C92 and C93 are not fixed. No generator but the approved run, no encoder, no reranker, no gold data. New list: `manifests/protected-r6-pilot.json`.

## 2026-12-28 — S8-B: approval B, N01 to N08 and B01 executed once on frozen r6

- Review of B09 recorded (`r6-infra/approval-b/decisions.json`): accepted, but its content comes from the program; it does not show how claims, citations or conflicts are handled, nor speed at 16,384 tokens.
  Facts that the program adds must in the end have visible citations.
- `r6-infra/authorisation-acceptance.json` pinned in `benchmark_pins_r6.py`, the only code file changed. A new guard for exactly nine requests refused 145 of 145 forbidden attempts before the runs.
- Executed in order, 01:36:03 to 01:50:35, no retry, no deviation, no safety stop. 17 checks after each run. Results: F49, F50. New defects: C94 to C97, not fixed. C91 to C93 are not fixed either.
- Nine assessment forms by an agent, consolidated in `approval-b/assessment.json`; packet with a correction proposal in `approval-b/review-packet.md`.
- Model-free suites after the runs: 259 passed, 0 failed, 0 skipped. No encoder, no reranker, no gold data. New list: `manifests/protected-r6-acceptance.json`.
- **N01 to N08 are used up as unseen cases.** A corrected revision needs new ones.

## 2026-12-28 — S8-B: r7 built, tested offline and frozen; no generation

- Decisions of the review recorded in `s8b/r7/architecture-decisions.json`: the r6 benchmark is accepted as an experiment, the r6 architecture is not final, one corrective revision is approved. Plan written before the code.
- New code: `claim_check2.py`, `answer_contract3.py`, `model_view5.py`, `evidence_extract.py`, `answer_build2.py`, `benchmark_r7.py`. No r6 file changed. No scope, eligibility, graph, retrieval or index change.
- Saved r6 responses of all ten cases rebuilt with r7 (`r7/replay/`). Results: F51, F52. Corrections: C93 to C97 in r7, new C98 to C101. C91 and C92 are approved for a separate task.
- 39 suites, 1,698 checks passed, 0 failed, 0 skipped, plus the freeze test. Suites on gold data, the encoder, the reranker and the index were not run. The guard refused one encoder load (C101).
- A few read-only or empty Python calls ran without the guard. No model, no connection.
- Records: `r7/freeze.json`, `r7/source-transition.json`, `r7/regression-plan.json` (not approved), `r7/author-handoff/` (P01 to P04), `manifests/protected-r7.json`. Packet: `r7/review-packet.md`.
- Nothing staged or committed. Waiting for the architecture review.

## 2026-12-28 — S8-B: r7.1 built and frozen; the regression stopped after B09

- Decision of the review: an assumed start date alone does not make an answer partial. New: `answer_build3.py` (`s8-answer-3`), `benchmark_runner_r71.py`, `benchmark_pins_r71.py`, two suites. The requests are those of r7.
- 14 suites, 645 passed, 0 failed, 0 skipped. Freeze `r7.1/freeze.json`. A new guard for exactly ten requests refused 547 of 547 forbidden attempts.
- `r7.1/authorisation.json` pinned: ten runs, once each. B09 ran at 04:00 and completed; safety stop "severe paging"; the series ended at 04:04. **Nine runs were not made, and nothing was resumed.** The file `run_guard/used/STOP` stays.
- Results: F53. New: C102, C103, not fixed. C91 and C92 are not fixed.
- No encoder, no reranker, no other generator, no gold data. Nothing staged or committed. New list: `manifests/protected-r7.1.json`. Packet: `r7.1/review-packet.md`.

## 2026-12-28 — S8-B: the other nine r7.1 runs

- Approved after the review of B09. The STOP file was moved to `r7.1/safety-stops/2026-12-28-B09/`; B09 keeps its safety stop and was not repeated. New authorisation for exactly nine runs, pinned; the first one is history.
- Fortnite was closed. Before each run the machine was read (`environment.ps1`, limits set beforehand); all nine readings were quiet.
- N01 to N08 and B01 ran once each, 04:33 to 04:49. No safety stop, no failed check, no retry. Results: F54. New: C104, C105. C91, C92 and C102 are not fixed.
- No encoder, no reranker, no other generator, no gold data. Nothing staged or committed. Four read-only prints of saved records ran without the guard.
- New list: `manifests/protected-r7.1-regression.json`. Packet: `r7.1/regression-packet.md`. The four fresh cases are not written.

## 2026-12-28 — S8-B: r7.2 built, tested offline and frozen; no generation

- Approved: C102 with the unsupported claim of B09, C104, C105, a runner path, a new author specification. Findings of the r7.1 review in `r7.2/decisions.json`. Plan written before the code.
- New: `claim_check3.py`, `open_parts.py`, `answer_build4.py`, `benchmark_runner_r72.py`, `benchmark_pins_r72.py` (empty). The frozen modules are used as second instances with a few names replaced. No request changes.
- 13 suites, 604 passed, 0 failed, 0 skipped, then `test_r72_freeze`. Replay of the ten r7.1 responses and ten r6 responses. Results: F55. New: C106 (not fixed), C107.
- C91, C92 and C106 are not fixed. The four fresh cases are not written; specification 4 is in `r7.2/author-handoff/`.
- A few read-only prints and text edits ran in Python without the guard. No model, encoder, reranker or gold data. Nothing staged or committed.
- Records: `r7.2/freeze.json`, `r7.2/stop-file-relocation.json`, `manifests/protected-r7.2.json`. Packet: `r7.2/review-packet.md`. Waiting for the architecture review.

## 2026-12-28 — S8-B: r7.3 built, tested offline and frozen; no generation

- r7.2 accepted by the review, with its rule for uncertain completeness. Approved: C106 only. Root cause and plan written before the code (`r7.3/implementation-plan.md`).
- New: `claim_check4.py`, `answer_build5.py`, `benchmark_runner_r73.py`, `benchmark_pins_r73.py` (empty). No frozen file and no request changes.
- 13 suites, 589 passed, 0 failed, 0 skipped, then `test_r73_freeze`. Replay of 20 saved responses: no difference. Results: F56. New: C108 (not fixed).
- Author folder copied to `r7.3/author-handoff/`: specification 4 unchanged; new folder of delivery, and the case id `P01` where the format page still had an old one. The four fresh cases are not written.
- Text edits ran in Python without the guard. No model, encoder, reranker or gold data. Nothing staged or committed.
- Records: `r7.3/freeze.json`, `manifests/protected-r7.3.json`. Packet: `r7.3/review-packet.md`. Waiting for the architecture review.

## 2026-12-28 — S8-B: the acceptance experiment on r7.3 stopped before generation

- Approved: validation and one run each of the independent cases P01 to P04 on frozen r7.3. All hashes, freezes and lists hold.
- Evidence-first answers written before the expected files were opened; they agree on all four cases.
- P03 is refused by the frozen loader (C109). Neither the case nor the loader may be changed, so no case was run. No declaration, approval or guard table was made.
- Foreseen on hand-written outputs: P02 gets "partly answered" and not "answered" (C110).
- No model, encoder, reranker or gold question was loaded. Nothing staged or committed. Report: `r7.3/acceptance/stop-report.md`. Waiting for a decision.

## 2026-12-29 — S8-B: four independent cases ran on frozen r7.3

- Approved: P03 version 2 by the independent author, and one run each of P01, P02, P03 version 2 and P04. The original P03 and the stop report are preserved.
- Version 2 validated offline: only the period wording, two end dates and four date phrases differ. The runner reads `execution-input/` through its setting `CASES` (`launch.py`); no frozen file changed.
- Guard `s8b-run-guard-4`: 272 forbidden attempts refused in the rehearsal.
- 01:15: first start refused by the environment check (browser: 15% CPU, 5.2 GB). Nothing loaded. After a new clearance the series ran 05:27 to 05:34: four runs, no safety stop, no failed check, no retry.
- Results: F57. New: C111, C112, C113. Not fixed: these, C91, C92, C108, C109, C110.
- `tests.test_r73_freeze`: 2 of 34 fail as expected (approval file filled, cases and runs exist). All freezes and lists hold.
- No encoder, reranker, other model or gold data. Nothing staged or committed. S8-B is not closed; a recommendation is in the packet. Waiting for the architecture review.

## 2026-12-29 — S8-B closed; drafts, temporary provisions and range comparisons corrected offline

- S8-B closed as completed experimentation (`data/benchmark/s8b/closure/`). No frozen file changed.
- C91: 3 drafts (3543, 1149, 1330) are never eligible. C92: 10 rows on temporary provisions, 7 applied, 2 wait for an embedding, 1 has no date. C109: a comparison that was not read whole asks for clarification.
- Scans: 28 documents with the word "draft"; temporary wordings in 14 documents (narrow) and 115 (wide), 41 looked at. Not complete.
- Index 2 in `data/index/v2/`: 4,995 entries from the embedding cache, no text embedded. The first index and the baseline are unchanged.
- Scope: 13 notes, no verdict changed (F59). New: C114 (open), C115.
- No generator, encoder or reranker ran, and the gold question files were not opened: suites that use them ran with those files answered as empty. **One slip:** two shortened lines of `phase5_s1_reachability.jsonl`, a report made from the gold questions, were printed (one question id, two document numbers). The corrections were already built and nothing was changed after it. A few read-only prints and text edits ran in Python without the guard. Nothing staged or committed.
- Packet: `phase5_pre_integration_packet.md`. Waiting for the architecture review.

## 2026-12-29 — S8-C built and tested offline; two texts embedded

- **Accepted by the architecture review:** the closure of S8-B, the corrections of C91, C92 (as architecture) and C109, the second versions of eligibility, index, search and evidence, the 13 scope notes, and the stated limits of coverage. At that time C92 still lacked two embeddings and their use in retrieval. Both are done now.
- **Exposure of evaluation data, exact record.** On 29 December 2026 at 06:23:31 IST one command printed the first 100 characters of the first two lines of `phase5_s1_reachability.jsonl`, a report made from the evaluation questions: one question id and two document numbers. The question files were not opened. The code and the registries of C91, C92 and C109 were last written between 06:00 and 06:18 that day. **After** the print, the script of the review list and its output were written (06:24 and 06:25), so the earlier sentence "nothing was changed after it" was too wide: it holds for the corrections. The list comes from a scan of all circulars. Evaluation blindness is therefore not perfect and is not claimed. The report was not opened again.
- Encoder: one approved run, 08:06, exactly two texts, one load, under a guard of its own that refused all five forbidden attempts of its probe (`data/index/v3/embedding-run/`). No other model ran.
- C114 is refused before the search (`range_guard.py`). C112 is corrected in the S8-C component. New and corrected there: C116, C117.
- New: `component.py`, `runtime.py`, `status_layer.py`, `model_view6.py`, `answer_build6.py`, `evidence_extract2.py`, `search_v3.py`, `build_index_v3.py`, index 3. No frozen file changed.
- The local runtime is off by default and was never started.
- The 76 documents with temporary wordings: inventory and plan only (`temporal_review_plan.md`). Not read.
- Not corrected, as decided: C108, C110, C111, C113.
- Some read-only prints and text edits ran in Python without the guard; none used a model or the network. Nothing staged or committed.
- Packet: `phase5_s8c_packet.md`. Waiting for the architecture review. S9 and Phase 6 are not started.

## 2026-12-29 — The 76 candidate documents read for temporary validity (nothing applied)

- **Accepted by the architecture review:** S8-C, the outcome `no_usable_statement`, and skipping the model when no admissible evidence can support the answer. Skipped questions stay in the denominators of the evaluation. Neither was implemented further here.
- The inventory of 76 documents was reproduced without evaluation data, by the project's builders and by separate code (`data/notes/temporal_review/inventory_verification.json`).
- Each of the 76 documents and 179 wordings has a record with its source sentence. Proposed changes stand in a file of their own. The registry, the index and all code are unchanged.
- The result is not told here on purpose: an independent reader works from `data/notes/temporal_review/handoff/1-source-first/` first. After that, see `data/notes/temporal_review/review-packet.md`.
- No model ran, no evaluation question, answer or report was read, nothing is staged or committed. Waiting for the independent reading. S9 and Phase 6 are not started.

## 2026-12-29 — S9: register revision 2, index revision 4 and the pipeline, built and tested offline

- **Accepted by the architecture review:** the independent review of temporary validity (117 documents, 62 agreements, 14 disagreements; agents, not a person). Record: `temporal_review/acceptance-record.md`.
- Register revision 2: 35 rows, 11 enforced, 22 qualified, 2 recorded. The five saved RBI pages support dates only and are not searchable. Nothing was fetched.
- Encoder: one approved run, 18:26, exactly three texts, one load. Index 4: 4,998 entries. No other model ran.
- New: `src/pipeline.py`, `pipeline_config.py`, `trace.py`, `component2.py` and their parts; `pipeline.yaml`.
- **My mistake:** `config.yaml` was edited although it is frozen. The old suites found it, and it is restored byte for byte (C121).
- 630 invented questions with stand-ins: no failure (F64). Heat: F65.
- Unguarded Python before the S9 guard existed: `print(1)`, one call that failed on output, and one that printed the first 28,000 characters of the reconciliation file. No evaluation file was opened. The headings of `evaluator_requirements.md`, a document of rules, were searched.
- Not built: `src/eval/run_eval.py`. Planned and not run: the smoke test and the thermal investigation (`data/notes/s9/`).
- Nothing staged or committed. Packet: `phase5_s9_packet.md`. Waiting for the architecture review. Phase 5 is not closed and Phase 6 is not started.

## 2026-12-29 — Thermal guard, trace privacy and the frozen smoke test, offline

- **Accepted by the architecture review:** S9 (`s9.1/acceptance-record.md`). Phase 5 is not closed.
- Outside pages of Intel, NVIDIA, Lenovo, Microsoft and the Linux kernel were read for the thermal limits. The addresses are in `s9.1/thermal-report.md`. Nothing about the project was sent.
- The sensor was identified from the firmware tables, without administrator rights. Nothing was installed and no setting of the computer was changed. No load was made on purpose.
- New: `operations.yaml`, `src/operations.py`, `thermal.py`, `thermal_sources.py`, `trace2.py`, `pipeline2.py`, `generate/runtime_guarded.py`, `generate/benchmark_smoke.py`, and seven suites.
- The first full run of the offline selection had two failures: a docstring of mine named the benchmark harness, which two suites forbid in product code. Reworded, and the whole selection was run again.
- Temperatures were written down for 70 minutes, with tests and at rest. They changed the proposed limits and showed two faults of the new guard (C125, C126).
- The smoke freeze was made again after each change of code. None of the earlier ones was approved or used.
- The thermal policy is proposed. While it is, `pipeline2` and the smoke runner refuse real models.
- Four smoke questions are frozen (`data/benchmark/s9.1/smoke/`). None was sent to a model.
- No encoder, reranker or generator ran, and no further embedding was made.
- Unguarded Python: a few text edits and prints, and scripts that decoded the firmware tables and the downloaded documents with `-I`. None used a model, the network or an evaluation file.
- Nothing staged or committed. Packet: `phase5_thermal_readiness_packet.md`.

## 2026-12-30 — Approved thermal limits, evidence roles, lock on real models, successor smoke freeze; offline

- The review accepted the thermal investigation, the guard, trace privacy and the four questions, and rejected the proposed limits. Its own limits are in `operations.yaml` (`thermal-policy-2`).
- New: `thermal2.py`, `model_gate.py`, `evidence_v4.py`, `model_view8.py`, `answer_build8.py`, `component3.py`, `benchmark_smoke2.py`, `tests/rig_v5.py` and four suites.
- **Edited in place:** `src/pipeline2.py` and `tests/test_pipeline2.py`, because the review named this file as the approved path. Both are in the list `protected-s9.1-1.json`. The earlier bytes are in `data/benchmark/s9.2/before/`.
- **A real thermal stop at 12:18, during an offline test, with no model** (C130). The file is still there and blocks real models.
- The earlier smoke freeze is unchanged. Successor: `data/benchmark/s9.2/smoke/freeze.json`, with `differences.json`.
- The overlap of the smoke questions with the evaluation was not assessed, and no evaluation file was opened.
- No encoder, reranker or generator ran. No smoke question was sent. Nothing staged or committed.

## 2026-12-30 — Decision on the thermal stop: files restored, 4845 corrected, S1 not run

- The review accepts the stop of 12:18 as genuine. It stays. S2 to S4 are suspended.
- `src/pipeline2.py` and its test restored; successor `src/pipeline3.py` (C131). 4845: C132.
- S1 cannot run without reading the index and against a waiting stop. A correction is proposed and **not built** (`data/notes/phase5_s1_only.md`). No new smoke freeze was made, because the code it would name is not final.
- Seven small suites without index or model. `tests/test_pipeline3.py` and the whole path with 4845 were not run: they read the index.
- No model, no smoke question, no evaluation file. Nothing staged or committed.

## 2026-12-30 — Resources only when needed; runner for S1 alone; S1 not run

- New: `src/pipeline4.py`, `src/generate/component5.py`, `model_view9.py`, `benchmark_s1.py`, and `tests/test_pipeline4.py`, `test_deadlines.py`, `test_s1_only.py`. No earlier file was changed.
- `test_deadlines.py`, `model_view9.py` and `component5.py` were written shortly before the plan was reported, not after it.
- Freeze for S1: `data/benchmark/s9.4/smoke-s1/freeze.json` (`4d020027…`). Both earlier smoke freezes are unchanged.
- Ten small suites pass (`data/benchmark/s9.4/tests.tsv`). The suites that read the index were not run, so the ordinary way through `pipeline4` has only been tested with stand-ins.
- Unguarded Python: text edits and prints of invented questions. None used the index, a model or an evaluation file.
- The thermal stop is unchanged. S1 waits for the project owner. Nothing staged or committed.

## 2026-12-30 — S1 ran once, on the owner's confirmation

- Freeze `4d020027…`, 20:50:41. All 11 checks hold, route `parser_only`; no index, no model. Trace `604a80de-e1ff-42b7-b7c1-508b4dab792a`.
- Processor sensor 65 °C before and 67 °C after, card 50.7 and 50.5 °C. The thermal stop is unchanged.
- The answer does not meet the point "needs one day or two days to compare" as worded. Recorded in `data/benchmark/s9.4/smoke-s1/assessment.md`; neither text was changed.
- No retry. S2 to S4 stay suspended. Nothing staged or committed. Phase 5 is open.

## 2026-12-30 — S1 accepted; plan for moving the real-model runs to another machine

- S1: 11 of 11 accepted, the clarification accepted by the reviewer, one frozen point unmet as written, human validation pending (`data/notes/s9.4/acceptance-record.md`). Its records are unchanged. The wording issues go to Phase 7.
- New: `data/notes/phase5_migration_plan.md`, `data/notes/s9.5/transfer-inventory.json` (built by a script outside the project), F74.
- Read only: code, settings, manifests, saved measurements, Ollama's log. Public lists asked for version numbers of packages, PyTorch and Ollama; nothing was downloaded from them and nothing about the project was sent.
- The three large model files were not hashed again; the inventory gives the recorded values and says so.
- No index loaded, no model, no smoke question, no evaluation file, no code changed. The thermal stop is unchanged. Nothing staged or committed.

## 2026-12-30 — Decisions on the migration; design of the evaluation runs

- Decisions of the review recorded in `data/notes/s9.5/migration-decisions.md`: machine, CPU for encoder and reranker, bytes and manifests, parity as a condition, one environment for all headline rows, hidden processor temperature accepted with conditions. The two amounts are proposals; the owner has not approved them.
- New: `data/notes/phase5_evaluation_design.md` (matrix, baseline adapter, row 1b, boundary, workload, order of work). `phase5_migration_plan.md` is now revision 2, with criteria for every stage in section 6. F75, F76.
- Reconciling the configurations took 21:46:33 to about 21:52, inside the ten minutes. No line was found that approves D1 by name; later accepted records use it.
- Counted from text files: passages that pass the filter on eight days, missing vectors for 1b. The tokenizer of bge-m3 was loaded alone, without weights.
- No model, no index, no smoke question, no evaluation file. No code, setting or data file changed. The thermal stop is unchanged. Nothing staged or committed. Phase 5 is open.

## 2026-12-31 — Development paused; checkpoint for GitHub

- The owner paused development and authorised a commit and a push. State, open decisions and the point to resume: `data/notes/project-checkpoint.md`. Phase 5 stays open.
- Recorded from the brief: migration approved in principle, six headline configurations approved, decisions 2 to 11 of the evaluation design open, rental and transfer of evaluation data not authorised.
- The GitHub repository is public. Left out of the commit: the evaluation questions and files made from them, personal files, lists of running programs, and scripts with absolute paths. All stay on this computer unchanged.
- `CLAUDE.md` and `README.md`: status only. The README still said Phase 0.
- No index, no model, no test suite, no evaluation file opened. The thermal stop is unchanged (`bb575aff…`).
