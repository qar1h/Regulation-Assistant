"""Index revision 2: units, search entries and Qdrant store on the eligibility of `src/retrieve/validity.py` (C91, C92).

The first index (`data/index/units.jsonl`, `search_entries.jsonl`, `qdrant/`) belongs to the frozen r7.3 record and is not
touched. This writes a second one beside it, in `data/index/v2/`:

- `units.jsonl`: every retrieval unit, the drafts too, with the windows of revision 2;
- `search_entries.jsonl`: the texts that may be ranked. A draft has none;
- `transition.json`: every unit and entry that differs from the first index, the counts of eligible entries, and the texts that
  wait for an embedding;
- `qdrant/`: the store (not in Git; built again from the two files above and the embedding cache).

**No text is embedded here and no model is loaded.** Every entry's text is one that the first index has, so every vector comes
from the cache. An entry whose text has no vector stops the build. A temporary provision whose cut text would be new stays
`pending_embedding` in `temporary_validity.jsonl`; `pending()` lists exactly those texts.

The baseline (`src/baseline/`, `data/baseline*/`) has its own chunks and vectors and is neither read nor written.

    python -m src.index.build_index_v2              # the three files
    python -m src.index.build_index_v2 --qdrant     # and the store
    python -m src.index.build_index_v2 --check      # compare the files with a fresh build
"""
import collections
import json
import sys
from datetime import date

from src.index import build_index as X
from src.index import build_search_entries as bse
from src.index import embed
from src.retrieve import validity as V
from src.retrieve.contracts import RetrievalUnit, text_sha256

ROOT = V.ROOT
DIR = ROOT / "data" / "index" / "v2"
UNITS, ENTRIES, TRANSITION, QDRANT = DIR / "units.jsonl", DIR / "search_entries.jsonl", DIR / "transition.json", DIR / "qdrant"
INDEX_VERSION = "search-index-2"
DATES = tuple(date.fromisoformat(d) for d in (
    "2007-05-20", "2007-05-21", "2008-01-24", "2009-02-18", "2009-09-30", "2009-10-01", "2018-10-19", "2018-11-28", "2018-11-29",
    "2019-03-31", "2019-04-01", "2019-05-29", "2019-12-31", "2020-01-01", "2020-06-30", "2020-07-01", "2020-12-31", "2021-01-01",
    "2023-01-01", "2025-11-27", "2025-11-28", "2026-07-30", "2026-07-31", "2026-09-12"))
"""Both sides of every date on which revision 2 can differ, and the withdrawal rounds and the snapshot."""


def rows(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def load_units(path=UNITS):
    return [V.RetrievalUnit.from_dict(r) for r in rows(path)]


def load_entries(path=ENTRIES):
    return [V.SearchEntry.from_dict(r) for r in rows(path)]


def entries_from(units, sources):
    out = [e for chunk, parent, spans in V.ENTRIES.groups(units, sources) for e in V.ENTRIES.entries_for_chunk(chunk, parent, spans)]
    if len({e.entry_id for e in out}) != len(out):
        raise V.EligibilityError("duplicate entry ids")
    return out


def build(sources=None):
    sources = sources or V.Sources()
    units = []
    for corpus, chunk in V.UNITS.read_chunks():
        cid = chunk["chunk_id"]
        spans = sorted(sources.spans.get(cid, ()), key=lambda r: r["start_char"])
        if not sources.replaced_by_provision(cid):
            units.append(V.UNITS.unit_for(chunk, corpus, sources)[0])
        units += [V.UNITS.span_unit_for(chunk, corpus, r, sources)[0] for r in spans]
    return units, entries_from(units, sources), sources


def cached_hashes():
    cache = embed.EmbeddingCache.open(embed.CACHE_DIR, embed.EmbeddingConfig.local(), create=False)
    return cache, lambda h: cache.config.cache_key(h) in cache


def pending(sources, has_vector):
    """What applying the `pending_embedding` rows would add: the entries, and which of their texts have no vector."""
    todo = [r for r in sources.temporary_rows if r["applied"] == "pending_embedding"]
    if not todo:
        return []
    s = V.Sources()
    s.spans = {k: [r for r in v if not r.get("temporary")] for k, v in s.spans.items()}
    s.attach({r["document_id"]: r for r in rows(ROOT / V.STATUS_FILE)},
             [{**r, "applied": "provision_unit"} if r in todo else r for r in s.temporary_rows])
    chunks = {c["chunk_id"]: (k, c) for k, c in V.UNITS.read_chunks()}
    out = []
    for r in todo:
        k, c = chunks[r["chunk_id"]]
        parent, spans = V.UNITS.unit_for(c, k, s), [V.UNITS.span_unit_for(c, k, x, s) for x in s.spans[r["chunk_id"]]]
        for e in V.ENTRIES.entries_for_chunk(c, parent, spans):
            out.append({"row_id": r["row_id"], "entry_id": e.entry_id, "variant": e.variant.value, "characters": len(e.text),
                        "text_hash": e.text_hash, "has_vector": has_vector(e.text_hash),
                        "from": min(i.valid_from for w in e.windows for i in w.intervals).isoformat(), "text": None if has_vector(e.text_hash) else e.text})
    return out


def transition(units, entries, sources, has_vector):
    old_units = [RetrievalUnit.from_dict(r) for r in rows(ROOT / "data/index/units.jsonl")]
    old_entries = bse.load(ROOT / "data/index/search_entries.jsonl")

    def win(u, cfg):
        w = u.window(cfg)
        return ({"never": w.never_reason.value} if w.is_empty else
                {"from": w.valid_from.isoformat(), "until": w.end.on.isoformat() if w.end else None, "ends_by": w.end.reason.value if w.end else None})
    was, now = {u.unit_id: u for u in old_units}, {u.unit_id: u for u in units}
    changed = []
    for i, u in now.items():
        o = was.get(i)
        if o is None or any(win(o, c) != win(u, c) for c in V.CONFIGS):
            cfg = V.DEFAULT_CONFIG
            changed.append({"unit_id": i, "document_id": u.document_id, "before": win(o, cfg) if o else None, "after": win(u, cfg),
                            "same_change_in_every_configuration": len({json.dumps([win(o, c) if o else None, win(u, c)]) for c in V.CONFIGS}) == 1})
    ow, nw = {e.entry_id: e for e in old_entries}, {e.entry_id: e for e in entries}

    def windows(e):
        return {w.config.value: [(str(i.valid_from), str(i.valid_until)) for i in w.intervals] for w in e.windows}
    kept = [i for i in nw if i in ow]
    known = {e.text_hash for e in old_entries}
    counts = {c.value: {d.isoformat(): [sum(e.covers(d, c) for e in old_entries), sum(e.covers(d, c) for e in entries)] for d in DATES} for c in V.CONFIGS}
    files = ["data/index/units.jsonl", "data/index/search_entries.jsonl", V.STATUS_FILE, V.TEMPORARY_FILE]
    return {
        "index_version": INDEX_VERSION, "validity_version": V.VALIDITY_VERSION,
        "why": "C91 (documents that are drafts) and C92 (provisions given for a limited time). The first index is kept unchanged",
        "inputs": {f: text_sha256((ROOT / f).read_text(encoding="utf-8")) for f in files},
        "units": {"before": len(old_units), "after": len(units), "changed": changed,
                  "removed": sorted(set(was) - set(now)), "added": sorted(set(now) - set(was)),
                  "changed_by_document": dict(sorted(collections.Counter(c["document_id"] for c in changed).items()))},
        "search_entries": {"before": len(old_entries), "after": len(entries), "removed": sorted(set(ow) - set(nw)), "added": sorted(set(nw) - set(ow)),
                           "text_changed": [i for i in kept if ow[i].text != nw[i].text],
                           "dates_changed": [{"entry_id": i, "before": windows(ow[i])[V.DEFAULT_CONFIG.value], "after": windows(nw[i])[V.DEFAULT_CONFIG.value]}
                                             for i in kept if windows(ow[i]) != windows(nw[i])],
                           "new_texts": sorted({e.text_hash for e in entries} - known)},
        "eligible_entries_before_and_after": counts,
        "vectors": {"from_cache": len(entries), "embedded": 0, "model_loaded": False},
        "waiting_for_an_embedding": pending(sources, has_vector)}


def render(items):
    return "".join(json.dumps(x.to_dict(), ensure_ascii=False) + "\n" for x in items)


def make():
    units, entries, sources = build()
    cache, has = cached_hashes()
    _, matrix = embed.vectors_for(entries, cache)          # fails on any entry without a vector
    files = {UNITS: render(units), ENTRIES: render(entries),
             TRANSITION: json.dumps(transition(units, entries, sources, has), ensure_ascii=False, indent=1) + "\n"}
    return files, entries, matrix


def main():
    files, entries, matrix = make()
    if "--check" in sys.argv:
        bad = [str(p.relative_to(ROOT)) for p, t in files.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
        print("the files are current" if not bad else f"differs: {bad}")
        return bool(bad)
    DIR.mkdir(parents=True, exist_ok=True)
    for p, t in files.items():
        p.write_text(t, encoding="utf-8", newline="\n")
        print("wrote", p.relative_to(ROOT).as_posix())
    if "--qdrant" in sys.argv:
        client = X.open_local(QDRANT)
        X.create(client, matrix.shape[1])
        X.upsert(client, entries, matrix, V.CONFIGS)
        print("store:", client.count(X.COLLECTION).count, "points")
        client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
