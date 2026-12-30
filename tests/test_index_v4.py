"""Index revision 4: the reconciled ends applied, everything else as in revision 3 (S9). No model.

    python -m tests.test_index_v4 [--before-the-run]
"""
import hashlib
import json
import sys
from datetime import date, timedelta

from src.index import build_index_v3 as I3
from src.index import build_index_v4 as I4
from src.index import embed
from src.parse import build_temporary_validity_v2 as T2
from src.retrieve import validity as V

ROOT, CFG = V.ROOT, V.DEFAULT_CONFIG
D = date.fromisoformat
CUTS = {"417::clau-28": ("#7.6-higher-limit", "2002-04-01"), "12952::clau-2.15": ("#83-proviso-i", "2026-04-01"), "12977::clau-2.14": ("#82-proviso-i", "2026-04-01")}


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))

    review = json.loads((ROOT / T2.REVIEW).read_text(encoding="utf-8"))
    units, entries, sources = I4.I2.build(I4.Sources())
    before = {x["text_sha256"] for x in review["shortened_texts"]}
    print("what needs a vector")
    old = I4.cache(supplement=False)
    need = [e for e in entries if old.config.cache_key(e.text_hash) not in old]
    check("exactly the three texts of the reconciliation, word for word", {e.text_hash: e.text for e in need}, {x["text_sha256"]: x["text"] for x in review["shortened_texts"]})
    check("each hash is the hash of its text", all(hashlib.sha256(e.text.encode("utf-8")).hexdigest() == e.text_hash for e in need))
    was = {e.entry_id: e for e in I3.load_entries()}
    now = {e.entry_id: e for e in entries}
    print("against revision 3")
    check("4,997 entries become 4,998", (len(was), len(now)), (4997, 4998))
    check("one whole text leaves the index for each live passage, because its window opens after the end", sorted(set(was) - set(now)), ["12952::clau-2.15", "12977::clau-2.14"])
    check("three cut texts come in", {now[i].text_hash for i in set(now) - set(was)}, before)
    check("no other entry has another text", [i for i in now if i in was and now[i].text != was[i].text], [])
    check("dates change for the earlier text of 417 and for the scheme that lost its hard end, and for nothing else",
          sorted(i for i in now if i in was and now[i].windows != was[i].windows), ["417::clau-28", "4845::docu-0"])
    check("nothing that was not searchable came in by another way", {e.chunk_id for e in entries} - {e.chunk_id for e in was.values()}, set())

    print("both sides of each new end")
    x = V.ExcludedLookup.load(sources=I4.Sources(), units=units)
    by_chunk = lambda cid, d: [e for e in entries if e.chunk_id == cid and e.covers(d, CFG)]
    u = {x.unit_id: x for x in units}
    spans = {r["row_id"]: r for r in I4.rows()}
    for cid, (tail, out) in CUTS.items():
        words, first_out = spans[cid + tail]["text"], D(out)
        starts = u[cid].window(CFG).valid_from
        for d in (first_out - timedelta(days=1), first_out, first_out + timedelta(days=1)):
            es = by_chunk(cid, d)
            if d < starts:
                check(f"{cid} on {d}: our copy of the text starts later, so nothing is shown", es, [])
            else:
                check(f"{cid} on {d}: one text, {'with' if d < first_out else 'without'} the permission", ([words in e.text for e in es], ), ([d < first_out], ))
        w = u[cid + tail].window(CFG)
        why = lambda d: (lambda r: (r["reason"], (r["exclusion"] or {}).get("reason_date")))(x.unit_record(cid + tail, d, CFG)["decision"])
        if cid.startswith("417"):
            check(f"{cid}: the permission has its own unit, end and reason", (w.end.on.isoformat(), w.end.reason.value, w.end.by_document_id), (out, "temporary_period_ended", 417))
        else:
            check(f"{cid}: in our copy the permission was never eligible, and before its end the lookup says only that the text is newer",
                  (w.is_empty, why(first_out - timedelta(days=1))[0]), (True, "text_newer_than_date"))
        check(f"{cid}: from {out} the lookup gives the ended period as the reason", [why(d) for d in (first_out, first_out + timedelta(days=1), D("2026-09-12") if first_out.year > 2020 else D("2010-01-01"))],
              [("temporary_period_ended", out)] * 3)
    check("at the snapshot, no shown text has any of the three permissions", [e.entry_id for e in entries if e.covers(D("2026-09-12"), CFG) and any(spans[c + t]["text"] in e.text for c, (t, _) in CUTS.items())], [])
    check("the plan of item (iii), items (ii) and (iv) and the valuation rule are still shown", [all(x in by_chunk(c, D("2026-09-12"))[0].text for x in ("(ii) ", "(iii) ", "(iv) ", "face value of the SRs" if c.startswith("12952") else "Notwithstanding")) for c in ("12952::clau-2.15", "12977::clau-2.14")], [True, True])
    check("the ordinary limit of 417 stays until the circular was withdrawn", ["15%" in by_chunk("417::clau-28", D(d))[0].text for d in ("2002-04-01", "2010-01-01", "2025-11-27")], [True] * 3)
    check("4845 is shown on both sides of its old end and until its withdrawal", [bool(by_chunk("4845::docu-0", D(d))) for d in ("2009-02-17", "2009-02-18", "2009-09-30", "2009-10-01", "2009-12-31", "2010-01-01", "2010-04-01", "2025-11-27", "2025-11-28")],
          [False, True, True, True, True, True, True, True, False])
    counts = [sum(e.covers(D("2026-09-12"), CFG) for e in entries), sum(e.covers(D("2026-09-12"), CFG) for e in was.values())]
    check("1,001 entries at the snapshot, before and after", counts, [1001, 1001])

    print("open validity is marked on the unit, and ends nothing")
    q = {r["chunk_id"] for r in I4.rows() if r["applied"] == "qualified" and r["qualification"]["certainty"] == "unresolved"}
    flagged = {x.unit_id for x in units if "temporary_without_established_end" in x.flags}
    check("every open passage, and the two chunks of 11925 as before", flagged, q | {"11925::clau-0", "11925::clau-1"})
    check("a passage that ended by its own words has no such mark, and its text stays", ["temporary_without_established_end" in u["9623::clau-4"].flags, bool(by_chunk("9623::clau-4", D("2016-04-01")))], [False, True])
    old_u = {x.unit_id: x for x in I3.load_units()}
    changed = {i for i in u if i in old_u and u[i].windows != old_u[i].windows}
    check("no other window moved", changed, {"4845::docu-0"})
    check("three units are new", set(u) - set(old_u), {c + t for c, (t, _) in CUTS.items()})

    print("what was there before")
    check("revision 3 still builds as it is on disk", I4.unchanged(), [])
    if "--before-the-run" not in sys.argv:
        print("vectors and files")
        c = I4.cache()
        _, m = embed.vectors_for(entries, c)
        check("every entry has a vector, three of them from the approved run", (m.shape, sorted(v["text_sha256"] for v in json.loads(I4.RECORD.read_text(encoding="utf-8"))["vectors"])), ((4998, 1024), sorted(before)))
        files, _, _ = I4.make()
        check("the files are current", [p.name for p, t in files.items() if p.read_text(encoding="utf-8") != t], [])
        t = json.loads(I4.TRANSITION.read_text(encoding="utf-8"))
        check("the supporting pages are in no unit and no entry", {d for e in entries for d in (e.document_id,)} & {12921, 13355, 4936, 5326}, set())
        check("the record of the change says 4,998", t["search_entries"]["revision_4"], 4998)
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
