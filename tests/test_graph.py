"""Graph construction and validation, on synthetic relationships.

    ./venv/Scripts/python.exe -m tests.test_graph
"""
import json
import sys

sys.path.insert(0, ".")
from src.graph.build_graph import build_graph, load_graph, replacement_chain, to_json   # noqa: E402
from src.graph.validate import render, validate                                        # noqa: E402

FAILURES = []


def check(label, got, want=True):
    ok = got == want
    print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        FAILURES.append(label)


DOCS = {i: {"id": i, "title": f"doc {i}", "issue_date": f"20{i:02d}-01-01", "status": "withdrawn",
            "is_pdf_shell": False} for i in (1, 2, 3, 4)}
LIVE = {90: {"id": 90, "title": "live", "issue_date": "2025-11-28", "status": "live"}}


def rel(a, b, rtype="replaces", closes=None, **kw):
    closes = rtype == "replaces" if closes is None else closes
    return {"superseded_id": a, "superseded_ref": None, "superseded_key": None, "superseding_id": b,
            "relation_type": rtype, "scope": "whole" if closes else "part", "attribution": "direct",
            "provision": None, "provision_effective_from": None, "all_sources": ["annex_link"], "primary_source": "annex_link",
            "evidence": "quote", "evidence_items": [{"source": "annex_link", "evidence": "quote"}],
            "effective_from": "2020-01-01", "effective_from_status": "stated", "date_basis": "stated",
            "stated_dates": [], "closes_superseded": closes, "closing_date": "2020-01-01" if closes else None,
            "superseded_issued_later": False, "on_official_list": True, "source_disagreement": "", **kw}


def main():
    print("=== construction ===")
    G = build_graph([rel(1, 2), rel(2, 3), rel(1, 4, "amends"), rel(77, 3, "consolidates", closes=False),
                     rel(None, 4, superseded_key="N118", superseded_ref="DFC.118")], DOCS, LIVE)
    check("edge points from the replaced to the replacing document", G.has_edge("doc:1", "doc:2"))
    check("not the other way", G.has_edge("doc:2", "doc:1"), False)
    check("type, evidence and date provenance on the edge",
          [G.edges["doc:1", "doc:2", "replaces"][k] for k in ("relation_type", "date_basis", "evidence_items")],
          ["replaces", "stated", [{"source": "annex_link", "evidence": "quote"}]])
    check("every document is a node, linked or not", "doc:90" in G)
    check("missing document is a marked node", G.nodes["doc:77"]["in_corpus"], False)
    check("reference-only target is a node", G.nodes["ref:N118"]["kind"], "reference")
    check("same pair, two types, two edges", build_graph(
        [rel(1, 2), rel(1, 2, "amends")], DOCS, LIVE).number_of_edges("doc:1", "doc:2"), 2)
    check("the chain follows replacements only", replacement_chain(G, "doc:1"), ["doc:1", "doc:2", "doc:3"])
    check("an amended document is not replaced",
          replacement_chain(build_graph([rel(1, 2, "amends")], DOCS, LIVE), "doc:1"), ["doc:1"])
    check("a partial replacement does not extend the chain",
          replacement_chain(build_graph([rel(1, 2, closes=False)], DOCS, LIVE), "doc:1"), ["doc:1"])
    check("a cycle does not hang the walk",
          len(replacement_chain(build_graph([rel(1, 2), rel(2, 1)], DOCS, LIVE), "doc:1")), 2)
    H = load_graph(json.loads(json.dumps(to_json(G))))
    check("survives saving", (set(H.nodes), sorted(H.edges(keys=True))), (set(G.nodes), sorted(G.edges(keys=True))))

    print("\n=== validation: errors ===")
    def errs(*rs):
        return sorted({e["kind"] for e in validate(list(rs), DOCS, LIVE)["errors"]})
    check("clean set", errs(rel(1, 2)), [])
    check("duplicate", errs(rel(1, 2), rel(1, 2)), ["duplicate"])
    check("self-loop", errs(rel(1, 1)), ["self_loop"])
    check("replacing document not in the corpus", errs(rel(1, 55)), ["unknown_superseding_document"])
    check("unknown type", errs(rel(1, 2, "supersedes", closes=False)), ["bad_relation_type"])
    check("no evidence", errs(rel(1, 2, evidence_items=[], evidence="")), ["no_evidence"])
    check("no target at all", errs(rel(None, 2)), ["no_target"])
    check("assumed date used as a closing date",
          errs(rel(1, 2, date_basis="assumed_from_issue_date")), ["unestablished_closing_date"])
    check("amendment closing a document", errs(rel(1, 2, "amends", closes=True)), ["partial_change_closes_document"])
    check("invalid relationships stay out of the graph",
          build_graph([rel(1, 1), rel(1, 55), rel(1, 2), rel(1, 2)], DOCS, LIVE).number_of_edges(), 1)

    print("\n=== validation: cycles and gaps are explained, not just counted ===")
    c = validate([rel(1, 2), rel(2, 1)], DOCS, LIVE)["cycles"]
    check("a replacement cycle is a data problem", [x["verdict"] for x in c], ["data_problem"])
    c = validate([rel(1, 2), rel(2, 1, "consolidates", closes=False)], DOCS, LIVE)["cycles"]
    check("a cycle through a consolidation can be legitimate", [x["verdict"] for x in c], ["possibly_legitimate"])
    check("no cycles in a chain", validate([rel(1, 2), rel(2, 3)], DOCS, LIVE)["cycles"], [])
    v = validate([rel(77, 2), rel(None, 2, superseded_key="N118", superseded_ref="DFC.118")], DOCS, LIVE)
    check("missing ids listed", v["missing_ids"], [77])
    check("unresolved references listed", v["unresolved_references"], ["DFC.118"])
    v = validate([rel(None, b, superseded_key="N118", superseded_ref=s) for b, s in ((2, "DFC.118/98"), (3, "DFC.118-98"))],
                 DOCS, LIVE)
    check("one instrument, two spellings, one line", len(v["unresolved_references"]), 1)
    v = validate([rel(1, 2), rel(1, 3)], DOCS, LIVE)
    check("two direct replacements of one document flagged", [x["superseded"] for x in v["multiple_replacements"]],
          ["doc:1"])
    check("links to live documents counted", validate([rel(1, 2)], DOCS, LIVE)["reaching_live"], 0)

    print("\n=== report ===")
    text = render(validate([rel(1, 2), rel(2, 1), rel(77, 3, "consolidates", closes=False)], DOCS, LIVE))
    for want in ("| `replaces` | 2 |", "| `consolidates` | 1 |", "| `stated` | 3 |", "data_problem", "77"):
        check(f"mentions {want!r}", want in text)

    print("\n=== the saved graph is the graph of the saved relationships ===")
    from src.graph.build_graph import load_corpus
    rels, docs, live = load_corpus()
    G = build_graph(rels, docs, live)
    check("saved graph current", json.load(open("data/graph/supersession.json", encoding="utf-8")) == to_json(G))
    report = validate(rels, docs, live)
    check("no validation errors", report["errors"], [])
    check("no edge lost", G.number_of_edges(), len(rels))
    check("report current", open("data/graph/validation_report.md", encoding="utf-8").read() == render(report))

    print("\nPASS" if not FAILURES else f"\nFAIL ({len(FAILURES)})")
    return not FAILURES


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
