"""What else the r7.3 number reader changes, against r7.2. Reads the claim tables of the tests and the parsed circulars; no gold data, no model.

    bash data/benchmark/s8b/r7/run_guard/guarded.sh side data/benchmark/s8b/r7.3/side_effects.py     # writes r7.3/side-effects.json; about two minutes
"""
import collections
import contextlib
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from src.generate import answer_build5 as AB5  # noqa: E402
from src.generate import claim_check3 as C3  # noqa: E402
from src.generate import claim_check4 as C4  # noqa: E402
from tests import claim_cases, claim_cases_r7, claim_cases_second, claim_cases_third  # noqa: E402
from tests import claim_cases_r7_heldout as H1, claim_cases_r7_heldout2 as H2  # noqa: E402
from tests import test_answer_build4 as T4, test_claim_check2 as T2, test_claim_check3 as T3  # noqa: E402

rows = [(T2.second, x) for m in (claim_cases, claim_cases_second, claim_cases_third) for x in m.ROWS] + [(T2.development, (c, "claims", ci, t, w)) for c, ci, t, w, _ in claim_cases_r7.ROWS] + [(m.evidence, (c, "claims", ci, t, w)) for m in (H1, H2) for c, ci, t, w in m.ROWS]
moved = []
for ev, (c, f, cites, text, *_) in rows:
    a, b = C3.C2.check_item(ev(c), f, text, cites), C4.check_item(ev(c), f, text, cites)
    if (a["outcome"], a["findings"]) != (b["outcome"], b["findings"]):
        moved.append([text, a["outcome"], b["outcome"]])

T3.C3, T4.C3, T4.AB4, suites = C4, C4, AB5, {}
for name, m in (("test_claim_check3", T3), ("test_answer_build4", T4)):
    with contextlib.redirect_stdout(io.StringIO()) as o:
        m.main()
    lines = o.getvalue().splitlines()
    suites[name] = {"passed": sum(x.startswith("  ok") for x in lines), "failed": [x.strip()[5:] for x in lines if x.startswith("  FAIL")]}

n, groups = collections.Counter(), collections.defaultdict(list)
named = lambda xs: sorted(f"{v:g} {u or '(no unit)'}" for v, u in xs)
for f in ("chunks", "live_chunks"):
    for line in open(f"data/parsed/{f}.jsonl", encoding="utf-8"):
        c = json.loads(line)
        n["chunks"] += 1
        a, b, u = C3.quantities(c["text"]), C4.quantities(c["text"]), C4.unread(c["text"])
        n["with an expression that is not read"] += bool(u)
        n["with other dates"] += C3.dates(c["text"]) != C4.dates(c["text"])
        for x in u:
            groups["not read: " + " ".join(x.lower().split())].append(c["chunk_id"])
        if a != b:
            n["with other figures"] += 1
            groups[f"no longer read: {named(a - b)}; now read: {named(b - a)}"].append(c["chunk_id"])
out = {"what": "the readings of r7.2 and r7.3 side by side", "claim_tables": {"rows": len(rows), "changed": moved}, "r7.2_suites_on_the_r7.3_modules": suites,
       "parsed_circulars": {**n, "groups": [{"change": k, "chunks": len(v), "for_example": v[0]} for k, v in sorted(groups.items(), key=lambda x: (x[0][:3], -len(x[1])))]}}
Path("data/benchmark/s8b/r7.3/side-effects.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print(len(rows), "rows, changed:", moved, "|", suites, "|", dict(n))
