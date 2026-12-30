"""S4 searchable entries: the exact texts ranking may see, and the dates each is shown.

Covers `src/index/build_search_entries.py`, the `SearchEntry` contract in
`src/retrieve/contracts.py` and `present()` in `src/retrieve/eligibility.py` (decision D-S3c: cut,
never annotate). Nothing is written: every build runs in memory.

The core check is a sweep. For every chunk (real and synthetic), every date on which some rule can
switch for it or its provision units, the day before and the day after, under all four
configurations, the entries covering that date must be exactly what `present()` shows: the same
unit, the same cut spans, the same text, and at most one of them.

    ./venv/Scripts/python.exe -m tests.test_search_entries
"""
import collections
import hashlib
import json
import pathlib
import sys
from datetime import date, timedelta

sys.path.insert(0, ".")
from src.index import build_search_entries as B                            # noqa: E402
from src.retrieve import eligibility as E                                   # noqa: E402
from src.retrieve.contracts import (BoundaryConfidence, ChunkGranularity,   # noqa: E402
                                    ContractError, Corpus, CutSpan, DateBasis,
                                    EffectiveFromSource, EffectiveFromStatus, EligibilityConfig,
                                    EntryVariant, EntryWindows, ExclusionReason, Interval,
                                    RetrievalUnit, SearchEntry, UnitKind, text_sha256)

D = date
CFG = EligibilityConfig
RSN = ExclusionReason
CONFIGS = E.CONFIGS
DAY = timedelta(days=1)


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------------------------
# Synthetic chunks
# ---------------------------------------------------------------------------------------------

DOC = 990001
TEXT = ("1. Limits on lending. (a) The first item sets a cap of 10 per cent. "
        "(b) The second item sets a floor of 5 per cent. (c) The third item is procedural.")
ITEMS = {k: (TEXT.index(f"({k})"), TEXT.index(f"({n})") - 1 if n else len(TEXT))
         for k, n in (("a", "b"), ("b", "c"), ("c", None))}


def synthetic(parent_from, spans=(), withdrawn=D(2025, 1, 1), mutable=False, text_as_of=None,
              closures=(), text=TEXT, overlap=0, parent=True, items=ITEMS, cid="clau-1"):
    """(chunk, parent, spans) for one synthetic chunk. `spans` holds (item, start or None)."""
    chunk_id = f"{DOC}::{cid}"
    chunk = {"chunk_id": chunk_id, "document_id": DOC, "text": text, "overlap_chars": overlap,
             "clause_ref": "1"}
    w = E.Withdrawal(first_on=withdrawn, last_on=withdrawn, first_reference="TEST/1",
                     last_reference="TEST/1", basis=DateBasis.STATED, multi_instrument=False)
    common = dict(document_id=DOC, corpus=Corpus.WITHDRAWN, mutable=mutable, text_as_of=text_as_of,
                  withdrawal=w, closures=tuple(closures))

    def unit(f, kind, txt, provision=None, span=None):
        return RetrievalUnit(
            unit_id=f.unit_id, unit_kind=kind, chunk_id=chunk_id, document_id=DOC,
            corpus=Corpus.WITHDRAWN, text=txt, effective_from=f.effective_from,
            effective_from_status=f.effective_from_status,
            effective_from_source=f.effective_from_source, mutable=mutable, text_as_of=text_as_of,
            boundary_confidence=BoundaryConfidence.STRUCTURAL,
            chunk_granularity=ChunkGranularity.CLAUSE, clause_ref="1", provision=provision,
            span=span, windows=E.windows(f), flags=f.flags)

    out_spans = []
    for item, start in spans:
        a, b = items[item]
        f = E.UnitFacts(unit_id=f"{chunk_id}#1({item})", effective_from=start,
                        effective_from_status=(EffectiveFromStatus.STATED_FOR_THIS_PROVISION if start
                                               else EffectiveFromStatus.START_UNKNOWN),
                        effective_from_source=EffectiveFromSource.PROVISION_OVERLAY,
                        unit_kind=UnitKind.PROVISION_SPAN, provision=f"1({item})", **common)
        out_spans.append((unit(f, UnitKind.PROVISION_SPAN, text[a:b], f"1({item})", (a, b)), f))
    par = None
    if parent:
        f = E.UnitFacts(unit_id=chunk_id, effective_from=parent_from,
                        effective_from_status=EffectiveFromStatus.STATED,
                        effective_from_source=EffectiveFromSource.COMMENCEMENT_DEFAULT,
                        contains_dated_provision=bool(spans), overlap_removed=bool(overlap), **common)
        par = (unit(f, UnitKind.CHUNK, text[overlap:]), f)
    return chunk, par, out_spans


def sweep(chunk, parent, spans, entries):
    """Mismatches between the entries and present() on every change date and its neighbours."""
    members = ([parent] if parent else []) + list(spans)
    dates = sorted({x + k * DAY for _, f in members for x in E.change_dates(f) for k in (-1, 0, 1)})
    dates += sorted({iv.valid_from + k * DAY for e in entries for w in e.windows for iv in w.intervals
                     for k in (-1, 0)} | {iv.valid_until + k * DAY for e in entries for w in e.windows
                                          for iv in w.intervals if iv.valid_until for k in (-1, 0)})
    bad = []
    for cfg in CONFIGS:
        for d in sorted(set(dates)):
            shown = E.present(parent, spans, d, cfg, overlap=chunk.get("overlap_chars") or 0)
            cover = [e for e in entries if e.covers(d, cfg)]
            want = [(s.unit_id, s.masked, s.text) for s in shown]
            if len(shown) > 1:          # several spans shown alone: one combined entry, source order
                parts = sorted(shown, key=lambda s: s.segments[0])
                want = [(tuple(s.unit_id for s in parts), (), "".join(s.text for s in parts))]
            got = [(e.cited_units if e.variant is EntryVariant.PROVISIONS_COMBINED else e.shown_unit_id,
                    tuple(sorted(c.unit_id for c in e.cut)), e.text) for e in cover]
            if want != got or len(cover) > 1:
                bad.append((chunk["chunk_id"], cfg.value, d, [w[:2] for w in want], [g[:2] for g in got]))
    return bad


def ivs(entry, cfg=CFG.DATES_AND_GRAPH):
    return [(i.valid_from, i.valid_until) for i in entry.window(cfg).intervals]


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    def raises(fn, exc):
        try:
            fn()
        except exc:
            return True
        return False

    protected = ["data/index/units.jsonl", "data/parsed/chunks.jsonl", "data/parsed/live_chunks.jsonl",
                 "data/parsed/provision_spans.jsonl", "data/eval/questions.jsonl"]
    before = {p: sha(p) for p in protected}

    # ------------------------------------------------------------------------------------------
    print("=== the contract refuses what cannot be true ===")
    good = dict(entry_id=f"{DOC}::clau-1", variant=EntryVariant.WHOLE_UNIT, shown_unit_id=f"{DOC}::clau-1",
                shown_unit_kind=UnitKind.CHUNK, chunk_id=f"{DOC}::clau-1", document_id=DOC,
                corpus=Corpus.WITHDRAWN, text="abc", text_hash=text_sha256("abc"),
                source_text_hash=text_sha256("abc"), source_segments=((0, 3),),
                windows=(EntryWindows(config=CFG.DATES_ONLY, intervals=(Interval(D(2020, 1, 1)),)),))
    check("a valid entry is accepted", SearchEntry(**good).covers(D(2021, 1, 1), CFG.DATES_ONLY))
    for label, change in [
        ("whitespace-only text", dict(text="   ", text_hash=text_sha256("   "))),
        ("empty text", dict(text="", text_hash=text_sha256(""))),
        ("a text hash that is not the text's", dict(text_hash=text_sha256("abd"))),
        ("segments that do not add up to the text", dict(source_segments=((0, 2),))),
        ("overlapping segments", dict(source_segments=((0, 2), (1, 2)))),
        ("touching segments (nothing was cut between them)", dict(source_segments=((0, 1), (1, 3)))),
        ("no interval under any configuration", dict(windows=(EntryWindows(config=CFG.DATES_ONLY),))),
        ("a whole_unit entry that cuts something", dict(cut=(CutSpan(
            unit_id=f"{DOC}::clau-1#x", provision="x", span=(5, 6), reasons=(RSN.PROVISION_NOT_YET,)),))),
        ("a spans_cut entry with no cut", dict(variant=EntryVariant.SPANS_CUT)),
        ("a unit of another chunk", dict(shown_unit_id=f"{DOC}::clau-2", entry_id=f"{DOC}::clau-2")),
        ("an entry id that is not the unit id", dict(entry_id="x")),
    ]:
        check(f"refused: {label}", raises(lambda: SearchEntry(**dict(good, **change)), ContractError))
    pa_, pc_ = f"{DOC}::clau-1#a", f"{DOC}::clau-1#c"
    comb = dict(good, entry_id=f"{DOC}::clau-1|provisions:{pa_},{pc_}",
                variant=EntryVariant.PROVISIONS_COMBINED, shown_unit_id=pa_,
                shown_unit_kind=UnitKind.PROVISION_SPAN, source_segments=((0, 1), (2, 4)),
                included_provisions=(pa_, pc_))
    check("a valid provisions_combined entry is accepted; it cites both parts, in source order",
          (SearchEntry(**comb).cited_units, SearchEntry(**comb).continuous), ((pa_, pc_), False))
    check("... two adjacent provisions may touch", SearchEntry(**dict(comb, source_segments=((0, 1), (1, 3)))).continuous,
          False)
    for label, change in [
        ("combined: one part only", dict(included_provisions=(pa_,), source_segments=((0, 3),),
                                         entry_id=f"{DOC}::clau-1|provisions:{pa_}")),
        ("combined: a segment count that is not the part count", dict(source_segments=((0, 3),))),
        ("combined: a shown unit that is not the first part", dict(shown_unit_id=pc_)),
        ("combined: the chunk unit as shown unit", dict(shown_unit_id=f"{DOC}::clau-1",
                                                        shown_unit_kind=UnitKind.CHUNK)),
        ("combined: an id that does not list the parts in order",
         dict(entry_id=f"{DOC}::clau-1|provisions:{pc_},{pa_}")),
        ("combined: a cut list", dict(cut=(CutSpan(unit_id=f"{DOC}::clau-1#b", provision="b", span=(1, 2),
                                                   reasons=(RSN.PROVISION_NOT_YET,)),))),
        ("combined: overlapping parts", dict(source_segments=((0, 2), (1, 3)))),
        ("combined: a part of another chunk", dict(included_provisions=(pa_, f"{DOC}::clau-2#c"),
                                                   entry_id=f"{DOC}::clau-1|provisions:{pa_},{DOC}::clau-2#c")),
    ]:
        check(f"refused: {label}", raises(lambda: SearchEntry(**dict(comb, **change)), ContractError))
    check("refused: adjacent intervals of one text (they must be merged)",
          raises(lambda: EntryWindows(config=CFG.DATES_ONLY, intervals=(
              Interval(D(2020, 1, 1), D(2021, 1, 1)), Interval(D(2021, 1, 1), D(2022, 1, 1)))), ContractError))
    check("refused: an empty interval", raises(lambda: Interval(D(2020, 1, 1), D(2020, 1, 1)), ContractError))
    check("JSON round trip", SearchEntry.from_dict(SearchEntry(**good).to_dict()) == SearchEntry(**good))

    # ------------------------------------------------------------------------------------------
    print("\n=== synthetic provisions: starting before, after, never; mutability; closure ===")
    ch, pa, sp = synthetic(D(2020, 1, 1), [("b", D(2021, 6, 1))])
    es = B.entries_for_chunk(ch, pa, sp)
    a, b = ITEMS["b"]
    check("a provision starting AFTER its parent: the parent without it, then the whole parent",
          [(e.entry_id, e.variant.value, ivs(e)) for e in es],
          [(f"{DOC}::clau-1|minus:{DOC}::clau-1#1(b)", "spans_cut", [(D(2020, 1, 1), D(2021, 6, 1))]),
           (f"{DOC}::clau-1", "whole_unit", [(D(2021, 6, 1), D(2025, 1, 1))])])
    check("... the cut text is exactly the source minus the span, with no note",
          (es[0].text == TEXT[:a] + TEXT[b:], es[0].source_segments, TEXT[a:b] in es[0].text),
          (True, ((0, a), (b, len(TEXT))), False))
    check("... the cut is metadata: provision, span and reason",
          [(c.provision, c.span, c.reasons) for c in es[0].cut], [("1(b)", (a, b), (RSN.PROVISION_NOT_YET,))])
    check("... the whole parent records that it includes the provision", es[1].included_provisions,
          (f"{DOC}::clau-1#1(b)",))
    check("... and the entries agree with present() everywhere", sweep(ch, pa, sp, es), [])

    ch, pa, sp = synthetic(D(2021, 1, 1), [("b", D(2020, 1, 1))])
    es = B.entries_for_chunk(ch, pa, sp)
    check("a provision starting BEFORE its parent: the item alone, then the whole parent",
          [(e.entry_id, e.shown_unit_kind.value, ivs(e)) for e in es],
          [(f"{DOC}::clau-1#1(b)", "provision_span", [(D(2020, 1, 1), D(2021, 1, 1))]),
           (f"{DOC}::clau-1", "chunk", [(D(2021, 1, 1), D(2025, 1, 1))])])
    check("... the item alone is its own characters", (es[0].text, es[0].source_segments),
          (TEXT[a:b], ((a, b),)))
    check("... and agrees with present()", sweep(ch, pa, sp, es), [])

    ch, pa, sp = synthetic(D(2020, 1, 1), [("b", None)])
    es = B.entries_for_chunk(ch, pa, sp)
    check("a provision with an unknown start: cut on every date the parent is shown, never shown itself",
          [(e.entry_id, ivs(e), TEXT[a:b] in e.text, e.cut[0].reasons) for e in es],
          [(f"{DOC}::clau-1|minus:{DOC}::clau-1#1(b)", [(D(2020, 1, 1), D(2025, 1, 1))], False,
            (RSN.PROVISION_START_UNKNOWN,))])
    check("... and agrees with present()", sweep(ch, pa, sp, es), [])

    ch, pa, sp = synthetic(D(2020, 1, 1), [("a", D(2021, 1, 1)), ("c", None)])
    es = B.entries_for_chunk(ch, pa, sp)
    check("two spans in one chunk, one later and one unknown: one text per date, cuts accumulate",
          [(e.entry_id.split("|minus:")[-1] if e.cut else "whole", ivs(e)) for e in es],
          [(f"{DOC}::clau-1#1(a),{DOC}::clau-1#1(c)", [(D(2020, 1, 1), D(2021, 1, 1))]),
           (f"{DOC}::clau-1#1(c)", [(D(2021, 1, 1), D(2025, 1, 1))])])
    check("... and agrees with present()", sweep(ch, pa, sp, es), [])

    # --- several provisions eligible while their parent is not (approved 2026-12-22): one entry
    A, C, Bi = ITEMS["a"], ITEMS["c"], ITEMS["b"]
    ida, idb, idc = (f"{DOC}::clau-1#1({k})" for k in "abc")
    comb_id = f"{DOC}::clau-1|provisions:{ida},{idc}"
    ch, pa, sp = synthetic(D(2022, 1, 1), [("a", D(2020, 1, 1)), ("c", D(2020, 1, 1))])
    es = B.entries_for_chunk(ch, pa, sp)
    check("two provisions eligible together under an ineligible parent: ONE combined entry, then the parent",
          [(e.entry_id, e.variant.value, ivs(e)) for e in es],
          [(comb_id, "provisions_combined", [(D(2020, 1, 1), D(2022, 1, 1))]),
           (f"{DOC}::clau-1", "whole_unit", [(D(2022, 1, 1), D(2025, 1, 1))])])
    e0 = es[0]
    check("... text = (a) then (c), source order, nothing between them and no note",
          (e0.text == TEXT[A[0]:A[1]] + TEXT[C[0]:C[1]], TEXT[Bi[0]:Bi[1]] in e0.text, "omitted" in e0.text),
          (True, False, False))
    check("... each part keeps its own unit, provision and exact offsets",
          (e0.cited_units, e0.source_segments, e0.included_provisions, e0.cut), ((ida, idc), (A, C), (ida, idc), ()))
    check("... boundaries are metadata: two pieces, never one continuous quotation",
          (e0.continuous, [(u, src, txt) for u, src, txt in e0.pieces()]),
          (False, [(ida, A, (0, A[1] - A[0])), (idc, C, (A[1] - A[0], A[1] - A[0] + C[1] - C[0]))]))
    check("... every piece is the source text at its offsets and its unit's own text",
          all(e0.text[t[0]:t[1]] == TEXT[s_[0]:s_[1]] == {u.unit_id: u for u, _ in sp}[uid].text
              for uid, s_, t in e0.pieces()))
    check("... and agrees with present() on every change date ±1, all configurations", sweep(ch, pa, sp, es), [])

    ch, pa, sp = synthetic(D(2022, 1, 1), [("a", D(2020, 1, 1)), ("c", D(2020, 6, 1))])
    es = B.entries_for_chunk(ch, pa, sp)
    check("different start dates: (a) alone, then (a)+(c) combined, then the whole parent",
          [(e.entry_id, ivs(e)) for e in es],
          [(ida, [(D(2020, 1, 1), D(2020, 6, 1))]), (comb_id, [(D(2020, 6, 1), D(2022, 1, 1))]),
           (f"{DOC}::clau-1", [(D(2022, 1, 1), D(2025, 1, 1))])])
    check("... at most one entry of the chunk on every date, the day before and after each change",
          sweep(ch, pa, sp, es), [])
    check("... the transition to the parent: on its first day only the parent, which includes both",
          ([e.entry_id for e in es if e.covers(D(2022, 1, 1), CFG.DATES_AND_GRAPH)],
           [e.entry_id for e in es if e.covers(D(2021, 12, 31), CFG.DATES_AND_GRAPH)], es[2].included_provisions),
          ([f"{DOC}::clau-1"], [comb_id], (ida, idc)))

    ch, pa, sp = synthetic(D(2022, 1, 1), [("a", D(2020, 1, 1)), ("b", None), ("c", D(2020, 6, 1))])
    es = B.entries_for_chunk(ch, pa, sp)
    check("a provision unknown throughout: never shown, alone, combined or in the parent",
          [(e.entry_id, ivs(e)) for e in es],
          [(ida, [(D(2020, 1, 1), D(2020, 6, 1))]), (comb_id, [(D(2020, 6, 1), D(2022, 1, 1))]),
           (f"{DOC}::clau-1|minus:{idb}", [(D(2022, 1, 1), D(2025, 1, 1))])])
    check("... its text is in no entry", [e.entry_id for e in es if TEXT[Bi[0]:Bi[1]] in e.text], [])
    check("... the parent after it has three segments, the combined entry two, all exact",
          [(e.source_segments, all(e.text[t[0]:t[1]] == TEXT[s_[0]:s_[1]] for _, s_, t in e.pieces()))
           for e in es],
          [((A,), True), ((A, C), True), (((0, Bi[0]), (Bi[1], len(TEXT))), True)])
    check("... and agrees with present()", sweep(ch, pa, sp, es), [])

    touching = {"a": (A[0], A[1] + 1), "b": (A[1] + 1, Bi[1]), "c": C}
    ch, pa, sp = synthetic(D(2022, 1, 1), [("a", D(2020, 1, 1)), ("b", D(2020, 1, 1))], items=touching)
    es = B.entries_for_chunk(ch, pa, sp)
    check("two adjacent provisions combine with touching segments, one piece each",
          (es[0].source_segments, len(es[0].pieces()), es[0].text == TEXT[A[0]:Bi[1]]),
          ((touching["a"], touching["b"]), 2, True))
    check("... and agree with present()", sweep(ch, pa, sp, es), [])

    ch, pa, sp = synthetic(D(2022, 1, 1), [("a", D(2019, 1, 1)), ("c", D(2019, 1, 1))],
                           mutable=True, text_as_of=D(2021, 3, 1))
    es = B.entries_for_chunk(ch, pa, sp)
    check("combined, mutable text: nothing before text_as_of",
          [(e.entry_id, ivs(e)) for e in es],
          [(comb_id, [(D(2021, 3, 1), D(2022, 1, 1))]), (f"{DOC}::clau-1", [(D(2022, 1, 1), D(2025, 1, 1))])])
    check("... and agrees with present()", sweep(ch, pa, sp, es), [])
    stated_c = E.Closure(by_document_id=DOC + 1, on=D(2021, 1, 1), basis=DateBasis.STATED, reference=None)
    # A closure cannot precede the parent's own start (the engine refuses it), so the closure case
    # uses a chunk whose parent unit is replaced by its provisions.
    ch, pa, sp = synthetic(D(2022, 1, 1), [("a", D(2020, 1, 1)), ("c", D(2020, 1, 1))], closures=[stated_c],
                           parent=False)
    es = B.entries_for_chunk(ch, pa, sp)
    check("combined, closed by a stated replacement: ends under the graph configurations only; "
          "under dates_only it ends at the withdrawal",
          {cfg.value: [ivs(e, cfg) for e in es] for cfg in CONFIGS},
          {"dates_only": [[(D(2020, 1, 1), D(2025, 1, 1))]],
           "dates_and_graph": [[(D(2020, 1, 1), D(2021, 1, 1))]],
           "dates_and_graph_assumed_dates": [[(D(2020, 1, 1), D(2021, 1, 1))]],
           "sensitivity_unverified_closures": [[(D(2020, 1, 1), D(2021, 1, 1))]]})
    check("... and agrees with present()", sweep(ch, pa, sp, es), [])

    ch, pa, sp = synthetic(D(2020, 1, 1), [("b", D(2019, 1, 1))], mutable=True, text_as_of=D(2023, 3, 1))
    es = B.entries_for_chunk(ch, pa, sp)
    check("mutable text: an earlier provision start cannot open the text before text_as_of",
          [(e.entry_id, ivs(e)) for e in es], [(f"{DOC}::clau-1", [(D(2023, 3, 1), D(2025, 1, 1))])])
    check("... and agrees with present()", sweep(ch, pa, sp, es), [])
    ch, pa, sp = synthetic(D(2020, 1, 1), [("b", D(2019, 1, 1))], mutable=True, text_as_of=D(2026, 9, 6))
    check("mutable text captured after the withdrawal: no entry at all, through any variant",
          B.entries_for_chunk(ch, pa, sp), [])

    stated = E.Closure(by_document_id=DOC + 1, on=D(2023, 1, 1), basis=DateBasis.STATED, reference=None)
    assumed = E.Closure(by_document_id=DOC + 2, on=D(2022, 1, 1), basis=DateBasis.ASSUMED_FROM_ISSUE_DATE,
                        reference=None)
    ch, pa, sp = synthetic(D(2020, 1, 1), [("b", D(2021, 6, 1))], closures=[assumed, stated])
    es = B.entries_for_chunk(ch, pa, sp)
    check("closures end every variant, only under configurations that admit their basis",
          {cfg.value: [ivs(e, cfg) for e in es] for cfg in CONFIGS},
          {"dates_only": [[(D(2020, 1, 1), D(2021, 6, 1))], [(D(2021, 6, 1), D(2025, 1, 1))]],
           "dates_and_graph": [[(D(2020, 1, 1), D(2021, 6, 1))], [(D(2021, 6, 1), D(2023, 1, 1))]],
           "dates_and_graph_assumed_dates": [[(D(2020, 1, 1), D(2021, 6, 1))], [(D(2021, 6, 1), D(2022, 1, 1))]],
           "sensitivity_unverified_closures": [[(D(2020, 1, 1), D(2021, 6, 1))], [(D(2021, 6, 1), D(2022, 1, 1))]]})
    check("... and agrees with present()", sweep(ch, pa, sp, es), [])

    ch, pa, sp = synthetic(D(2020, 1, 1), [("b", D(2021, 6, 1))], overlap=10)
    es = B.entries_for_chunk(ch, pa, sp)
    check("a part with removed overlap: segments start after the overlap and stay exact",
          (es[0].source_segments, es[1].source_segments, es[1].text == TEXT[10:]),
          (((10, a), (b, len(TEXT))), ((10, len(TEXT)),), True))

    only = "   (a) The only item.   "
    ch, pa, sp = synthetic(D(2020, 1, 1), [("a", None)], text=only, items={"a": (3, 21)})
    check("a cut that leaves only whitespace is refused, never indexed",
          raises(lambda: B.entries_for_chunk(ch, pa, sp), ContractError))
    ch, pa, sp = synthetic(D(2020, 1, 1), [("b", None)], parent=False)
    check("a never-eligible unit on its own yields no entry", B.entries_for_chunk(ch, pa, sp), [])

    # ------------------------------------------------------------------------------------------
    print("\n=== the real collection: determinism and counts ===")
    entries, units, sources = B.build()
    again, _, _ = B.build()
    saved = B.OUT.read_text(encoding="utf-8")
    check("search_entries.jsonl equals a fresh build, byte for byte", saved == B.serialise(entries))
    check("two builds give identical entries, ids, hashes and order", B.serialise(again) == B.serialise(entries))
    check("the saved file loads through the contract", [e.entry_id for e in B.load()] == [e.entry_id for e in entries])
    s = B.summary(entries, units)
    check("counts: 9,482 units, 5,013 entries, 4,441 distinct texts, 4,469 units with no entry",
          (s["units"], s["entries"], s["distinct_texts"], s["units_without_entry"]), (9482, 5013, 4441, 4469))
    check("variants: 5,011 whole units (one a provision span), 2 with spans cut",
          (s["by_variant"], s["by_shown_kind"]), ({"whole_unit": 5011, "spans_cut": 2},
                                                  {"chunk": 5012, "provision_span": 1}))
    ids = [e.entry_id for e in entries]
    check("entry ids are unique", len(ids), len(set(ids)))
    order = {u.chunk_id: i for i, u in reversed(list(enumerate(units)))}
    first = lambda e: min(i.valid_from for w in e.windows for i in w.intervals)          # noqa: E731
    check("order: chunks as in units.jsonl, then first date, then id",
          [(order[e.chunk_id], first(e), e.entry_id) for e in entries] ==
          sorted((order[e.chunk_id], first(e), e.entry_id) for e in entries))
    with_entry = {e.shown_unit_id for e in entries}
    never = collections.Counter(u.window(CFG.DATES_ONLY).never_reason.value for u in units
                                if u.unit_id not in with_entry)
    check("units with no entry are exactly the never-eligible ones, by reason",
          (dict(never), all(all(u.window(c).is_empty for c in CONFIGS) for u in units if u.unit_id not in with_entry)),
          ({"text_newer_than_date": 4200, "start_date_unknown": 263, "provision_start_unknown": 4,
            "content_incomplete": 2}, True))
    check("every unit eligible under some configuration has an entry, or is shown inside one",
          [u.unit_id for u in units if any(not u.window(c).is_empty for c in CONFIGS)
           and u.unit_id not in with_entry and not any(u.unit_id in e.included_provisions for e in entries)], [])

    print("\n=== every window is what present() shows, on every change date ±1, all four configurations ===")
    bad, n = [], 0
    by_chunk = collections.defaultdict(list)
    for e in entries:
        by_chunk[e.chunk_id].append(e)
    groups = list(B.groups(units, sources))
    for chunk, parent, spans in groups:
        n += 1
        bad += sweep(chunk, parent, spans, by_chunk.get(chunk["chunk_id"], []))
    check(f"{n} chunks swept: entries = present(), at most one per chunk per date", bad[:5], [])
    chunks = {c["chunk_id"]: c for c, _, _ in groups}

    print("\n=== the expected special cases ===")
    E_ = {e.entry_id: e for e in entries}
    for cfg in CONFIGS:
        check(f"[{cfg.value}] 12179 3.1(d) alone 2022-04-01 to 2022-09-30; the full parent from 2022-10-01",
              (ivs(E_["12179::clau-9#3.1(d)"], cfg), ivs(E_["12179::clau-9"], cfg)),
              ([(D(2022, 4, 1), D(2022, 10, 1))], [(D(2022, 10, 1), D(2025, 11, 28))]))
    check("12179: the parent includes 3.1(d), cuts nothing; no variant of clau-9 lacks (d)",
          (E_["12179::clau-9"].included_provisions, E_["12179::clau-9"].cut,
           sorted(e.entry_id for e in entries if e.chunk_id == "12179::clau-9")),
          (("12179::clau-9#3.1(d)",), (), ["12179::clau-9", "12179::clau-9#3.1(d)"]))
    for cid, span in (("12567::clau-4", "12567::clau-4#2C(a)"), ("12721::clau-2.2", "12721::clau-2.2#I(f)(ii)")):
        es = [e for e in entries if e.chunk_id == cid]
        u = next(x for x in units if x.unit_id == span)
        check(f"{cid}: one entry, without {span.split('#')[1]}, over the parent's whole window",
              [(e.entry_id, e.variant.value, u.text in e.text, [c.reasons for c in e.cut],
                {c.value: ivs(e, c) for c in CONFIGS} == {c.value: [(next(x for x in units if x.unit_id == cid)
                                                                     .window(c).valid_from,
                                                                     next(x for x in units if x.unit_id == cid)
                                                                     .window(c).valid_until)] for c in CONFIGS})
               for e in es],
              [(f"{cid}|minus:{span}", "spans_cut", False, [(RSN.PROVISION_START_UNKNOWN,)], True)])
    check("cut lengths (exact cut; the join keeps both surrounding spaces)",
          (len(E_["12567::clau-4|minus:12567::clau-4#2C(a)"].text),
           len(E_["12721::clau-2.2|minus:12721::clau-2.2#I(f)(ii)"].text)), (1568, 2862))
    check("229 2(1) and 2(6), start unknown, have no entry and nothing stands in for them",
          [e.entry_id for e in entries if e.chunk_id in ("229::clau-2", "229::clau-16")], [])

    print("\n=== invariants over the whole collection ===")
    unknown = [u for u in units if u.unit_kind is UnitKind.PROVISION_SPAN and u.window(CFG.DATES_ONLY).is_empty]
    check("no unknown-start provision text is in any entry, on any date",
          [(u.unit_id, e.entry_id) for u in unknown for e in entries if u.text in e.text], [])
    units_by = {u.unit_id: u for u in units}

    def unit_ivs(u, c):
        w = u.window(c)
        return [] if w.is_empty else [(w.valid_from, w.valid_until)]
    ordinary = [e for e in entries if e.variant is EntryVariant.WHOLE_UNIT and not e.included_provisions
                and e.shown_unit_kind is UnitKind.CHUNK]
    check(f"ordinary entries ({len(ordinary)}) equal their units: text and the one window per configuration",
          [e.entry_id for e in ordinary if e.text != units_by[e.shown_unit_id].text
           or any(ivs(e, c) != unit_ivs(units_by[e.shown_unit_id], c) for c in CONFIGS)], [])
    facts = {}
    for chunk, parent, spans in groups:
        for u, f in ([parent] if parent else []) + spans:
            facts[u.unit_id] = f
    check("mutable text: no entry opens before its text_as_of; no mutable withdrawn document has an entry",
          ([e.entry_id for e in entries for c in CONFIGS for i in e.window(c).intervals
            if facts[e.shown_unit_id].mutable and i.valid_from < facts[e.shown_unit_id].text_as_of],
           sorted({e.document_id for e in entries if facts[e.shown_unit_id].mutable and e.corpus is Corpus.WITHDRAWN})),
          ([], []))
    late = []
    for e in entries:
        f = facts[e.shown_unit_id]
        for c in CONFIGS:
            limits = [f.withdrawal.first_on] if f.withdrawal else []
            limits += [x.on for x in E.allowed_closures(f, c)]
            for i in e.window(c).intervals:
                if limits and (i.valid_until is None or i.valid_until > min(limits)):
                    late.append((e.entry_id, c.value))
    check("no entry is shown on or after its document's first withdrawal or an admitted closure", late, [])
    check("live entries: one open interval from the snapshot date (text_as_of); withdrawn entries all close",
          ({tuple(ivs(e, c)) for e in entries if e.corpus is Corpus.LIVE for c in CONFIGS},
           [e.entry_id for e in entries if e.corpus is Corpus.WITHDRAWN for c in CONFIGS
            for i in e.window(c).intervals if i.valid_until is None]),
          ({((D(2026, 9, 12), None),)}, []))
    check("every entry's text is exactly its source segments of the parent chunk, whose hash it records",
          [e.entry_id for e in entries if e.text != "".join(chunks[e.chunk_id]["text"][a:b] for a, b in e.source_segments)
           or e.source_text_hash != text_sha256(chunks[e.chunk_id]["text"])], [])
    check("no generated annotation exists to leak: present() has no mask note any more",
          (hasattr(E, "MASK"), sum("not shown as in force" in e.text or "its start is not stated" in e.text
                                   for e in entries)), (False, 0))
    check("no empty or whitespace-only entry", [e.entry_id for e in entries if not e.text.strip()], [])

    print("\n=== identical texts: one embedding, separate evidence ===")
    by_hash = collections.defaultdict(list)
    for e in entries:
        by_hash[e.text_hash].append(e)
    shared = {h: es for h, es in by_hash.items() if len(es) > 1}
    check("shared texts are carried by distinct entries (ids, units, chunks)",
          all(len({e.entry_id for e in es}) == len({e.shown_unit_id for e in es}) == len(es) for es in shared.values()))
    from src.index.embed import EmbeddingConfig
    cfg_e = EmbeddingConfig(model_id="m", revision="r", weights_file="w", weights_sha256=None)
    check("... and every entry of a shared text has the same cache key",
          all(len({cfg_e.cache_key(e.text_hash) for e in es}) == 1 for es in shared.values()))
    check(f"{len(shared)} texts are shared by {sum(len(v) for v in shared.values())} entries "
          f"(5,013 entries - 4,441 texts = 572 reuses)", sum(len(v) - 1 for v in shared.values()), 572)
    check("some shared texts span documents, with different windows (citations must stay apart)",
          any(len({e.document_id for e in es}) > 1 and len({tuple(ivs(e)) for e in es}) > 1 for es in shared.values()))

    check("protected inputs are byte-identical after every build in this run", {p: sha(p) for p in protected}, before)
    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    for f_ in failures:
        print("  -", f_)
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
