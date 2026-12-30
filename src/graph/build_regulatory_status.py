"""Build data/graph/regulatory_status.jsonl: is a document an instrument, or a draft of one? (C91)

Every document of the corpus was taken for an instrument that RBI had issued. Three are not: they are texts that RBI
published for comments. They never applied to anybody, so they may not support a statement of a rule on any date.

| status | meaning | may support an applicable rule |
|---|---|---|
| `operative` | the source shows an issued instrument, although it mentions a draft | unchanged: the dates decide |
| `draft_for_consultation` | the page calls **itself** a draft, and a second fact in the source agrees | never |
| `unresolved` | it was read and the source does not settle it | never, until it is settled |
| no row | not reviewed for this question | unchanged |

**The word "draft" proves nothing.** Many circulars tell how a draft was published before them, and those are the rule.
A draft needs two kinds of evidence, both checked here against the saved page:

1. `page_heading`: the heading element of the document's own page labels it a draft;
2. one of `CORROBORATION`: it asks for comments, its number and date are blank, its own text or the official list calls it
   a draft, or a later circular says that this draft was published.

The rows change no text and remove no document. `src/retrieve/validity.py` reads them. Nothing here reads `data/eval/`.
The list of documents that were looked at is in `data/notes/temporal_status_review.json`; it is no complete review.

    python -m src.graph.build_regulatory_status            # verify and write
    python -m src.graph.build_regulatory_status --check    # verify and compare
"""
import csv
import hashlib
import html
import json
import pathlib
import re
import sys

from bs4 import BeautifulSoup

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "graph" / "regulatory_status.jsonl"
REGISTRY_VERSION = "regulatory-status-1"
STATUSES = ("operative", "draft_for_consultation", "unresolved")
CORROBORATION = ("comments_requested", "number_or_date_left_blank", "own_text_calls_it_a_draft", "official_list_title",
                 "later_circular_names_the_draft")
ROLES = ("page_heading", "operative_wording", "mentions_an_earlier_draft", *CORROBORATION)
_DRAFT_HEADING = re.compile(r"^draft\s+(?:circular|guidelines?|directions?|notification|framework|norms?)\b", re.I)

ENTRIES = [
    {"registry_id": "RS-0001", "document_id": 3543, "status": "draft_for_consultation",
     "evidence": [
         {"role": "page_heading", "document_id": 3543,
          "quote": "Draft Circular for feedback - Requirement of minimum NOF of Rs. 200 lakh for all deposit taking NBFCs"},
         {"role": "comments_requested", "document_id": 3543,
          "quote": "forward their comments and feedback on the proposed draft Circular by close of business on June 07, 2007"},
         {"role": "own_text_calls_it_a_draft", "document_id": 3543, "quote": "a draft Circular in this regard is enclosed herewith"},
         {"role": "later_circular_names_the_draft", "document_id": 4243,
          "quote": "a draft circular on enhancement of minimum NOF level for deposit taking NBFCs was placed on web-site www.rbi.org.in on May 21, 2007"}],
     "note": "A covering letter and the draft it encloses. The circular that was issued on the subject is 4243 (17 June 2008). "
             "The official list gives 3543 a title without the word draft."},
    {"registry_id": "RS-0002", "document_id": 1149, "status": "draft_for_consultation",
     "evidence": [
         {"role": "page_heading", "document_id": 1149,
          "quote": "Draft Guidelines for extending No Objection Certificate (NoC) for opening of branch/subsidiary/Joint Venture/"
                   "representative office or undertaking investment abroad by NBFCs"},
         {"role": "official_list_title", "document_id": 1149, "list": "data/lists/withdrawn_dos.csv",
          "quote": "Draft Guidelines for Extending No Objection Certificate (NoC) for Opening of Branch / Subsidiary / Joint Venture / "
                   "Representative Office or Undertaking Investment Abroad by NBFCs"}],
     "note": "Directions on this subject were issued later as document 6460 (14 June 2011). No source read here says that they "
             "come from this draft, so no link is recorded."},
    {"registry_id": "RS-0003", "document_id": 1330, "status": "draft_for_consultation",
     "evidence": [
         {"role": "page_heading", "document_id": 1330, "quote": "Draft Guidelines"},
         {"role": "official_list_title", "document_id": 1330, "list": "data/lists/withdrawn_dos.csv",
          "quote": "Draft Guidelines on NBFC-ND-SI regarding Prudential Norms"},
         {"role": "later_circular_names_the_draft", "document_id": 4395,
          "quote": "the Bank had placed on its web-site on June 2, 2008, the draft guidelines for NBFCs-ND-SI as regards the above aspects "
                   "for receiving the comments of the public"}],
     "note": "Its page has no issue date, so it was already never eligible. The status gives the true reason. The guidelines that "
             "were issued are 4395 (1 August 2008)."},
    {"registry_id": "RS-0004", "document_id": 4243, "status": "operative",
     "evidence": [
         {"role": "operative_wording", "document_id": 4243, "quote": "it has been decided to prescribe that"},
         {"role": "mentions_an_earlier_draft", "document_id": 4243,
          "quote": "The suggestions/comments received in this regard were considered."}],
     "note": "It mentions the draft 3543 and is itself the circular that was issued."},
    {"registry_id": "RS-0005", "document_id": 4395, "status": "operative",
     "evidence": [
         {"role": "operative_wording", "document_id": 4395,
          "quote": "it has been decided to increase the minimum capital to risk assets ratio (CRAR) for NBFCs-ND-SI"},
         {"role": "mentions_an_earlier_draft", "document_id": 4395,
          "quote": "After considering the comments received from public/NBFCs/Associations/banks, the guidelines have been modified suitably."}],
     "note": "It mentions the draft 1330 and is itself the circular that was issued."},
]


def _ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


class Context:
    """The parsed documents, the official lists and the saved pages, read when they are needed."""

    def __init__(self, documents, root=ROOT):
        self.documents, self.root, self._pages, self._lists = documents, pathlib.Path(root), {}, {}

    @classmethod
    def load(cls, root=ROOT):
        rows = (pathlib.Path(root) / "data/parsed/documents.jsonl").read_text(encoding="utf-8").splitlines()
        return cls({d["id"]: d for d in map(json.loads, filter(str.strip, rows))}, root)

    def page_path(self, d):
        return f"data/raw/circulars/{d}.html"

    def page(self, d):
        """(sha256, headings, whole text) of the saved page."""
        if d not in self._pages:
            raw = (self.root / self.page_path(d)).read_bytes()
            soup = BeautifulSoup(raw.decode("utf-8", errors="replace"), "html.parser")
            heads = [_ws(t.get_text(" ")) for t in soup.select("td.tableheader, th")]
            for t in soup(["script", "style"]):
                t.decompose()
            plain = _ws(html.unescape(re.sub(r"<[^>]+>", " ", str(soup))))
            self._pages[d] = (hashlib.sha256(raw).hexdigest(), [h for h in heads if h], plain)
        return self._pages[d]

    def headings(self, d):
        return self.page(d)[1]

    def list_title(self, path, d):
        """The titles that an official list gives to the exact address of this document."""
        if path not in self._lists:
            with (self.root / path).open(encoding="utf-8", newline="") as fh:
                self._lists[path] = list(csv.DictReader(fh))
        return [_ws(r["title"]) for r in self._lists[path] if r["url"].lower() == self.documents[d]["url"].lower()]


def verify(entry, ctx):
    """Every problem with one entry. Empty means that all its evidence was found where it says."""
    rid, d, status = entry.get("registry_id"), entry.get("document_id"), entry.get("status")
    if d not in ctx.documents:
        return [f"{rid}: document {d} is not in the corpus"]
    if status not in STATUSES:
        return [f"{rid}: unknown status {status!r}"]
    bad, held = [], set()
    for e in entry["evidence"]:
        role, src, q = e["role"], e["document_id"], _ws(e["quote"])
        if role not in ROLES:
            bad.append(f"{rid}: unknown evidence role {role!r}")
            continue
        if src not in ctx.documents:
            bad.append(f"{rid}: evidence document {src} is not in the corpus")
            continue
        if (role == "later_circular_names_the_draft") == (src == d):
            bad.append(f"{rid}: {role} may not come from document {src}")
            continue
        if role == "page_heading":
            found = q in ctx.headings(src)
        elif role == "official_list_title":
            found = q in ctx.list_title(e["list"], src)
        else:
            found = q in _ws(ctx.documents[src]["text"]) and q in ctx.page(src)[2]
        if not found:
            bad.append(f"{rid}: {role} not found word for word in {src}: {q[:60]!r}")
            continue
        if role == "page_heading" and not _DRAFT_HEADING.match(q):
            bad.append(f"{rid}: the page heading does not call the document a draft: {q[:60]!r}")
            continue
        if role in ("official_list_title", "later_circular_names_the_draft", "own_text_calls_it_a_draft") and not re.search(r"\bdraft\b", q, re.I):
            bad.append(f"{rid}: {role} does not say draft")
            continue
        held.add(role)
    if status == "draft_for_consultation" and not ("page_heading" in held and held & set(CORROBORATION)):
        bad.append(f"{rid}: a draft needs its own page heading and one more fact; a mention of a draft is not enough")
    if status == "operative":
        if "operative_wording" not in held:
            bad.append(f"{rid}: an operative status needs the wording that prescribes")
        if any(_DRAFT_HEADING.match(h) for h in ctx.headings(d)):
            bad.append(f"{rid}: the page calls itself a draft")
    if status == "unresolved" and not _ws(entry.get("unresolved_because")):
        bad.append(f"{rid}: an unresolved status must say why")
    return bad


def build(ctx=None, entries=None):
    ctx, entries = ctx or Context.load(), ENTRIES if entries is None else entries
    bad = [b for e in entries for b in verify(e, ctx)]
    ids = [e["document_id"] for e in entries]
    bad += [f"document {d} has two rows" for d in sorted({d for d in ids if ids.count(d) > 1})]
    if bad:
        raise ValueError("; ".join(bad))
    out = []
    for e in entries:
        doc = ctx.documents[e["document_id"]]
        out.append({"registry_version": REGISTRY_VERSION, **e,
                    "document": {k: doc.get(k) for k in ("title", "rbi_ref", "dept_ref", "issue_date", "url")},
                    "evidence": [{**x, "raw_page": ctx.page_path(x["document_id"]), "raw_page_sha256": ctx.page(x["document_id"])[0]}
                                 for x in e["evidence"]],
                    "may_support_applicable_rule": e["status"] == "operative",
                    "verification": "each quotation was compared with the parsed text and the saved page, each heading with the heading "
                                    "elements of the page, and each list title with the row of the same address; read by an agent, not "
                                    "confirmed by a person"})
    return out


def render(rows):
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)


def main():
    text = render(build())
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("the file is current" if same else "the file differs from its builder")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(ENTRIES)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
