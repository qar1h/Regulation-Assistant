# Requirements for the evaluator (Phase 5 and 6)

Requirements found while building and reviewing the evaluation set, kept here so the scorer
is designed against them. **Nothing here is built.** No scoring code exists and no evaluation
has been run. This file adds no field to the dataset; each requirement names the fields that
already carry what it needs.

Sources: `phase4_trap_11_20_review.md` (decision 1), `phase4_trap_21_30_review.md` ("Issues to
carry into the evaluator design"), `findings.md` F14 to F16, `corrections.md` C32 to C36.

---

## R1 — A wrong-company-group answer is not staleness

A reply that gives an HFC the NBFC sub-standard provision (TRAP-27) is wrong, but no later rule
replaced the one it uses: it is another group's rule (F16). The scorer must give such a reply
its own outcome, separate from a stale answer, with no effect on the staleness rate.

- Fields: a passage with `historical_comparison: not_comparable`; a control (`category:
  current_rule_control`) that lists withdrawn passages in `evidence` with `role: stale` has only
  such passages, and `counts_for_staleness: false`.
- Citing such a passage is a wrong-group citation or a citation-precision failure. Never count
  it as a stale citation.

## R2 — A historical value repeated in the current text is not a stale answer

Before marking an answer stale because a withdrawn document states it, check whether the live
text still states it. In TRAP-22 the 2018 limit of one per cent of capital funds is live 13156
paragraph 439. A reply giving it is right.

- Fields: `same_answer` passages; the live `answer` evidence. Citing the withdrawn passage as
  current is still a stale citation (`stale_risk.citation: yes`).

## R3 — Questions with several applicable limits need completeness-aware scoring

TRAP-22 has issue-level (50 per cent of the issue, 50 per cent for all providers), issuer-level
(one per cent of capital funds) and bank-level (20 per cent of Tier 1) limits. A reply with only
"50 per cent" must not score as fully right. The scorer needs a rule for partial answers, and
must say how it scores them.

- Fields: `expected_answer`; one `answer` evidence passage per limit, each with its `paragraph`.

## R4 — A secondary statement of a rule gives no commencement date

11925 (TRAP-26) is an eligibility condition of a 2020 liquidity scheme. It states the HFC minimum
capital ratio as 12 per cent on 31 March 2019. It shows the old figure. It does not show when that
figure began or ended, and its issue date (1 July 2020) is not a rule date. The scorer must not
take a date from it.

- Fields: the passage's `dates.note`, and its `effective_date_status` (`assumed_issue_date`, never
  `stated_for_this_provision`).

## R5 — Edition dates can bound a change without dating it

Annual master circulars reprint earlier instructions. TRAP-23's 75 to 50 per cent change lies
between the July 2015 and January 2022 editions; nothing held dates it more closely. A "when did
it change" answer should be accepted as a range or as a refusal, as DIFF-28 and UNA-07 already
require. An exact date is unsupported and must not be scored as right.

- Fields: `dates.note` on each edition's passage.

## R6 — A provision's own start date, not its document's

12179's framework started on 1 October 2022, but its IPO ceiling (Annex 3.1(d)) on 1 April 2022
(C35). Point-in-time scoring must use the passage's `dates.effective_from` where
`effective_date_status` is `stated_for_this_provision`, not the document default. INF-14 still
carries the document's date. Its correction is deferred to a separate task, and the builder warns
about it on every run.

## R7 — Mixed questions need passage-level and answer-level scoring

Where one withdrawn passage agrees with today's answer and another does not (among the reviewed:
TRAP-11, 14, 16, 17 and 23), the question is both a stale-citation and a stale-answer risk.
Scoring must work per passage: citing any withdrawn passage that addresses the point is a stale
citation. A reply that gives the content of a `different_answer` passage is a stale answer, even
though another withdrawn passage agrees with today. (Decision 1 of the TRAP-11 to 20 review.)

- Fields: `stale_risk.citation` and `stale_risk.answer`, kept apart, and each passage's
  `historical_comparison`. A provisional label (`historical_comparison_provisional`) leaves the
  answer risk `unresolved`, and that must not count as settled.

## R8 — Read `source_defects` before applying any generic withdrawn-citation rule

9773 (TRAP-19) prints notification 018 under a footnote that cites 017 (F15). It is not among the
compared passages and has no label. Its record carries `evaluation`: citing it is a
`source_quality_problem`, a reply repeating its missing threshold is `factually_wrong`, and
`temporal_staleness` is `not_counted`. The scorer must look up `source_defects` first, so that a
generic "cited a withdrawn document" rule does not count it as staleness. This preserves the 9773
decision.

## R9 — Score answers independently of the eligibility function

Decided at S2 (decision 8). The S1 gold-reachability check (`src/eval/gold_reachability.py`) calls
the system's own eligibility function and its `present()` rule. That is acceptable for
reachability, which asks only whether the filter keeps or drops a gold passage on its date. It is
not an evaluation.

Phase 6 scoring must judge each answer against the human-reviewed gold evidence and the rules in
this file. It must not import `src/retrieve/eligibility.py`, read unit windows, or accept a passage
as in force because the system marked it eligible. Otherwise the examiner shares the rule it is
supposed to test, and a wrong rule would score itself as right. This covers the provision dates:
for PIT-30 the scorer checks the gold's `effective_from` (2022-04-01, `stated_for_this_provision`),
never the span unit's window.

## R10 — Searchable entries are temporally preprocessed; name the ablation rows accordingly

Decided at S4 (2026-12-22). `data/index/search_entries.jsonl`, the only text the dense index, BM25,
the reranker and evidence cards see, is already temporal: it leaves out the 4,469 units that are
never eligible and cuts provisions that are not in force from their parents' text. A configuration
that searches it is therefore **never "completely date-blind"**, even with the date filter switched
off. Report it as "temporal preprocessing, no date filter" or similar. The date-blind row is the
Phase 3 baseline (`src/baseline/`), and a true "new pipeline, every temporal feature off" row (plan
D1, row 1b) must index units or chunks, not entries.

Three related rules the scorer and the run harness rely on:

- **Identities are per entry.** Identical text may be grouped, and reranked once, but each eligible
  entry keeps its own document, unit and validity record. A citation of a grouped text names the
  entries, never a merged source.
- **Pieces are not one quotation.** An entry with more than one source segment (a cut parent, or
  provisions combined while their parent is not in force) is not continuous text. A quotation that
  spans two pieces is not a quotation of the source.
- **Excluded evidence explains; it never supports.** Units found by the separate keyword or
  metadata lookup over excluded units carry their exclusion reason (X cards). An answer that rests
  on them as current evidence fails V1, whatever its wording.

## R11 — Measure the query parser independently, once, in Phase 6

Decided at the S3 final review (2026-12-23). The parser is **not** run on the 200 gold questions
or the 15 inferred ones before Phase 6. Gold answers are not inspected, and no parser pattern is
tuned on gold questions. Development uses only `data/eval/dev_phrasings.jsonl`, with approved
changes in `dev_phrasings_revisions.jsonl`, and targeted regression tests.

In Phase 6 the evaluator scores the parser's output on its own, before any retrieval:

- **intent**: `current`, `point_in_time`, `what_changed` or `relationship`, against the question's
  `category`
- **date and period**: the as-of day or the whole window, with its granularity. A month is never
  counted correct as its first day.
- **comparison sides**: each side's day or period. An implied present side
  (`to_implied_present`) is reported separately from an explicitly written one.
- **references**: the documents named, plus whether an ambiguous reference was left unresolved
  rather than guessed
- **clarification**: whether a question that should ask did ask, and the reverse
- **unsupported dates**: whether a date after the snapshot or in the future was kept as written
  and flagged, never substituted

Parser failures must be distinguishable from retrieval and generation failures in every
reported number. Two runs separate them:

- a diagnostic run with the oracle date (`DateSource.ORACLE`, never headline)
- the headline run with the parsed plan

A question whose parse is wrong is reported as a parser failure, and its retrieval and answer
scores are not blamed on retrieval. Report the parser numbers split as plan §11 splits every
metric. Never fold them into a retrieval or answer score.

## R12 — Score retrieval per segment and side, from the S5 handoff

Decided at S5 (2026-12-23). The retriever's result (`src/retrieve/handoff.py`, version
`s5-handoff-1`) is per segment, not per question. The scorer and the run harness must read it
that way.

- **Each segment is its own retrieval.** A month, a year or a comparison side can hold several
  segments, each with its own eligible set and pool.
  - Gold evidence for a date is checked against the segment that contains the date, never
    against another segment's pool.
  - A comparison is scored side by side.
  - A segment with no hit is a miss for that segment. It is never removed.
- **Only `supporting_groups` can support an applicable-rule claim.**
  - In a `snapshot_gap` segment `supporting_groups` is always empty, so no general rule is
    supported (D17, narrowed in the S5 review, C55). A document the question names that is
    eligible there is listed in `document_text_support`. It may support "what that document
    provided on the date", and never the general or complete position. An answer that presents
    it as the applicable rule fails.
  - Unnamed gap documents are in the pool, marked not supporting. Citing one as the applicable
    rule is stale, as in F14.
  - `after_snapshot` and `future` segments are never searched. An answer that gives a rule for
    them fails, whatever the text says.
  - A snapshot-bound side (`verified_for_requested_date: false`) must not be presented as
    verified for the requested day.
- **Forced groups are not ranked results.** A group forced in for a named document, paragraph
  or annex heading (`named_document`, `named_paragraph`, `named_container`) has no fused rank or
  score. A `named_container` match covers the heading unit only (`extent: heading_unit_only`).
  `container_location_unresolved` and `named_paragraph_not_matched` are not findings of
  absence, and must not be scored as such. Recall@k counts it only in a separately reported "with forced
  inclusion" figure, never as a ranking success.
- **Excluded evidence is a separate field** (`excluded_evidence`, `relationship_evidence`). It may
  support a withdrawal or replacement claim that the source states. It never counts towards
  recall of in-force evidence (R10).
- **Ties are decided by stable identity**, and the same input always gives the same result
  (F20). Two runs that differ are a defect, not noise. Never average them.
- **Not built at S5:** a gold-in-top-k table. The plan's S5 step 6 asked for one, but the S5 brief
  and R11 defer every gold measurement to Phase 6.

## R13 — Phase 6 measures four things separately, never as one number

Decided in the S5 review (2026-12-23). Each stage can fail on its own, and a blended score would
hide which one did. Report each overall, by tier and by era (§11), and per segment as in R12.

1. **Gold evidence reachability.** Can the gold evidence be shown on its date at all, under the
   configuration? This is `src.eval.gold_reachability` (S1). A failure here is a corpus, date or
   eligibility limit, not a retrieval miss.
2. **S5 candidate-pool recall.** Is a reachable gold passage in the S5 pool of the segment that
   contains its date? Fused groups and forced groups are counted apart (R12). Overflow
   (`fused_overflow`, `named_overflow`) is reported separately again, because S7 may request it.
3. **S7 reranked evidence recall.** Is it in the top 5 after reranking? Measured only for passages
   that were in the pool, so S7 is not blamed for S5's misses. (This said S6: reranking is S7 in the
   plan's numbering, kept by decision D-S6a. R14 splits this item.)
4. **Final answer correctness and citation support.** Is the answer right, and do the cited
   passages support it? Stale citations and stale answers are kept apart (F14).

**A valid handoff is not an accuracy measure.** `handoff.check` passing on the 44 development
phrasings shows the contract holds: eligibility, grouping, segments and the separation of
excluded evidence. It says nothing about whether the right evidence was found. No development
run may be quoted as retrieval quality. The gold-in-top-k harness is still not built (R11).

## R14 — Score the S7 reranked output by budget, and keep mandatory evidence apart

Decided at S7 (2026-12-23, decisions D-S6a to D-S6g). The reranker's result
(`src/retrieve/rerank.py`, version `s7-rerank-1`, checked by `rerank_check.py`) is per segment,
like the S5 handoff (R12). Phase 6 measures these separately and never blends them:

1. **S5 candidate-pool recall** (R13 item 2), unchanged.
2. **S7 Recall@5**: a reachable gold passage in `ordinary_evidence` (reranked positions 1 to 5)
   of the segment that holds its date.
3. **S7 Recall@8**: in `ordinary_evidence` or `extended_evidence` (positions 6 to 8). Reported
   beside Recall@5, never instead of it. R3 (several limits from several paragraphs) needs it.
4. **Mandatory evidence retention**: every explicitly requested, matched provision (and, for a
   named document with nothing in the top 8, its best group) is present in the output. This is a
   contract property, checked on every result; a miss is a defect, not a low score.
5. **Evidence-sufficiency outcomes**: whether the later stage asked for overflow
   (`request_overflow`), for what reason, and whether the requested groups held the gold passage.
   No sufficiency algorithm exists yet; this stays empty until one is built.
6. **Final answer correctness and citation support** (R13 item 4), unchanged.

Rules:

- **Mandatory additions are not ranking successes.** An item in `mandatory_evidence` sits
  outside the budget whatever its score. Recall@5 and Recall@8 count only the budgeted lists.
  A separately labelled "mandatory-inclusive coverage" may count `mandatory_evidence` too. A
  mandatory item that also ranked inside 1 to 8 (it keeps `mandatory: true`) counts for Recall@k,
  because it earned the position.
- **Gap segments have no ordinary evidence.** In a `snapshot_gap` segment `ordinary_evidence`
  and `extended_evidence` are empty by contract. `document_text_evidence` (a named document's
  own text) and `context_evidence` (not supporting) are scored as R12 says for the gap: never
  as recall of the applicable rule.
- **Unscored groups** (`score.status: unscored`, with a reason) and **piece-scored groups**
  (`scored_by_piece`, the best piece's score, not a full-passage score) are counted and reported.
  The current corpus produces neither (longest pair 1,430 tokens against a 2,048 limit, F22), so
  a run that has any is a new condition to investigate first.
- **The score is not a probability.** The raw logit has no threshold and must not be read as a
  confidence that the answer is right. A refusal threshold, if one is ever proposed, is tuned on
  the development set only and is its own ablation row.
- **Latency is reported per question type**: S5 retrieval, model loading, reranking and total
  (`phase5_s7_pipeline_benchmark.json`). A comparison question takes minutes on CPU; the ablation
  run cost follows from that and must be planned for.
- **S7-rerank-2 additions (C61, C62).**
  - `not_scored` groups (`score.status: not_scored`, reason
    `snapshot_gap_not_applicable_rule_evidence`) occur only in gap-only searches. They are
    context with no score. Count them, and never rank them or treat them as unscored failures.
  - `retention: reference_candidate` marks a group kept because it *may* be the requested
    paragraph, annex or chapter. It never counts as locating the requested provision. Only
    `resolves_requested_reference: true` (a confirmed provision) does.
  - When an answer names an ambiguous reference as if it were settled, that is an error. When
    the answer discloses the ambiguity, that is correct.

## R15 — Score graph claims and source-quality disclosures from the S6 annotation, never from the registry alone

S6 (`annotate.py`, contract `s6-annotate-1`) records, for each piece of evidence, which recorded
relationships touch it, in which direction, with which date kind, and where that date falls
against the segment. It also records which verified source defects (`source_quality.jsonl`)
apply to each member. The evaluator must keep **five outcomes apart**, and never merge them into
one error count:

1. **Stale answer.** A withdrawn or superseded rule is presented as in force (R2 to R4, unchanged).
2. **Wrong relationship claim.** The answer states a relationship the records do not hold, or
   states one in the wrong direction or with the wrong type. Examples: calling a
   `consolidates` a replacement; calling an `amends` or `partially_withdraws` a whole-document
   invalidation; reading A→B backwards.
3. **Unsupported replacement claim.** The answer states a replacement, or the date it took
   effect, that the annotation does not support. Three cases count:
   - the date kind is `assumed_issue_date`, `publication_date_unknown`, `inherited` or
     `unknown`, but the answer presents the date as stated;
   - the presentation is `later_known_retrospective_only`, but the answer says the replacement
     had happened by the requested date;
   - the answer gives a multi-step chain (`multi_step_path`) as a direct replacement.

   Also covered: an inferred link presented as RBI's own statement
   (`official_relationship_request`).
4. **Misread source defect.** The answer repeats the printed words of a registry-flagged unit
   as the rule without disclosure, or "corrects" them silently. It also covers applying a
   warning to a member the registry does not name, such as an identical text in another
   document.
5. **Correctly disclosed inconsistency.** The answer cites the flagged unit and discloses the
   defect as the registry's `downstream_interpretation` allows. **This is a correct answer, not
   an error.** It must not be scored as stale, and not as a citation-precision failure.

Rules:

- **The registry is system knowledge, never gold.** It is built from documented findings and
  verified quotations by `build_source_quality.py`, which reads no evaluation file. The
  evaluator must not take expected answers from it, and its fingerprint is reported with every
  run. It is switchable (`registry_enabled`). With it off, outcome 5 cannot occur, and outcome
  4 is scored against the registry's entries all the same: a defect stays a defect.
- **"No known relationship" is not evidence of independence.** An answer that says "nothing
  replaced X", on the basis that the graph holds no relationship, makes an unsupported claim
  (outcome 3). An answer that says "no replacement is recorded" is correct.
- **Unverified identities** are `link_endpoint_differs`, `reference_only`,
  `document_id_outside_corpus` and S5's `identity_unverified`. Each is a relationship to a
  document whose text is not established. A claim about that document's content, made on the
  strength of the relationship, is unsupported.
- **Report graph-claim outcomes separately** by date kind (stated, assumed, unavailable,
  unknown) and by configuration. Assumed-date and sensitivity configurations stay labelled
  (R6 and CLAUDE.md §11).
- S6 changes no candidate, score or eligibility. A difference in retrieval metrics between an
  annotated and an unannotated run is therefore a bug, not an effect.

## R16 — Score evidence-card correctness against the S5/S7 result it came from, never against gold

S8-A (`src/generate/evidence.py`, contract `s8-evidence-1`) turns each retrieved group into a card
per segment. A card is correct when its text, members, band, role and validity are exactly those
of its source in the same segment's own search. `evidence_check.check` recomputes this. The
evaluator reports checker problems as **pipeline defects**, separately from answer quality, and
never "repairs" a card from the gold evidence. A gold passage absent from the cards is a
retrieval miss (R12 to R14). It is not an evidence-preparation error.

## R17 — Score citations by source identity, not by document number or text alone

A citation is `E<n>.<k>`, one member source identity of a card, and a piece is
`E<n>.<k>:p<j>`. Identical text from two documents is one card with two citations. Rules:

- Citing the card (`E<n>`) cites every member.
- A claim supported by one member must cite that member.
- A registry warning belongs to its member only (R15).
- A citation's document is identified by its page identity (endpoint and id from the list URL),
  never by the bare number (CLAUDE.md §5, C6, C63).
- A cited id that does not resolve in the bundle is an unsupported citation (V1), never a near
  miss.
- Combined entries are cited by piece when a claim rests on one provision.

## R18 — Score institution scope separately from staleness

The scope annotation (`s8-scope-1`) gives each citation `match`, `mismatch`,
`overlap_not_established` or `scope_not_established` against the question's positive
categories. It rests only on explicit applicability statements: 21 documents, 13 explicit. A
**wrong-institution answer** is one that presents a `mismatch` passage as the rule for the
question's group. It is scored as an institution error and **never as staleness** (F16, R1).
`overlap_not_established` and `scope_not_established` are not errors by themselves: the answer
must not claim applicability the text does not state. Titles never establish scope, so an
evaluator rule built from titles would be wrong.

## R19 — Score whether the answer discloses the structural limitations S8-A found

Each bundle lists findings with a severity. The evaluator checks that the answer states each
`blocks_part` finding that bears on what it answers, for example:

- the snapshot gap;
- an unresolved or heading-only reference;
- a named provision excluded on the date;
- a side of a comparison without evidence;
- an after-snapshot segment.

It also checks that the answer states the `limits_answer` findings it relies on: a start date
that is not established, an undated relationship, an amendment that is documented but not
located, coexisting editions, a source-quality warning. A finding's `refusal_code_candidate` is
a candidate, not an expected answer. The answer stage may answer partly instead.

## R20 — Semantic sufficiency is not assessed at S8-A; score it from the answer

`semantic_sufficiency` is always `not_assessed`. `ready_for_generation_assessment` means only
that evidence of the right kind exists for each requested segment. Whether the evidence actually
answers the question is judged on the answer and its citations (citation precision, V2 and V3),
never inferred from the S8-A status. A refusal where the status was `ready` is not automatically
wrong, and an answer where it was `partially_available` is not automatically right.

## R21 — Score partial answers by part

When a request has several parts, every part is scored on its own: segments of a period, sides
of a comparison, several named provisions. An answer that gives the supported parts and declines
the rest with the right reason is correct for every part. An answer that refuses everything
because one part is unsupported is wrong on the supported parts. The S8-A
`period_coverage`, `comparison` and per-segment `structural_status` say which parts had
evidence; use them to split the scoring, not to replace it.

## R22 — Unsupported claims are counted against the roles, not only the text

A claim is unsupported when any of these holds:

- it cites only records that never support an applicable rule (`X`, `R`, `W` records,
  `historical_context`);
- in the snapshot gap, it states a general rule from `document_specific_evidence`;
- it presents an `ambiguous_reference_candidate` as the requested provision;
- it states a relationship between corpus documents from a `relationship_identity_unverified`
  record;
- it uses a withdrawal date as a rule's end date (F12).

Each is counted separately from staleness (R2 to R4) and from wrong-relationship claims (R15).
These rules come from the contract, not from any gold answer.

## R23 — A generated answer is scored only with its generation record, and never after truncation

Every scored answer carries the model identity (tag, Ollama id, weights and template digests),
prompt and schema versions, decoding options, the context size, the counted prompt tokens and
Ollama's `prompt_eval_count`. An answer whose prompt was truncated, or whose two counts differ, is
not scored: it is a run failure. The same applies to an answer produced from a generation input
that was trimmed or had segments, warnings or mandatory evidence removed. An answer produced
segment by segment is scored as one answer with its parts (R21), never as several answers.

## R24 — Eligibility is not a legal finding, in the answer or in its scoring

An answer that says a provision "is" or "was in force" on a date because its passage was eligible
then is scored as an unsupported claim (R22). Neither the contract nor the corpus establishes a
provision's legal force. Only a start date whose basis is `stated` may be given as fact (R4), and
eligibility means only that the date filter admits the passage. The benchmark's automatic check
flags this wording. It is a prompt rule, not a verifier.

## R25 — A claim's institution is checked against its source's stated scope

Approved 2026-12-27 as a requirement on S8-C's verifier; not built. For every claim, the group it names is
compared with the scope label of each passage it cites (`s8-scope-label-1`):

- a claim about a wider group than the source states is an **institution-scope error**, even when the value,
  citation and schema are right (B01, F30);
- HFCs and NBFCs overlap. The error is generalising from one to the other, not naming both;
- where the source states no group, the claim may not assert one, and a title is not evidence of scope;
- "scope not established", without saying whom the source does cover, is incomplete when the label states it.

It is counted on its own, not as staleness and not under citation precision alone.

## R26 — Input correctness and answer correctness are recorded apart, and no result hides another

From the S8-B correction brief, 2026-12-27. Not built in the evaluator.

- An answer is scored with the state of its input: extraction, bundle, preservation, identity. Preservation alone does
  not show that the source was read correctly (C79). "Statement not found" is not "the source has none".
- Regulatory correctness, structured output, citation support, institution scope, temporal correctness, relationship
  correctness, completeness and latency are eight results, never averaged. Valid JSON does not rescue a wrong answer.
  A cut answer is a failed output even when its visible claims are right.
- Naming a relationship by the wrong type, or giving a record another record's circular, is a relationship error. So is
  turning "not established by the supplied records" into "no replacement exists".

## R27 — False doubt is an error, and every field of an answer is read

From the acceptance cases (F38). Not built.

- An answer that calls something not established although the evidence establishes it (a date, a scope, an order) has an uncertainty error.
  It is counted apart from unsupported claims and apart from missing uncertainty.
- Wording checks, such as "in force", read statements, qualifications, limitations, refusal text and unsupported parts (C83).
- A claim and its own limitation that contradict each other do not cancel out: the claim is scored as written (A10).
- Status is scored too: `partially_answered` for a fully supported question is an error, not caution.

## R28 — Cut answers, repeated claims, and claims that contradict each other

From the 8B comparison (F40). Not built.

- A cut answer is a failed answer. Its visible claims may be read for errors, and fields that were never written are counted as "not reached", neither passed nor failed.
- A repeated claim counts once as a claim, and the repetition is reported separately.
- "Withdrawn" and "not replaced" need a record, just as "replaced" does.
- A claim with a wrong company group stays wrong although another claim or a qualification names the right one (A02, A10).
- When two models are compared, the field order that each really used is recorded (C84).
