"""S8-B, Correction A: what each relationship record is, and what it does not establish (`RELATION_LABEL_VERSION`).

    R = labels(bundle)                      # one label per R record, one assessment per earlier circular
    problems = check(R, gi)                 # [] when the labels fit the generation input
    problems = answer_problems(answer, R, names)     # circulars and wording of a finished answer

The bundle and the generation input call the two sides of every record `superseding` and `superseded`, also
when the record is a consolidation. The 4B read six consolidations in B09 as supersession (F32). 511 of the
676 graph records are consolidations. The graph, its identities and its closure rules do not change: this is
a separate object that names the record by what it is.

| field | meaning |
|---|---|
| `type` | from the record's `evidence_kind`, one to one. An unknown kind is `unclear` |
| `acting`, `affected` | the circular whose text states the relationship, and the one it names |
| `order` | from the two issue dates. Missing or equal dates: `not_established` |
| `pair_identity` | whether both circulars are identified (C63). It says nothing about the relationship |
| `establishes_direct_replacement` | `yes` only for a stated replacement of a whole document whose pair is identified |
| `date` | the relationship's date with its basis, and whether the source establishes it |

**The assessment** says what the *supplied records* establish for one earlier circular. The graph is
incomplete, so `not_established_by_supplied_records` never means that no replacement exists. It is about
records, not about law. A withdrawal is listed and establishes nothing: the lists never name a replacement.

`answer_problems` is a deterministic check for assessments. It is not the production verifier: it reads
circular numbers and two verbs, and does not understand a sentence.
"""
import json
import re

RELATION_LABEL_VERSION = "s8-relation-label-1"
TYPE = {"states_replacement": "replacement_of_whole_document", "states_replacement_scope_unspecified": "replacement_extent_not_stated",
        "quotes_an_earlier_replacement": "replacement_quoted_from_an_earlier_text", "documents_consolidation": "consolidation",
        "documents_amendment": "amendment", "documents_partial_withdrawal": "partial_withdrawal"}
ESTABLISHES = {"replacement_of_whole_document": "yes", "replacement_extent_not_stated": "extent_not_stated",
               "replacement_quoted_from_an_earlier_text": "quoted_from_an_earlier_text"}
NOT_ESTABLISHED, STATED = "not_established_by_supplied_records", "stated_by_a_supplied_record"


def establishes(kind, identified):
    said = ESTABLISHES.get(TYPE.get(kind), "no")
    return "pair_not_identified" if said == "yes" and not identified else said


def order(acting, affected):
    if not acting or not affected or acting == affected:
        return "not_established"
    return "acting_is_later" if acting > affected else "affected_is_later"


def _record(r, rel, docs):
    a, z = rel["superseding"], rel["superseded"]
    ok = r["identity_verification"]["verified"]
    printed = {e.get("target_date") for e in rel["sources"]["evidence_items"]} - {None}
    held = (docs.get(str(z["document_id"])) or {}).get("issue_date") if ok else None
    old = held or (printed.pop() if len(printed) == 1 else None)
    d = r["dates"]
    return {"relationship_id": r["relationship_id"], "type": TYPE.get(r["evidence_kind"], "unclear"), "statement_kind": r["statement_kind"],
            "acting": {"document_id": a["document_id"], "reference": a["reference"], "issue_date": a["issue_date"]},
            "affected": {"document_id": z["document_id"], "reference": z["reference"], "issue_date": old},
            "order": order(a["issue_date"], old),
            "pair_identity": "verified" if ok else "not_verified", "identity_basis": r["identities"]["superseded_identity"],
            "establishes_direct_replacement": establishes(r["evidence_kind"], ok),
            "date": {"day": d["relationship_date"], "basis": d["date_basis"], "established": bool(d["effective_date_established"])}}


def assessments(records, withdrawals, task):
    """One row for each circular that a record says was acted on; for a relationship question, also for each named
    or withdrawn document without such a record."""
    out = {}

    def of(about):
        return out.setdefault(about, {"about": about, "direct_replacement": NOT_ESTABLISHED, "stated_by": [], "other_records": {},
                                      "pair_not_identified": [], "withdrawn": []})
    for rid, r in records.items():
        z = r["affected"]
        x = of(z["reference"] if z["document_id"] is None else z["document_id"])
        if r["pair_identity"] != "verified":
            x["pair_not_identified"].append(rid)
        elif r["establishes_direct_replacement"] == "yes":
            x["stated_by"].append(rid)
            x["direct_replacement"] = STATED
        else:
            x["other_records"].setdefault(r["type"], []).append(rid)
    if task["intent"] == "relationship":
        for d in [*task["named_documents"], *(w["document_id"] for w in withdrawals)]:
            if not any(d == r["acting"]["document_id"] for r in records.values()):
                of(d)
    for w in withdrawals:
        if w["document_id"] in out:
            out[w["document_id"]]["withdrawn"].append(w["record_id"])
    return list(out.values())


def labels(bundle):
    recs = {r["record_id"]: _record(r, bundle["relationships"][r["relationship_id"]], bundle["documents"]) for r in bundle["relationship_records"]}
    return {"relation_label_version": RELATION_LABEL_VERSION, "records": recs,
            "assessments": assessments(recs, bundle["withdrawal_records"], bundle["request"])}


def check(R, gi):
    """The labels against the relationship facts the generation input kept."""
    if R.get("relation_label_version") != RELATION_LABEL_VERSION:
        return [f"relation label version {R.get('relation_label_version')!r}"]
    bad, mine = [], {r["record_id"]: r for r in gi["records"] if "relationship_id" in r}
    if list(mine) != list(R["records"]):
        return ["the labels are not for exactly this input's relationship records"]
    for rid, g in mine.items():
        r, i = R["records"][rid], g["identities"]
        ok = g["pair_identity_verified"]
        want = {"relationship_id": g["relationship_id"], "type": TYPE.get(g["evidence_kind"], "unclear"), "identity_basis": i["superseded_identity"],
                "pair_identity": "verified" if ok else "not_verified", "establishes_direct_replacement": establishes(g["evidence_kind"], ok),
                "order": order(r["acting"]["issue_date"], r["affected"]["issue_date"])}
        bad += [f"{rid}: {k} is {r[k]!r}, the input gives {w!r}" for k, w in want.items() if r[k] != w]
        if (r["acting"]["document_id"], r["affected"]["document_id"]) != (i["superseding"], i["superseded"]):
            bad.append(f"{rid}: the label is for another pair of documents")
        if (g["role"] == "verified_relationship_evidence") != ok or i["both_resolved"] != ok:
            bad.append(f"{rid}: role, both_resolved and pair identity disagree in the input")
    if R["assessments"] != assessments(R["records"], [r for r in gi["records"] if "withdrawn_on" in r], gi["task"]):
        bad.append("an assessment does not follow from the records")
    return bad


# ---------------------------------------------------------------- a finished answer

_REF = re.compile(r"\bRBI/\d{4}-\d{2,4}/\d+\b", re.I)
_REPLACES = re.compile(r"\b(?:supersed|supersess|replac)\w*", re.I)
_NEGATED = re.compile(r"\b(?:not|no|never|without|neither|nor|cannot|whether|unclear)\b|n['’]t\b", re.I)
_squeeze = lambda s: re.sub(r"\s+", "", s or "").upper()


def _known(R, N):
    """{record id: the numbers and references of its two circulars}"""
    out = {}
    for rid, r in R["records"].items():
        x = set()
        for side in (r["acting"], r["affected"]):
            n = N["names"].get(str(side["document_id"])) or {}
            x |= {_squeeze(v) for v in (side["reference"], n.get("rbi_ref"), n.get("dept_ref")) if v}
            x |= {str(side["document_id"])} if side["document_id"] is not None else set()
        out[rid] = x
    return out


def _named(text, term):
    if term.isdigit():
        return re.search(rf"(?<![\d./-]){term}(?![\d/]|[.-]\d)", text) is not None
    return re.search(rf"(?<![A-Z0-9]){re.escape(term)}(?!\d)", _squeeze(text)) is not None


def answer_problems(ans, R, N):
    """Claims that cite one record and name another record's circular, or call a record a replacement that is none."""
    known, bad = _known(R, N), []
    everywhere = set().union(*known.values()) if known else set()
    for c in ans["claims"]:
        cited = [x for x in c["citation_ids"] if x in known]
        if not cited and c["claim_type"] != "historical_relationship":
            continue
        text = " ; ".join([c["statement"], *c["quoted_values"], *c["qualifications"]])
        own = set().union(*(known[x] for x in cited)) if cited else set()
        for t in sorted(everywhere - own, key=lambda t: (t.isdigit(), t)):
            if _named(text, t):
                bad.append(f"{c['claim_id']}:names_a_document_of_another_record:{t}:{','.join(k for k, v in known.items() if t in v)}")
        bad += [f"{c['claim_id']}:reference_in_no_supplied_record:{m}" for m in dict.fromkeys(map(_squeeze, _REF.findall(text))) if m not in everywhere]
        said = [s for s in re.split(r"(?<=[.;])\s+|,\s+(?:but|although|and)\s+", c["statement"]) if _REPLACES.search(s) and not _NEGATED.search(s[:_REPLACES.search(s).end()])]
        if said and not any(R["records"][x]["establishes_direct_replacement"] == "yes" for x in cited):
            bad.append(f"{c['claim_id']}:replacement_wording_without_a_replacement_record")
    return bad


def text_problems(text, R, N):
    """The same for an answer that may be cut off: its complete claims are read, and it stays a failed output."""
    try:
        return answer_problems(json.loads(text), R, N)
    except ValueError:
        pass
    claims, i, dec = [], text.find('"claims"'), json.JSONDecoder()
    i = text.find("[", i) + 1 if i >= 0 else 0
    while i:
        i = next((k for k in range(i, len(text)) if text[k] not in " \r\n\t,"), len(text))
        try:
            c, i = dec.raw_decode(text, i)
        except ValueError:
            break
        if not isinstance(c, dict):
            break
        claims.append(c)
    need = {"claim_id", "claim_type", "statement", "citation_ids", "quoted_values", "qualifications"}
    return ["output_is_not_complete_json"] + answer_problems({"claims": [c for c in claims if need <= set(c)]}, R, N)
