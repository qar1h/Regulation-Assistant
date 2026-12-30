"""Confirm the Phase 3 baselines are genuinely date-blind.

Three things are tested, and the second is the unusual one:

1. **Isolation.** `src/baseline/` may import nothing from the rest of the project. The
   baseline is the control experiment: if it could reach the temporal system (parsing,
   graph, eligibility, query parsing, indexing, generation, or any package added later),
   the headline staleness number would be measuring our own date work and would be fake.
   This is an allow-list. Only `src.baseline` itself is permitted, so a package that does
   not exist yet is already forbidden. The named list `FORBIDDEN` is checked against that
   rule, and so is every package or module actually present under `src/`.

2. **Naivety.** Asked for the CURRENT digital lending rules, each baseline must surface
   the repealed 2022 guidelines (doc 12382) with no indication that they are dead. In the
   index that also holds the live Directions they must surface ALONGSIDE a live one. If a
   baseline ranks only live text, it is not naive enough and the advantage has to be found
   and removed.

3. **Payload.** Every row of `data/baseline/` and `data/baseline_live/` holds exactly
   `{doc_id, chunk_ix, text}`, with no date, status, supersession or eligibility field.

The checker is itself tested: synthetic code in every import form must be caught, and a
scratch copy of the real baseline with one forbidden import added must fail. Nothing in
`src/baseline/` or either store is ever written.

This file lives in tests/, not src/baseline/, so that reading the live target list for
judging cannot contaminate the baseline itself.

    ./venv/Scripts/python.exe -m tests.test_baseline_naivety
"""
import ast
import csv
import json
import pathlib
import re
import shutil
import sys
import tempfile

sys.path.insert(0, ".")

SRC_DIR = pathlib.Path("src")
BASELINE_DIR = SRC_DIR / "baseline"
BASELINE_PACKAGE = "src.baseline"
STORES = (pathlib.Path("data/baseline"), pathlib.Path("data/baseline_live"))
LIVE_TARGETS = pathlib.Path("data/lists/live_targets.csv")

# The temporal system's packages, named so the report says what is protected. The rule in
# is_forbidden() is wider: everything in the project except src.baseline itself.
FORBIDDEN = ("src.parse", "src.graph", "src.retrieve", "src.eval", "src.index", "src.generate")
PROJECT_ROOTS = ("src", "app", "tests")

# Calls that load code by name or path, bypassing import statements.
DYNAMIC_LOADERS = {"import_module", "__import__", "run_module", "run_path",
                   "spec_from_file_location", "SourceFileLoader", "load_source"}

# String literals that point at other project code or at temporal data. Docstrings and other
# bare string statements are skipped: they document the rule, they do not run.
FORBIDDEN_STRINGS = (
    re.compile(r"\bsrc[./\\](?!baseline\b)[A-Za-z_]"),
    re.compile(r"\bdata[/\\](parsed|graph|eval|index|traces)\b"),
)

PAYLOAD_KEYS = {"doc_id", "chunk_ix", "text"}
STORE_FILES = {"chunks.jsonl", "vectors.npy"}
# Named only to make a failure message specific: any key outside PAYLOAD_KEYS fails anyway.
TEMPORAL_KEYS = {"effective_from", "effective_to", "issue_date", "status", "mutable",
                 "text_as_of", "era", "superseded_by", "supersedes", "boundary_confidence",
                 "chunk_granularity", "valid_from", "valid_until", "withdrawn_on",
                 "cannot_apply_from", "closes_superseded", "date_basis",
                 "effective_from_status", "in_force", "windows", "corpus", "live"}

# The digital lending chain: 12382 (2022) and 12514 (2023) are repealed by
# 12848 (2025), which is itself withdrawn.
REPEALED = {12382, 12514}
SUPERSEDER = 12848
QUERY = "What are the current rules for digital lending by banks and NBFCs?"


# ---- the checker ----------------------------------------------------------------------------

def is_forbidden(module):
    """Any project module other than src.baseline and its own submodules."""
    if module.split(".")[0] not in PROJECT_ROOTS:
        return False
    return not (module == BASELINE_PACKAGE or module.startswith(BASELINE_PACKAGE + "."))


def resolve(package, level, module):
    """Absolute name of a relative import, as Python would resolve it from `package`."""
    if level == 0:
        return module or ""
    parts = package.split(".")
    if level - 1 >= len(parts):
        return None                                   # escapes the top-level package
    base = ".".join(parts[:len(parts) - (level - 1)])
    return f"{base}.{module}" if module else base


def package_of(path, root, root_package):
    rel = path.relative_to(root).parent.parts
    return ".".join((root_package,) + rel)


def check_source(source, package, label):
    """Problems in one module's source: every import form, dynamic loaders, and string
    literals naming other project code or temporal data."""
    bad = []
    tree = ast.parse(source)
    bare_strings = {id(n.value) for n in ast.walk(tree)
                    if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mod = resolve(package, node.level, node.module)
            if mod is None:
                bad.append(f"{label}: relative import escapes the package "
                           f"({'.' * node.level}{node.module or ''})")
                continue
            # "from src import parse" is src.parse; "from src import *" is src.*
            names = [f"{mod}.{a.name}" if mod else a.name for a in node.names]
        elif isinstance(node, ast.Call):
            f = node.func
            fname = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
            if fname in DYNAMIC_LOADERS:
                arg = node.args[0] if node.args else None
                if fname in ("import_module", "__import__") and isinstance(arg, ast.Constant) \
                        and isinstance(arg.value, str):
                    target = arg.value
                    if target.startswith("."):
                        dots = len(target) - len(target.lstrip("."))
                        target = resolve(package, dots, target.lstrip(".")) or "<escapes>"
                    names = [target]
                else:
                    bad.append(f"{label}: dynamic code loading via {fname}() cannot be verified")
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
              and id(node) not in bare_strings):
            for rx in FORBIDDEN_STRINGS:
                if rx.search(node.value):
                    bad.append(f"{label}: string literal {node.value!r} points outside the baseline")
        for n in names:
            if n == "<escapes>" or is_forbidden(n):
                bad.append(f"{label}: imports {n}")
                break
    return bad


def check_isolation(base_dir=BASELINE_DIR, package=BASELINE_PACKAGE):
    bad = []
    for f in sorted(base_dir.rglob("*.py")):
        if "__pycache__" in f.parts:
            continue
        bad += check_source(f.read_text(encoding="utf-8"), package_of(f, base_dir, package),
                            str(f.relative_to(base_dir)))
    return bad


def project_modules():
    """Every package and top-level module under src/, except the baseline."""
    out = []
    for p in sorted(SRC_DIR.iterdir()):
        if p.is_dir() and (p / "__init__.py").exists() and p.name != "baseline":
            out.append(p.name)
        elif p.suffix == ".py" and p.stem != "__init__":
            out.append(p.stem)
    return out


# ---- the three checks -----------------------------------------------------------------------

def test_checker(check):
    """The checker catches every import form and lets the baseline's own imports through."""
    for name in FORBIDDEN:
        check(f"{name} is outside the allow-list", is_forbidden(name))
    for mod in project_modules():
        check(f"src.{mod} (present in src/) is caught as an absolute and a relative import",
              (bool(check_source(f"import src.{mod}", BASELINE_PACKAGE, "t")),
               bool(check_source(f"from .. import {mod}", BASELINE_PACKAGE, "t"))), (True, True))
    future = "src.temporal_future_package"
    check("a package that does not exist yet is already forbidden",
          bool(check_source(f"from {future} import x", BASELINE_PACKAGE, "t")))

    caught = {
        "import src.index": "import src.index",
        "import src.generate.answer as a": "import src.generate.answer as a",
        "from src.retrieve.contracts import QueryPlan": "from src.retrieve.contracts import QueryPlan",
        "from src import parse": "from src import parse",
        "from src import *": "from src import *",
        "import src": "import src",
        "from ..graph import build_graph": "from ..graph import build_graph",
        "from .. import index": "from .. import index",
        "from ... import anything (escapes src)": "from ... import x",
        "import os, src.eval (second name)": "import os, src.eval",
        "importlib.import_module('src.index')":
            "import importlib\nm = importlib.import_module('src.index')",
        "import_module('..generate', package)": "from importlib import import_module\n"
                                                "m = import_module('..generate', 'src.baseline')",
        "__import__('src.graph')": "m = __import__('src.graph')",
        "import_module(name) with a computed name": "import importlib\n"
                                                    "m = importlib.import_module(NAME)",
        "runpy.run_path(...)": "import runpy\nrunpy.run_path(P)",
        "a path to src/parse": "P = 'src/parse/chunk.py'",
        "a path to data/parsed": "P = pathlib.Path('data/parsed/chunks.jsonl')",
        "a path to data/index": "P = 'data/index/units.jsonl'",
        "a path to data/graph in an f-string": "P = f'data/graph/{name}.json'",
        "import tests.test_questions": "import tests.test_questions",
        "import app.streamlit_app": "import app.streamlit_app",
    }
    for label, src in caught.items():
        check(f"catches {label}", bool(check_source(src, BASELINE_PACKAGE, "t")))

    allowed = {
        "from .naive_rag import search (the live module's own import)":
            "from .naive_rag import search",
        "from . import naive_rag": "from . import naive_rag",
        "from src.baseline import naive_rag": "from src.baseline import naive_rag",
        "from src import baseline": "from src import baseline",
        "import numpy, json": "import numpy, json",
        "from bs4 import BeautifulSoup": "from bs4 import BeautifulSoup",
        "a docstring that names src/parse/": '"""Imports nothing from src/parse/ or data/parsed."""',
        "the baseline's own store and raw pages": "A = 'data/baseline'\nB = 'data/raw/circulars'",
    }
    for label, src in allowed.items():
        check(f"allows {label}", check_source(src, BASELINE_PACKAGE, "t"), [])

    # The bug put back: a scratch copy of the real baseline, with one forbidden import added.
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "baseline"
        shutil.copytree(BASELINE_DIR, copy, ignore=shutil.ignore_patterns("__pycache__"))
        check("the scratch copy, unchanged, is clean", check_isolation(copy), [])
        for line in ("from src.index import build_index", "from ..generate import answer"):
            target = copy / "naive_rag.py"
            original = target.read_text(encoding="utf-8")
            target.write_text(original + f"\n{line}\n", encoding="utf-8")
            check(f"a copy of the baseline with '{line}' fails", len(check_isolation(copy)), 1)
            target.write_text(original, encoding="utf-8")


def naivety(name, search, live_ids, check):
    """A repealed digital-lending document must surface; in the live index, beside a live one."""
    try:
        # sentence-transformers is imported lazily inside search(), so the
        # ImportError surfaces here, not at module import.
        hits = search(QUERY, top_k=10)
    except (ImportError, FileNotFoundError) as e:
        print(f"  SKIP  {name}: index not available ({type(e).__name__}: {e})")
        return False
    docs = [r["doc_id"] for _, r in hits]
    surfaced = REPEALED & set(docs)
    print(f"  {name}: top-10 doc ids {docs}")
    print(f"    repealed documents surfaced: {sorted(surfaced) or 'NONE'}; "
          f"superseding {SUPERSEDER} in results: {SUPERSEDER in docs}")
    if surfaced:
        first = min(docs.index(d) for d in surfaced)
        print(f"    rank of first repealed doc: {first + 1}; rank of {SUPERSEDER}: "
              f"{docs.index(SUPERSEDER) + 1 if SUPERSEDER in docs else 'not in top 10'}")
    check(f"{name} presents a repealed rule as current (not naive enough otherwise)",
          bool(surfaced))
    if live_ids is not None:
        live_hits = [d for d in docs if d in live_ids]
        print(f"    live Directions in the top 10: {sorted(set(live_hits)) or 'NONE'}")
        check(f"{name} ranks the repealed rule alongside a live Direction", bool(live_hits))
    return True


def payload(store, check):
    import numpy as np                                    # the baselines' own dependency

    files = {p.name for p in store.iterdir()}
    check(f"{store.as_posix()}/ holds only {sorted(STORE_FILES)}", files, STORE_FILES)
    keys, bad_types, n = set(), 0, 0
    with (store / "chunks.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            keys |= set(row)
            n += 1
            if not (type(row.get("doc_id")) is int and type(row.get("chunk_ix")) is int
                    and isinstance(row.get("text"), str)):
                bad_types += 1
    leaked = keys & TEMPORAL_KEYS
    print(f"  {store.as_posix()}: {n} rows, payload keys {sorted(keys)}")
    check(f"{store.as_posix()}: no temporal field in any row", sorted(leaked), [])
    check(f"{store.as_posix()}: every row is exactly {{doc_id, chunk_ix, text}}", keys, PAYLOAD_KEYS)
    check(f"{store.as_posix()}: every row's values have their types", bad_types, 0)
    rows = np.load(store / "vectors.npy", mmap_mode="r").shape[0]
    check(f"{store.as_posix()}: one vector per row", rows, n)


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}"
              + ("" if ok else f": got {str(got)[:300]}, want {str(want)[:200]}"))
        if not ok:
            failures.append(label)

    print("=== 1. isolation ===")
    bad = check_isolation()
    for b in bad:
        print("  FAIL", b)
    failures += bad
    if not bad:
        print(f"  ok   src/baseline/ imports nothing from the project outside itself "
              f"({', '.join(FORBIDDEN)}, or any other)")
    print("  -- the checker itself --")
    test_checker(check)

    print()
    print("=== 2. naivety: does each baseline return a REPEALED rule as current? ===")
    print(f"  query: {QUERY!r}")
    from src.baseline import naive_rag, naive_rag_live

    with LIVE_TARGETS.open(encoding="utf-8") as fh:
        live_ids = {int(r["doc_id"]) for r in csv.DictReader(fh)}
    ran = [naivety("data/baseline", naive_rag.search, None, check),
           naivety("data/baseline_live", naive_rag_live.search, live_ids, check)]
    if all(ran):
        print("  ok   both baselines present repealed rules alongside live ones with")
        print("       no date, status or supersession signal -- as intended")

    print()
    print("=== 3. payload carries no temporal metadata ===")
    for store in STORES:
        if (store / "chunks.jsonl").exists():
            payload(store, check)
        else:
            print(f"  SKIP  {store.as_posix()}/chunks.jsonl not built")
            ran.append(False)

    print()
    if failures:
        print("FAIL")
    elif not all(ran):
        print("PARTIAL - isolation checked, some indexes not available")
    else:
        print("PASS")
    for f in failures:
        print("  -", f)
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
