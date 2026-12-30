"""Build the source-quality registry, data/graph/source_quality.jsonl (plan §6.4, S6).

The registry is the system's own knowledge about defects in the *sources*: places where RBI's
own text is internally inconsistent. It is not a list of parser faults, temporal limits,
missing versions, graph gaps or unlocated references; each of those has its own contract
(corrections.md, eligibility reasons, `content_incomplete`, `container_location_unresolved`).

**Independence from the evaluation.** Nothing here reads `data/eval/`. Each entry is written by
hand below, from a documented finding, and every quotation and link it relies on is checked
against the saved raw page and the parsed chunk before the file is written. A quotation that
is not found word for word stops the build. The registry is switchable (`retrieve.annotate.
registry_enabled`) and reported as its own diagnostic (plan D10), because its one entry was found
while reviewing the evaluation set (F15).

**Candidates considered and not entered** (2026-12-23, 20-minute review of corrections.md and
findings.md):

- 7778's date (20 December 2012 in three master circulars' annexes, 28 December 2012 on its own
  page, C21): a disagreement between records about a document's date, not a defect in text that
  is retrieved as a rule; the relationship records keep the date they were given.
- 6125 printing notification 192 as "1920" (C19): the relationship is already resolved by title,
  date and signatory, and no retrieved rule depends on the misprint.
- RBI's date typos ("Febraury", "October 22 , 2009"; F3): spelling, handled by the parser; no
  interpretive consequence.
- The withdrawal list's row 635 linking to 9829 (C26): a defect in the official list, kept in
  `withdrawals.jsonl` `source_warnings`, not in a retrieved text.
- 12030 and 12550 (rules only in a PDF): `content_incomplete`, an eligibility reason already.

    python -m src.graph.build_source_quality          # verify and write
    python -m src.graph.build_source_quality --check  # verify only; compare with the file
"""
import hashlib
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "graph" / "source_quality.jsonl"
REGISTRY_VERSION = "sq-registry-1"
ISSUE_TYPES = ("internally_inconsistent_text",)
STATUSES = ("unresolved", "resolved")

ENTRIES = [
    {
        "registry_id": "SQ-0001",
        "document_id": 9773,
        "scope": {
            "kind": "unit",
            "unit_ids": ["9773::clau-33"],
            "chunk_id": "9773::clau-33",
            "clause_ref": "23. Loans against security of shares",
            "provision": "paragraph 23",
            "span": None,
            "span_note": "the paragraph-23 unit as a whole: the defect is in its opening sentence, "
                         "and no narrower span is recorded in the parsed data",
            "rest_of_document": "not affected: no other paragraph of 9773 carries this warning",
        },
        "issue_type": "internally_inconsistent_text",
        "description": (
            "9773 reproduces the Non-Systemically Important non-deposit NBFC Prudential Norms "
            "Directions. Its paragraph 23 is printed without the Rs 100 crore asset-size "
            "threshold. Footnote 7 says the paragraph was substituted by notification DNBR(PD) "
            "017/CGM(CDS)-2015 and links to 9658. Notification 017, as printed in 9658, carries "
            "the threshold. The words printed in 9773 are those of notification 018, which "
            "amends the Systemically Important Directions. The footnote and the printed text "
            "contradict each other."),
        "evidence": [
            {"role": "printed_text", "document_id": 9773, "unit_id": "9773::clau-33",
             "quote": "NBFCs lending against the collateral of listed shares shall, maintain a "
                      "Loan to Value (LTV) ratio of 50% for loans granted against the collateral "
                      "of shares."},
            {"role": "footnote", "document_id": 9773, "unit_id": "9773::clau-43",
             "quote": "7 Substituted vide Notification No. DNBR(PD) 017/CGM(CDS)-2015 dated April "
                      "10, 2015",
             "raw_link": {"anchor": "F7", "href": "NotificationUser.aspx?Id=9658&Mode=0#A",
                          "linked_document_id": 9658}},
            {"role": "cited_instrument_text", "document_id": 9658, "unit_id": "9658::clau-5",
             "instrument": "DNBR (PD) 017/CGM(CDS)-2015 dated April 10, 2015",
             "instrument_unit_id": "9658::clau-4",
             "quote": "All NBFCs with asset size of ` .100 crore and above, lending against the "
                      "collateral of listed shares shall, maintain a Loan to Value (LTV) ratio of "
                      "50%"},
            {"role": "text_printed_belongs_to", "document_id": 9658, "unit_id": "9658::clau-7",
             "instrument": "DNBR (PD) 018/CGM(CDS)-2015 dated April 10, 2015",
             "instrument_unit_id": "9658::clau-6",
             "quote": "23. Loans against security of shares NBFCs lending against the collateral "
                      "of listed shares shall, maintain a Loan to Value (LTV) ratio of 50%"},
        ],
        "provenance": {
            "found": "while reviewing the evaluation set, 2026-12-22 (findings.md F15; log.md "
                     "2026-12-22, '9773 recorded as a source defect')",
            "verification": "every quotation, both instrument headings and the footnote-7 link "
                            "are re-checked against the saved raw pages and the parsed chunks by "
                            "this builder; no evaluation file is read",
            "not_a_parser_fault": "the raw page has the same words (F15); 9773 is immutable",
        },
        "status": "unresolved",
        "status_note": "RBI does not correct it anywhere in the corpus. 9773 is withdrawn and "
                       "immutable; 9830 (1 July 2015) prints 017, but it is edited in place, so "
                       "its text on that date cannot be confirmed (F15)",
        "version_restriction": {"document_mutable": False, "text_as_of": "2015-06-03",
                                "applies": "to 9773's text as issued, on every date that text is "
                                           "shown; nothing else"},
        "downstream_interpretation": {
            "disclose": "state that 9773's paragraph 23 is internally inconsistent with its own "
                        "footnote 7, and quote both",
            "silently_correct": False,
            "prefer": "the cited instrument, notification 017 in document 9658, when that text is "
                      "itself retrieved and eligible (plan §6.4, kind 5)",
            "never": ["rewrite 9773's text", "drop or demote 9773 from retrieval",
                      "present the printed sentence alone as the complete rule",
                      "count the defect as temporal staleness (R8)"],
            "supplies_no_answer": "the registry states no regulatory answer of its own; it "
                                  "points to the source passages",
        },
        "affects": {"eligibility": False, "ranking": False, "text": False, "refusal": False},
    },
]


def _ws(s):
    return re.sub(r"\s+", " ", s).strip()


def raw_text(doc_id, root=ROOT):
    p = root / "data" / "raw" / "circulars" / f"{doc_id}.html"
    s = p.read_text(encoding="utf-8", errors="replace")
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", s)
    return s, _ws(html.unescape(re.sub(r"<[^>]+>", " ", s)))


def load_chunks(root=ROOT):
    out = {}
    for line in (root / "data" / "parsed" / "chunks.jsonl").open(encoding="utf-8"):
        c = json.loads(line)
        out[c["chunk_id"]] = c
    return out


def load_documents(root=ROOT):
    return {d["id"]: d for d in map(json.loads, (root / "data" / "parsed" / "documents.jsonl")
                                    .open(encoding="utf-8"))}


def verify(entry, chunks, docs, root=ROOT):
    """Every problem with one entry, as strings. Empty means every quotation and link holds."""
    bad = []
    rid = entry.get("registry_id")
    if entry.get("issue_type") not in ISSUE_TYPES:
        bad.append(f"{rid}: unknown issue type {entry.get('issue_type')!r}")
    if entry.get("status") not in STATUSES:
        bad.append(f"{rid}: unknown status {entry.get('status')!r}")
    d = docs.get(entry["document_id"])
    if d is None:
        return bad + [f"{rid}: document {entry['document_id']} is not in the corpus"]
    if d.get("mutable") != entry["version_restriction"]["document_mutable"]:
        bad.append(f"{rid}: the document's mutability differs from the entry's")
    if d.get("issue_date") != entry["version_restriction"]["text_as_of"] and not d.get("mutable"):
        bad.append(f"{rid}: an immutable document's text is as of its issue date")
    for u in entry["scope"]["unit_ids"]:
        c = chunks.get(u.partition("#")[0])
        if c is None or c["document_id"] != entry["document_id"]:
            bad.append(f"{rid}: scope unit {u} is not a chunk of document {entry['document_id']}")
        elif c.get("clause_ref") != entry["scope"]["clause_ref"]:
            bad.append(f"{rid}: scope unit {u} is headed {c.get('clause_ref')!r}")
    raws = {}
    for ev in entry["evidence"]:
        c = chunks.get(ev["unit_id"])
        if c is None or c["document_id"] != ev["document_id"]:
            bad.append(f"{rid}: evidence unit {ev['unit_id']} is not in document {ev['document_id']}")
            continue
        q = _ws(ev["quote"])
        if q not in _ws(c["text"]):
            bad.append(f"{rid}: quotation not in parsed {ev['unit_id']}: {q[:60]!r}")
        if ev["document_id"] not in raws:
            raws[ev["document_id"]] = raw_text(ev["document_id"], root)
        markup, text = raws[ev["document_id"]]
        # The printed paragraph carries a footnote marker before its first word in the raw page;
        # compare without that marker, nothing else.
        if q not in text and _ws(re.sub(r"^\d+\s+", "", q)) not in text:
            bad.append(f"{rid}: quotation not in the raw page of {ev['document_id']}: {q[:60]!r}")
        if ev.get("instrument"):
            head = chunks.get(ev["instrument_unit_id"], {})
            if _ws(ev["instrument"]) not in _ws(head.get("clause_ref") or ""):
                bad.append(f"{rid}: {ev['instrument_unit_id']} is not headed {ev['instrument']!r}")
        link = ev.get("raw_link")
        if link:
            m = re.search(r'<a name="%s" id="%s"></a>.{0,40}?</sup>.{0,80}?<a href="([^"]+)"'
                          % (link["anchor"], link["anchor"]), markup, re.S)
            if m is None or m[1] != link["href"]:
                bad.append(f"{rid}: footnote {link['anchor']} does not link to {link['href']}")
            elif int(re.search(r"Id=(\d+)", m[1])[1]) != link["linked_document_id"]:
                bad.append(f"{rid}: the footnote link names another document")
            if link["linked_document_id"] not in docs:
                bad.append(f"{rid}: the linked document is not in the corpus")
    # The defect itself: the printed words are 018's, and not 017's.
    by_role = {ev["role"]: ev for ev in entry["evidence"]}
    if {"printed_text", "cited_instrument_text", "text_printed_belongs_to"} <= set(by_role):
        printed = _ws(by_role["printed_text"]["quote"])
        cited = _ws(chunks[by_role["cited_instrument_text"]["unit_id"]]["text"])
        other = _ws(chunks[by_role["text_printed_belongs_to"]["unit_id"]]["text"])
        if printed not in other:
            bad.append(f"{rid}: the printed sentence is not the other notification's")
        if ("23. Loans against security of shares " + printed) in cited:
            bad.append(f"{rid}: the cited instrument prints the same words; there is no defect")
    return bad


def build(root=ROOT):
    chunks, docs = load_chunks(root), load_documents(root)
    problems, rows = [], []
    seen = set()
    for e in ENTRIES:
        if e["registry_id"] in seen:
            problems.append(f"duplicate registry id {e['registry_id']}")
        seen.add(e["registry_id"])
        problems += verify(e, chunks, docs, root)
        d = docs[e["document_id"]]
        rows.append({"registry_version": REGISTRY_VERSION, **e,
                     "document": {k: d.get(k) for k in ("title", "rbi_ref", "dept_ref", "issue_date", "url")}})
    return rows, problems


def render(rows):
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)


def fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    rows, problems = build()
    if problems:
        for p in problems:
            print("PROBLEM", p)
        return 1
    text = render(rows)
    if "--check" in argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print(f"{len(rows)} entries verified; file {'matches' if same else 'DIFFERS'}")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rows)} entries, sha256 {fingerprint(text)[:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
