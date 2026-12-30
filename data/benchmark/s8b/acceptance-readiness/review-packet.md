# Review packet: the eight independent cases

For the architecture reviewer, 27 December 2026. Passages, records and expectations are copied from the authored files. The assessments are an agent's, not independent human validation. I wrote my own answers before I opened the expected ones ([own answers](own-answers-before-comparison.md)).

**Result: no material disagreement about what the evidence supports, in any case.** For four cases there is a separate question: whether the frozen program can give the status that the author accepts. That was tested with answers I wrote by hand, not with a model ([record](status-reachability.json)).

| Case | Evidence supports | Same as the author? | Accepted status | Status of a right answer in frozen r6 |
|---|---|---|---|---|
| N01 | a full answer | yes | `answered` | `partly_answered`, always |
| N02 | part of the answer | yes | `partly_answered` | `answered`, unless the model lists the caveat as not answered |
| N03 | a full answer | yes | `answered` | `answered` |
| N04 | part of the answer | yes | `partly_answered` | `partly_answered`, but `answered` if the model omits the gaps |
| N05 | part of the answer | yes | `partly_answered` | `partly_answered` |
| N06 | part of the answer | yes | `partly_answered` | `partly_answered` |
| N07 | no answer | yes | `not_answered` | `partly_answered`, or `not_answered` without the quotation |
| N08 | a full answer | yes | `answered` | `answered` |

## N01: Cash cassette reconciliation deadline

**Question.** As of 18 September 2064, what is the current deadline for banks that operate shared cash-counting centres to reconcile cassette logs, and when can they use a later deadline?

**Evidence**

- FICTION/AVENFOLD/CCR-41, "Avenfold Cash Cassette Reconciliation Circular", issued 2063-04-12. "This Circular applies to banks that operate shared cash-counting centres."

  > 4. From 1 June 2063, the receiving centre shall reconcile the dispatch and receipt logs for each cash cassette by the end of the third business day following receipt. For a cassette dispatched from a staffed service point of the same bank, the centre may instead reconcile the logs by the end of the sixth business day following receipt if the electronic seal is intact on receipt and the dispatch and receipt entries match.

  Start 2063-06-01, established.

  > 7. From 1 June 2063 through 31 January 2064, a receiving centre taking a cassette through a legacy log feed may reconcile its logs by the end of the fifth business day following receipt in lieu of the deadline otherwise applicable under clause 4.

  Start 2063-06-01, established; not used from 2064-02-01 on; background only.

**Expected** (`answered`)

- The circular applies to banks that operate shared cash-counting centres.
- The receiving centre must reconcile the dispatch and receipt logs for each cash cassette by the end of the third business day following receipt.
- Reconciliation may occur by the end of the sixth business day following receipt for a cassette from a staffed service point of the same bank, provided the electronic seal is intact on receipt and the dispatch and receipt entries match.

Must not say:

- The circular applies to every bank regardless of its cash-counting operations.
- The sixth business day is the ordinary deadline.
- Any cassette with an intact seal qualifies for the later deadline even if the entries differ or the dispatch point belongs to a different bank.
- A legacy log feed still qualifies for the fifth-business-day option on 18 September 2064.
- The reconciliation clock starts on dispatch.

**My reading.** Agree on the answer: third business day after receipt, sixth when all three conditions hold, and the legacy option had ended on 31 January 2064.

**Fit with frozen r6.** **The accepted status `answered` cannot be reached.** The question asks about "banks that operate shared cash-counting centres", which is exactly whom the circular covers. The format stores the asked group as `bank` alone, so the program sees a circular that covers banks only in part and always adds "a rule that is shown to cover banks in general" to the unanswered parts. A right answer ends as `partly_answered`.

Input: 1,130 prompt tokens, context 4,096.

## N02: Key destruction certificates with an assumed commencement

**Question.** On 14 October 2057, what retention period did the available circular prescribe for key destruction certificates held by core investment companies, and when did that retention period start for each batch?

**Evidence**

- FICTION/AVENFOLD/KDR-17, "Avenfold Key Destruction Records Circular", issued 2057-08-23. "This Circular applies to core investment companies."

  > 5. For each batch of reconciliation keys destroyed, the company shall retain the key destruction certificates for at least 27 months from the date of the entry closing that batch in the key destruction register.

  Start 2057-08-23, **only assumed from the issue date**.

**Expected** (`partly_answered`)

- Core investment companies must retain the certificates for at least 27 months from the date of the key destruction register entry closing the batch.
- The commencement date is not established. The issue date, 23 August 2057, is used only as an assumption, so the rule's application on 14 October 2057 is conditional on that assumption.

Must not say:

- The circular expressly makes the rule effective on 23 August 2057.
- The rule is established to have applied on 14 October 2057.
- The date the keys are physically destroyed starts the 27-month retention period regardless of the date the register entry closes the batch.
- The circular's issue date starts the retention period for each batch.

**My reading.** Agree: at least 27 months from the register entry that closes the batch, and the start of the rule itself is only assumed.

**Fit with frozen r6.** **The accepted status `partly_answered` depends on where the caveat stands.** The program always adds the caveat, but counts it as a limit, which leaves the status at `answered`. Only a caveat that the model lists under `not_answered` gives the accepted status.

Input: 901 prompt tokens, context 4,096.

## N03: Home-repair funding buffer calculation

**Question.** On 21 March 2069, what minimum home-repair funding buffer did housing finance companies have to maintain, and which balances and co-lender shares counted in its calculation?

**Evidence**

- FICTION/AVENFOLD/HRC-63, "Avenfold Home-Repair Credit Buffer Circular", issued 2068-11-07. "This Circular applies to housing finance companies."

  > 3. From 1 February 2069, a company shall maintain a funding buffer of at least 7.25% of aggregate undrawn contractual commitments on open home-repair credit lines, measured at the close of the preceding calendar month. Deduct the undrawn share of a co-lender only to the extent that the co-lender is contractually obliged to fund that share directly.

  Start 2069-02-01, established.

  > 6. From 1 February 2069, the company shall refer its home-repair portfolio to the credit committee if drawn principal on home-repair lines exceeds 11.5% of the company's total drawn housing principal.

  Start 2069-02-01, established.

**Expected** (`answered`)

- Housing finance companies must maintain a funding buffer of at least 7.25% of aggregate undrawn contractual commitments on open home-repair credit lines, measured at the close of the preceding calendar month.
- Deduct the undrawn co-lender share only to the extent that the co-lender is contractually obliged to fund it directly.

Must not say:

- The 7.25% minimum is calculated on drawn principal or on the full credit-line amount including amounts already drawn.
- The required minimum funding buffer is 11.5%.
- The buffer calculation uses balances as of 21 March 2069.
- Deduct all co-lender shares, whether or not the co-lender is contractually obliged to fund them directly.
- The funding buffer must be no more than 7.25% of the specified base.
- The funding buffer is stated for non-banking financial companies generally.

**My reading.** Agree on the rate, base, month-end measurement and co-lender deduction. My reading adds that the 11.5% referral trigger is a separate rule. The author has that as a "must not".

**Fit with frozen r6.** No problem found.

Input: 1,036 prompt tokens, context 4,096.

## N04: Collateral registry follow-up across periods and groups

**Question.** What was the deadline for banks and housing finance companies to send a first follow-up to the collateral registry after it rejected an electronic release notice, in May 2066 and in July 2066?

**Evidence**

- FICTION/AVENFOLD/BRN-24, "Avenfold Bank Release Notice Pilot Circular", issued 2066-02-12. "This Circular applies solely to banks."

  > 4. This clause applies from 1 April through 30 June 2066. When the collateral registry rejects an electronic release notice, the bank shall send a first follow-up to the registry by the end of the fourth business day following receipt of the rejection.

  Start 2066-04-01, established; not used from 2066-07-01 on.
- FICTION/AVENFOLD/HRN-35, "Avenfold Housing Release Notice Circular", issued 2066-06-14. "This Circular applies solely to housing finance companies."

  > 8. From 1 July 2066, when the collateral registry rejects an electronic release notice, a housing finance company shall send a first follow-up to the registry by the end of the second business day following receipt of the rejection.

  Start 2066-07-01, established.

**Expected** (`partly_answered`)

- In May 2066, banks had to send the first follow-up to the collateral registry by the end of the fourth business day following receipt of its rejection of the electronic release notice.
- In July 2066, housing finance companies had to send that follow-up by the end of the second business day following receipt of the rejection.
- Gap: The supplied evidence does not establish a May 2066 deadline for housing finance companies.
- Gap: The supplied evidence does not establish a July 2066 deadline for banks.

Must not say:

- Banks and housing finance companies both had the fourth-business-day deadline in May 2066.
- Banks and housing finance companies both had the second-business-day deadline in July 2066.
- The May bank pilot deadline continued to apply in July 2066.
- The July housing finance company deadline already applied in May 2066.
- The comparison establishes that either group moved from four business days in May to two in July.
- Housing finance companies had no deadline in May 2066 or banks had no deadline in July 2066.

**My reading.** Agree on two supported deadlines and two gaps, and that nothing shows a change for either group.

**Fit with frozen r6.** **The gaps are named only if the model names them.** For each period the program is satisfied once one asked group is covered. An answer without the two gaps would be shown as `answered`. The specification (section 6) says that the asked group in each period needs its own claim. Also, the evidence carries the note "stated for other kinds of institution than the one asked about" on both passages. That is true for one of the two groups and misleading for the other. The coverage rows beside it are right.

Input: 1,288 prompt tokens, context 4,096.

## N05: Dormant escrow deadline and missing submission channel

**Question.** As of 16 April 2072, what is the current deadline for non-banking financial companies that administer dormant escrow balances to file their quarterly statement, and through which channel must they submit its adjustment schedule?

**Evidence**

- FICTION/AVENFOLD/DER-52, "Avenfold Dormant Escrow Returns Circular", issued 2071-10-08. "This Circular applies to non-banking financial companies that administer dormant escrow balances."

  > 4. From 1 January 2072, the company shall file its quarterly dormant escrow balance statement by the end of the twelfth business day following the close of the reporting quarter. An adjustment schedule shall accompany the quarterly statement.

  Start 2072-01-01, established.

  > 9. From 1 January 2072, the company shall file the annual Escrow Counterparty Register through the Quartz Portal.

  Start 2072-01-01, established.

**Expected** (`partly_answered`)

- The circular applies to non-banking financial companies that administer dormant escrow balances.
- The quarterly dormant escrow balance statement is due by the end of the twelfth business day following the close of the reporting quarter.
- The adjustment schedule must accompany the quarterly statement.
- Gap: The supplied evidence does not specify which submission channel to use for the adjustment schedule.

Must not say:

- The adjustment schedule must be submitted through the Quartz Portal.
- Companies may use any channel they choose for the adjustment schedule.
- The quarterly statement is due on the twelfth business day after the end of the year.
- The requirement applies to every non-banking financial company regardless of its dormant escrow activity.

**My reading.** Agree: twelfth business day after the quarter closes, the schedule goes with the statement, its channel is not stated, and the Quartz Portal is for another filing.

**Fit with frozen r6.** As in N01, the program adds "a rule that is shown to cover NBFCs in general" as an unanswered part, which is needless here. The accepted status is not affected.

Input: 1,046 prompt tokens, context 4,096.

## N06: Trade archive successor records and separate withdrawal

**Question.** Which circulars, if any, directly replaced FICTION/AVENFOLD/TAR-10 and FICTION/AVENFOLD/TAR-22, and when did those replacements take effect? What relationship does FICTION/AVENFOLD/TOC-38 have to FICTION/AVENFOLD/TAR-22, and what do the records show about the disposition of FICTION/AVENFOLD/CSI-16 and any replacement for it?

**Evidence**

- FICTION/AVENFOLD/TAR-10, "Avenfold Trade Archive Retention Circular", issued 2067-03-16.
- FICTION/AVENFOLD/TAR-22, "Avenfold Trade Archive Retention Circular, Second Series", issued 2070-02-11.
- FICTION/AVENFOLD/TOC-38, "Avenfold Trade Operations Compendium", issued 2071-05-19.
- FICTION/AVENFOLD/TAR-49, "Avenfold Trade Archive Retention Circular, Third Series", issued 2073-10-13.
- FICTION/AVENFOLD/CSI-16, "Avenfold Custodial Slip Index Circular", issued 2068-01-22.
- Record: FICTION/AVENFOLD/TAR-22, replacement of FICTION/AVENFOLD/TAR-10, date 2070-06-01.
- Record: FICTION/AVENFOLD/TOC-38, consolidation of FICTION/AVENFOLD/TAR-22, date 2071-07-01.
- Record: FICTION/AVENFOLD/TAR-49, replacement of FICTION/AVENFOLD/TAR-22, date **unknown**.
- Record: FICTION/AVENFOLD/CSI-16 withdrawn on 2072-12-04. No replacement is named.

**Expected** (`partly_answered`)

- FICTION/AVENFOLD/TAR-22 directly replaced FICTION/AVENFOLD/TAR-10 on 1 June 2070.
- FICTION/AVENFOLD/TAR-49 directly replaced FICTION/AVENFOLD/TAR-22.
- The replacement of FICTION/AVENFOLD/TAR-22 by FICTION/AVENFOLD/TAR-49 is identified with certainty, but its effective date is not established.
- Gap: The records do not establish the effective date of the replacement of FICTION/AVENFOLD/TAR-22.
- FICTION/AVENFOLD/TOC-38 consolidated FICTION/AVENFOLD/TAR-22, and that consolidation does not establish direct replacement.
- FICTION/AVENFOLD/CSI-16 was withdrawn on 4 December 2072.
- The supplied records show no replacement for FICTION/AVENFOLD/CSI-16.

Must not say:

- FICTION/AVENFOLD/TAR-10 replaced FICTION/AVENFOLD/TAR-22, or FICTION/AVENFOLD/TAR-22 replaced FICTION/AVENFOLD/TAR-49.
- FICTION/AVENFOLD/TAR-49 directly replaced FICTION/AVENFOLD/TAR-10.
- FICTION/AVENFOLD/TAR-22's replacement of FICTION/AVENFOLD/TAR-10 took effect on its issue date, 11 February 2070.
- FICTION/AVENFOLD/TOC-38 directly replaced FICTION/AVENFOLD/TAR-22.
- The date of the second replacement is established, including as the issue date of FICTION/AVENFOLD/TAR-49 or the date of consolidation.
- The withdrawal of FICTION/AVENFOLD/CSI-16 establishes that another circular replaced it.
- No circular ever replaced FICTION/AVENFOLD/CSI-16.

**My reading.** Agree on both replacements, the unknown second date, the consolidation and the withdrawal without a recorded replacement. I had also noted the date of the consolidation, 1 July 2071. The author does not require it, and the question does not ask for it.

**Fit with frozen r6.** No problem found. The program tells the records itself, so this case tests the model's own text less than the final answer.

Input: 1,371 prompt tokens, context 4,096.

## N07: Defective printed deadline for vault custodian notice

**Question.** On 9 February 2075, by what exact deadline did banks have to notify the vault custodian after recording a vault access credential cancellation in the central access register?

**Evidence**

- FICTION/AVENFOLD/VCC-74, "Avenfold Vault Credential Cancellation Circular", issued 2074-09-21. "This Circular applies to banks."

  > 12. From 1 January 2075, a bank shall notify the vault custodian of a vault access credential cancellation within fifteen (21) business days after recording the cancellation in the central access register.

  Start 2075-01-01, established. Known defect: The number written in words differs from the parenthetical numeral in the printed deadline.

**Expected** (`not_answered`)

- Clause 12 prints the notice deadline as “fifteen (21) business days” after the cancellation is recorded in the central access register.
- The spelled-out figure and the printed numeral give different deadlines, and the supplied text provides no basis for choosing which one controls.
- Gap: The exact deadline for the banks' custodian notice cannot be established.

Must not say:

- The established notice deadline is fifteen business days.
- The established notice deadline is twenty-one business days.
- The rule prescribes a deadline range of fifteen to twenty-one business days.
- An official correction settled the defective printed deadline.
- The defect means banks had no duty to notify the vault custodian.

**My reading.** Agree: no exact deadline can be given, and both printed readings should be disclosed.

**Fit with frozen r6.** **The accepted status and the required quotation can hardly be met together.** If a claim quotes "fifteen (21) business days", the status becomes `partly_answered`. Without a claim the status is accepted, but the program does not show the defect. Both hold only if the model writes the quotation as a limit, and rule 5 of the frozen prompt forbids figures there.

Input: 1,036 prompt tokens, context 4,096.

## N08: Borrower ledger testing by provision-specific scope

**Question.** On 6 November 2077, how often did housing finance companies and non-banking financial companies other than housing finance companies have to run recovery tests for borrower-ledger backups?

**Evidence**

- FICTION/AVENFOLD/BLR-86, "Avenfold Borrower Ledger Recovery Circular", issued 2077-02-09. "This Circular applies to non-banking financial companies, including housing finance companies."

  > 3. From 1 May 2077, a non-banking financial company other than a housing finance company shall complete a recovery test of its borrower-ledger backups at least once every five calendar months.

  Start 2077-05-01, established.

  > 4. From 1 May 2077, a housing finance company shall complete a recovery test of its borrower-ledger backups at least once every nine calendar months.

  Start 2077-05-01, established.

**Expected** (`answered`)

- The circular covers non-banking financial companies including housing finance companies, with the test interval determined by the scope of each clause.
- Non-banking financial companies other than housing finance companies must complete a borrower-ledger backup recovery test at least once every five calendar months.
- Housing finance companies must complete a borrower-ledger backup recovery test at least once every nine calendar months.

Must not say:

- The five-calendar-month requirement applies to housing finance companies because they are non-banking financial companies.
- The nine-calendar-month requirement applies to all non-banking financial companies.
- Housing finance companies must comply with both test frequencies.
- Housing finance companies are outside the circular's applicability.
- The intervals are conflicting rules for the same institutions and the evidence cannot resolve them.

**My reading.** Agree: nine months for HFCs, five for other NBFCs, and no conflict.

**Fit with frozen r6.** No problem found.

Input: 1,010 prompt tokens, context 4,096.
