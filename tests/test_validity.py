"""Eligibility with document status and temporary ends (C91, C92). Synthetic chunks and the parsed corpus; no model, no network, no
evaluation file.

    python -m tests.test_validity
"""
import collections
import json
from datetime import date

from src.retrieve import contracts as C
from src.retrieve import eligibility as EL
from src.retrieve import validity as V

D = date
CFGS = V.CONFIGS
TEXT = "1. Every company shall hold 10 per cent. 2. Until 31 March 2019 the limit is 15 per cent. 3. Returns are monthly."
A, B = TEXT.index("2. Until"), TEXT.index(" 3. Returns")


def synthetic_sources(status=None, temporary=(), end=D(2025, 11, 28)):
    """Sources over one invented document 1 with one chunk, in memory."""
    s = V.Sources.__new__(V.Sources)
    s.documents = {1: {"id": 1, "issue_date": "2018-10-19", "url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=1&Mode=0"}}
    s.live_documents, s.commencement, s.relationships, s.closures, s.refused_closures = {}, {}, [], {}, []
    s.withdrawals = {1: {"events": [{"withdrawn_on": end.isoformat(), "circular_ref": "W", "date_basis": "stated"}]}}
    s.provision_rows, s.spans, s.unlocated = [], {}, {}
    s.attach({1: {"status": status, "registry_id": "RS-T", "note": "n"}} if status else {}, list(temporary))
    return s


CHUNK = {"chunk_id": "1::docu-0", "document_id": 1, "text": TEXT, "overlap_chars": 0, "effective_from": "2018-10-19",
         "effective_from_status": "assumed_issue_date", "effective_from_source": "commencement_default", "mutable": False,
         "text_as_of": "2018-10-19", "clause_ref": None, "boundary_confidence": "structural", "chunk_granularity": "document"}


def temp(applied="chunk_end", state="stated", last="2019-03-31", span=None):
    until = None if last is None else D.fromordinal(D.fromisoformat(last).toordinal() + 1).isoformat()
    return {"row_id": "1::docu-0" + ("#2" if span else ""), "document_id": 1, "chunk_id": "1::docu-0", "scope": "provision" if span else "chunk",
            "provision": "2" if span else None, "start_char": span and span[0], "end_char": span and span[1],
            "text": TEXT[span[0]:span[1]] if span else None, "last_day": last, "valid_until": until, "end_state": state,
            "date_basis": "stated" if state == "stated" else "unknown", "end_stated_in": None if last is None else 1,
            "end_reference": "REF" if last else None, "applied": applied, "evidence": [{"document_id": 1, "quote": "until"}], "extensions": []}


def made(**kw):
    """(facts of the chunk, entries of the chunk)."""
    s = synthetic_sources(**kw)
    parent = V.UNITS.unit_for(CHUNK, C.Corpus.WITHDRAWN, s)
    spans = [V.UNITS.span_unit_for(CHUNK, C.Corpus.WITHDRAWN, r, s) for r in s.spans.get("1::docu-0", ())]
    return parent[1], V.ENTRIES.entries_for_chunk(CHUNK, parent, spans), spans


def main():
    bad = 0

    def check(label, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))

    def raises(f):
        try:
            f()
        except (C.ContractError, V.EligibilityError, ValueError):
            return True
        return False

    def why(f, d, cfg=EL.DEFAULT_CONFIG):
        x = V.decide(f, d, cfg)
        return x.eligible, x.reason.value if x.reason else None

    # 1 status
    f, ents, _ = made(status="draft_for_consultation")
    check("a draft is never eligible, on any date, under any configuration", {why(f, d, c) for d in (D(2018, 10, 19), D(2020, 1, 1), D(2026, 9, 12)) for c in CFGS},
          {(False, "not_operative_draft")})
    check("... has no searchable entry", ents, [])
    dec = V.decide(f, D(2026, 1, 1))
    check("... and the other true reason is kept", [r.reason.value for r in dec.also_excluded_by], ["withdrawn"])
    f, ents, _ = made(status="unresolved")
    check("an unresolved status is no support either, with its own reason", (why(f, D(2020, 1, 1)), ents), ((False, "regulatory_status_unresolved"), []))
    f, ents, _ = made(status="operative")
    g, ents0, _ = made()
    check("an operative status changes nothing", (V.windows(f), ents), (V.windows(g), ents0))
    check("... nor does having no row", why(g, D(2020, 1, 1)), (True, None))

    # 2 a whole chunk with an end
    f, ents, _ = made(temporary=[temp()])
    check("before it starts", why(f, D(2018, 10, 18)), (False, "not_yet_in_force"))
    check("on its first day", why(f, D(2018, 10, 19)), (True, None))
    check("on its last day", why(f, D(2019, 3, 31)), (True, None))
    check("on the day after", why(f, D(2019, 4, 1)), (False, "temporary_period_ended"))
    check("years later", why(f, D(2024, 1, 1)), (False, "temporary_period_ended"))
    dec = V.decide(f, D(2026, 9, 12))
    check("after the withdrawal both facts are given, the expiry first", [dec.reason.value] + [r.reason.value for r in dec.also_excluded_by], ["temporary_period_ended", "withdrawn"])
    check("the end holds without the graph too", {why(f, D(2020, 1, 1), c) for c in CFGS}, {(False, "temporary_period_ended")})
    x = V.decide(f, D(2020, 1, 1)).exclusion
    check("the ledger names the first day after, the basis and the source", (x.reason_date, x.basis.value, x.by_document_id, x.reference), (D(2019, 4, 1), "stated", 1, "REF"))
    r = V.decide_range(f, D(2019, 1, 1), D(2019, 12, 31))
    check("a year that crosses the end is split at it", (r.coverage, [(s.first, s.last, s.eligible) for s in r.segments]),
          ("partly", [(D(2019, 1, 1), D(2019, 3, 31), True), (D(2019, 4, 1), D(2019, 12, 31), False)]))
    check("a range that ends on the last day is whole", V.decide_range(f, D(2019, 1, 1), D(2019, 3, 31)).coverage, "throughout")
    check("a range that starts after it is empty", V.decide_range(f, D(2019, 4, 1), D(2019, 5, 1)).coverage, "never")
    check("the entry carries the same dates", [(str(i.valid_from), str(i.valid_until)) for i in ents[0].window(EL.DEFAULT_CONFIG).intervals], [("2018-10-19", "2019-04-01")])

    # 3 uncertain ends
    f, _, _ = made(temporary=[temp(state="not_established")])
    check("an end that may have moved: supported up to the last stated day", why(f, D(2019, 3, 31)), (True, None))
    check("... and afterwards not established, which is not 'ended'", why(f, D(2019, 4, 1)), (False, "temporary_end_not_established"))
    f, _, _ = made(temporary=[temp(applied="not_applied", state="no_date_in_source", last=None)])
    check("no date in the source: no end is invented", why(f, D(2024, 1, 1)), (True, None))
    check("... and the fact is flagged", "temporary_without_established_end" in f.flags)

    # 4 a temporary provision beside a standing one
    f, ents, spans = made(temporary=[temp(applied="provision_unit", span=(A, B))])
    check("the chunk itself keeps its dates", (why(f, D(2019, 3, 31)), why(f, D(2024, 1, 1))), ((True, None), (True, None)))
    check("the provision ends", (why(spans[0][1], D(2019, 3, 31)), why(spans[0][1], D(2019, 4, 1))), ((True, None), (False, "temporary_period_ended")))
    on = {d: [e.text for e in ents if e.covers(d, EL.DEFAULT_CONFIG)] for d in (D(2019, 3, 31), D(2019, 4, 1))}
    check("within the period the whole chunk is shown", on[D(2019, 3, 31)], [TEXT])
    check("afterwards the standing text without the provision", on[D(2019, 4, 1)], [TEXT[:A] + TEXT[B:]])
    cut = [e for e in ents if e.cut][0]
    check("the cut says why", [[r.value for r in c.reasons] for c in cut.cut], [["temporary_period_ended"]])
    check("the provision starts with its chunk, on the chunk's own basis", (spans[0][0].effective_from, spans[0][0].effective_from_status.value), (D(2018, 10, 19), "assumed_issue_date"))
    check("records survive a round trip", (V.RetrievalUnit.from_dict(json.loads(json.dumps(spans[0][0].to_dict()))), V.SearchEntry.from_dict(json.loads(json.dumps(cut.to_dict())))), (spans[0][0], cut))
    f, ents, spans = made(temporary=[temp(applied="pending_embedding", span=(A, B))])
    check("a pending provision changes no text and no date", (why(f, D(2024, 1, 1)), [e.text for e in ents], spans), ((True, None), [TEXT], []))
    check("... and is flagged", "temporary_provision_not_applied" in f.flags)

    # 5 records that cannot be true
    end = dict(on=D(2019, 4, 1), basis=C.DateBasis.STATED)
    check("a temporary end needs the document that states it", raises(lambda: V.WindowEnd(reason="temporary_period_ended", **end)))
    check("a draft reason cannot close a window", raises(lambda: V.WindowEnd(reason="not_operative_draft", by_document_id=1, **end)))
    check("an unknown reason is refused", raises(lambda: V.WindowEnd(reason="expired", by_document_id=1, **end)))
    check("the old rules still hold: a replacement names its document", raises(lambda: V.WindowEnd(reason="replaced_by", **end)))
    check("a temporary end cannot make a window empty", raises(lambda: V.ValidityWindow(never_reason="temporary_period_ended")))
    check("a temporary end before the start is refused", raises(lambda: made(temporary=[temp(last="2018-01-01")])))
    check("the frozen contract does not know the new reasons", any(x.value == "temporary_period_ended" for x in C.ExclusionReason), False)

    # 6 the corpus: only the listed documents change
    src, old = V.Sources(), EL.Sources()
    moved = collections.defaultdict(set)
    for corpus, c in V.UNITS.read_chunks():
        now, was = V.windows(src.facts(c, corpus)), EL.windows(old.facts(c, corpus))
        if json.dumps([w.to_dict() for w in now]) != json.dumps([w.to_dict() for w in was]):
            moved[c["document_id"]].add(c["chunk_id"])
    check("only the drafts and the temporary circulars change", sorted(moved), [1149, 1330, 3543, 4845, 11396, 11422, 11567, 11775, 11925])
    chunks = {c["chunk_id"]: (k, c) for k, c in V.UNITS.read_chunks()}

    def real(cid, d):
        k, c = chunks[cid]
        return why(src.facts(c, k), d)
    check("11422: before, within, last day, after", [real("11422::docu-0", d) for d in (D(2018, 11, 28), D(2018, 11, 29), D(2019, 9, 1), D(2020, 6, 30), D(2020, 7, 1), D(2023, 1, 1))],
          [(False, "not_yet_in_force"), (True, None), (True, None), (True, None), (False, "temporary_period_ended"), (False, "temporary_period_ended")])
    check("3543 is never eligible", {real(i, d) for i in chunks if chunks[i][1]["document_id"] == 3543 for d in (D(2007, 5, 21), D(2015, 1, 1), D(2026, 1, 1))}, {(False, "not_operative_draft")})
    check("4243, issued after the draft 3543, stays eligible", real(next(i for i in chunks if chunks[i][1]["document_id"] == 4243), D(2009, 1, 1)), (True, None))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
