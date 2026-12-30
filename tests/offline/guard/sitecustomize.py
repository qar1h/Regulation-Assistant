"""Offline guard of S9: the unchanged r7 guard (no encoder, reranker, generator, Ollama or outside connection), and no evaluation data.

Evaluation questions, their specifications, everything made from them, and the backups that hold copies are refused on open, also for a
path made in another way: the check is an audit hook, which no code in the process can remove. A refusal is logged and raised, so a
suite that needs these files fails with the reason and never runs on an empty stand-in.
"""
import hashlib
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
_R7 = ROOT / "data/benchmark/s8b/r7/run_guard/sitecustomize.py"
_SHA = "de3c263f00780b06898da315c02dbf54b2c04e592951b20aeccc4dd258f4e87e"
_src = _R7.read_bytes()
if hashlib.sha256(_src).hexdigest() != _SHA:
    raise SystemExit("NO GUARD: the r7 guard is not the approved file")
exec(compile(_src, str(_R7), "exec"), globals())

EVAL_ALLOWED = {"dev_phrasings.jsonl", "dev_phrasings_revisions.jsonl", ".gitkeep"}      # development wordings, not questions of the set
EVAL_REPORTS = ("phase5_s1_reachability", "phase4_", "decisions_applied")


def refused(path):
    """Why a file must not be opened, or None."""
    try:
        p = pathlib.Path(os.path.abspath(os.fsdecode(path))).relative_to(ROOT)
    except (ValueError, TypeError):
        return None
    s = p.as_posix().lower()
    if s.startswith("data/eval/") and p.name not in EVAL_ALLOWED:
        return "evaluation data"
    if s.startswith("data/backups/"):
        return "a backup, which can hold evaluation data"
    if s.startswith("data/notes/") and p.name.lower().startswith(EVAL_REPORTS):
        return "a report made from evaluation data"
    return None


def _hook(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        why = refused(args[0])
        if why and not os.path.isdir(args[0]):
            _say(f"REFUSED {why}: {os.path.basename(os.fsdecode(args[0]))}")      # noqa: F821 (from the r7 guard)
            raise PermissionError(f"guard: {why} may not be opened")


sys.addaudithook(_hook)
S9_GUARD = "s9-offline-guard-1"
