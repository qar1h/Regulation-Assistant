"""The preserved benchmark outputs as candidate texts for the claim checker. They are read, never changed."""
import json

from src.generate.benchmark_r5 import R5

S8B = R5.parent


def runs():
    """(run name, case, output text, done_reason) of every stored answer."""
    for d in ("r4", "r5"):
        for p in sorted((S8B / d / "runs").glob("*_run.json")):
            r = json.loads(p.read_text(encoding="utf-8"))
            yield f"{d}/{r['run_id']}", r["case_id"], r["answer"]["text"], r["answer"]["done_reason"]
    for name in ("pilot2_B09_runs", "pilot3_B01_runs"):
        for r in json.loads((S8B / "r2" / f"{name}.json").read_text(encoding="utf-8"))["runs"]:
            if "text" in r:                                  # another entry is a load that was stopped
                yield f"r2/14B-{name.split('_')[1]}", name.split("_")[1], r["text"], r["done_reason"]


def texts(answer):
    """(field of the new contract, text, citations) in the order of the labels."""
    short = lambda cs: [c.split(":")[0] for c in cs]
    for c in answer["claims"]:
        yield "claims", c["statement"], short(c["citation_ids"])
        yield from (("limits", q, []) for q in c["qualifications"])
    yield from (("not_answered", u["part"], []) for u in answer["unsupported_parts"])
    yield from (("conflicts", c["description"], short(c["citation_ids"])) for c in answer["conflicts"])
    yield from (("limits", x, []) for x in answer["limitations"])
