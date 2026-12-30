"""The r7.3 runs that are approved. What is not listed may not run. Kept out of the freeze: an approval adds a line here and changes nothing else.

    PINS = ({"id": "<authorisation id>", "file": HOME / "<file>.json", "sha256": "<benchmark_generation._sha of the parsed file>"},)
"""
from pathlib import Path

HOME = Path(__file__).resolve().parents[2] / "data" / "benchmark" / "s8b" / "r7.3"

PINS = (
    # 2026-12-29, approved by the architecture review: one execution each of P01, P02, P03 version 2 and P04
    {"id": "s8b-r73-acceptance", "file": HOME / "acceptance" / "authorisation.json", "sha256": "85dd10fe5fbbd2d4017d9012127a58082242a363bc6d4772f4d12acc1a156840"},
)
