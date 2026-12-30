"""Index revision 3: revision 2 with the two temporary provisions that waited for an embedding (C92, documents 11442 and 11949).

Revision 2 kept both texts whole after their permission had lapsed, with the flag `temporary_provision_not_applied`, because the
text without the lapsed words had no vector. The review approved one run of the encoder for exactly these two texts; its record is
`data/index/v3/embedding-run/record.json`. The rows named there are applied here, and no others: `temporary_validity.jsonl` still
says `pending_embedding`, as it did when it was reviewed.

| file in `data/index/v3/` | holds |
|---|---|
| `units.jsonl`, `search_entries.jsonl` | as in revision 2, with two more units and two more entries |
| `transition.json` | the differences from revision 2, and the eligible entries in all three revisions |
| `embeddings/` | the two new vectors, a cache of its own. The first cache is only read |
| `qdrant/` | the store (not in Git) |

Revisions 1 and 2 stay as they are. No model is loaded here. An entry without a vector in one of the two caches stops the build.

    python -m src.index.build_index_v3 [--qdrant]     # the files, and the store
    python -m src.index.build_index_v3 --check
"""
import json
import sys
from datetime import date

from src.index import build_index as X
from src.index import build_index_v2 as I2
from src.index import embed
from src.retrieve import validity as V
from src.retrieve.contracts import text_sha256

ROOT = V.ROOT
DIR = ROOT / "data" / "index" / "v3"
UNITS, ENTRIES, TRANSITION, QDRANT, VECTORS, RECORD = (DIR / x for x in ("units.jsonl", "search_entries.jsonl", "transition.json", "qdrant", "embeddings", "embedding-run/record.json"))
INDEX_VERSION = "search-index-3"
DATES = tuple(sorted({*I2.DATES, date(2018, 12, 28), date(2020, 8, 13), date(2023, 3, 31), date(2023, 4, 1)}))
load_units = lambda path=UNITS: I2.load_units(path)
load_entries = lambda path=ENTRIES: I2.load_entries(path)


def applied_rows():
    """{row id: SHA-256 of the text that is left} from the record of the approved run."""
    return {v["row_id"]: v["text_sha256"] for v in json.loads(RECORD.read_text(encoding="utf-8"))["vectors"]}


class Sources(V.Sources):
    """The facts of revision 2, with the rows of the approved run applied as provisions."""

    def attach(self, statuses, temporary):
        now = applied_rows()
        rows = [{**r, "applied": "provision_unit"} if r["row_id"] in now and r["applied"] == "pending_embedding" else r for r in temporary]
        if sum(r["row_id"] in now and r["applied"] == "provision_unit" for r in rows) != len(now):
            raise V.EligibilityError("a row of the embedding run is not in the register")
        super().attach(statuses, rows)


def cache():
    """The first cache with the vectors of the supplement beside it, in memory. Neither is written."""
    config = embed.EmbeddingConfig.local()
    a, b = (embed.EmbeddingCache.open(d, config, create=False) for d in (embed.CACHE_DIR, VECTORS))
    b.require_compatible()
    both = set(a.vectors) & set(b.vectors)
    if both:
        raise embed.CacheError(f"{len(both)} keys are in both caches")
    a.vectors.update(b.vectors)
    return a


def vectors(entries, config=None):
    """text_hash -> float64 vector, for `DenseSearcher`."""
    import numpy as np
    c = cache()
    if config is not None and config.fingerprint != c.config.fingerprint:
        raise embed.CacheError("another embedding configuration")
    _, m = embed.vectors_for(entries, c)
    return {e.text_hash: np.asarray(row, dtype=np.float64) for e, row in zip(entries, m)}


def transition(units, entries):
    from src.index import build_search_entries as bse
    old_u, old_e, first = I2.load_units(), I2.load_entries(), bse.load()
    cfg = V.DEFAULT_CONFIG
    periods = lambda e: [[str(i.valid_from), str(i.valid_until)] for i in e.window(cfg).intervals]
    window = lambda u: {"from": str(u.window(cfg).valid_from), "until": str(u.window(cfg).end.on) if u.window(cfg).end else None, "ends_by": u.window(cfg).end.reason.value if u.window(cfg).end else None}
    ou, oe, nu, ne = {u.unit_id: u for u in old_u}, {e.entry_id: e for e in old_e}, {u.unit_id: u for u in units}, {e.entry_id: e for e in entries}
    touched = lambda new, old: sorted(i for i in new if i in old and new[i].to_dict() != old[i].to_dict())
    return {
        "index_version": INDEX_VERSION, "follows": I2.INDEX_VERSION, "why": "C92: the two provisions that waited for an embedding, applied after the approved run",
        "inputs": {str(p.relative_to(ROOT)).replace("\\", "/"): text_sha256(p.read_text(encoding="utf-8")) for p in (I2.UNITS, I2.ENTRIES, ROOT / V.STATUS_FILE, ROOT / V.TEMPORARY_FILE, RECORD)},
        "units": {"revision_1": len(I2.rows(ROOT / "data/index/units.jsonl")), "revision_2": len(old_u), "revision_3": len(units), "removed": sorted(set(ou) - set(nu)),
                  "added": [{"unit_id": i, **window(nu[i])} for i in sorted(set(nu) - set(ou))], "changed": [{"unit_id": i, "flags_before": list(ou[i].flags), "flags_after": list(nu[i].flags)} for i in touched(nu, ou)]},
        "search_entries": {"revision_1": len(first), "revision_2": len(old_e), "revision_3": len(entries), "removed": sorted(set(oe) - set(ne)),
                           "added": [{"entry_id": i, "text_sha256": ne[i].text_hash, "characters": len(ne[i].text), "eligible": periods(ne[i])} for i in sorted(set(ne) - set(oe))],
                           "text_changed": [i for i in ne if i in oe and ne[i].text != oe[i].text],
                           "dates_changed": [{"entry_id": i, "before": periods(oe[i]), "after": periods(ne[i])} for i in ne if i in oe and ne[i].windows != oe[i].windows]},
        "eligible_entries_in_revisions_1_2_3": {c.value: {str(d): [sum(e.covers(d, c) for e in es) for es in (first, old_e, entries)] for d in DATES} for c in V.CONFIGS},
        "vectors": {"from_the_first_cache": len(entries) - len(applied_rows()), "from_the_approved_run": len(applied_rows()), "model_loaded_here": False}}


def make():
    units, entries, sources = I2.build(Sources())
    texts = {e.text_hash for e in entries}
    if set(applied_rows().values()) - texts:
        raise V.EligibilityError("a text of the embedding run belongs to no entry")
    _, matrix = embed.vectors_for(entries, cache())
    return {UNITS: I2.render(units), ENTRIES: I2.render(entries), TRANSITION: json.dumps(transition(units, entries), ensure_ascii=False, indent=1) + "\n"}, entries, matrix


def main():
    files, entries, matrix = make()
    if "--check" in sys.argv:
        bad = [p.name for p, t in files.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
        print("the files are current" if not bad else f"differs: {bad}")
        return bool(bad)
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
