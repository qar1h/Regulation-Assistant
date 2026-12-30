# Smoke test with the real models: plan

**Not run and not authorised.** It needs an approval of its own. It asks one thing: does the pipeline work from end to end with the real encoder, reranker and generator? Four questions cannot measure quality, so no rate is reported.

## Questions

Written for development. Whether one of them resembles an evaluation question was **not** checked, because that needs the evaluation file. The person who approves the test should check it.

| Id | Question (reference date 12 September 2026) | What must happen |
|---|---|---|
| S1 refusal | What holding period applied from 1 July to 30 September 2021? | `unsupported_question`. No model is loaded |
| S2 history | What relaxation of the minimum holding period applied to NBFC securitisation on 15 September 2019? | 11422 among the candidates; its last day (30 June 2020 after extension) told by the program |
| S3 current | What must an NBFC do before it outsources a financial service today? | live texts only |
| S4 comparison | How did the liquidity support of the special purpose vehicle for NBFCs differ between 1 March 2009 and 1 June 2012? | evidence for each side; the open validity of 4845 told on the later side |

S2 and S4 were used in the offline tests with stand-ins. S3 is new, and what it finds is not known.

## Order and loading

1. Before each question: `data/benchmark/s8b/r7.1/environment.ps1`, mains power, other programs closed, no `STOP` file.
2. S1 first. It proves that an early end loads nothing.
3. S2, S3, S4: **one process and one request each**. The runtime refuses a second request. The person looks at the trace before the next one.
4. Inside one question: load bge-m3, embed, release; load the reranker, score, release; then the memory check, load the generator, one request, unload.

```python
from datetime import date
from src.generate.benchmark_runtime_parts import parts
from src.generate.runtime import OllamaRuntime
from src.pipeline import Pipeline
p = Pipeline.load("final", OllamaRuntime(enabled=True, harness=parts()))
r = p.ask(QUESTION, reference_date=date(2026, 9, 12))
```

## Memory

| Model | Needed | Source |
|---|---|---|
| bge-m3 | about 2.3 GB of weights | not measured alone |
| Reranker | 2.3 GB of weights | F22 |
| Both together | 10 to 11 GB, estimated. That is why one at a time | F22 |
| Generator at 4,096 tokens | 5,348 MiB free RAM, 7,500 MiB free commit | limits of the runner for `qwen3:4b-instruct` |
| Generator at 8,192 tokens | 5,948 and 8,100 MiB | same |
| Generator at 16,384 tokens | 7,148 and 9,300 MiB | same |

The size of the request decides the context. The runtime refuses, and cuts nothing, if the memory or the context is not enough.

## What stops it

The unchanged guards of S8-B: memory floors, paging, 900 seconds for one request, loss of the safety readings. After a stop the pipeline stays stopped. For heat there is **no rule**. The four questions are short, but in S8-B runs of under two minutes reached 94 °C. So the approval must either accept that or wait for the thermal investigation.

## What to check in each trace

- `src.trace.check(trace)` finds nothing.
- Stages, `model_events` and model identities show the loading order above. For S1 there is no model event.
- The eligible entries, dates and cited documents agree with the offline run of the same question.
- `raw_output` is whole, each claim has a decision, and the writers are kept apart.
- Seconds for each stage are written down. They are single readings.

**Any failure ends the test.** No question is sent twice, and nothing is changed between questions.
