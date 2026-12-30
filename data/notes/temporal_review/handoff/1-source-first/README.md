# Step 1: read the sources and judge

## The question

For each wording in the packet: **does the source give a rule or permission that ends by time, or does the word or date mean something else?** If it ends: which words end, on which day, and how is the day known?

## Files

| File | Content |
|---|---|
| `source_packet.jsonl` | 76 documents, one line each: reference, title, dates, path and hash of the saved page, and 179 wordings with their place and about 900 characters on each side |
| `judgement_template.jsonl` | the same documents and wordings with empty fields |
| `../../pagetext.py` | gives the text of a saved page exactly as the places are counted, and finds a quotation in it |
| `../../inventory_verification.json` | how the 76 were chosen, and the check that no evaluation data was used |

**The passage in the packet is a start, not the source.** The source is the saved page in `data/raw/`. Read further wherever 900 characters do not settle the matter.

```python
import sys; sys.path.insert(0, "data/notes/temporal_review")
import pagetext as T
text, sha256, path = T.page(12345)      # "at": [s, e] counts characters in this text
T.find(12345, "a quotation")            # ignores spaces and punctuation
```

The offline guard: `bash data/benchmark/s8b/r7/run_guard/guarded.sh review <script>`. No model and no network are needed.

## Kinds to choose from

| `kind` | Meaning |
|---|---|
| `temporary_provision` | a rule or permission that the source gives for a limited time |
| `extension` | a later document prolongs a temporary provision |
| `historical` | tells of a measure or period that was over, or only reports it |
| `compliance_deadline` | a day by which something must be done; the duty lasts after it |
| `reporting_period` | a period of an account or return, or the first period for which a lasting duty applies |
| `transitional` | steps or a grace period on the way to a lasting rule in the same passage, or treatment of an old stock |
| `permanent` | no limit of a rule; the word or date only sounds like one. Also the date up to which a compilation is current |
| `unresolved` | called temporary or limited, but no source held gives the end |

`category` is your verdict for the document. The first reader used the first kind, in this order, that one of its wordings has: temporary_provision, extension, unresolved, transitional, historical, compliance_deadline, reporting_period, permanent.

## Rules of the reading

- Do not judge by the keyword alone.
- One limited provision does not end its circular.
- State a day only if a source states it or it follows from a stated period with a known start. In `date_basis` say which: `stated`, `computed` or `assumed`.
- Before you accept an end, look for an extension: in the texts in `data/parsed/`, and by title in `data/lists/withdrawn_dor.csv`, `withdrawn_dos.csv` and `withdrawn_rra2.csv`. An extension must name the circular or its measure. If none is found, say "none found", not "none exists".
- An end by time is not a withdrawal, a replacement or a consolidation.
- If the evidence does not decide, choose `unresolved` and name what is missing.

## Useful to know

- `revised_page: true` means that RBI edits the page. The text held is that of the day it was fetched, not of the issue date.
- For seven live Directions the text is that of 12 September 2026. Older versions of some are in `data/raw/live_versions/`, listed in `data/lists/version_index.csv`.
- Five wordings are listed twice, because two parts of one clause share a piece of text.
- 1330 is a draft for comments (`data/graph/regulatory_status.jsonl`).
- Some pages spell or number things wrongly. Quote them as they are.
