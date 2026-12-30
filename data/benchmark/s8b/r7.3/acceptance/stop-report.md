# S8-B: the four-case experiment on r7.3 stopped before generation

28 December 2026. For the architecture review. **No model was loaded and no case was run.** The validation and all judgements here are by the
implementation agent, which is also the assessor. No person has validated anything. The cases were delivered after r7.3 was frozen.

## 1. Why it stopped

`P03.case.json` is refused by the frozen loader:

> date_differs_from_the_question: the question speaks of 2063-07-01, 2063-09-30 and 2064-04-01 (three single days); the case of 2063-07-01 to 2063-09-30 and 2064-04-01 to 2064-06-30

- **The case is right.** Its question states exactly the two periods in its fields, and specification 4 and the format page allow such periods.
- **The loader is too narrow.** It reads the question with the frozen question reader (`query_parser.py`) and requires the same periods. That reader takes each side of a comparison as one day, month, year or financial year. It has no way to read a range as one side.
- It is not the word "through": 28 other ways of naming two three-month ranges were tried on scratch copies ("to", "between … and …", quarters, month ranges), and none was read.
- Nothing else was found wrong with P03. A scratch copy that asks about July 2063 and April 2064 loads, with 1,885 tokens at a context of 4,096 and with all its passages.
- The author's page tells the author to run the loader's check. It prints this problem ("4 case(s), 1 problem(s)"). The authoring report is not in the repository, so whether it named the problem is not known.

The case may not be changed, the loader is frozen, and the experiment is approved for exactly four cases. So nothing was run, also not P01 and P02.

## 2. Validation

| | P01 | P02 | P03 | P04 |
|---|---|---|---|---|
| Hashes as approved (both files) | yes | yes | yes | yes |
| My evidence-first answer agrees with the expected one | yes | yes | yes | yes |
| Frozen loader | loads | loads | **refused** | loads |
| Prompt tokens / context | 1,021 / 4,096 | 1,438 / 4,096 | - | 984 / 4,096 |
| Evidence missing from the input | none | none | - | none |
| Same request when the expected file is changed, removed or corrupt | yes | yes | - | yes |
| Status that a hand-written correct output gets | answered | **partly answered** | - | not answered |

The evidence-first answers were written before any expected file was opened (`evidence-first.md`). The brief had already named the four statuses, so the statuses were not blind.
The authored statuses follow from the evidence. No expectation was changed.

## 3. Two results that can be foreseen, whatever the model writes

These are limits of the frozen program, not faults of the cases. They do not block a run.

**P02 probably cannot reach its accepted status.** The circular covers banks "that provide online funds transfers to customers". The question speaks of
a bank "restoring online funds transfers", which is such a bank. The program compares the words, does not find the condition in the question, and
treats the bank as covered only in part. It then adds "whether the supplied rule text covers banks as asked is not settled" and gives "partly answered".
Four correct outputs in different wordings all got it. The line comes from the evidence and not from the model's text.

**P04 probably cannot state its first required point in full.** The author requires that the record names 064 as the newer circular and 037A as the
older reference, not confirmed. The program says that 064 is linked to "an older circular that is not identified with certainty" and names 037A only in
another line. A correct claim that says it in full was withheld. The answer also says that the records show no replacement for 037A, which reads oddly beside that record.

## 4. Integrity and machine

- Freeze `s8b-freeze-r7.3` holds: 107 files, record sha256 `d4cadebc7902004cbb6f378032a6014f8a7f777192e0d00477676cf0e2317b47`. All five earlier freezes and all 17 protected lists hold. The one known difference is the STOP file of B09, moved with approval; it has the same hash at its new place.
- `tests.test_r73_freeze`: one check of 34 now fails, as it must: it says that no fresh case exists yet. The test is unchanged.
- Read once at about 21:35: mains power, 17.7 GB of memory and 21.3 GB of commit free, GPU 58 °C. Fortnite was not running. The Epic launcher and Roblox were in the background, as in the quiet runs of r7.1.
- Not made, because they need four loadable cases: the execution declaration, the approval entry, the guard table with its rehearsal. `benchmark_pins_r73.py` is still empty.

## 5. Decision needed

| | What | Effect |
|---|---|---|
| **1, recommended** | The author changes P03 so that each side is one month, for example July 2063 and April 2064, in both files. New hashes, then all four run on the unchanged freeze | keeps every rule, base, exception and gap of the case. The author learns one limit of the format and nothing about results. The case is then a second version, and the report has to say so |
| 2 | Run P01, P02 and P04; record P03 as "could not be loaded" | fastest. The only comparison is lost |
| 3 | Correct the reader or the loader | a new freeze, and the cases would then have led to a change. Not recommended now |

For the closure of S8-B: a reader who compares two quarters gets no such comparison from the question reader. This belongs on the list for S9 (C109).

## 6. Deviations

- One read-only print of an earlier authorisation ran in Python without the guard.
- A search for file names went over the whole project folder and so also scanned `data/eval/dataset_notes.json` for the ids P01 to P04. It printed nothing from there. The question files were not searched or opened.
- Performance, assessments and the closure recommendation of the brief do not exist: there was no run.

Files: `evidence-first.md`, `case-validation.json` with `validate.py`, `status-reach.json` with `status_reach.py`, this report. Also C109 and C110 in `corrections.md`, `log.md` and `CLAUDE.md`.
