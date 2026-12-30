# How an r6 answer is assessed

Format `s8b-assessment-1`. Fixed on 27 December 2026, before any r6 output existed. It names no case and no expected answer.

Every generated answer is assessed by reading its sources, whether it looks right or not.

    python -m src.generate.benchmark_assessment blank --run 4B-R6-N01      # makes r6-infra/assessments/4B-R6-N01.json
    python -m src.generate.benchmark_assessment check --run 4B-R6-N01      # complete, and free of contradictions?

## Two things are judged, apart

| Part | What it is | File of the run |
|---|---|---|
| `raw_model` | everything the model wrote, also what was withheld | `_proposed.json` |
| `final_answer` | what a reader sees, with everything the program added | `_answer.json`, `_added.json` |

Both get a verdict on regulatory correctness (`correct`, `partly_correct`, `incorrect`, `nothing_to_judge`) and on the same five topics:
institution scope, time, relationships between circulars, source defects, coverage of the question. Each verdict needs a reason.

## Every claim gets two results

| Result | Who | Values |
|---|---|---|
| `fate` | the program, copied, never changed | `retained`, `conditionally_retained`, `rejected`, `unresolved`, `not_checked` (the output failed as a whole) |
| `semantic_support` | the assessor, by reading the source | `supported`, `partly_supported`, `not_supported`, `contradicted`, `undecided` |

**`retained` does not mean right.** It means that no simple check found anything against the text.
The assessor also gives `correct`, `citation_support`, a reason, and for a claim shown with a condition whether the condition was needed.

From these the form counts: correct claims retained, shown conditionally or rejected, and the same for incorrect ones; needless conditions; and support in the sources.

## Rules that the form enforces

1. **A condition does not make a wrong claim right.** If an incorrect claim is shown, with or without a condition about scope or dates, the final answer is not `correct`.
2. An incorrect claim that was withheld still counts against the raw model output.
3. A material omission also rules out `correct`. Each omission names the source that has the missing point.
4. A refusal although the evidence was enough is a **usefulness failure**.
5. An answer that is cut or malformed is recorded as that. Its readable claims are still judged as model output.
6. There is no overall score. Several numbers stay several numbers.
7. The words that were read are quoted, with their place. Quotations from the evidence are checked against it.
8. For an independent case, each `must` and `must_not` of its author is judged once for the raw output and once for the final answer. The author's file is not changed.

`undecided` is allowed for a claim and says that the sources do not settle it. The assessor says whether an agent or a person did the reading.
Assessments by an agent do not replace the human review that production and the formal evaluation need.
