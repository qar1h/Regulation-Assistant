"""After the decision of the review on the thermal stop (30 December 2026): the protected files are back, the successor is a file of its own, the stop is
untouched, and what a question with an unread date range needs. **No index, no vectors, no model.**

    python -m tests.test_recovery
"""
import difflib
import hashlib
import json
import pathlib
import re
import sys
import tempfile
from datetime import date
from types import SimpleNamespace

from src import model_gate as G
from src import pipeline2 as P2
from src import pipeline3 as P3
from src import pipeline_config as PC
from src.generate import component4 as C4
from src.generate import evidence_v5 as E5
from src.generate import runtime as RT
from src.retrieve import range_guard
from src.retrieve import search as S
from src.retrieve.contracts import ParseStatus

ROOT = pathlib.Path(__file__).resolve().parents[1]
sha = lambda p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
STOP = "bb575aff71ee2f11fce576c154251b99a7b41ebcd699c7bb75cd4d724a609475"


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))
    held = json.loads((ROOT / "data/benchmark/manifests/protected-s9.1-1.json").read_text(encoding="utf-8"))["files"]
    frozen = {k: json.loads((ROOT / f"data/benchmark/{k}/smoke/freeze.json").read_text(encoding="utf-8"))["files"] for k in ("s9.1", "s9.2")}

    print("the protected files")
    check("both are those of the list of 29 December", [sha(f) for f in ("src/pipeline2.py", "tests/test_pipeline2.py")], [held["src/pipeline2.py"], held["tests/test_pipeline2.py"]])
    check("the revised pipeline is kept as the freeze of 30 December names it", sha("data/benchmark/s9.2/revised/pipeline2.py"), frozen["s9.2"]["src/pipeline2.py"])
    a, b = ((ROOT / f).read_text(encoding="utf-8").splitlines() for f in ("data/benchmark/s9.2/revised/pipeline2.py", "src/pipeline3.py"))
    code = lambda x: x[x.index('"""', 1) + 1:]                   # without the description at the top
    moved = [x[2:].strip() for x in difflib.ndiff(code(a), code(b)) if x.startswith("+ ")]
    check("the successor differs from it in names only", [x for x in moved if not re.search(r"PIPELINE3_VERSION|component4|evidence_v5|status_layer3", x)], [])

    print("both smoke freezes, the questions, the stop")
    check("the freezes are unchanged", [sha(f"data/benchmark/{k}/smoke/freeze.json")[:8] for k in ("s9.1", "s9.2")], ["8b280646", "4b70d913"])
    check("the questions are those of both freezes", {sha(f"data/benchmark/{k}/smoke/questions.json") for k in frozen} | {frozen[k]["questions.json"] for k in frozen}, {frozen["s9.1"]["questions.json"]})
    check("no smoke question was started", [str(p) for k in frozen for p in (ROOT / f"data/benchmark/{k}/smoke/results").glob("*")], [])
    f = ROOT / "data/runtime/THERMAL_STOP.json"
    check("the thermal stop is there, byte for byte, with the time of its writing", (sha("data/runtime/THERMAL_STOP.json"), json.loads(f.read_text(encoding="utf-8"))["written_at"]), (STOP, "2026-12-30T12:18:17+05:30"))

    print("the way to a real model")
    check("only the successor opens the lock", [p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*.py") if "opened(" in p.read_text(encoding="utf-8") and p.name != "model_gate.py"], ["src/pipeline3.py"])
    check("the restored file opens nothing", "model_gate" in (ROOT / "src/pipeline2.py").read_text(encoding="utf-8"), False)
    try:
        G.need("encoder")
        x = "open"
    except G.ModelsLocked:
        x = "locked"
    check("without a running guard every model is locked", x, "locked")
    check("the successor has the corrected evidence roles", (P3.PIPELINE3_VERSION, P3._M.E3 is E5, P3.C2 is C4, P2.PIPELINE2_VERSION), ("s93-pipeline-3", True, True, "s91-pipeline-2"))

    print("a thermal stop ends every question of the successor as it is now, also one that needs no model")
    cfg, tmp = PC.resolve("final"), pathlib.Path(tempfile.mkdtemp())

    class Untouched:
        """Every use of a resource is an error."""
        def __getattr__(self, name):
            raise AssertionError(f"used: {name}")
    enc = SimpleNamespace(describe=lambda: {})
    parts = P3.Parts(data=Untouched(), retriever=SimpleNamespace(config=SimpleNamespace(eligibility=cfg.eligibility), encoder=enc), graph=None, registry=None, annotate_config=SimpleNamespace(registry_enabled=cfg.registry),
                     evidence_config=None, scope=None, known=(), qualified={}, names={})
    (tmp / "STOP.json").write_text("{}", encoding="utf-8")
    p = P3.Pipeline(cfg, parts, RT.Simulated([]), lambda s5: None, guard=SimpleNamespace(stop_file=tmp / "STOP.json", judge=None), trace_folder=None)
    r = p.ask("Which limit applied from 1 May to 30 June 2015?", reference_date=date(2026, 9, 12))
    check("the outcome is a safety interruption, and nothing was read", (r["outcome"], [s["stage"] for s in r["trace"]["stages"] if s["status"] == "ran"]), ("safety_interruption", ["final_answer"]))

    print("what an unread date range needs (an invented question of the same form as S1)")

    class Trip:
        def __iter__(self):
            raise AssertionError("the days of the index were asked for")
    parsed = range_guard.parse("Which limit applied from 1 May to 30 June 2015?", reference_date=date(2026, 9, 12), change_dates=Trip())
    check("it is read without the days of the index, is sent back, and no single day is put in its place", (parsed.status is ParseStatus.OK, [getattr(parsed.plan, k, None) for k in ("as_of", "as_of_window", "compare")]), (False, [None] * 3))
    s5 = S.Retriever(None, None, None, None, SimpleNamespace(to_dict=dict, eligibility=cfg.eligibility)).retrieve(parsed)
    out = C4.unsupported(s5)
    check("the refusal is made without entries, store, encoder or lookup", (s5["state"], s5["searches"], out["outcome"], out["code"], out["says_something_about_the_circulars"]), ("needs_clarification", {}, "unsupported_question", "needs_clarification", False))
    check("no store and no model library was loaded in this process", [m for m in ("qdrant_client", "torch", "sentence_transformers", "transformers") if m in sys.modules], [])
    print("PASS" if not bad else f"{bad} FAILED")
    return bad


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
