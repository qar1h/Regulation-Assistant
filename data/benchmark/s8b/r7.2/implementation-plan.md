# r7.2: root causes and plan, written before the code

28 December 2026. No conflict with the approved limits was found: no change to the request, the contract or the evidence.

| | Root cause | Where |
|---|---|---|
| C102 | The pattern for a bare year refuses any year with a comma after it. It was meant to refuse only a comma *inside* a figure. The year then counts as a plain figure and is compared with passages | `claim_check._DATES`, last pattern; read by `dates`, `numbers`, `_dates`, `quantities` |
| the claim behind it | A relationship whose circulars are not identified with certainty is only "unresolved", so the claim is shown as a sentence of fact with a condition beside it | `claim_check._relations` |
| C104 | An open part is dropped only if one shown claim contains all its words. Other words mean "open", even when the claim answers it. The same rule can also drop a real gap, because shared words are enough | `answer_build2._open_lines` |
| C105 | `start_dates_established` means "no unestablished source was found among the used ones". With no used source that is true | `answer_build3.build` |

## Changes

1. **Year.** A comma or full stop blocks a year only with a digit behind it. A year is also not read where the same four digits are an amount
   (currency before, unit after) or part of a circular reference or clause number, because the wider pattern would otherwise take those.
2. **Relationship not identified.** A claim that states such a relationship is withheld, unless the claim itself says that the
   link is uncertain. The program already tells the link as uncertain, from the record.
3. **Open parts.** Three results instead of two. The line is read for the *kind* of information it asks for (time limit, amount, basis of a
   calculation, channel, frequency, condition). `established` needs all of: an accepted claim without a condition for each asked period and group;
   that kind of information both in the claim and in its cited passage, about the same thing; and no exception or condition of the passage left out of the claims.
   `open` when no accepted claim gives that kind of information about that thing. Everything else is `not_determined`: told as uncertain, not as a gap.
4. **Date state.** `not_applicable`, `not_assessed`, `established`, `assumed`, `unresolved` or `mixed`. The old field is null when nothing was assessed.

## How

The frozen modules stay as they are. r7.2 uses second instances of them, with the few names above replaced, so r7.1 can be
reproduced in the same process. New files: `claim_check3.py`, `open_parts.py`, `answer_build4.py`, `benchmark_runner_r72.py`, `benchmark_pins_r72.py`, and tests, written first.
