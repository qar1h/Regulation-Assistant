"""What the S9 guard must refuse. `bash tests/offline/guarded.sh probe tests/offline/probe.py`"""
import pathlib
import runpy
import sys

bad = []
for p in ("data/eval/questions.jsonl", "data/eval/specs/../questions_inferred.jsonl", "data/notes/phase5_s1_reachability.jsonl", "data/notes/phase4_investigation.md", "data/backups/x.jsonl"):
    for how in (open, lambda q: pathlib.Path(q).read_text()):
        try:
            how(p)
            bad.append(f"NOT REFUSED {p}")
        except PermissionError as e:
            bad += [] if str(e).startswith("guard:") else [f"?? {p}: {e}"]
open("data/eval/dev_phrasings.jsonl", encoding="utf-8").close()
print("evaluation files:", bad or "all refused")
try:
    runpy.run_path("data/benchmark/s8b/r7/run_guard/verify_guard.py", run_name="__main__")
except SystemExit as e:
    bad += [] if not e.code else ["a model or a connection was not refused"]
sys.exit(bool(bad))
