# S1 only: what it needs, and a proposal

30 December 2026. For the architecture review. Written by the implementation agent. **Nothing described under "Proposal" is built. No model ran, and S1 was not run.**

## Can S1 run today? No

S1 ends in the third stage (clarification), before the search. The code still blocks or loads before it gets there:

| Where | What happens | Does S1 need it? |
|---|---|---|
| `Pipeline.load` (`src/pipeline.py`) | reads entries, units, 4,998 vectors, the Qdrant store, the lookup of excluded texts, graph, registers, scope, names | no |
| `Pipeline.load` | makes the encoder object. The model itself is not loaded | no |
| `Pipeline.load` | hashes 12 files for the trace, three of them of the index | no |
| `Pipeline._read` | takes the change days from all entries | no. They are used only for a period that was read |
| `pipeline3.load` | reads the state of the computer and starts sensors | no |
| `pipeline3.ask`, `Guard.__enter__`, `benchmark_smoke2.ready` | refuse every question while a thermal stop waits | **the refusal is right for models, and too wide for S1** |
| `benchmark_smoke2.verify` | expects heat readings for every question | no |

What S1 needs: the parser with its two date guards, `documents.jsonl` and `live_documents.jsonl` for references, the settings, and the functions that word the refusal. A test with an invented question of the same form shows this, with an alarm on the index days.

## Proposal

A new file `src/pipeline4.py`, a subclass of the one in `pipeline3.py`. No frozen file changes, no stage changes.

1. `load(name)` reads only the configuration, the settings and the policy. Everything else stands behind one function that runs at first use.
2. `ask` first reads the question with the unchanged parser. **If it must be sent back**, the unchanged stages 1 to 3 run with an object in the place of the resources that raises an error on any use. The trace says `resources: not loaded`, and names the thermal stop that is waiting.
3. **Any other question** goes the way of today: the thermal stop is checked first, then the resources are read, then the guard starts. So a waiting stop still ends it before the index is read.
4. The lock on real models stays closed in step 2, because no guard is running.
5. A runner for S1 only, with its own freeze: the same questions file, no S2 to S4, no index check, and heat checks replaced by "nothing was loaded". It checks the hash of the stop file before and after, that no single date was used, and that no store or model library is in the process. The confirmation of the owner stays necessary.

About 60 lines in the pipeline and 100 in the runner, with tests that need no index.

**What the review decides with it:** a question that needs no model may be sent back while a stop is waiting. The stop then still blocks every index, encoder, reranker and generator.

## Circular 4845

31 March 2009 is the first day given by the circular itself for the issue of paper. RBI's review of 27 October 2009 states later days, which the register holds. My code took the first day for an end (C132). Now:

| Dates asked about | Evidence role | Support |
|---|---|---|
| to 31 March 2009 | rule text | established |
| 1 April to 30 September 2009 | rule text with a condition | partly: all three actions open, the extending circulars are not held |
| 1 October to 31 December 2009 | rule text with a condition | partly: purchases and recovery open, issue of paper over |
| 1 January to 31 March 2010 | rule text with a condition | partly: only recovery open |
| from 1 April 2010 | background only | not established |

The passage stays findable on all days and has no end date. The note for the model in the middle rows is the frozen one for a passage with one limited provision. It names no day; the answer does.

## Suites that do not pass

| Suite | Why | A new defect? |
|---|---|---|
| `test_benchmark_runner`, `test_benchmark_8b` | need protected evaluation files | no |
| `test_r73_freeze` | the same, and two statements from before r7.3 ran | no |
| `test_benchmark_runner_r73` | two statements from before r7.3 ran | no |
| `test_operations` | expects the rejected limits | no |
| `test_smoke` | expects the rejected limits and the freeze of 29 December | no |

They were not run again. Because of the restoration, four more now describe an earlier state in part: `test_pipeline2` (written for a policy that is only proposed), `test_model_gate` (its last line names `pipeline2.py` as the only one that opens the lock), `test_smoke2` (the freeze of 30 December), and `test_evidence_roles` (the old boundary, for `evidence_v4`). This is read from their code. They were not run, because all four read the index.

## Another computer: what already has to be true

- **Windows.** Memory, sensor and power checks use Windows functions.
- **The thermal policy does not carry over.** `operations.yaml` names this Lenovo, its firmware and its graphics card. Elsewhere `load` refuses. Another computer needs its own identified sensors and its own approval.
- Python 3.11 with the recorded versions: torch 2.14.0 (CPU), transformers 5.16.1, sentence-transformers 6.0.1, numpy 2.4.6, qdrant-client 1.21.0, rank-bm25 0.2.2. Another version of the first four is refused by the embedding cache until it is accepted.
- Encoder `BAAI/bge-m3` at `5617a9f6…` and reranker `BAAI/bge-reranker-v2-m3` at `953dc6f6…`, both on the processor in float32; the reranker with 8 threads.
- Ollama 0.40.26 with `qwen3:4b-instruct`, id `0edcdef34593`. The runner compares the weights and the template.
- Free memory before a question: 15,000 MiB RAM and 18,500 MiB commit. For the language model alone 5,348 to 9,448 MiB RAM, by context length.
- The index store (`data/index/v4/qdrant/`) is not in Git. It is rebuilt from the saved vectors without a model.
- Moving the project means moving RBI texts, saved vectors and also the evaluation files, unless they are left out. That and any remote run need a decision. Nothing was prepared or sent.
