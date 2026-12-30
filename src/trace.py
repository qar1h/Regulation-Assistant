"""Local execution traces (S9, `TRACE_VERSION`): one question, one record of what was done with it.

    t = Trace(question, configuration)
    with t.stage("retrieval") as s: s["state"] = ...           # timed; an exception marks it as failed and goes on
    t.note("eligibility", within="retrieval", ...)             # done inside another stage: no time of its own
    t.skip("reranking", "why")                                 # deliberately not run
    record = t.finish(result); t.save(folder); check(record)   # problems, as text

- **All twelve stages are always there**, in order, each `ran`, `skipped` (with the reason), `failed` (with the error) or `not_reached`.
  A stage that never began cannot look as if it had passed.
- **A record stays on this computer.** This module has no network code. The folder is `data/traces/`, which Git ignores.
- **What is left out.** Folder paths of this computer, the account name, and every value of an environment variable whose name says that it is
  secret are replaced in all texts, except in the question and the raw output, which are kept as they were. A question can hold personal
  information if somebody writes it there: the files belong to the person who asked, and may be deleted at any time.
- `check` compares the stages with one another: periods, search candidates, evidence, citations, statements, outcome. It finds a record that
  contradicts itself. It cannot tell whether an answer is right.
"""
import json
import os
import pathlib
import re
import time
import uuid
from contextlib import contextmanager
from datetime import datetime

TRACE_VERSION = "s9-trace-1"
ROOT = pathlib.Path(__file__).resolve().parents[1]
FOLDER = ROOT / "data" / "traces"
STAGES = ("query_understanding", "period_resolution", "clarification", "eligibility", "retrieval", "reranking", "annotation", "evidence_preparation",
          "sufficiency_and_skipping", "generation", "claim_checking", "final_answer")
STATUS = ("ran", "skipped", "failed", "not_reached")
AS_IT_WAS = frozenset({"question", "raw_output"})
_SECRET = re.compile(r"key|token|secret|passw|credential|auth", re.I)


def _replacements():
    home = pathlib.Path.home()
    out = [(str(ROOT), "<project>"), (str(home), "<home>")]
    out += [(v, "<secret>") for k, v in os.environ.items() if _SECRET.search(k) and len(v) >= 8 and not pathlib.Path(v).exists()]
    forms = [(f, y) for x, y in out for f in {x, x.replace("\\", "/"), x.replace("\\", "\\\\")}]
    return [(re.compile(re.escape(f), re.I), y) for f, y in sorted(forms, key=lambda p: -len(p[0]))] + [(re.compile(rf"\b{re.escape(home.name)}\b", re.I), "<user>")]


def scrub(x, _r=None):
    r = _r or _replacements()
    if isinstance(x, str):
        for rx, y in r:
            x = rx.sub(y, x)
        return x
    if isinstance(x, dict):
        return {scrub(str(k), r): v if k in AS_IT_WAS else scrub(v, r) for k, v in x.items()}
    if isinstance(x, (list, tuple, set, frozenset)):
        return [scrub(v, r) for v in (sorted(x, key=str) if isinstance(x, (set, frozenset)) else x)]
    return x if x is None or isinstance(x, (bool, int, float)) else scrub(str(x), r)


class Trace:
    def __init__(self, question, configuration, **about):
        self._t0 = time.perf_counter()
        self.data = {"trace_version": TRACE_VERSION, "trace_id": str(uuid.uuid4()), "started_at": datetime.now().astimezone().isoformat(timespec="seconds"), "state": "running",
                     "question": question if isinstance(question, str) else repr(question), **about, "configuration": configuration,
                     "stages": [{"stage": s, "status": "not_reached", "seconds": None} for s in STAGES], "result": None, "seconds": None}

    def of(self, stage):
        x = next((s for s in self.data["stages"] if s["stage"] == stage), None)
        if x is None:
            raise KeyError(f"no stage is named {stage!r}")
        return x

    @contextmanager
    def stage(self, stage):
        x, t = self.of(stage), time.perf_counter()
        try:
            yield x
            x["status"] = "ran"
        except Exception as e:
            x.update(status="failed", error=f"{type(e).__name__}: {e}")
            raise
        finally:
            x["seconds"] = time.perf_counter() - t

    def note(self, stage, within, **what):
        self.of(stage).update(status="ran", seconds=None, timed_within=within, **what)

    def skip(self, stage, reason, **what):
        self.of(stage).update(status="skipped", reason=reason, **what)

    def record(self):
        return scrub(json.loads(json.dumps(self.data, ensure_ascii=False, default=str)))

    def finish(self, result):
        self.data.update(state="finished", result=result, seconds=time.perf_counter() - self._t0)
        return self.record()

    def save(self, folder=FOLDER):
        folder = pathlib.Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        p, tmp = folder / f"{self.data['trace_id']}.json", folder / f"{self.data['trace_id']}.part"
        tmp.write_text(json.dumps(self.record(), ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)
        return p


def check(d):
    """Problems of a finished record, as text."""
    bad, names = [], [s.get("stage") for s in d["stages"]]
    if names != list(STAGES):
        return [f"the stages are {names}"]
    s = {x["stage"]: x for x in d["stages"]}
    r = d["result"] or {}
    outcome, kind = r.get("outcome"), r.get("kind")
    bad += [f"{n}: status {x['status']!r}" for n, x in s.items() if x["status"] not in STATUS]
    bad += [f"{n}: skipped without a reason" for n, x in s.items() if x["status"] == "skipped" and not x.get("reason")]
    failed = [i for i, n in enumerate(STAGES) if s[n]["status"] == "failed"]
    if failed:
        bad += [f"{n}: {s[n]['status']} after {STAGES[failed[0]]} had failed" for n in STAGES[failed[0] + 1:] if s[n]["status"] != "not_reached"]
        if kind != "technical":
            bad.append(f"{STAGES[failed[0]]} failed and the outcome is {outcome!r}")
    elif d["state"] == "finished":
        last = max((i for i, n in enumerate(STAGES) if s[n]["status"] != "not_reached"), default=-1)
        bad += [f"{n}: not reached, and a later stage was" for n in STAGES[:last] if s[n]["status"] == "not_reached"]
    if kind == "technical" and r.get("says_something_about_the_circulars"):
        bad.append(f"{outcome}: a technical outcome says something about the circulars")
    g, skipped = s["generation"], s["sufficiency_and_skipping"].get("skipped")
    if g.get("state") in ("failed", "safety_stop") and kind != "technical":
        bad.append(f"the generation ended as {g['state']} and the outcome is {outcome!r}")
    if skipped and (g.get("model_called") or g["status"] == "ran"):
        bad.append("the question was skipped and the model was called")
    searches = s["retrieval"].get("searches") or {}
    pool = {k: {x["text_hash"]: set(x.get("entry_ids", [])) for x in v.get("pool", [])} for k, v in searches.items()}
    key = {x["segment_id"]: x.get("search_key") for x in s["eligibility"].get("segments") or []}
    extra = {(x["segment_id"], h) for x in s["evidence_preparation"].get("expansion_requests") or [] for h in x["text_hashes"]}
    for x in s["reranking"].get("segments") or []:
        if key.get(x["segment_id"]) != x["search_key"]:
            bad.append(f"reranking: {x['segment_id']} belongs to another search")
        bad += [f"reranking: {i['text_hash'][:12]} was not a candidate of {x['segment_id']}" for xs in x["lists"].values() for i in xs if i["text_hash"] not in pool.get(x["search_key"], {})]
    cited = set()
    for c in s["evidence_preparation"].get("cards") or []:
        if c["segment_id"] not in key:
            bad.append(f"{c['card_id']}: period {c['segment_id']} was not asked")
            continue
        found = pool.get(key[c["segment_id"]], {}).get(c["text_hash"])
        if found is None and (c["segment_id"], c["text_hash"]) not in extra:
            bad.append(f"{c['card_id']}: no search of {c['segment_id']} found it")
        for ci in c["citations"]:
            cited.add(ci["citation_id"])
            if found is not None and ci["entry_id"] not in found:
                bad.append(f"{ci['citation_id']}: {ci['entry_id']} is no member of that text")
    supplied = set(s["evidence_preparation"].get("can_cite") or [])
    if not {i for i in supplied if i.startswith("E")} <= cited:
        bad.append(f"supplied for citation and on no card: {sorted({i for i in supplied if i.startswith('E')} - cited)[:3]}")
    written = s["final_answer"].get("written") or {}
    shown = {x["text"] for x in s["claim_checking"].get("decisions") or [] if x.get("shown")}
    for x in written.get("model", []):
        if x["text"] not in shown:
            bad.append(f"a sentence is given to the model and no accepted statement has it: {x['text'][:60]!r}")
        bad += [f"a model sentence cites {i}, which was not supplied" for i in x["sources"] if i not in supplied]
    if written.get("model") and not g.get("model_called"):
        bad.append("model sentences without a model")
    return bad
