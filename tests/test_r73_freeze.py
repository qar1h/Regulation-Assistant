"""S8-B: the r7.3 freeze, the older freezes and lists, and that nothing has run. No model is loaded.

    python -m tests.test_r73_freeze
"""
import hashlib
import json
import re
import sys
from pathlib import Path

from src.generate import benchmark_pins_r73 as PINS
from src.generate import benchmark_runner_r73 as R73
from tests.test_r7_freeze import closure

ROOT = Path(__file__).resolve().parents[1]
S8B, LISTS = ROOT / "data/benchmark/s8b", ROOT / "data/benchmark/manifests"
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def hashed(x):
    """{path: sha256} from every part of a record, whatever its form."""
    out = {}
    for k, v in x.items() if isinstance(x, dict) else []:
        out.update({k: v} if isinstance(v, str) and len(v) == 64 and "/" in k else hashed(v))
    return out


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:700]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)
    changed = lambda files: [p for p, h in files.items() if not (ROOT / p).exists() or sha(ROOT / p) != h]
    fr, st = load(S8B / "r7.3/freeze.json"), load(S8B / "r7.3/source-transition.json")

    print("the freeze")
    check("every frozen file is as frozen", changed(fr["files"]), [])
    check("it covers all code that the runner can import, but the approvals", sorted(closure("benchmark_runner_r73") - set(fr["files"])), [f"src/generate/benchmark_pins_{x}.py" for x in ("r6", "r71", "r73")])
    check("the versions are those of the code", {k: fr["versions"][k] for k in R73.R.VERSIONS}, R73.R.VERSIONS)
    old = load(S8B / "r7.2/freeze.json")
    check("model options and allowances are those of r7.2", [fr[k] == old[k] for k in ("options", "output_allowance", "context_safety")], [True] * 3)
    check("only three source files differ from r7.2, and all three are new", (sorted(p for p, h in fr["files"].items() if p.startswith("src/") and old["files"].get(p) != h), [p for p in fr["new_code"] if p in old["files"]]), (fr["new_code"], []))
    check("the transition names them with their hashes", (st["frozen_files_changed"], changed(st["new"]), set(fr["new_code"]) <= set(st["new"])), ([], [], True))
    check("no approval, no run, no fresh case", (fr["execution_authorised"], PINS.PINS, (S8B / "r7.3/runs").exists(), (S8B / "independent-cases-r7.3").exists()), (False, (), False, False))

    was, now = S8B / "r7.2/author-handoff", S8B / "r7.3/author-handoff"
    check("the author's pages are those of r7.2, but for the folder of delivery and the case id in the format", [p.name for p in was.rglob("*") if p.is_file() and p.read_text(encoding="utf-8").replace("independent-cases-r7.2", "independent-cases-r7.3").replace("N01", "P01") != (now / p.relative_to(was)).read_text(encoding="utf-8")], [])
    text = " ".join(p.read_text(encoding="utf-8") for p in now.rglob("*") if p.is_file())
    check("they name no defect, no revision and no known case", re.findall(r"\bC\d{2,3}\b|\br[67]\.?\d?\b(?! ?/)|\b[NB]0\d\b|compound|twenty-", text.replace("independent-cases-r7.3", "")), [])
    check("a missing or changed frozen file is noticed", len(changed({**dict(list(fr["files"].items())[:1]), "src/generate/no_such_file.py": "0" * 64, "CLAUDE.md": "0" * 64})), 2)

    print("the older freezes")
    for p, h in fr["earlier_freezes"].items():
        files = hashed(load(ROOT / p))
        check(f"{p}: the record and its {len(files)} files", (sha(ROOT / p) == h, len(files) > 0, changed(files)), (True, True, []))

    print("the protected lists")
    move = load(S8B / "r7.2/stop-file-relocation.json")
    for p in sorted(LISTS.glob("protected-*.json")):
        want = move["expected_difference"]["missing"] if p.name == "protected-r7.1.json" else []
        check(f"{p.name}" + (": only the STOP file, moved as approved" if want else ""), changed(load(p)["files"]), want)
    check("the STOP file is the same file at its new place", ((ROOT / move["from"]).exists(), sha(ROOT / move["to"]), load(LISTS / "protected-r7.1.json")["files"][move["from"]]), (False, move["sha256"], move["sha256"]))
    b9 = load(S8B / "r7.1/runs/4B-R71-B09_run.json")
    check("B09 keeps its safety stop", (b9["status"], bool(b9["safety_stop"])), ("completed", True))
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
