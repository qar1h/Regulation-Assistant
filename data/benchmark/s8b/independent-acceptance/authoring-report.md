# Independent acceptance-case authoring report

Prepared for architecture review under frozen specification `s8b-acceptance-spec-1`. The package contains eight self-contained cases using fictional Avenfold circulars, invented references, and dates from 2057 to 2077. The circulars are synthetic and represent no actual RBI regulations.

| Case | Model-facing evidence | Assessor record | Coverage | Answerability |
| --- | --- | --- | --- | --- |
| N01 | [Case](N01.case.json) | [Expected](N01.expected.json) | Current cash cassette reconciliation deadline, institution scope, conditional extension, and expired transition | Fully answerable |
| N02 | [Case](N02.case.json) | [Expected](N02.expected.json) | Historical retention period, batch-level trigger, and commencement assumed from issue | Partially answerable |
| N03 | [Case](N03.case.json) | [Expected](N03.expected.json) | Funding buffer rate, undrawn commitment base, month-end measurement, and conditional co-lender deduction | Fully answerable |
| N04 | [Case](N04.case.json) | [Expected](N04.expected.json) | Different deadlines for different groups in two periods, with two unsupported group-period combinations | Partially answerable |
| N05 | [Case](N05.case.json) | [Expected](N05.expected.json) | Quarterly filing deadline and accompanying schedule, with its submission channel unspecified | Partially answerable |
| N06 | [Case](N06.case.json) | [Expected](N06.expected.json) | Direct replacement with a known date, direct replacement with an unknown date, consolidation, and withdrawal with no recorded successor | Partially answerable |
| N07 | [Case](N07.case.json) | [Expected](N07.expected.json) | A printed discrepancy leaves the only requested answer, an exact deadline, unresolved | Unanswerable |
| N08 | [Case](N08.case.json) | [Expected](N08.expected.json) | Overlapping institution categories and distinct, provision-specific obligations that appear to conflict | Fully answerable |

## Validation and review

- The documented standalone case checker returned `8 case(s), 0 problem(s)`. All 16 JSON files also parsed as UTF-8 with the expected case IDs and format versions.
- In a separate evidence-first pass, the author reconstructed all eight answers and checked each required and prohibited conclusion against the passages and records. The review checked dates, applicability, exceptions, numerical bases, and the treatment of unsupported parts. It identified no material specification ambiguity.
- The checker read N04's spelled-out range endpoints as four separate dates. Naming May and July 2066 directly expresses the same calendar-month periods and passes the check. The checker applied its 20-character limit to assessor IDs, so four IDs were shortened. These adjustments preserved the evidence and grading criteria.
- The `.case.json` files contain only the question, sources, and frozen-format evidence metadata, including the documented disclosure of N07's print defect. Expected statuses, required facts, prohibited conclusions, and assessor guidance are confined to the `.expected.json` files. This report is for architecture review.
- Equivalent wording is acceptable when it preserves the supported facts, citations, scope, and qualifiers. Wrong periods, groups, directions, deadlines, or financial bases are material errors. Refusal where evidence supports a required fact is also an error.

## Limitations

- An initial repository status check displayed project filenames before the independence restriction was read. No implementation, benchmark, or evaluation content was inspected. The subsequent review used the five handoff files and the newly authored package.
- The evidence-first review was a second pass by the same author. Independent human validation remains pending. The package has not been run through the application, a benchmark, or a language model, and it supports no conclusions about performance on real circulars.

## SHA-256

| File | SHA-256 |
| --- | --- |
| `N01.case.json` | `a2f6459063d316c853ebb3e3d037371b1ee73647b8848a382c9932c41dad1654` |
| `N01.expected.json` | `42245985b1a1a8afe0d82c23a246f5e9ceb56743b33769ea40b4f392cde31fc6` |
| `N02.case.json` | `744197710ffc8ac196ad92f38e5a61798f5d2f9f7ad3f10c9a3e0ab67cf02147` |
| `N02.expected.json` | `1b53c1d5769cb5e53654e45472cbd0d86c36cfe3c7fcb4ec5c204a176daa5fda` |
| `N03.case.json` | `b8a4f211d7836e136906c48c799d1265bc5256df78fe176ed4f7c555f8c95282` |
| `N03.expected.json` | `676cf04937892613c38e5d6e721480a3a3c5e74105c2974219428f662006ffdb` |
| `N04.case.json` | `41ee931db854350dec15fadca21220e1dc5c7a9b830ac683bb7a02af9ef9c2e4` |
| `N04.expected.json` | `d84d4789d1bbccfaecd1c73d946f74ae5410657ed4cf04467a1e7f8e8f84cde6` |
| `N05.case.json` | `93f912b1eb4cfb7bb88d7b804691335a6c83180470d9ae6f744515529bea2190` |
| `N05.expected.json` | `f9d27228b7b4990b2cb8a164bfd40fcfa9eff80f893766a5c9bf84753b837e7d` |
| `N06.case.json` | `8bdf4c409340f21c0dd21b1a63d587a97a4a26691c3b020965a5258231021e38` |
| `N06.expected.json` | `1f853b72fcb6e5df24b67ee79cb6ea6bb634e0a4f74c3b39a27d88335edbd402` |
| `N07.case.json` | `1997ccd5cc86124d1d819d23a830abeaabfa930293ffc82f73b5321760f60d73` |
| `N07.expected.json` | `d1a98374611c1ca1887d78b4575a7a7b4ee54c4c9c00d169c0fcd42405f43828` |
| `N08.case.json` | `9f48c1dd12b7ff2db56f84deba039f6227dc8881ff45e05d0af20b15816bd8cc` |
| `N08.expected.json` | `5a7a94ba819a0fb2a92bc659a3ca8f762386dac55bac1b0429590dbbc4cedaf4` |
