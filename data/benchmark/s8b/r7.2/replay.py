"""Offline replay of saved responses through r7.1 and r7.2. A construction experiment, no new generation; no response is changed.

    bash data/benchmark/s8b/r7/run_guard/guarded.sh replay data/benchmark/s8b/r7.2/replay.py     # writes r7.2/replay/

The labels of the texts are those of the saved r7.1 assessments, by the development agent. No person has checked them.
"""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from src.generate import answer_build3 as AB3  # noqa: E402
from src.generate import answer_build4 as AB4  # noqa: E402
from src.generate import benchmark_generation as BG  # noqa: E402
from src.generate import claim_check2 as C21  # noqa: E402
from src.generate import claim_check3 as C3  # noqa: E402

S8B = Path("data/benchmark/s8b")
OUT, NAMES = S8B / "r7.2/replay", ("generation_input", "scope_labels", "relation_labels", "record_names")
CASES = ("B09", "N01", "N02", "N03", "N04", "N05", "N06", "N07", "N08", "B01")
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))


def write(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")


def fate(a, r):
    if r["field"] == "limits":
        return "never shown"
    if r["shown"]:
        return "shown with a condition" if r["outcome"] == "unresolved" else "shown"
    return "told from the records" if r["why_not_shown"] == "the records already say this" else "told as uncertain" if r.get("coverage") == "not_determined" else "removed: answered" if r.get("coverage") == "established" else "withheld" if r["outcome"] == "violation" else "not shown"


def both(folder, run, contract):
    e, r = load(folder / f"{run}_request.json")["evidence"], load(folder / f"{run}_response.json")
    a = [e[k] for k in NAMES]
    x, y = AB3.build(C21.Evidence2(*a), r["text"], r["done_reason"], contract), AB4.build(C3.Evidence2(*a), r["text"], r["done_reason"], contract)
    assert x["trace"]["output"] == y["trace"]["output"] == r["text"]
    return r, x, y


def compare(case, x, y, label=None):
    rows = []
    for o, n in zip(x["trace"]["items"], y["trace"]["items"], strict=True):
        rows.append({"field": n["field"], "n": n["n"], "cites": n["cites"], "text": n["text"], "assessed": label and label[n["field"], n["n"]], "r7.1": fate(x, o), "r7.2": fate(y, n),
                     "r7.1_findings": [f"{f['check']}: {f['why']}" for f in o["findings"]], "r7.2_findings": [f"{f['check']}: {f['why']}" for f in n["findings"]], "r7.2_why_not_shown": n["why_not_shown"], "coverage": n.get("coverage")})
    same = [k for k in ("record_facts", "points", "points_to_confirm", "cells", "conflicts", "disputed_sources", "extracts", "not_quoted", "not_answered") if json.dumps(x[k], default=str) == json.dumps(y[k], default=str)]
    limits = lambda a: [(z["code"], z["text"]) for z in a["limitations"]]
    return {"case": case, "status": {"r7.1": x["status"], "r7.2": y["status"]}, "status_reasons": {"r7.1": x["status_reasons"], "r7.2": y["status_reasons"]}, "completeness": {"r7.1": x["completeness"], "r7.2": y["completeness"]},
            "open_parts": {"r7.1": x["left_open_by_the_output"], "r7.2": y["left_open_by_the_output"]}, "temporal_certainty": {"r7.1": x["temporal_certainty"], "r7.2": y["temporal_certainty"]}, "texts": rows,
            "limitations_added": [z for z in limits(y) if z not in limits(x)], "limitations_removed": [z for z in limits(x) if z not in limits(y)], "withheld": {"r7.1": x["withheld"], "r7.2": y["withheld"]},
            "parts_that_changed": [k for k in ("record_facts", "points", "points_to_confirm", "cells", "conflicts", "disputed_sources", "extracts", "not_quoted", "not_answered") if k not in same], "same_text_for_the_reader": AB3.render_text(x) == AB4.render_text(y)}


def main():
    rows, n = [], collections.Counter()
    for c in CASES:
        r, x, y = both(S8B / "r7.1/runs", f"4B-R71-{c}", C3.CONTRACT)
        saved = load(S8B / f"r7.1/runs/4B-R71-{c}_answer.json")
        g = load(S8B / f"r7.1/assessments/4B-R71-{c}.json")
        z = compare(c, x, y, {(t["field"], t["n"]): t["correct"] for t in g["claims"]})
        want = load(S8B / f"independent-cases/{c}.expected.json")["accepted_status"] if c[0] == "N" else g["expectation"].get("accepted_status")
        rows.append({**z, "response_sha256": BG._sha(r["text"]), "r7.1_is_reproduced": AB3.render_text(x) == saved["text"], "accepted_status": want})
        for t in z["texts"]:
            for v in ("r7.1", "r7.2"):
                n[f"{v} | {'claim' if t['field'] == 'claims' else 'open part' if t['field'] == 'not_answered' else t['field']} | {t['assessed']} | {t[v]}"] += 1
        write(OUT / f"{c}.json", {"experiment": "offline construction from a saved r7.1 response; not a generation of r7.2", **rows[-1], "answer": {k: v for k, v in y.items() if k != "trace"}})
        write(OUT / f"{c}.txt", AB4.render_text(y) + "\n")
        print(c, z["status"], "accepted", want, "| open", z["open_parts"], "|", z["temporal_certainty"]["r7.2"]["state"], z["temporal_certainty"]["r7.2"]["start_dates_established"], "| same text", z["same_text_for_the_reader"], "| reproduced", rows[-1]["r7.1_is_reproduced"], "| changed", z["parts_that_changed"])
        for t in z["texts"]:
            if t["r7.1"] != t["r7.2"] or t["r7.1_findings"] != t["r7.2_findings"]:
                print("    ", t["field"], t["n"], t["assessed"], "|", t["r7.1"], "->", t["r7.2"], "|", t["text"][:80], "|", t["r7.2_findings"])
    old = []
    for p in sorted((S8B / "r6-infra/runs").glob("4B-R6-*_response.json")):
        run = p.name[:-len("_response.json")]
        r, x, y = both(p.parent, run, C3.OLD_CONTRACT)
        z = compare(run, x, y)
        z.pop("temporal_certainty")
        old.append(z)
        moved = [(t["field"], t["n"], t["r7.1"], t["r7.2"], t["text"]) for t in z["texts"] if t["r7.1"] != t["r7.2"]]
        print(run, z["status"], moved)
    write(OUT / "summary.json", {"experiment": "offline construction from saved responses; not a generation of r7.2", "versions": {"r7.1": [C21.CLAIM_CHECK_VERSION, AB3.BUILD3_VERSION], "r7.2": [C3.CLAIM_CHECK_VERSION, AB4.BUILD4_VERSION]},
                                 "texts": dict(sorted(n.items())), "cases": rows, "r6_responses": old})
    print(json.dumps(dict(sorted(n.items())), indent=1))


if __name__ == "__main__":
    main()
