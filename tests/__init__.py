"""Test suites, run one by one: `python -m tests.<name>` (there is no pytest).

Importing this package switches the suite's standard output and error to UTF-8, so a suite that
prints regulatory text (for example "₹") runs the same on a cp1252 Windows console, under a
redirecting wrapper and in a pipe (S8-A cleanup E; the S6 log's `test_questions` exit 1 under the
file-redirecting wrapper). Nothing in the source text is changed to suit the console. Errors stay
strict: an unencodable character is still an error, never silently replaced.
"""
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower().replace("-", "") != "utf8":
        _stream.reconfigure(encoding="utf-8", errors="strict")
