"""The runner that may ask S1 and nothing else (`src/generate/benchmark_s1.py`). **S1 itself is not asked here**: an invented question of the same form takes its
place. No index, no model, no confirmation in the real folder.

    python -m tests.test_s1_only
"""
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta

from src import pipeline4 as P
from src.generate import benchmark_s1 as B

ROOT = pathlib.Path(__file__).resolve().parents[1]
RANGE = "Which limit applied from 1 May to 30 June 2015?"
sha = lambda p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1800] + f"\n     want {want!r}"[:900]))

    def refused(f):
        try:
            f()
        except B.SmokeRefused as e:
            return str(e)
        return "allowed"
    tmp = pathlib.Path(tempfile.mkdtemp()) / "s1"
    tmp.mkdir()
    shutil.copy(B.EARLIER[1] / "questions.json", tmp)
    was = {f: sha(f) for f in ("data/benchmark/s9.1/smoke/freeze.json", "data/benchmark/s9.2/smoke/freeze.json", "data/runtime/THERMAL_STOP.json")}
    write = lambda name, x: ((tmp / name).parent.mkdir(exist_ok=True), (tmp / name).write_text(json.dumps(x), encoding="utf-8"))
    now = lambda minutes=0: (datetime.now().astimezone() - timedelta(minutes=minutes)).isoformat(timespec="seconds")

    print("the freeze")
    check("without one nothing starts", "not frozen" in refused(lambda: B.ready("S1", tmp)))
    fz = B.freeze(tmp)
    check("it names the implementation, the question, the parser, the configuration, the path, what is forbidden, the stop and the open overlap", [k for k in ("implementation", "question", "parser", "configuration", "expected_path", "forbidden", "thermal_stop", "overlap_with_the_evaluation") if not fz.get(k)], [])
    q = json.loads((B.EARLIER[0] / "questions.json").read_text(encoding="utf-8"))["questions"]["S1"]
    check("the question and the points for a reader are those of both earlier freezes, to the letter", (fz["question"]["text"], fz["question"]["reader"], fz["question"]["file_sha256"]), (q["question"], q["reader"], json.loads((B.EARLIER[0] / "freeze.json").read_text(encoding="utf-8"))["files"]["questions.json"]))
    check("the implementation is pipeline4", (fz["implementation"]["version"], fz["implementation"]["sha256"]), ("s94-pipeline-4", sha("src/pipeline4.py")))
    check("the stop is the genuine one", (fz["thermal_stop"]["sha256"], fz["thermal_stop"]["written_at"]), (was["data/runtime/THERMAL_STOP.json"], "2026-12-30T12:18:17+05:30"))
    check("the overlap is told as not assessed, in the words of the review", "has not been assessed" in fz["overlap_with_the_evaluation"])
    check("it holds, and a second one is refused", (B.changed(tmp), "a freeze exists" in refused(lambda: B.freeze(tmp))), ([], True))

    print("who may start what")
    good = {"approved_by": "a test", "approved_on": "2026-12-30", "freeze_sha256": B.sha_of(tmp / "freeze.json"), "questions": ["S1"], "overlap_with_the_evaluation": B.OVERLAP}
    yes = {"question": "S1", "confirmed_by": "project owner", "words": "invented for a test", "given_at": now(), **{c: True for c in B.OWNER_CONFIRMS}}
    check("no approval", "no approval" in refused(lambda: B.ready("S1", tmp)))
    write("approval.json", good)
    check("the approval of the review is no confirmation of the owner", "the project owner has not confirmed" in refused(lambda: B.ready("S1", tmp)))
    for name, x, word in (("without words", {**yes, "words": " "}, "words"), ("given by somebody else", {**yes, "confirmed_by": "architecture review"}, "owner"), ("for another question", {**yes, "question": "S2"}, "S2"), ("old", {**yes, "given_at": now(45)}, "45 minutes"),
                          *((f"without {c}", {**yes, c: False}, c) for c in B.OWNER_CONFIRMS)):
        write("presence/S1.json", x)
        check(f"a confirmation {name} is refused", word in refused(lambda: B.ready("S1", tmp)))
    write("presence/S1.json", yes)
    for name, x in (("more questions", {**good, "questions": ["S1", "S2"]}), ("another freeze", {**good, "freeze_sha256": "0"}), ("other words on the overlap", {**good, "overlap_with_the_evaluation": "none"})):
        write("approval.json", x)
        check(f"an approval with {name} is refused", refused(lambda: B.ready("S1", tmp)) != "allowed")
    write("approval.json", good)
    check("with everything S1 may start", refused(lambda: B.ready("S1", tmp)), "allowed")
    for k in ("S2", "S3", "S4", "S5", "s1", "", None, q["question"], RANGE):
        check(f"{k!r} may not", "only S1" in refused(lambda: B.run(k, tmp)))
    real, P.STOP_FILE = P.STOP_FILE, tmp / "none.json"
    check("a stop that has gone, or another one, is a reason to refuse", "thermal stop" in refused(lambda: B.ready("S1", tmp)))
    P.STOP_FILE = real
    changed = B._state
    B._state = lambda f: {**changed(f), "files": {**changed(f)["files"], "src/pipeline4.py": "another"}}
    check("a change of the code is a reason to refuse", "src/pipeline4.py" in refused(lambda: B.ready("S1", tmp)))
    B._state = changed

    print("the run, with an invented question in the place of S1")
    ask, seen = B._ask, []
    B._ask = lambda spec, f: (seen.append(spec["question"]), P.Pipeline.load(f["configuration"], purpose="development", folder=tmp / "traces").ask(RANGE, reference_date=date(2026, 9, 12)))[1]
    B._temperatures = lambda: {"zone": 55.0, "card": "off"}
    r = B.run("S1", tmp)
    check("it hands over the frozen question", seen, [q["question"]])
    check("every check passes", ([c["check"] for c in r["checks"] if not c["ok"]], r["state"], r["operational"]), ([], "finished", "works"))
    check("whether the answer is right is left to a reader, with the frozen points", (r["answer"]["status"], r["answer"]["right"]), ("to be read by a person", q["reader"]["right"]))
    check("it is asked once", "once" in refused(lambda: B.run("S1", tmp)))
    good_r = B._last
    st = lambda **k: {**good_r, **k}
    ex = good_r["trace"]["execution"]
    broken = {"another outcome": st(outcome="insufficient_evidence"), "a day put in its place": st(trace=json.loads(json.dumps(good_r["trace"]).replace('"endpoints": []', '"endpoints": [["as_of", "2021-07-01", "2021-07-01"]]'))),
              "another route": st(trace={**good_r["trace"], "execution": {**ex, "route": "retrieval"}}), "a loaded index": st(trace={**good_r["trace"], "execution": {**ex, "resources": {**ex["resources"], "index_store_graph_and_registries": True}}}),
              "words about the circulars": st(says_something_about_the_circulars=True), "a trace that was not saved": st(trace_saved={"saved": False})}
    f = json.loads((tmp / "freeze.json").read_text(encoding="utf-8"))
    for name, x in broken.items():
        check(f"{name} is found", B.verify(f, x, r["facts"])["operational"], "does not work")
    for name, x in (("a changed stop", {"stop_after": {"sha256": "0"}}), ("a model library", {"libraries": ["torch"]}), ("an opened index file", {"opened": ["data/index/v4/units.jsonl"]}), ("an open lock", {"models_locked": False}), ("heat", {"temperatures_after": {"zone": 91.0, "card": "off"}}), ("a new file beside the stop", {"runtime_after": ["THERMAL_STOP.json", "x"]})):
        check(f"{name} is found", B.verify(f, good_r, {**r["facts"], **x})["operational"], "does not work")

    def fails(*a):
        raise RuntimeError("broken")
    shutil.rmtree(tmp / "results")
    B._ask = fails
    try:
        B.run("S1", tmp)
    except RuntimeError:
        pass
    check("a failure is written down and is not tried again", (json.loads((tmp / "results/S1.json").read_text(encoding="utf-8"))["state"], "once" in refused(lambda: B.run("S1", tmp))), ("failed", True))
    B._ask = ask

    print("what the process may not do during S1")
    tries = {"open the index": lambda: open(ROOT / "data/index/v4/units.jsonl", encoding="utf-8"), "open the graph": lambda: open(ROOT / "data/graph/relationships.jsonl", encoding="utf-8"),
             "open an evaluation folder": lambda: open(ROOT / "data/eval/dev_phrasings.jsonl", encoding="utf-8"), "load a store": lambda: __import__("qdrant_client"), "load a model library": lambda: __import__("torch"),
             "speak to Ollama": lambda: sys.audit("socket.connect", None, ("127.0.0.1", 11434))}      # the event itself: the offline wrapper would refuse a real one first
    out = {}
    for name, f in tries.items():
        try:
            f()
            out[name] = "possible"
        except PermissionError:
            out[name] = "refused"
        except Exception as e:
            out[name] = type(e).__name__
    check("index, graph, evaluation files, store, models, Ollama", out, {k: "refused" for k in tries})
    check("no store and no model library is in this process", [m for m in B.LIBRARIES if m in sys.modules], [])
    check("the earlier freezes and the stop are unchanged", {f: sha(f) for f in was}, was)
    check("the real folder has no result, and no confirmation written by this test", [str(p) for d in ("results", "presence") for p in (B.FOLDER / d).glob("*") if "invented for a test" in p.read_text(encoding="utf-8")], [])
    print("PASS" if not bad else f"{bad} FAILED")
    return bad


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
