"""The r7.1 runs that are approved. What is not listed may not run. Kept out of the freeze, as in r6: an approval adds a line here and changes nothing else.

    PINS = ({"id": "<authorisation id>", "file": HOME / "<file>.json", "sha256": "<benchmark_generation._sha of the parsed file>"},)
"""
from pathlib import Path

HOME = Path(__file__).resolve().parents[2] / "data" / "benchmark" / "s8b" / "r7.1"

# Used and closed, kept as history: B09 ran under it on 2026-12-28 and ended with a safety stop. It allows nothing any more.
CLOSED = (
    {"id": "s8b-r71-regression", "file": HOME / "authorisation.json", "sha256": "76e093f304b73985f6872a329d7c1f1afa8bfe639040a914ff9cf800187ba3a7"},
)

PINS = (
    # 2026-12-28, approved by the architecture review: one execution each of N01 to N08 and B01
    {"id": "s8b-r71-regression-remaining", "file": HOME / "authorisation-remaining.json", "sha256": "ba68ebd114ea3f18c19279e659e7ba2e45c65ea9a349244106d23997931f9a49"},
)
