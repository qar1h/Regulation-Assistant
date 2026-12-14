"""Build data/lists/pilot_40.csv -- the era-stratified 40-document pilot.

Replaces the topic-filtered digital-lending pilot. Era variation is the real
risk to the parser; topic filtering does not exercise it.

Composition (40 docs, no document counted twice):
     3  digital lending chain (12848, 12382, 12514) -- the worked example
     6  x 5 era bands: 1998-2003, 2004-2007, 2008-2011, 2012-2015, 2016-2025
     3  mutable Master Directions carrying update stamps
     2  PDF shells   -- the parser must REJECT these
     2  no-watermark docs -- official list says withdrawn, page is unmarked

    python -m src.collect.build_pilot_40
"""
import json
import pathlib

import pandas as pd

DOCS = pathlib.Path("data/parsed/documents.jsonl")
OUT = pathlib.Path("data/lists/pilot_40.csv")

SEED = 20260907
DL_CHAIN = [12848, 12382, 12514]
BANDS = [("1998-2003", 1998, 2003), ("2004-2007", 2004, 2007),
         ("2008-2011", 2008, 2011), ("2012-2015", 2012, 2015),
         ("2016-2025", 2016, 2026)]


def main():
    d = pd.DataFrame([json.loads(l) for l in DOCS.open(encoding="utf-8")])
    d["year"] = pd.to_numeric(d.issue_date.str[:4], errors="coerce")
    # Fall back to the withdrawal-list year only for banding, never for dates.
    d["band_year"] = d.year.fillna(
        pd.to_numeric(d.withdrawal_list_date.str[:4], errors="coerce"))

    picked, rows = set(), []

    def take(doc_id, role):
        if doc_id in picked:
            return False
        picked.add(doc_id)
        r = d[d.id == doc_id].iloc[0]
        rows.append({
            "doc_id": doc_id, "role": role,
            "issue_date": r.issue_date,
            "withdrawal_list_date": r.withdrawal_list_date,
            "era": r.era, "tier": r.tier,
            "mutable": bool(r.mutable), "n_updates": int(r.n_updates),
            "is_pdf_shell": bool(r.is_pdf_shell),
            "has_watermark": bool(pd.notna(r.watermark)),
            "n_p_head": int(r.n_p_head), "char_count": int(r.char_count),
            "title": (r.title or "")[:90],
        })
        return True

    # 1. the worked example
    for i in DL_CHAIN:
        take(i, "digital_lending_chain")

    # 2. the awkward cases, taken BEFORE the era quota so they are guaranteed
    shells = d[d.is_pdf_shell].sort_values("char_count")
    for i in shells.id.head(2):
        take(int(i), "pdf_shell_must_reject")

    # Genuine no-watermark docs only: the other unmarked pages are PDF shells
    # with no table.td to stamp, which is a structural artefact, not a
    # list/page disagreement.
    nowm = d[(d.watermark.isna()) & (~d.is_pdf_shell) & (d.anchor == "table.td")]
    for i in nowm.id.head(2):
        take(int(i), "no_watermark_discrepancy")

    muts = d[(d.n_updates > 0)].sort_values("n_updates", ascending=False)
    for i in muts.id.head(3):
        take(int(i), "mutable_master_direction")

    # 3. six per era band, sampled deterministically, preferring a tier mix
    for name, lo, hi in BANDS:
        pool = d[(d.band_year >= lo) & (d.band_year <= hi)
                 & (~d.id.isin(picked)) & (~d.is_pdf_shell)]
        a = pool[pool.tier == "A"].sample(frac=1, random_state=SEED)
        b = pool[pool.tier == "B"].sample(frac=1, random_state=SEED)
        # aim for a 3/3 split where both tiers exist in the band
        want_a = min(3, len(a))
        want_b = min(6 - want_a, len(b))
        want_a = min(len(a), 6 - want_b)
        chosen = list(a.id.head(want_a)) + list(b.id.head(want_b))
        for i in chosen:
            take(int(i), f"era_{name}")

    out = pd.DataFrame(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)
    print(f"wrote {OUT}  ({len(out)} docs)")
    return out


if __name__ == "__main__":
    main()
