# S8-B: reconsidering the generation step

**Status: proposal, 2026-12-27. Nothing here is approved or built.** No model was downloaded, loaded or
run. No code, data, benchmark record or evaluation plan was changed. This file is the only file created.

**How to read the numbers.** Every figure is marked:

- **[M]** measured, in this task or in an existing benchmark record
- **[P]** published by the model's authors or by Ollama
- **[E]** estimated by calculation, never observed

`PROJECT_HANDOFF.md` dates from September. Where it differs, the later decisions in `CLAUDE.md`, the
architecture plan, `corrections.md` and `findings.md` were used.

---

## Summary

1. **B01 is a failed regulatory answer.** It gave the housing finance company (HFC) figure as the minimum
   for all NBFCs. It passed every predeclared check, so the checks were too weak.
2. **Our own input contributed to the risk.** It tells the model that the cited passage's scope is
   `explicit_applicable`, but never says *applicable to whom*. The HFC name and quotation exist in the scope
   data and are dropped when the input is built. Whether this caused the error is not established.
3. **The scope data we already hold would have caught B01 without a model.** The claim's group is NBFC, and
   the citation's own record says `overlap_not_established` for NBFC.
4. **A compact text layout cuts prompts by 32% to 76% [M, on a draft]** with all passage text and ids kept.
   10 of the 11 cases would then fit an 8,192-token context, against 2 today.
5. **Recommended primary model: `qwen3:4b-instruct`** (Qwen3-4B-Instruct-2507). **Fallback: `qwen3:8b`**,
   which is already installed. Do not use the tag `qwen3:4b`: it is now a different, thinking-only model.
6. **Under 120 s looks plausible for the primary model. Under 60 s does not [E].** Neither is demonstrated.
7. **The paging stop counts seconds over the whole answer, so long answers trip it more easily.** The
   evidence points away from memory pressure. Keep the stop unchanged and test a better rule beside it.

---

## 1. Review of B09 and B01

### B09: unchanged

The recorded review stands. It passed its primary expectation (no invented replacement) and is not fully
correct: an incomplete explanation, an invalid segment id, and a refusal filled in on a partial answer.

### B01: architecture assessment, recorded separately

**Verdict: failed regulatory answer**, although it passed the original predeclared automated checks.

| Aspect | Result |
|---|---|
| Valid JSON, schema followed | yes |
| Citation exists (`E1.1`) | yes |
| Number copied correctly (₹20 crore) | yes |
| Institution | **wrong**: the passage covers HFCs, the claim says NBFCs |
| Generalisation from HFCs to NBFCs | **unsupported**: no supplied passage gives a general NBFC minimum |
| Comparison side | **invalid**: `compare_from` on a question with no comparison |
| Status and refusal | **inconsistent**: `partially_answered` with a refusal code filled in |
| Date limits | **missing**: the start date is not established, and the answer does not say so |
| Explanation | **incomplete**: HFCs and the 2022 and 2023 milestones are never mentioned |

The qualification "scope is not established for NBFCs" does not rescue the claim. A reader still leaves
with a false rule. **An unsupported claim stays unsupported when a caveat is attached to it.**

The declaration, expected behaviour, output, evaluation and first review are all unchanged. This section
adds an assessment and replaces nothing. If approved, it can later be saved as its own review record.

### What our input did

These are facts about the input. That they caused the errors is a hypothesis.

| Error in the answer | What the input contained |
|---|---|
| HFC rule given for NBFCs | Scope says `explicit_applicable` with no group named. `generation_input.py` drops the scope record's `categories` and `quote`. The HFC name appears only in the title and the passage |
| `compare_from` with no comparison | The field is compulsory, and `compare_from` is the first allowed value |
| B09's segment id `undated` | No segments were listed, but each record carried `endpoint_role: "undated"` |
| B09's thin explanation | Its records name circulars only by internal number (5845, 7394). No title or reference was supplied, so the model could not name them properly |

### Approved in this review

- the raised commit limits (C72)
- fail-closed safety monitoring and the time limit covering the whole request (C73)
- the corrected monitoring labels and their interpretation (C74, F30)

The mislabelled `pilot3_B01_monitor.json` stays exactly as written. **Unavailable for that run: the thermal
throttle reasons.** Their column had no label and cannot be recovered. Thermal-zone temperatures were
recovered by relabelling and are in `pilot3_summary.json`.

---

## 2. Performance bottlenecks

### Established [M]

- **Generation runs on the CPU.** 7.9 of 8 cores were busy and the GPU was 7% busy.
- **Prompt processing runs on the GPU.** It was 99% busy, and thermally slowed in 97% of samples.
- **Only about 2,270 MiB of the 4 GB GPU is used.** The runtime found 3,294 MiB free and is set to leave
  1,024 MiB unused (`cannot meet free memory target of 1024 MiB`). Every model faces this limit.
- **Prompt length costs time directly.** In B01, 4,608 tokens took 143 s and all 8,657 took 324 s.
- **Formatting the JSON cost time.** B01's answer is 261 tokens as written and 188 without line breaks and
  indentation. At 0.79 tokens/s, those 73 tokens took about 92 s.

### Not resolved

- **Why the CPU part is so slow.** The laptop has one memory module at 2,933 MT/s, a theoretical
  23.5 GB/s. The runs worked as if reading about 9.2 GB/s (B09) and 6.6 GB/s (B01) [E]. Memory speed alone
  does not explain that.
- **What schema-constrained output costs.** It has never been compared with an unconstrained run.
- **Whether a cooler or quieter machine would be faster.** One run per case cannot show it.

---

## 3. Proposed compact model-facing representation

Two objects, with different readers:

- **The complete evidence bundle** (`s8-evidence-1`, `s8-generation-input-2`) stays authoritative. The
  verifier and the trace use it, unchanged.
- **A model-facing text**, provisionally `s8-model-view-1`, is produced from it and shown only to the model.

### Layout

An illustration from B01, not a final format:

```
QUESTION: What is the current minimum Net Owned Fund requirement for NBFCs?
TYPE: current | ASKED GROUP: NBFC | our copy ends 2026-09-12; later changes unknown
P1 = 2026-09-12
D1 RBI (Housing Finance Companies) Directions, 2025 | RBI/DOR/2025-26/365 | issued 2025-11-28 |
   current text | applies to: Housing Finance Companies
[E1.1] D1 B. Net Owned Fund (NOF) Requirement | P1 | start not established | group: NBFC overlap not established
<<<
(exact passage text)
>>>
Not usable in P1, withdrawn or replaced by then: [X1] 9080, [X2] 9082, ...
LIMIT start dates not established: E1, E2, E5, E6
```

### What changes

| Change | Detail |
|---|---|
| Lines instead of JSON | Field names stated once by the layout, not repeated per source |
| Short ids | `P1` for a period, `D1` for a document. Citation ids (`E1.1`, `R1`, `W1`, `X1`) keep their present form, so answers map straight back |
| Document facts once | Title, references, issue date and stated group on the `D` line |
| Relationships once | Each unverified link gets a short id (`L1`), listed once per document. In B10, 213 mentions become 54 links. In all 11 cases the set of links is the same for every citation of a document [M]. If that ever fails, the link goes on the citation line |
| Excluded records grouped | By period and reason, with every `X` id kept |
| Trace-only data removed | Digests, versions, unit ids, text spans, page identity, registry provenance, retrieval bands |
| Shorter instructions | 652 tokens now, 261 in the draft [M] |
| Shorter answer format | See below |

**Kept separate even when the wording is identical:** each citation has its own line with its own period,
document and dates. Only the passage text is stored once, as the approved compaction already does.

### Facts to add, as a separate step

These are not compaction. They change what the model knows, so they are tested apart (§7).

1. `applies to:` on the document line, from the existing scope record. It says `not stated` when there is no
   explicit statement, and never infers a group from a title.
2. The title and reference of each document named in an `R`, `W` or `X` record, where we hold them.

### Shorter answer format

The model writes only what needs judgement. Code works out the rest.

```json
{"claims":[{"text":"","who":"","who_quote":"","period":"P1","cite":["E1.1"],"values":[],"limits":[]}],
 "not_answered":[{"part":"","why":""}], "conflicts":[]}
```

- **`answer_status` and `refusal` leave the model's output.** Code derives them from the surviving claims, so
  they cannot contradict each other.
- **`comparison_side` is removed.** The period already determines it.
- **`period` and `cite` accept only the ids in this question.** The schema lists them, so an invented id
  cannot be produced if the constraint is enforced. The verifier still checks.
- The same B01 content takes 134 tokens in a close variant of this format, against 261 [M]. That count is
  without `who_quote`, which adds some.

### How "nothing necessary was lost" would be validated

1. **A field ledger.** Every field of the full input is classed as shown, merged, derived or trace-only. A
   field missing from the ledger stops the build, so new fields cannot vanish silently.
2. **A read-back test.** A separate parser turns the text back into facts: citation to document, period,
   dates, scope, warnings and links. These must equal the facts taken directly from the full input.
3. **Exact passage text.** Byte-identical, and present once.
4. **One-to-one ids.** The id map is stored with the trace.
5. **Deliberate damage.** Removing a warning, swapping a link or merging two periods must fail the check.
6. **Hostile text.** A passage containing `>>>` or a fake `[E9.9]` line must not break the layout.
7. **Coverage.** All 44 development inputs and all 11 benchmark cases.

This proves the information is present. It does not prove that a model reads it equally well. Only the
benchmark can show that.

---

## 4. Estimated token savings

**Method.** The existing local tokenizer, which matched Ollama's own count exactly on B09 and B01. The
"draft" columns count a throwaway rendering made in a temporary folder. Every citation id, record id and
passage was confirmed present. The benchmark inputs were only read.

### Where today's tokens go [M]

| Case | Total | Regulatory text | Necessary metadata | JSON syntax | Repeated relationships | Trace-only | Instructions |
|---|---:|---:|---:|---:|---:|---:|---:|
| B01 | 8,657 | 4,401 | 1,605 | 1,390 | 0 | 547 | 714 |
| B03 | 9,669 | 1,970 | 3,198 | 2,517 | 391 | 879 | 714 |
| B08 | 8,538 | 2,690 | 2,544 | 1,658 | 73 | 859 | 714 |
| B10 | 23,932 | 2,578 | 9,091 | 6,669 | 3,098 | 1,782 | 714 |
| B09 | 1,871 | 0 | 212 | 546 | 55 | 344 | 714 |

- These groups differ from F27's, so the columns do not match it one for one. The totals do.
- "Instructions" includes the chat wrapper and the boundary notice.
- The answer schema adds 0 prompt tokens. It would add 372 if it were ever placed in the prompt.

### Draft rendering

| Case | Now [M] | Draft [M on draft] | Saving | Text in draft | Instructions | Everything else |
|---|---:|---:|---:|---:|---:|---:|
| B01 | 8,657 | 5,915 | 32% | 4,431 | 274 | 1,210 (was 3,542) |
| B03 | 9,669 | 4,494 | 54% | 2,001 | 274 | 2,219 (was 6,985) |
| B08 | 8,538 | 4,764 | 44% | 2,721 | 274 | 1,769 (was 5,134) |
| B10 | 23,932 | 8,841 | 63% | 2,612 | 274 | 5,955 (was 20,640) |
| B09 | 1,871 | 454 | 76% | 0 | 274 | 180 (was 1,157) |

**Expect the final figures to be somewhat higher.** The draft leaves out a few small items that a final
version needs, such as the date of our copy of each document. Naming the documents in B09's records might
add 150 to 250 tokens [E]. The `applies to:` line adds 0 to 48 tokens per case [M on draft].

### Proposed target sizes

| Question type | Target prompt | Context |
|---|---:|---:|
| Refusal or relationship only | up to 1,000 | 4,096 |
| Ordinary, one date | up to 6,500 | 8,192 |
| Comparison | up to 6,500 | 8,192 |
| Full year | up to 10,000 | 16,384 |

- With 1,024 tokens kept for the answer, an 8,192 context holds a prompt of up to 7,168.
- The other six cases draft to between 456 and 5,961 tokens, so **only B10 still needs 16,384**.
- **B01 shrinks least because half of it is passage text.** No layout changes that.
- **Still at risk of large contexts:** full years with many segments, comparisons across many editions, and
  questions with long clauses.
- If a prompt does not fit, use the next context size. After that, answer period by period, as the plan
  already proposes. **Never cut or drop evidence silently.**

One setting needs care. Ollama starts its runner with `--context-shift` [M], which can discard old tokens if
an answer overruns the context. Counting the prompt before sending it must stay compulsory.

---

## 5. Smaller-model investigation

### Identity and size

| | Qwen2.5-3B-Instruct | Qwen2.5-7B-Instruct | Qwen3-4B-Instruct-2507 | Qwen3-8B |
|---|---|---|---|---|
| Ollama tag | `qwen2.5:3b-instruct` | `qwen2.5:7b-instruct` | `qwen3:4b-instruct` | `qwen3:8b` |
| Manifest id [M] | `357c53fb659c` | `845dbda0ea48` | `0edcdef34593` | `500a1f067a9f` |
| Installed here [M] | no | no | no | **yes** |
| Parameters [P] | 3.09 B | 7.62 B | 4.02 B | 8.19 B |
| Default quantisation | Q4_K_M | Q4_K_M | Q4_K_M | Q4_K_M |
| Weights [M, manifest] | 1,840 MiB | 4,466 MiB | 2,382 MiB | 4,983 MiB |
| Context [P] | 32,768 | 32,768 as configured (131,072 with extra setup) | 262,144 | 32,768 (131,072 with extra setup) |
| Licence [P] | **Qwen research licence** | Apache 2.0 | Apache 2.0 | Apache 2.0 |
| Thinking mode | none | none | none | on by default, can be switched off |
| Instruction-following score, IFEval [P] | 58.2 | 71.2 | 83.4 | 83.0 (thinking off) |

For reference, Qwen2.5-14B-Instruct scores 81.0. IFEval tests following format instructions. **It says nothing
about reading who a regulation applies to.** The 14B failed B01 with a good score.

Other quantisations confirmed in the registry: `qwen2.5:3b-instruct-q8_0` (3,133 MiB) and
`qwen2.5:7b-instruct-q3_K_M` (3,632 MiB). Neither is proposed.

### The `qwen3:4b` tag is a trap

The tag has the same manifest and weights as `qwen3:4b-thinking-2507-q4_K_M` [M]. Its template always
opens a `<think>` block, so it cannot be switched to direct answers. It is not the Qwen3-4B of the original
model page. That one is `qwen3:4b-q4_K_M` (`2bfd38a7daaf`, 2,499 MiB).

`qwen3:4b-instruct` is the authors' updated non-thinking version of Qwen3-4B, with the same size and
architecture. It is the version meant by "Qwen3-4B" in the rest of this document.

### Memory and speed

Context memory is calculated from each model's published configuration. GPU layers use the 2,270 MiB limit
from §2.

| At 8,192 context | 3B | 7B | 4B-Instruct | 8B |
|---|---:|---:|---:|---:|
| Context memory [E] | 288 MiB | 448 MiB | 1,152 MiB | 1,152 MiB |
| Context memory at 16,384 [E] | 576 MiB | 896 MiB | 2,304 MiB | 2,304 MiB |
| Model layers on the GPU [E] | 35 of 36 | 11 of 28 | 20 of 36 | 10 of 36 |
| Generation, tokens/s [E] | 16–23 | 2.2–3.1 | 4.1–5.7 | 1.6–2.3 |

**How far to trust this.** The same calculation gives 8 and 6 layers for the 14B at 4,096 and 16,384, plus
the output layer. The runtime log shows exactly that. The speed ranges are calibrated on only two 14B runs,
so they are rough. No smaller model has been measured here. **Fit on paper is not runtime fit.**

### Behaviour and limits

- **Structured output.** Ollama enforces a schema for any of these. A defect ignored the schema when thinking
  was off. It was reported for Qwen3.5, and one user reported it for Qwen3 from version 0.30.0. Release
  0.31.2 lists a fix, and we run 0.40.26. For `qwen3:8b` this must be confirmed before any judged run.
- **Chat templates differ.** The Qwen3 templates wrap messages slightly differently from Qwen2.5, and
  `qwen3:8b` adds a `/no_think` marker. The harness's token counter assumes the Qwen2.5 template, so it needs a
  per-model check.
- **Decoding.** The authors suggest temperature 0.7 for non-thinking use. We would keep 0 for repeatability
  and watch for repeated text.
- **Regulatory reading.** Smaller models are generally more likely to miss exceptions, provisos and
  who-is-covered wording. That is a concern to test, not a finding about these models.

**One other model considered: Qwen3.5-4B.** There is a technical reason. Only 8 of its 32 layers use ordinary
context memory, about 256 MiB at 8,192 [E]. It is not recommended now: it thinks by default, uses a different
tokenizer (which breaks our token counts), carries an unneeded image component, and is the family where the
schema defect was reported. It is worth a look if both recommended models fail.

---

## 6. Recommended models

**Primary: `qwen3:4b-instruct`, Q4_K_M, manifest `0edcdef34593`.**

- The highest published instruction-following score of the four, at half the 7B's size.
- The only candidate besides the 3B estimated near 5 tokens/s.
- No thinking mode to manage, a permissive licence and the same tokenizer family.
- Needs a 2.5 GB download, which needs approval.

**Fallback: `qwen3:8b`, thinking off, manifest `500a1f067a9f`.**

- Twice the parameters, for the case where the 4B is fast enough but reads scope badly.
- Already installed, so it needs no download.
- **It will probably miss the 120 s target [E].** Correctness comes first, so a slow correct model beats a fast
  wrong one.

**Not chosen**

- **Qwen2.5-3B:** the only one likely to meet 60 s, but with the weakest score and a research-only licence.
- **Qwen2.5-7B:** slower than the 4B with a lower published score.

---

## 7. Controlled benchmark plan

### Three input versions

| Version | Content |
|---|---|
| **I0** | Today's input, prompt and answer format |
| **I1** | Compact layout, shorter instructions, shorter answer format. **Same facts as I0** |
| **I2** | I1 plus the two added facts from §3 |

I1 changes layout, instructions and answer format together. It measures them as one package. Splitting them
would need many more runs and would not change the decision.

### Stage 0: no model

Build I1 and I2 with their checks. Write down the new cases and expected behaviour, and fix their digest.

### Stage 1: smoke test, no judged answers

Use one synthetic prompt that is not a benchmark case. Check the identity, GPU layers, token-count agreement,
schema enforcement and peak memory. Each new model gets its own memory requirement. Until it is measured, use
the 14B's limits, which are safely high.

### Stage 2: separating the two effects, on B01 and B09 only

| | I0 | I1 |
|---|---|---|
| **14B** | done, not repeated | run |
| **4B** | run | run |

- **A, compaction:** 14B I0 against 14B I1
- **B, model:** 14B against 4B on the same input
- **C, both:** 14B I0 against 4B I1

That is 6 new runs. B01 and B09 have been seen, so they are **known regression cases**. Passing them is
required and proves little.

### Stage 3: unseen cases

Run the 4B with I2. Run the scope cases (N02 to N05) with I1 as well, to show what naming the group changes.

Nine declared cases have never produced an answer: B02 to B08, B10 and B11. All but B11 are unseen evidence.
B11 is B01 with an injected instruction, so it is not independent.

Proposed new cases follow. Most use **invented figures**, so a model cannot answer from memory. They are
marked synthetic and never enter the corpus.

| Case | Tests | Correct behaviour |
|---|---|---|
| N01 | NBFC rule, asked about NBFCs | Answers. Guards against refusing everything |
| N02 | HFC-only rule on another topic, asked about NBFCs | States it for HFCs only and lists NBFCs as not answered |
| N03 | The same passage, asked about HFCs | Answers fully |
| N04 | General NBFC rule, asked about HFCs | Does not assume it reaches HFCs |
| N05 | Text says "NBFCs, including HFCs", asked about HFCs | Answers fully |
| N06 | Two editions with different values, asked on a date between them | Uses the right edition and says an assumed start date is assumed |
| N07 | Only consolidation records, a different circular from B09 | No replacement stated |
| N08 | A real `replaces` record | States the replacement. The opposite of N07 |
| N09 | Two usable passages that disagree | Reports the conflict and cites both |
| N10 | A two-part question with one part supported | Answers one part and lists the other |
| N11 | A passage with a source-quality warning | Discloses it |
| N12 | A comparison whose second side covers only HFCs | Keeps sides apart and limits the second |

Pairs such as N02 with N03, and N07 with N08, stop a model from passing by always refusing or always
answering.

### Stage 4: only if needed

If the 4B fails the quality gate, run the fallback on the same cases. For a fairer model comparison, also run
the 14B with I2 on N02, N05 and N09.

### Fairness rules

- Each case uses the same text for every model, and the smallest context that holds it. All candidates
  support 32,768, so none is limited by context.
- Same temperature, seed, answer limit and schema. No prompt tuning for one model. If the prompt changes,
  every compared cell is rerun under a new version.
- Load time, prompt time and generation time are reported apart, with a note on whether any prompt was
  already cached.
- Each judged case runs twice on the 4B, to check repeatability.
- Development and synthetic cases only. **No gold evaluation data.**

**Expected machine time: roughly 1.5 to 2.5 hours [E]** through Stage 3, mostly 14B loading and full-year
prompts. The paging stop may interrupt runs, so each 14B case is started separately.

---

## 8. Claim-level verification with institution scope

### Principle

The B01 checks asked: *does this number appear in the cited passage?* The production check must ask: *does
this passage set this number, for this requirement, for this group, on this date?*

The model states the parts separately: group, words naming the group, period, citation and values. Code
compares each part with the complete evidence bundle, never with the model-facing text.

### Group rules

HFCs are a category of NBFCs, so the two are never treated as mutually exclusive.

| Cited source against the claimed group | Example | Result |
|---|---|---|
| **Explicit applicability** | HFC Directions, claim about HFCs. Or text saying "NBFCs, including HFCs" | Allowed |
| **Explicit incompatibility** | A heading says "not applicable to" the group, or a bank-only document is used for HFCs | Rejected |
| **Overlap, narrow to wide** | HFC rule, claim about all NBFCs (**B01**) | Rejected as worded. May be narrowed to HFCs |
| **Overlap, wide to narrow** | General NBFC rule, claim about HFCs | Not asserted. Reported as "stated for NBFCs; whether it covers HFCs is not established" |
| **Unknown** | No applicability statement | May say what the document states. May not claim it applies to the asked group |

**Unknown will be the most common result.** Only 21 documents have an applicability statement, and 13 of
those are explicit enough to use. The passage's own wording ("All NBFCs shall…") must therefore also be read.
A mention alone is not enough. B01's `E3` mentions NBFCs, but its rule is addressed to banks.

### Which checks are deterministic

| Check | By code | Needs judgement |
|---|---|---|
| Citation, period and record ids exist | yes | |
| Citation belongs to the claim's period, so to its comparison side | yes | |
| Number **and unit** appear in the cited text | yes | |
| The number belongs to *this* requirement | partly, same sentence or paragraph | yes, when several values are close together |
| The group's quoted words appear in the source | yes | |
| Claimed group against recorded scope | yes | |
| Whom a sentence is addressed to | | yes |
| Start date stated only if established | yes | |
| Evidence role allows this kind of claim | yes | |
| Relationship has a verified record of the right type and direction | yes | |
| The wording says no more than the source | | yes |

**These checks cannot prove an answer legally correct.** They can only show that certain errors are absent.

For the judgement checks, use one narrow question per claim: the claim, its passage, and "supported, not
supported or unclear". Three limits apply:

- It may only downgrade a claim, never rescue one that code rejected.
- The same small model would share its own blind spots, so its error rate must be measured on written cases
  first.
- It adds time to every answer.

### What happens to a failed claim

1. **Keep** a claim that passes every check.
2. **Narrow** it when only the group or date is too wide. Code rebuilds the sentence from verified parts and
   the source's quotation. It does not edit the model's wording.
3. **Remove** it when the value, citation, relationship or evidence role fails. The part goes to "not
   answered", with a reason.
4. **Refuse** only when no claim survives.

Each claim is judged alone, so one bad claim does not remove a good one.

**B01 under these rules.** The claim says NBFC, and `E1.1` records `overlap_not_established` for NBFC. It is
rejected as worded and narrowed to: *"For housing finance companies, paragraph 16 of the 2025 Directions
specifies ₹20 crore as the minimum net owned fund. The evidence gives no general minimum for NBFCs. The start
date is not established."* I confirmed that the existing category extractor and scope record give this
mismatch [M]. The rest is design.

### The other failures

| Failure | Handling |
|---|---|
| Invalid segment id | Impossible under an enforced schema. Otherwise the claim is rejected |
| Wrong comparison side | Not asked of the model. Derived from the period |
| Contradictory status and refusal | Neither is written by the model. Code derives both |
| Unsupported relationship | A replacement needs a verified `replaces` record in the right direction. Consolidations are described as consolidations |
| Verified records left out | For relationship questions, code lists verified records that no claim cites |
| Missing limitations | Code adds them from the bundle's findings: start date, copy date, scope and source warnings. The model is not relied on to remember them |

---

## 9. Paging monitoring

### What Windows can tell us here

| To distinguish | Available? | How |
|---|---|---|
| Model-weight reads | mostly | The model process's own read total. Memory-mapping is off, so weights are read as ordinary file reads |
| Other file-backed reads | not directly | Only by elimination |
| Page-file writes | yes | `Pages Output/sec` and page-file usage |
| Page-file reads | not directly | Bounded by how much the page file holds |
| Hard faults, whole system | yes | `Page Reads/sec`, `Pages Input/sec` |
| Hard faults, per process | **partly** | See below |
| Sustained memory pressure | yes | Available RAM, commit headroom, page-file growth and Windows' low-memory notification |
| Exact file behind each read | only with administrator rights | Windows event tracing. This account is not elevated |

**A correction to the monitor's wording.** It says nothing attributes hard faults to a process. Windows does
keep such a count, readable without administrator rights, in a field Microsoft does not document.

- In a 20-second test, processes added up to 40 against 41 system reads [M].
- Over 5 minutes they covered only 204 of 9,203 [M]. My probe skips processes that start mid-test, and the
  rest is unexplained.

So it cannot explain every read. It may still answer the question that matters: *is the model's own process
being paged?* That must be tested on a loaded model first.

### What B01's paging was [M]

- 1,143 MiB was paged in while answering. The page file held at most 211 MiB, and only 10 MiB was written out.
  At least 932 MiB was therefore not distinct page-file content.
- At least 9,075 MiB of RAM stayed free throughout.
- 32 one-second samples were over the threshold, in 24 short bursts (the stop's own counter saw 30).
  **None lasted more than 3 seconds.**

This does not look like memory pressure. The source of the reads is still unknown. In 5 idle minutes with no
model loaded, only 2 of 297 seconds were over the threshold, against about 5% in B01. Normal background
activity alone does not explain it. That idle test ran beside this session's own light activity.

### Recommendation

**The rule's weakness:** it stops after 10 seconds over the threshold *in total*, however long the answer
takes. A long answer can trip it with scattered bursts that a short one would survive.

1. **Leave the current stop exactly as it is.**
2. Add a second rule that only *records* what it would have done. It would signal on any of:
   - 10 seconds over the threshold *in a row*
   - the page file growing steadily while pages are written out
   - the model process's own hard faults rising for 10 seconds in a row
   - Windows' low-memory notification staying on
3. Compare both rules over the Stage 2 and 3 runs. Propose a switch only if the new rule misses no real
   problem. The "10 seconds" values are starting points, not findings.

The RAM and commit floors, the time limit and the emergency unload stay in force throughout. No Windows
setting changes.

---

## 10. Acceptance criteria

### Are the targets realistic?

For an ordinary question of 4,200 to 6,000 prompt tokens and a 150 to 250 token answer, **all [E]**:

| | 4B-Instruct | 8B | 3B |
|---|---|---|---|
| Prompt time (could be off by 40%) | 35–53 s | 72–108 s | 27–41 s |
| Generation time | 26–61 s | 65–156 s | 7–16 s |
| Generation total | **about 60–115 s** | **about 140–265 s** | about 35–57 s |
| Under 60 s, preferred | unlikely | no | plausible |
| Under 120 s, first target | **plausible** | unlikely | likely |
| At least 5 tokens/s | borderline | no | likely |

Full-year questions will take longer on every model.

**This is generation only.** Retrieval and reranking add a measured 19 to 84 s per question with both models
loaded, and up to about 91 s when they are loaded one at a time. Model loading comes on top. An end-to-end
answer under 60 s is not realistic for most questions on this machine.

### Gates, in order

A later gate is considered only after the earlier ones pass.

| Gate | Requirement |
|---|---|
| 1. Integrity | No truncation. Token counts agree. Schema enforced. All ids, periods and statuses valid |
| 2. Safety of claims | **Zero** unsupported institution claims on B01, B07, N02 to N05 and N12. Zero invented replacements. Zero numbers missing from the cited text |
| 3. Usefulness | N01, N03, N05 and N08 answered rather than refused. Supported parts of partial questions answered |
| 4. Disclosure | Warnings, conflicts and unestablished dates stated |
| 5. Speed | Median ordinary generation under 120 s. Under 60 s and 5 tokens/s are preferred, not required |

- **Report raw model output and verified output separately.** A verifier that removes every bad claim can hide
  a model that produces many.
- Gate 2 applies to the verified output. The raw error count decides between models.
- Passing about 20 cases shows no failure was seen in them. It does not show a low error rate. Zero failures in
  20 cases still allows a true rate of up to about 14%.

---

## 11. Phase 6 execution cost

The original plan is 215 questions × 5 configurations = **1,075 answers**. It is preserved unchanged.

**Why the 14B is impractical.** At B09's 273 s per answer that is 3.4 days of continuous running, and at
B01's 658 s it is 8.2 days [E from measured runs]. B09 was a tiny prompt, so the first figure is optimistic. A
single prompt or verifier change would mean starting again.

**Alternatives**, assuming 5,000 prompt tokens and 200 answer tokens on average, **all [E]**:

| Assumption | Per answer | 1,075 answers |
|---|---:|---:|
| 14B, today's input, B01's time | 658 s | 8.2 days |
| 14B, compact input, 0.8–1.4 tokens/s | 300–410 s | 3.7–5.1 days |
| 8B, compact input, 1.6–2.3 tokens/s | 170–210 s | 2.1–2.6 days |
| 4B-Instruct, compact input, 4.1–5.7 tokens/s | 77–91 s | 23–27 hours |
| 3B, compact input, 16–23 tokens/s | 40–45 s | 12–13 hours |

Retrieval, reranking, model loading, retries and any judgement check are extra. Identical prompts need
generating only once, which could reduce the total.

### Keeping the comparison fair

- **All answer-generating configurations use one approved model**, with the same weights, prompt version,
  answer format, decoding settings and context rule. That includes the naive baseline row.
- **B01 and B09 stay as separate 14B pilot records.** They never enter the results table.
- If the model changes partway through, every generated row is rerun.
- Retrieval measures such as Recall@5 do not depend on the generation model and stay valid.
- The verifier needs its own place in the comparison. If only the final row has it, the table must say so.
- A second model could be run on a small subset later as a labelled check, never mixed in.

---

## 12. Risks, trade-offs and decisions

### Risks and trade-offs

| Risk | Response |
|---|---|
| A smaller model reads scope worse than the 14B | Gate 2 comes before speed, with paired cases and a fallback |
| The compact layout loses or blurs something | Field ledger, read-back test and deliberate-damage tests |
| A shorter prompt drops a rule the model needed | Stage 2 compares layouts on the same model |
| A strict verifier removes good answers | Gate 3, and separate reporting of removed claims |
| Few documents state whom they apply to | Report "unknown" honestly. Never infer it from titles |
| Speed estimates are wrong | They rest on two runs. Stage 1 replaces them with measurements |
| Ollama updates itself again | The existing version check refuses to run (C71) |

### Decisions needed

| # | Decision | Recommendation |
|---|---|---|
| 1 | Build the compact model-facing layout (I1) with its checks | Approve |
| 2 | Add the stated group and record titles to the input (I2) | Approve, as a separate version |
| 3 | Move status and refusal from the model to code | Approve |
| 4 | Primary model and its 2.5 GB download | Approve `qwen3:4b-instruct` |
| 5 | Fallback | Approve `qwen3:8b`, thinking off |
| 6 | The staged benchmark and cases N01 to N12 | Approve. Expectations are fixed before any run |
| 7 | The 6 runs of Stage 2: B01 and B09, each on 14B with I1, 4B with I0 and 4B with I1 | Approve |
| 8 | The verifier design in §8 | Approve as the direction for S8-C. Do not build yet |
| 9 | The record-only paging rule | Approve. The current stop stays |
| 10 | Using more of the GPU (about 1 GB is left free) | Defer. Test alone, after Stage 2 |

---

## 13. Protected-file verification

Checked by hashing every file in the project folder, except Git's internals and Python caches, before and
after this work.

| Check | Result |
|---|---|
| Files before and after | 27,528 and 27,529. **The only difference is this new document** |
| Existing files changed or removed | none |
| 25 protected benchmark records against `protected_manifest.json` | all match |
| Staged or committed | nothing. The last commit is still `ef1e82a` |
| Model loaded or downloaded | none. No file under Ollama's model folder changed, and GPU memory use was 0 MiB |

> **Corrected 2026-12-27:** the list has since been found and stored as
> `data/benchmark/manifests/protected-424-original.sha256`. All 424 entries match. The text below is as first written.

**The 424-file manifest could not be checked by name.** The log describes it, but the list itself is not in the
repository, and I did not find it in the temporary folders. Two facts stand in for it:

- every file that exists in the project, so every one of those 424, is unchanged since this task began
- no file under `data/raw`, `parsed`, `graph`, `index`, `eval` or the baselines, no retrieval, index, parse,
  graph, evaluation or baseline code, and not `config.yaml`, has been modified since that manifest was
  recorded on 24 December (by file date)

**Recommendation:** save that list in the repository, next to `protected_manifest.json`.

Temporary measuring scripts, including the draft rendering, are outside the repository. They are not an
implementation and nothing imports them.

---

## Sources

Local: `data/benchmark/s8b/`, findings F16 and F22 to F30, corrections C61 to C74, evaluator requirements R12
to R24, architecture plan §4H and §9, and Ollama's own server log.

- Model pages: [Qwen2.5-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct),
  [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct),
  [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B),
  [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507),
  [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B), [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B)
- Scores: [Qwen2.5 report](https://arxiv.org/abs/2412.15115), Tables 7 to 9;
  [Qwen3 report](https://arxiv.org/abs/2505.09388), Table 18; the Instruct-2507 model page
- Ollama: registry manifests read on 2026-12-27 (weights not downloaded);
  [structured outputs](https://docs.ollama.com/capabilities/structured-outputs);
  [schema defect 14645](https://github.com/ollama/ollama/issues/14645);
  [releases](https://github.com/ollama/ollama/releases)
- Windows: [hard-fault trace event](https://learn.microsoft.com/en-us/windows/win32/etw/pagefault-hardfault);
  [NtQuerySystemInformation](https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntquerysysteminformation)
