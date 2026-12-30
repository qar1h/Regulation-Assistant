"""Build the relationship graph with networkx (data/graph/supersession.json).

An edge A -> B means B acted on A; `relation_type` says how. Only edges with
`closes_superseded` mean that B took A's place, and only those are followed by
`replacement_chain`.

A document with no outgoing edge is NOT thereby in force: every document in the
281 is withdrawn, and for most of them RBI never says what replaced it. Read
the node's `status`.

Nothing here writes to the chunks. A document-level relationship is not a
clause-level end date (findings.md F11).

No graph database. It would add a dependency with nothing to show for it.

    python -m src.graph.build_graph
"""
import json
import pathlib

import networkx as nx

from .validate import ends, node_id, render, split_valid, validate

RELS = pathlib.Path("data/graph/relationships.jsonl")
DOCS = pathlib.Path("data/parsed/documents.jsonl")
LIVE = pathlib.Path("data/parsed/live_documents.jsonl")
OUT = pathlib.Path("data/graph/supersession.json")
REPORT = pathlib.Path("data/graph/validation_report.md")

EDGE_FIELDS = (
    "relation_type", "scope", "provision", "provision_effective_from", "attribution", "closes_superseded", "closing_date",
    "effective_from", "effective_from_status", "date_basis", "stated_dates", "superseded_issued_later",
    "all_sources", "evidence_items", "on_official_list", "source_disagreement",
)


def load_corpus():
    rels, docs, live = ([json.loads(l) for l in p.open(encoding="utf-8")] for p in (RELS, DOCS, LIVE))
    return rels, {d["id"]: d for d in docs}, {d["id"]: d for d in live}


def build_graph(relationships, docs, live):
    """Every document is a node, linked or not. Invalid records are left out;
    `validate` reports them."""
    G = nx.MultiDiGraph()
    for d in (*docs.values(), *live.values()):
        G.add_node(node_id(d["id"], None), kind="document", in_corpus=True, doc_id=d["id"],
                   title=d["title"], issue_date=d["issue_date"], status=d["status"])
    for r in split_valid(relationships, docs)[0]:
        a, b = ends(r)
        if a not in G:
            G.add_node(a, kind="document" if r["superseded_id"] is not None else "reference",
                       in_corpus=False, doc_id=r["superseded_id"], title=r.get("superseded_title"),
                       issue_date=None, status=None, reference=r["superseded_ref"])
        G.add_edge(a, b, key=r["relation_type"], **{k: r[k] for k in EDGE_FIELDS})
    return G


def replacement_chain(G, node):
    """The node and what replaced it, in order. Stops where the record stops, or
    where it forks: with two direct replacements there is no single next step."""
    chain = [node]
    while True:
        nxt = {b for _, b, d in G.out_edges(chain[-1], data=True) if d["closes_superseded"]}
        if len(nxt) != 1 or nxt & set(chain):
            return chain
        chain += nxt


def to_json(G):
    return json.loads(json.dumps(nx.node_link_data(G, edges="edges")))


def load_graph(data):
    return nx.node_link_graph(data, edges="edges")


def main():
    rels, docs, live = load_corpus()
    G, report = build_graph(rels, docs, live), validate(rels, docs, live)
    OUT.write_text(json.dumps(to_json(G), ensure_ascii=False, indent=1), encoding="utf-8")
    REPORT.write_text(render(report), encoding="utf-8")
    print(f"wrote {OUT}: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")
    print(f"wrote {REPORT}: {len(report['errors'])} errors, {len(report['cycles'])} cycles")
    return not report["errors"]


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
