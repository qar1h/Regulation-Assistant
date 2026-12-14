"""Diff two versions of the same document at CLAUSE level.

This is what the version archive buys. Without it "what changed?" is answerable
only at document level -- "A replaced B on date D". With two versions of the
same document the answer becomes "clause 47's threshold went from X to Y on
1 April 2026", which is the answer a user actually wanted.

    python -m src.graph.version_diff --doc 12957
"""
import argparse
import difflib
import pathlib
import re

import pandas as pd
from bs4 import BeautifulSoup

from ..parse.normalize import normalize_text

INDEX = pathlib.Path("data/lists/version_index.csv")
OUT = pathlib.Path("data/notes/version_diffs.md")

# A VALUE must carry a unit. A bare number is usually a list marker or part of
# a date ("13,", "2026,") and produced pure noise in the first run.
NUMBER = re.compile(
    r"(?:₹\s?\d[\d,]*(?:\.\d+)?(?:\s*(?:crore|lakh|bn|mn))?"
    r"|\d[\d,]*(?:\.\d+)?\s*(?:per\s*cent|%|crore|lakh|bps|basis\s*points)"
    r"|\d+\s*(?:days|months|years)\b)", re.I)
# Dates are changes too, but they belong to the commencement machinery, not to
# "the threshold moved". Excluded here so the two signals stay separate.
DATEISH = re.compile(r"(?i)\b(19|20)\d{2}\b")
# RBI's own convention for text deleted from a revised Direction: the
# removed passage is replaced by a footnote marker like [*****].
OMITTED = re.compile(r"\[\s*\*{3,}\s*\]")


def clauses(path):
    """{clause_ref: text} using the p.head structure."""
    soup = BeautifulSoup(pathlib.Path(path).read_text(encoding="utf-8"), "lxml")
    c = soup.find("table", class_="td") or soup.find("div", id="NotificationUser")
    if c is None:
        return {}
    out, ref, buf = {}, None, []
    for p in c.find_all("p"):
        t = normalize_text(p.get_text(" ", strip=True))
        if not t:
            continue
        if p.get("class") and "head" in p.get("class"):
            if ref and buf:
                out[ref] = " ".join(buf)
            ref, buf = t, []
        elif ref:
            buf.append(t)
    if ref and buf:
        out[ref] = " ".join(buf)
    return out


def numbers_in(text):
    out = set()
    for m in NUMBER.finditer(text):
        v = re.sub(r"\s+", " ", m.group(0).strip())
        if not DATEISH.fullmatch(v.strip(", ")):
            out.add(v)
    return out


def diff_versions(a_path, b_path, a_label, b_label, max_show=6):
    A, B = clauses(a_path), clauses(b_path)
    added = [k for k in B if k not in A]
    removed = [k for k in A if k not in B]
    changed = [k for k in A if k in B and A[k] != B[k]]

    lines = [f"### {a_label}  →  {b_label}", "",
             f"clauses: {len(A)} → {len(B)}  |  "
             f"added {len(added)}, removed {len(removed)}, modified {len(changed)}", ""]

    if added:
        lines += ["**Clauses added**", ""]
        lines += [f"- `{k[:90]}`" for k in added[:max_show]]
        if len(added) > max_show:
            lines.append(f"- …and {len(added)-max_show} more")
        lines.append("")
    if removed:
        lines += ["**Clauses removed**", ""]
        lines += [f"- `{k[:90]}`" for k in removed[:max_show]]
        if len(removed) > max_show:
            lines.append(f"- …and {len(removed)-max_show} more")
        lines.append("")

    # The interesting ones: a clause kept its identity but a NUMBER moved.
    numeric = []
    for k in changed:
        na, nb = numbers_in(A[k]), numbers_in(B[k])
        if na != nb:
            numeric.append((k, sorted(na - nb)[:6], sorted(nb - na)[:6]))
    if numeric:
        lines += ["**Clauses where a value changed** (the clause-level answer)", ""]
        for k, gone, new in numeric[:max_show]:
            lines.append(f"- `{k[:80]}`")
            lines.append(f"  - was: {', '.join(gone) or '—'}")
            lines.append(f"  - now: {', '.join(new) or '—'}")
        if len(numeric) > max_show:
            lines.append(f"- …and {len(numeric)-max_show} more clauses with value changes")
        lines.append("")

    # Classify the remaining modifications. A threshold move is the headline
    # case but NOT the only substantive one, and in this sample it is not even
    # the common one. Reporting "the threshold changed" when what actually
    # happened was a transitional provision being deleted would be overclaiming.
    numeric_keys = {k for k, _, _ in numeric}
    omissions, substantive, minor = [], [], []
    for k in changed:
        if k in numeric_keys:
            continue
        a, b = A[k], B[k]
        if len(OMITTED.findall(b)) > len(OMITTED.findall(a)):
            omissions.append(k)
        else:
            sm = difflib.SequenceMatcher(None, a.split(), b.split())
            words = sum(max(i2 - i1, j2 - j1)
                        for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")
            (substantive if words > 3 else minor).append(k)

    for label, group in (("Text OMITTED — RBI marks deletions `[*****]`", omissions),
                         ("Substantive wording change", substantive),
                         ("Minor wording / punctuation only", minor)):
        if group:
            lines += [f"**{label}** — {len(group)}", ""]
            lines += [f"- `{k[:90]}`" for k in group[:max_show]]
            if len(group) > max_show:
                lines.append(f"- …and {len(group) - max_show} more")
            lines.append("")

    return "\n".join(lines), {"added": len(added), "removed": len(removed),
                              "modified": len(changed), "values": len(numeric),
                              "omitted": len(omissions),
                              "substantive": len(substantive), "minor": len(minor)}


def sample_text_diff(a_path, b_path, clause_key, width=220):
    A, B = clauses(a_path), clauses(b_path)
    if clause_key not in A or clause_key not in B:
        return ""
    a = A[clause_key]
    b = B[clause_key]
    sm = difflib.SequenceMatcher(None, a.split(), b.split())
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "replace":
            out.append(f"  - was: …{' '.join(a.split()[max(0,i1-8):i2+8])[:width]}…")
            out.append(f"  - now: …{' '.join(b.split()[max(0,j1-8):j2+8])[:width]}…")
            break
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", type=int)
    a = ap.parse_args()
    idx = pd.read_csv(INDEX)
    docs = [a.doc] if a.doc else sorted(idx.doc_id.unique())

    report = ["# Version diffs — clause level", "",
              "Generated by `src/graph/version_diff.py` from the version archive",
              "(`NotificationPreVersion.aspx`). Narrow pilot: 8 live Master",
              "Directions, 15 archived versions.", ""]
    summary = []
    for doc in docs:
        g = idx[idx.doc_id == doc].sort_values("histid")
        if len(g) < 2:
            continue
        report += [f"## {doc} — {g.iloc[0].title}", ""]
        rows = g.to_dict("records")
        for x, y in zip(rows, rows[1:]):
            text, stats = diff_versions(x["file"], y["file"], x["label"], y["label"])
            report += [text, ""]
            summary.append({"doc_id": doc, "from": x["label"], "to": y["label"], **stats})
    OUT.write_text("\n".join(report), encoding="utf-8")
    s = pd.DataFrame(summary)
    print(f"wrote {OUT}")
    if len(s):
        print()
        print(s.to_string(index=False))
    return s


if __name__ == "__main__":
    main()
