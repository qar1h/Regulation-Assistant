"""S8-B: title, references and issue date of documents that only records name (`RECORD_NAMES_VERSION`).

    N = names(gi, catalogue())      # {"names": {"5845": {"state": "held", "title": ..., ...}}}

A relationship, withdrawal or exclusion record carries a page number and nothing else, so B09's model
could not say which circular 5845 is. This adds the name, copied from the parsed documents. It is
identification only: a title never shows whom a rule applies to, whether it applied on a date, or
what replaced what. Nothing here reads a title for meaning.

| `state` | meaning |
|---|---|
| `held` | the number is a page of our corpus |
| `identity_not_verified` | the only mention is a link to a different page with the same number (C63), so our page's name would name the wrong document |
| `not_held` | no such page in the corpus |

Documents that a citation already describes are left out: their names are on the `document` row.
"""
import json
from pathlib import Path

RECORD_NAMES_VERSION = "s8-record-names-1"
ROOT = Path(__file__).resolve().parents[2]
FIELDS = ("title", "rbi_ref", "dept_ref", "issue_date")


def catalogue(root=ROOT):
    out = {}
    for f in ("documents", "live_documents"):
        for x in (Path(root) / "data" / "parsed" / f"{f}.jsonl").read_text(encoding="utf-8").splitlines():
            if x.strip():
                d = json.loads(x)
                out[d["id"]] = {k: d[k] for k in FIELDS}
    return out


def wanted(gi):
    """{document id: may our page's name be used?} for every document that only records name."""
    ids = {d: True for d in gi["task"]["named_documents"]}
    for r in gi["records"]:
        if "identities" in r:
            i = r["identities"]
            ids[i["superseding"]] = True
            ids[i["superseded"]] = ids.get(i["superseded"], False) or i["superseded_identity"] == "link_matches_document"
        else:
            ids[r["document_id"]] = True
    cited = {s["document_id"] for e in gi["evidence"] for s in e["sources"]}
    return {d: ok for d, ok in sorted((k, v) for k, v in ids.items() if k is not None) if d not in cited}


def names(gi, cat):
    out = {}
    for d, ok in wanted(gi).items():
        state = "identity_not_verified" if not ok else "held" if d in cat else "not_held"
        out[str(d)] = {"state": state, **{k: cat[d][k] if state == "held" else None for k in FIELDS}}
    return {"record_names_version": RECORD_NAMES_VERSION, "names": out}
