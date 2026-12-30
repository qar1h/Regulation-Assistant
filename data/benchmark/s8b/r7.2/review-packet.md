# S8-B r7.2: review packet

28 December 2026. Offline work only: no model, encoder or reranker was loaded, no gold data was read, nothing is staged or committed.
Assessments of answers are those of the development agent. No person has checked them.

**In short.** C102, C104 and C105 are corrected. In the replay of the ten saved responses nothing right was lost and nothing wrong appeared.
One new defect was found and left alone: "twenty-fifth" is read as "fifth" (C106, section 6). It can let a wrong deadline through.

## 1. Root causes and corrections

| | Root cause | Correction |
|---|---|---|
| C102, year | A year was refused with any comma behind it, then compared as a plain figure | A comma, full stop, hyphen or slash refuses a year only inside a figure or reference. The wider pattern does not read amounts ("₹2057", "2000 days"), circular references or clause numbers as years |
| C102, claim | A relationship whose circular is not identified was only "unresolved", so the claim was printed as a fact with a condition | A claim that gives such a link as a fact is withheld. One that itself calls the link uncertain is still shown with its condition. The program tells the uncertain link from the record |
| C104 | An open part was dropped only if one claim had all its words. That missed answers in other words, and could drop real gaps with familiar words | Each line is read for the kind of information it asks for and the thing it is about. Result: answered, open, or not determined (below) |
| C105 | "Start dates established" meant "no unestablished source among those used", which is true when none is used | A `state`: not applicable, not assessed, established, assumed, unresolved or mixed. The old field is null when nothing was assessed. The approved status policy is unchanged |

**C104 in detail.** A line is dropped only if a shown claim without a condition gives that information for every period and group
concerned; the cited passage gives the same about the same thing; and no exception, condition or deduction of the passage is
missing. A quoted passage never counts. If no claim gives the information, the line stays open. Otherwise the answer says that it could not be
determined whether the statements answer this part. **My choice, for you to confirm:** that last result still makes the status partial, with
its own reason `coverage_not_determined`, and is not called a known gap.

**How.** The frozen modules are unchanged. r7.2 loads a second instance of each and replaces a few named parts, so r7.1 still works in the
same process. Prompt, output format, input text, evidence, model and settings are those of r7.1; for the same case the request is identical byte for byte.

## 2. The six claims of B09

| Claim | Correct | r7.1 | r7.2 |
|---|---|---|---|
| 1 (R1, 2009) | no | withheld: "2009 is not in the cited evidence", a wrong reason | withheld: the record does not identify one of the two circulars, and the claim gives the link as a fact |
| 2 to 6 (R2 to R6; 2010, 2012 to 2015) | yes | withheld: the year "is not in the cited evidence" | no check finds anything. Not printed a second time, because the answer already tells the same from the records |

The status stays "not answered", which is accepted. The answer now says that one statement was left out, not six.

## 3. Replay of the ten known cases

An experiment in construction with the saved r7.1 responses. **It is not a result of r7.2**, and these cases shaped the corrections.
In all ten, the r7.1 answer was first reproduced word for word.

| Case | Status r7.1 → r7.2 | Accepted | What changed | Start dates |
|---|---|---|---|---|
| B09 | not answered → same | yes | section 2 | established → not applicable |
| N01 | partly answered → **answered** | now yes | the false open part "later deadline usage" is gone | established |
| N02 | partly answered → same | yes | nothing for the reader | not established → assumed |
| N03 | partly answered → **answered** | now yes | the false open part on balances and co-lender shares is gone | established |
| N04 | partly answered → same | yes | nothing | established |
| N05 | partly answered → same | yes | nothing; the real gap, the channel of the schedule, stays | established |
| N06 | partly answered → same | yes | nothing | established → not applicable |
| N07 | not answered → same | yes | nothing | established → not assessed |
| N08 | partly answered → same | no | nothing; the rule for housing finance companies is still left out | established |
| B01 | not answered → same | no | nothing for the reader; still no claim | established → not assessed |

- **N01 to N08:** status accepted 7 of 8 (r7.1: 5). 6 of 8 would pass in full (4): N05 still depends on how its gap is worded, N08 fails.
- **Right information:** all shown claims, records, gaps and quoted passages are the same in all ten. Nothing was lost.
- **Wrong information:** the one wrong claim (B09) stays withheld, now for a right reason. The undecided claim of N07 stays withheld.
- **Older r6 responses, ten:** no status changes. One line of N02, dropped before, is now told as uncertain, because its claim stands only with a condition.
- B01, N05 and N08 were not tuned for and did not improve.

## 4. Tests

| | Passed | Failed | Skipped |
|---|---:|---:|---:|
| 13 focused suites, 3 of them new | 604 | 0 | 0 |
| Freeze and integrity suite, after the freeze | 29 | 0 | 0 |

Not run again: 32 model-free suites, because no shared module changed, and 12 that need gold data, a model or the index.

**A probe of C104.** I wrote and labelled new lines before running them, once each. First 18: 4 errors, two of them a real gap called answered. I
corrected three causes; the fourth is C106. Then 16 more lines: 0 errors, and nothing was changed after that. I wrote both the lines and the code, so this is no independent test.

**One label now differs, on purpose.** The r7 suite expects "RBI/2009-10/19 consolidated RBI/2004-05/69" to be shown with a condition. Under
r7.2 it is withheld, as your brief asks. The other 260 of 262 statements in the claim tables get the same findings; one more gets this reason in addition.

## 5. Freeze, runner, integrity

- **Freeze:** `s8b-freeze-r7.2`, 106 files, sha256 `dfc972dc97922b641e4bf2b11b27b9ca617769a2af9bc85693b372ab79d1f838`. Four new source files; no frozen file changed.
- **Runner:** the r7.1 runner can carry r7.2 through a versioned path, `s8b-runner-r72-1`. Its gates, watchdogs, records and checks are the r7.1 functions, unchanged. Tested with a faked model only.
  It knows only `P01` to `P04`, so a known case cannot be run again. Nothing is approved.
- **Still needed before a run:** the guard that lets only listed requests out has to be given the four requests. That is possible only when the cases exist.
- **Older freezes** (r6, r6 infrastructure, r7, r7.1) and all 15 earlier protected lists hold, with one expected difference: `protected-r7.1.json` names the STOP file of B09 at its
  old place. The file was moved with approval, has the same hash, and is accounted for in [stop-file-relocation.json](stop-file-relocation.json). B09 keeps its safety stop.

## 6. Remaining defects and blockers

1. **C106, new, not fixed.** "Twenty-fifth" is read as 5 and "thirty-first" as 1. A claim "by the fifth day" passes against a source that says "by the twenty-fifth day". It was outside the approved corrections.
   I recommend correcting it before the fresh cases: it is the kind of figure a new case may well use, and it needs a new freeze.
2. The claim check still compares words. r7.1 gave it no wrong claim on N01 to N08, so how well it stops wrong claims is not shown.
3. B01 (no claim), N05 (wording of the gap) and N08 (a supplied rule left out) are as before.
4. A line in unusual words ends as "not determined" and makes a complete answer partial.
5. C91 and C92 wait for their own task. The four fresh cases are not written.

## 7. Author handoff

[author-handoff/](author-handoff/README.md), specification 4: exactly four cases, one for each of your areas. It names no earlier case, output or failure; the former list
of known limits is gone for that reason. Expected answers stay in a second file, delivered to `independent-cases-r7.2/`. Nobody has been commissioned.

## 8. Changed files

- **New code:** `src/generate/claim_check3.py`, `open_parts.py`, `answer_build4.py`, `benchmark_runner_r72.py`, `benchmark_pins_r72.py` (empty).
- **New tests:** `tests/test_claim_check3.py`, `test_answer_build4.py`, `test_benchmark_runner_r72.py`, `test_r72_freeze.py`, `open_parts_probe.py`.
- **New records:** this folder; `data/benchmark/manifests/protected-r7.2.json`.
- **Changed:** `CLAUDE.md`, `data/notes/` (corrections, findings, log, plan), `data/benchmark/manifests/README.json`.

## 9. Deviations

- A few read-only prints and text edits ran in Python without the offline guard. No model was involved.
- The new "not determined" result can lower a status that r7.1 did not lower, as the r6 line of N02 shows. The status there was already partial.

## 10. Decisions needed

1. Is C106 corrected first, as a small r7.3, or do the fresh cases go to r7.2 as it is?
2. Does "not determined" make an answer partial, as built?
3. May the author be commissioned with specification 4?
