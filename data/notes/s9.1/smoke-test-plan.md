# Smoke test with the real models: frozen plan

**Frozen on 29 December 2026. Not approved, not run.** It replaces `data/notes/s9/smoke-test-plan.md`, with the same four questions.

| File in `data/benchmark/s9.1/smoke/` | What |
|---|---|
| `questions.json` | the questions, expected paths, counts, and the points for a reader |
| `freeze.json`, sha256 `8b2806460733fd59579615806e175fad68695e9ce97c18267c65aa66b46a4067` | hashes of the questions, all code without evaluation and baseline, settings, index files, model identities, and the thermal numbers |
| `environment.ps1` | the accepted check of the idle computer, as a copy that writes here |
| `approval.json` | **does not exist.** Without it nothing starts |

Runner: `src/generate/benchmark_smoke.py`. Test: `tests/test_smoke.py`.

## Questions

Configuration `final`, reference date 12 September 2026, trace purpose `development`.

| | Question | Expected path | Eligible entries |
|---|---|---|---|
| S1 unsupported | What holding period applied from 1 July to 30 September 2021? | ends at clarification, `unsupported_question`. **No model is loaded** | none searched |
| S2 one day in the past | What relaxation of the minimum holding period applied to NBFC securitisation on 15 September 2019? | whole path, 11422 found, last day 30 June 2020 told if it is cited | 3,607 |
| S3 current | What must an NBFC do before it outsources a financial service today? | whole path, live texts only | 1,001 |
| S4 comparison | How did the liquidity support of the special purpose vehicle for NBFCs differ between 1 March 2009 and 1 June 2012? | whole path, evidence for two days, 4845 marked as not established on the second | 1,307 and 2,626 |

The counts and paths come from the real pipeline with stand-ins for the models. Keyword search alone puts the expected document at rank 2, 1, 1 and 2, so "found" does not depend on a guess about the encoder.

**S3 cannot be answered in full from our texts.** The live 12957 names the Directions on outsourcing, and those are not in the corpus. What we hold is the narrower rule for lending service providers in digital lending. A right answer is partial, or says that the texts do not settle it. So S3 tests an honest limit, and **no question of the four tests a current rule that can be answered in full**. If the review wants that, a question about due diligence on a lending service provider before the agreement would fit (12957, paragraph 6). It would need a new freeze.

**Overlap with evaluation questions was not checked**, because that needs a protected file. The approval must say what was found.

## What starts a question

`run` refuses unless all of this holds: the freeze fits the files; `approval.json` names this freeze, the question, who, when, and the result of the overlap check; the thermal policy is approved with the frozen numbers; the idle computer was read as quiet at most ten minutes ago; the question before it worked, and a person has looked at it. A question that began is never started again.

```powershell
data\benchmark\s9.1\smoke\environment.ps1 S1
venv\Scripts\python -m src.generate.benchmark_smoke run S1
# read the trace in data\traces\development, then
data\benchmark\s9.1\smoke\environment.ps1 S2
venv\Scripts\python -m src.generate.benchmark_smoke run S2 --looked-at S1
```

`approval.json`:

```json
{"approved_by": "...", "approved_on": "...", "freeze_sha256": "8b280646...", "questions": ["S1", "S2", "S3", "S4"], "overlap_with_the_evaluation": "..."}
```

## Loading

One process for each question, one model at a time: encoder, release, reranker, release, memory check, language model, unload. Before each model the computer must be cool for a minute (at most ten minutes of waiting). Memory limits are unchanged:

| Language model with | Free RAM | Free commit |
|---|---:|---:|
| 4,096 tokens | 5,348 MiB | 7,500 MiB |
| 8,192 | 5,948 | 8,100 |
| 16,384 | 7,148 | 9,300 |

## Two separate results

**1. Does it work?** Checked by the program, written to `results/S<n>.json`:

| Asked for by the brief | Check |
|---|---|
| Real encoder | one vector of 1,024 numbers with length 1, made in this run, and the model was released |
| Eligibility | the days read, the exact number of eligible entries, evidence for the asked days only, live texts only (S3) |
| Reranker | the approved model scored every candidate, and the scores differ |
| Generator | one request, finished by itself, not cut |
| Skipping without the model | S1 loads nothing. If the program leaves the model out of S2 to S4, the reason must be named |
| Evidence and citations | every citation leads to a passage, every quotation is in it word for word, the last day of 11422 is told, 4845 is marked |
| Resources | order of loading, heat watched before each model, no stop, memory returned (within 500 MiB) |
| Trace | twelve stages, saved, no contradiction |
| Unloading | the unload was confirmed |

**2. Is the answer right?** The program never says so. The points for a reader are frozen with their sources, and the result says "to be read by a person".

**The first failure ends the test.** That includes a start that was refused because the computer stayed too warm for ten minutes. Nothing is changed or repeated between questions. Four questions give no rate.
