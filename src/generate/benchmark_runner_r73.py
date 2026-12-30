"""S8-B: the execution path of revision r7.3. A benchmark harness, NOT production. Nothing is approved: `benchmark_pins_r73.PINS` is empty.

    python -m src.generate.benchmark_runner_r73 draft                 # a declaration of the four runs, once their cases exist; allows nothing
    python -m src.generate.benchmark_runner_r73 gate   --run ID       # every check before a load; loads nothing
    python -m src.generate.benchmark_runner_r73 run    --run ID       # one authorised run, once
    python -m src.generate.benchmark_runner_r73 verify --run ID       # the checks after it; loads nothing

Run ids: `4B-R73-P01` to `-P04`, the four fresh cases, and no other. The known cases have no id here, so they cannot be run again.

`R` is a second instance of the frozen r7.1 runner. Its gates, load, watchdogs, records and checks are those functions,
unchanged; replaced are the names, folders and approvals of the revision, the two corrected modules (`claim_check4`, `answer_build5`)
and `draft`, which held the r7.1 run ids. The request is the one that r7.1 makes of the same case.

**Not here:** the guard of a run (`r7.1/run_guard`) lists the exact requests that may leave. Its table for the four cases can
only be written when the cases exist, together with their approval.
"""
import re
import sys
from types import SimpleNamespace

from src.generate import answer_build5 as AB5
from src.generate import benchmark_pins_r73 as P
from src.generate import benchmark_runner_r71 as R71
from src.generate import claim_check4 as C4
from src.generate.claim_check3 import revised

HOME = R71.BR.S8B / "r7.3"
_KNOWN = {f"P0{i}" for i in range(1, 5)}
_ID = re.compile(r"4B-R73-(P\d\d)")


def case_of(run_id):
    m = _ID.fullmatch(run_id or "")
    if m is None or m[1] not in _KNOWN:
        raise R71.Refused(f"{run_id!r} is not an r7.3 run")
    return m[1]


def draft(name="s8b-r73-fresh-cases", cases=None):
    """The r7.1 declaration with the names of this revision."""
    runs = []
    for c in cases or R.ORDER:
        runs.append({**R._entry(R.request(f"4B-R73-{c}")), "mains_power": True, "after": runs[-1]["run_id"] if runs else None})
    return {**_draft(name, ()), "note": "A draft allows nothing. An approved one takes effect when its digest is in src/generate/benchmark_pins_r73.py.", "runs": runs}


R = revised(R71, RUNNER_VERSION="s8b-runner-r73-1", AUTHORISATION_FORMAT="s8b-r73-authorisation-1", CONFIGURATION="R7.3", HOME=HOME, RUNS=HOME / "runs", FREEZE=HOME / "freeze.json",
            CASES={"P": R71.BR.S8B / "independent-cases-r7.3"}, ORDER=tuple(sorted(_KNOWN)), P=P, case_of=case_of, C2=C4.C2,
            AB3=SimpleNamespace(build=AB5.build, render_text=AB5.render_text, BUILD3_VERSION=AB5.BUILD5_VERSION),
            VERSIONS={**R71.VERSIONS, "claim_check": C4.CLAIM_CHECK_VERSION, "answer_build": AB5.BUILD5_VERSION})
_draft, R.draft = R.draft, draft
main = R.main

if __name__ == "__main__":
    sys.exit(main())
