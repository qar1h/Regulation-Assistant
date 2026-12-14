# Supersession validation report

Supersession relationships extracted from circular text, scored against RBI's
official withdrawal list (`data/lists/withdrawn_*.csv`, ~9,445 rows).

**Status: not yet run.** Fills in at Phase 2.

## Headline

| Metric | Value |
|---|---|
| Relationships extracted (regex pass) | |
| Relationships extracted (LLM pass, on what regex missed) | |
| Total extracted | |
| Precision vs official list | |
| Recall vs official list | |

## By extraction pattern

| Pattern | Matches | True positives | Precision |
|---|---|---|---|
| `in supersession of` | | | |
| `in partial modification of` | | | |
| `hereby rescinds` / `hereby repealed` | | | |
| `stands repealed` / `shall stand withdrawn` | | | |
| `for the words ... shall be substituted` | | | |
| LLM pass | | | |

## Relationships found that are NOT on the official list

These matter. Some are extraction errors, some are real gaps in the official
record. A sample is hand-checked and classified here.

| From | To | Evidence (quoted text) | Verdict | Note |
|---|---|---|---|---|

## Official-list entries the extractor missed

| Circular | Why missed |
|---|---|

## Known limitations

- Partial amendments ("in partial modification of clause 3(b)") depend on
  correct clause-boundary detection. Where the boundary is wrong the
  relationship is recorded at document level and flagged, rather than silently
  claimed as clause-level.
