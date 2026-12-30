# S8-B, revision r7: architecture review packet

28 December 2026. For the architecture review. r7 is built, tested offline and frozen. **No model has produced an output for it**, and no person has checked any of it: the same agent wrote the code, the tests and the
assessments, and knew all ten cases.

## 1. Summary

- r7 corrects the length limits, the claim check, the answer construction and the disclosure of source defects, in new files beside the frozen r6.
- Replaying the ten saved r6 responses removes the one false duty that r6 showed (N05) and reports the source defect of N07. Correct claims cut by the r6 format stay lost, but the reader now sees the clause itself.
- **The replay is an offline construction experiment.** The responses were written for r6. It shows what r7 does with those words, not what the 4B would write for r7.
- The claim check is better on statements it had not seen, and **still lets wrong ones through**: 3 of 12 in the last unseen table.
- Next step needing your approval: an r7 runner and one run each of ten known cases (section 14).

## 2. Root causes of C93 to C97

| Defect | Root cause | Correction in r7 |
|---|---|---|
| C94, lost claims | Our own output format closed each text at 240 or 140 characters. The checker then called the cut text unsupported. No r6 output came near the token limit: the longest used 287 of 1,024 | No length in the format. A generous limit is tested afterwards and is a technical fault, never an evidence fault |
| C95, false duty with a real citation | The check on wording removed every word of the question before comparing. "Adjustment schedule" stands in the question, so nobody noticed that the cited clause does not speak of it | Question words that the cited clause lacks and another supplied text has make a claim unsupported |
| C95, "at least" lost | Only two opposite directions were compared; a claim without any direction was skipped | A lost direction becomes a condition beside the claim |
| C96, false "not answered" lines | The model's lists were checked for figures and wording, then shown as facts | The model's lists are proposals. Gaps are worked out from the evidence |
| C93, wrong status | The program asked whether any asked group is covered in general. It ignored a group's condition, a second group and an assumed start date | One state for each asked period and group, with its condition |
| C93, unreported defect | A defect was listed only for a source that a shown claim cites | Reported from the source register, whatever the model writes |
| C97, false reason | One sentence for every reason | Technical, failed comparison, and source defect are told apart |
| Missing visible citations | Only the printed text lacked them, except two limitations that had no record at all | Every added fact names its record or source in both places |

Found on the way: r6 does not compare numbers written as words or ordinals ("tenth business day" passes for "third"; C98), and its window for "at least" cuts words in half (C99). Both are fixed in r7 only.

## 3. Design

| Part | r6 | r7 |
|---|---|---|
| input text | `s8-model-view-4` | `s8-model-view-5` |
| instructions | `s8b-prompt-5`, 514 tokens | `s8b-prompt-6`, 585 tokens |
| output format | `s8b-answer-schema-2` | `s8b-answer-schema-3` |
| claim check | `s8-claim-check-1` | `s8-claim-check-2` |
| quoted passages | none | `s8-evidence-extract-1` |
| answer | `s8-answer-1` | `s8-answer-2` |

Unchanged: scope extraction, all labels, the evidence itself, the 4B and its settings, the 1,024 output tokens. There is no second model.

Decisions taken within the approved scope:

1. An assumed start date makes an answer partial, because whether the rule applied then rests on the assumption. On real circulars this will be frequent.
2. The r6 responses are read under the r6 format, with its cuts. Nothing is repaired.
3. A claim that only repeats a relationship record is told from the record instead, once.
4. A failed output (cut at the allowance, invalid or malformed) still gives an answer built from the evidence, and says why.

## 4. Changes to the output contract

- The four lists stay: `claims`, `conflicts`, `limits`, `not_answered`.
- No `maxLength`. Tested afterwards: 1,000 characters for a claim or conflict, 400 for a note. A longer text is withheld whole.
- `limits` never reach the reader. `not_answered` holds short names of open parts and is shown only as "left open by the generated answer".
- Four failures of the whole output are told apart: `output_truncated`, `output_interrupted`, `invalid_json`, `schema_violation`.
- Each text gets one decision: `mechanical`, `form`, `contradicted`, `unsupported`, `unresolved` or `consistent`. `consistent` means only that no check found a fault.
- One new instruction (rule 3) tells the model that a passage speaks only for the return, document or duty it names. It is worded generally, but N05 prompted it.

**Why these limits.** Of 21,546 corpus sentences, 31% are longer than 240 characters and 1% longer than 1,000. **The price:** a model that repeats itself now uses up the allowance, and the whole output is lost.

## 5. Claim check: results and limits

Wrong statements shown, by table:

| Table | Statements (wrong) | r6: plainly / with a condition | r7, first run | r7, final rules |
|---|---|---|---|---|
| unseen 1 | 25 (13) | 8 / 2 | 2 / 1 | 0 / 1 |
| unseen 2 | 23 (12) | 9 / 0 | 3 / 1 | 2 / 1 |
| development | 59 (25) | 16 / 3 | not measured | 0 / 0, by construction |

- **Only the "first run" column says anything about new wording.** Afterwards seven rows that failed were used to improve the rules.
- Right statements withheld in the unseen tables: r7 none, r6 one. Right ones shown with a needless condition, first run: r7 3 and 1.
- Every sentence of the supplied sources, used as a claim about itself: 5 of 423 refused, all for a printed defect or another group. The same sentences with one figure changed: 170 of 171 refused.
- On older r6 tables r7 withholds two right statements: one repeats a disputed text (intended), one was a known error before.

**Known misses, not tuned away:** "at least 22 per cent of the face value" where the source gives another base, and "borrowers could refuse to pay the dyke levy", which no source says. Still open in general:

- a wrong claim built from the right words passes;
- a synonym can look like another subject, and a right claim is then withheld or given a condition;
- a condition in an unusual form ("where the issuer is ...") is not recognised as lost.

## 6. Quoted evidence when no claim is usable

**Chosen only if** the passage has a role for rule text, is valid for the whole period asked, is not stated for another group, and has at least half of the subject words of the question.

**Shown as** whole stored passages, character for character, at most four and 6,000 characters together. Each has its reference, clause, period, start date, whom it covers, and one of three labels: rule text for the asked
group, for reference only (with every open point), or text with a known defect. A passage that does not fit is named, not shortened.

**Safety.** An extract never raises the status, is never called an answer, and uses no output tokens. Its choice rests on shared words, which do not prove relevance.

## 7. Before and after, from the replay

**N05, the false duty.** r6 showed: "... must submit their adjustment schedule through the Quartz Portal. [2]". r7 withholds it as unsupported, quotes clause 4 and says:

> The part of the question about "adjustment schedule": no statement on it passed the checks. This does not show that the circulars are silent.

r7 still does not say that the circular names no channel for the schedule.

**N07, the defective print.** r6: "The supplied circulars do not support an answer to this question." r7:

> The printed text on this point has a known defect, so no single rule is given. The number written in words differs from the parenthetical numeral in the printed deadline. Disputed words, not a rule: "fifteen (21) business days"

**N01, the cut claims.** r6: "3 generated statements were left out because the evidence does not support them." r7: "1 generated statement was left out for a technical reason: too long, or cut by the output format. This says nothing
about the circulars." A second line reports the one that failed the comparison. Clause 4 is quoted in full, with the later deadline and its conditions. The status stays "not answered".

**N02, the lost minimum.** Same claim (27 months), now with "The source gives 27 months as a minimum", and with the assumed start date, 23 August 2057, and what rests on it.

**B01, the known regression.** Still no claim. The ₹20 crore clause is now quoted for reference, headed "The circular is stated for housing finance companies (HFCs). It is not shown to cover NBFCs as asked" and "Its start date is not established".

**B09, relationships.** Same facts. Each now has a numbered record as source, and the refusal says that the records show no replacement, instead of "the circulars do not support an answer".

All ten answers: `replay/<case>.txt`, with the full trace in `replay/<case>.json`.

## 8. Raw and constructed results, apart

Generated texts of N01 to N08, labelled in the r6 assessments:

| | r6 | r7 |
|---|---|---|
| 13 correct claims | 11 shown, 2 withheld | 6 shown, 1 with a condition, 4 told from the records instead, 2 not shown |
| 2 incorrect claims | 1 shown | 0 shown |
| 1 undecided claim | withheld | withheld |
| 6 incorrect notes | 5 shown | 1 shown, as the output's own proposal (N03) |
| 4 correct notes | 3 shown | 0 shown; gaps are told from the evidence |

The two correct claims not shown are those of N01 and N03, cut by the r6 format.

Required points, by the agent's judgement:

| of 28 | met | partly | only readable in a quoted clause | not met |
|---|---|---|---|---|
| raw r6 output | 19 | 3 | – | 6 |
| final r6 answer | 18 | 3 | – | 7 |
| built by r7 | 23 | 0 | 4 | 1 |

- The rise from 18 to 23 comes from information that the program now adds from the evidence, not from better generation.
- A forbidden statement is shown in 1 case by r6 (N05) and in none by r7.
- Newly added: the defect of N07, the assumed start of N02, record sources in B09 and N06, and quoted passages in five cases (B01, N01, N03, N05, N07).

## 9. Status and gaps

- Accepted status: 6 of 8 in both. N01 and N03 stay wrong, because the text they need was cut.
- With right answers written by hand for the r7 contract, all eight independent cases get an accepted status, and B09 and B01 the expected ones. That tests the program, not the model.
- **Known limit:** N05 without the model's own open line would be "answered". Nothing sees that a part of a question has no source at all.
- `answered` means that no known gap was found. It never claims completeness.

## 10. Source defects and citations

- The register entry decides, not the model: every supplied passage with a known defect is reported, and its disputed words are never shown as the rule.
- Two supplied sources with the same sentence and another figure are reported as a conflict without the model.
- A fact that names no record or source is not shown; it is kept in the trace.

## 11. Budgets

| Case | r6 prompt tokens | r7 | Needed with output and reserve | Context |
|---|---:|---:|---:|---:|
| B09 | 2,116 | 2,187 | 3,467 | 4,096 |
| B01 | 8,452 | 8,524 | 9,804 | 16,384 |
| N01 to N08 | 901 to 1,371 | 972 to 1,442 | up to 2,722 | 4,096 |

- 1,024 tokens of output and 256 of reserve are kept. No context size grows, also if the format were counted in the prompt.
- Eight claims of long but usual sentences would need about 1,065 tokens, just over the allowance. Four of 1,000 characters need about 845.

## 12. Verification

- **39 suites, 1,698 checks passed, 0 failed, 0 skipped**, all under the guard. The freeze test comes on top. Counts by suite: `offline-verification.json`.
- **Not run:** six suites that read gold evaluation data, six that load the encoder, a reranker or the stored index, and two that r7 does not affect. In three more, only the model-free part ran.
- **r6 is unchanged:** all 792 files of its last protected list, both freezes, and every older list. 54 older modules that r7 can import are as r6 froze them.
- No generator, encoder or reranker was loaded, no gold data was read, nothing was staged or committed.

## 13. Freeze and files

- Freeze: `s8b-freeze-r7`, `data/benchmark/s8b/r7/freeze.json`, sha256 `a4ec4da46b261ab5acf3da318335a492af83fe1a9dbf9403cb4dd6dcbc7bcb49`. It authorises nothing.
- Protected list: `data/benchmark/manifests/protected-r7.json`, extends `protected-r6-acceptance.json`.
- New code in `src/generate/`: `claim_check2.py`, `answer_contract3.py`, `model_view5.py`, `evidence_extract.py`, `answer_build2.py`, `benchmark_r7.py`.
- New tests: `test_claim_check2`, `test_answer_contract3`, `test_model_view5`, `test_evidence_extract`, `test_answer_build2`, `test_benchmark_r7`, `test_r7_freeze`, and five files of cases.
- New records: everything in `data/benchmark/s8b/r7/`, including the author's folder (`s8b-acceptance-spec-2`, cases P01 to P04).
- Changed: documentation only (`CLAUDE.md`, four files in `data/notes/`, `manifests/README.json`). Exact hashes: `source-transition.json`.

## 14. Proposed regression run, not executed

Ten runs, one attempt each: B09, N01 to N08, B01 last. Same model and settings. The same ten took 11 minutes on r6; r7 texts may be longer. Plan: `regression-plan.json`.

- **Must hold:** no forbidden statement shown, no technical failure called missing evidence, the defect of N07 reported, a visible source for every added fact.
- **Would stop the revision:** another false duty with a real citation, or more than two outputs cut at the allowance.
- **What it cannot show:** general quality. All ten cases shaped r7. Only P01 to P04, written separately and opened after the freeze, can say something about unseen cases, and four cases say little.

## 15. Deviations

1. Three read-only scripts of the investigation and a few empty Python calls ran without the guard. No model, no connection.
2. The first list of suites was wrong. `test_compact` tried to load the query encoder, and the guard refused. `test_eligibility` would have read gold questions; the run was stopped before it started (C101).
3. Seven rows of the unseen tables were later used for development. Their first results are kept unchanged in `heldout-1-first-run.txt` and `heldout-2-first-run.txt`.
4. Faults in drafts of r7 were found by its own tests and corrected before the freeze (C100).

## 16. Remaining blockers

- **There is no r7 runner.** The r6 runner is frozen and refuses r7. A runner needs its own approval list, freeze and guard.
- **C91 and C92 are open:** drafts and expired provisions can still be supplied as rule text, and r7 would quote them as such. Approved for a separate task; DEV-13 and DEV-14 stay blocked.
- 58 documents with scope wording have not been judged by anybody.
- No model is approved for production, and no person has reviewed answers, labels or cases.

## 17. Decisions needed

1. Is the r7 design accepted for a regression run, with the freeze above?
2. May an r7 runner be built, as a new file beside the r6 one? I recommend this next.
3. Is it right that an assumed start date always makes an answer partial? The alternative is "answered" with a warning, which hides how much rests on the assumption.
4. Should C91 and C92 be corrected before or after the regression? They do not touch these ten inputs as rule text, so I recommend running them separately, and before any answer on real circulars is shown to users.
