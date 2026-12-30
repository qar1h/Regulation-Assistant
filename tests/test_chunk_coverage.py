"""Every character of a document must reach a chunk, exactly once.

Four silent losses existed together (corrections.md C14): clauses cut at 4,000
characters, text before the first detected clause, the first of two stacked
headings, and any text outside a <p> (tables, lists). ~16% of corpus words were
in no chunk, with nothing raised.

The check is exact, not statistical: strip whitespace, drop the recorded
overlap, and the chunks must concatenate back to the document.

    ./venv/Scripts/python.exe -m tests.test_chunk_coverage
"""
import json
import pathlib
import re
import sys

from bs4 import BeautifulSoup

sys.path.insert(0, ".")
from src.parse.chunk import (MAX_CHARS, OVERLAP_CHARS, chunk_document,  # noqa: E402
                             chunk_html, core_text)
from src.parse.normalize import normalize_text                          # noqa: E402

DOCS = pathlib.Path("data/parsed/documents.jsonl")
COM = {"default_effective_from": "2020-01-01",
       "overrides": [{"para": 6, "effective_from": "2021-01-01"}]}


def squash(s):
    return re.sub(r"\s+", "", s)


def first_gap(want, got):
    n = next((i for i, (a, b) in enumerate(zip(want, got)) if a != b),
             min(len(want), len(got)))
    return f"lengths {len(want)}/{len(got)}, diverges at {n}: " \
           f"{want[n:n + 50]!r} vs {got[n:n + 50]!r}"


def make_doc(inner):
    html = f'<div id="NotificationUser"><table class="td"><tr><td>{inner}</td></tr></table></div>'
    body = normalize_text(BeautifulSoup(html, "lxml").find("table").get_text(" ", strip=True))
    heads = inner.count('class="head"')
    return html, {"id": 1, "text": body, "char_count": len(body), "n_p_head": heads,
                  "status": "withdrawn", "mutable": False, "text_as_of": "2020-01-01",
                  "era": "2020-2026", "tier": "A" if heads else "B",
                  "issue_date": "2020-01-01"}


def sentences(tag, n):
    return " ".join(f"Sentence {tag}{i} sets a limit of {i} per cent." for i in range(n))


FILL = f"<p>{sentences('fill', 60)}</p>"
CASES = {
    "long section (one huge <p>)":
        f'<p class="head">6. Long clause</p><p>{sentences("L", 400)}</p>',
    "unbroken run longer than the limit":
        f'<p class="head">6. Long clause</p><p>{"x" * 9500}</p>',
    "table text outside <p>":
        f'<p class="head">1. Limits</p>{FILL}<table><tr><td>Tier I</td><td>10 crore</td>'
        '</tr><tr><td>Tier II</td><td>25 crore</td></tr></table>',
    "list items and bare text outside <p>":
        f'<p class="head">1. Scope</p>{FILL}bare text<ul><li>first item</li><li>second</li></ul>',
    "stacked headings":
        f'<p class="head">Chapter III</p><p class="head">A. Definitions</p>{FILL}',
    "trailing heading with no body":
        f'<p class="head">1. One</p>{FILL}<p class="head">Annex</p>',
    "text before the first detected clause":
        f"<p>PREAMBLE to all NBFCs.</p>" + "".join(
            f"<p>{i}. {sentences(f'c{i}x', 20)}</p>" for i in range(1, 6)),
    "no boundaries at all": f"<p>alpha</p>{FILL}<p>omega</p>",
}


def main():
    failures = []

    def check(label, ok, detail=""):
        print(f"  {'ok  ' if ok else 'FAIL'} {label} {detail if not ok else ''}")
        if not ok:
            failures.append(f"{label} {detail}")

    print("=== synthetic documents ===")
    for name, inner in CASES.items():
        html, doc = make_doc(inner)
        ch = chunk_html(doc, COM, html)
        want, got = squash(doc["text"]), squash("".join(core_text(c) for c in ch))
        check(name, want == got, first_gap(want, got))
        check(f"  {name}: within {MAX_CHARS} chars",
              all(len(c["text"]) <= MAX_CHARS for c in ch))

    print("\n=== a split clause keeps its identity ===")
    html, doc = make_doc(CASES["long section (one huge <p>)"])
    parts = [c for c in chunk_html(doc, COM, html) if c["clause_number"] == 6]
    check("split into several parts", len(parts) > 2, str(len(parts)))
    check("every part keeps clause_ref, number and the paragraph-6 effective date",
          all(c["clause_ref"] == "6. Long clause" and c["effective_from"] == "2021-01-01"
              for c in parts))
    check("parts numbered 1..n of n",
          [(c["part_index"], c["n_parts"]) for c in parts]
          == [(i + 1, len(parts)) for i in range(len(parts))])
    check("ids unique", len({c["chunk_id"] for c in parts}) == len(parts))
    check("later parts repeat a little of the previous one",
          all(0 < c["overlap_chars"] <= OVERLAP_CHARS + 1
              and a["text"].endswith(c["text"][:c["overlap_chars"]].strip())
              for a, c in zip(parts, parts[1:])))
    check("parts start at a sentence", all(core_text(c).startswith(("6. Long", "Sentence"))
                                           for c in parts))

    print("\n=== whole corpus, re-chunked from the cached pages ===")
    docs = [json.loads(l) for l in DOCS.open(encoding="utf-8")]
    bad, total, n_chunks = [], 0, 0
    for d in docs:
        if d["is_pdf_shell"]:
            continue
        ch = chunk_document(d, {"default_effective_from": d["issue_date"], "overrides": []})
        n_chunks += len(ch)
        want, got = squash(d["text"]), squash("".join(core_text(c) for c in ch))
        total += len(want)
        if want != got:
            bad.append((d["id"], first_gap(want, got)))
    check(f"all {total:,} non-space characters present exactly once "
          f"({n_chunks} chunks)", not bad, f"{len(bad)} documents, e.g. {bad[:2]}")

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
