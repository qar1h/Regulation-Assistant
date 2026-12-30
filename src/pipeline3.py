"""The one way into the application, for running with real models (`PIPELINE3_VERSION`): `src/pipeline.py` with a thermal guard around every model,
a rule for what a trace keeps, and a mark on evidence whose time is not settled.

    p = Pipeline.load("final")                                         # a user's question: the trace keeps its hash, not its words
    p = Pipeline.load("final", harness=parts(), purpose="development") # with the local language model, which takes one request
    r = p.ask(question, reference_date=date(2026, 9, 12))

Stages, order, checks and configurations are those of `pipeline.py`, which stays as it was accepted. The answers differ in one point only, the last below.
This is the successor of `src/pipeline2.py`, which is protected and stays as it was on 29 December 2026. On 30 December the changes below were first made in
that file (C131); its bytes of that time are in `data/benchmark/s9.2/revised/`. `pipeline2.py` itself can load no real model: only this module opens the lock.
What is new against it:

- **Heat.** One guard watches from the start of a question to its end. Encoder, reranker and language model each start only when the computer has
  been cool for a minute. The reranker is stopped between two texts, the language model by cutting its connection. A thermal stop is a
  `safety_interruption` and says nothing about the circulars. **While its file is there no pipeline works, and no code removes it.**
- **`load` refuses while the thermal policy is only proposed**, and on a computer or firmware on which the sensor was not identified.
- **It is the only way to a real model.** `src/model_gate.py` locks the models for all other code; this module opens them for its own running guard.
- **A cool start for each question**, if `start_cool` is set: the question is not even read before both sensors were cool for a minute.
- **Words of a question.** `purpose` names the rule (`operations.yaml`). Without it the closed one holds.
- **Evidence whose time is not settled** (review of 30 December 2026). That a passage passed the filter by date is no finding that it applied. A passage
  that is limited in time as a whole, without a settled end, now has the role `unresolved_applicability_evidence` and does not support a rule: in the
  evidence, in the text for the model, in the checks, in the answer and in the trace (`evidence_v5`, `component4`). Each card in the trace has
  `applicable_rule_support`: `established`, `partly_established` (one provision is open, the rest is rule text; or a scheme with several dated actions of which
  one was still open), `not_established`, or `none`.
  `evidence_validity` gives the same for each citation, with the standing of each dated action. **An evaluation must read these fields.**
"""
from src import model_gate
from src import operations as O
from src import pipeline as _P1
from src import thermal as H
from src import thermal2 as H2
from src import thermal_sources as TS
from src import trace2 as T
from src.generate import component4 as C2
from src.generate import evidence_v5 as E4
from src.generate import runtime as RT
from src.generate import status_layer3 as SL2
from src.retrieve import validity as V

PIPELINE3_VERSION = "s93-pipeline-3"
THERMAL_KEY = "thermal"


class _Outcomes:
    """`component4`; a stage that was ended for heat gets the outcome of a safety event."""

    def __getattr__(self, name):
        return getattr(C2, name)

    def failed(self, stage, error):
        return C2.interrupted(str(error)) if isinstance(error, H.ThermalStop) else C2.failed(stage, error)


_M = V._second(_P1, T=T, C2=_Outcomes(), E3=E4, PIPELINE_VERSION=PIPELINE3_VERSION)
Parts, configured, identities, ARTIFACTS = _M.Parts, _M.configured, _M.identities, _M.ARTIFACTS
ConfigurationError, ConfigurationUnavailable = _M.ConfigurationError, _M.ConfigurationUnavailable
_thermal, _computer = O.thermal_policy, TS.computer


class _Config:
    """A configuration of `pipeline.yaml`, and the rule for traces beside it. Its fingerprint does not depend on that rule."""

    def __init__(self, config, rule):
        self._config, self._rule = config, rule

    def __getattr__(self, name):
        return getattr(self._config, name)

    def to_dict(self):
        return {**self._config.to_dict(), "tracing": self._rule.to_dict()}


class _Scorer:
    """The reranker, asked one text at a time: between two texts it can be stopped."""

    def __init__(self, scorer, guard):
        self._scorer, self._guard = scorer, guard

    def __getattr__(self, name):
        return getattr(self._scorer, name)

    def score(self, question, passage):
        self._guard.check()
        return self._scorer.score(question, passage)


def guarded_rerank(guard, load, config, s5, data):
    """(result, []) of the reranker that `load` gives. Loading counts as part of the stage."""
    from src.retrieve.rerank import Reranker
    guard.before_model("reranker")
    return guard.run("reranker", lambda: Reranker(_Scorer(load(), guard), config).rerank(s5, data).result), []


def guard_encoder(encoder, guard):
    encode = encoder.encode

    def guarded_encode(text):
        if text not in encoder._vectors:
            guard.before_model("encoder")
            return guard.run("encoder", lambda: encode(text))
        return encode(text)
    encoder.encode = guarded_encode


def _marks(bundle, P):
    """{citation id: how its time stands} for the passages that are limited in time without a settled end."""
    layer = SL2.build(bundle, P.known, P.names, lambda u: P.data.units_by_id[u].text, qualified=P.qualified)
    out = {}
    for x in layer["temporary"]:
        if x["state"] in SL2.OPEN_STATES:
            for c in x["citation_ids"]:
                old = out.get(c)
                if old is None or old["applicable_rule_support"] == "partly_established":
                    out[c] = {"row_id": x["row_id"], "state": x["state"], "applicable_rule_support": "partly_established" if x["part_of_the_passage"] else "not_established",
                              "steps": [{"last_day": s["last_day"], "standing": s["standing"], "source_id": s["source_id"], "what": s["what"]} for s in x["steps"]]}
    return out


class Pipeline(_M.Pipeline):
    def __init__(self, config, parts, runtime, rerank=None, rule=None, guard=None, trace_folder=None, free=None, start_cool=False):
        self.rule, self.guard, self.start_cool, self.first_wait = rule or O.trace_rule(), guard, start_cool, None
        super().__init__(_Config(config, self.rule), parts, runtime, rerank, trace_folder or self.rule.folder, free)

    @classmethod
    def load(cls, name, harness=None, purpose="interactive", log_question=False, folder=None):
        """The real parts. No model is loaded here. `harness`: the safety functions for the local language model; without them it stays off."""
        rule, policy = O.trace_rule(purpose, log_question=log_question), _thermal()
        if not policy.active:
            raise ConfigurationUnavailable(f"{policy.policy_id} is proposed and not approved: no real model may run")
        other = TS.differences(O.computer(), _computer())
        if other:
            raise ConfigurationUnavailable(f"the temperature sensor was identified on another state of the computer: {'; '.join(other)}")
        return cls._load(name, harness, rule, H2.Guard(policy, [TS.Zone(), TS.Card()]), folder)

    @classmethod
    def _load(cls, name, harness, rule, guard, folder):
        from src.generate import runtime_guarded as RG
        base = _M.Pipeline.load(name, None, folder)
        guard_encoder(base.parts.retriever.encoder, guard)
        session = base.session

        def rerank(s5):
            n = len(session.events)
            session.release_query_model()                           # one model at a time, whatever the strategy says
            try:
                return guarded_rerank(guard, session.load_reranker, session.rerank_config, s5, base.parts.data)[0], session.events[n:]
            finally:
                session.release_reranker()
        p = cls(base.config, base.parts, RG.GuardedRuntime(H2.card_aware(harness, guard), guard) if harness else RT.OllamaRuntime(), rerank if base.config.reranker else None, rule, guard, folder, session.close)
        p.session = session
        return p

    def ask(self, question, **kw):
        if self.guard is None:
            return super().ask(question, **kw)
        if self.halted or self.guard.stop_file.exists():
            self.halted = self.halted or f"there was a thermal stop, and a person has not cleared it yet ({self.guard.stop_file.name})"
            return super().ask(question, **kw)
        try:
            with self.guard, model_gate.opened(self.guard):
                if self.start_cool:
                    self.guard.before_model("question")
                    self.first_wait = self.guard.waits.pop()
                r = super().ask(question, **kw)
        except (H.ThermalRefused, H.ThermalStop) as e:              # the watch did not begin, or it was not cool: nothing was done with the question
            t = T.Trace(question, self.config.to_dict(), components={"pipeline": PIPELINE3_VERSION})
            t.of("query_understanding").update(status="failed", error=f"{type(e).__name__}: {e}")
            self.halted = self.guard.judge and self.guard.judge.stop and self.guard.judge.stop.text or None
            return self._end(t, _Outcomes().failed("start of the thermal watch", e))
        if self.guard.judge.stop:
            self.halted = self.guard.judge.stop.text
        return r

    def _end(self, t, r, at=None, reason=None):
        if self.guard is not None and self.guard.judge is not None:
            t.data[THERMAL_KEY] = r[THERMAL_KEY] = {**self.guard.record(), "before_the_question": self.first_wait}
        bundle = r.get("evidence_bundle")
        marks = r["evidence_validity"] = _marks(bundle, self.parts) if bundle else {}
        for c in t.of("evidence_preparation").get("cards") or []:
            c["applicable_rule_support"] = "not_established" if c["role"] == E4.UNRESOLVED else "none" if not c["supports_applicable_rule"] else "partly_established" if any(x["citation_id"] in marks for x in c["citations"]) else "established"
        return super()._end(t, r, at, reason)
