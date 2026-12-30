# Moving the real-model runs to a Linux machine with a graphics card: plan

> **Revision 2, 30 December 2026.** The review has decided on the machine, the processor temperature, the parity check and one environment for all headline rows: [`s9.5/migration-decisions.md`](s9.5/migration-decisions.md). Sections 1, 6, 7, 8, 10 and 11 are brought up to date. The evaluation is designed in [`phase5_evaluation_design.md`](phase5_evaluation_design.md). Still nothing is rented, transferred, built or run.

30 December 2026. For the architecture review and the project owner. Written by the implementation agent. **A plan only:** nothing was rented, transferred, downloaded, implemented or run with a model. S1: [`s9.4/acceptance-record.md`](s9.4/acceptance-record.md). File list with hashes: [`s9.5/transfer-inventory.json`](s9.5/transfer-inventory.json) (`c23f3df8…`).

Marks: **[M]** measured earlier on the laptop, **[R]** read from code, files or public release lists today, **[E]** estimate.

## 1. In short

1. **The research code can move unchanged.** Parsing, dates, eligibility, search, ranking, evidence, prompt, checks and answers name no operating system. Only the layer around the models does: temperature, memory, paging, power, process list.
2. **On Linux no real model could start today, and that is right.** `pipeline4` asks the Windows registry which computer it is on before it opens the index, and would end there with an error. There is no unguarded way in.
3. **Keep encoder and reranker on the CPU.** They are approved there, the code refuses another device for the reranker, and it avoids a change of ranking. Only the language model uses the graphics card, as now.
4. **Graphics memory: 16 GB preferred, 12 GB at least, to be verified; 24 GB if the price is competitive** (decided). The generator needs about 7.5 GB at its largest context [E]. Processor cores matter as much: preferably 16 virtual ones.
5. **Most of the work is a new safety layer, a new freeze and a parity check.** The transfer is small: 143 MB of project files and 7.09 GB of models.
6. **All headline rows must give answers** (decided). As built, rows 1 to 5 give none; how they can is in the evaluation design.

## 2. What is portable

| Part | Finding |
|---|---|
| Independent of the system [R] | the research modules reached from `pipeline4`; `model_gate.py`, `thermal.py` and `thermal2.py` (judging and stopping, no sensor named); `trace2.py`; paths are built from the project folder |
| Windows only [R] | `thermal_sources.py` (temperature counter, registry, power state of the card); in `benchmark_generation.py`: memory, paging watch (`typeperf`), process list; in `benchmark_monitor.py`: power source, processes, counters, log path; `environment.ps1`; the process check in `benchmark_smoke2.py`; `tests/offline/guarded.sh` (`venv/Scripts`, `;` in the path) |
| Tied to this laptop [R] | `operations.yaml`: model, firmware, sensor, card, limits. Its reader accepts exactly the sensors `zone` and `card`. `s8b-env-2.json`: memory needs with the model split between card and processor |
| Absolute paths [R] | none in the code that runs, and no account name in any file of the inventory |
| Ollama [R] | reached at `localhost:11434`; version, model and template are checked before every request |

The import of these modules on Linux was read, not tried.

**Three traps:**

- **The cache cannot tell two machines apart.** The embedding cache compares library versions only. With the same versions on Linux it is accepted without a comparison of vectors. The parity check must therefore be a condition of the runner.
- **The usual PyTorch package would be refused.** The cache was made with `2.14.0+cpu`. A CUDA build has another version string. The CPU build for Linux exists and must be taken from PyTorch's CPU list.
- **Git would break the hashes.** 170 of the 176 source files have Windows line ends, the frozen hashes are of these bytes, and most of the files are not committed. Transfer bytes in an archive, never through Git.

## 3. Changes needed, none of them made

All as new files beside the frozen ones.

| # | Change | Kind |
|---|---|---|
| 1 | Sensors for Linux: the card through `nvidia-smi`, the processor if the machine shows it | execution |
| 2 | Operating settings of the new machine with its own identity, limits and approval, and a reader that accepts its sensors | execution |
| 3 | Safety functions for the generator: memory (also the limit of a container), paging, processes, power | execution |
| 4 | Approval `s8b-env-4`: the same model and Ollama version, memory needs measured on that machine | execution |
| 5 | A pipeline version that takes 1 to 4 and nothing else | execution |
| 6 | Smoke runner with a new freeze; offline guard script for Linux | execution |
| 7 | A pinned list of all packages (`requirements.txt` pins two) | execution |

**What could change an answer or a result, and is therefore not to be touched or must be declared:**

| Item | Effect |
|---|---|
| Processor type and thread count | last digits of vectors and scores; a near tie can change place. Checked in section 6 |
| Layers of the generator on the card | on the laptop 26 of 37 at 4,096 tokens and 15 at 16,384 [M]; on the new card probably all. **The wording of an answer can differ.** Declare it; do not hide it |
| Encoder or reranker on the card, other precision, larger batches | not allowed by this plan |
| Prompt, schema, options, context rule, index, registers, configurations | unchanged |

## 4. Inventory

Every file with size and sha256 is in the JSON file. The 176 source files equal the S1 freeze, and the 12 pipeline artifacts equal the freeze of 30 December.

### A. Smoke tests S2 to S4

| Group | Files | Size | Can it be rebuilt? |
|---|---:|---:|---|
| Source, without `src/eval` and `src/baseline` | 176 | 2.1 MiB | no |
| Settings | 4 | < 0.1 | no. `operations.yaml` goes as reference only |
| Parsed corpus | 9 | 19.9 | yes, from raw pages; not worth it |
| Registers of validity and status | 4 | 0.1 | partly, they hold reviewed decisions |
| Graph and source quality | 6 | 1.8 | partly, some rows are hand-read |
| Search entries and units, revision 4; entries of revision 1 | 4 | 35.2 | yes, checked builder |
| Embedding caches (three) | 46 | 17.7 | **do not regenerate** |
| Qdrant store, revision 4 | 2 | 59.0 | yes, without a model, but that needs files of revisions 1 to 3 too |
| Model approval, smoke questions | 2 | < 0.1 | no |
| Saved reference outputs | 4 | 0.1 | no |
| Small suites and the offline guard | 24 | 0.1 | no |
| **Project files** | | **136 MiB (143 MB)** | |
| **Models** | | **6.6 GiB (7.09 GB)** | download at the pinned revision, or copy |

### B. Phase 6, in addition

| Group | Files | Size | Note |
|---|---:|---:|---|
| Naive baseline with both indexes | 7 | 69.1 MiB | keep the saved vectors |
| Runner, run settings | | small | not built |
| Questions **without** answers | | small | an export that has to be built; see section 7 of the evaluation design |

A and B together: 215 MB of project files, the same models.

### Not to be transferred

| Material | Why |
|---|---|
| `data/eval/` with every file, `src/eval/`, `data/notes/phase4_*`, `decisions_applied.md`, `phase5_s1_reachability*` | evaluation, or made from it. `build_questions.py` is included on purpose |
| `CLAUDE.md`, `PROJECT_HANDOFF.md`, findings, corrections, log, `evaluator_requirements.md` | they discuss evaluation questions |
| `data/benchmark/s8b/` except the one approval file | saved cases with their expected answers |
| `data/traces/` | questions as asked |
| `data/runtime/` with the thermal stop | the state of this laptop |
| `data/backups/`, `data/raw/`, `.git`, `venv`, other models | not needed; Git also holds the owner's name and address |

The smoke questions file holds the points for a reader. The new runner may read it; the model never gets these points.

## 5. The same models

| Model | Identity to check | Files |
|---|---|---:|
| `BAAI/bge-m3` | revision `5617a9f6…`, `pytorch_model.bin` `b5e0ce34…` | 2,187 MiB |
| `BAAI/bge-reranker-v2-m3` | revision `953dc6f6…`, `model.safetensors` `d9e3e081…`, `tokenizer.json` `69564b69…` | 2,182 MiB |
| `qwen3:4b-instruct`, Q4_K_M | registry manifest `0edcdef3…`, weights `85e4a5b7…`, template in use `40c21f34…` | 2,382 MiB |
| Tokenizer of `Qwen/Qwen3-0.6B`, which counts prompt tokens | revision `c1899de2…`, five files, no weights | 15 MiB |
| Ollama 0.40.26 for Linux | `ollama-linux-amd64.tar.zst`, sha256 `af4d3fd9…2a802d`, 1.76 GB; published by the maker [R] | |

**Can they be reproduced? Yes for weights, tokenizers, template and settings.** The files do not depend on the system. All 65 installed packages have a Linux version of the same number for Python 3.11 [R]. Take Python 3.11.9, because the version is part of the reranker's record.

**How to check:**

1. Hash every file in full after the transfer, including the three large ones. **Today they were not hashed again**; the values are the recorded ones. The code itself never hashes the encoder's weights in full, only their file name.
2. Keep the cache layout of Hugging Face: weights stored under their hash with a link to them, and `refs/main` of bge-m3 pointing to `5617a9f6…`. The code reads both. Without them it refuses.
3. Work offline (`HF_HUB_OFFLINE=1`). Otherwise the baseline, which names no revision, could fetch a newer one.
4. A name in Ollama can be moved to other weights. Compare the manifest digest before the first load, and the template that Ollama reports.
5. Write down the settings that Ollama chose: context, parallel requests (1 on the laptop), flash attention, type of the cache, layers on the card. The context is sent with every request, so a default that depends on the size of the card has no effect.

**The model is the same if these hashes agree. The device is another matter:** it belongs in the record of every result. Results of the laptop and of the new machine are never put into one table. All rows of Phase 6, the baseline included, run on one machine.

## 6. Numerical parity

**CPU to CPU.** Small differences are possible because the libraries choose their routines by processor type. Known sizes on the laptop [M]: encoder at most 3.8e-7 between batch sizes; reranker 0.0 at repeat and at most 5.0e-6 between batch sizes; the closest neighbours in two whole pools 6.9e-4 and 5.5e-3 apart.

**CPU to card.** Other routines and another order of additions change more, by an amount that nobody has measured here. A changed place in the dense list changes the fused rank, and a changed score near a tie changes which five texts are evidence. It would also need changes in two modules, in the frozen `config.yaml`, another PyTorch build and a new acceptance of the cache. **Decided: they stay on the CPU for the first migration.** If speed ever makes it necessary, that is a decision of its own: CPU against card on the same machine, on whole pools, under a new fingerprint and before any scored run.

**The parity check is a condition of every remote run** (decision of 30 December). The runner starts nothing without a passed report for this machine, image and set of files; after a change the check is repeated. **It has not been run.** It uses no evaluation question: the questions are the development ones saved in `phase5_s5_dev_examples.jsonl` and one benchmark question.

| # | Stage | Check | Compared with | Pass |
|---|---|---|---|---|
| P1 | Tokens | counts of 60 question and text pairs | saved counts | equal |
| P2 | Store and eligibility | 4,998 points; eligible entries on 40 days in 4 settings | `v4/transition.json` | equal |
| P3 | Encoder | the fixed sample of about 30 texts again | cached vectors | largest difference in any number ≤ 1e-4 (the existing limit); report it against 3.8e-7 |
| P4 | Dense search | each sample text as a question, once with its new and once with its cached vector | each other, and set L | the same 50 groups in the same order. The largest difference of a score is reported |
| P4b | The baseline's search | the baseline's own `check()`, which embeds a sample again; then the first five of the sample texts, once with new and once with saved vectors | saved vectors | lowest similarity ≥ 0.999999 (proposed); the same five windows in the same order |
| P5 | BM25 | development questions | set L | the same words, candidates and order; scores equal to 1e-9 of their size. No model takes part, so nothing else is expected |
| P6 | Fused ranking | the same questions | set L | the same pool of 30, order, and added named documents. RRF uses places only: equal lists must give equal values |
| P7 | Reranker | the 60 saved pairs | saved scores | largest difference ≤ 1e-4, same order within each question |
| P8 | Evidence | evidence built from the **saved** ranked lists of set L | set L | equal byte for byte: cards, order, ids, periods, roles, records |
| P9 | Request to the generator | request built from the evidence of P8 | set L | equal sha256, prompt token count and context. No model is loaded |
| P10 | Repeat | P3, P4, P7 a second time | first time | equal to the last bit |

**Which differences matter**

| Class | What differs | What follows |
|---|---|---|
| 0 | nothing | pass |
| 1 | digits only, within the limit; same members, same order | pass, with the largest difference in the report |
| 2 | two neighbours change places whose scores are nearly equal (1e-6 apart or less in the dense list, 2e-4 for the reranker), and the texts used as evidence are the same | **stop and report.** The order changes the request, so the review decides |
| 3 | another text becomes evidence, another entry is eligible, a member of the pool changes, places change between scores further apart than that, or P1, P2, P5, P8, P9 or P10 fails | **fail.** No remote run |

A limit is not made wider after a result has been seen. P8 and P9 have no tolerance, because they are ordinary program steps on equal input. A different wording of the *answer* is not a failure and is not tested.

**Set L does not exist yet.** For index 4 no lists were saved on the laptop: `phase5_s5_dev_examples.jsonl` has the first five documents of index 1 only. Set L would be made once on the laptop without a model: cached vectors in the place of the encoder, fixed invented scores in the place of the reranker, then evidence and request. **It needs a permission of its own**, because opening the index heated the processor to 93 °C. Cool computer, one process, and the thermal stop stays. Without set L there is nothing to compare P5, P6, P8 and P9 with, and the proof for these stages is lost.

- 1e-4 in P7 is a proposal: two scores can then move towards each other by 2e-4 at most, less than a third of the smallest known distance.
- P3 must use `compare_sample`, which only reads. `check_compatibility` writes into the manifest of the cache.
- Threads: 8 for the reranker, as approved, and 8 for the encoder.
- **The generator has no parity of wording.** Checked are template, token count (every request does it already) and settings.

## 7. Hardware

| Need | Value | Basis |
|---|---|---|
| Encoder, main memory | 2.5 GB more, 4.3 GB with the search data | [M] |
| Reranker, main memory | 2.4 GB loaded, about 4.6 GB for a moment while loading | [M] |
| Highest, one model at a time | 6.7 GB | [M] |
| Generator, all buffers, at 4,096 / 16,384 | 3.3 / 5.0 GiB, card and processor together | [M] |
| at 8,192 / 32,768 | about 4 / 7.5 GiB, if all of it is on the card | [E] weights 2.6 GiB + 0.14 MiB for each token + buffers |
| Disk | 7.3 GB of transferred files; about 40 GB in use with system, packages and Ollama | [E] |

The context sizes that S2 to S4 need are not known: they were never run. In r5 eight of eleven benchmark cases needed 16,384; the runs of r6 to r7.3 used 4,096, and 16,384 for B01.

| Decided target | Why |
|---|---|
| 16 GB graphics memory preferred, 12 GB at least, 24 GB if competitive | about twice the estimated need. 12 GB counts as verified after a reading at each context size on the machine |
| 32 GB main memory or more | highest use measured is 6.7 GB with one model at a time |
| about 100 GB disk, durable, or checkpoints outside the machine | about 40 GB in use [E] |
| preferably 16 virtual cores | the reranker is fixed at 8 threads, and 8 virtual cores are usually 4 real ones |
| paid on demand | the runner ends the machine when it has no work |
| Type of machine | a whole virtual machine for one user, x86-64, NVIDIA card with a driver that Ollama 0.40.26 supports. A shared container hides temperatures, memory limits and other users |

**Order of loading:** encoder, unload, reranker, unload, generator, unload, as now. The larger card is no reason to change that.

**Bottleneck:** probably the reranker on the processor. It took 19 to 76 s for each of four development questions [M]. At that speed the three rows with a reranker would need 3.4 to 13.6 hours for 215 questions [E]; four questions are no sample. The speed of the generator on another card is not known and not estimated here.

## 8. Safety on the new machine

**The limits of the laptop do not apply there, and the stop of the laptop is not lifted by moving.** The stop file stays here. The new machine has its own.

| Point | Proposal |
|---|---|
| Identity | processor, card with its serial id, driver, system, image, Ollama. The runner refuses on a difference, as today |
| Sensors | list what can be read before anything is loaded. The card: temperature, both signs for slowing down, power, memory errors. **A hidden processor temperature is accepted** if the gap is written into every record and the provider states that it manages the heat protection. It is recorded as `not_available`, never as a number |
| Limits | from the slowdown temperature that the card itself reports, with a margin, approved by hash. A sign that the card slows down because of heat ends the run at once. **The numbers of the laptop are not carried over**: they belong to its sensors. An unapproved policy starts nothing |
| Hardware errors | memory errors of the card and driver errors (`Xid`), where they can be read. A new one ends the run; what cannot be read is named in the record |
| Memory | free memory measured with each model on that machine, then approved. Also the limit of a container, and swap |
| Cancelling | unchanged: between two texts for the reranker, by cutting the connection for the generator, and the end of the process if that does not work |
| Unloading | unchanged; afterwards check Ollama's list, main memory and memory of the card |
| Interruption | a stop file with an id of the machine. Temperature, memory, lost sensors, lost connection to storage and the spending limit each have their own reason. All are `safety_interruption` or a technical failure, never missing evidence |
| Restart | never by itself. A person reads the record, and the review decides |
| Presence | "at the computer" makes no sense there. Proposed: the owner says for each smoke question that they are watching live, can end the machine, and have the limits set |
| Money and time | limit for one question, one session and in total, held by the provider as well as by the program; the machine ends itself after a set time without work. Proposed: INR 500 for migration and smoke tests, INR 3,000 in all. **The owner has not approved them.** No prices were looked up |
| Access | Ollama on `127.0.0.1` only, access by key, no outgoing connection during runs, no trace sent to a service, results copied back with hashes, disk erased at the end |

**The baseline under the guard, without a change to it.** The lock on models already covers it, because it sits in `src/__init__.py`. A small runner outside `src/baseline` opens the guard, enters the stage `encoder` and calls the baseline's own function. The baseline still imports nothing of the project, and `test_baseline_naivety` stays as it is. The CPU build of PyTorch also keeps it on the processor: it names no device and would otherwise take the card by itself.

## 9. The remaining smoke tests

Questions, points for a reader and expected outcomes of S2 to S4 stay byte for byte (`182d4acb…`). S1 counts by its record and is not repeated. The earlier freezes stay.

**New freeze:** all of the earlier contents, plus the machine, driver, Ollama archive, package list, sensors, limits, spending limit, the report of the parity check, and the three earlier freezes by hash. A list says what differs from `4b70d913…` and why.

| Step | What | Ends the test if |
|---:|---|---|
| 1 | Identity of the machine; which sensors answer | something is not as approved |
| 2 | Hash every transferred file against the inventory; nothing extra, no evaluation file | one difference |
| 3 | Hash the models, then compare the names that Ollama reports | one difference |
| 4 | Offline checks without a model: imports, settings, traces, date ranges, guard with invented sensors, refusal without approval, refusal of evaluation files | one failure |
| 5 | Reading the index under the guard, with temperature and memory. **`pipeline4` has never done this with the real index** | a stop |
| 6 | Parity P1 to P10 | section 6 |
| 7 | Cancel test: end a load on purpose, see that memory comes back | not everything comes back |
| 8 | Freeze, approval of the review | |
| 9 | S2, then S3, then S4: one process each, once, started by a person after the trace before it was read | the operation does not work |
| 10 | Copy results with hashes, unload, end the machine, confirm that nothing is still being paid for | |

Required of each question: the checks that are frozen already (whole trace, expected outcome and days, eligible entries, one model at a time, every candidate scored, one request, everything unloaded, every citation leads to its evidence, quotations word for word), with the two sensors replaced by the approved ones. Written down: seconds for each stage, highest memory of machine and card, tokens in and out, context, layers on the card, temperatures, cost.

**"The operation works" and "the answer is right" stay two results.** The second is read by a person against the frozen points. Three questions give no rate.

## 10. What Phase 6 still needs

`run_eval.py` is a stub. Nothing was built, and no evaluation file was opened.

| Need | Requirement |
|---|---|
| Configuration | by name, no default; its fingerprint in every row; labelled runs never among the headline rows |
| Identity of a run | one id from configuration, question id, freeze and machine. **An id that has started is not started again.** A technical failure may be repeated only under a rule set before the first run, and both attempts stay visible |
| Continuing | one record for each question, written before the start and replaced as a whole at the end; a restart goes on with the first question that has no record |
| Interruption | `started` without an end is an interruption, not a wrong answer. The run waits for a person |
| Denominators | questions left out by the program and refusals count; interruptions are given apart and must be zero before a table is made |
| Traces | purpose `evaluation`, one trace id for each row, kept locally |
| One request for each process | the runtime takes one request, then refuses. Either one process for each question, which reads the index every time, or a successor that takes more under the approved policy. To be decided |
| Accounting | seconds for each stage, tokens, load times, cost; a limit that ends the run |
| Baseline | its own process and index, through the guard as in section 8 |
| Protection of the data | **the machine gets a neutral id and the question only**; the real ids name the category. The day of asking is one fixed setting. Expected answers stay on the laptop, and scoring is done there afterwards |
| Two measurements | retrieval by segment and side (R12 to R14) and answers (R18 to R28) in separate files. `applicable_rule_support` is read, not `supports_applicable_rule` |

**The three open questions of the first version are answered or proposed in [`phase5_evaluation_design.md`](phase5_evaluation_design.md):** answers for every headline row (decided, way proposed), answers for the baseline (adapter designed, not built), row 1b (definition proposed; 2,534 new vectors).

## 11. Blockers

1. The owner's approval of the two amounts, and of sending question texts to a rented machine.
2. The execution layer of section 3 is not written, and nothing has run on Linux.
3. Limits for heat and memory cannot be set before the machine is known. The provider's statement on heat protection is needed. Set L of section 6 needs a permission.
4. Reading the real index through `pipeline4`, and the whole way with real models, have never been run.
5. The decisions in section 11 of the evaluation design.
6. The overlap of the smoke questions with the evaluation is not assessed. Human validation of S1 is pending.
7. C108, C110, C111 and C113 stay deferred. None of 4 fresh cases passed in full on r7.3. **A faster machine does not change that.**
