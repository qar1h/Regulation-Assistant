"""What a trace keeps for each purpose (`src/trace2.py`). Invented records with marked words; no model.

    python -m tests.test_trace2
"""
import hashlib
import json
import pathlib
import re
import tempfile

from src import operations as O
from src import trace as T1
from src import trace2 as T

Q = "My name is Zyxwina Quellmark, PAN QQZZP4455K. What did RBI/2022-23/111 say about NBFCs on 15 September 2019 from 1 July to noon?"
SECRETS = ("Zyxwina", "Quellmark", "QQZZP4455K", "RBI/2022-23/111", "15 September", "to noon", "say about")


def rule(purpose):
    return O.trace_rule(purpose, log_question=purpose == "debugging")


def filled(purpose):
    """A record with the question's words in every place where a stage can put them, and in places that no stage uses."""
    t = T.Trace(Q, {"name": "final", "stops_after": "answer", "tracing": rule(purpose).to_dict()} if purpose else {"name": "final"}, reference_date="2026-09-12", components={"pipeline": "x-1"}, artifacts={"pipeline.yaml": "ab" * 32})
    with t.stage("query_understanding") as s:
        s.update(status_of_the_question="needs_clarification", intent="point_in_time", references=[{"raw": "RBI/2022-23/111", "normalised": "RBI/2022-23/111", "document_ids": [12382]}], institutions=[{"raw": "NBFCs Quellmark", "category": "nbfc"}])
    t.note("period_resolution", within="query_understanding", date_source="explicit_text", date_basis="explicit_text: day 2019-09-15 from '15 September 2019'", endpoints=[["as_of", "2019-09-15", "2019-09-15"]], mentions=[{"text": "15 September 2019", "cue": "say about", "problem": None, "role": "as_of"}])
    t.note("clarification", within="query_understanding", issues=[{"issue": "unsupported_date_expression", "detail": "'from 1 July to noon' cannot be read", "candidates": ["to noon"]}])
    t.note("eligibility", within="retrieval", segments=[{"segment_id": "as_of[0]", "search_key": "k", "looked_up": [{"unit_id": "1::a", "reason": "not_yet_in_force", "exclusion": {"reference": "DOR.X/1", "sentence": "These Directions shall come into effect at once"}}]}])
    with t.stage("retrieval") as s:
        s.update(state="retrieved", searches={"k": {"pool": [{"text_hash": "h1", "entry_ids": ["1::a"], "dense_rank": 1}]}})
    with t.stage("evidence_preparation") as s:
        s.update(cards=[{"card_id": "E1", "segment_id": "as_of[0]", "text_hash": "h1", "band": "ordinary", "citations": [{"citation_id": "E1.1", "document_id": 1, "entry_id": "1::a"}]}], can_cite=["E1.1"], expansion_requests=[{"segment_id": "as_of[0]", "text_hashes": [], "reason": "Quellmark wants more"}],
                 sufficiency={"findings": [{"code": "start_dates_not_established", "detail": "the start dates of these cards are assumed"}]})
    with t.stage("generation") as s:
        s.update(model_called=True, state="completed", code=None, detail=f"HTTP 400 {Q}", halt=None, done_reason="stop", raw_output=json.dumps({"claims": [{"text": f"{Q} said A."}]}), request={"model": "m", "messages": [{"role": "user", "content": Q}], "options": {"seed": 1}}, request_sha256="cd" * 32,
                 record={"answer": {"thinking_text": Q, "final_chunk": {"message": {"content": Q}}}, "watchdog": {"tripped": None}, "never_seen_field": Q, "num_ctx": 4096})
    with t.stage("claim_checking") as s:
        s.update(decisions=[{"field": "claims", "shown": True, "text": "Quellmark said A.", "cites": ["E1.1"], "findings": [{"check": "number", "outcome": "unresolved", "why": "'4455' in Quellmark is not in E1.1"}]}])
    t.note("final_answer", within="claim_checking", outcome="partial", written={"model": [{"part": "claim", "text": "Quellmark said A.", "sources": ["E1.1"], "support": ["E1.1"]}], "program": [], "source": []})
    for s in ("reranking", "annotation", "sufficiency_and_skipping"):
        t.note(s, within="retrieval")
    try:
        with t.stage("reranking"):
            raise ValueError(f"bad pair: {Q}")
    except ValueError:
        pass
    t.of("reranking").update(status="ran")
    return t, t.finish({"outcome": "partial", "kind": "answer", "code": "c", "says_something_about_the_circulars": True, "text": f"You asked: {Q}", "stopped_after": None})


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:900] + f"\n     want {want!r}"[:700]))
    sha = hashlib.sha256(Q.encode("utf-8")).hexdigest()
    of = lambda d, s: next(x for x in d["stages"] if x["stage"] == s)

    print("development, evaluation, debugging: the question and its hash")
    for p in ("development", "evaluation", "debugging"):
        d = filled(p)[1]
        check(p, (d["question"], d["question_sha256"], d["privacy"]["purpose"], of(d, "generation")["request"]["messages"][0]["content"], Q in json.loads(of(d, "generation")["raw_output"])["claims"][0]["text"]), (Q, sha, p, Q, True))

    print("a user's question: the hash only")
    t, d = filled("interactive")
    text = json.dumps(d, ensure_ascii=False)
    check("no word of it is anywhere in the record", [w for w in SECRETS if w.lower() in text.lower()], [])
    check("the hash and the length are there", (d["question"], d["question_sha256"], d["question_chars"]), (None, sha, len(Q)))
    check("a field that this module has never seen is withheld too", of(d, "generation")["record"]["never_seen_field"].startswith("<withheld"))
    check("without any rule in the configuration it is treated the same way", [w for w in SECRETS if w.lower() in json.dumps(filled(None)[1]).lower()], [])
    print("what is left for finding a fault")
    q = of(d, "query_understanding")
    check("parser: status, intent, documents, groups", (q["status_of_the_question"], q["intent"], q["references"][0]["document_ids"], q["institutions"][0]["category"]), ("needs_clarification", "point_in_time", [12382], "nbfc"))
    check("dates: where from, which day, which problem", (of(d, "period_resolution")["date_source"], of(d, "period_resolution")["date_basis"], of(d, "period_resolution")["endpoints"], of(d, "clarification")["issues"][0]["issue"]), ("explicit_text", "explicit_text", [["as_of", "2019-09-15", "2019-09-15"]], "unsupported_date_expression"))
    check("search: entries, ranks, reasons for leaving out, with the words of the circular", (of(d, "retrieval")["searches"]["k"]["pool"][0]["entry_ids"], of(d, "eligibility")["segments"][0]["looked_up"][0]["reason"], of(d, "eligibility")["segments"][0]["looked_up"][0]["exclusion"]["sentence"][:16]), (["1::a"], "not_yet_in_force", "These Directions"))
    g = of(d, "generation")
    check("generation: state, hash of the request, settings, numbers", (g["state"], g["request_sha256"], g["request"]["options"], g["record"]["num_ctx"], g["done_reason"]), ("completed", "cd" * 32, {"seed": 1}, 4096, "stop"))
    check("statements: which check found what, and what was cited", (of(d, "claim_checking")["decisions"][0]["findings"][0]["check"], of(d, "claim_checking")["decisions"][0]["cites"]), ("number", ["E1.1"]))
    check("the kind of an error, not its words", of(d, "reranking")["error"].split(" ")[0], "ValueError")
    check("a withheld text has a hash and a length, so two equal ones can be found", (of(d, "claim_checking")["decisions"][0]["text"] == of(d, "final_answer")["written"]["model"][0]["text"], bool(re.fullmatch(r"<withheld sha256:[0-9a-f]{16} chars:\d+>", of(d, "claim_checking")["decisions"][0]["text"]))), (True, True))
    check("the checker of traces still works on it", T.check(d), [])
    check("... and still finds a contradiction", bool(T.check({**d, "result": {**d["result"], "kind": "technical"}})))

    print("why a model was stopped is not private")
    t = T.Trace(Q, {"tracing": rule("interactive").to_dict()})
    with t.stage("generation") as s:
        s.update(state="safety_stop", code="safety_interruption", detail="thermal stop (emergency) at zone: 96 degrees; the limit is 95", halt="thermal stop (emergency) at zone: 96 degrees; the limit is 95")
    check("a safety stop keeps its reason", "96 degrees" in of(t.record(), "generation")["detail"] and "96 degrees" in of(t.record(), "generation")["halt"])

    print("on disk")
    with tempfile.TemporaryDirectory() as f:
        p = filled("interactive")[0].save(pathlib.Path(f))
        raw = p.read_text(encoding="utf-8")
        check("the file too, and no other file", ([w for w in SECRETS if w.lower() in raw.lower()], [x.name for x in pathlib.Path(f).iterdir()]), ([], [p.name]))
    home = str(pathlib.Path.home())
    t = T.Trace("q", {"tracing": rule("development").to_dict()})
    with t.stage("retrieval") as s:
        s["path"] = home + "\\x"
    check("folders and names of this computer are still taken out", home in json.dumps(t.record()).replace("\\\\", "\\"), False)
    check("the accepted module is not touched", (T1.TRACE_VERSION, T1.Trace is T.Trace, T.STAGES is T1.STAGES), ("s9-trace-1", False, True))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
