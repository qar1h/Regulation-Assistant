"""Build data/parsed/validity_sources.jsonl: RBI pages that are held only as evidence of a date (S9).

Five pages were saved by the independent reviewer (`data/notes/temporal_review/independent/supporting-sources/PROVENANCE.md`).
They support validity records and nothing else:

- `searchable` is always false. None is a corpus document, has chunks, a unit or a search entry, or can be cited as a rule.
  Nothing below `src/index` or `src/baseline` reads this file (`tests/test_index_v4.py` checks the index).
- Each row is checked here: the hash of the saved page, the identity words in it, the address the page gives for itself, its
  date, and that it was published on or before the snapshot. A page published later would be refused.
- Nothing is fetched. A page read again today could differ from what stood there on 12 September 2026, and the row says so.

    python -m src.parse.build_validity_sources            # verify and write
    python -m src.parse.build_validity_sources --check    # verify and compare
"""
import hashlib
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "parsed" / "validity_sources.jsonl"
FOLDER = "data/notes/temporal_review/independent/supporting-sources"
VERSION, SNAPSHOT = "validity-sources-1", "2026-09-12"
_HOST = r"^https://(www\.)?rbi\.org\.in/"
_LIMIT_2009 = ("It is RBI's own later report of the extension. The circular that made the extension was not found, so when and how the change "
               "took effect is not established.")
_LIMIT_TRADE = ("Read on 29 December 2026. The page shows its date and no later update label, which does not prove its exact words on 12 "
                "September 2026. The official PDF could not be opened.")

SOURCES = [
    {"source_id": "trade-2025", "file": "trade-2025.html", "sha256": "c9255e745912ff99245f71881c8a472d4877ffcd69c51d9b4ed55ec58fc5c9d3",
     "url": "https://www.rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=12921", "rbi_document_id": 12921,
     "title": "Reserve Bank of India (Trade Relief Measures) Directions, 2025", "reference": "DOR.STR.REC.60/21.04.048/2025-26",
     "published": "2025-11-14", "cite": "RBI (Trade Relief Measures) Directions, 2025",
     "identity_quotes": ["Reserve Bank of India (Trade Relief Measures) Directions, 2025 RBI/2025-26/96 DOR.STR.REC.60/21.04.048/2025-26 November 14, 2025"],
     "limits": _LIMIT_TRADE},
    {"source_id": "trade-2026", "file": "trade-2026.html", "sha256": "1ce881c159dd564c811df36668a8b84cc76fbca9f9fac0eb24ff03cca329bf21",
     "url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13355&Mode=0", "rbi_document_id": 13355,
     "title": "Reserve Bank of India (Trade Relief Measures) Directions, 2026", "reference": "DOR.STR.REC.No.455/21.04.048/2025-26",
     "published": "2026-03-31", "cite": "RBI (Trade Relief Measures) Directions, 2026",
     "identity_quotes": ["Reserve Bank of India (Trade Relief Measures) Directions, 2026 RBI/2025-26/263 DOR.STR.REC.No.455/21.04.048/2025-26 March 31, 2026"],
     "limits": _LIMIT_TRADE},
    {"source_id": "trade-2026-release", "file": "trade-2026-release.html", "sha256": "d273eadc39513ca88d767297f84b3a6444d038ef4544773cb62e157829b4db9d",
     "url": "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=62478", "rbi_document_id": 62478,
     "title": "Trade Relief Measures for Exporters", "reference": "Press Release: 2025-2026/2362",
     "published": "2026-03-31", "cite": "RBI press release 2025-2026/2362",
     "identity_quotes": ["Date : Mar 31, 2026 Trade Relief Measures for Exporters", "Press Release: 2025-2026/2362"], "limits": _LIMIT_TRADE},
    {"source_id": "liquidity-2009-first-extension", "file": "liquidity-2009-first-extension.html",
     "sha256": "9beb91e0ac82942935b887dd987a16d584754f6f31d9a93584b7c87a34e483e8",
     "url": "https://www.rbi.org.in/scripts/BS_CircularIndexDisplay.aspx?Id=4936", "rbi_document_id": 4936,
     "title": "Annual Policy Statement for the Year 2009-10", "reference": None, "published": "2009-04-21",
     "cite": "RBI Annual Policy Statement 2009-10", "identity_quotes": ["Annual Policy Statement for the Year 2009-10 By Dr. D. Subbarao Governor", "Mumbai April 21, 2009"],
     "limits": _LIMIT_2009},
    {"source_id": "liquidity-2009-second-extension", "file": "liquidity-2009-second-extension.html",
     "sha256": "7742a9a70282df6434f949d23042b9f698c7ea0681276c946e8ebfebe4bb945c",
     "url": "https://rbi.org.in/scripts/NotificationUser.aspx?Id=5326&Mode=0", "rbi_document_id": 5326,
     "title": "Second Quarter Review of Monetary Policy for the Year 2009-10", "reference": None, "published": "2009-10-27",
     "cite": "RBI Second Quarter Review of Monetary Policy 2009-10",
     "identity_quotes": ["Second Quarter Review of Monetary Policy for the Year 2009-10 By Dr. D. Subbarao Governor", "Mumbai October 27, 2009"],
     "limits": _LIMIT_2009},
]


def ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def page_text(raw):
    return ws(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw.decode("utf-8", errors="replace")))))


def pages(sources=None, root=ROOT):
    """{source_id: text of the saved page}, for the check of quotations. No search uses it."""
    return {s["source_id"]: page_text((pathlib.Path(root) / FOLDER / s["file"]).read_bytes()) for s in (SOURCES if sources is None else sources)}


def verify(s, corpus_ids, root=ROOT):
    path = pathlib.Path(root) / FOLDER / s["file"]
    if not path.exists():
        return [f"{s['source_id']}: the saved page is missing"]
    raw, bad = path.read_bytes(), []
    if hashlib.sha256(raw).hexdigest() != s["sha256"]:
        bad.append(f"{s['source_id']}: the saved page is not the one that was read")
    text = page_text(raw)
    bad += [f"{s['source_id']}: the page does not say {q!r}" for q in s["identity_quotes"] if ws(q) not in text]
    form = re.search(r'<form[^>]*action="\./([^"]+)"', raw.decode("utf-8", errors="replace"))
    if not re.match(_HOST, s["url"]) or not form or html.unescape(form[1]).lower() != s["url"].rsplit("/", 1)[1].lower():
        bad.append(f"{s['source_id']}: the page gives another address for itself")
    if s["published"] > SNAPSHOT:
        bad.append(f"{s['source_id']}: published after the snapshot")
    if s["rbi_document_id"] in corpus_ids and "prid" not in s["url"]:
        bad.append(f"{s['source_id']}: it is already a corpus document")
    return bad


def build(sources=None, root=ROOT):
    sources = SOURCES if sources is None else sources
    ids = {json.loads(x)["id"] for f in ("documents.jsonl", "live_documents.jsonl")
           for x in (pathlib.Path(root) / "data/parsed" / f).read_text(encoding="utf-8").splitlines() if x.strip()}
    bad = [b for s in sources for b in verify(s, ids, root)]
    if bad:
        raise ValueError("; ".join(bad))
    return [{**{k: v for k, v in s.items() if k != "file"}, "version": VERSION, "path": f"{FOLDER}/{s['file']}", "role": "validity_evidence_only",
             "searchable": False, "snapshot": SNAPSHOT, "retrieved": "2026-12-29",
             "verification": "hash, address, identity words and date were compared with the saved page; read by an agent, not confirmed by a person"}
            for s in sources]


def render(rows):
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)


def main():
    text = render(build())
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("the file is current" if same else "the file differs from its builder")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(SOURCES)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
