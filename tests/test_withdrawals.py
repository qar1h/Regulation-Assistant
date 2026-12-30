"""Withdrawal dates: every one rests on a saved RBI page, and none is copied
into a rule's own validity (findings.md F12).

    ./venv/Scripts/python.exe -m tests.test_withdrawals
"""
import collections
import json
import sys

import pandas as pd

sys.path.insert(0, ".")
from src.graph.build_withdrawals import build, load_events, match_rows, verify_sources   # noqa: E402
from src.graph.refs import page_identity   # noqa: E402


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")]


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    print("=== synthetic ===")
    ev = {1: [{"withdrawn_on": "2025-11-28", "list_row": 1}, {"withdrawn_on": "2026-07-31", "list_row": 2}],
          2: [{"withdrawn_on": "2025-11-28", "list_row": 3}]}
    rel = {"superseded_id": 2, "superseding_id": 9, "closes_superseded": True, "effective_from": "2020-01-01",
           "date_basis": "assumed_from_issue_date", "closing_date": None}
    one, two, three = build([1, 2, 3], ev, {}, [rel])
    check("two different dates: no single date is chosen", (one["withdrawal_status"], one["withdrawn_on"],
          one["fully_withdrawn_on"]), ("multiple", None, "2026-07-31"))
    check("an assumed replacement date never sets the end", two["cannot_apply_from"], "2025-11-28")
    check("a stated one does", build([2], ev, {}, [{**rel, "closing_date": "2020-01-01"}])[0]["cannot_apply_from"],
          "2020-01-01")
    check("no source, no date", (three["withdrawal_status"], three["withdrawn_on"], three["cannot_apply_from"]),
          ("unknown", None, None))
    check("an amendment is not a replacement",
          build([2], ev, {}, [{**rel, "closes_superseded": False}])[0]["earlier_replacement"], None)


    # Id spaces are not shared (CLAUDE.md s5): the same number on two endpoints
    # is two documents. Doc 456 carried a bank circular this way (C26).
    page = "https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=456"
    rows = [{"doc_id": 456.0, "sno": 1, "url": "https://rbi.org.in/Scripts/NotificationUser.aspx?Id=456&Mode=0"},
            {"doc_id": 456.0, "sno": 2, "url": "https://www.rbi.org.in/Scripts/BS_ViewContent.aspx?Id=456"},
            {"doc_id": 999.0, "sno": 3, "url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=999"}]
    same, other = match_rows(rows, {456: page})
    check("same number, same endpoint: matched whatever the host and letter case", [r["sno"] for r in same], [2])
    check("same number, other endpoint: kept apart, not dropped", [r["sno"] for r in other], [1])
    check("the endpoint is part of the identity",
          (page_identity(rows[0]["url"]) == page_identity(page), page_identity(rows[1]["url"]) == page_identity(page)),
          (False, True))
    check("a url that names no page has no identity", page_identity("https://rbi.org.in/"), None)
    check("two rows without an identity are not the same page",
          [len(x) for x in match_rows([{"doc_id": 5.0, "sno": 1, "url": "x"}], {5: "y"})], [0, 1])

    print("\n=== the real records ===")
    try:
        verify_sources()
        check("both circulars print the date and the sentence", True)
    except ValueError as e:
        check(f"both circulars print the date and the sentence ({e})", False)
    docs, rels = load("data/parsed/documents.jsonl"), load("data/graph/relationships.jsonl")
    saved = load("data/parsed/withdrawals.jsonl")
    check("saved file is what the code builds", build([d["id"] for d in docs], *load_events(docs), rels) == saved)
    check("counts", dict(collections.Counter((r["withdrawal_status"], r["withdrawn_on"]) for r in saved)),
          {("single", "2025-11-28"): 220, ("single", "2026-07-31"): 50, ("multiple", None): 11})
    by_id, urls = {r["document_id"]: r for r in saved}, {d["id"]: d["url"] for d in docs}
    lists = {n: pd.read_csv(f"data/lists/{n}.csv").set_index("sno").url for n in ("withdrawn_dor", "withdrawn_dos")}
    check("every event's list row points at the page we hold", [(r["document_id"], e["list_row"]) for r in saved
          for e in r["events"] if page_identity(lists[e["list"]][e["list_row"]]) != page_identity(urls[r["document_id"]])], [])
    check("456 keeps its own row, and the other circular stays visible as an excluded one",
          ([e["list_row"] for e in by_id[456]["events"]], [e["list_row"] for e in by_id[456]["excluded_list_rows"]],
           by_id[456]["withdrawn_on"]), ([2548], [3449], "2025-11-28"))
    check("no other document has an excluded row", [r["document_id"] for r in saved if r.get("excluded_list_rows")], [456])
    check("9829 keeps both rows and warns about the one with another circular's title",
          ([e["list_row"] for e in by_id[9829]["events"]], [w["list_row"] for w in by_id[9829]["source_warnings"]],
           [r["document_id"] for r in saved if r.get("source_warnings")]), ([577, 635], [635], [9829]))
    late = {n: pd.read_csv(f"data/lists/{n}.csv") for n in ("withdrawn_dor",)}["withdrawn_dor"]
    corpus = {d["id"] for d in docs}
    check("no corpus document is among the 17 rows added after the circular",
          corpus & set(late[late.sno <= 17].doc_id.dropna().astype(int)), set())
    check("nothing was withdrawn before it was issued",
          [d["id"] for d, w in zip(docs, saved) if d["issue_date"] and d["issue_date"] > w["fully_withdrawn_on"]], [])
    check("no withdrawal date was written into a chunk",
          sum(c["effective_to"] is not None for c in load("data/parsed/chunks.jsonl")), 0)

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
