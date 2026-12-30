"""S8-B: the r6 inputs, and the claim checker and answer construction on them. No generator is loaded.

    python -m tests.test_benchmark_r6
"""
import hashlib
import json
import re
import sys

from src.generate import answer_build as AB
from src.generate import answer_contract as CT
from src.generate import benchmark_generation as BG
from src.generate import benchmark_r5 as R5
from src.generate import benchmark_r6 as R6
from src.generate import benchmark_runner as BR
from src.generate import claim_check as CC
from src.generate import scope_v2 as SC2
from tests.quoted_sentences import measure

PROGRAM = re.compile(r"\b[EXRWPS]\d+(?:\.\d+)?\b(?!/)|\b[a-z]+_[a-z_]+\b|\bcorpus\b|SQ-\d+|\d+::|\b[FC]\d{2}\b\)")


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:900] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)
    load = lambda d, f: json.loads((d / f).read_text(encoding="utf-8"))
    inp, acc, tok = load(R6.R6, "inputs.json"), load(R6.R6, "acceptance_inputs.json"), load(R6.R6, "tokens.json")["cases"]
    r5, r5a, val, dev = load(R5.R5, "inputs.json")["cases"], load(R5.R5, "acceptance_inputs.json")["cases"], load(R6.R6, "validation.json"), load(R6.R6, "development_inputs.json")["cases"]
    cases = {**inp["cases"], **acc["cases"]}

    print("the evidence is r5's")
    check("11, 10 and 44 inputs", (len(inp["cases"]), len(acc["cases"]), len(dev)), (11, 10, 44))
    check("only scope differs", {k for c, x in cases.items() for k in R5.changes({**r5, **r5a}[c]["generation_input"], x["generation_input"])} - set(R5.SCOPE_CHANGES), set())
    check("in no development input anything else", {k for x in dev.values() for k in x["changes_from_r5"]} - set(R5.SCOPE_CHANGES), set())
    check("every passage is the same text in the same order", [c for c, x in cases.items() if [e["text"] for e in x["generation_input"]["evidence"]] != [e["text"] for e in {**r5, **r5a}[c]["generation_input"]["evidence"]]], [])
    b = load(R5.R5, "evidence_bundles.json")["B09"]
    check("reading a bundle again with the old scope reader gives it back", R6._without_time(R6.rescope(b, SC2.ScopeIndex.load())), R6._without_time(b))
    check("the four layers found nothing", {k: v for k, v in val["problems"].items() if v}, {})

    print("requests")
    tc = BG.TokenCounter()
    for name, cs in (("messages", [c for c, x in cases.items() if BG._sha(CT.messages(x["view"])) != x["messages_sha256"]]), ("formats", [c for c, x in cases.items() if BG._sha(CT.schema(x["view"]["can_cite"])) != x["format_sha256"]])):
        check(f"{name} equal their recorded hashes", cs, [])
    check("token counts repeat", [c for c in ("B09", "A05", "B06") if tc.count(BG.chatml(CT.messages(cases[c]["view"]))) != tok[c]["prompt_tokens"]], [])
    fits = lambda t: t["prompt_tokens"] + BG.OPTIONS["num_predict"] + 256 <= t["num_ctx"]
    check("prompt, whole output and safety fit the context", [c for c, t in tok.items() if not fits(t)] + [c for c, x in dev.items() if not fits(x["tokens"])], [])
    low = lambda t: [x for x in BG.CONTEXT_CHOICES if t["prompt_tokens"] + 1024 + 256 <= x][0]
    check("and it is the smallest approved one", [c for c, t in tok.items() if low(t) != t["num_ctx"]], [])
    check("every benchmark input is shorter than in r5", [c for c, t in tok.items() if t["prompt_tokens"] >= t["r5"]["prompt_tokens"]], [])
    check("the options are the original ones", R6.request(cases["A01"]["view"])["options"] == {"temperature": 0, "seed": 20261223, "num_predict": 1024})
    src = (R5.ROOT / "src" / "generate" / "benchmark_r6.py").read_text(encoding="utf-8")
    check("nothing here can start a generator", [w for w in ("chat(", "ollama", "/api/", "BR.run") if w in src], [])
    try:
        BR.request("4B-E-A01", "x") if BR.request.__code__.co_argcount > 1 else BR.request("4B-E-A01")
        check("the runner knows no r6 run", "accepted")
    except Exception as e:
        check("the runner knows no r6 run", type(e).__name__ in ("Refused", "KeyError", "ValueError"))

    print("real sentences")
    n, rejected, accepted = measure(cases)
    print("  ", n)
    check("KNOWN: one quotation is rejected, a definition in a circular for banks", [(c, s, q[:29]) for c, s, q in rejected], [("B07", "E6.1", "In this context, NBFCs mean t")])
    check("every changed figure is rejected", accepted, [])

    print("the answer from every input")
    bad = []
    for cid, c in cases.items():
        ev = CC.Evidence(c["generation_input"], c["scope_labels"], c["relation_labels"], c["record_names"])
        empty = json.dumps({"claims": [], "conflicts": [], "limits": [], "not_answered": []})
        all_ = json.dumps({"claims": [{"cites": [s], "text": "The circular states a rule for the asked matter."} for s in list(ev.sources)[:8]], "conflicts": [], "limits": [], "not_answered": []})
        for name, out, why in (("empty", empty, "stop"), ("full", all_, "stop"), ("cut", all_, "length")):
            a = AB.build(ev, out, why)
            own = AB.render_text({**a, "limitations": [x for x in a["limitations"] if x["code"] != "source_defect"], "points": [{**p, "sources": []} for p in a["points"]], "points_to_confirm": [{**p, "sources": []} for p in a["points_to_confirm"]]})
            if PROGRAM.search(own):
                bad.append((cid, name, PROGRAM.search(own)[0]))
            if name != "full" and (a["points"] or a["points_to_confirm"] or a["status"] == "partly_answered"):
                bad.append((cid, name, a["status"]))
    check("nothing breaks, no claim comes from nothing, no program words", bad, [])
    a = AB.build(CC.Evidence(*(cases["B09"][k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names"))), empty, "stop")
    check("B09 without a model: consolidations, no replacement", (a["status"], "consolidated" in a["record_facts"][0]["text"], any("replaced" in f["text"] for f in a["record_facts"])), ("not_answered", True, False))
    print("the freeze")
    sha = lambda p: hashlib.sha256((R5.ROOT / p).read_bytes()).hexdigest()
    fr = load(R6.R6, "freeze.json")
    check("the frozen files are as frozen", [p for p, h in {**fr["implementation"], **fr["specification"]}.items() if sha(p) != h], [])
    check("the versions are the current ones", {**R6.VERSIONS, "claim_check": CC.CLAIM_CHECK_VERSION, "answer_build": AB.ANSWER_BUILD_VERSION, "author_specification": "s8b-acceptance-spec-1"}, fr["versions"])
    m = json.loads((R5.ROOT / "data" / "benchmark" / "manifests" / "protected-r6.json").read_text(encoding="utf-8"))
    check("every protected file is unchanged", (len(m["files"]) == m["total"], [p for p, h in m["files"].items() if sha(p) != h]), (True, []))
    spec = (R6.R6 / "acceptance-author-specification.md").read_text(encoding="utf-8")
    check("the author's page tells nothing of the earlier cases", re.findall(r"\b(?:A|B)\d\d\b|SYN/|99\d{4}|7\.25|32\.5|\.py\b|\bregex\b", spec), [])
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
