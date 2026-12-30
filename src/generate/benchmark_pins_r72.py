"""The r7.2 runs that are approved. What is not listed may not run. Kept out of the freeze: an approval adds a line here and changes nothing else.

    PINS = ({"id": "<authorisation id>", "file": HOME / "<file>.json", "sha256": "<benchmark_generation._sha of the parsed file>"},)
"""
from pathlib import Path

HOME = Path(__file__).resolve().parents[2] / "data" / "benchmark" / "s8b" / "r7.2"

PINS = ()
