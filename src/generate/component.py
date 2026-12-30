"""S8-C: the generation component behind one stable interface (`COMPONENT_VERSION`): a question in, one structured outcome out.

    c = Component.load(runtime)                                # retrieval, reranking, registers; no model is loaded here
    r = c.ask("What ... on 1 July 2021?", reference_date=date(2026, 9, 12))
    r["outcome"], r["text"], r["answer"], r["sentences"], r["trace"]

    p = prepare(bundle, registry, known, names, text_of)       # the two pure halves, for tests and for a saved bundle
    r = conclude(p, Generation(...))

The architecture is r7.3 with `qwen3:4b-instruct`, the *development* architecture: 0 of 4 of its fresh acceptance cases passed. Nothing
here approves it for production. Instructions, output format, options and claim checks are the frozen ones.

| outcome | when | kind of result |
|---|---|---|
| `answered` | statements passed the checks, and no gap is known. It does not mean "complete" or "verified" | answer |
| `partial` | the same, with a known gap, condition, conflict or doubt | answer |
| `insufficient_evidence` | no rule text of that time, none for that group, scope not settled, a defective text, or no record | evidence |
| `no_usable_statement` | evidence was supplied and the output was well formed, but no statement passed. **No finding about the circulars** | technical |
| `unsupported_question` | a date or range that was not read, no date, or a time after the snapshot | question |
| `invalid_model_output` | cut, not JSON, or not of the required form | technical |
| `runtime_failure` | the model could not be run, or a step before it failed | technical |
| `safety_interruption` | a safety limit stopped the run | technical |

- **A technical outcome never says that the circulars lack something.** It says what failed; the quoted evidence follows, as evidence.
- **Nothing is asked again and nothing is repaired.** One request for one question. The raw output, every claim with its decision, and the
  request's hash are in `trace`.
- `sentences` names the writer of every shown text: `model`, `program` or `source`.
- If no passage and no relationship or withdrawal record is supplied, the model is not asked (`trace.model_called` is False).
- After a safety stop the component stays stopped, until a person makes a new one.

**Limits.** The claim checks compare words, figures, dates and groups. They are no semantic verifier: a statement that leaves out a
condition can pass (F57, C111, C113), a wrong reading in the source's own words can pass, and a part of the question that nobody
mentions is not noticed when statements were shown. `material_omission: "not_checked"` says so in every outcome.
"""
import copy
import hashlib
import json
from dataclasses import dataclass, field

from src.generate import answer_build6 as AB6
from src.generate import answer_contract3 as CT
from src.generate import claim_check4 as C4
from src.generate import evidence_check as EC
from src.generate import evidence_v2 as E2
from src.generate import generation_input as GI
from src.generate import model_view6 as V6
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope_label as SL
from src.generate import status_layer as ST6
from src.generate.answer_build import day

COMPONENT_VERSION = "s8c-generation-1"
MODEL = "qwen3:4b-instruct"
OPTIONS = {"temperature": 0, "seed": 20261223, "num_predict": 1024}      # those of r7.3; a test compares them with the approved ones
OUTCOMES = ("answered", "partial", "insufficient_evidence", "no_usable_statement", "unsupported_question", "invalid_model_output", "runtime_failure", "safety_interruption")
KIND = {"answered": "answer", "partial": "answer", "insufficient_evidence": "evidence", "unsupported_question": "question", "no_usable_statement": "technical", "invalid_model_output": "technical",
        "runtime_failure": "technical", "safety_interruption": "technical"}
_NOT_EVIDENCE = " This says nothing about the circulars."
SAY = {"runtime_failure": "The local model could not be run, so no answer was generated." + _NOT_EVIDENCE,
       "safety_interruption": "A safety limit of this computer stopped the generation, so none of its output is shown." + _NOT_EVIDENCE,
       "input_too_large": "The evidence for this question is longer than the local model can take. Nothing was cut and the model was not asked." + _NOT_EVIDENCE}
EMPTY = json.dumps({"claims": [], "conflicts": [], "limits": [], "not_answered": []})
VERSIONS = {"component": COMPONENT_VERSION, "answer_build": AB6.BUILD6_VERSION, "extract": AB6.EX2.EXTRACT2_VERSION, "view": V6.VIEW6_VERSION, "status_layer": ST6.STATUS_LAYER_VERSION, "claim_check": C4.CLAIM_CHECK_VERSION,
            "answer_contract": CT.ANSWER3_VERSION, "prompt": CT.PROMPT_VERSION, "evidence_layer": E2.EVIDENCE_LAYER_VERSION}


class CheckFailed(RuntimeError):
    """An internal check found something. The question is not answered on such evidence."""


@dataclass
class Generation:
    """What a runtime gives back. `state`: completed, failed, safety_stop or not_called."""
    state: str
    text: str = ""
    done_reason: str | None = None
    code: str | None = None
    detail: str | None = None
    halt: str | None = None                 # set: no further request until a person decides
    record: dict = field(default_factory=dict)


def _sha(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _plain(x):
    return json.loads(json.dumps(x))


# ---------------------------------------------------------------- before the model

def prepare(bundle, registry, known, names, text_of=None):
    """Everything that a request and an answer need from one evidence bundle. Raises `CheckFailed`."""
    gi = GI.build(bundle, registry)
    given = {"generation_input": gi, "scope_labels": _plain(SL.labels2(bundle)), "relation_labels": _plain(RL.labels(bundle)), "record_names": RN.names(gi, names)}
    layer = _plain(ST6.build(bundle, known, names, text_of))
    bad = EC.check_generation_input(gi, bundle, registry) + ST6.check(layer, bundle, known)
    return _with_view(given, layer, bad)


def from_input(given, layer=None):
    """The same from a saved input (`generation_input`, `scope_labels`, `relation_labels`, `record_names`)."""
    return _with_view(given, layer or {"status_layer_version": ST6.STATUS_LAYER_VERSION, "temporary": [], "drafts": [], "scope_notes": [], "sha256": ST6._digest({"temporary": [], "drafts": [], "scope_notes": []})}, [])


def _with_view(given, layer, bad):
    a = [given[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")]
    view = V6.render(*a, layer)
    bad += V6.check(view, *a, layer)
    if bad:
        raise CheckFailed("; ".join(map(str, bad[:5])))
    request = {"model": MODEL, "messages": CT.messages(view), "format": CT.schema(view["can_cite"]), "options": dict(OPTIONS)}
    gi = given["generation_input"]
    return {"evidence": given, "layer": layer, "view": view, "request": request, "can_cite": view["can_cite"],
            "worth_asking": bool(view["can_cite"]) and (bool(gi["evidence"]) or any("relationship_id" in x or "withdrawn_on" in x for x in gi["records"]))}


# ---------------------------------------------------------------- after the model

def _outcome_of(a):
    """(outcome, code)"""
    code = a["refusal"]["code"] if a["refusal"] else None
    if a["status"] == "output_failed":
        return "invalid_model_output", code
    if a["status"] in ("answered", "partly_answered"):
        return "answered" if a["status"] == "answered" else "partial", None
    if code == "interpretation_unsuccessful":
        return "no_usable_statement", code
    # most circulars do not say whom they cover: a rejected statement must not hide behind that
    return ("no_usable_statement", "statements_rejected") if code == "scope_unsettled" and a["withheld"] else ("insufficient_evidence", code)


def _result(outcome, text, code=None, answer=None, sentences=(), trace=None, **more):
    return {"component_version": COMPONENT_VERSION, "outcome": outcome, "kind": KIND[outcome], "code": code, "says_something_about_the_circulars": KIND[outcome] in ("answer", "evidence"), "text": text, "answer": answer,
            "sentences": list(sentences), "claims_checked": "words, figures, dates and groups only; not a semantic verification", "material_omission": "not_checked", "development_only": True, **more, "trace": trace or {}}


def conclude(prepared, generation, trace=None):
    """The outcome for one generation. Pure: the same input gives the same result."""
    g, given = generation, prepared["evidence"]
    ev = V6.Evidence6(*(given[k] for k in ("generation_input", "scope_labels", "relation_labels", "record_names")))
    broken = g.state in ("failed", "safety_stop")
    a = AB6.build(ev, EMPTY if g.state == "not_called" else g.text, "stop" if g.state == "not_called" else None if broken else g.done_reason, layer=prepared["layer"])
    outcome, code = _outcome_of(a)
    if broken:                                                 # also when what arrived before the stop happens to be readable
        if a["status"] != "output_failed":
            raise CheckFailed("an interrupted output was read as an answer")
        outcome = "safety_interruption" if g.state == "safety_stop" else "runtime_failure"
        code = g.code or outcome
        a["refusal"] = {"code": code, "text": SAY.get(code, SAY[outcome])}
    public = {k: v for k, v in a.items() if k != "trace"}
    return _result(outcome, AB6.render_text(a), code, public, AB6.sentences(a), {
        **(trace or {}), "versions": VERSIONS, "model": prepared["request"]["model"], "model_called": g.state in ("completed", "failed", "safety_stop") and g.code not in ("input_too_large", "refused_before_load", "runtime_not_enabled"),
        "request_sha256": _sha(prepared["request"]), "view_sha256": hashlib.sha256(prepared["view"]["text"].encode("utf-8")).hexdigest(), "notes_added_to_the_view": prepared["view"]["added"]["rows"],
        "status_layer_sha256": prepared["layer"]["sha256"], "generation": {"state": g.state, "done_reason": g.done_reason, "code": g.code, "detail": g.detail, "halt": g.halt, "record": g.record},
        "raw_output": g.text, "claim_decisions": a["trace"]["items"], "output_failure": a["trace"]["output_failure"], "facts_not_shown": a["trace"]["facts_not_shown"], "passages_left_out": a["trace"]["passages_left_out"],
        "quotation_bounds": a["trace"]["quotation_bounds"]})


# ---------------------------------------------------------------- questions that are not searched or have no time

LIMITS = {"future": "It asks about a time that has not come yet.", "partly_future": "It asks about a time that has partly not come yet.",
          "after_snapshot": "It asks about a time after the day on which the texts were collected.", "partly_after_snapshot": "It asks about a time that is partly after the day on which the texts were collected."}
HOW = {"unsupported_date_expression": "Write each date or period in full, for example \"from 1 July 2021 to 30 September 2021\".", "past_tense_without_date": "Say for which date or period.",
       "invalid_calendar_date": "Give a date that exists.", "ambiguous_numeric_date": "Write the month as a word.", "comparison_endpoint_missing": "Name both dates or periods."}


def _unsupported(s5):
    """The outcome for a question that was not searched for a time, or None."""
    state, parse = s5["state"], s5["parse"]
    intent = (s5.get("plan") or {}).get("intent")
    if state in ("needs_clarification", "invalid_input"):
        xs = [x for x in parse["ambiguities"] if x["issue"] not in ("implied_present_endpoint", "date_role_inferred", "ui_date_not_applicable")]
        lines = [f"- {x['detail'][0].upper()}{x['detail'][1:]}." + (f" {HOW[x['issue']]}" if x["issue"] in HOW else "") for x in xs] or [f"- {s5.get('refusal')}"]
        code, head = state, "The question could not be read with certainty, so nothing was searched."
    elif state == "unsupported_only":
        lines, code, head = [f"- {LIMITS[x]}" for x in parse["date_limits"] if x in LIMITS], "period_not_covered", "No circular was searched for this question."
    elif state == "undated" and intent != "relationship":
        lines, code, head = ["- Name the date, or the two dates or periods to compare."], "no_date_given", "The question gives no time, and no answer without a time is built."
    else:
        return None
    text = "\n".join([head, *lines, "This says nothing about the circulars."])
    return _result("unsupported_question", text, code, None, [{"part": "clarification", "text": x.removeprefix("- "), "written_by": "program", "sources": [], "support": [code]} for x in [head, *lines]],
                   {"versions": VERSIONS, "model_called": False, "retrieval_state": state, "searches": len(s5.get("searches") or {})}, issues=[{k: x.get(k) for k in ("issue", "detail", "candidates")} for x in parse["ambiguities"]])


def _failed(stage, e):
    text = f"The question could not be processed: the step \"{stage}\" failed." + _NOT_EVIDENCE
    return _result("runtime_failure", text, f"failed_in_{stage}", None, [{"part": "failure", "text": text, "written_by": "program", "sources": [], "support": [stage]}],
                   {"versions": VERSIONS, "model_called": False, "stage": stage, "error": f"{type(e).__name__}: {e}"})


# ---------------------------------------------------------------- the component

class Component:
    """`retrieve(parsed) -> (S5 result, result to use)`, `annotate(result)`: injected, so that a test needs no model."""

    def __init__(self, retrieve, annotate, scope, registry, evidence_config, known, names, runtime, change_dates=None, text_of=None):
        self.retrieve, self.annotate, self.scope, self.registry, self.ecfg = retrieve, annotate, scope, registry, evidence_config
        self.known, self.names, self.runtime, self.change_dates, self.text_of = known, names, runtime, change_dates, text_of
        self.halted = None

    @classmethod
    def load(cls, runtime, strategy="sequential"):
        """The real pipeline on index revision 3. bge-m3 and the reranker are loaded at the first question, one after the other."""
        from src.retrieve import annotate as A
        from src.retrieve import search_v3 as S3
        from src.retrieve import settings as ST
        from src.retrieve import validity as V
        from src.retrieve.rerank import Reranker
        from src.retrieve.session import PipelineSession
        r = S3.load_retriever()
        session, acfg = PipelineSession(strategy, retriever=r), ST.load_annotate()
        graph, registry = A.GraphIndex.load(), A.Registry.load(acfg)

        def retrieve(parsed):
            s5 = r.retrieve(parsed)
            if s5["state"] != "retrieved":
                return s5, None
            if strategy == "sequential":
                session.release_query_model()
            try:
                return s5, Reranker(session.load_reranker(), session.rerank_config).rerank(s5, r.data).result
            finally:
                if strategy == "sequential":
                    session.release_reranker()
        c = cls(retrieve, lambda x: A.annotate(x, graph, registry, acfg), E2.scope_index(r.data.entries), registry, ST.load_evidence(), E2.registries(), RN.catalogue(), runtime,
                r.data.change_dates(V.DEFAULT_CONFIG), lambda u: r.data.units_by_id[u].text)
        c.session = session
        return c

    def ask(self, question, *, reference_date, **parse_options):
        from src.retrieve import range_guard
        if self.halted:
            text = f"The component is stopped after a safety event: {self.halted}. A person must decide before it goes on." + _NOT_EVIDENCE
            return _result("safety_interruption", text, "component_stopped", None, [{"part": "failure", "text": text, "written_by": "program", "sources": [], "support": ["safety event"]}], {"versions": VERSIONS, "model_called": False})
        stage = "reading_the_question"
        try:
            if self.change_dates is not None:
                parse_options.setdefault("change_dates", self.change_dates)
            parsed = range_guard.parse(question, reference_date=reference_date, **parse_options)
            stage = "retrieval"
            s5, result = self.retrieve(parsed)
            out = _unsupported(s5)
            if out:
                return out
            stage = "evidence"
            result = result or s5
            ann = self.annotate(result)
            bundle = E2.prepare(result, ann, self.scope, self.ecfg, known=self.known)
            bad = E2.check(bundle, result, ann, self.scope, self.ecfg, known=self.known)
            if bad:
                raise CheckFailed("; ".join(bad[:5]))
            stage = "model_input"
            p = prepare(bundle, self.registry, self.known, self.names, self.text_of)
        except Exception as e:                          # told as a failure with its step, never as missing evidence
            return _failed(stage, e)
        if p["worth_asking"]:
            try:
                g = self.runtime.generate(copy.deepcopy(p["request"]))
            except Exception as e:
                g = Generation("failed", code="runtime_failure", detail=f"{type(e).__name__}: {e}")
        else:
            g = Generation("not_called", code="nothing_to_cite")
        self.halted = g.halt or (g.detail or "a safety limit" if g.state == "safety_stop" else None)
        try:
            return conclude(p, g, {"retrieval_state": s5["state"], "bundle_inputs": bundle["inputs"]["digest"], "runtime": self.runtime.describe()})
        except Exception as e:
            out = _failed("answer", e)
            out["trace"].update(raw_output=g.text, generation={"state": g.state, "done_reason": g.done_reason, "code": g.code, "detail": g.detail})
            return out
