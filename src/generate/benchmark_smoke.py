"""The smoke test of the whole pipeline with the real encoder, reranker and language model (`SMOKE_VERSION`). Four frozen questions, started by a
person, one process for each.

    python -m src.generate.benchmark_smoke freeze                     # offline, once
    python -m src.generate.benchmark_smoke check                      # offline: does the freeze still hold, and what is missing to start
    python -m src.generate.benchmark_smoke run S2 --looked-at S1      # real models; refused without everything below

`run` refuses without: a freeze that holds against the files; `approval.json` that names this freeze, the question, and what was found about an overlap
with the evaluation questions; an approved thermal policy with the frozen numbers; a quiet reading of `environment.ps1` for this question, at most
ten minutes old; the question before it finished, working, and looked at by a person. **A question that began is never started again.**

`verify` answers one thing: did the parts work together as planned. **It never says that an answer is right.** For that, each question has points
for a reader (`reader` in `questions.json`), and the result keeps them open.

This module belongs to the benchmark harness, so product code does not import it. It has no evaluation data and gives no score.
"""
import argparse
import hashlib
import json
import math
import pathlib
import re
from datetime import date, datetime

from src import operations as O
from src import pipeline2 as P
from src import trace2 as T
from src.retrieve import validity as V

SMOKE_VERSION = "s91-smoke-1"
ROOT = V.ROOT
FOLDER = ROOT / "data/benchmark/s9.1/smoke"
MODEL_FILE = "data/benchmark/s8b/environment/s8b-env-2.json"
FRESH_MINUTES = 10


class SmokeRefused(RuntimeError):
    """The question may not be started. Nothing was loaded."""


def sha_of(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def _json(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def _write(p, x, mode="w"):
    with open(p, mode, encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(x, indent=1, ensure_ascii=False, default=str) + "\n")


def questions(folder=FOLDER):
    return _json(pathlib.Path(folder) / "questions.json")


# ------------------------------------------------------------ the freeze

def _state(folder):
    """What is frozen, as it is now. `operations.yaml` is there by its numbers, because an approval of the policy is written into that file."""
    from src.index import embed
    from src.retrieve import settings as ST
    code = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*.py") if p.relative_to(ROOT / "src").parts[0] not in ("eval", "baseline"))
    c = embed.EmbeddingConfig.local()
    files = {f: sha_of(ROOT / f) for f in (*code, "config.yaml", "pipeline.yaml", MODEL_FILE)}
    files.update({f: sha_of(folder / f) for f in ("questions.json", "environment.ps1")})
    return {"files": files, "identities": P.identities(), "policy_sha256": O.thermal_policy().sha256, "computer": O.computer(), "tracing": O.tracing(),
            "models": {"embedding": {"model_id": c.model_id, "revision": c.revision, "fingerprint": c.fingerprint}, "reranker": ST.load_rerank().to_dict(), "generator": _json(ROOT / MODEL_FILE)["identity"]}}


def freeze(folder=FOLDER):
    folder = pathlib.Path(folder)
    if (folder / "freeze.json").exists():
        raise SmokeRefused("a freeze exists; a new one needs a new folder")
    _write(folder / "freeze.json", {"freeze_version": SMOKE_VERSION, "frozen_on": date.today().isoformat(), **_state(folder)}, "x")
    return _json(folder / "freeze.json")


def changed(folder=FOLDER):
    """What is no longer as it was frozen."""
    folder = pathlib.Path(folder)
    was, now = _json(folder / "freeze.json"), json.loads(json.dumps(_state(folder), default=str))
    out = [f"{f} ({'new' if f not in was['files'] else 'gone' if f not in now['files'] else 'changed'})" for f in sorted({*was["files"], *now["files"]}) if was["files"].get(f) != now["files"].get(f)]
    out += [f"{f} (changed)" for f in now["identities"] if was["identities"].get(f) != now["identities"][f] and f not in was["files"]]
    return out + [k for k in ("policy_sha256", "computer", "tracing", "models") if was[k] != now[k]]


# ------------------------------------------------------------ may it start?

def _policy_active():
    return O.thermal_policy().active


def ready(k, looked_at=None, folder=FOLDER):
    """The frozen question `k`, or `SmokeRefused`."""
    folder = pathlib.Path(folder)

    def need(ok, why):
        if not ok:
            raise SmokeRefused(f"{k}: {why}")
    need((folder / "freeze.json").exists(), "the inputs are not frozen")
    other = changed(folder)
    need(not other, f"changed since the freeze: {', '.join(other[:8])}")
    q = questions(folder)
    need(k in q["order"], "no such question")
    need((folder / "approval.json").exists(), "there is no approval of the smoke test")
    a = _json(folder / "approval.json")
    need(a.get("freeze_sha256") == sha_of(folder / "freeze.json"), "the approval names another freeze")
    need(a.get("approved_by") and a.get("approved_on"), "the approval does not say by whom and when")
    need(a.get("overlap_with_the_evaluation"), "the approval does not say what was found about an overlap with the evaluation questions")
    need(k in a.get("questions", ()), "this question is not approved")
    need(_policy_active(), "the thermal policy is proposed and not approved")
    result = lambda x: folder / "results" / f"{x}.json"
    need(not result(k).exists(), "it was started before, and a question is sent once")
    i = q["order"].index(k)
    if i:
        before = q["order"][i - 1]
        r = _json(result(before)) if result(before).exists() else {}
        need(r.get("state") == "finished" and r.get("operational") == "works", f"{before} has not run, or it did not work: the test does not go on")
        need(looked_at == before, f"nobody has said that they looked at the trace of {before} (--looked-at {before})")
    e = folder / "environment" / f"{k}.json"
    need(e.exists(), f"there is no reading of the idle computer: run environment.ps1 {k}")
    e = json.loads(e.read_text(encoding="utf-8-sig"))
    need(e.get("quiet") is True, f"the computer was not quiet: {e.get('over_the_limit')}")
    minutes = (datetime.now().astimezone() - datetime.fromisoformat(e["read"])).total_seconds() / 60
    need(0 <= minutes <= FRESH_MINUTES, f"the reading of the idle computer is {minutes:.0f} minutes old")
    return q["questions"][k]


# ------------------------------------------------------------ what a finished question must show

_one_line = lambda s: re.sub(r"\s+", " ", s).strip()


def _number(x):
    x = x.get("score") if isinstance(x, dict) else x
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def verify(k, q, r, facts):
    """`r`: what `Pipeline.ask` returned. `facts`: `events` of the model session, `query_vector`, `corpus` {document: corpus}, `texts` {entry: text}."""
    spec, t = q["questions"][k], r["trace"]
    st = {s["stage"]: s for s in t["stages"]}
    checks = []

    def check(name, ok, seen=None):
        checks.append({"check": name, "ok": bool(ok), "seen": seen})
    early, events, vec = spec["path"] == "ends_early", [e["event"] for e in facts["events"]], facts["query_vector"]
    check("the trace is complete and sound", not r["trace_problems"] and not T.check(t) and r["trace_saved"]["saved"] and [s["stage"] for s in t["stages"]] == list(T.STAGES), r["trace_problems"] or r["trace_saved"])
    check("the outcome is an expected one", r["outcome"] in spec["outcomes"] and (spec["code"] is None or r["code"] == spec["code"]), [r["outcome"], r["code"]])
    check("the days read from the question", st["period_resolution"].get("endpoints") == spec["endpoints"], st["period_resolution"].get("endpoints"))
    searches = st["retrieval"].get("searches") or {}
    n = {x["search_date"]: x["eligible_entries"] for x in searches.values()}
    check("the days and the number of eligible entries", n == spec["searches"], n)

    heat = t.get("thermal") or {}
    called = bool(st["generation"].get("model_called"))
    stages = [w["stage"] for w in heat.get("waits") or []]
    want = [] if early else ["encoder", "reranker", *(["generator"] if called else [])]
    sensors = heat.get("sensors") or {}
    check("heat was watched from start to end", heat and heat["policy_status"] == "approved" and not heat["stop"] and stages == want and set(sensors) == {"zone", "card"} and sensors["zone"]["readings"] > 0 and sensors["card"]["readings"] + sensors["card"]["asleep"] > 0,
          {"stages": stages, "sensors": sensors, "stop": heat.get("stop")})

    if early:
        later = [s["stage"] for s in t["stages"][T.STAGES.index("retrieval"):-1] if s["status"] == "ran"]
        check("no model was loaded", not events and vec is None and not called and not later, {"events": events, "ran": later})
        return _result(spec, checks)

    check("the real encoder made the vector", vec and vec["dimension"] == 1024 and abs(vec["norm"] - 1) < 1e-3 and vec["seconds"] > 0 and "release_query_model" in events, vec)
    check("one model at a time, in the planned order", events == ["release_query_model", "load_reranker", "release_reranker"], events)
    rr = st["reranking"]
    scores = [[_number(g["score"]) for g in x] for x in rr["ranking"].values()]
    check("the real reranker scored every candidate", rr["scorer"].get("model_id") == rr["settings"]["model"] and len(scores) == len(searches) and all(x and None not in x and len(set(x)) > 1 for x in scores),
          {"scorer": rr["scorer"].get("model_id"), "scored": [len(x) for x in scores]})
    g = st["generation"]
    rec = g.get("record") or {}
    if called:
        check("the generator was asked once and finished", g["runtime"].get("runtime") == "ollama" and g["runtime"].get("requests_sent") == 1 and g["state"] == "completed" and g["done_reason"] == "stop" and g["raw_output"],
              {"runtime": g["runtime"], "state": g["state"], "done_reason": g["done_reason"], "detail": g["detail"]})
        lost = rec.get("memory_not_returned_mib") or {}
        check("every model was unloaded and its memory came back", (rec.get("unload") or {}).get("unloaded") is True and lost and max(lost.values()) <= 500 and not g["halt"] and events[-1:] == ["release_reranker"], {"unload": rec.get("unload"), "not_returned_mib": lost})
    else:
        s = st["sufficiency_and_skipping"].get("skipped") or {}
        check("the generator was left out for a reason that is named", s.get("code") and g["status"] == "skipped" and r["outcome"] in ("partial", "insufficient_evidence"), s)

    cards = st["evidence_preparation"]["cards"]
    cited = {c["citation_id"]: c for x in cards for c in x["citations"]}
    day_of = {x["search_key"]: x["segment_id"] for x in st["eligibility"]["segments"] if x.get("search_key")}
    found = [(day_of.get(key), d) for key, x in searches.items() for h in x["pool"] for d in h["document_ids"]]
    check("the expected document was found", all((f["segment_id"], f["document_id"]) in found for f in spec["find"]), [f["document_id"] for f in spec["find"] if (f["segment_id"], f["document_id"]) not in found])
    check("evidence for the asked days only", {x["segment_id"] for x in cards} <= set(spec["evidence_days"]), sorted({x["segment_id"] for x in cards}))
    if spec["live_only"]:
        dead = sorted({c["document_id"] for c in cited.values() if facts["corpus"].get(c["document_id"]) != "live"})
        check("live texts only", not dead, dead)
    if spec["open_validity"]:
        of = {(o["segment_id"], o["document_id"]) for o in spec["open_validity"]}
        support = [x["applicable_rule_support"] for x in cards if any((x["segment_id"], c["document_id"]) in of for c in x["citations"])]
        check("evidence with an open time is marked", all(s in ("not_established", "partly_established", "none") for s in support), support or "not among the evidence")
    used = {s["id"] for x in r["sentences"] for s in x["sources"]}
    check("every citation leads to its evidence", used <= {*cited, *_other_sources(r, t)}, sorted(used - set(cited)))
    in_answer = {cited[i]["document_id"] for i in used if i in cited}
    check("what the program must say is said", all(w in r["text"] for f in spec["find"] if f["document_id"] in in_answer for w in f["if_cited_the_answer_says"]), sorted(in_answer))
    wrong = []
    for x in r["sentences"]:
        if x["written_by"] == "source":
            of = [_one_line(facts["texts"][cited[s["id"]]["entry_id"]]) for s in x["sources"] if s["id"] in cited]
            if not of or not all(_one_line(x["text"]) in y for y in of):
                wrong.append(x["text"][:80])
    check("every quotation is in its source, word for word", not wrong, wrong)
    return _result(spec, checks)


def _other_sources(r, t):
    """Identifiers of sentences of the program that lead to a registry or a relationship, not to a passage."""
    return {s["id"] for x in r["sentences"] if x["written_by"] == "program" for s in x["sources"]}


def _result(spec, checks):
    return {"operational": "works" if all(c["ok"] for c in checks) else "does not work", "checks": checks,
            "answer": {"status": "to be read by a person", **{k: spec["reader"][k] for k in ("right", "wrong", "source")}}}


# ------------------------------------------------------------ one question with the real models

def _facts(p):
    import numpy as np
    enc = p.parts.retriever.encoder
    v = next(iter(enc._vectors.values()), None)
    return {"events": p.session.events, "query_vector": None if v is None else {"dimension": int(np.size(v)), "norm": float(np.linalg.norm(v)), "seconds": sum(enc.encode_seconds)},
            "corpus": {e.document_id: e.corpus for e in p.parts.data.entries}, "texts": {e.entry_id: p.parts.data.text_of[e.entry_id] for e in p.parts.data.entries}}


def _load(q):
    from src.generate.benchmark_runtime_parts import parts
    return P.Pipeline.load(q["configuration"], harness=parts(), purpose=q["trace_purpose"])


def run(k, looked_at=None, folder=FOLDER):
    folder = pathlib.Path(folder)
    spec, q = ready(k, looked_at, folder), questions(folder)
    (folder / "results").mkdir(exist_ok=True)
    f = folder / "results" / f"{k}.json"
    about = {"smoke_version": SMOKE_VERSION, "question_id": k, "question": spec["question"], "freeze_sha256": sha_of(folder / "freeze.json"), "started_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    _write(f, {**about, "state": "started"}, "x")                    # from here on this question counts as sent
    try:
        p = _load(q)
        r = p.ask(spec["question"], reference_date=date.fromisoformat(q["reference_date"]))
        v = verify(k, q, r, _facts(p))
    except BaseException as e:
        _write(f, {**about, "state": "failed", "error": f"{type(e).__name__}: {e}"})
        raise
    _write(f, {**about, "state": "finished", "trace": r["trace_saved"].get("file"), "outcome": r["outcome"], "code": r["code"], "seconds": r["trace"]["seconds"], **v, "text": r["text"]})
    return _json(f)


def main():
    a = argparse.ArgumentParser(description="The smoke test of the pipeline. One question for each process.")
    a.add_argument("what", choices=("freeze", "check", "run"))
    a.add_argument("question", nargs="?")
    a.add_argument("--looked-at")
    a = a.parse_args()
    try:
        if a.what == "freeze":
            freeze()
            print("frozen:", sha_of(FOLDER / "freeze.json"))
        elif a.what == "check":
            print("changed since the freeze:", changed() or "nothing")
            for k in questions()["order"]:
                try:
                    ready(k)
                    print(f"{k}: may start")
                except SmokeRefused as e:
                    print(f"refused, {e}")
        else:
            r = run(a.question, a.looked_at)
            print(f"{r['question_id']}: {r['operational']}\n" + "\n".join(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f"   {c['seen']}") for c in r["checks"]) + f"\n\n{r['text']}\n\nWhether this answer is right: {r['answer']['status']}")
            return r["operational"] != "works"
    except SmokeRefused as e:
        print("refused,", e)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
