"""The question is read before anything is loaded (`src/pipeline4.py`). **No index, no vectors, no model.** Every file that this process opens is written down,
and every way to a resource is a trap. Temperatures are invented; the real thermal stop is only read.

    python -m tests.test_pipeline4
"""
import dataclasses
import hashlib
import json
import pathlib
import sys
import tempfile
import time
from datetime import date

OPENED = []
sys.addaudithook(lambda e, a: OPENED.append(str(a[0]).replace("\\", "/")) if e == "open" and a and isinstance(a[0], (str, pathlib.Path)) else None)

from src import model_gate as G  # noqa: E402
from src import operations as O  # noqa: E402
from src import pipeline3 as P3  # noqa: E402
from src import pipeline4 as P  # noqa: E402
from src import pipeline_config as PC  # noqa: E402
from src import thermal as H  # noqa: E402
from src import trace2 as T2  # noqa: E402
from src.generate import component5 as C5  # noqa: E402
from src.index import build_index as X  # noqa: E402
from src.retrieve import range_guard  # noqa: E402
from src.retrieve import search_v4 as S4  # noqa: E402
from src.retrieve.contracts import ParseStatus  # noqa: E402
from tests.test_thermal import Fake  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
STOP = ROOT / "data/runtime/THERMAL_STOP.json"
REF = date(2026, 9, 12)
RANGE = "Which limit applied from 1 May to 30 June 2015?"                 # invented; the form of S1, not its words
UNDATED = "What was the limit?"
PLAIN = "What was the minimum holding period on 15 March 2016?"
LATER = ("reranking", "annotation", "evidence_preparation", "sufficiency_and_skipping", "generation", "claim_checking")
HEAVY = ("qdrant_client", "torch", "sentence_transformers", "transformers")


class Trap(Exception):
    pass


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1500] + f"\n     want {want!r}"[:900]))

    def raised(f):
        try:
            f()
        except Exception as e:
            return type(e).__name__
    tried = []

    def trap(what):
        def f(*a, **k):
            tried.append(what)
            raise Trap(what)
        return f
    tmp = pathlib.Path(tempfile.mkdtemp())
    before = hashlib.sha256(STOP.read_bytes()).hexdigest()
    real_load, S4.load_retriever, X.open_local = S4.load_retriever, trap("index"), trap("store")
    P._S._M.S4.load_retriever = trap("index")
    stages = lambda r: {s["stage"]: s["status"] for s in r["trace"]["stages"]}
    index_files = lambda: sorted({f for f in OPENED if "/data/index/" in f or "/data/graph/" in f or f.endswith(("chunks.jsonl", ".npy", ".sqlite"))})
    new = lambda name="final", **k: P.Pipeline.load(name, **{"purpose": "development", "folder": tmp / "traces", **k})

    print("the real stop is waiting: a question that the parser sends back is answered, and nothing is loaded")
    p = new()
    check("making the pipeline opens no resource", (tried, index_files()), ([], []))
    for name, q in (("a range that cannot be read", RANGE), ("the past tense without a date", UNDATED), ("an empty question", "")):
        r = p.ask(q, reference_date=REF)
        x, st = r["trace"]["execution"], stages(r)
        direct = range_guard.parse(q, reference_date=REF)
        check(f"{name}: outcome of the parser", (r["outcome"], r["trace"]["stages"][0]["status_of_the_question"], direct.status is ParseStatus.OK), ("unsupported_question", direct.status.value, False))
        check("     the route, and the stop that was waiting", (x["route"], x["thermal_stop"]["waiting"], x["thermal_stop"]["sha256"], x["thermal_stop"]["written_at"]), ("parser_only", True, before, "2026-12-30T12:18:17+05:30"))
        check("     the stages that ran, and no other", ([k for k, v in st.items() if v == "ran"], {st[k] for k in ("eligibility", "retrieval", *LATER)}), (["query_understanding", "period_resolution", "clarification", "final_answer"], {"skipped"}))
        check("     the trace is sound and says that nothing was loaded", (r["trace_problems"], set(x["resources"].values()), r["trace_saved"]["saved"]), ([], {False}, True))
        check("     nothing is said about the circulars, and no day is put in", (r["says_something_about_the_circulars"], r["trace"]["stages"][1]["endpoints"]), (False, []))
    whole = P3._M.S.Retriever(None, None, None, None).retrieve(range_guard.parse(RANGE, reference_date=REF))
    check("the words are those of the accepted refusal", p.ask(RANGE, reference_date=REF)["text"], C5.unsupported(whole)["text"])
    check("no resource was asked for, no index or graph file was opened", (tried, index_files()), ([], []))

    print("an ordinary question while the stop waits")
    r = p.ask(PLAIN, reference_date=REF)
    x, st = r["trace"]["execution"], stages(r)
    check("it is blocked for safety", (r["outcome"], r["kind"], x["route"], x["thermal_stop"]["waiting"]), ("safety_interruption", "technical", "safety_blocked", True))
    check("it is no statement about the circulars", (r["says_something_about_the_circulars"], [w for w in ("insufficient", "no text", "not covered", "do not contain") if w in r["text"].lower()]), (False, []))
    check("the trace: read, not retrieved, sound", ([k for k, v in st.items() if v == "ran"], st["retrieval"], st["generation"], r["trace_problems"]), (["query_understanding", "period_resolution", "clarification", "final_answer"], "skipped", "skipped", []))
    check("its reason is the safety stop", "thermal stop" in next(s for s in r["trace"]["stages"] if s["stage"] == "retrieval")["reason"])
    check("nothing was loaded for it", (tried, index_files(), set(x["resources"].values())), ([], [], {False}))
    for q in ("What must an NBFC do before it outsources a financial service today?", "What changed in the holding period between 1 January 2015 and 1 January 2022?", "What will the limit be on 1 March 2030?"):
        check(f"also: {q}", (p.ask(q, reference_date=REF)["trace"]["execution"]["route"], tried), ("safety_blocked", []))
    for n in [n for n in PC.names() if n != "final"]:
        try:
            q = new(n)
        except P.ConfigurationUnavailable:
            continue
        given = {"given_date": date(2016, 3, 15)} if q.config.date_reading == "given" else {}
        check(f"configuration {n}: blocked too", (q.ask(PLAIN, reference_date=REF, **given)["trace"]["execution"]["route"], tried), ("safety_blocked", []))

    print("invalid calls")
    n = len(OPENED)
    check("a wrong reference date, an unknown configuration and a date that does not belong here are refused", (raised(lambda: p.ask(RANGE, reference_date="2026-09-12")), raised(lambda: new("finale")), raised(lambda: p.ask(RANGE, reference_date=REF, given_date=REF))),
          ("ConfigurationError",) * 3)
    check("... before the question is read, and without a resource", ([f for f in OPENED[n:] if "/data/" in f], tried), ([], []))

    print("the parser is the accepted one")
    check("the same functions", (P._S._M.range_guard is P3._M.range_guard, P._S._M.qp is P3._M.qp), (True, True))
    rows = [json.loads(x) for x in open(ROOT / "data/eval/dev_phrasings.jsonl", encoding="utf-8")]
    qs = sorted({v for x in rows for k, v in x.items() if k in ("question", "text", "phrasing") and isinstance(v, str)})
    told = {q: p.ask(q, reference_date=REF)["trace"]["execution"]["route"] for q in qs}
    want = {q: "safety_blocked" if range_guard.parse(q, reference_date=REF).status is ParseStatus.OK else "parser_only" for q in qs}
    check(f"{len(qs)} development phrasings: only the status of the parser decides the route", (told == want, sorted(set(want.values()))), (True, ["parser_only", "safety_blocked"]))
    check("still no resource", (tried, index_files()), ([], []))
    src = (ROOT / "src/pipeline4.py").read_text(encoding="utf-8").lower()
    check("no question has a case of its own", [w for w in ("holding period", "30 september", "july", "s1\"") if w in src], [])

    print("words of a question")
    r = P.Pipeline.load("final", folder=tmp / "private").ask("Which limit applied to Zyxwina Quellmark from 1 May to 30 June 2015?", reference_date=REF)
    kept = (tmp / "private" / r["trace_saved"]["file"]).read_text(encoding="utf-8")
    check("the default keeps the hash, not the words, and still names the route and the stop", ("Quellmark" in kept, json.loads(kept)["question"], json.loads(kept)["execution"]["route"], json.loads(kept)["execution"]["thermal_stop"]["sha256"]), (False, None, "parser_only", before))
    r = P.Pipeline.load("final", folder=tmp / "private").ask("What was the limit for Zyxwina Quellmark on 15 March 2016?", reference_date=REF)
    check("also for a blocked question", "Quellmark" in (tmp / "private" / r["trace_saved"]["file"]).read_text(encoding="utf-8"), False)
    check("beside the new block the rule for traces is unchanged", (P.T4.TREES - T2.TREES, P.T4.KEEP == T2.KEEP, P.T4.ONLY_IN == T2.ONLY_IN), ({"execution"}, True, True))

    print("without a stop: the safety conditions come before the index (invented temperatures, stand-in resources)")
    order, policy = [], O.thermal_policy()
    fast = dataclasses.replace(policy, start_watch_s=.2, start_wait_s=1.0, status="proposed", approval=None)
    slow, fast = fast, dataclasses.replace(fast, status="approved", approval={"by": "this test", "date": "2026-12-30", "policy_sha256": fast.sha256})
    keep = P.STOP_FILE, P._sensors, P._S._thermal, P._S._computer, P._S.Pipeline._load.__func__

    def world(zone=lambda: 50, active=True, same=True, load=None):
        order.clear()
        P.STOP_FILE = tmp / f"stop-{len(list(tmp.iterdir()))}.json"
        P._sensors = lambda: [Fake("zone", zone), Fake("card", lambda: 45)]
        P._S._thermal = lambda: (order.append("policy"), fast if active else slow)[1]
        P._S._computer = lambda: (order.append("computer"), O.computer() if same else {**O.computer(), **{k: "another" for k in O.computer()}})[1]

        def inner(cls, name, harness, rule, guard, folder):
            order.append("resources")
            if load:
                load()
            return Whole(guard)
        P._S.Pipeline._load = classmethod(inner)

    class Whole:
        def __init__(self, guard):
            self.guard, self.halted, self.asked = guard, None, 0

        def ask(self, q, **k):
            self.asked += 1
            order.append("asked")
            return {"asked": self.asked}
    world()
    p = new()
    check("first the approval, then the computer, then a cool minute, then the resources, then the question", (p.ask(PLAIN, reference_date=REF), order), ({"asked": 1}, ["policy", "computer", "resources", "asked"]))
    check("a second question loads nothing again", (p.ask(PLAIN, reference_date=REF), order), ({"asked": 2}, ["policy", "computer", "resources", "asked", "asked"]))
    check("and one that the parser sends back does not go there at all", (p.ask(RANGE, reference_date=REF)["trace"]["execution"]["route"], len(order)), ("parser_only", 5))
    p._whole.halted = "a safety event"
    check("after a safety event the pipeline stays stopped", (p.ask(PLAIN, reference_date=REF)["outcome"], len(order)), ("safety_interruption", 5))
    for name, k, seen in (("the policy is not approved", {"active": False}, ["policy"]), ("another computer", {"same": False}, ["policy", "computer"]), ("too warm to start", {"zone": lambda: 75}, ["policy", "computer"])):
        world(**k)
        r = new().ask(PLAIN, reference_date=REF)
        check(f"{name}: blocked, and no resource is loaded", (r["outcome"], r["trace"]["execution"]["route"], order, r["trace_problems"]), ("safety_interruption", "safety_blocked", seen, []))
    hot = []
    world(zone=lambda: 95 if hot else 50, load=lambda: (hot.append(1), time.sleep(1)))
    p = new()
    r = p.ask(PLAIN, reference_date=REF)
    check("heat while the resources are read stops as anywhere else, and leaves its file", (r["outcome"], r["trace"]["execution"]["route"], P.STOP_FILE.exists(), json.loads(P.STOP_FILE.read_text(encoding="utf-8"))["stage"]), ("safety_interruption", "safety_blocked", True, P.READING))
    check("then ordinary questions are blocked, and a returned one is still answered", (p.ask(PLAIN, reference_date=REF)["trace"]["execution"]["route"], p.ask(RANGE, reference_date=REF)["trace"]["execution"]["route"], order.count("resources")), ("safety_blocked", "parser_only", 1))

    def broken():
        raise OSError("a file is missing")
    world(load=broken)
    r = new().ask(PLAIN, reference_date=REF)
    check("resources that cannot be read are a technical failure, not a safety stop and not missing evidence", (r["outcome"], r["trace"]["execution"]["route"], r["says_something_about_the_circulars"], r["trace_problems"]), ("runtime_failure", "resources_unavailable", False, []))
    P.STOP_FILE, P._sensors, P._S._thermal, P._S._computer = keep[:4]
    P._S.Pipeline._load = classmethod(keep[4])

    print("the end")
    try:
        G.need("encoder")
        x = "open"
    except G.ModelsLocked:
        x = "locked"
    check("every model is locked, and no store or model library is in this process", (x, [m for m in HEAVY if m in sys.modules]), ("locked", []))
    check("the versions", (P.PIPELINE4_VERSION, r["trace"]["components"]["pipeline"], r["trace"]["components"]["component"], P3.PIPELINE3_VERSION, P3.C2.COMPONENT_VERSION), ("s94-pipeline-4", "s94-pipeline-4", "s94-generation-5", "s93-pipeline-3", "s93-generation-4"))
    check("the real stop is untouched", (hashlib.sha256(STOP.read_bytes()).hexdigest(), P.STOP_FILE == STOP == H.STOP_FILE), (before, True))
    S4.load_retriever = real_load
    print("PASS" if not bad else f"{bad} FAILED")
    return bad


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
