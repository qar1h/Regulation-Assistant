# S8-B: three corrections before the next generation run (proposal only)

2026-12-27. Nothing here is built. It rests on one 4B answer (B09, F32) and on reading the inputs. B01 has not run.
Each correction has its own version, so its effect can be measured alone.

| | Correction | Would change | Needed for |
|---|---|---|---|
| 0 | find applicability statements under other headings (C78) | `s8-scope-2`, new inputs | B01, B07, B11 |
| A | name relationships by what they are | `s8-model-view-3` | B09 |
| B | shorter answers | `s8b-prompt-4` | every case |

## 0. Applicability statements that are missed

`read_statement` looks only at chunks headed "Applicability". Two changes:

- also accept a statement that follows an inline heading inside a chunk ("B. Applicability 3. These Directions shall
  be applicable to ..."), and "Extent of the Directions";
- keep the whole paragraph: the list of groups **and** the "not applicable for" list. 12957's quotation now stops after
  item (i).

A list stays `ambiguous_or_mixed`, as now, so it decides nothing by itself. The model would see the source's own words
instead of "not_stated". Read all 26 matches by hand first: 1289's sentence is about one provision, not the document.
This changes an approved S8-A component.

## A. Relationship semantics

**Problem.** Every relationship row says `superseding` and `superseded`, also for a consolidation. Beside
`verified_relationship_evidence` that reads as a verified replacement, and the 4B wrote exactly that. 511 of the 676
graph records are consolidations.

Now:

```
relationship R2 | role verified_relationship_evidence | pair_identity_verified true | superseding 5845 | superseded 1798 link_matches_document | both_resolved true | evidence_kind documents_consolidation | ...
```

Proposed:

```
relationship R2 | type consolidation | acting_document 5845 | affected_document 1798 | identity verified | states_direct_replacement no
relationship R1 | type consolidation | acting_document 5072 | affected_document 1798 | identity not_verified link_endpoint_differs | states_direct_replacement no
withdrawal W1 | document 1798 | withdrawn_on 2025-11-28 | names_replacement no
direct_replacement of 1798 | stated_by_supplied_records none | the record is incomplete
```

| Question | Field | Source |
|---|---|---|
| What kind of relationship? | `type` | `evidence_kind`, one to one |
| Are these the right two documents? | `identity` | the existing pair check |
| Does this record state a replacement? | `states_direct_replacement` | yes only for `states_replacement`; `extent_not_stated` and `quoted_from_an_earlier_text` for its two weaker kinds; no for the rest |
| Is a direct replacement established at all? | `direct_replacement` row | "yes, by R<n>" only for a stated replacement with verified identity; otherwise "none" |

"Verified" then describes only the identity of the documents. The last row speaks about the supplied records, never
about the world: the graph is incomplete. The graph, S6 and the evidence bundle do not change; only the view and its
checker do. One instruction would explain the two new fields.

**Risk.** The model could stop reporting real replacements. So test it on B09 and on a case with a stated replacement.

## B. Concise answers

**Measured on B09's cut answer** (982 tokens by our tokenizer):

- indentation and line breaks: 190 tokens, 19%;
- six claims without indentation: 728 tokens, 115 to 125 each, and five of them say the same thing;
- a hand-written correct answer with one consolidation claim, one withdrawal claim and the missing part: 280 tokens
  compact, 392 indented. It shows that 1,024 is enough. It is not a model result.

| Option | For | Against |
|---|---|---|
| **B1. concise instructions** (recommended first) | no schema or checker change; addresses the repetition | the model may not follow them |
| compact JSON, as one sentence in B1 | saves up to about a fifth | the output grammar appears to allow spaces, so it is a request, not a guarantee; to be checked |
| B2. revised output contract: a limit on claims, optional empty fields, statement before citations | can be enforced; Ollama writes the 4B's fields alphabetically, so citations now come before the statement | changes the schema, its checks and comparability with the 14B |

B1 in words: answer the question first; write one claim for each distinct fact the answer needs, not one for each
record; put citations together when they support the same claim; leave out records that do not bear on the question;
write the JSON on one line.

**Grouping rule.** One claim may cite R2 to R6 only when each named circular has its own record in the list and each
cited record is used. "Consolidated in five circulars" with one wrong record fails as a whole.
The unverified R1 may never join that group. A shorter answer must still say what is not established.

The output allowance stays at 1,024.

## Order

1. Correction 0, new inputs, then B01 once. Its label, not its wording, is what B01 tests.
2. On B09: A alone, then B1 alone, then both. Three runs, about 200 s each at the measured speed.
3. B2 only if B1 does not stop the repetition.

Each new input needs its own version, declaration and authorisation. Expected behaviour stays as declared.
