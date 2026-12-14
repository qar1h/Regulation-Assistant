"""Parse the question into intent + as-of date.

    current         what is the rule right now       (as-of = today)
    point_in_time   what was the rule in March 2021  (as-of = that date)
    diff            what changed about X since 2019  (two endpoints)

The as-of date defaults to today when the question does not carry one, and the
UI date slider overrides whatever the text says.
"""

# TODO(phase 5):
#   parse(question, ui_as_of=None) -> Query(intent, as_of, as_of_end, text)
#   handle: on 15 March 2021 / in FY22 / before the 2025 Directions / since
