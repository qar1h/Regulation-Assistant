"""S8-B: the institution-scope label a generator needs (`SCOPE_LABEL_VERSION`), correcting C75.

    lb = label(scope_record)     # one citation, from `scope.ScopeIndex.member_scope`
    L = labels(bundle)           # every citation of an s8-evidence-1 bundle
    problems = check(L, gi)      # [] when the labels fit the generation input

`generation_input._source` copies a citation's scope status and outcomes but not the categories,
so B01's model was told that E1.1's scope is explicit and not that it is Housing Finance
Companies. The label carries what was dropped. It is a separate object, so the bundle,
`s8-scope-1` and `s8-generation-input-2` stay exactly as they are.

| `state` | meaning |
|---|---|
| `stated` | the document's own applicability statement names the `stated_categories` |
| `stated_with_passage_exclusion` | the same, and this passage's heading excludes a group or part of one |
| `passage_exclusion_only` | no statement; only the passage's heading excludes a group |
| `unsettled` | a statement exists but does not settle the scope (`ambiguity` says why). Categories in it are only `mentioned_categories` |
| `not_stated` | no statement. Unknown, not "applies to all" |

Nothing is decided here. Each value is copied from the scope record, whose only sources are
applicability clauses and clause headings. `title_mentions` are deliberately left out: a title
never establishes scope. An overlap (HFCs are a category of NBFC) keeps the outcome
`overlap_not_established`: neither "applies" nor "does not apply" to the group asked about.

**Revision 2** (`label2`, `labels2`, `check2`) carries what `s8-scope-2` added (C78): the groups excluded, the
groups covered only partly, a limit on the whole statement, how far the statement reaches on the page, its
document version, and for an unknown scope which kind of unknown it is. Each revision refuses the other's
records: revision 1 has no place for an exclusion and would drop it without a word.
"""
import copy

SCOPE_LABEL_VERSION = "s8-scope-label-1"
SCOPE_LABEL2_VERSION = "s8-scope-label-2"
STATE = {"explicit_applicable": "stated", "mixed": "stated_with_passage_exclusion",
         "explicit_exclusion": "passage_exclusion_only", "ambiguous_or_mixed": "unsettled",
         "not_established": "not_stated"}
EXPLICIT = ("stated", "stated_with_passage_exclusion")


class ScopeLabelError(RuntimeError):
    """The scope record cannot be labelled without inventing or losing something."""


def label(rec):
    if "absence" in rec:
        raise ScopeLabelError("a revision-2 scope record: revision 1 would drop its exclusions")
    if rec["status"] not in STATE:
        raise ScopeLabelError(f"unknown scope status {rec['status']!r}")
    state = STATE[rec["status"]]
    if state in EXPLICIT and not (rec["categories"] and rec["source"] and rec["source"].get("quote")):
        raise ScopeLabelError("an explicit scope needs its categories and its quoted statement")
    r = copy.deepcopy({k: rec[k] for k in ("categories", "source", "basis", "unlocated_exceptions", "qualifiers",
                                           "ambiguity", "passage_exclusion", "question_comparison")})
    return {"state": state, "status": rec["status"],
            "stated_categories": r["categories"] if state in EXPLICIT else [],
            "mentioned_categories": [] if state in EXPLICIT else r["categories"],
            "statement": r["source"], "statement_reaches_passage_by": r["basis"],
            "exceptions_not_located": r["unlocated_exceptions"], "qualifiers": r["qualifiers"],
            "ambiguity": r["ambiguity"], "passage_exclusion": r["passage_exclusion"],
            "comparison": r["question_comparison"]}


def label2(rec):
    if "absence" not in rec:
        raise ScopeLabelError("a revision-1 scope record: it does not say what the statement excludes")
    lb = label({k: v for k, v in rec.items() if k != "absence"})
    if (rec["source"] is None) is not (rec["absence"] is not None):
        raise ScopeLabelError("an unknown scope needs its reason, and only an unknown scope has one")
    r = copy.deepcopy({k: rec[k] for k in ("excluded", "partly", "limited_to", "absence", "other_statements")})
    return {**lb, **r}


def labels2(bundle):
    return {"scope_label_version": SCOPE_LABEL2_VERSION,
            "labels": {ci["citation_id"]: {"document_id": ci["document_id"], **label2(ci["scope"])}
                       for c in bundle["cards"] for ci in c["citations"]}}


def labels(bundle):
    return {"scope_label_version": SCOPE_LABEL_VERSION,
            "labels": {ci["citation_id"]: {"document_id": ci["document_id"], **label(ci["scope"])}
                       for c in bundle["cards"] for ci in c["citations"]}}


def check2(L, gi):
    bad = _check(L, gi, SCOPE_LABEL2_VERSION)
    for cid, lb in L["labels"].items():
        if "absence" not in lb or (lb["statement"] is None) is not (lb["absence"] is not None):
            bad.append(f"{cid}: an unknown scope without its reason, or a reason beside a statement")
    return bad


def check(L, gi):
    """The labels against the scope facts the generation input kept."""
    return _check(L, gi, SCOPE_LABEL_VERSION)


def _check(L, gi, version):
    bad = []
    if L.get("scope_label_version") != version:
        bad.append(f"scope label version {L.get('scope_label_version')!r}")
    cits = {s["citation_id"]: s for e in gi["evidence"] for s in e["sources"]}
    for cid, s in cits.items():
        lb = L["labels"].get(cid)
        if lb is None:
            bad.append(f"{cid} has no label")
            continue
        if lb["document_id"] != s["document_id"]:
            bad.append(f"{cid}'s label is for another document")
        if lb["status"] != s["scope"]["status"] or lb["state"] != STATE.get(s["scope"]["status"]):
            bad.append(f"{cid}: state or status differs from the generation input")
        if lb["state"] not in EXPLICIT and lb["stated_categories"]:
            bad.append(f"{cid}: categories are stated although the state is {lb['state']}")
        if lb["state"] in EXPLICIT and not (lb["stated_categories"] and (lb["statement"] or {}).get("quote")):
            bad.append(f"{cid}: explicit state without a category and its quoted statement")
        if [(c["question_category"], c["outcome"]) for c in lb["comparison"]] != \
                [(c["question_category"], c["outcome"]) for c in s["scope"]["question_comparison"]]:
            bad.append(f"{cid}: an outcome differs from the generation input")
    bad += [f"label {x} belongs to no citation" for x in L["labels"] if x not in cits]
    return bad
