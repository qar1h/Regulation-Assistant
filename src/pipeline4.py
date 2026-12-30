"""The one way into the application, for running with real models (`PIPELINE4_VERSION`): `pipeline3`, which now loads its resources only for a question
that needs them.

    p = Pipeline.load("final")                                         # reads two settings files; opens no index, no store, no graph
    r = p.ask(question, reference_date=date(2026, 9, 12))              # arguments and results are those of `pipeline3`

1. The arguments are checked. 2. The settings, and the list of documents that the parser needs. 3. The question is read by the accepted parser.
4. **What the parser itself sends back** (its status is not `ok`: unclear, no date, a range that was not read, an empty question) 5. is answered here, in
the accepted words and with a whole trace. Nothing was loaded for it, so nothing had to be watched, and it is answered while a thermal stop is waiting too.
6. For every other question, before anything is opened: is a thermal stop waiting? Is the thermal policy approved, and is this the computer on which the sensor
was identified? Was it cool for a minute? Then the resources are read **under the guard**, because reading them heats the processor (F69), and `pipeline3` goes on.

**The stop file is read here and never written, moved or removed**, except that a new stop while the resources are read writes one as anywhere else.
Nothing here recognises a question. A question about a time that the texts do not cover, or about the future, has the status `ok`: only the index can say what is
held, so during a stop such a question is blocked and not answered.

`execution` in the trace says which way it was: `parser_only`; `safety_blocked` (a technical outcome, never "no evidence"); `retrieval`; or
`resources_unavailable` (a file is missing or damaged). It names what was loaded and the stop that was waiting.
Search, ranking, evidence, instructions and answers are those of `pipeline3`. New is only the note for the model on dated actions (`component5`).
"""
import hashlib
import json
from types import SimpleNamespace

from src import operations as O
from src import pipeline3 as _P3
from src import thermal as H
from src import thermal2 as H2
from src import thermal_sources as TS
from src import trace2 as _T2
from src.generate import component5 as C5
from src.generate import runtime as RT
from src.pipeline_config import ConfigurationError, ConfigurationUnavailable, resolve  # noqa: F401 (offered here)
from src.retrieve import settings as ST
from src.retrieve import validity as V
from src.retrieve.contracts import ParseStatus

PIPELINE4_VERSION = "s94-pipeline-4"
STOP_FILE = H.STOP_FILE
READING = "reading the index"
T4 = V._second(_T2, TREES=_T2.TREES | {"execution"}, TRACE_VERSION="s94-trace-3")
_S = V._second(_P3, PIPELINE3_VERSION=PIPELINE4_VERSION, T=T4, C2=C5)              # its own instance; `pipeline3` stays as it was accepted
_S._M.T, _S._M.PIPELINE_VERSION = T4, PIPELINE4_VERSION
_sensors = lambda: [TS.Zone(), TS.Card()]


class Blocked(H.ThermalStop):
    """A safety condition does not allow this question to go on. Nothing was loaded."""

    def __init__(self, text):
        super().__init__(SimpleNamespace(text=text))


class ResourcesUnavailable(RuntimeError):
    """They could not be read. Nothing else is used in their place."""


def waiting():
    """The thermal stop that waits for a decision, as the trace names it. It is only read."""
    if not STOP_FILE.exists():
        return {"waiting": False}
    raw = STOP_FILE.read_bytes()
    try:
        at = json.loads(raw).get("written_at")
    except (ValueError, AttributeError):                        # not readable is still a stop
        at = None
    return {"waiting": True, "file": STOP_FILE.name, "written_at": at, "sha256": hashlib.sha256(raw).hexdigest()}


# ------------------------------------------------------------ without resources

class _Closed:
    """In the place of a resource. Every use is an error, with the reason why it is closed."""

    def __init__(self, because):
        self._because = because

    def __getattr__(self, name):
        raise self._because


class _Documents(_Closed):
    def change_dates(self, eligibility):
        """The days of the index only cut a period into pieces. They have no part in whether a question can be read."""
        return None


class _Encoder(_Closed):
    def describe(self):
        return {"state": "not loaded"}


class _Settings:
    """The settings of the search. They are the first thing that a search uses, so a question that may not go on ends here."""

    def __init__(self, config, eligibility, because):
        self._config, self.eligibility, self._because = config, eligibility, because

    def to_dict(self):
        if self._because:
            raise self._because
        return self._config.to_dict()


class _Reading(_S.Pipeline):
    """The first three stages of the accepted pipeline, without any resource. `because`: why the question may not go on after them."""

    def __init__(self, config, rule, folder, route, because=None):
        self.route, self.because = route, because
        closed = because or ResourcesUnavailable("no resource is loaded for a question that is only read")
        retriever = _S._M.S4.Retriever(_Documents(closed), _Closed(closed), _Encoder(closed), _Closed(closed), _Settings(ST.load(), config.eligibility, because))
        parts = _S.Parts(data=retriever.data, retriever=retriever, graph=_Closed(closed), registry=_Closed(closed), annotate_config=SimpleNamespace(registry_enabled=config.registry), evidence_config=_Closed(closed),
                         scope=_Closed(closed), known=(), qualified={}, names={}, artifacts={"state": "not opened"})

        def rerank(s5):
            raise closed
        super().__init__(config, parts, RT.OllamaRuntime(), rerank if config.reranker else None, rule, None, folder)

    def _end(self, t, r, at=None, reason=None):
        t.data["execution"] = r["execution"] = {"route": self.route, "why": str(self.because) if self.because else "the parser sends the question back", "resources": {"index_store_graph_and_registries": False, "models": False}, "thermal_stop": waiting()}
        if isinstance(self.because, Blocked) and t.of("retrieval")["status"] == "failed":          # it did not fail: it was not allowed to begin
            t.of("retrieval").clear()
            next(s for s in t.data["stages"] if not s).update(stage="retrieval", status="not_reached", seconds=None)
            at, reason = "clarification", f"not begun, for safety: {self.because}"
        return super()._end(t, r, at, reason)


# ------------------------------------------------------------ with resources

class _Whole(_S.Pipeline):
    """`pipeline3`, with its resources read under the guard."""

    @classmethod
    def _load(cls, name, harness, rule, guard, folder):
        def read():
            try:
                return super(_Whole, cls)._load(name, harness, rule, guard, folder)
            except Exception as e:
                raise ResourcesUnavailable(f"{type(e).__name__}: {e}") from e
        with H2.Guard(guard.policy, _sensors(), stop_file=STOP_FILE) as g:
            g.before_model(READING)
            return g.run(READING, read)

    def _end(self, t, r, at=None, reason=None):
        ran = t.of("retrieval")["status"] == "ran"
        t.data["execution"] = r["execution"] = {"route": "retrieval" if ran or not self.halted else "safety_blocked", "why": "the question needs the texts", "resources": {"index_store_graph_and_registries": True, "models": "as the stages say"}, "thermal_stop": waiting()}
        return super()._end(t, r, at, reason)


class Pipeline:
    def __init__(self, config, rule, harness=None, purpose="interactive", log_question=False, folder=None):
        self.config, self.rule, self.start_cool, self._whole = config, rule, False, None
        self._harness, self._purpose, self._log_question, self._folder = harness, purpose, log_question, folder

    @classmethod
    def load(cls, name, harness=None, purpose="interactive", log_question=False, folder=None):
        """The configuration and the rule for traces. The resources come with the first question that needs them."""
        return cls(resolve(name), O.trace_rule(purpose, log_question=log_question), harness, purpose, log_question, folder)

    def _reading(self, route, because=None):
        return _Reading(self.config, self.rule, self._folder, route, because)

    def ask(self, question, **kw):
        first = self._reading("parser_only")
        given = first._arguments(kw.get("reference_date"), kw.get("ui_date"), kw.get("given_date"))
        try:
            parsed = first._read(question, kw["reference_date"], kw.get("ui_date"), given)
        except Exception:                                       # the same failure again, told with its stage
            return self._reading("reading_failed").ask(question, **kw)
        if parsed.status is not ParseStatus.OK:
            return first.ask(question, **kw)
        try:
            whole = self._resources()
        except ResourcesUnavailable as e:
            return self._reading("resources_unavailable", e).ask(question, **kw)
        except Blocked as e:
            return self._reading("safety_blocked", e).ask(question, **kw)
        except (H.ThermalStop, H.ThermalRefused, ConfigurationUnavailable) as e:       # heat, too warm to start, no approval, another computer
            return self._reading("safety_blocked", Blocked(str(e))).ask(question, **kw)
        whole.start_cool = self.start_cool
        return whole.ask(question, **kw)

    def _resources(self):
        if waiting()["waiting"]:
            raise Blocked(f"there was a thermal stop, and a person has not cleared it yet ({STOP_FILE.name})")
        if self._whole is not None and self._whole.halted:
            raise Blocked(self._whole.halted)
        if self._whole is None:
            self._whole = _Whole.load(self.config.name, self._harness, self._purpose, self._log_question, self._folder)
        return self._whole
