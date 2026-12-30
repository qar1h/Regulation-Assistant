# r7.3: root cause of C106 and plan, written before the code

28 December 2026.

**Root cause.** The reader knows only single number words. Its patterns may start at any word boundary, and a hyphen or a space is one. So they
match the last word of an expression ("twenty-*fifth*", "one hundred and *twenty* days"), or skip number words as if they were adjectives ("*two* hundred days").
No step asks whether the matched word is part of a longer number.

**The same defect in cardinals: yes.** Measured with r7.2:

| Text | Read as |
|---|---|
| twenty-fifth day / twenty fifth day | 5th / 5th and 20 days |
| twenty-five days / twenty five days | 5 / 5 and 20 |
| twenty-five per cent | 5 |
| two hundred days | 2 and 100 |
| one hundred and twenty days | 20 |
| two dozen days | 2 |
| one-fifth of loans | 5th |

**Correction.** Number words that belong together are taken as one expression first. Then:

1. A regular one (up to 999,999, cardinal or ordinal, with hyphens or spaces) is read as a whole.
2. An expression that is a compound but not regular ("one-fifth", "two dozen", "two and a half years", "twenty fifteenth", "one crore twenty-five lakh") gives **no** figure. No part of it is read.
   In a claim it leaves the claim unresolved, unless the cited text has the same whole expression. It never supports a figure of a claim.

**Where.** `claim_check._WORDS`, `_WNUM`, `numbers`; `claim_check2._SPREAD`, `_ORD`, `_ORDINAL`, `quantities`. Replaced in second instances, as in r7.2. `open_parts` asks
one more question: does the passage hold an expression that was not read and that the claims lack? Nothing else changes.

**Not in this correction.** A written number without a unit ("five members") is not compared at all, before and after. Decimals and fractions in digits are as before.

## Added while testing, the same day

The checks on real circulars and on new examples showed five more ways to take a smaller number out of a larger expression. Each got a failing test first:

- "eight hundred and ninety thousand" (the "and" before a thousand);
- a mixed number: "one and one fourth per cent", "two and a quarter per cent", "2 and a half years";
- "half a dozen";
- a fraction in digits: "2½ years", "1/2 per cent". **This replaces the last sentence above:** such an expression now gives no figure, and before it gave its first one;
- the reverse, a first draft of mine that lost the "one" of "one to three years", which r7.2 reads.
