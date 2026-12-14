"""Null-rate audit for every extracted field, overall and by era.

Motivation: C11 was the second silent parser failure to surface late. Both had
the same shape -- a field quietly returning null for a whole class of documents
because a format had changed, with nothing failing and nothing logged.

**Nulls clustering in a time period is the signature of an unnoticed format
change.** A field that is 5% null spread evenly is missing data; a field that
is 0% null after 2012 and 90% null before it is a parser that only understands
one era. The concentration statistic below is what separates them.

Covers both corpora (281 withdrawn + 13 live = 294) because the live set is
exactly where the last format change was found.

    python -m src.parse.null_audit
"""
import json
import pathlib

import pandas as pd

DOCS = pathlib.Path("data/parsed/documents.jsonl")
LIVE = pathlib.Path("data/parsed/live_documents.jsonl")
OUT = pathlib.Path("data/notes/null_audit.csv")

# Fields that are legitimately absent most of the time. Audited and reported,
# but not candidates for a threshold -- a null here carries information.
EXPECTED_SPARSE = {
    "repeal_banner",        # only 2 documents in the whole corpus have one
    "banner_target_id",
    "watermark",            # absent on live documents by definition
    "mutable_reason",       # null exactly when immutable
    "pdf_shell_reason",
    "detected_status", "detected_mutable", "provenance", "source_file",
    "effective_date",
    # exist only in the withdrawn corpus; null for all 13 live docs by design
    "withdrawal_list_date", "excluded",
}
SKIP = {"text", "url", "id"}


def load():
    rows = []
    for path, corpus in ((DOCS, "withdrawn"), (LIVE, "live")):
        if not path.exists():
            continue
        for r in (json.loads(l) for l in path.open(encoding="utf-8")):
            r["_corpus"] = corpus
            rows.append(r)
    return pd.DataFrame(rows)


def is_null(v):
    if v is None:
        return True
    if isinstance(v, float) and pd.isna(v):
        return True
    if isinstance(v, str) and not v.strip():
        return True
    if isinstance(v, (list, dict)) and len(v) == 0:
        return False        # an empty list is a real answer, not a null
    return False


def main():
    d = load()
    d = d[~d.get("is_pdf_shell", False).fillna(False).astype(bool)]
    d["era"] = d.era.fillna("(no date)").replace("", "(no date)")
    eras = sorted(d.era.unique())
    # The "(no date)" bucket is DEFINED by issue_date being null, so counting
    # it in the clustering test makes every date field trivially "clustered".
    # Excluded from the spread statistic, still shown in the per-era detail.
    real_eras = [e for e in eras if e != "(no date)"]

    fields = [c for c in d.columns if not c.startswith("_") and c not in SKIP]
    rows = []
    for f in fields:
        nulls = d[f].map(is_null)
        by_era = d.assign(_n=nulls).groupby("era")["_n"].agg(["sum", "count"])
        by_era["rate"] = by_era["sum"] / by_era["count"]
        # concentration: how lopsided is the null distribution across eras?
        # 1.0 = every null sits in one era, 0.0 = perfectly even.
        present = by_era[(by_era["count"] > 0) & (by_era.index.isin(real_eras))]
        concentration = 0.0
        if nulls.sum() > 0 and len(present) > 1:
            share = present["sum"] / nulls.sum()
            concentration = float(share.max())
        rows.append({
            "field": f,
            "null_rate": float(nulls.mean()),
            "nulls": int(nulls.sum()),
            "n": int(len(d)),
            "worst_era": present["rate"].idxmax() if len(present) else "",
            "worst_era_rate": float(present["rate"].max()) if len(present) else 0.0,
            "best_era_rate": float(present["rate"].min()) if len(present) else 0.0,
            "concentration": concentration,
            "expected_sparse": f in EXPECTED_SPARSE,
            **{f"era::{e}": float(by_era["rate"].get(e, 0.0)) for e in eras},
        })
    a = pd.DataFrame(rows).sort_values("null_rate", ascending=False)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    a.to_csv(OUT, index=False)

    print(f"documents audited: {len(d)}  "
          f"({int((d._corpus=='withdrawn').sum())} withdrawn + "
          f"{int((d._corpus=='live').sum())} live, PDF shells excluded)")
    print()
    core = a[~a.expected_sparse]
    print("=== NULL RATE BY FIELD (core fields) ===")
    print(core[["field", "null_rate", "nulls", "n", "worst_era",
                "worst_era_rate", "best_era_rate"]]
          .assign(null_rate=lambda x: (x.null_rate * 100).round(1),
                  worst_era_rate=lambda x: (x.worst_era_rate * 100).round(0),
                  best_era_rate=lambda x: (x.best_era_rate * 100).round(0))
          .to_string(index=False))
    print()
    print("=== EXPECTED-SPARSE fields (null carries information) ===")
    print(a[a.expected_sparse][["field", "null_rate", "nulls"]]
          .assign(null_rate=lambda x: (x.null_rate * 100).round(1)).to_string(index=False))
    print()

    # the actual point of the exercise
    suspects = core[(core.nulls > 0) &
                    ((core.worst_era_rate - core.best_era_rate) >= 0.30)]
    print("=== FLAGGED: nulls cluster by era (possible format change) ===")
    if len(suspects) == 0:
        print("  none")
    for _, r in suspects.iterrows():
        print(f"  {r.field}: {r.null_rate:.1%} overall, "
              f"{r.worst_era_rate:.0%} in {r.worst_era} vs "
              f"{r.best_era_rate:.0%} in the best era "
              f"(spread {r.worst_era_rate - r.best_era_rate:.0%})")
    print()
    print("=== per-era detail for flagged fields ===")
    cols = ["field"] + [c for c in a.columns if c.startswith("era::")]
    if len(suspects):
        t = suspects[cols].set_index("field")
        t.columns = [c.replace("era::", "") for c in t.columns]
        print((t * 100).round(0).astype(int).to_string())
    print(f"\nwrote {OUT}")
    return a


if __name__ == "__main__":
    main()
