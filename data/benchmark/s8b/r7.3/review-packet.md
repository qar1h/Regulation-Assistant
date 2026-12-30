# S8-B r7.3: review packet

28 December 2026. Offline work only: no model, encoder or reranker was loaded, no gold data was read, nothing is staged or committed. No person has validated any result.

**In short.** C106 is corrected: a compound written number is now read whole or not at all. The ten saved responses give exactly the same answers as under r7.2.
r7.3 is frozen and nothing is approved to run. The next step is the four fresh cases.

## 1. Root cause of C106

The number reader knew only single words and could start at any word boundary. A hyphen or a space is one, so it took the last word of a longer number, or
skipped the words before it. **Cardinals had the same defect:** "two hundred days" was read as 2 and 100, "one hundred and twenty days" as 20.

## 2. The correction

| Expression | Read as |
|---|---|
| Regular, up to 999,999, cardinal or ordinal, with hyphens or spaces: "twenty-fifth", "one hundred and twenty" | one number |
| A compound that is not regular: "one-fifth", "two dozen", "one and one fourth per cent", "twenty fifteenth", "1 crore 25 lakh", "2½ years", "1/2 per cent" | no figure, and no part of it either |

- In a claim, an expression that is not read leaves the claim **unresolved**, unless the cited text has the same expression. The reader then sees: *The number "two dozen days" could not be compared with the source. Read the source for it.*
- In a source, such an expression supports no figure of a claim.
- An open part is not called answered while the passage holds such an expression and the claims do not.

The corrections of r7.2 for years, amounts and references, its rule for uncertain completeness, the prompt, the input and all settings are unchanged.
Fractions in digits ("2½ years") are included because the same thing happened there: a claim of "2½ years" passed against "2 years".

## 3. Tests

| | Passed | Failed | Skipped |
|---|---:|---:|---:|
| 13 focused suites, 2 of them new | 589 | 0 | 0 |
| Freeze and integrity suite, after the freeze | 34 | 0 | 0 |

**Deselected: 49 suites.** 37 need no model but test nothing that r7.3 touches; 12 need gold data, a model or the index.

Four further checks:

- **27 new pairs of source and claim**, labelled before their first run. Wrong claims accepted: 13 under r7.2, 2 under r7.3. Right claims rejected: 5 and 0. One of the two, "half a dozen" read as "a dozen", is corrected. The other is limit 1 in section 7.
  I wrote both the pairs and the code, so this is no independent test.
- **262 statements in the older claim tables:** no result changes.
- **9,479 passages of real circulars:** in 191 (2.0%) r7.3 reads other figures than r7.2, for example 25 per cent where r7.2 read 20 and 5. It also showed a fault and a loss in my first draft; both are corrected.
- **2,107 numbers up to 999,999, each written in four ways** (part of the new suite): all read right, after a fault in my first draft ("eight hundred and ninety thousand") was corrected.

## 4. Replay of the ten saved responses

| | r7.2 | r7.3 |
|---|---|---|
| Whole answers that differ, besides the version names | | 0 of 10 |
| Status accepted, N01 to N08 | 7 of 8 | 7 of 8 |
| Right claims shown, or told from the records | 17 | 17 |
| The one wrong claim (B09) | withheld | withheld |

The ten older r6 responses are the same too. **What this shows is limited:** none of the 20 responses, nor their evidence, has a compound that was misread. The replay
shows that nothing was broken. That the correction works rests on the tests of section 3. The saved responses and earlier assessments are unchanged.

**Regressions found: none.**

## 5. Freeze and runner

- **Freeze:** `s8b-freeze-r7.3`, 107 files, sha256 `d4cadebc7902004cbb6f378032a6014f8a7f777192e0d00477676cf0e2317b47`. Three new source files; no frozen file changed. The exact changes and hashes are in [source-transition.json](source-transition.json).
- **Runner:** `s8b-runner-r73-1`, the r7.1 runner with the names, folders and two corrected modules of r7.3. Model, prompt, settings, context limits and safety stops are the same. For the same case its request is identical to that of r7.1 and r7.2.
  Tested with a faked model only. It knows `P01` to `P04` and no other case.
- **Integrity:** the five earlier freezes and all 16 earlier protected lists hold. The only difference is the known one: the STOP file of B09, moved with approval, same hash. The new list is `protected-r7.3.json`.

## 6. Author handoff

[author-handoff/](author-handoff/README.md). Specification 4 is unchanged, word for word. Two references are updated: the folder of delivery, `independent-cases-r7.3/`, and the example case id on the
format page, which still said `N01`. The pages name no defect, no earlier case and no earlier result, and they do not ask for compound numbers. Nobody has been commissioned.

## 7. Remaining limits and blockers

1. A written number without a unit that the check knows ("five members", "fifty thousand rupees") is still not compared. It was so before, for simple numbers too.
2. **C108, new, not fixed.** If a passage gives a second deadline with "it" ("may submit it by …"), an answer that states both deadlines can still be called partial. My r7.2 packet blamed C106 for this; that was only half of the cause. The error is on the careful side.
3. The claim check compares words and figures. How well it stops wrong claims of the model is still not shown.
4. B01, N05 and N08 are as before. C91 and C92 wait for their own task.
5. **Blocking a run:** the four cases are not written. The guard that lets only listed requests out can be given their requests only after that.

## 8. Changed files

- **New code:** `src/generate/claim_check4.py`, `answer_build5.py`, `benchmark_runner_r73.py`, `benchmark_pins_r73.py` (empty).
- **New tests:** `tests/test_claim_check4.py`, `test_benchmark_runner_r73.py`, `test_r73_freeze.py`, `number_probe.py`.
- **New records:** this folder; `data/benchmark/manifests/protected-r7.3.json`.
- **Changed:** `CLAUDE.md`, `data/notes/` (corrections, findings, log, plan), `data/benchmark/manifests/README.json`.

## 9. Deviations

- Text edits and a few read-only prints ran in Python without the offline guard. No model was involved.
- Fractions in digits were not in my written plan at first. The plan has a dated addition.

## 10. Decisions needed

1. May the author be commissioned with specification 4 and the r7.3 folder?
2. Does C108 stay as it is until the fresh cases have run? I recommend that: it is careful, not wrong, and a change needs a new freeze.
