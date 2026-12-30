"""The r6 runs that are approved. What is not listed may not run.

An approval adds one line here and changes nothing else, so the frozen runner stays as it was tested:

    PINS = ({"id": "<authorisation id>", "file": INFRA / "<file>.json", "sha256": "<digest of its canonical JSON>"},)

Only an approval by the architecture review may be entered. The digest is `benchmark_generation._sha(<the parsed file>)`.
"""
from pathlib import Path

INFRA = Path(__file__).resolve().parents[2] / "data" / "benchmark" / "s8b" / "r6-infra"

# 28 December 2026, approval A: one execution of 4B-R6-B09. It has run; the runner refuses it because its record exists.
PINS = ({"id": "s8b-r6-pilot", "file": INFRA / "authorisation-pilot-b09.json",
         "sha256": "f0e71d3e68e4dfc735589dd3d764dc24880e0473b8160e2b6265090966c83aae"},
        # 28 December 2026, approval B: one execution each of N01 to N08, then B01.
        {"id": "s8b-r6-acceptance", "file": INFRA / "authorisation-acceptance.json",
         "sha256": "0682cdf39a893e53b1e3269f4c504656ef7ea2f99c0196a15dfb9b88f9cc253a"})
