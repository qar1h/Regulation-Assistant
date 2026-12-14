"""Withdrawal-list HTML -> CSV. This is the ground truth for validation.

Source: rbi.org.in/Scripts/NotificationUserWithdrawnCircular.aspx (three tables)

    data/lists/withdrawn_rra2.csv
    data/lists/withdrawn_dor.csv     the big one, ~9,445 rows
    data/lists/withdrawn_dos.csv

The list says WHAT was withdrawn, not what replaced it. There is no
superseded-by column. The replacement side (data/lists/replacement_map.csv)
comes from the annexes inside each Master Direction.
"""

# TODO(phase 0):
#   parse_withdrawal_tables(html) -> dict[str, DataFrame]
#   parse_md_annex(html) -> rows for replacement_map.csv
