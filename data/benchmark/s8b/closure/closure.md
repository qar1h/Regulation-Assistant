# S8-B: closure

29 December 2026. The numbers stand in `closure-record.json`; the evidence for them in `../r7.3/acceptance/`.

**S8-B is closed as completed experimentation. It is not a successful validation of regulatory answers.** The frozen revision r7.3 with `qwen3:4b-instruct` is the architecture for development. It is not approved for production.

## Result of the last experiment

Four independent synthetic cases, one run each, on prepared evidence. Strict assessment by the implementation agent.

| | |
|---|---|
| Full acceptance | 0 of 4 |
| Primary expectation met | 0 of 4 |
| Status accepted | 2 of 4 |
| Required points met | 8 of 18: 5 by claims of the model, 3 by the program |
| Model claims that omit a condition | 4 of 8 |
| Omissions that the checker detected | none |
| False replacement claims withheld | 1 of 1 |
| Safety stops, retries | none |

No explicitly false statement was identified in the final answers. **That does not make them safe: a missing condition can mislead as much as a wrong figure.**

P01 leaves out that the duty is for applications received through a broker. The omission is material, so P01 does not pass. Under a mild reading it would; that is noted only to show how much the result depends on one judgement.

## What these results do not say

- The evidence was prepared by hand. Retrieval, temporal eligibility, scope extraction and end-to-end accuracy were not measured.
- Generation runs, replays of saved responses and handwritten diagnostics are three kinds of result. They are kept apart, and there is no combined accuracy figure.
- No person has validated anything.
- The original P03 was refused by the loader (C109) and stays a finding of its own. P03 version 2 is another case. Neither may be run again.

## Carried forward

- **C112 is to be corrected in S8-C.** When claims are withheld, the fallback must keep useful evidence for each part and period of the question, and must not present an extract as an interpreted answer.
- **Deferred, with their risk:**

| | Risk that remains |
|---|---|
| C108 | an answered part is called open when the passage says "it" |
| C110 | an institution that plainly meets a condition is called partly covered |
| C111 | a reference without a slash is read as a figure, so a right claim can be withheld |
| C113 | "when was the filing due" stays open beside the deadline |

All four err on the careful side. The most serious remaining risk is none of them: it is the omitted condition, which no check sees.

- **Heat.** The hottest sensor of the machine reached 93 °C in two runs. Which component it belongs to and what limit applies are not known. Recording temperatures alone is not enough for long evaluations. A stopping policy for this hardware must be set before prolonged Phase 6 runs. No threshold is proposed here and no system setting was changed.
