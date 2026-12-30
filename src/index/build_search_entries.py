"""Build the searchable entries: the exact texts ranking may see, each with the dates it is shown.

Stage S4 of `data/notes/phase5_architecture_plan.md` (§5, *Searchable text*; decisions D-S3a to
D-S3c), built before S3 (query understanding), which it does not need. Writes `data/index/search_entries.jsonl`, one `SearchEntry.to_dict()` per line.

Why: a retrieval unit's text is its chunk's core text. Three parents hold provision spans with their
own dates, so indexing `units.jsonl` directly would put text that is not eligible into dense and
BM25 ranking (12567 2C(a), 12721 I(f)(ii)) or rank 12179 item (d) twice. Masking the evidence card
after ranking is too late.

How, with no second copy of any temporal rule:

1. Read `units.jsonl` (built by `build_units` from the eligibility engine) and rebuild each unit's
   `UnitFacts` through `eligibility.Sources`. The saved windows must equal `eligibility.windows()`.
2. For each chunk, take every date on which some rule can switch for the chunk or any of its
   provision units (`eligibility.change_dates`). Between two such dates every decision is constant.
3. On each of those dates, under each configuration, call `eligibility.present()`. It returns the
   text shown for the chunk: the parent with ineligible spans cut out, or else the eligible spans
   alone, or nothing.
4. One entry per distinct shown text (`shown unit`, `cut spans`); its intervals are the dates on
   which `present()` returns exactly that text. Adjacent intervals are merged.
5. When `present()` shows several provision spans on one date (their parent is not eligible), they
   become ONE `provisions_combined` entry: their texts in source order, nothing between them, each
   part with its own unit and offsets. This only joins what `present()` decided to show; it decides
   nothing about dates (approved 2026-12-22).

Consequences:

- An ordinary chunk with no provision unit has one `whole_unit` entry whose intervals are its unit's
  window, under every configuration.
- A unit that is never eligible under any configuration has no entry (D-S3a). Its unit stays in
  `units.jsonl` with its exclusion reason, for the later complementary search over excluded
  evidence (plan §6.3); it is never promoted to answer-supporting evidence.
- Identical texts from different units are different entries with the same `text_hash`. They share
  an embedding, never a citation (`src/index/embed.py`).
- At most one entry of a chunk is searchable on any date, under every configuration. Two spans
  eligible together under an ineligible parent give one combined entry (step 5); no chunk in
  today's corpus does this, so the real collection has no such entry.

Order: chunks in `units.jsonl` order (withdrawn corpus, then live); within a chunk, by the earliest
date an entry is shown under any configuration, then by entry id.

    ./venv/Scripts/python.exe -m src.index.build_search_entries
"""
import collections
import json
import sys

from src.retrieve.contracts import (CutSpan, EntryVariant, EntryWindows, Interval,
                                    RetrievalUnit, SearchEntry, UnitKind, text_sha256)
from src.retrieve.eligibility import (CONFIGS, ROOT, EligibilityError, Shown, Sources,
                                      change_dates, present, windows)

UNITS = ROOT / "data" / "index" / "units.jsonl"
OUT = ROOT / "data" / "index" / "search_entries.jsonl"
CHUNK_FILES = ("data/parsed/chunks.jsonl", "data/parsed/live_chunks.jsonl")


class SearchEntryError(ValueError):
    """The units, facts and presentation rule cannot be turned into searchable entries."""


def _rows(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def entries_for_chunk(chunk, parent, spans, configs=CONFIGS):
    """Every searchable entry of one chunk.

    `chunk` is the parsed chunk record (its `text`, `overlap_chars`, `chunk_id`, `clause_ref`).
    `parent` is `(RetrievalUnit, UnitFacts)` for the chunk unit or None when a whole-chunk provision
    replaces it; `spans` are `(RetrievalUnit, UnitFacts)` for its provision units. Pure: reads no
    file, so synthetic chunks can be tested.
    """
    members = ([parent] if parent else []) + list(spans)
    if not members:
        return []
    cid = chunk["chunk_id"]
    for u, f in members:
        if u.chunk_id != cid or f.unit_id != u.unit_id:
            raise SearchEntryError(f"{u.unit_id} is not a unit of {cid}, or its facts are another's")
    overlap = chunk.get("overlap_chars") or 0
    dates = sorted({d for _, f in members for d in change_dates(f)})
    source_hash = text_sha256(chunk["text"])

    found = {}            # (shown unit, cut unit ids) -> accumulated facts
    for cfg in configs:
        for i, d in enumerate(dates):
            until = dates[i + 1] if i + 1 < len(dates) else None
            shown = present(parent, spans, d, cfg, overlap=overlap)
            if len(shown) > 1:
                shown = (_combine(cid, shown),)
            for s in shown:
                key = (s.unit_id, s.masked)
                rec = found.setdefault(key, {"text": s.text, "segments": s.segments,
                                             "cuts": collections.defaultdict(set),
                                             "cut_spans": {c.unit_id: c for c in s.cuts},
                                             "intervals": collections.defaultdict(list)})
                if rec["text"] != s.text or rec["segments"] != s.segments:
                    raise SearchEntryError(f"{cid}: one shown unit and cut set gave two texts")
                for c in s.cuts:
                    rec["cuts"][c.unit_id].add(c.reason)
                ivs = rec["intervals"][cfg]
                if ivs and ivs[-1][1] == d:
                    ivs[-1] = (ivs[-1][0], until)
                else:
                    ivs.append((d, until))

    by_unit = {u.unit_id: u for u, _ in members}
    out = []
    for (shown_id, masked), rec in found.items():
        if isinstance(shown_id, tuple):
            out.append(_combined_entry(chunk, shown_id, rec, by_unit, source_hash, configs))
            continue
        u = by_unit[shown_id]
        text = "".join(chunk["text"][a:b] for a, b in rec["segments"])
        if text != rec["text"]:
            raise SearchEntryError(f"{shown_id}: the shown text is not its source segments")
        cut = tuple(CutSpan(unit_id=m, provision=by_unit[m].provision, span=tuple(by_unit[m].span),
                            reasons=tuple(sorted(rec["cuts"][m], key=lambda r: r.value)))
                    for m in masked)
        included = tuple(sorted(s.unit_id for s, _ in spans
                                if shown_id != s.unit_id and s.unit_id not in masked
                                and u.unit_kind is UnitKind.CHUNK))
        if u.unit_kind is UnitKind.PROVISION_SPAN:
            included = ()
        variant = EntryVariant.SPANS_CUT if masked else EntryVariant.WHOLE_UNIT
        entry_id = shown_id if not masked else f"{shown_id}|minus:{','.join(sorted(masked))}"
        out.append(SearchEntry(
            entry_id=entry_id, variant=variant, shown_unit_id=shown_id, shown_unit_kind=u.unit_kind,
            chunk_id=cid, document_id=u.document_id, corpus=u.corpus, text=text,
            text_hash=text_sha256(text), source_text_hash=source_hash,
            source_segments=tuple(tuple(s) for s in rec["segments"]),
            windows=tuple(EntryWindows(config=c, intervals=tuple(
                Interval(valid_from=a, valid_until=b) for a, b in rec["intervals"].get(c, ())))
                for c in configs),
            included_provisions=included, cut=cut, clause_ref=u.clause_ref))

    def first(e):
        return min(i.valid_from for w in e.windows for i in w.intervals)
    return sorted(out, key=lambda e: (first(e), e.entry_id))


def _combine(cid, shown):
    """Several span-only texts `present()` shows for one chunk on one date, as one.
    `unit_id` becomes the tuple of the parts' ids in source order; the text is the parts' texts
    joined with nothing between them; segments stay one per part."""
    if any(s.masked for s in shown):
        raise SearchEntryError(f"{cid}: present() showed a cut parent beside other texts")
    parts = sorted(shown, key=lambda s: s.segments[0])
    if any(len(s.segments) != 1 for s in parts):
        raise SearchEntryError(f"{cid}: a provision shown alone must be one segment")
    segs = tuple(s.segments[0] for s in parts)
    if any(a[1] > b[0] for a, b in zip(segs, segs[1:])):
        raise SearchEntryError(f"{cid}: provisions shown together overlap: {segs}")
    return Shown(tuple(s.unit_id for s in parts), cid, parts[0].as_of,
                 "".join(s.text for s in parts), (), segs, ())


def _combined_entry(chunk, part_ids, rec, by_unit, source_hash, configs):
    cid = chunk["chunk_id"]
    for uid, (a, b) in zip(part_ids, rec["segments"]):
        u = by_unit[uid]
        if u.unit_kind is not UnitKind.PROVISION_SPAN or tuple(u.span) != (a, b) \
                or chunk["text"][a:b] != u.text:
            raise SearchEntryError(f"{uid}: not the provision span at {(a, b)} of {cid}")
    text = "".join(chunk["text"][a:b] for a, b in rec["segments"])
    if text != rec["text"]:
        raise SearchEntryError(f"{cid}: the combined text is not its source segments")
    first = by_unit[part_ids[0]]
    return SearchEntry(
        entry_id=f"{cid}|provisions:{','.join(part_ids)}",
        variant=EntryVariant.PROVISIONS_COMBINED, shown_unit_id=part_ids[0],
        shown_unit_kind=UnitKind.PROVISION_SPAN, chunk_id=cid, document_id=first.document_id,
        corpus=first.corpus, text=text, text_hash=text_sha256(text), source_text_hash=source_hash,
        source_segments=tuple(tuple(s) for s in rec["segments"]),
        windows=tuple(EntryWindows(config=c, intervals=tuple(
            Interval(valid_from=a, valid_until=b) for a, b in rec["intervals"].get(c, ())))
            for c in configs),
        included_provisions=tuple(part_ids), cut=(), clause_ref=first.clause_ref)


def load_units(root=ROOT):
    path = root / "data" / "index" / "units.jsonl"
    return [RetrievalUnit.from_dict(r) for r in _rows(path)]


def build(root=ROOT):
    """(entries, units, sources). Fails on any disagreement between the saved units and the
    eligibility engine, so stale units cannot produce stale entries."""
    sources = Sources(root)
    units = load_units(root)
    entries = []
    for chunk, parent, spans in groups(units, sources, root):
        entries += entries_for_chunk(chunk, parent, spans)
    ids = [e.entry_id for e in entries]
    if len(ids) != len(set(ids)):
        raise SearchEntryError("duplicate entry ids")
    return entries, units, sources


def groups(units, sources, root=ROOT):
    """(chunk, parent, spans) per chunk, in units.jsonl order, each unit with facts rebuilt by the
    eligibility engine and its saved windows checked against them."""
    chunks = {}
    for path in CHUNK_FILES:
        for c in _rows(root / path):
            chunks[c["chunk_id"]] = c
    span_rows = {r["row_id"]: r for rs in sources.spans.values() for r in rs}
    by_chunk = collections.OrderedDict()
    for u in units:
        by_chunk.setdefault(u.chunk_id, []).append(u)
    for cid, group in by_chunk.items():
        chunk = chunks.get(cid)
        if chunk is None:
            raise SearchEntryError(f"{cid}: in units.jsonl but in no chunk file")
        corpus = group[0].corpus
        parent, spans = None, []
        for u in group:
            if u.unit_kind is UnitKind.PROVISION_SPAN:
                f = sources.span_facts(chunk, corpus, span_rows[u.unit_id])
            else:
                f = sources.facts(chunk, corpus)
            if u.windows != windows(f):
                raise SearchEntryError(f"{u.unit_id}: saved windows differ from the eligibility "
                                       "engine; rebuild units.jsonl (python -m src.index.build_units)")
            if u.unit_kind is UnitKind.CHUNK:
                if parent is not None:
                    raise SearchEntryError(f"{cid}: two chunk units")
                parent = (u, f)
            else:
                spans.append((u, f))
        yield chunk, parent, spans


def serialise(entries):
    return "".join(json.dumps(e.to_dict(), ensure_ascii=False) + "\n" for e in entries)


def load(path=OUT):
    return [SearchEntry.from_dict(r) for r in _rows(path)]


def summary(entries, units):
    with_entry = {e.shown_unit_id for e in entries}
    texts = {e.text_hash for e in entries}
    return {
        "units": len(units),
        "units_with_entry": len(with_entry),
        "units_without_entry": len(units) - len(with_entry & {u.unit_id for u in units}),
        "entries": len(entries),
        "distinct_texts": len(texts),
        "characters_all_entries": sum(len(e.text) for e in entries),
        "characters_distinct_texts": sum(len(t) for t in {e.text_hash: e.text for e in entries}.values()),
        "by_variant": dict(collections.Counter(e.variant.value for e in entries)),
        "by_shown_kind": dict(collections.Counter(e.shown_unit_kind.value for e in entries)),
        "by_corpus": dict(collections.Counter(e.corpus.value for e in entries)),
    }


def main():
    try:
        entries, units, _ = build()
    except (SearchEntryError, EligibilityError) as e:
        print("NOT WRITTEN:", e)
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(serialise(entries), encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    for k, v in summary(entries, units).items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
