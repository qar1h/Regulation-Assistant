"""Consolidate candidate edges into relationship records.

One record per (affected document, acting document, relation_type). The type is
what RBI's own words say, and the types are not interchangeable
(corrections.md C18):

    replaces             the earlier instrument is superseded or repealed
    partially_withdraws  one provision of it is
    amends               its text is changed; it stays in force
    consolidates         a Master Circular lists it as a source

`closes_superseded` is the only field that may end a document's validity. It
needs a direct statement that the WHOLE earlier instrument is replaced.
`closing_date` additionally needs a date the source states.

The withdrawal list is NOT ground truth. It is one of four imperfect sources,
so where sources disagree both sides are kept and the record is flagged in
`source_disagreement`:

    ""                         the available sources agree
    absent_from_official_list  the list does not contain this circular. Usually
                               a gap in the official record, not a bad edge
    link_and_reference_differ  the hyperlink opens one document and the
                               reference printed on it belongs to another
    conflicting_replacement    two documents each directly replace all of it

    python -m src.graph.build_relationships
"""
import json
import pathlib
import re
from collections import defaultdict

import pandas as pd

from ..parse.build_commencement import CONSOLIDATION
from ..parse.build_documents import load_targets
from .refs import OfficialList, instrument_key

EDGES = pathlib.Path("data/graph/candidate_edges.jsonl")
REVIEWED = pathlib.Path("data/graph/reviewed_relationships.jsonl")
DOCS = pathlib.Path("data/parsed/documents.jsonl")
COM = pathlib.Path("data/parsed/commencement.jsonl")
OUT = pathlib.Path("data/graph/relationships.jsonl")

SOURCE_RANK = {"annex_link": 1, "banner_link": 2, "annex_row": 3, "prose_reviewed": 4, "prose": 5}

# How the relationship's date is known, from Phase 1's effective_date_status.
DATE_BASIS = {
    "stated": "stated",
    "assumed_issue_date": "assumed_from_issue_date",
    "restated": "inherited_from_older_instrument",
    "publication_date_unknown": "publication_date_unavailable",
    "multiple": "multiple_stated",
    "issue_date_unknown": "unknown",
    "unparsed_clause": "unknown",
}


def effective_fields(sup, com):
    """When the superseding document took effect, and how we know.

    `effective_from` used to be the issue date under another name. Both are now
    recorded, plus whether the effective date is ESTABLISHED by the source or
    is only our issue-date default (see src/parse/commencement.py for the
    statuses). Nothing downstream should treat an unestablished date as fact.
    """
    return {
        "superseding_issue_date": sup.get("issue_date"),
        "effective_from": com.get("default_effective_from"),
        "effective_from_status": com.get("effective_date_status"),
        "effective_date_established": com.get("effective_date_status") == "stated",
        "stated_dates": com.get("stated_dates") or [],
        "provision_overrides": com.get("overrides") or [],
        "commencement_complex": bool(com.get("commencement_complex")),
    }


def load_reviewed(rows, docs):
    """Relationships read by hand, as candidate edges.

    For sentences that name their target by title, which no pattern resolves
    safely. Each must quote its page: a quote that is not there is an error.

    `provision_effective_from` is the start date of the one provision a record
    is about, where that differs from the document's own (709 is dated June
    2002; the definition it changes applies from 31 March 2003). It needs its
    own quotation.
    """
    def flat(s):
        return re.sub(r"\s+", " ", s)
    out = []
    for r in rows:
        if r.get("provision_effective_from") and not r.get("provision_effective_quote"):
            raise ValueError(f"provision date without a quotation in {r['superseding_id']}")
        for quote in filter(None, (r["quote"], r.get("provision_effective_quote"))):
            if flat(quote) not in flat(docs[r["superseding_id"]]["text"]):
                raise ValueError(f"quote not found in {r['superseding_id']}: {quote[:80]}")
        out.append({
            "source": "prose_reviewed", "resolved": True,
            "superseded_id": r["superseded_id"], "superseding_id": r["superseding_id"],
            "relation_type": r["relation_type"], "scope": r["scope"],
            "target_ref": r["superseded_ref"], "target_title": r["superseded_title"],
            "provision": r["provision"], "evidence": r["quote"],
            "identified_by": r["identified_by"],
            "provision_effective_from": r.get("provision_effective_from"),
            "provision_effective_quote": r.get("provision_effective_quote"),
        })
    return out


def _jsonl(path):
    return [json.loads(l) for l in path.open(encoding="utf-8")]


def load_inputs():
    docs = {d["id"]: d for d in _jsonl(DOCS)}
    return {
        "edges": _jsonl(EDGES) + load_reviewed(_jsonl(REVIEWED), docs),
        "docs": docs,
        "coms": {c["doc_id"]: c for c in _jsonl(COM)},
        "titles": {int(i): str(t["title"] or "") for i, t in load_targets().items()},
        "official": OfficialList.load(),
    }


def _reprinted(e, titles):
    """A Master Circular prints older Directions in full, including their "in
    supersession of ...". That sentence is the older instrument speaking."""
    return (e["source"] == "prose" and e.get("phrase") != "previous_guidelines"
            and bool(CONSOLIDATION.search(titles.get(e["superseding_id"], ""))))


def _unique(values):
    return list(dict.fromkeys(v for v in values if v))


def build(edges, docs, coms, titles, official):
    """Candidate edges -> relationship records. Pure: reads and writes nothing."""
    edges = [e for e in edges if e.get("resolved") and e.get("relation_type")]
    reviewed_ids = {instrument_key(e["target_ref"]): e["superseded_id"] for e in edges
                    if e["source"] == "prose_reviewed" and e["superseded_id"] and e["target_ref"]}

    def identify(e):
        """(document id or None, where the id came from, identity for grouping)."""
        ref = e.get("target_ref")
        key = instrument_key(ref)
        if e.get("superseded_id") is not None:
            how = "reviewed" if e["source"] == "prose_reviewed" else "hyperlink"
            return e["superseded_id"], how, ("id", e["superseded_id"])
        if key in reviewed_ids:
            return reviewed_ids[key], "reviewed", ("id", reviewed_ids[key])
        listed = official.resolve(ref, e.get("target_date"))
        if listed is not None:
            return listed, "official_list", ("id", listed)
        return None, None, ("ref", key or ref or e.get("target_title"))

    groups, candidates = {}, defaultdict(set)
    for e in edges:
        doc_id, how, ident = identify(e)
        groups.setdefault((ident, e["superseding_id"], e["relation_type"]), []).append((e, doc_id, how))
        candidates[ident].add(e["superseding_id"])

    out, direct_replacements = [], defaultdict(set)
    for (ident, by, rtype), group in groups.items():
        group.sort(key=lambda g: SOURCE_RANK[g[0]["source"]])
        best, doc_id, how = group[0]
        items = [g[0] for g in group]
        refs = _unique(e.get("target_ref") for e in items)
        scopes = {e["scope"] for e in items}
        scope = next(s for s in ("whole", "part", "unspecified") if s in scopes)
        direct = not all(_reprinted(e, titles) for e in items)
        sup, com = docs.get(by, {}), coms.get(by, {})
        eff = effective_fields(sup, com)

        issued = (docs.get(doc_id) or {}).get("issue_date")
        later = bool(issued and eff["superseding_issue_date"]
                     and issued > eff["superseding_issue_date"])
        if later:
            basis = "unknown"      # the page was updated to absorb a newer circular
        elif not direct:
            basis = "inherited_from_older_instrument"
        else:
            basis = DATE_BASIS[eff["effective_from_status"]]

        # A page id is trusted only if the reference printed on the link does
        # not belong to a different document on the official list.
        named = {official.resolve(e.get("target_ref"), e.get("target_date"))
                 for e in items} - {None, doc_id} if how == "hyperlink" else set()
        named = min(named) if named else None

        closes = (rtype == "replaces" and scope == "whole" and direct
                  and not later and named is None)
        listed = next((m for e in items if (m := official.match(
            doc_id, e.get("target_ref"), e.get("target_date")))), "")
        out.append({
            "superseded_id": doc_id,
            "superseded_id_source": how,
            "superseded_ref": best.get("target_ref"),
            "superseded_refs": refs,
            "superseded_key": instrument_key(best.get("target_ref")) or (None if doc_id else ident[1]),
            "superseded_title": next((e["target_title"] for e in items if e.get("target_title")), None),
            "superseding_id": by,
            "superseding_ref": sup.get("rbi_ref") or sup.get("dept_ref"),
            "relation_type": rtype,
            "scope": scope,
            "provision": next((e["provision"] for e in items if e.get("provision")), None),
            "provision_effective_from": next((e["provision_effective_from"] for e in items
                                              if e.get("provision_effective_from")), None),
            "attribution": "direct" if direct else "reprinted",
            **eff,
            "date_basis": basis,
            "superseded_issued_later": later,
            "closes_superseded": closes,
            "closing_date": eff["effective_from"] if closes and basis == "stated" else None,
            "era": sup.get("era", ""),
            "primary_source": best["source"],
            "all_sources": sorted({e["source"] for e in items}),
            "signal_type": best.get("signal_type"),
            "phrase": best.get("phrase"),
            "on_official_list": bool(listed),
            "official_list_match": listed,
            "reference_names_id": named,
            "source_disagreement": ("link_and_reference_differ" if named is not None
                                    else "" if listed else "absent_from_official_list"),
            "n_superseding_candidates": len(candidates[ident]),
            "superseding_candidates": sorted(candidates[ident]),
            "evidence": best["evidence"][:240],
            "evidence_items": [{k: e[k] for k in ("source", "evidence", "phrase", "heading", "target_ref",
                                                  "target_date", "target_url", "identified_by",
                                                  "provision_effective_quote") if e.get(k)}
                               for e in items],
        })
        if closes:
            direct_replacements[ident].add(by)
        out[-1]["_ident"] = ident

    for r in out:
        ident = r.pop("_ident")
        if r["closes_superseded"] and len(direct_replacements[ident]) > 1:
            r["source_disagreement"] = "conflicting_replacement"
    return out


def main():
    out = build(**load_inputs())
    with OUT.open("w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    d = pd.DataFrame(out)
    print(f"wrote {OUT} ({len(d)} relationships)")
    for cols in (["relation_type", "scope", "attribution"], ["primary_source"], ["date_basis"],
                 ["source_disagreement"], ["closes_superseded", "date_basis"]):
        print(f"\n=== {' x '.join(cols)} ===")
        print(d.groupby(cols, dropna=False).size().to_string())


if __name__ == "__main__":
    main()
