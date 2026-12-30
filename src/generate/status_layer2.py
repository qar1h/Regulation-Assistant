"""S9: the status layer with passages that are limited in time and stay eligible (`STATUS_LAYER2_VERSION`).

    layer = build(bundle, known=E3.registries(), names=RN.catalogue(), text_of=..., qualified=E3.qualified())
    problems = check(layer, bundle, known, qualified=...)

`status_layer` (frozen) builds the layer. A confirmed end is its business and stays so. This adds a row to `temporary` for each cited
passage that holds a **qualified** provision, when its validity is not settled for the piece of the period that it was supplied for:

| `state` | meaning | what follows |
|---|---|---|
| `validity_unresolved` | limited in time, and no enforceable end is established | a statement that rests on it gets a condition, and the answer is partial |
| `own_end_passed` | its own words end it before or within the time asked about | the same |

A passage in its settled period gets no row. Neither state decides eligibility, and neither says that a rule expired. `steps` keeps each
dated action with its own standing, quotation and source; `supporting_sources` names the pages that were used only as evidence of a date,
with address and hash. They are not citations.

One addition to a row of the frozen layer: where the last day of an ended provision was worked out from a financial year, its text says so.
"""
import copy
from datetime import date

from src.generate import evidence_v3 as E3
from src.generate import status_layer as ST6
from src.parse.build_temporary_validity_v2 import standing

STATUS_LAYER2_VERSION = "s9-status-layer-2"
OPEN_STATES = ("validity_unresolved", "own_end_passed")
_FY = "computed_from_a_stated_financial_year"
_LISTS = ("temporary", "drafts", "scope_notes")
empty, day = ST6.empty, ST6.day


def _period(bundle, segment_id):
    s = next(s for s in bundle["segments"] if s["segment_id"] == segment_id)
    return date.fromisoformat(s["first"]), date.fromisoformat(s["last"])


def _held(bundle, qualified):
    """[(card, citation, row, how it stands)] of every cited passage with a provision whose validity is not settled there."""
    out = []
    for c in bundle["cards"]:
        for ci in c["citations"]:
            for r in qualified.values():
                if r["chunk_id"] == ci["chunk_id"] and ST6._holds(c, ci, r):
                    s = standing(r, *_period(bundle, c["segment_id"]))
                    if s["state"] in OPEN_STATES:
                        out.append((c, ci, r, s))
    return out


def _row(r, s, names, ci):
    q, d = r["qualification"], r["document_id"]
    return {"row_id": r["row_id"], "document_id": d, "state": s["state"], "part_of_the_passage": r["scope"] != "chunk", "commencement": ST6._commencement(ci["units"]), "last_day": None,
            "end_state": r["end_state"], "date_basis": r["date_basis"], "end_stated_in": None, "end_reference": None, "stated_period": None, "extensions": [], "evidence": r["evidence"],
            "text": f"{ST6._name(names, d)}: {s['text']}", "condition": s["text"], "marked_text": r["text"], "kind": q["kind"], "certainty": q["certainty"], "settled_through": q["settled_through"], "steps": s["steps"],
            "continues": q.get("continues", []), "annual": q.get("annual", []), "supporting_sources": r["supporting_sources"], "citation_ids": [], "record_ids": [], "segment_ids": []}


def _rows(bundle, qualified, names):
    rows = {}
    for c, ci, r, s in _held(bundle, qualified):
        key = (r["row_id"], s["text"], tuple(x["standing"] for x in s["steps"]))
        x = rows.setdefault(key, _row(r, s, names, ci))
        for k, v in (("citation_ids", ci["citation_id"]), ("segment_ids", c["segment_id"])):
            if v not in x[k]:
                x[k].append(v)
    return list(rows.values())


def _told(layer, known):
    """The layer without the rows of this module, as the frozen checker expects it."""
    base = {k: [x for x in layer[k] if k != "temporary" or x["state"] not in OPEN_STATES] for k in _LISTS}
    return {"status_layer_version": ST6.STATUS_LAYER_VERSION, "evidence_layer": layer["evidence_layer"], **base, "sha256": ST6._digest(base)}


def build(bundle, known, names, text_of=None, qualified=None):
    base = copy.deepcopy(ST6.build(bundle, known, names, text_of))
    for x in base["temporary"]:
        p = x["stated_period"] or {}
        if p.get("basis") == _FY:
            x["text"] += f" The source names the financial year {p['last_financial_year']}; the day is worked out from it."
    body = {"temporary": base["temporary"] + _rows(bundle, E3.qualified() if qualified is None else qualified, names), "drafts": base["drafts"], "scope_notes": base["scope_notes"]}
    return {"status_layer_version": STATUS_LAYER2_VERSION, "evidence_layer": base["evidence_layer"], **body, "sha256": ST6._digest(body)}


def check(layer, bundle, known, qualified=None):
    """Problems, as text. From the register and the bundle to the layer."""
    qualified = E3.qualified() if qualified is None else qualified
    bad = [] if ST6._digest({k: layer[k] for k in _LISTS}) == layer["sha256"] else ["the digest is of other contents"]
    bad += ST6.check(_told(layer, known), bundle, known)
    want = {(ci["citation_id"], r["row_id"]): s for _, ci, r, s in _held(bundle, qualified)}
    got = {}
    for x in layer["temporary"]:
        if x["row_id"] not in qualified:
            if x["state"] in OPEN_STATES:
                bad.append(f"{x['row_id']} is told as open, and the register does not say so")
            continue
        if x["state"] not in OPEN_STATES or x["last_day"] is not None or x["record_ids"] or not x["citation_ids"]:
            bad.append(f"{x['row_id']}: a qualified passage is told as {x['state']}")
            continue
        for c in x["citation_ids"]:
            got[c, x["row_id"]] = x
    for k in sorted(set(want) ^ set(got)):
        bad.append(f"{k[0]}: {k[1]} is {'not told' if k in want else 'told without a reason'}")
    for k in set(want) & set(got):
        s, x = want[k], got[k]
        if (x["state"], x["condition"], [(a["last_day"], a["standing"], a["source_id"]) for a in x["steps"]]) != (s["state"], s["text"], [(a["last_day"], a["standing"], a["source_id"]) for a in s["steps"]]):
            bad.append(f"{k[0]}: {k[1]} is not told as the register has it")
        if x["supporting_sources"] != qualified[k[1]]["supporting_sources"]:
            bad.append(f"{k[0]}: {k[1]} names other supporting pages")
    cited = {ci["document_id"] for c in bundle["cards"] for ci in c["citations"]}
    pages = {int("".join(ch for ch in s["url"].rsplit("=", 1)[-1] if ch.isdigit()) or 0) for x in layer["temporary"] for s in x.get("supporting_sources", []) if "Mode" not in s["url"]}
    if cited & pages:
        bad.append("a supporting page is cited")
    return bad
