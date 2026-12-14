"""Collect real circular Ids from index pages and the withdrawal list.

Do NOT brute-force the Id integer space (CLAUDE.md section 5). Ids come from
pages that list them.

    data/ids/digital_lending_raw.txt   every Id seen, with its source
    data/ids/digital_lending.txt       deduplicated, sorted, one per line
"""

# TODO(phase 0):
#   ids_from_index_page(html) -> list[int]
#   ids_from_withdrawal_list(csv) -> list[int]
#   filter to the pilot topic; keep circulars that set a number, threshold,
#   percentage or deadline (CLAUDE.md section 4)
