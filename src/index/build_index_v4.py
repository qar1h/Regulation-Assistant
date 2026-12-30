"""Index revision 4: revision 3 with the ends that the independent review confirmed, and without the one it rejected (S9).

The facts come from `data/parsed/temporary_validity_v2.jsonl`. `V.Sources` still knows four overlay actions; this module says what the
new register means in them:

| in the register | here |
|---|---|
| `chunk_end`, `provision_unit` | the same: an end that is enforced |
| `qualified`, `unresolved` | `not_applied`: the unit gets the flag `temporary_without_established_end` and **no end**. The flag goes with it into the evidence |
| `qualified`, `confirmed_ended`, and `recorded` | nothing: the passage tells its own end, and generation says so (`status_layer2`) |

Three texts are new. They are the entries without the ended permissions of 417, 12952 and 12977, and got their vectors in one approved run
(`data/index/v4/embedding-run/record.json`). The vectors are in a cache of their own; the first cache and that of revision 3 are only read.
Revisions 1 to 3 stay as they are. No model is loaded here, and an entry without a vector stops the build.

    python -m src.index.build_index_v4 [--qdrant]     # the files, and the store
    python -m src.index.build_index_v4 --check
"""
import json
import sys
from datetime import date

from src.index import build_index as X
from src.index import build_index_v2 as I2
from src.index import build_index_v3 as I3
from src.index import embed
from src.retrieve import validity as V
from src.retrieve.contracts import text_sha256

ROOT = V.ROOT
DIR = ROOT / "data" / "index" / "v4"
UNITS, ENTRIES, TRANSITION, QDRANT, VECTORS, RECORD = (DIR / x for x in ("units.jsonl", "search_entries.jsonl", "transition.json", "qdrant", "embeddings", "embedding-run/record.json"))
INDEX_VERSION = "search-index-4"
TEMPORARY_FILE = "data/parsed/temporary_validity_v2.jsonl"
DATES = tuple(sorted({*I3.DATES, *(date.fromisoformat(d) for d in ("2002-03-31", "2002-04-01", "2002-04-02", "2009-12-31", "2010-01-01", "2010-03-31", "2010-04-01", "2016-03-31",
                                                                  "2016-04-01", "2026-03-31", "2026-04-01", "2026-04-02"))}))
load_units = lambda path=UNITS: I2.load_units(path)
load_entries = lambda path=ENTRIES: I2.load_entries(path)


def rows(root=ROOT):
    return I2.rows(root / TEMPORARY_FILE)


def as_overlay(r):
    """The register row as an action that `V.Sources` knows, or None when it changes no unit."""
    if r["applied"] in ("chunk_end", "provision_unit"):
        return r
    if r["applied"] == "qualified" and r["valid_until"] is None:
        return {**r, "applied": "not_applied"} if r["qualification"]["certainty"] == "unresolved" else None
    if r["applied"] == "recorded" and r["valid_until"] is None:
        return None
    raise V.EligibilityError(f"{r['row_id']}: this row cannot be applied")


class Sources(V.Sources):
    """The facts of revision 2 with the reviewed register in the place of the first one."""

    def attach(self, statuses, temporary):
        super().attach(statuses, [x for r in rows() if (x := as_overlay(r))])


def cache(supplement=True):
    """The caches of revisions 1 and 3 and, unless told otherwise, the vectors of this revision's run. In memory; nothing is written."""
    a = I3.cache()
    if supplement:
        b = embed.EmbeddingCache.open(VECTORS, a.config, create=False)
        b.require_compatible()
        if set(a.vectors) & set(b.vectors):
            raise embed.CacheError("a text of this revision's run already had a vector")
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


def pending():
    """The entries whose text has no vector in the caches of revisions 1 and 3: what the approved run may encode."""
    _, entries, _ = I2.build(Sources())
    c = cache(supplement=False)
    return [e for e in entries if c.config.cache_key(e.text_hash) not in c]


def unchanged():
    """Files of revision 3 that a fresh build would write differently. Empty: nothing here reached back into it."""
    files, _, _ = I3.make()
    return [p.name for p, t in files.items() if p.read_text(encoding="utf-8") != t]


def transition(units, entries, record):
    old_u, old_e, cfg = I3.load_units(), I3.load_entries(), V.DEFAULT_CONFIG
    periods = lambda e: [[str(i.valid_from), str(i.valid_until)] for i in e.window(cfg).intervals]

    def window(u):
        w = u.window(cfg)
        return {"never": w.never_reason.value} if w.is_empty else {"from": str(w.valid_from), "until": str(w.end.on) if w.end else None, "ends_by": w.end.reason.value if w.end else None}
    ou, oe, nu, ne = {u.unit_id: u for u in old_u}, {e.entry_id: e for e in old_e}, {u.unit_id: u for u in units}, {e.entry_id: e for e in entries}
    changed = sorted(i for i in nu if i in ou and nu[i].to_dict() != ou[i].to_dict())
    gone = {"12952::clau-2.15", "12977::clau-2.14"}
    return {
        "index_version": INDEX_VERSION, "follows": I3.INDEX_VERSION, "why": "the reconciliation of the independent review: three confirmed ends applied, one rejected end removed",
        "inputs": {str(p.relative_to(ROOT)).replace("\\", "/"): text_sha256(p.read_text(encoding="utf-8")) for p in (I3.UNITS, I3.ENTRIES, ROOT / V.STATUS_FILE, ROOT / TEMPORARY_FILE, RECORD)},
        "units": {"revision_3": len(old_u), "revision_4": len(units), "removed": sorted(set(ou) - set(nu)), "added": [{"unit_id": i, **window(nu[i])} for i in sorted(set(nu) - set(ou))],
                  "changed": [{"unit_id": i, "flags_before": list(ou[i].flags), "flags_after": list(nu[i].flags), "before": window(ou[i]), "after": window(nu[i])} for i in changed]},
        "search_entries": {"revision_3": len(old_e), "revision_4": len(entries),
                           "removed": [{"entry_id": i, "why": "our copy of this live page starts on 2026-09-12, after the end of the permission in it, so the whole text is never eligible" if i in gone else "?"}
                                       for i in sorted(set(oe) - set(ne))],
                           "added": [{"entry_id": i, "text_sha256": ne[i].text_hash, "characters": len(ne[i].text), "eligible": periods(ne[i])} for i in sorted(set(ne) - set(oe))],
                           "text_changed": [i for i in ne if i in oe and ne[i].text != oe[i].text],
                           "dates_changed": [{"entry_id": i, "before": periods(oe[i]), "after": periods(ne[i])} for i in ne if i in oe and ne[i].windows != oe[i].windows]},
        "eligible_entries_in_revisions_3_4": {c.value: {str(d): [sum(e.covers(d, c) for e in es) for es in (old_e, entries)] for d in DATES} for c in V.CONFIGS},
        "vectors": {"from_earlier_caches": len(entries) - len(record["vectors"]), "from_the_approved_run": len(record["vectors"]), "model_loaded_here": False}}


def make():
    units, entries, _ = I2.build(Sources())
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    if {v["text_sha256"] for v in record["vectors"]} - {e.text_hash for e in entries}:
        raise V.EligibilityError("a text of the embedding run belongs to no entry")
    _, matrix = embed.vectors_for(entries, cache())
    return {UNITS: I2.render(units), ENTRIES: I2.render(entries), TRANSITION: json.dumps(transition(units, entries, record), ensure_ascii=False, indent=1) + "\n"}, entries, matrix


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
