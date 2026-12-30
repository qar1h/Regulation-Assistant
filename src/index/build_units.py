"""Build the retrieval units: one per chunk, plus the S2 provision spans, each with its validity
window under every configuration.

Stages S1 and S2 of `data/notes/phase5_architecture_plan.md`. Writes `data/index/units.jsonl`, one
`RetrievalUnit.to_dict()` per line, withdrawn corpus first, then live, each in its file's order. A
chunk's provision units follow it, in the order of their spans.

- **Text:** the chunk's core text (`src.parse.chunk.core_text`), so a long clause split into parts
  is not embedded twice where its parts overlap. Nothing else in the text changes. A unit whose
  overlap was removed carries the flag `overlap_removed`; its text is `chunk.text[overlap_chars:]`.
- **Trace:** `unit_id` is the chunk id, `chunk_id` and `document_id` are kept, and `corpus` says
  which parsed file the chunk is in. Title, references and era are joined from the documents by
  id; they are not copied.
- **Windows:** from `src.retrieve.eligibility`, one per configuration. The flags record what a
  later stage must disclose (see `eligibility.FLAGS`).
- **Provision spans (S2):** from `data/parsed/provision_spans.jsonl`, rows applied as
  `provision_unit` or `replaces_chunk_unit`. The unit id is `<chunk_id>#<provision>`, `chunk_id` is
  the parent, `span` is `[start, end)` in the parent chunk's text, and the unit's text is exactly
  those characters. Its start is the overlay's, every other fact its parent's.
  - `provision_unit`: the chunk unit stays, with the flag `contains_dated_provision`. The two
    hold the same characters on purpose; `eligibility.present()` shows each character through one
    unit only (the parent, with ineligible spans cut out, or else the eligible spans alone).
  - `replaces_chunk_unit`: the provision is the whole chunk (229's 2(1) and 2(6)). No chunk unit
    is written for that chunk, so the text has one unit and one start.

Not done here: embeddings and the index (S4). The chunk and overlay files are read only.

    ./venv/Scripts/python.exe -m src.index.build_units
"""
import collections
import json
import pathlib
import sys

from src.parse.chunk import core_text
from src.retrieve.contracts import (ContractError, Corpus, RetrievalUnit, UnitKind,
                                    BoundaryConfidence, ChunkGranularity)
from src.retrieve.eligibility import ROOT, EligibilityError, Sources, windows

CHUNK_FILES = ((Corpus.WITHDRAWN, "data/parsed/chunks.jsonl"),
               (Corpus.LIVE, "data/parsed/live_chunks.jsonl"))
OUT = ROOT / "data" / "index" / "units.jsonl"


def read_chunks(root=ROOT):
    for corpus, path in CHUNK_FILES:
        text = (pathlib.Path(root) / path).read_text(encoding="utf-8")
        for line in text.splitlines():
            if line.strip():
                yield corpus, json.loads(line)


def unit_for(chunk, corpus, sources):
    facts = sources.facts(chunk, corpus)
    return RetrievalUnit(
        unit_id=chunk["chunk_id"], unit_kind=UnitKind.CHUNK, chunk_id=chunk["chunk_id"],
        document_id=chunk["document_id"], corpus=corpus, text=core_text(chunk),
        effective_from=facts.effective_from, effective_from_status=facts.effective_from_status,
        effective_from_source=facts.effective_from_source, mutable=facts.mutable,
        text_as_of=facts.text_as_of,
        boundary_confidence=BoundaryConfidence(chunk["boundary_confidence"]),
        chunk_granularity=ChunkGranularity(chunk["chunk_granularity"]),
        clause_ref=chunk["clause_ref"], windows=windows(facts), flags=facts.flags), facts


def span_unit_for(chunk, corpus, span, sources):
    """The retrieval unit of one provision span row."""
    start, end = span["start_char"], span["end_char"]
    if span["chunk_id"] != chunk["chunk_id"] or span["document_id"] != chunk["document_id"]:
        raise EligibilityError(f"{span['row_id']} does not belong to {chunk['chunk_id']}")
    if chunk["text"][start:end] != span["text"]:
        raise EligibilityError(f"{span['row_id']}: its text is not the chunk's characters {start}-{end}")
    if start < (chunk.get("overlap_chars") or 0):
        raise EligibilityError(f"{span['row_id']}: the span begins inside the repeated overlap")
    facts = sources.span_facts(chunk, corpus, span)
    return RetrievalUnit(
        unit_id=span["row_id"], unit_kind=UnitKind.PROVISION_SPAN, chunk_id=chunk["chunk_id"],
        document_id=chunk["document_id"], corpus=corpus, text=span["text"],
        effective_from=facts.effective_from, effective_from_status=facts.effective_from_status,
        effective_from_source=facts.effective_from_source, mutable=facts.mutable,
        text_as_of=facts.text_as_of,
        boundary_confidence=BoundaryConfidence(chunk["boundary_confidence"]),
        chunk_granularity=ChunkGranularity(chunk["chunk_granularity"]),
        clause_ref=chunk["clause_ref"], provision=span["provision"], span=(start, end),
        windows=windows(facts), flags=facts.flags), facts


def build(root=ROOT):
    """(units, rejected): every chunk becomes its unit(s) or a rejection with its reason."""
    sources = Sources(root)
    units, rejected, seen = [], [], set()
    for corpus, chunk in read_chunks(root):
        cid = chunk.get("chunk_id")
        seen.add(cid)
        try:
            spans = sorted(sources.spans.get(cid, ()), key=lambda r: r["start_char"])
            made = [] if sources.replaced_by_provision(cid) else [unit_for(chunk, corpus, sources)[0]]
            made += [span_unit_for(chunk, corpus, r, sources)[0] for r in spans]
            units += made
        except (ContractError, EligibilityError, KeyError, ValueError) as e:
            rejected.append((cid, f"{type(e).__name__}: {e}"))
    for r in sources.provision_rows:
        if r["chunk_id"] not in seen:
            rejected.append((r["chunk_id"], f"overlay row {r['row_id']} names no chunk"))
    return units, rejected, sources


def serialise(units):
    return "".join(json.dumps(u.to_dict(), ensure_ascii=False) + "\n" for u in units)


def main():
    units, rejected, sources = build()
    if rejected:
        for cid, why in rejected[:20]:
            print("REJECTED", cid, why)
        print(f"{len(rejected)} chunks rejected; units.jsonl not written")
        return 1
    ids = [u.unit_id for u in units]
    if len(ids) != len(set(ids)):
        print("duplicate unit ids; units.jsonl not written")
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(serialise(units), encoding="utf-8", newline="\n")

    print(f"wrote {OUT.relative_to(ROOT)}: {len(units)} units "
          f"({collections.Counter(u.corpus.value for u in units)})")
    for cfg in (w.config for w in units[0].windows):
        never = collections.Counter(u.window(cfg).never_reason.value for u in units
                                    if u.window(cfg).is_empty)
        ends = collections.Counter(u.window(cfg).end.reason.value for u in units
                                   if not u.window(cfg).is_empty and u.window(cfg).end)
        print(f"  {cfg.value}: never {dict(never)}; ends {dict(ends)}")
    print("  flags:", dict(collections.Counter(f for u in units for f in u.flags)))
    print("  closing relationships refused:",
          dict(collections.Counter(why for _, why in sources.refused_closures)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
