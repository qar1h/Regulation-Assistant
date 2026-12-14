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
