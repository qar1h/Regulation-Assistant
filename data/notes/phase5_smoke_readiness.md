# Readiness for the supervised smoke test

30 December 2026. For the architecture review and the project owner. Written by the implementation agent. **No encoder, reranker or generator ran, and no person has validated anything here.**

## 1. State

The offline work is done. **S1 cannot start yet, for two reasons:**

1. **A thermal stop is waiting for the review.** At 12:18 an offline test ended at 93 °C on the processor sensor, over the new limit of 90 °C. No model was loaded. The guard wrote `data/runtime/THERMAL_STOP.json`, which blocks every real model. I have not removed it.
2. **The project owner has not yet confirmed** that they are present and the computer is ready.

**S2 to S4 will probably be stopped for heat.** Reading the index alone brings the processor to 93 °C for a few seconds, and the reranker works on eight threads for 27 to 130 seconds. S1 loads no model and can finish. A stop would be a finding, and the limits stay.

## 2. What was asked, and the result

| Check (section 6 of the brief) | Result |
|---|---|
| Thermal guard | passes at each limit: just below, exactly at, times, missing and old readings, card in use and not, slowing down, cancellation, failed cancellation, no restart |
| Every way to a real model | locked unless the guard of `pipeline2.py` is running with real sensors and the approved policy |
| 4845 | same role in evidence, model input, claim check, quoted passages, answer and trace. All 22 qualified rows checked |
| Trace privacy | passes, 68 invented questions |
| The four questions and their assessment points | the same file, byte for byte |
| Successor freeze | holds. `4b70d913983791185504d3791d7f24528c92c1d7852fe8c624d8b0e283fbeaa8` |
| Earlier freeze | unchanged, `8b280646…` |
| Index revision 4 | current, 4,998 entries |
| Historical freezes and protected files | 1,703 files, 2 differ (section 4). 13 evaluation files not opened, so not confirmed |
| Naive baseline | files unchanged, no forbidden import |
| Evaluation files | none opened. The offline guard refused five attempts by tests, two of them from a check of mine that has been changed since |

Tests: 24 suites. 18 pass. The other six fail for known reasons:

- `test_benchmark_runner`, `test_benchmark_8b`, `test_r73_freeze` need protected evaluation files; `test_benchmark_runner_r73` and `test_r73_freeze` also describe the time before r7.3 ran. Same counts as before.
- `test_operations` and `test_smoke` expect the rejected limits and the earlier freeze. `test_thermal_policy` and `test_smoke2` take their place.

The long selection of 65 suites was not repeated, because it heats the computer.

## 3. Limits in use

| | At once | After a time | To start, for 60 s |
|---|---|---|---|
| Processor sensor | 90 °C | 85 °C for 60 s | 70 °C or less |
| Graphics card | 85 °C, or its own sign for heat | 80 °C for 30 s | 65 °C or less |

Conservative project-selected operational limits, not manufacturer-certified safe operating thresholds. The processor has no usable sign for slowing down without administrator rights, so only the card's sign is watched.

## 4. What a reviewer should know

- **Two protected files were changed in place:** `src/pipeline2.py` and `tests/test_pipeline2.py`, because the review named that file as the approved path. The earlier bytes are in `data/benchmark/s9.2/before/`.
- **The lock also closes the baseline, the index builders and the benchmark runners.** Their files are unchanged, but they cannot load a real model now. Phase 6 needs a guarded way for them.
- **The successor freeze also has the runner and the cool-down.** The runner now waits after reading the index, before the guard begins. The guard's own minute and all limits are unchanged. Every difference has its reason in `data/benchmark/s9.2/smoke/differences.json`.
- **For the frozen instructions, unsettled evidence is written as `background_only`** with its note, because they know no other fitting word. How the model uses it is not known.
- "The smoke questions were selected from development requirements. Their overlap with the protected evaluation set has not been assessed."

## 5. Order of work for S1

The review decides about the stop file. The owner confirms: physically present, mains power, vents free, unnecessary applications closed. Then `environment.ps1 S1`, `benchmark_smoke2 run S1`, `benchmark_smoke2 after S1`, report, and wait for the owner. Memory limits are checked by the program: 15,000 MiB free RAM and 18,500 MiB free commit before a question, and the limits of each model before its load.
