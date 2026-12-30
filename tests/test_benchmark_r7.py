"""S8-B: revision r7 as a whole (`src/generate/benchmark_r7.py`). No model is loaded; only the tokenizer.

    python -m tests.test_benchmark_r7 [--show]

It replays the saved r6 responses. That is a test of the construction, not a result of r7.
"""
import json
import random
import re
import sys

from src.generate import answer_build2 as AB2
from src.generate import benchmark_generation as BG
from src.generate import benchmark_r7 as R7
from src.generate import case_loader as CL
from src.generate import claim_check2 as C2
from tests.r7_right_answers import RIGHT, STATUS


def out(claims=(), not_answered=(), limits=(), conflicts=()):
    return json.dumps({"claims": [{"cites": [*c], "text": t} for t, *c in claims], "conflicts": list(conflicts), "limits": list(limits), "not_answered": list(not_answered)}, ensure_ascii=False)


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)

    def run(case, output, done="stop", contract=C2.CONTRACT):
        a = AB2.build(R7.evidence(case), output, done, contract)
        return a, AB2.render_text(a)

    print("the inputs")
    kept, tokens = R7._load(R7.R7 / "inputs.json"), R7._load(R7.R7 / "tokens.json")
    tc = BG.TokenCounter()
    check("ten cases, and the versions of this code", ([*kept["cases"]], kept["versions"]), ([*R7.CASES], R7.VERSIONS))
    again = {c: R7.one_input(c, tc) for c in R7.CASES}
    check("the stored inputs and token counts are what the code makes", ({c: x[0] for c, x in again.items()} == kept["cases"], {c: x[1] for c, x in again.items()} == tokens["cases"]), (True, True))
    check("no context is larger than in r6", [c for c, x in tokens["cases"].items() if x["num_ctx_r7"] != x["num_ctx_r6"]], [])
    check("every prompt leaves room for the output and the reserve", all(x["needed_with_output_and_safety"] <= x["num_ctx_r7"] for x in tokens["cases"].values()))
    check("options unchanged", kept["options"], {"temperature": 0, "seed": 20261223, "num_predict": 1024})
    for c in ("N01", "N07"):
        x = CL.build(R7._load(R7.INDEPENDENT / f"{c}.case.json"))
        check(f"{c}: the evidence is that of the case file", all(json.loads(json.dumps(x[k])) == R7.saved(c)[0][k] for k in R7.K))
    e = R7.saved("B01")[0]
    old = R7._load("data/benchmark/s8b/r6/inputs.json")["cases"]["B01"]
    check("B01: the evidence is that of r6", all(e[k] == old[k] for k in R7.K))

    print("right answers, written by hand")
    for c, (claims, gaps) in RIGHT.items():
        a, t = run(c, out(claims, gaps))
        got = [p["text"] for p in a["points"] + a["points_to_confirm"]]
        if "--show" in sys.argv:
            print(t, "\n", "-" * 60)
        check(f"{c}: status, and every claim kept", (a["status"], len(got), a["withheld"]), (STATUS[c], len(claims), {}))
        if c[0] == "N":
            check(f"{c}: the status is an accepted one", a["status"] in R7._load(R7.INDEPENDENT / f"{c}.expected.json")["accepted_status"])
    a, t = run("N02", out(RIGHT["N02"][0]))
    check("N02: the assumed start is told without the model", ("assumed from the issue date, 23 August 2057" in t, "rests on this" in t), (True, True))
    a, t = run("N04", out(RIGHT["N04"][0]))
    check("N04: both gaps by group and period", len([x for x in a["not_answered"] if x["code"] == "not_for_group"]), 2)
    a, t = run("N05", out(RIGHT["N05"][0]))
    check("N05: without the model's own line the answer says answered. A known limit: nothing sees the open channel", a["status"], "answered")
    a, t = run("B01", out(RIGHT["B01"][0]))
    check("B01: the figure for housing finance companies is shown, and not as the rule for NBFCs", ("₹20 crore" in t, a["cells"][0]["state"], "start date of the rule" in t), (True, "scope_open", True))

    print("the saved responses")
    reps = {c: R7.replay(c) for c in R7.CASES}
    for c, (x, t) in reps.items():
        stored = (R7.R7 / "replay" / f"{c}.txt").read_text(encoding="utf-8")
        if stored != t + "\n" or R7._load(R7.R7 / "replay" / f"{c}.json") != json.loads(json.dumps(x)):
            check(f"{c}: the stored replay is what the code makes", False)
    check("every stored replay is reproduced", True)
    txt = {c: t for c, (_, t) in reps.items()}
    check("each response is read word for word", all(x["answer"]["trace"]["output"] == R7.saved(c)[1]["text"] for c, (x, _) in reps.items()))
    body = lambda c: txt[c].split("Rule text supplied")[0]
    check("N05: the channel of another filing is gone", ("Quartz Portal" in txt["N05"], "adjustment schedule" in txt["N05"]), (False, True))
    check("N05: the duty to attach the schedule can be read", "An adjustment schedule shall accompany the quarterly statement" in txt["N05"])
    check("N01, N03: what the format cut can be read, with its condition", ("sixth business day following receipt if the electronic seal is intact" in txt["N01"], "at least 7.25% of aggregate undrawn" in txt["N03"]), (True, True))
    check("N07: the defect is disclosed, and no deadline is given", ("fifteen (21) business days" in txt["N07"], reps["N07"][0]["status_r7"], "What the sources state" in txt["N07"]), (True, "not_answered", False))
    check("N02: the lost minimum is given back", "as a minimum" in txt["N02"])
    check("B01: the clause on housing finance companies is there for reference", ("For reference only" in txt["B01"], "₹20 crore" in txt["B01"], "₹20 crore" in body("B01").split("For reference only")[0]), (True, True, False))
    check("B09: the refusal names the records, every fact has a source", ("records do not show a replacement" in txt["B09"], "do not support an answer" in txt["B09"], txt["B09"].count("Relationship record") >= 5), (True, False, True))
    check("no answer blames the evidence for a technical reason", [c for c, t in txt.items() if "evidence does not support" in t], [])
    limits = [t["text"] for c, (x, _) in reps.items() for t in x["texts"] if t["field"] == "limits" and t["shown_by_r7"]]
    check("no limit of the model is shown", limits, [])
    wrong = [(c, t["text"][:80]) for c, (x, _) in reps.items() for t in x["texts"] if t["assessed"] == "incorrect" and t["field"] == "claims" and t["shown_by_r7"]]
    check("no claim that was assessed as wrong is shown", wrong, [])
    lost = [(c, t["decision"]) for c, (x, _) in reps.items() for t in x["texts"] if t["assessed"] == "correct" and t["field"] == "claims" and not t["shown_by_r7"] and t["why_not_shown"] != "the records already say this"]
    check("a right claim is lost only where the r6 format cut it", lost, [("N01", "mechanical"), ("N03", "mechanical")])

    print("spoilt outputs")
    n = 0
    rnd = random.Random(7)
    for c in R7.CASES:
        raw = R7.saved(c)[1]["text"]
        ev = R7.evidence(c)
        for bad, done in [(raw[:rnd.randrange(1, len(raw) - 2)], "length") for _ in range(4)] + [(raw[:-1], "stop"), (raw + raw, "stop"), ("", "stop"), ("null", "stop"), (raw, "timeout"), (raw.replace('"limits"', '"limit"'), "stop")]:
            a = AB2.build(ev, bad, done)
            t = AB2.render_text(a)
            n += a["status"] == "output_failed" and a["points"] == [] and a["trace"]["output"] == bad and "says nothing about the circulars" in t
    check("100 cut, doubled, empty or malformed outputs fail as a whole, with the raw text kept", n, 100)
    a, t = run("N08", out([("On 6 November 2077 housing finance companies had to run recovery tests at least once every five calendar months.", "E1.1")]))
    check("N08: the interval of the other group is refused", ("five calendar months" in t.split("Rule text supplied")[0], a["withheld"] != {}), (False, True))
    a, t = run("N05", out([("The adjustment schedule must reach the bank through the Quartz Portal.", "E1.1", "E2.1")]))
    check("N05: citing both clauses does not make it a plain statement", a["points"], [])
    ids = [i for c in R7.CASES for i in re.findall(r"\bE\d+\.\d+\b|\bas_of\b|https?://", re.sub(r'Text: ".*', "", txt[c]))]
    check("no internal id and no address in any text", ids, [])
    return failures


if __name__ == "__main__":
    f = main()
    print(f"\n{'FAILED: ' + str(len(f)) if f else 'all passed'}")
    sys.exit(1 if f else 0)
