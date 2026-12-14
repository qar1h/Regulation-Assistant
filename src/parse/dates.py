"""The three-dates logic (CLAUDE.md section 9).

    issue date        when it was signed
    effective date    when it starts applying -- KEY ON THIS
    publication date  when it hit the gazette

Confusing these silently breaks everything downstream. Some circulars are
retrospective: effective date BEFORE issue date. That is valid, do not clamp it.

Log all three per document. Hand-check 20 before trusting the pipeline.

One document can carry several effective dates for different paragraphs
(Id=12848 has three). This module returns all of them with the span of text
each was found in; chunk.py attaches them to the right clause.
"""

# TODO(phase 1):
#   extract_dates(text) -> {issue, effective: list[(date, span)], publication}
#   patterns: with effect from / shall come into force / shall be effective from
#   parse Indian date formats: 8th May 2025, May 08, 2025, 08.05.2025
