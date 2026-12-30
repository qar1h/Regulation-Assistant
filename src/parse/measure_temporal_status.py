"""Write data/notes/temporal_status_review.json: which documents were looked at for C91 and C92, and which were not.

Three scans choose candidates. They find wordings, not facts: a candidate is no finding, and a document that no scan
chose was not reviewed. What a reader decided stands in `READ`, `build_regulatory_status.py` and
`build_temporary_validity.py`. **This is a bounded review by an agent. It is not complete and no person has checked it.**
Reads the parsed corpus and the saved pages. Nothing from data/eval/.

    python -m src.parse.measure_temporal_status            # write
    python -m src.parse.measure_temporal_status --check    # compare
"""
import json
import pathlib
import re
import sys

from bs4 import BeautifulSoup

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "data/notes/temporal_status_review.json"
SHORT = 14000                       # characters: the wide scan was read only for documents below this and never revised

_M = "(?:January|February|March|April|May|June|July|August|September|October|November|December)"
_D = rf"(?:{_M}\s+\d{{1,2}}\s*,?\s*\d{{4}}|\d{{1,2}}(?:st|nd|rd|th)?\s+{_M}\s*,?\s*\d{{4}}|{_M}\s*,?\s*\d{{4}})"
DRAFT_HEADING = re.compile(r"^\W*(?:draft|consultation|discussion paper|exposure draft)\b", re.I)
NARROW = re.compile(
    r"(?:relax\w*|dispensation|exempt\w*|moratorium|forbearance|temporar\w*|one[- ]time|special\s+(?:window|dispensation|measure)|interim"
    r"|extend\w*|extension|allowed|permitted|applicable|available|valid|in\s+force|eligible|deferr\w*)[^.;]{0,220}?(?:"
    rf"\b(?:till|until|upto|up\s+to|through)\s+(?:the\s+)?(?:end\s+of\s+)?{_D}"
    r"|\bfor\s+a\s+(?:further\s+)?period\s+of\s+\w+\s+(?:months|years?|days)\s+from|\bduring\s+a\s+period\s+of\s+\w+\s+(?:months|years?)"
    r"|\bperiod\s+of\s+\w+\s+(?:months|years?)\s+from\s+the\s+date\s+of\s+(?:issu\w+\s+of\s+)?(?:this|the)\s+(?:circular|notification|directions?)"
    r"|\bfor\s+the\s+(?:financial\s+)?year\s+\d{4}(?:-\d{2,4})?\s+only)", re.I)
WIDE = re.compile(
    rf"\b(?:till|until|upto|up\s+to|through|ending(?:\s+on)?|expir\w+(?:\s+on)?|valid\s+(?:till|upto|for))\s+(?:the\s+)?"
    rf"(?:end\s+of\s+|close\s+of\s+business\s+(?:on\s+)?)?{_D}"
    r"|\bfor\s+a\s+(?:further\s+)?period\s+of\s+(?:\w+|\d+)\s+(?:months|years?|days)\s+(?:from|with\s+effect|commencing|ending)"
    r"|\bduring\s+a\s+period\s+of|\b(?:temporar\w+|interim\s+(?:measure|arrangement|dispensation)|one[- ]time\s+(?:measure|relaxation|dispensation)"
    r"|special\s+dispensation|sunset|sun-set|cease\s+to\s+(?:apply|have\s+effect|be\s+(?:in\s+force|applicable)))", re.I)

READ = {        # read for C92 and not registered as a temporary provision, with the reason
    "225::para-18": "tells that a time limit of the RBI Act had expired on 9 January 2000; sets no temporary rule",
    "8173::clau-36": "tells, in 2013, that the time to replace cheques had been extended to 31 March 2013; a deadline for an act, not an end of the rule",
    "9010::clau-8": "tells of a period of six months in which companies had to apply; a deadline for an act, not an end of the rule",
    "12208::clau-1": "tells that other Directions gave Government NBFCs time up to 31 March 2022; the rule itself stands in those Directions",
    "12704::clau-14": "five years for which a person is debarred, counted from a repayment; not an end of the rule",
    "9623::clau-4": "holds an interim rule ('till March 31, 2016') and, in the same clause, the rule that follows it. The text gives both periods "
                    "itself, so it stays whole. Cutting the interim sentence out would need an embedding",
    "9623::clau-6": "values that change by financial year, all given in the same clause",
    "11624::docu-0": "same title as 11396; it extends neither 11396 nor 11442 and states no end",
}


def rows(name):
    return [json.loads(x) for x in (ROOT / "data/parsed" / name).read_text(encoding="utf-8").splitlines() if x.strip()]


def build():
    docs = {d["id"]: (f, d) for f in ("documents.jsonl", "live_documents.jsonl") for d in rows(f)}
    text = {}
    for f in ("chunks.jsonl", "live_chunks.jsonl"):
        for c in rows(f):
            text.setdefault(c["document_id"], []).append(c["text"])
    status = {r["document_id"]: r["status"] for r in
              map(json.loads, (ROOT / "data/graph/regulatory_status.jsonl").read_text(encoding="utf-8").splitlines())}
    temporary = [json.loads(x) for x in (ROOT / "data/parsed/temporary_validity.jsonl").read_text(encoding="utf-8").splitlines()]

    word = sorted(i for i, (_, d) in docs.items() if re.search(r"\bdraft", f"{d['title']} {d['text']}", re.I))
    headed = []
    for i in sorted(docs):
        page = next(p for p in (ROOT / "data/raw").rglob(f"{i}.html"))
        soup = BeautifulSoup(page.read_bytes().decode("utf-8", errors="replace"), "html.parser")
        if any(DRAFT_HEADING.match(t.get_text(" ").strip()) for t in soup.select("td.tableheader, th")):
            headed.append(i)

    def scan(rx):
        hits = {i: sum(len(list(rx.finditer(t))) for t in ts) for i, ts in text.items()}
        return {i: n for i, n in sorted(hits.items()) if n}
    narrow, wide = scan(NARROW), scan(WIDE)
    read = [i for i in wide if docs[i][1]["char_count"] < SHORT and not docs[i][1]["mutable"]]
    looked = sorted(set(narrow) | set(read))
    return {
        "what": "bounded review of document status (C91) and of temporary provisions (C92)",
        "limits": ["not complete: a document that no scan chose was not reviewed", "candidates were judged from excerpts, not always from the whole text",
                   "read by an agent; no person has checked it", "a scan finds wordings that it knows"],
        "documents_in_corpus": len(docs),
        "document_status": {
            "pages_whose_heading_calls_them_a_draft": headed,
            "documents_with_the_word_draft": word, "count": len(word),
            "confirmed_drafts": sorted(d for d, s in status.items() if s == "draft_for_consultation"),
            "confirmed_operative": sorted(d for d, s in status.items() if s == "operative"),
            "unresolved": sorted(d for d, s in status.items() if s == "unresolved"),
            "others_no_row": [i for i in word if i not in status],
            "others_judgement": "in the excerpts read, each tells of an earlier draft or uses the word for something else. No row is "
                                "written, because the source was not verified for them entry by entry"},
        "temporary_validity": {
            "narrow_scan": {"documents": list(narrow), "document_count": len(narrow), "hits": sum(narrow.values())},
            "wide_scan": {"document_count": len(wide), "hits": sum(wide.values()),
                          "read": read, "read_count": len(read),
                          "read_means": f"never revised and shorter than {SHORT} characters",
                          "not_read": [i for i in wide if i not in looked], "not_read_count": len(wide) - len(set(looked) & set(wide))},
            "documents_looked_at": looked, "documents_looked_at_count": len(looked),
            "confirmed": sorted({r["document_id"] for r in temporary if r["end_state"] == "stated"}),
            "confirmed_rows": [r["row_id"] for r in temporary if r["end_state"] == "stated"],
            "unresolved": sorted({r["document_id"] for r in temporary if r["end_state"] != "stated"}),
            "unresolved_rows": {r["row_id"]: r["note"] for r in temporary if r["end_state"] != "stated"},
            "waiting_for_an_embedding": [r["row_id"] for r in temporary if r["applied"] == "pending_embedding"],
            "read_and_not_registered": READ,
            "known_gap": "5073 (July 2009) restates the scheme of 4845. Master Circulars that restate a temporary measure were not reviewed"},
    }


def main():
    out = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == out
        print("ok" if same else "DIFFERS")
        return 0 if same else 1
    OUT.write_text(out, encoding="utf-8", newline="\n")
    print(out[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
