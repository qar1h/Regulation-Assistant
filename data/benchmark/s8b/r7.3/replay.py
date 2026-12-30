"""Offline replay of saved responses through r7.2 and r7.3. A construction experiment, no new generation; no response is changed.

    bash data/benchmark/s8b/r7/run_guard/guarded.sh replay data/benchmark/s8b/r7.3/replay.py     # writes r7.3/replay/

The labels of the texts are those of the saved r7.1 assessments, by the development agent. No person has checked them.
"""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from src.generate import answer_build4 as ABOLD  # noqa: E402
from src.generate import answer_build5 as ABNEW  # noqa: E402
from src.generate import benchmark_generation as BG  # noqa: E402
from src.generate import claim_check3 as COLD  # noqa: E402
from src.generate import claim_check4 as CNEW  # noqa: E402

S8B = Path("data/benchmark/s8b")
OUT, NAMES = S8B / "r7.3/replay", ("generation_input", "scope_labels", "relation_labels", "record_names")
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


def whole(a):
    return json.dumps({k: v for k, v in a.items() if k not in ("claim_check_version", "answer_version")}, default=str).replace(COLD.CLAIM_CHECK_VERSION, "").replace(CNEW.CLAIM_CHECK_VERSION, "").replace(ABOLD.BUILD4_VERSION, "").replace(ABNEW.BUILD5_VERSION, "")


def both(folder, run, contract):
    e, r = load(folder / f"{run}_request.json")["evidence"], load(folder / f"{run}_response.json")
    a = [e[k] for k in NAMES]
    x, y = ABOLD.build(COLD.Evidence2(*a), r["text"], r["done_reason"], contract), ABNEW.build(CNEW.Evidence2(*a), r["text"], r["done_reason"], contract)
    assert x["trace"]["output"] == y["trace"]["output"] == r["text"]
    return r, x, y


def compare(case, x, y, label=None):
    rows = []
    for o, n in zip(x["trace"]["items"], y["trace"]["items"], strict=True):
        rows.append({"field": n["field"], "n": n["n"], "cites": n["cites"], "text": n["text"], "assessed": label and label[n["field"], n["n"]], "r7.2": fate(x, o), "r7.3": fate(y, n),
                     "r7.2_findings": [f"{f['check']}: {f['why']}" for f in o["findings"]], "r7.3_findings": [f"{f['check']}: {f['why']}" for f in n["findings"]], "r7.3_why_not_shown": n["why_not_shown"], "coverage": n.get("coverage")})
    same = [k for k in ("record_facts", "points", "points_to_confirm", "cells", "conflicts", "disputed_sources", "extracts", "not_quoted", "not_answered") if json.dumps(x[k], default=str) == json.dumps(y[k], default=str)]
    limits = lambda a: [(z["code"], z["text"]) for z in a["limitations"]]
    return {"case": case, "status": {"r7.2": x["status"], "r7.3": y["status"]}, "status_reasons": {"r7.2": x["status_reasons"], "r7.3": y["status_reasons"]}, "completeness": {"r7.2": x["completeness"], "r7.3": y["completeness"]},
            "open_parts": {"r7.2": x["left_open_by_the_output"], "r7.3": y["left_open_by_the_output"]}, "temporal_certainty": {"r7.2": x["temporal_certainty"], "r7.3": y["temporal_certainty"]}, "texts": rows,
            "limitations_added": [z for z in limits(y) if z not in limits(x)], "limitations_removed": [z for z in limits(x) if z not in limits(y)], "withheld": {"r7.2": x["withheld"], "r7.3": y["withheld"]},
            "parts_that_changed": [k for k in ("record_facts", "points", "points_to_confirm", "cells", "conflicts", "disputed_sources", "extracts", "not_quoted", "not_answered") if k not in same], "whole_answer_is_the_same_but_for_the_versions": whole(x) == whole(y), "same_text_for_the_reader": ABOLD.render_text(x) == ABNEW.render_text(y)}


def main():
    rows, n = [], collections.Counter()
    for c in CASES:
        r, x, y = both(S8B / "r7.1/runs", f"4B-R71-{c}", CNEW.CONTRACT)
        saved = (S8B / f"r7.2/replay/{c}.txt").read_text(encoding="utf-8")
        g = load(S8B / f"r7.1/assessments/4B-R71-{c}.json")
        z = compare(c, x, y, {(t["field"], t["n"]): t["correct"] for t in g["claims"]})
        want = load(S8B / f"independent-cases/{c}.expected.json")["accepted_status"] if c[0] == "N" else g["expectation"].get("accepted_status")
        rows.append({**z, "response_sha256": BG._sha(r["text"]), "r7.2_replay_is_reproduced": ABOLD.render_text(x) + "\n" == saved, "accepted_status": want})
        for t in z["texts"]:
            for v in ("r7.2", "r7.3"):
                n[f"{v} | {'claim' if t['field'] == 'claims' else 'open part' if t['field'] == 'not_answered' else t['field']} | {t['assessed']} | {t[v]}"] += 1
        write(OUT / f"{c}.json", {"experiment": "offline construction from a saved r7.1 response; not a generation of r7.3", **rows[-1], "answer": {k: v for k, v in y.items() if k != "trace"}})
        write(OUT / f"{c}.txt", ABNEW.render_text(y) + "\n")
        print(c, z["status"], "accepted", want, "| open", z["open_parts"], "|", z["temporal_certainty"]["r7.3"]["state"], z["temporal_certainty"]["r7.3"]["start_dates_established"], "| same text", z["same_text_for_the_reader"], "| reproduced", rows[-1]["r7.2_replay_is_reproduced"], "| changed", z["parts_that_changed"], "| whole answer same", z["whole_answer_is_the_same_but_for_the_versions"])
        for t in z["texts"]:
            if t["r7.2"] != t["r7.3"] or t["r7.2_findings"] != t["r7.3_findings"]:
                print("    ", t["field"], t["n"], t["assessed"], "|", t["r7.2"], "->", t["r7.3"], "|", t["text"][:80], "|", t["r7.3_findings"])
    old = []
    for p in sorted((S8B / "r6-infra/runs").glob("4B-R6-*_response.json")):
        run = p.name[:-len("_response.json")]
        r, x, y = both(p.parent, run, CNEW.OLD_CONTRACT)
        z = compare(run, x, y)
        z.pop("temporal_certainty")
        old.append(z)
        moved = [(t["field"], t["n"], t["r7.2"], t["r7.3"], t["text"]) for t in z["texts"] if t["r7.2"] != t["r7.3"]]
        print(run, z["status"], moved, "| whole answer same", z["whole_answer_is_the_same_but_for_the_versions"])
    write(OUT / "summary.json", {"experiment": "offline construction from saved responses; not a generation of r7.3", "versions": {"r7.2": [COLD.CLAIM_CHECK_VERSION, ABOLD.BUILD4_VERSION], "r7.3": [CNEW.CLAIM_CHECK_VERSION, ABNEW.BUILD5_VERSION]},
                                 "texts": dict(sorted(n.items())), "cases": rows, "r6_responses": old})
    print(json.dumps(dict(sorted(n.items())), indent=1))


if __name__ == "__main__":
    main()
