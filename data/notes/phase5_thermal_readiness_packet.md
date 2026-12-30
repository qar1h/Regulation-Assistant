# Thermal safety and smoke-test readiness

29 December 2026. For the architecture review. Built and tested by the implementation agent, offline. **No encoder, reranker or generator ran, and no person has validated anything here.**

## 1. Recommendation

**Ready for a decision on the smoke test, after two approvals: the thermal numbers and the smoke test itself.** Phase 5 is not ready to be closed, because the pipeline has never run with real models. Phase 6 is not started.

Decisions needed:

1. **The thermal numbers** (section 4). I recommend the proposed ones: stop at 95 °C at once, at 90 °C after 180 s, at 85 °C after 600 s. A strict version is beside them; it would very likely stop the reranker in ordinary work.
2. **The smoke test** (section 8), one approval that names the freeze. It must say whether a question overlaps with the evaluation. I did not check that, because it needs a protected file.
3. **Is S3 good enough as the current-rule question?** Our texts cannot answer it in full. I recommend keeping it as a test of an honest limit. A question that can be answered in full would need a new freeze.
4. **May the model go on seeing 4845 under "rule text for this period", with its warning?** The answers were right in every check, so I changed only the trace (section 6). I recommend leaving it.

## 2. The computer and the sensor

Lenovo ThinkPad X1 Extreme Gen 3 (20TK001JUS, firmware N2VET29W 1.14), Intel Core i9-10885H, NVIDIA GeForce GTX 1650 Ti with Max-Q Design.

**The sensor that read 93 and 94 °C is the one that Lenovo's firmware calls "Sensor 0 CPU".** The firmware tables show that Windows' only thermal zone reads the same register. Whole degrees, new about every two seconds, exact conversion from tenths of a kelvin.

**Still uncertain:** Lenovo does not say whether it lies inside the processor or beside it. There is no reading for each core without a driver, and none was installed. For the processor there is no usable sign of throttling; the graphics card has one.

## 3. What the makers document

| | Processor | Graphics card |
|---|---|---|
| Highest operating temperature | 100 °C, sensor error up to 5 | 102 °C |
| Slows itself down | at 100 °C | at 97 °C |
| Emergency shutdown | about 130 °C; Lenovo's firmware at 128 °C | 102 °C |

Lenovo allows a room of 5 to 35 °C. **No maker says how long 90 °C is acceptable.** Links and exact places: `s9.1/thermal-report.md`, section 3. Intel's product page could be seen only through a search result; the datasheet gives the same limit.

## 4. Proposed rule

| | Processor sensor | Graphics card | Basis |
|---|---|---|---|
| Stop at once | 95 °C | 92 °C, or its own sign for heat | maker's limit less 5. For the processor that is Intel's sensor error, for the card a margin chosen here |
| Stop after a time | 90 °C for 180 s, 85 °C for 600 s | 85 °C for 30 s | chosen here, from measurements |
| Start only at | 70 °C or less for 60 s | 65 °C or less for 60 s | chosen here |
| Missing, invalid | 5 s | 5 s | chosen here |
| Unchanged value | 300 s | 900 s | chosen here |

After a stop nothing starts again by itself. A person looks, the review decides, at least 15 minutes pass, and the person removes the file.

**Ordinary work heats this laptop as much as the models do.** The offline tests alone reached 93 °C, 150 s at 90 °C or more, and 570 s at 85 °C or more. My first limits were stricter, and these tests broke them 17 times in 50 minutes. The proposed ones were chosen after that and have a small margin.

**The reranker's heat was never measured.** S2 would be the first time.

Policy `thermal-policy-1`, sha256 of the numbers: `fe15b1bd786d66cb5bbfc36804c23c07033cef3144407ec9f0c9007e754b9569`, status `proposed`.

## 5. The guard

`src/thermal.py` judges readings and knows no sensor. `src/thermal_sources.py` reads the two sensors. `src/pipeline2.py` puts the guard around encoder, reranker and language model. No new dependency and no administrator rights. **It refuses real models while the numbers are only proposed**, and on another firmware.

| Simulated case | Result |
|---|---|
| Normal, short peaks, rest | no stop |
| Too hot for its time | stop, `safety_interruption` |
| One reading at the limit; the card says that it slows down | stop at once |
| Missing, unchanged, impossible, jump to the firmware's 48 °C | stop; before a model, no start |
| Cancelled, model gone | "confirmed" in the stop file |
| Cancelled, model not gone | second attempt, then the file says that a person must unload it |
| A stage that does not end | the process ends itself |
| After a stop | every further start refused, also by a new process |

A thermal stop never says that the circulars lack something. The older guards for memory, commit, paging, power and time are unchanged, and one process still sends one request.

**The recordings found two faults in the guard, before any use:**

- The laptop switches an idle graphics card off. The guard would have called that a missing sensor and stopped almost every question (C125).
- A real 48 °C at rest would have been taken for a dead sensor (C126).

Both are corrected. After that the guard's rules were applied to all 4,193 readings of the day without a false stop, and before the second correction the whole guard had run on the real sensors for seven minutes.

`src/pipeline.py`, as accepted, has no heat rule. **Real models should run only through `src/pipeline2.py`.**

## 6. Circular 4845

Checked on 11 days from 2009 to 2024 with 6 invented statements each, offline:

- Found on every day after 2009. No end for the whole document.
- No statement from it came out without its condition.
- The three deadlines stay apart: issue of paper until 30 September 2009, purchases until 31 December 2009, recovery until 31 March 2010.

**One gap.** The trace marked its passage as support for an applicable rule even for 2012, because that field only means "passed the filter by date" (C122). The trace now also has `applicable_rule_support` with "not established" for such passages. Search, evidence, the text for the model and the answers are unchanged. **The evaluation of Phase 6 must read the new field.**

## 7. Words of a question in traces

| Purpose | Question |
|---|---|
| Development | text and hash |
| Formal evaluation | text and hash, in its own local folder |
| A user (**the default**) | hash only |
| Debugging | text and hash, only with an extra switch |

In hash-only traces the prompt, the raw output, the parsed question, error messages and the answer are withheld too, because each can repeat the question. Only fields on a closed list keep their text, so a new field is withheld until somebody allows it. 68 questions with an invented name: the name was in no trace and no file.

**Limits.** Dates, groups and the circulars found stay, so the subject can be seen. A short question can be found from its hash by guessing. Traces stay local and out of Git. Old traces were not changed.

## 8. The smoke test, frozen

`data/benchmark/s9.1/smoke/`, freeze sha256 `8b2806460733fd59579615806e175fad68695e9ce97c18267c65aa66b46a4067`. Plan: `s9.1/smoke-test-plan.md`.

| | Question | Expected |
|---|---|---|
| S1 | What holding period applied from 1 July to 30 September 2021? | unsupported, no model loaded |
| S2 | What relaxation of the minimum holding period applied to NBFC securitisation on 15 September 2019? | one past day, 11422 found, last day 30 June 2020 |
| S3 | What must an NBFC do before it outsources a financial service today? | live texts only; only a part can be answered |
| S4 | How did the liquidity support of the special purpose vehicle for NBFCs differ between 1 March 2009 and 1 June 2012? | two days, 4845 "not established" on the second |

One question for each process, one model at a time. The next starts only if the last one worked and a person has looked at it. The first failure ends the test. The program judges whether the parts worked; **whether an answer is right is left to a person**, with points and sources frozen beforehand. Every start is refused today, since there is no approval.

## 9. Tests

| | Suites | Checks | Failed |
|---|---:|---:|---:|
| Offline selection, second run | 65 | 2,964 | 0 |
| New suites | 7 | 238 | 0 |

- **The first run of the selection had 2 failures.** A docstring of mine named the benchmark harness, which two suites forbid in product code. I reworded it and ran everything again.
- After the second run only the guard, its settings, the smoke runner and their tests changed. The seven new suites and the two suites that scan the code ran again after that.
- **Not run: the 17 suites of S9's list**, for the same reasons as before. Of these, `test_baseline_naivety` was started: its 55 checks of isolation pass (50, and one for each of five new modules). Then it needs the encoder and stops.
- Inside the selection six suites leave out their part with real models.
- Stand-ins replaced every model. Nothing here shows the quality of search, ranking or answers.

**Protected files:** 1,703 checked in 30 lists and freeze records, 0 differences (1,540 older ones and 163 new). 13 evaluation files were not opened, so nothing is claimed for them. Index revision 4 is current with 4,998 entries. The indexes, `config.yaml` and the frozen benchmark files are unchanged.

## 10. Changed files

- **New code:** `operations.yaml`, `src/operations.py`, `src/thermal.py`, `src/thermal_sources.py`, `src/trace2.py`, `src/pipeline2.py`, `src/generate/runtime_guarded.py`, `src/generate/benchmark_smoke.py`
- **New tests:** `test_thermal`, `test_thermal_sources`, `test_operations`, `test_trace2`, `test_pipeline2`, `test_4845`, `test_smoke`
- **New records:** `data/benchmark/s9.1/`, `data/notes/s9.1/`, `data/benchmark/manifests/protected-s9.1-1.json`, this packet
- **Changed:** `.gitignore` (one line for `data/runtime/`), `CLAUDE.md`, `findings.md` (F66 to F68), `corrections.md` (C122 to C126), `log.md`, `phase5_architecture_plan.md`

Nothing is staged or committed.

## 11. Deviations

- The search for the sensor's identity took longer than the 15 minutes of the brief, and the recordings came after that.
- The smoke test was frozen five times, because the code changed under it. Only the last freeze stands. None was approved or used.
- A few Python commands ran without the guard: text edits, prints, and scripts that decoded the firmware tables and the downloaded documents. None used a model, the network or an evaluation file.
- A copy of the environment check of r7.1 lies in the smoke folder, because the original writes beside itself and r7.1 is closed.

## 12. What still blocks

1. The thermal numbers are not approved.
2. The smoke test is not approved, and the overlap with the evaluation is not checked.
3. Until the smoke test has run, nobody knows how hot the reranker gets, or whether the pipeline works with real models.
4. For Phase 6: `run_eval.py` is not built, and pauses between questions must be planned.
