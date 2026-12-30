"""S8-B: the r7 freeze, what stayed of r6, and the regression plan that nothing has started. No model is loaded.

    python -m tests.test_r7_freeze
"""
import ast
import hashlib
import json
import sys
from pathlib import Path

from src.generate import benchmark_pins_r6 as PINS
from src.generate import benchmark_r7 as R7
from src.generate import benchmark_runner_r6 as R

ROOT = Path(__file__).resolve().parents[1]
HOME, LISTS = ROOT / "data/benchmark/s8b/r7", ROOT / "data/benchmark/manifests"
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def closure(name):
    """Every project module that `name` can import, also inside functions."""
    todo, seen = [ROOT / "src/generate" / f"{name}.py"], set()
    while todo:
        p = todo.pop()
        if p in seen or not p.exists():
            continue
        seen.add(p)
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module, *(f"{n.module}.{a.name}" for a in n.names)] if isinstance(n, ast.ImportFrom) and n.module else []
            todo += [ROOT / (x.replace(".", "/") + ".py") for x in names if x.startswith("src.")]
    return {p.relative_to(ROOT).as_posix() for p in seen}


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:700]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)

    changed = lambda files: [p for p, h in files.items() if not (ROOT / p).exists() or sha(ROOT / p) != h]
    fr = load(HOME / "freeze.json")
    code = {**fr["implementation"]["new_in_r7"], **fr["implementation"]["unchanged_from_before"]}

    print("the freeze")
    check("every frozen file is as frozen", changed({**code, **fr["specification"], **fr["tests"], **fr["records"]}), [])
    check("it covers all code that r7 can import", sorted(closure("benchmark_r7") - set(code)), [])
    check("the versions are those of the code", fr["versions"], {**R7.VERSIONS, "author_specification": "s8b-acceptance-spec-2"})
    check("options and allowance", (fr["options"], fr["output_allowance"]), ({"temperature": 0, "seed": 20261223, "num_predict": 1024}, 1024))
    check("it authorises nothing", fr["execution_authorised"], False)

    print("r6 is as it was")
    tip = load(LISTS / "protected-r6-acceptance.json")
    check("all files of the last r6 list", (len(tip["files"]), changed(tip["files"])), (792, []))
    check("both r6 freezes are named, and unchanged", [sha(ROOT / x["file"]) == x["sha256"] and changed({**load(ROOT / x["file"]).get("implementation", {}), **load(ROOT / x["file"]).get("files", {})}) == [] for x in fr["r6_freezes"]], [True, True])
    old = {**load(ROOT / fr["r6_freezes"][0]["file"])["implementation"], **load(ROOT / fr["r6_freezes"][1]["file"])["files"]}
    check("older code is as r6 froze it; only the approvals were never frozen", [p for p, h in fr["implementation"]["unchanged_from_before"].items() if old.get(p) != h], ["src/generate/benchmark_pins_r6.py"])
    check("no file marked as new was known to r6", sorted(set(fr["implementation"]["new_in_r7"]) & {*tip["files"], *old}), [])
    st = load(HOME / "source-transition.json")
    check("the transition names every new file with its hash, and no changed one", (st["frozen_files_changed"], changed(st["new"]), set(fr["implementation"]["new_in_r7"]) <= set(st["new"])), ([], [], True))

    print("the regression plan")
    plan, kept = load(HOME / "regression-plan.json"), load(HOME / "inputs.json")["cases"]
    check("a proposal", (plan["status"], plan["execution_authorised"]), ("proposed, not approved", False))
    check("ten runs, each case once", sorted(x["case_id"] for x in plan["runs"]), sorted(R7.CASES))
    check("their inputs are the frozen ones", [x["case_id"] for x in plan["runs"] if (x["messages_sha256"], x["format_sha256"]) != (kept[x["case_id"]]["messages_sha256"], kept[x["case_id"]]["format_sha256"])], [])
    check("no r7 run is pinned, and the r6 runner knows none", ([x["run_id"] for x in plan["runs"] if x["run_id"] in str(PINS.PINS) or x["run_id"] in Path(R.__file__).read_text(encoding="utf-8")]), [])
    check("no output of r7 exists", [p.name for p in HOME.rglob("*") if p.name.startswith("4B-R7")], [])

    print("the new list")
    m = load(LISTS / "protected-r7.json")
    check("it keeps all 792 entries, and every file is unchanged", ({p: m["files"].get(p) for p in tip["files"]} == tip["files"], changed(m["files"])), (True, []))
    check("it holds the freeze and everything in it", sorted(({*code, *fr["specification"], *fr["tests"], *fr["records"], "data/benchmark/s8b/r7/freeze.json"}) - set(m["files"])), [])
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
