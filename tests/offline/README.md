# Tests that run without models and without evaluation data

```bash
bash tests/offline/selection.sh OUT.tsv                    # the whole selection, about 25 minutes
bash tests/offline/guarded.sh LABEL -m tests.NAME          # one suite, or any other Python
bash tests/offline/guarded.sh protected tests/offline/verify_protected.py   # frozen files and protected lists
```

`guarded.sh` starts Python only with the guard. The guard refuses the encoder, the reranker, the generator, Ollama, every outside connection, and every evaluation file, its reports and the backups. A refusal is an error with a reason. **No suite ever gets an empty file in the place of an evaluation file.**

Suites run one after another: several open the same index store, which takes a file lock.

**What the selection shows:** the rules and the way the parts fit together. Encoder, reranker and generator are replaced by saved vectors, a stand-in and prepared outputs. It shows nothing about the quality of search, ranking or answers.

## In the selection

65 suites, 2,964 checks in the run of 29 December 2026 (`data/benchmark/s9/offline/selection.tsv`), and `test_pilot_40`, which passes as a whole. Six run with `--synthetic`, which leaves out their part with real models: `test_annotate`, `test_compact`, `test_evidence`, `test_model_view`, `test_rerank`, `test_search`.

**Two checks say more than they verified.** `test_benchmark_views` reads a refused file as "locked" and passes it over. Its two lines on "all files unchanged" therefore leave out the 13 evaluation files. The suite is older and was not edited.

## Not in the selection

**They need evaluation files.** They stop at the first one, and are not counted as passed. The number is what passed before that.

| Suite | Passed before | Needs |
|---|---:|---|
| `test_questions` | not started | the questions |
| `test_contracts` | 7 | the questions, near the start |
| `test_eligibility` | 108 | the questions, at the end |
| `test_query_parser` | 1 | the questions, for the check of overlap |
| `test_provisions`, `test_search_entries` | 0 | hashes of all data files, before anything else |
| `test_benchmark_r5`, `test_benchmark_r6`, `test_benchmark_8b`, `test_benchmark_runner` | 53, 21, 36, 98 | hashes of protected evaluation files |
| `test_r6_infrastructure`, `test_r7_freeze`, `test_r72_freeze` | 18, 5, 11 | the same |

The other hashes of the last two rows are checked by `verify_protected.py`, which counts the 13 evaluation files and does not open them.

**Their conditions are past.** `test_benchmark_runner_r73` (28 passed, 2 failed) and `test_r73_freeze` (13 passed, 2 failed, then an evaluation file) say that r7.3 has no approval, no pinned file, no case and no run. That was true until P01 to P04 ran on 29 December 2026. The assertions stay as they were written.

**They need a real model.**

| Suite | State |
|---|---|
| `test_baseline_naivety` | 50 checks of isolation pass. Then it asks the encoder whether the baseline returns a repealed rule |
| `test_benchmark_rerank` | not started. Its last part loads the reranker |
| the six suites with `--synthetic` | their part with real models is left out |
