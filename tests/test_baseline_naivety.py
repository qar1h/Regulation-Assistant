"""Confirm the Phase 3 baseline is genuinely date-blind.

Two things are being tested, and the second is the unusual one:

1. **Isolation.** `src/baseline/` must import nothing from `src/parse/`,
   `src/graph/`, `src/retrieve/` or `src/eval/`. If it did, the headline
   staleness number would be measuring our own date work and would be fake.

2. **Naivety.** Asked for the CURRENT digital lending rules, the baseline must
   surface the repealed 2022 guidelines (doc 12382) with no indication that
   they are dead. If it somehow ranks only the live document, it is not naive
   enough and the advantage has to be found and removed.

This file lives in tests/, not src/baseline/, so that reading
documents.jsonl for judging cannot contaminate the baseline itself.

    ./venv/Scripts/python.exe -m tests.test_baseline_naivety
"""
import ast
import json
import pathlib
import sys

sys.path.insert(0, ".")

BASELINE_DIR = pathlib.Path("src/baseline")
FORBIDDEN = ("src.parse", "src.graph", "src.retrieve", "src.eval",
             "..parse", "..graph", "..retrieve", "..eval")

# The digital lending chain: 12382 (2022) and 12514 (2023) are repealed by
# 12848 (2025), which is itself withdrawn.
REPEALED = {12382, 12514}
SUPERSEDER = 12848


def check_isolation():
    bad = []
    for f in BASELINE_DIR.glob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            mod = None
            if isinstance(node, ast.Import):
                mod = ",".join(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                mod = ("." * (node.level or 0)) + (node.module or "")
            if mod and any(x in mod for x in FORBIDDEN):
                bad.append(f"{f.name}: imports {mod}")
    return bad


def main():
    failures = []

    print("=== 1. isolation ===")
    bad = check_isolation()
    for b in bad:
        print("  FAIL", b)
    if not bad:
        print("  ok   src/baseline/ imports nothing from parse/graph/retrieve/eval")
    failures += bad

    print()
    print("=== 2. naivety: does it return a REPEALED rule as current? ===")
    from src.baseline.naive_rag import search

    q = "What are the current rules for digital lending by banks and NBFCs?"
    try:
        # sentence-transformers is imported lazily inside search(), so the
        # ImportError surfaces here, not at module import.
        hits = search(q, top_k=10)
    except (ImportError, FileNotFoundError) as e:
        print(f"  SKIP  baseline index not available ({type(e).__name__}: {e})")
        print("        run: python -m src.baseline.naive_rag --build")
        print("\nPARTIAL - isolation checked, naivety not run")
        return not failures
    docs = [r["doc_id"] for _, r in hits]
    print(f"  query: {q!r}")
    print(f"  top-10 doc ids: {docs}")

    surfaced = REPEALED & set(docs)
    print(f"  repealed documents surfaced: {sorted(surfaced) or 'NONE'}")
    print(f"  superseding document {SUPERSEDER} in results: {SUPERSEDER in docs}")

    if not surfaced:
        failures.append(
            "baseline did NOT surface any repealed digital-lending document. "
            "It may be less naive than intended -- investigate before trusting "
            "the staleness baseline.")
        print("  FAIL not naive enough: no repealed document in the top 10")
    else:
        first_repealed = min(docs.index(d) for d in surfaced)
        first_live = docs.index(SUPERSEDER) if SUPERSEDER in docs else 99
        print(f"  rank of first repealed doc: {first_repealed + 1}")
        print(f"  rank of superseding doc   : "
              f"{first_live + 1 if first_live < 99 else 'not in top 10'}")
        print("  ok   baseline presents repealed rules alongside live ones with")
        print("       no date, status or supersession signal -- as intended")

    # no chunk may carry a date or status field
    print()
    print("=== 3. payload carries no temporal metadata ===")
    store = pathlib.Path("data/baseline/chunks.jsonl")
    if store.exists():
        keys = set()
        with store.open(encoding="utf-8") as fh:
            for i, line in enumerate(fh):
                keys |= set(json.loads(line).keys())
                if i > 500:
                    break
        leaked = keys & {"effective_from", "effective_to", "issue_date", "status",
                         "mutable", "text_as_of", "era", "superseded_by",
                         "boundary_confidence", "chunk_granularity"}
        print(f"  payload keys: {sorted(keys)}")
        if leaked:
            failures.append(f"baseline payload leaked temporal fields: {sorted(leaked)}")
            print(f"  FAIL leaked: {sorted(leaked)}")
        else:
            print("  ok   no date, status or supersession field in the payload")

    print()
    print("PASS" if not failures else "FAIL")
    for f in failures:
        print("  -", f)
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
