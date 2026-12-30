"""Print the wordings of given documents from the saved page.  show.py [-b BEFORE] [-a AFTER] id id ..."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import pagetext as T
sys.path.insert(0, str(T.ROOT))
from src.parse.measure_temporal_status import WIDE
a = sys.argv[1:]; b, f = 500, 450
while a[0] in ("-b", "-a"):
    if a[0] == "-b": b = int(a[1])
    else: f = int(a[1])
    a = a[2:]
inv = {x["document_id"]: x for x in json.loads((T.ROOT / "data/notes/temporal_review_inventory.json").read_text(encoding="utf-8"))["inventory"]}
ch = {}
for n in ("chunks.jsonl", "live_chunks.jsonl"):
    for l in (T.ROOT / "data/parsed" / n).read_text(encoding="utf-8").splitlines():
        c = json.loads(l)
        if str(c["document_id"]) in a: ch.setdefault(c["document_id"], []).append(c)
for i in map(int, a):
    t = T.page(i)[0]; x = inv[i]
    print(f"\n######## {i} | {x['title']} | {x['issue_date']} | {T.page(i)[2]} | {len(x['hits'])} wordings")
    spans = []
    for c in ch[i]:
        for m in WIDE.finditer(c["text"]):
            got = T.find(i, c["text"][max(0, m.start() - 90):m.end() + 40]) or T.find(i, c["text"][max(0, m.start() - 30):m.end()]) or T.find(i, m[0])
            spans.append((got[0] if got else None, c["chunk_id"], " ".join(m[0].split())))
            if not got: print("!! NOT ON PAGE", c["chunk_id"], m[0])
    spans = sorted((s for s in spans if s[0]), key=lambda s: s[0]); end = -1
    for (s, e), cid, w in spans:
        lo, hi = max(s - b, end), e + f
        print(f"\n[{cid} «{w}» @{s}]", end=" ")
        if e <= end: print("(above)"); continue
        print(t[lo:hi]); end = hi
