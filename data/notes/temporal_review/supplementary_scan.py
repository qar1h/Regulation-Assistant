"""Wordings of a limited time that the first scan does not know, inside the same 76 documents. It changes no selection: every hit is an observation.
Prints each different sentence once, with all documents that hold it."""
import json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import pagetext as T
DOT = r"\d{1,2}\s*[-./]\s*\d{1,2}\s*[-./]\s*(?:19|20)\d\d"
MON = "(?:January|February|March|April|May|June|July|August|September|October|November|December)"
RX = re.compile(rf"\b(?:till|until|upto|up to|valid)\s+(?:the\s+)?{DOT}|\btill further|\buntil further|\bfor the time being\b(?!\s+in\s+force)|\bas a special case|\bone[- ]time\b"
                rf"|\bwithdrawn\s+(?:with effect|w\.?e\.?f|from)|\b(?:for|during)\s+the\s+(?:financial\s+)?year\s+\d{{4}}\s*-\s*\d{{2,4}}\s+only|\bmoratorium\s+(?:till|until|up\s*to)"
                rf"|\bforbearance|\bhas been extended|\b(?:is|are|was|were|been) deferred|\bextended (?:till|until|up\s*to)|\bphased? (?:out|manner)"
                rf"|\bnot be (?:available|applicable|eligible) (?:after|beyond|from)|\b(?:before|after|by|on)\s+{MON}\s+\d{{1,2}}\s*,?\s*20\d\d\s+only|\binterim\b(?!\s+(?:finance|dividend|financ))", re.I)
ids = [x["document_id"] for x in json.loads((T.ROOT / "data/notes/temporal_review_inventory.json").read_text(encoding="utf-8"))["inventory"]]
seen = {}
for i in ids:
    t = T.page(i)[0]
    for m in RX.finditer(t):
        k = T.squash(t[max(0, m.start() - 60):m.end() + 60])
        seen.setdefault(k, [m[0], [], t[max(0, m.start() - 230):m.end() + 200]])[1].append(i)
for w, d, c in sorted(seen.values(), key=lambda v: v[0].lower()):
    print(f"\n[{w}] {sorted(set(d))}\n   {c}")
print(len(seen))
