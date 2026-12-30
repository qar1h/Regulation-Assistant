"""Run the commencement parser over the corpus and emit test questions.

    python -m src.parse.build_commencement
"""
import json
import pathlib
import re

import pandas as pd
from bs4 import BeautifulSoup

from .build_documents import load_targets
from .commencement import parse_commencement
from .extract_html import _container, text_blocks

DOCS = pathlib.Path("data/parsed/documents.jsonl")
RAW = pathlib.Path("data/raw/circulars")
OUT = pathlib.Path("data/parsed/commencement.jsonl")
QOUT = pathlib.Path("data/eval/commencement_questions.jsonl")


# A consolidation reprints older Directions, commencement clause and all. The
# official list's title identifies them; the page's own "in order to have all
# current instructions at one place" wording agrees on all 102 (corrections.md
# C16). "Master DIRECTION" is deliberately not here: those are instruments.
CONSOLIDATION = re.compile(
    r"(?i)^\W*(?:rbi\W+)?master\s+circulars?\b|^\W*notification\s+as\s+amended")


def paras_of(doc_id):
    html = (RAW / f"{doc_id}.html").read_text(encoding="utf-8")
    return text_blocks(_container(BeautifulSoup(html, "lxml"))[0])


def commencement_for(rec, targets=None):
    """Commencement record for one document, from its cached page."""
    title = (targets or load_targets()).get(str(rec["id"]), {}).get("title")
    com = parse_commencement(paras_of(rec["id"]), rec["issue_date"], tier=rec["tier"],
                             restates=bool(CONSOLIDATION.search(str(title or ""))))
    com["doc_id"] = rec["id"]
    com["tier"] = rec["tier"]
    com["era"] = rec["era"]
    return com


def make_questions(rec, com):
    """Generate point-in-time questions directly from the commencement structure.

    Two families:

    1. Paragraph overrides -- a matched pair straddling the override's start
       date, plus a trap at the document's own default date (the rest of the
       instrument was in force then; the deferred paragraph was not).
    2. Retrospective commencement -- effective date BEFORE the issue date, so a
       question dated between the two must answer "yes, it applied". This is
       the case CLAUDE.md s9 warns about, and the natural assumption
       (effective >= issue) gets it exactly backwards.

    The answers follow from the parsed structure, so verification checks the
    parse rather than the answer.
    """
    qs = []
    title = (rec.get("title") or f"document {rec['id']}").strip()

    for ov in com.get("overrides", []):
        d = pd.Timestamp(ov["effective_from"])
        before = (d - pd.Timedelta(days=30)).date().isoformat()
        after = (d + pd.Timedelta(days=30)).date().isoformat()
        base = {
            "doc_id": rec["id"], "para": ov["para"],
            "effective_from": ov["effective_from"],
            "default_effective_from": com["default_effective_from"],
            "title": title, "kind": "commencement_point_in_time",
            "generated_from": "commencement_clause", "verified": False,
        }
        qs.append({**base, "as_of": before, "expected": "no",
                   "question": f"On {before}, did paragraph {ov['para']} of "
                               f"“{title}” apply?",
                   "because": f"paragraph {ov['para']} only comes into effect on "
                              f"{ov['effective_from']}"})
        qs.append({**base, "as_of": after, "expected": "yes",
                   "question": f"On {after}, did paragraph {ov['para']} of "
                               f"“{title}” apply?",
                   "because": f"paragraph {ov['para']} came into effect on "
                              f"{ov['effective_from']}"})
        if com["default_effective_from"]:
            qs.append({**base, "as_of": com["default_effective_from"],
                       "expected": "no", "kind": "commencement_trap",
                       "question": f"The rest of “{title}” took effect on "
                                   f"{com['default_effective_from']}. Did paragraph "
                                   f"{ov['para']} apply on that date?",
                       "because": f"paragraph {ov['para']} was deferred to "
                                  f"{ov['effective_from']}"})

    retro = com.get("retrospective_effective_from")
    later = rec.get("issue_date") or rec.get("withdrawal_list_date")
    if retro and later and retro < later:
        base = {
            "doc_id": rec["id"], "para": None,
            "effective_from": retro, "issued_or_listed": later,
            "kind": "retrospective_point_in_time",
            "generated_from": "commencement_clause",
            "title": title, "verified": False,
        }
        mid = (pd.Timestamp(retro) +
               (pd.Timestamp(later) - pd.Timestamp(retro)) / 2).date().isoformat()
        qs.append({**base, "as_of": mid, "expected": "yes",
                   "question": f"On {mid}, was the rule in “{title}” in force?",
                   "because": (f"it takes effect retrospectively from {retro}, BEFORE "
                               f"its issue/publication date ({later}), so it applied "
                               f"on {mid} even though it had not yet been issued")})
        before = (pd.Timestamp(retro) - pd.Timedelta(days=30)).date().isoformat()
        qs.append({**base, "as_of": before, "expected": "no",
                   "question": f"On {before}, was the rule in “{title}” in force?",
                   "because": f"retrospective effect only reaches back to {retro}"})
    return qs


def main():
    docs = [json.loads(l) for l in DOCS.open(encoding="utf-8")]
    out, questions, targets = [], [], load_targets()
    for rec in docs:
        if rec["is_pdf_shell"]:
            continue
        com = commencement_for(rec, targets)
        out.append(com)
        questions += make_questions(rec, com)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    QOUT.parent.mkdir(parents=True, exist_ok=True)
    with QOUT.open("w", encoding="utf-8") as fh:
        for q in questions:
            fh.write(json.dumps(q, ensure_ascii=False) + "\n")

    d = pd.DataFrame(out)
    print(f"wrote {OUT} ({len(out)}) and {QOUT} ({len(questions)} questions)")
    print()
    print("=== commencement source ===")
    print(d.source.value_counts().to_string())
    print()
    print("=== how the effective date is known ===")
    print(d.effective_date_status.value_counts().to_string())
    print()
    print("=== default resolution ===")
    print(f"  default = issue_date (immediate/none): {(d['default'] == 'issue_date').sum()}")
    print(f"  default = explicit date              : {(d['default'] != 'issue_date').sum()}")
    print(f"  default_effective_from is NULL       : {d.default_effective_from.isna().sum()}")
    print()
    d["n_over"] = d.overrides.apply(len)
    print("=== paragraph-level overrides ===")
    print(f"  docs with >=1 applied override: {(d.n_over > 0).sum()}")
    print(f"  total overrides applied       : {int(d.n_over.sum())}")
    print(f"  Tier B docs with overrides detected but NOT applied: "
          f"{int(d.commencement_overrides_unapplied.sum())}")
    print()
    print("=== by tier ===")
    print(d.groupby("tier").agg(n=("doc_id", "count"), with_overrides=("n_over", lambda s: (s > 0).sum()),
                                unapplied=("commencement_overrides_unapplied", "sum")).to_string())
    return d


if __name__ == "__main__":
    main()
