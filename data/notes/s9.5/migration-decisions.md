# Decisions on the move to a rented Linux machine

30 December 2026. Decided by the architecture review, recorded by the implementation agent. The plan they belong to: [`../phase5_migration_plan.md`](../phase5_migration_plan.md). The evaluation design: [`../phase5_evaluation_design.md`](../phase5_evaluation_design.md).

**These are decisions about a plan. No rental, no transfer, no implementation and no model run is authorised by them.**

## 1. Machine, preliminary

| Point | Decision |
|---|---|
| Graphics memory | 16 GB preferred. 12 GB is the minimum, still to be verified. 24 GB is acceptable at a competitive price |
| Main memory | 32 GB or more |
| Processor | preferably 16 virtual cores |
| Disk | about 100 GB |
| System and billing | Linux, paid on demand |
| Storage | durable, or reliable checkpoints kept outside the machine |

What "to be verified" means for 12 GB: the generator needs about 7.5 GiB at its largest context, which is an estimate. The figure counts as verified when the memory of the card has been read at 4,096, 8,192, 16,384 and 32,768 tokens on the machine itself.

## 2. What stays the same

- Encoder and reranker stay on the CPU for the first migration. Only the generator uses the card.
- Exact model identities, tokenizers, quantisation, chat template and generation settings, as listed in section 5 of the plan.
- Files are moved as bytes and checked against a manifest. Git is not a way of transfer.
- Embeddings that exist are never made again. Row 1b would need *new* vectors for texts that have none; that is a decision of its own.

## 3. Money: a proposal, not yet an authorisation

| | Amount |
|---|---:|
| Migration and smoke tests | INR 500 |
| Everything, the first amount included | INR 3,000 |

**The project owner has not approved these amounts yet.** Until they do, nothing may be spent. No price was looked up.

## 4. The same files do not prove the same numbers

Equal weights and equal versions on another processor can still give other last digits. So:

1. **The parity checks are a condition of every remote run.** The runner refuses to start without a passed report for this machine, this image and these files. If one of them changes, the checks are repeated.
2. They use no evaluation question. They have **not** been run.
3. The generator is not expected to give the same wording on another machine.
4. **All headline rows of Phase 6 run in one verified environment.**
5. Results of two machines may stand beside each other if each is labelled with its machine. They are never pooled into one figure.

The criteria are in section 6 of the plan.

## 5. Safety on the rented machine

**A hidden processor temperature is accepted there, on two conditions:** the gap is written into every record, and the provider manages the heat protection of its hardware. The second has to be shown by a statement of the provider before the machine is taken. We do not verify it ourselves, and no record may say that we did.

A temperature that cannot be read is recorded as `not_available`, with the reason. It is never a number, never zero, and never "normal".

| Still required | Notes |
|---|---|
| Temperature of the card, and its signs for slowing down | from the driver. If the card cannot be read, nothing starts |
| Processor temperature | only if the machine shows it |
| Memory and processes | main memory, the limit of a container if there is one, swap, memory of the card, foreign programs |
| Hardware errors | memory errors of the card and driver errors, where they can be read |
| Limits in time | for one question, one session and in total |
| Cancelling and unloading | tested on purpose before the first question |
| Records of interruptions | each with its own reason |
| Restart | by a person only |
| Money | a limit held by the provider **and** by the program |

**The laptop's limits are not carried over.** They were chosen for its processor sensor and its card. The limit for the rented card is set after its own reported slowdown temperature has been read, and is then approved by hash.

**The thermal stop of the laptop stays as it is.** Moving does not clear it.

## 6. Still open

Points 1 to 3 of the owner and the review are listed at the end of the evaluation design. They are not decided here.
