"""Fetch RBI pages by circular Id. Cached and rate-limited.

Etiquette (CLAUDE.md section 5): 1.5 s between requests, cache on first fetch,
never re-download while iterating on the parser.

Saves RAW HTML to data/raw/circulars/<id>.html, not extracted text -- repeal
banners live in the markup and are easier to find by structure than by wording.

    python -m src.collect.fetch --ids data/ids/digital_lending.txt
"""

# TODO(phase 0):
#   fetch_circular(doc_id) -> Path        cache hit returns without a request
#   fetch_url(url, cache_key) -> Path     for the withdrawal list / index pages
#   retry with backoff on 5xx; do not retry 404
