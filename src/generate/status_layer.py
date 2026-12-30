"""S8-C: what the registers know about the passages of one evidence bundle (`STATUS_LAYER_VERSION`; C91, C92).

    layer = build(bundle, known=E2.registries(), names=RN.catalogue())
    problems = check(layer, bundle, known)

`s8-generation-input-2` is a frozen contract and refuses a field that it does not know. So the facts of revision 2 that it has no
place for travel beside it, in one object with a digest of its own. `model_view6` writes a note from it, `answer_build6` the lines
that a reader sees. **The change to the input contract is this object and nothing else**; the generation input is as it was.

| list | one row for | carries |
|---|---|---|
| `temporary` | a temporary provision that is cited, or that the search left out because it had ended | state, first and last day with their basis, the circular that states the end, extensions and evidence with quotations, citation or record ids |
| `drafts` | a draft for comments, or a document of unsettled status, that the question touched | label, title, the source's words, record ids. Never its rule text |
| `scope_notes` | a reviewed note on a cited passage | the note, its quotations, citation ids; `establishes_scope` is always False |

**States of a temporary provision:** `in_its_period` (it may support the rule of that period), `ended`, `end_not_established` (its last
stated day has passed and nothing says whether it went on), `no_end_in_source`.

A draft or an ended provision was found by the words of the question or by its number (`found_by`). One shared word is enough for the
search, so `bears_on_the_question` says whether it was named, or its text has more than half of the subject words. The rest stays in the
layer and is not told to the reader. Without `text_of` nothing is left out.

Everything here is copied from the registers and the bundle. No model text is read, and nothing is decided about which
passages may support a rule: that is `validity` and `evidence_v2`. `scope_records` (stated, excluded, unsettled) and the warnings on
source quality stay where they were, in the scope labels and the generation input.
"""
import hashlib
import json
from datetime import date

from src.generate import claim_check2 as C2
from src.retrieve.query_refs import extract_institutions

STATUS_LAYER_VERSION = "s8c-status-layer-1"
ENDED = {"temporary_period_ended": "ended", "temporary_end_not_established": "end_not_established"}
STATES = ("in_its_period", "ended", "end_not_established", "no_end_in_source")


def day(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def _name(names, d):
    n = names.get(d) or {}
    ref = n.get("rbi_ref") or n.get("dept_ref") or n.get("title")
    return f"{ref} (circular {d})" if ref else f"circular {d}"


def _commencement(units):
    """The first day of the cited provision, and whether the source states it."""
    u = next((u for u in units or [] if u["window_end"] and str(u["window_end"]["reason"]).startswith("temporary")), None) or next(iter(units or []), None)
    return {"date": u["effective_from"], "basis": u["effective_from_status"], "established": bool(u["established"])} if u else {"date": None, "basis": None, "established": False}


def _row(r, state, names, commencement, document_id):
    part = r["scope"] != "chunk"
    who = _name(names, document_id)
    text = (f"One provision of {who} was temporary: \"{' '.join(r['text'].split())}\"" if part and r["text"] and len(r["text"]) <= 400 else f"A part of {who} was temporary." if part else f"The provision in {who} was temporary.")
    if state == "no_end_in_source":
        text = f"{who} speaks of a temporary measure and gives no end for it. Whether it still applied is not known."
    elif state == "end_not_established":
        text += f" The last day that its source names is {day(r['last_day'])}. Whether it went on after that day is not established, so it is not used here as the rule."
    else:
        since = f" It applied from {day(commencement['date'])}" + ("" if commencement["established"] else " (the start is assumed, not stated)") + f" to {day(r['last_day'])}." if commencement["date"] and r["last_day"] else ""
        text += since or (f" Its last day was {day(r['last_day'])}." if r["last_day"] else "")
        if state == "in_its_period" and r["end_state"] == "not_established":
            text += " That is the last day that its source names. Whether it went on is not established."
        if r["date_basis"] == "multiple_stated":
            text += " Its source gives several dates; the last one is used."
        if r["extensions"]:
            if r["stated_period"] and r["stated_period"].get("wording"):
                text += f" Its own text gives another period (\"{r['stated_period']['wording']}\")."
            text += " " + " ".join(f"{_name(names, x['document_id'])} extended it to {day(x['last_day'])}: \"{x['quote']}\"." for x in r["extensions"])
        elif r["last_day"] and r["end_stated_in"] not in (None, document_id):
            text += f" The last day is stated in {_name(names, r['end_stated_in'])}."
        if state == "ended":
            text += " It had ended before the period asked about and is not used as its rule."
    return {"row_id": r["row_id"], "document_id": document_id, "state": state, "part_of_the_passage": part, "commencement": commencement, "last_day": r["last_day"], "end_state": r["end_state"], "date_basis": r["date_basis"],
            "end_stated_in": r["end_stated_in"], "end_reference": r["end_reference"], "stated_period": r["stated_period"], "extensions": r["extensions"], "evidence": r["evidence"], "text": text,
            "citation_ids": [], "record_ids": [], "segment_ids": []}


def _holds(card, ci, r):
    """Does the cited text hold the temporary words? A passage from which they were cut does not."""
    if r["scope"] == "chunk":
        return ci["chunk_id"] == r["row_id"]
    return ci["chunk_id"] == r["chunk_id"] and " ".join((r["text"] or "").split()) in " ".join("\n".join(card["text"][slice(*p["text_span"])] for p in ci["pieces"]).split())


def _digest(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _bears(bundle, text_of):
    """Does an excluded record speak of what is asked about? True also when that cannot be told."""
    q = bundle["request"]["question"] or ""
    who = {t for m in extract_institutions(q) for t in C2.terms(m.raw)}
    words = {w: t for w, t in C2.terms(q).items() if w not in who}

    def bears(x):
        if x["source"] == "named_documents" or text_of is None or not words:
            return True
        own = set(C2.terms(text_of(x["unit_id"]) or "").values())
        return 2 * sum(C2._near(t, own, 5) for t in words.values()) > len(words)
    return bears


def build(bundle, known, names, text_of=None):
    """`known`: (status rows by document, temporary rows by row id, scope notes), as `evidence_v2.registries()` gives them.
    `text_of`: unit id -> its text."""
    status, temporary, _ = known
    rows, bears = {}, _bears(bundle, text_of)

    def put(r, state, commencement, document_id, segment, citation=None, record=None):
        if (r["row_id"], state) not in rows:
            rows[r["row_id"], state] = _row(r, state, names, commencement, document_id)
        x = rows[r["row_id"], state]
        for k, v in (("citation_ids", citation), ("record_ids", record), ("segment_ids", segment)):
            if v is not None and v not in x[k]:
                x[k].append(v)
        return x
    for c in bundle["cards"]:
        for ci in c["citations"]:
            for r in temporary.values():
                if _holds(c, ci, r):
                    put(r, "no_end_in_source" if r["end_state"] == "no_date_in_source" else "in_its_period", _commencement(ci["units"]), ci["document_id"], c["segment_id"], citation=ci["citation_id"])
    ends = {x["record_id"] for x in bundle["temporary_periods"]}
    for x in bundle["excluded_records"]:
        if x["record_id"] in ends:
            y = put(temporary[x["unit_id"]], ENDED[x["decision_reason"]], {"date": None, "basis": None, "established": False}, x["document_id"], x["segment_id"], record=x["record_id"])
            y["found_by"], y["bears_on_the_question"] = sorted({*y.get("found_by", ()), x["source"]}), y.get("found_by") is not None and y["bears_on_the_question"] or bears(x)
    drafts = {}
    for x in bundle["non_operative_records"]:
        d = x["document_id"]
        if d not in drafts:
            n, quote = (status.get(d) or {}).get("document") or names.get(d) or {}, next((e["quote"] for e in x["status_evidence"]), None)
            title = f"\"{n['title']}\" (circular {d}" + (f", {day(n['issue_date'])}" if n.get("issue_date") else "") + ")" if n.get("title") else f"circular {d}"
            drafts[d] = {"document_id": d, "registry_id": x["registry_id"], "role": x["role"], "label": x["label"], "title": n.get("title"), "status_evidence": x["status_evidence"], "status_note": x["status_note"],
                         "may_support": x["may_support"], "found_by": [], "bears_on_the_question": False, "record_ids": [], "segment_ids": [],
                         "text": (f"RBI published a draft for comments: {title}. A draft is not a rule and never applied, so its text is not used here." if x["role"] == "draft_for_consultation" else f"{title}: {x['label']}")
                         + (f" The source says: \"{quote}\"" if quote else "")}
        drafts[d]["record_ids"].append(x["record_id"])
        drafts[d]["found_by"] = sorted({*drafts[d]["found_by"], x["source"]})
        drafts[d]["bears_on_the_question"] = drafts[d]["bears_on_the_question"] or bears(x)
        drafts[d]["segment_ids"] += [x["segment_id"]] * (x["segment_id"] not in drafts[d]["segment_ids"])
    notes = [{**{k: n[k] for k in ("document_id", "kind", "quotes", "note", "citation_ids")}, "establishes_scope": False,
              "text": f"{_name(names, n['document_id'])}: {n['note']} It says: \"{n['quotes'][1 if n['kind'] == 'amends' and len(n['quotes']) > 1 else 0]}\"."} for n in bundle["scope_notes"]]
    body = {"temporary": list(rows.values()), "drafts": list(drafts.values()), "scope_notes": notes}
    return {"status_layer_version": STATUS_LAYER_VERSION, "evidence_layer": bundle.get("evidence_layer"), **body, "sha256": _digest(body)}


def empty(layer):
    return not (layer["temporary"] or layer["drafts"] or layer["scope_notes"])


def check(layer, bundle, known):
    """Problems, as text. It goes from the registers to the layer, not back."""
    status, temporary, _ = known
    bad = []
    if _digest({k: layer[k] for k in ("temporary", "drafts", "scope_notes")}) != layer["sha256"]:
        bad.append("the digest is of other contents")
    seg = {ci["citation_id"]: c["segment_id"] for c in bundle["cards"] for ci in c["citations"]}
    doc = {ci["citation_id"]: ci["document_id"] for c in bundle["cards"] for ci in c["citations"]}
    want = {(x["document_id"], x["record_id"]) for x in bundle["non_operative_records"]}
    got = {(x["document_id"], r) for x in layer["drafts"] for r in x["record_ids"]}
    if want != got:
        bad.append(f"the drafts are {sorted(got)}, the bundle has {sorted(want)}")
    if {x["document_id"] for x in layer["drafts"]} & set(doc.values()):
        bad.append("a draft is cited")
    for x in layer["drafts"]:
        if "applicable_rule_claim" in x["may_support"] or not x["label"]:
            bad.append(f"draft {x['document_id']} is not labelled as one")
        if status.get(x["document_id"], {}).get("may_support_applicable_rule") is not False:
            bad.append(f"document {x['document_id']} is told as a draft, and the register does not say so")
    told = {}
    for x in layer["temporary"]:
        r = temporary.get(x["row_id"])
        if r is None or any(x[k] != r[k] for k in ("last_day", "end_state", "date_basis", "end_stated_in", "extensions", "evidence", "stated_period")):
            bad.append(f"{x['row_id']} is not told as the register has it")
            continue
        if x["state"] not in STATES or bool(x["citation_ids"]) == bool(x["record_ids"]) or (x["state"] in ("ended", "end_not_established")) != bool(x["record_ids"]):
            bad.append(f"{x['row_id']}: the state {x['state']} does not fit its ids")
        if r["last_day"] and x["state"] == "in_its_period" and any(s["first"] > r["last_day"] for s in bundle["segments"] if s["segment_id"] in x["segment_ids"]):
            bad.append(f"{x['row_id']} is told as in its period after its last day")
        told.setdefault(x["row_id"], set()).update(x["citation_ids"] + x["record_ids"])
    for c in bundle["cards"]:
        for ci in c["citations"]:
            r = temporary.get(ci["chunk_id"])
            if r is not None and ci["citation_id"] not in told.get(r["row_id"], ()):
                bad.append(f"{ci['citation_id']} is a temporary provision and is not told as one")
            for u in ci["cited_units"] or []:
                if u in temporary and u != ci["chunk_id"] and ci["citation_id"] not in told.get(u, ()):
                    bad.append(f"{ci['citation_id']} holds the temporary provision {u} and is not told as such")
    for x in bundle["temporary_periods"]:
        if not any(x["record_id"] in s for s in told.values()):
            bad.append(f"{x['record_id']} ended and is not told")
    if [(n["document_id"], n["citation_ids"], n["quotes"]) for n in bundle["scope_notes"]] != [(n["document_id"], n["citation_ids"], n["quotes"]) for n in layer["scope_notes"]] or any(n["establishes_scope"] is not False for n in layer["scope_notes"]):
        bad.append("the scope notes are not those of the bundle")
    if any(x["bears_on_the_question"] is not True and "named_documents" in x["found_by"] for x in layer["drafts"]):
        bad.append("a draft that the question names is set aside")
    if any(c not in seg for x in [*layer["temporary"], *layer["scope_notes"]] for c in x["citation_ids"]):
        bad.append("an id is not in the bundle")
    return bad
