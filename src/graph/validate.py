"""Score extracted relations against the official withdrawal list.

This is the strongest single result in the project: most projects hand-check
100 samples, this one has an answer key covering thousands.

Writes data/graph/validation_report.md:
    precision and recall vs the official record
    relations found that are NOT on the official list -- sample these by hand,
    some are extraction errors and some are real gaps in the official record
    official entries the extractor missed, with a reason
"""

# TODO(phase 2):
#   validate(graph, withdrawal_csvs) -> report dict
#   write_report(report, path)
