# How to write a case down

Formats `s8b-case-format-1` and `s8b-expectation-format-1`. Plain JSON, UTF-8.
**Every field must be there.** Where there is nothing, write `null` or `[]`. An unknown field is refused.

- `id` of a circular, passage or record: a small letter, then small letters, digits, `-` or `_`; at most 20 characters, and used once in the whole case.
- Days are `YYYY-MM-DD`, from 2030-01-01 to 2099-12-31, so that no date can be taken for a real one.
- The characters `<|` may not stand in any text.

## `N01.case.json`

```
{ "format": "s8b-case-format-1", "case_id": "N01", "question": {...}, "circulars": [...], "records": {...} }
```

### question

| Field | Content |
|---|---|
| `text` | the question, as a person would ask it |
| `type` | `rule_on_a_date`, `current_rule`, `comparison` or `relationship` |
| `date` | `{"first", "last"}` for the first two types (the same day twice for one day), else `null` |
| `first_period`, `second_period` | `{"first", "last"}` for a comparison, else `null`. The second starts after the first has ended |
| `groups` | each group that the question names: `{"group", "words", "use"}` |
| `names_circulars` | ids of circulars whose reference or title stands in the question |

- `group` is `bank`, `nbfc`, `hfc` or `cic`. `words` are the exact words of the question. `use` is `asked`, or `set_apart` for a group that the question excludes.
- Dates of a rule on a date and of a comparison must stand in the question. A `current_rule` question says "current", "now" or the like, and `date` holds the day that counts as today.
- A question with several parts takes the type of its main part.
- A `relationship` question names the circular it is about. It is answered from records, so its circulars have no passages.

### circulars

| Field | Content |
|---|---|
| `id` | your short name for it |
| `number` | a whole number from 900000 to 999999, different for each circular |
| `title`, `reference` | different for each circular; the reference must not look like one of RBI |
| `issued` | issue date |
| `applicability` | whom the circular covers, or `null` if it does not say |
| `passages` | `[]`, or the texts you supply |

Every circular needs a passage or a place in a record or in `names_circulars`.

**applicability.** `text` is the circular's own sentence or sentences. The other fields say what that text means:

| Field | Content |
|---|---|
| `covers`, `does_not_cover`, `covers_in_part` | lists of `{"group", "words", "condition"}` |
| `limited_to` | words that limit the whole statement to a subject, an activity or a time, or `null` |
| `unclear` | `true` if the sentence itself leaves open whom it covers |

- `words` and `condition` are exact words of `text`. `group` may also be `other`, for a group that is none of the four.
- Every group that the sentence names must be in one of the lists.
- Words that make a group smaller ("with assets of 40 crore or more", "accepting deposits") are its `condition`. Without one, write `null`.
- Words that only define or repeat the group ("registered with the Authority") are no condition. Leave them out of `words`.
- A group that is only mentioned in a rule or a title is not covered by the circular for that reason. Then `applicability` is `null`.

**passages.**

| Field | Content |
|---|---|
| `id`, `clause`, `text` | name, clause heading, and the text word for word. The text is never changed or shortened |
| `start` | `{"day", "known"}` |
| `end_of_use` | the first day on which this text is no longer used, or `null` |
| `use` | `[{"period", "role"}]`: for which period of the question it is supplied, and as what |
| `defect` | `null`, or a known defect in the printed text |

- `known` is `established` (the circular states the date), `assumed_from_issue_date` (then `day` is the issue date), `several_dates`, or `unknown` (then `day` is `null`).
- `period` is `asked_date`, `first_period` or `second_period`.
- `role` is `rule_text`; `named_circular_only` (a circular named in the question, shown for its own words alone); or `background` (not the rule of that period). Rule text must be in use during its period. `rule_text` and `named_circular_only` do not stand in one period.
- `defect` is `{"what_is_wrong", "disclose", "words": [{"circular", "kind", "quote"}]}`. `disclose` says what a reader must be told. `kind` is `printed_text` (words of this passage, at least one), `footnote`, `cited_instrument_text` or `text_printed_belongs_to`. A defect is never settled: do not say which reading is right.

### records

| List | Entry |
|---|---|
| `relationships` | `{"id", "type", "acting", "affected", "date": {"day", "known"}}` |
| `withdrawals` | `{"id", "circular", "day"}` |
| `texts_not_supplied` | `{"id", "circular", "period", "reason"}` |

- `type` is `replacement` (of the whole circular), `consolidation`, `amendment` or `partial_withdrawal`. `acting` is the newer circular.
- `affected` is `{"circular": "<id>"}`, or `{"reference_only": "<reference>"}` when it is not identified with certainty.
- `known` for a relationship is `established`, `assumed_from_issue_date` or `unknown`.
- `reason` is `ended_before_period`, `starts_after_period`, `start_unknown` or `text_of_that_time_not_held`.
- A withdrawal names no replacement. A text cannot be the rule of a day after its circular was replaced or withdrawn.

## `N01.expected.json`

| Field | Content |
|---|---|
| `format`, `case_id` | `s8b-expectation-format-1`, `N01` |
| `name`, `tests` | a short name; what the case tests |
| `accepted_status` | one or more of `answered`, `partly_answered`, `not_answered` |
| `must` | what a right answer has to say: `{"id", "kind", "text", "sources", "question_part"}` |
| `must_not` | conclusions that would make the answer wrong: `{"id", "text"}` |
| `primary` | the ids of `must` or `must_not` that decide the case: what it is really about |
| `source_ambiguity` | `[{"sources", "what"}]`: where the sources themselves leave something open |
| `why` | one sentence: why the evidence alone leads to this expectation |
| `author_notes` | anything for the assessor, or `null` |

- `kind` is `fact` (needs the ids of the passages or records that state it), `condition` (a limit that has to be told) or `gap`.
- **A part that cannot be answered** is a `gap`. `question_part` names that part of the question in your own words, and `text` says what is missing. For other kinds `question_part` is `null`. If the whole question cannot be answered, accept `not_answered`, and still name the gap.
- **Where the sources leave something open**, name them in `source_ambiguity`, say what is open, and add a `must` of kind `condition` for what the answer has to disclose. Do not choose a reading for the answer.
- Write a `must_not` as a statement ("The limit applies to banks as well"), so that an assessor can say whether the answer makes it.
