# What the architecture review accepted for S9

29 December 2026. Recorded by the implementation agent from the review's brief. **Phase 5 is not closed.**

| Accepted | State |
|---|---|
| Register of temporary provisions | 35 rows: 11 ends enforced, 22 shown with their condition, 2 for information |
| Index | revision 4, 4,998 entries |
| Embeddings | the three authorised texts (417, 12952, 12977). None further is approved |
| Pipeline | `src/pipeline.py`, one entry, a trace of twelve stages |
| `no_usable_statement` | an output without a usable statement is told as that |
| Leaving the model out | when no admissible evidence can support the answer. Such questions stay in every denominator |
| Offline tests | 65 suites, 2,964 checks, clean |
| 630 invented questions | **stand-ins for encoder, reranker and generator. This is not a validation with real models** |
| Circular 4845 | stays findable after 2009 as conditional, historical evidence. No end for the whole document |
| Question text in traces | kept for development and evaluation, hash only for users, text for debugging when switched on |

**Kept out, as before.** 17 suites do not run in the offline selection: they need evaluation files, a real model, or a condition that is past (`tests/offline/README.md`). 13 protected evaluation files were not opened, so their hashes are not confirmed. Nothing is claimed for either.

**`config.yaml`.** During S9 I edited this file although it is frozen. The old suites found it, and it was restored byte for byte (sha256 `9576df51…`, the frozen value; C121). No result was made with the changed file. It was not touched in this work.
