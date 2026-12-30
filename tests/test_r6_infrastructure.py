"""S8-B: the author's folder, the scope review of 13 documents and the infrastructure freeze. No model is loaded.

    python -m tests.test_r6_infrastructure
"""
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

from src.generate import benchmark_assessment as AF
from src.generate import benchmark_runner_r6 as R
from src.generate import case_loader as CL
from src.generate import benchmark_pins_r6 as PINS

ROOT = Path(__file__).resolve().parents[1]
S8B = ROOT / "data" / "benchmark" / "s8b"
HANDOFF, INFRA = S8B / "author-handoff", S8B / "r6-infra"
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
ENTRY = ("benchmark_runner_r6", "benchmark_runner", "benchmark_r6", "case_loader", "benchmark_assessment")


def closure():
    """Every project module that the runner, the loader and the assessment form can import, also inside functions."""
    todo, seen = [ROOT / "src" / "generate" / f"{n}.py" for n in ENTRY], set()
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
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {str(got)[:900]}, want {str(want)[:300]}"))
        if not ok:
            failures.append(label)

    print("the author's folder")
    pages = {p.name: p.read_text(encoding="utf-8") for p in HANDOFF.glob("*.md")}
    check("three pages and one example", (sorted(pages), sorted(p.name for p in (HANDOFF / "example").iterdir())), (["README.md", "case-format.md", "specification.md"], ["X01.case.json", "X01.expected.json"]))
    check("the specification is the frozen one, byte for byte", sha(HANDOFF / "specification.md"), sha(R.R6 / "acceptance-author-specification.md"))
    check("the example passes the check", CL.check_folder(HANDOFF / "example"), [])
    check("the format page has every field and word of both formats", [w for w in [*CL.TYPES, *CL.PERIODS, *CL.ROLES, *CL.KNOWN, *CL.RELATIONS, *CL.REASONS, *CL.WORDS, *CL.STATUSES, *CL.GROUPS, "fact", "condition", "gap", CL.CASE_FORMAT, CL.EXPECTATION_FORMAT, CL.FIRST_DAY, CL.LAST_DAY,
                                                                                      *(k for d in (load(HANDOFF / "example" / f"X01.{x}.json") for x in ("case", "expected")) for k in _keys(d))] if f"`{w}" not in pages["case-format.md"] and w not in pages["case-format.md"]], [])
    own = pages["README.md"] + pages["case-format.md"] + "".join(p.read_text(encoding="utf-8") for p in (HANDOFF / "example").iterdir())
    check("nothing of earlier cases, results, the checker or gold questions", re.findall(r"\b[AB]\d\d\b|\bDEV-|\bTRAP|SYN/|\b99(?!9999\b)\d{4}|\bTST/|claim_check|scope_reader|\bregex\b|word list|questions\.jsonl|\bqwen|accepted 8|\bF4\d\b|\bC\d\d\b", own), [])
    check("the author does not see the command for the reviewer", "case_loader notes" in own, False)
    print("   independent cases delivered so far:", len(list(R.CASES.glob("*.case.json"))) if R.CASES.exists() else 0)

    print("the scope review")
    rv, blocked = load(INFRA / "scope-review-13.json"), load(R.BLOCKED)
    a2 = load(S8B / "audits" / "scope-audit-2.json")["inventory"]["outside_the_task_and_not_read"]["cited_by_a_benchmark_or_development_input"]
    check("exactly the 13 listed documents", sorted(map(int, rv["documents"])), sorted(a2))
    check("each was read from the saved page", [d for d, x in rv["documents"].items() if sha(ROOT / x["source"]["file"]) != x["source"]["sha256"]], [])
    norm = lambda s: re.sub(r"[\s\ufffd]+", " ", s).strip()
    from bs4 import BeautifulSoup
    text = {d: norm(BeautifulSoup((ROOT / x["source"]["file"]).read_bytes(), "lxml").get_text(" ")) for d, x in rv["documents"].items()}
    check("every quotation stands on its page", [(d, q) for d, x in rv["documents"].items() for q in [x["addressed_to"], *x["conditions_and_exceptions"], *(p["words"] for p in x["provisions_with_their_own_group"]), *x.get("further_words", [])] if norm(q) not in text[d]], [])
    check("the blocked cases are those of the review", sorted(blocked["blocked"]), sorted({c for f in rv["findings"] for c in f["blocked"]}))
    val = load(R.R6 / "validation.json")
    check("no other input uses a finding's document as evidence", [(f["id"], x["id"]) for f in rv["findings"] if f["material"] for x in val["benchmark"] + val["development"] if str(f["about"]) in x["A"] and x["id"] not in f["affected"]["as rule evidence"]], [])
    check("it does not claim a person's review", "No person" in rv["nature"])

    print("the infrastructure freeze")
    fr = load(R.INFRA_FREEZE)
    check("every frozen file is as frozen", R._changed(fr["files"]), [])
    check("it covers all code that the runner, the loader and the form can import, but for the pins", sorted(closure() - set(fr["files"])), ["src/generate/benchmark_pins_r6.py"])
    check("the contract freeze is named and unchanged", fr["contract_freeze"]["sha256"], sha(R.CONTRACT_FREEZE))
    check("the versions are the current ones", fr["versions"], {"loader": CL.LOADER_VERSION, "case_format": CL.CASE_FORMAT, "expectation_format": CL.EXPECTATION_FORMAT, "runner": R.RUNNER_VERSION, "stages": R.STAGES_VERSION,
                                                                "authorisation_format": R.AUTHORISATION_FORMAT, "assessment_format": AF.FORMAT, "author_specification": "s8b-acceptance-spec-1"})
    check("it covers the author's folder and the assessment page", {f"data/benchmark/s8b/author-handoff/{x}" for x in ("README.md", "case-format.md", "specification.md", "example/X01.case.json", "example/X01.expected.json")} | {"data/benchmark/s8b/r6-infra/assessment-format.md", "data/benchmark/s8b/r6-infra/blocked-cases.json", "data/benchmark/s8b/r6-infra/scope-review-13.json"} <= set(fr["files"]))
    check("the freeze itself authorises nothing", fr["execution_authorised"], False)
    print("   approvals pinned at present:", [p["id"] for p in PINS.PINS] or "nothing")
    m = load(ROOT / "data" / "benchmark" / "manifests" / "protected-r6-infra.json")
    old = load(ROOT / "data" / "benchmark" / "manifests" / "protected-r6.json")
    check("the new list keeps the 576 files and all are unchanged", (len(old["files"]), {p: m["files"].get(p) for p in old["files"]} == old["files"], [p for p, h in m["files"].items() if sha(ROOT / p) != h]), (576, True, []))
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


def _keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _keys(v)


if __name__ == "__main__":
    sys.exit(main())
