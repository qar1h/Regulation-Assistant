"""Check the relationships and explain what is wrong, missing or uncertain.

`errors` must be empty: those records contradict themselves or the corpus and
are left out of the graph. Everything else is a finding to read, not a failure.

    python -m src.graph.build_graph      (writes data/graph/validation_report.md)
"""
from collections import Counter, defaultdict

import networkx as nx

RELATION_TYPES = ("replaces", "partially_withdraws", "amends", "consolidates")


def node_id(doc_id, key):
    return f"doc:{doc_id}" if doc_id is not None else f"ref:{key}"


def ends(r):
    """(affected node, acting node)"""
    return node_id(r["superseded_id"], r["superseded_key"]), node_id(r["superseding_id"], None)


def check(r, docs):
    """What is wrong with one record, as (kind, detail) pairs."""
    if r["superseded_id"] is None and not r["superseded_key"]:
        yield "no_target", "names neither a document nor a reference"
    if r["superseding_id"] not in docs:
        yield "unknown_superseding_document", f"{r['superseding_id']} is not in the corpus"
    if r["superseded_id"] == r["superseding_id"]:
        yield "self_loop", "a document cannot act on itself"
    if r["relation_type"] not in RELATION_TYPES:
        yield "bad_relation_type", repr(r["relation_type"])
    if not r["evidence_items"]:
        yield "no_evidence", "nothing quoted"
    if r["closing_date"] and r["date_basis"] != "stated":
        yield "unestablished_closing_date", r["date_basis"]
    if r["closes_superseded"] and (r["relation_type"], r["scope"]) != ("replaces", "whole"):
        yield "partial_change_closes_document", f"{r['relation_type']}/{r['scope']}"


def split_valid(relationships, docs):
    """(records fit for the graph, errors)"""
    good, errors, seen = [], [], set()
    for r in relationships:
        found = list(check(r, docs))
        key = (*ends(r), r["relation_type"])
        if key in seen:
            found.append(("duplicate", "same pair and type as an earlier record"))
        seen.add(key)
        errors += [{"kind": k, "detail": d, "edge": key} for k, d in found]
        if not found:
            good.append(r)
    return good, errors


def find_cycles(relationships):
    G = nx.DiGraph()
    types = defaultdict(set)
    for r in relationships:
        a, b = ends(r)
        G.add_edge(a, b)
        types[a, b].add("closes" if r["closes_superseded"] else r["relation_type"])
    out = []
    for comp in nx.strongly_connected_components(G):
        if len(comp) < 2:
            continue
        inside = {e: sorted(types[e]) for e in G.subgraph(comp).edges}
        closing = nx.DiGraph([e for e, t in inside.items() if "closes" in t])
        bad = not nx.is_directed_acyclic_graph(closing)
        out.append({
            "nodes": sorted(comp),
            "edges": sorted((a, b, t) for (a, b), t in inside.items()),
            "verdict": "data_problem" if bad else "possibly_legitimate",
            "why": ("each document wholly replaces the next, which cannot be true" if bad else
                    "it needs an amendment or consolidation; RBI updates pages in place, so a circular "
                    "can be listed by a document older than itself"),
        })
    return sorted(out, key=lambda c: c["nodes"])


def validate(relationships, docs, live):
    good, errors = split_valid(relationships, docs)
    known = set(docs) | set(live)
    replaced_by = defaultdict(set)
    for r in good:
        if r["closes_superseded"]:
            replaced_by[ends(r)[0]].add(r["superseding_id"])
    return {
        "n": len(relationships),
        "errors": errors,
        "by_type": Counter(r["relation_type"] for r in good),
        "by_scope": Counter((r["relation_type"], r["scope"], r["attribution"]) for r in good),
        "by_sources": Counter(" + ".join(r["all_sources"]) for r in good),
        "by_date_basis": Counter(r["date_basis"] for r in good),
        "closing_by_basis": Counter(r["date_basis"] for r in good if r["closes_superseded"]),
        "disagreements": Counter(r["source_disagreement"] or "none" for r in good),
        "link_conflicts": [r for r in good if r["source_disagreement"] == "link_and_reference_differ"],
        "cycles": find_cycles(good),
        "issued_later": [r for r in good if r["superseded_issued_later"]],
        "multiple_replacements": [{"superseded": k, "by": sorted(v)}
                                  for k, v in sorted(replaced_by.items()) if len(v) > 1],
        "missing_ids": sorted({r["superseded_id"] for r in good
                               if r["superseded_id"] is not None and r["superseded_id"] not in known}),
        # one line per instrument, whichever way it was spelled first
        "unresolved_references": sorted({r["superseded_key"]: r["superseded_ref"] or r["superseded_key"]
                                         for r in good[::-1] if r["superseded_id"] is None}.values()),
        "reaching_live": sum(r["superseding_id"] in live for r in good),
        "closable": sorted({r["superseded_id"] for r in good
                            if r["closing_date"] and r["superseded_id"] in docs}),
    }


def _table(head, rows):
    return [f"| {' | '.join(head)} |", "|" + "---|" * len(head),
            *(f"| {' | '.join(str(c) for c in r)} |" for r in rows), ""]


def _counts(name, counter):
    return _table([name, "relationships"], [(f"`{k}`", v) for k, v in counter.most_common()])


def render(v):
    """The validation report, as markdown. No dates or timings: same data, same file."""
    out = ["# Relationship validation report", "",
           "Generated by `python -m src.graph.build_graph`. Do not edit by hand.", "",
           f"**{v['n']} relationships, {len(v['errors'])} errors.**", ""]
    if v["errors"]:
        out += _table(["error", "from", "to", "detail"],
                      [(e["kind"], *e["edge"][:2], e["detail"]) for e in v["errors"]])
    out += ["## What the relationships say", "", *_counts("type", v["by_type"]),
            *_table(["type", "scope", "whose statement", "relationships"],
                    [(*k, n) for k, n in sorted(v["by_scope"].items())]),
            "Only `replaces` / `whole` / `direct` can end a document's validity.", "",
            "## Evidence", "", *_counts("sources", v["by_sources"]),
            "## Agreement with the official withdrawal list", "",
            "The list can confirm that a circular was withdrawn. It never says what replaced it, "
            "so agreement is not precision.", "", *_counts("disagreement", v["disagreements"])]
    if v["link_conflicts"]:
        out += ["The hyperlink opens one document; the reference printed on it belongs to another. "
                "Both are kept and neither is used to end a document's validity.", ""]
        out += _table(["acting document", "link opens", "reference printed", "list gives that reference as"],
                      [(r["superseding_id"], r["superseded_id"], ", ".join(r["superseded_refs"]),
                        r["reference_names_id"]) for r in v["link_conflicts"]])
    out += ["## How each date is known", "", *_counts("basis", v["by_date_basis"]),
            "Among the relationships that end a document's validity:", "",
            *_counts("basis", v["closing_by_basis"]),
            f"Corpus documents with a source-stated closing date: "
            f"{', '.join(map(str, v['closable'])) or 'none'}.", "",
            "## Cycles", ""]
    out += (_table(["documents", "verdict", "why"],
                   [(", ".join(c["nodes"]), c["verdict"], c["why"]) for c in v["cycles"]])
            if v["cycles"] else ["None.", ""])
    out += ["## Documents listed by an older document", "",
            f"{len(v['issued_later'])} relationships. These Master Circular pages were updated after issue "
            "to absorb newer circulars, so the date of absorption is unknown.", ""]
    if v["issued_later"]:
        out += _table(["older acting document", "newer circular"],
                      [(r["superseding_id"], r["superseded_id"]) for r in v["issued_later"]])
    out += ["## Documents directly replaced more than once", ""]
    out += (_table(["document", "replaced by"],
                   [(m["superseded"], ", ".join(map(str, m["by"]))) for m in v["multiple_replacements"]])
            if v["multiple_replacements"] else ["None.", ""])
    out += ["## Missing documents", "",
            f"{len(v['missing_ids'])} document ids are named by a relationship but are not in the corpus: "
            f"{', '.join(map(str, v['missing_ids'])) or 'none'}.", "",
            f"{len(v['unresolved_references'])} references could not be tied to any document id:", "",
            *(f"- `{x}`" for x in v["unresolved_references"]), "",
            "## Withdrawn to live", "",
            f"{v['reaching_live']} relationships end in a live Master Direction (findings.md F8).", ""]
    return "\n".join(out)
