"""The derived files must agree with each other AND with the code.

The F7 mutability rule was fixed and documents.jsonl rebuilt, but chunks.jsonl
was not: 2,006 chunks in 56 documents kept the old value for three months and
every test passed (corrections.md C17). Two kinds of check here:

  - saved files against each other (chunk vs parent, relationship vs
    commencement), over everything;
  - saved files against a FRESH parse of the cached pages, over a sample, so a
    parser change without a rebuild fails.

    ./venv/Scripts/python.exe -m tests.test_rebuild_consistency
"""
import collections
import datetime as dt
import json
import pathlib
import sys
import tempfile

import pandas as pd

sys.path.insert(0, ".")
from src.graph.build_relationships import effective_fields          # noqa: E402
from src.parse.build_commencement import commencement_for           # noqa: E402
from src.parse.build_documents import load_targets                  # noqa: E402
from src.parse.chunk import chunk_document                          # noqa: E402
from src.parse.extract_html import parse_document                   # noqa: E402

RAW = pathlib.Path("data/raw/circulars")


def load(path):
    return [json.loads(l) for l in pathlib.Path(path).open(encoding="utf-8")]


def parse_html(inner, title="Master Direction - Something"):
    html = (f'<form action="./NotificationUser.aspx?Id=1"><div id="NotificationUser">'
            f'<table class="td"><tr><td><p class="head">{title}</p>{inner}</td></tr>'
            f"</table></div></form>")
    with tempfile.TemporaryDirectory() as tmp:
        p = pathlib.Path(tmp) / "1.html"
        p.write_text(html, encoding="utf-8")
        return parse_document(p)


def main():
    failures = []

    def check(label, ok, detail=""):
        print(f"  {'ok  ' if ok else 'FAIL'} {label} {detail if not ok else ''}")
        if not ok:
            failures.append(f"{label} {detail}")

    print("=== the mutability rule itself (F7): evidence, never the title ===")
    check("'Master Direction' title alone is immutable",
          parse_html('<p align="right">May 8, 2025</p>')["mutable"] is False)
    check("an update stamp makes it mutable",
          parse_html("<p>(Updated as on April 15, 2026)</p>")["mutable"] is True)
    check("a Previous Versions link makes it mutable",
          parse_html('<a href="NotificationPreVersion.aspx?id=1">Previous Versions</a>',
                     "Reserve Bank of India (X) Directions, 2025")["mutable"] is True)

    docs = {d["id"]: d for d in load("data/parsed/documents.jsonl")}
    live = load("data/parsed/live_documents.jsonl")
    chunks = load("data/parsed/chunks.jsonl")
    coms = {c["doc_id"]: c for c in load("data/parsed/commencement.jsonl")}
    rels = load("data/graph/relationships.jsonl")
    by_doc = collections.defaultdict(list)
    for c in chunks:
        by_doc[c["document_id"]].append(c)

    print("\n=== nothing went missing ===")
    real = {i for i, d in docs.items() if not d["is_pdf_shell"]}
    check("281 documents, 6 PDF shells", (len(docs), len(docs) - len(real)) == (281, 6))
    check("13 live documents", len(live) == 13)
    check("every non-shell document has chunks, and only those", set(by_doc) == real,
          str(sorted(set(by_doc) ^ real)[:5]))
    check("every non-shell document has a commencement record", set(coms) == real)
    # 646 before Phase 2's repair: minus 4494 superseding itself, plus 24 that
    # RBI states and the extractor missed (corrections.md C18-C21).
    # Then 669 -> 676: one replacement and six amendment edges read by hand in
    # the Phase 4 investigation (findings.md F13).
    types = collections.Counter(r["relation_type"] for r in rels)
    check("676 relationships, by type", types == {
        "consolidates": 511, "replaces": 105, "amends": 59, "partially_withdraws": 1}, str(dict(types)))
    tiers = collections.Counter(v[0]["boundary_confidence"] for v in by_doc.values())
    check("confidence tiers as measured in F4 (144 / 66 / 65)",
          tiers == {"structural": 144, "detected": 66, "none": 65}, str(dict(tiers)))
    check("chunk ids unique", len({c["chunk_id"] for c in chunks}) == len(chunks))
    # 8,046 before splitting existed. A large move either way needs a reason.
    check(f"chunk count {len(chunks)} in the expected range", 8046 <= len(chunks) <= 9500)

    print("\n=== chunks agree with their parent document ===")
    for f in ("mutable", "text_as_of", "status", "era", "tier"):
        bad = [c["document_id"] for c in chunks if c[f] != docs[c["document_id"]][f]]
        check(f"{f}", not bad, f"{len(bad)} chunks in {len(set(bad))} documents")

    print("\n=== effective dates trace to the commencement record ===")
    bad = []
    for c in chunks:
        com = coms[c["document_id"]]
        over = {o["para"]: o["effective_from"] for o in com["overrides"]}
        if c["effective_from"] != over.get(c["clause_number"], com["default_effective_from"]) \
                or c.get("effective_from_status") != com.get("effective_date_status"):
            bad.append(c["chunk_id"])
    check("chunk effective_from and its status", not bad, f"{len(bad)} e.g. {bad[:3]}")
    bad = [r["superseding_id"] for r in rels
           if any(r.get(k, "absent") != v for k, v in
                  effective_fields(docs[r["superseding_id"]], coms[r["superseding_id"]]).items())]
    check("relationship issue date, effective date and status", not bad, f"{len(bad)}")

    print("\n=== live documents: text_as_of is the download day, not the parse day ===")
    bad = [d["id"] for d in live if d["text_as_of"] != dt.date.fromtimestamp(
        pathlib.Path(f"data/raw/live/{d['id']}.html").stat().st_mtime).isoformat()]
    check("live text_as_of", not bad, str(bad))

    print("\n=== saved records equal a fresh parse of the cached page ===")
    targets = load_targets()
    sample = set(pd.read_csv("data/lists/pilot_40.csv").doc_id) | set(sorted(docs)[::6])
    sample |= {419, 455, 456, 1149, 1330, 1281, 3543, 4845, 4860, 8985, 4271, 9913, 12669}
    stale = collections.Counter()
    for i in sorted(sample):
        t = targets[str(i)]
        rec = parse_document(RAW / f"{i}.html", withdrawal_list_date=t["date_iso"],
                             title_hint=t["title"], source_url=t["url"])
        stale["document"] += any(docs[i].get(k, "absent") != v for k, v in rec.items())
        if rec["is_pdf_shell"]:
            continue
        com = commencement_for(rec, targets)
        stale["commencement"] += com != coms[i]
        stale["chunks"] += chunk_document(rec, com) != by_doc[i]
    check(f"{len(sample)} documents re-parsed, none stale", not sum(stale.values()),
          str(dict(stale)))

    print("\n=== coverage.csv equals a fresh run of src.graph.coverage (C33) ===")
    # The graph was rebuilt after a relationship change and coverage was not:
    # seven rows were stale and every test passed. Regenerate the table in
    # memory from the saved inputs and compare it line by line with the file.
    # Line endings are ignored (pandas writes os.linesep; git may convert).
    from src.graph import coverage                                     # noqa: E402

    def coverage_diff(expected_csv, saved_csv):
        """doc_ids whose row differs, plus a header or row-count mismatch."""
        exp, got = expected_csv.splitlines(), saved_csv.splitlines()
        if not exp or not got or exp[0] != got[0]:
            return ["header"]
        key = lambda lines: {l.split(",", 1)[0]: l for l in lines[1:]}  # noqa: E731
        e, g = key(exp), key(got)
        diff = sorted((k for k in e.keys() | g.keys() if e.get(k) != g.get(k)), key=int)
        if not diff and exp != got:
            diff = ["row order"]
        return diff

    c_docs, c_live, c_rels = coverage.load_inputs()
    fresh = coverage.build_table(c_docs, c_live, c_rels).to_csv(index=False)
    saved = coverage.OUT.read_text(encoding="utf-8")
    diff = coverage_diff(fresh, saved)
    check("coverage.csv is current", not diff,
          f"{len(diff)} rows stale, e.g. {diff[:7]}; run python -m src.graph.coverage")
    # The comparison must be able to fail. Stop one replacement from closing its
    # document, as an unrebuilt relationship change would, and expect a diff.
    victim = next(r for r in c_rels if r["closes_superseded"] and r.get("superseded_id"))
    mutated = [dict(r, closes_superseded=False) if r is victim else r for r in c_rels]
    still_closed = any(r["closes_superseded"] and r.get("superseded_id") == victim["superseded_id"]
                       for r in mutated)
    if not still_closed:
        changed = coverage_diff(coverage.build_table(c_docs, c_live, mutated).to_csv(index=False),
                                fresh)
        check("a changed relationship makes coverage.csv stale",
              changed == [str(victim["superseded_id"])], str(changed))
    else:
        check("negative control found a document closed once", False, str(victim["superseded_id"]))

    print("\n=== S2: provision_spans.jsonl and units.jsonl equal a fresh build ===")
    # Chain: chunk / build_live_chunks / build_commencement -> build_provision_spans -> build_units.
    from src.index import build_units                                   # noqa: E402
    from src.parse import build_provision_spans as bps                  # noqa: E402
    fresh_spans = bps.serialise(bps.build())
    check("provision_spans.jsonl is current", bps.OUT.read_text(encoding="utf-8") == fresh_spans,
          "run python -m src.parse.build_provision_spans")
    units, rejected, _ = build_units.build()
    check("units.jsonl is current (and reads the current overlay)",
          not rejected and build_units.OUT.read_text(encoding="utf-8") == build_units.serialise(units),
          f"{len(rejected)} rejected; run python -m src.index.build_units")
    # The comparison must be able to fail: a chunk whose text moved, as an unrebuilt chunker change
    # would leave it, gives other offsets, so the saved overlay no longer equals a fresh build.
    orig_load = bps.load

    def shifted_load(root=bps.ROOT):
        chunks, docs, coms = orig_load(root)
        corpus, c = chunks["12179::clau-9"]
        chunks["12179::clau-9"] = (corpus, dict(c, text="Note. " + c["text"]))
        return chunks, docs, coms
    bps.load = shifted_load
    try:
        check("a moved chunk text makes provision_spans.jsonl stale",
              bps.serialise(bps.build()) != bps.OUT.read_text(encoding="utf-8"))
    finally:
        bps.load = orig_load

    print("\n=== S4: search_entries.jsonl equals a fresh build ===")
    # Chain: build_units -> build_search_entries. build() also refuses saved units whose windows
    # disagree with the eligibility engine, so a stale units.jsonl fails here as well.
    from src.index import build_search_entries as bse                   # noqa: E402
    entries, _, _ = bse.build()
    check("search_entries.jsonl is current", bse.OUT.read_text(encoding="utf-8") == bse.serialise(entries),
          "run python -m src.index.build_search_entries")

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
