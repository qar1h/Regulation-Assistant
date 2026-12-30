"""S9: the one way into the application (`PIPELINE_VERSION`): a question in, a checked answer and its trace out.

    p = Pipeline.load("final", runtime)                         # a configuration by name; there is no default
    r = p.ask("What ... on 1 July 2021?", reference_date=date(2026, 9, 12), ui_date=None)
    r["outcome"], r["text"], r["answer"], r["sentences"], r["skipped"], r["trace"]

The order is fixed: understand the question, resolve its dates, stop if they are not certain, **filter by validity, then search**,
rerank, annotate, prepare evidence, decide whether the model can be asked, generate, check the statements, build the answer. Nothing is
retrieved first and filtered afterwards. Each stage belongs to a module that exists already; this one only calls them in order, runs
the checker of each result, and writes down what happened (`src/trace.py`).

- **The question ends as early as it can**, and no later model is loaded: an uncertain date, a time that is not covered, no date, no
  admissible evidence. Such a question is an answer of the system and counts in every denominator.
- **A failure stops the question.** No stage is replaced by a simpler one, no configuration by another, and a technical outcome says
  nothing about the circulars.
- **After a safety event the pipeline stays stopped**, until a person makes a new one.
- **More evidence only on request**: `expansion=[{"segment_id", "text_hashes", "reason"}]`, within the approved limits. The trace lists what
  could be asked for; nothing here asks.
- A configuration that ends at the evidence (`stops_after: evidence`) gives `outcome: None`, `stopped_after` and `evidence_bundle`.

This module replaces `component.Component.ask` (S8-C), which stays as it was and serves index revision 3. The local model is as limited as
before: `runtime.OllamaRuntime` is off by default, takes one request, and there is no rule for stopping on heat.
"""
import copy
import dataclasses
import hashlib
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from src import trace as T
from src.generate import component2 as C2
from src.generate import evidence_v3 as E3
from src.generate.expansion import Broker
from src.pipeline_config import ConfigurationError, ConfigurationUnavailable, resolve
from src.retrieve import annotate as A
from src.retrieve import annotate_check as AC
from src.retrieve import handoff as HO
from src.retrieve import query_dates as qd
from src.retrieve import query_parser as qp
from src.retrieve import range_guard
from src.retrieve import search as S
from src.retrieve import search_v4 as S4
from src.retrieve import validity as V
from src.retrieve.contracts import (SNAPSHOT_DATE, CompareAnchor, Comparison, DateGranularity, DateSource, Intent, Issue, NamedParagraph,
                                    ParsedQuery, ParseStatus, QueryPlan)

PIPELINE_VERSION = "s9-pipeline-1"
PRECEDENCE = ("a date written in the question", "the date of the interface, unless the question asks for the current rule in words", f"the snapshot, {SNAPSHOT_DATE}, for a question in the present tense",
              "none: a question in the past tense without a date is sent back")
_ABOUT_DOCUMENTS = frozenset({Issue.REFERENCE_AMBIGUOUS, Issue.REFERENCE_NOT_IN_CORPUS, Issue.TITLE_AMBIGUOUS, Issue.PROVISION_WITHOUT_DOCUMENT, Issue.PROVISION_DOCUMENT_AMBIGUOUS})
ARTIFACTS = ("config.yaml", "pipeline.yaml", "data/index/v4/search_entries.jsonl", "data/index/v4/units.jsonl", "data/index/v4/transition.json", "data/parsed/temporary_validity_v2.jsonl", "data/parsed/validity_sources.jsonl",
             "data/parsed/scope_notes.jsonl", "data/graph/regulatory_status.jsonl", "data/graph/source_quality.jsonl", "data/graph/relationships.jsonl", "data/graph/supersession.json")


class PipelineCheckError(RuntimeError):
    """The checker of a stage found something. The question is not answered on such a result."""


@dataclass
class Parts:
    """What a pipeline works with. Tests hand in real data and stand-ins for the models."""
    data: object
    retriever: object
    graph: object
    registry: object
    annotate_config: object
    evidence_config: object
    scope: object
    known: tuple
    qualified: dict
    names: object
    artifacts: dict = field(default_factory=dict)
    rerank_config: dict | None = None


def configured(parts, cfg):
    """The parts with the two settings that a configuration changes: eligibility, and the register of defective sources."""
    r = parts.retriever
    acfg = dataclasses.replace(parts.annotate_config, registry_enabled=cfg.registry)
    mine = type(r)(r.data, r.dense, r.encoder, r.excluded, dataclasses.replace(r.config, eligibility=cfg.eligibility))
    return dataclasses.replace(parts, retriever=mine, annotate_config=acfg, registry=parts.registry if acfg == parts.annotate_config else A.Registry.load(acfg))


def identities(root=V.ROOT):
    return {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in ARTIFACTS}


def on_fixed_dates(parsed, days, source):
    """The question read for its documents and groups, and searched on `days` (one, or two to compare). Its own dates and its intent are not used."""
    if parsed.status is ParseStatus.INVALID_INPUT:
        return parsed
    named = tuple(dict.fromkeys(r.document_ids[0] for r in parsed.references if r.resolved))
    issues = tuple(a for a in parsed.ambiguities if a.issue in _ABOUT_DOCUMENTS)
    was, ref = parsed.plan, parsed.reference_date
    limits = qp._current_limits(ref) if source is DateSource.DEFAULT_SNAPSHOT else [x for d in days for x in qd.limits_for(qd.day(d), ref)]
    when = (dict(intent=Intent.WHAT_CHANGED, compare=Comparison(anchor=CompareAnchor.DATES, from_date=days[0], to_date=days[1])) if len(days) == 2 else
            dict(intent=Intent.CURRENT if days[0] == SNAPSHOT_DATE else Intent.POINT_IN_TIME, as_of=days[0], date_granularity=DateGranularity.DAY))
    plan = QueryPlan(date_source=source, named_documents=named, named_paragraphs=tuple(dict.fromkeys(NamedParagraph(p.document_id, p.label) for p in parsed.provisions if p.document_id is not None)),
                     references=was.references if was else (), entity_types=was.entity_types if was else (), wants_official_link=bool(was and was.wants_official_link), wants_source_link=bool(was and was.wants_source_link),
                     plan_issues=tuple(dict.fromkeys(a.issue.value for a in issues)), date_limits=tuple(dict.fromkeys(limits)), **when)
    return ParsedQuery(question=parsed.question, reference_date=ref, status=ParseStatus.OK, intent_candidates=(plan.intent,), plan=plan, ui_date=days[0] if source is DateSource.UI and len(days) == 1 else None,
                       date_basis=("the snapshot, by the configuration" if source is DateSource.DEFAULT_SNAPSHOT else "given by the caller") + ": the dates of the question are not used", date_limits=plan.date_limits,
                       references=parsed.references, provisions=parsed.provisions, institutions=parsed.institutions, ambiguities=issues)


# ---------------------------------------------------------------- what a trace keeps of each result

_sid = lambda role, i: f"{role}[{i}]"
_RANKS = ("origin", "fused_rank", "rrf_score", "dense_rank", "dense_score", "bm25_rank", "bm25_score", "forced_reasons")


def _endpoints(plan):
    if plan is None:
        return []
    if plan.as_of or plan.as_of_window:
        a, b = plan.as_of_window or (plan.as_of, plan.as_of)
        return [["as_of", str(a), str(b)]]
    return [[f"compare_{s}", *map(str, plan.compare.span(s))] for s in ("from", "to") if plan.compare and plan.compare.span(s)]


def _searches(s5):
    return {k: {"search_date": x["search_date"], "eligible_entries": x["eligible_entries"], "dense": {"candidates": x["dense"]["candidates"], "selected": len(x["dense"]["selected"])},
                "bm25": {"candidates": x["bm25"]["candidates"], "selected": len(x["bm25"]["selected"])}, "named": x["named"],
                "pool": [{"text_hash": g["text_hash"], "entry_ids": [m["entry_id"] for m in g["members"]], "document_ids": sorted({m["document_id"] for m in g["members"]}), **{r: g[r] for r in _RANKS}} for g in x["pool"]]}
            for k, x in s5["searches"].items()}


def _card(c):
    return {**{k: c[k] for k in ("card_id", "segment_id", "text_hash", "band", "budget_position", "counts_against_budget", "role", "supports_applicable_rule", "mandatory", "mandatory_reasons")},
            "citations": [{k: ci[k] for k in ("citation_id", "document_id", "entry_id", "clause_ref")} for ci in c["citations"]]}


class Pipeline:
    def __init__(self, config, parts, runtime, rerank=None, trace_folder=T.FOLDER, free=None):
        """`rerank(s5) -> (result, events)`; `free()`: gives back the memory of the retrieval models before a language model is loaded."""
        if parts.retriever.config.eligibility is not config.eligibility or parts.annotate_config.registry_enabled is not config.registry:
            raise ConfigurationError(f"the parts were not made for {config.name!r}: use `configured`")
        if config.reranker and rerank is None:
            raise ConfigurationError(f"{config.name!r} needs a reranker, and none was handed over")
        self.config, self.parts, self.runtime, self.rerank, self.trace_folder, self.free = config, parts, runtime, rerank, trace_folder, free
        self.halted, self._reasons = None, None

    @classmethod
    def load(cls, name, runtime, trace_folder=T.FOLDER):
        """The real parts of index revision 4. No model is loaded here: bge-m3 comes with the first search, the reranker after it."""
        from src.generate import record_names as RN
        from src.retrieve import settings as ST
        from src.retrieve.rerank import Reranker
        from src.retrieve.session import PipelineSession
        cfg = resolve(name)
        try:
            r, acfg = S4.load_retriever(), ST.load_annotate()
            parts = configured(Parts(r.data, r, A.GraphIndex.load(), A.Registry.load(acfg), acfg, ST.load_evidence(), E3.scope_index(r.data.entries), E3.registries(), E3.qualified(), RN.catalogue(),
                                     {**identities(), "store_points": r.dense.count()}, ST.load_rerank().to_dict() if cfg.reranker else None), cfg)
        except Exception as e:
            raise ConfigurationUnavailable(f"{name!r} cannot be loaded ({type(e).__name__}: {e}). Nothing else is used in its place") from e
        session = PipelineSession(cfg.rerank_strategy, retriever=parts.retriever)
        one_at_a_time = cfg.rerank_strategy == "sequential"

        def rerank(s5):
            n = len(session.events)
            if one_at_a_time:
                session.release_query_model()
            try:
                return Reranker(session.load_reranker(), session.rerank_config).rerank(s5, r.data).result, session.events[n:]
            finally:
                if one_at_a_time:
                    session.release_reranker()
        p = cls(cfg, parts, runtime, rerank if cfg.reranker else None, trace_folder, session.close)
        p.session = session
        return p

    # ------------------------------------------------------------ helpers

    def _arguments(self, reference_date, ui_date, given_date):
        need = lambda ok, why: None if ok else (_ for _ in ()).throw(ConfigurationError(f"{self.config.name!r}: {why}"))
        need(type(reference_date) is date, "reference_date must be a date: the pipeline has no clock of its own")
        need(ui_date is None or (type(ui_date) is date and self.config.date_reading == "question"), "a date of the interface is used only where the question's dates are read")
        given = given_date if isinstance(given_date, (tuple, list)) else () if given_date is None else (given_date,)
        need((self.config.date_reading == "given") == bool(given), "given_date belongs to the configuration that takes the date from the caller, and to no other")
        need(len(given) <= 2 and all(type(d) is date for d in given), "given_date is one date, or two to compare")
        return tuple(given)

    def _read(self, question, reference_date, ui_date, given):
        kw = {"change_dates": self.parts.data.change_dates(self.config.eligibility)}
        parsed = range_guard.parse(question, reference_date=reference_date, ui_date=ui_date, **kw)
        if self.config.date_reading == "question":
            return parsed
        return on_fixed_dates(parsed, given or (SNAPSHOT_DATE,), DateSource.UI if given else DateSource.DEFAULT_SNAPSHOT)

    def _excluded(self, day):
        """How many units are not shown on a day, by reason. The engine is asked once for each unit on each day on which its reason can change."""
        if self._reasons is None:
            facts, cfg = self.parts.retriever.excluded.facts, self.config.eligibility
            self._reasons = []
            for u in self.parts.data.units:
                days = [date.min, *sorted(V.change_dates(facts[u.unit_id]))]
                found = [V.ENGINE.decide(facts[u.unit_id], d, cfg) for d in days]
                self._reasons.append((days, [None if x.eligible else x.reason.value for x in found]))
        d = date.fromisoformat(day)
        n = Counter(why[bisect_right(days, d) - 1] for days, why in self._reasons)
        n.pop(None, None)
        return dict(sorted(n.items()))

    def _end(self, t, r, at=None, reason=None):
        """Finish the trace of `r`. The stages after `at` were not needed; after a failure they stay `not_reached`."""
        if reason:
            for s in T.STAGES[T.STAGES.index(at) + 1 if at else 0:]:
                if t.of(s)["status"] == "not_reached":
                    t.skip(s, reason)
            if r["outcome"]:
                t.note("final_answer", within=at or "query_understanding", outcome=r["outcome"], code=r["code"], written=self._written(r))
                t.of("final_answer").pop("reason", None)
        r.update(configuration=self.config.name, run_kind=self.config.run_kind.value, headline=self.config.headline, stopped_after=r.get("stopped_after"))
        t.finish({k: r.get(k) for k in ("outcome", "kind", "code", "says_something_about_the_circulars", "text", "stopped_after", "skipped", "run_kind", "headline")})
        r["trace_id"], r["trace_saved"] = t.data["trace_id"], self._save(t)
        r["model_trace"], r["trace"] = r.get("trace") or {}, t.record()
        r["trace_problems"] = T.check(r["trace"])               # told to the caller: a record that contradicts itself is a fault of the program
        return r

    def _save(self, t):
        if self.trace_folder is None:
            return {"saved": False, "why": "no folder was given"}
        try:
            return {"saved": True, "file": t.save(self.trace_folder).name}
        except OSError as e:                                    # told, and no reason to lose the answer
            return {"saved": False, "why": f"{type(e).__name__}"}

    @staticmethod
    def _written(r):
        out = {"model": [], "program": [], "source": []}
        for x in r.get("sentences") or []:
            out[x["written_by"]].append({"part": x["part"], "text": x["text"], "sources": [s["id"] for s in x["sources"]], "support": x["support"]})
        return out

    # ------------------------------------------------------------ the one entry

    def ask(self, question, *, reference_date, ui_date=None, given_date=None, expansion=()):
        given, cfg, P = self._arguments(reference_date, ui_date, given_date), self.config, self.parts
        t = T.Trace(question, cfg.to_dict(), reference_date=str(reference_date), ui_date=ui_date and str(ui_date), components={"pipeline": PIPELINE_VERSION, "retrieval": S4.RETRIEVAL_VERSION, **C2.VERSIONS}, artifacts=P.artifacts,
                    models={"embedding": P.retriever.encoder.describe(), "reranker": P.rerank_config if cfg.reranker else None, "generator": {"model": C2.MODEL, "options": C2.OPTIONS, "runtime": self.runtime.describe()} if cfg.stops_after == "answer" else None})
        if self.halted:
            return self._end(t, C2.interrupted(self.halted), reason=f"stopped after a safety event: {self.halted}")
        try:
            return self._run(t, question, reference_date, ui_date, given, expansion)
        except Exception as e:                                  # told as a failure with its stage, never as missing evidence
            failed = next((s["stage"] for s in t.data["stages"] if s["status"] == "failed"), None)
            if failed is None:                                  # between two stages: the first that did not run
                failed = next(s["stage"] for s in t.data["stages"] if s["status"] == "not_reached")
                t.of(failed).update(status="failed", error=f"{type(e).__name__}: {e}")
            return self._end(t, C2.failed(failed, e))

    def _run(self, t, question, reference_date, ui_date, given, expansion):
        cfg, P = self.config, self.parts
        with t.stage("query_understanding") as s:
            parsed = self._read(question, reference_date, ui_date, given)
            s.update(status_of_the_question=parsed.status.value, intent=parsed.plan.intent.value if parsed.plan else None, intent_candidates=[i.value for i in parsed.intent_candidates], references=[r.to_dict() for r in parsed.references],
                     provisions=[p.to_dict() for p in parsed.provisions], institutions=[i.to_dict() for i in parsed.institutions])
        plan = parsed.plan
        t.note("period_resolution", within="query_understanding", read_by=cfg.date_reading, precedence=PRECEDENCE, date_source=plan.date_source.value if plan else None, date_basis=parsed.date_basis, endpoints=_endpoints(plan),
               date_limits=[x.value for x in parsed.date_limits], ui_conflict=parsed.ui_conflict, given_by_the_caller=[str(d) for d in given], mentions=[m.to_dict() for m in parsed.temporal])
        search = P.retriever.retrieve if cfg.date_reading == "question" else lambda p: S.Retriever.retrieve(P.retriever, p)     # no guard for dates that are not taken from the question
        with t.stage("clarification") as s:
            s.update(needed=parsed.status is not ParseStatus.OK, issues=[a.to_dict() for a in parsed.ambiguities])
            r = C2.unsupported(search(parsed)) if s["needed"] else None                 # refused at its entry: nothing is searched
        if r:
            return self._end(t, r, "clarification", "the question needs clarification")

        with t.stage("retrieval") as s:
            s5 = search(parsed)
            bad = HO.check(s5, P.data)
            s.update(state=s5["state"], settings=s5["config"], searches=_searches(s5), search_seconds=s5["timings"], limitations=s5["limitations"], checked=not bad)
            if bad:
                raise PipelineCheckError("; ".join(bad[:5]))
        segs = [(_sid(e["role"], i), x) for e in s5["endpoints"] for i, x in enumerate(e.get("segments") or [])]
        t.note("eligibility", within="retrieval", rule="applied to the texts before any ranking", setting=cfg.eligibility.value, segments=[
            {"segment_id": i, **{k: x.get(k) for k in ("first", "last", "status", "searched", "search_key", "eligible_entries", "applicable_rule_support")}, "excluded_units": self._excluded(x["first"]) if x.get("searched") else {},
             "looked_up": [{**{k: u[k] for k in ("unit_id", "document_id", "kind")}, "reason": u["decision"]["reason"], "exclusion": u["decision"]["exclusion"]} for u in (x.get("excluded_evidence") or {}).get("keyword_matches", [])],
             "named_documents": (x.get("excluded_evidence") or {}).get("named_documents", [])} for i, x in segs])
        r = C2.unsupported(s5)
        if r:
            return self._end(t, r, "retrieval", "the question names no time that the texts cover")

        result = s5
        if not cfg.reranker:
            t.skip("reranking", "the configuration has no reranker")
        elif not any(x["pool"] for x in s5["searches"].values()):
            t.skip("reranking", "the search has no candidate")
        else:
            with t.stage("reranking") as s:
                result, events = self.rerank(s5)
                s.update(settings=result["rerank_config"], scorer=result["scorer"], model_events=events, ranking={k: [{k2: g.get(k2) for k2 in ("text_hash", "rerank_position", "score", "mandatory", "retention")} for g in x["ranking"]] for k, x in result["searches"].items()},
                         segments=[{"segment_id": _sid(x["endpoint_role"], x["segment_index"]), "search_key": x["search_key"], "lists": {
                             n: [{k: i.get(k) for k in ("text_hash", "rerank_position", "band", "budget_position", "mandatory_reasons")} for i in x[n]] for n in ("ordinary_evidence", "extended_evidence", "mandatory_evidence", "document_text_evidence", "context_evidence")}}
                             for x in result["segments"] if x.get("search_key")])

        with t.stage("annotation") as s:
            ann = A.annotate(result, P.graph, P.registry, P.annotate_config)
            bad = AC.check(ann, result, P.graph, P.registry, P.annotate_config)
            s.update(settings=ann["config"], registry=ann["registry"], relationships=[{"relationship_id": k, "relation_type": x["relation_type"], "superseding": x["superseding"]["document_id"], "superseded": x["superseded"]["document_id"],
                                                                                       "closure_capable": x["closure"]["closure_capable"]} for k, x in ann["relationships"].items()], checked=not bad)
            if bad:
                raise PipelineCheckError("; ".join(bad[:5]))

        with t.stage("evidence_preparation") as s:
            broker, layer = Broker(P.evidence_config, P.data, P.graph, P.registry, P.annotate_config), None
            for x in expansion:
                layer = broker.request_pool(result, x["segment_id"], x["text_hashes"], x["reason"], layer=layer, target=x.get("target"))
            bundle = E3.prepare(result, ann, P.scope, P.evidence_config, expansion=layer, known=P.known)
            bad = E3.check(bundle, result, ann, P.scope, P.evidence_config, expansion=layer, known=P.known)
            s.update(settings=bundle["config"], fingerprints=bundle["inputs"]["fingerprints"], cards=[_card(c) for c in bundle["cards"]], expansion_requests=[dict(x) for x in expansion],
                     expansion_opportunities=broker.opportunities(bundle, result), sufficiency=bundle.get("sufficiency"), checked=not bad)
            t.of("annotation")["source_quality_warnings"] = bundle.get("source_quality_warnings") or [w for c in bundle["cards"] for w in c["members_with_source_quality_warnings"]]
            if bad:
                raise PipelineCheckError("; ".join(bad[:5]))
            if cfg.stops_after == "answer":
                p = C2.prepare(bundle, P.registry, P.known, P.names, lambda u: P.data.units_by_id[u].text)
                s.update(can_cite=list(p["can_cite"]), time_limits=[{k: x.get(k) for k in ("row_id", "state", "segment_ids", "citation_ids")} for x in p["layer"]["temporary"]], drafts=[x["registry_id"] for x in p["layer"]["drafts"]],
                         status_layer_sha256=p["layer"]["sha256"])
        if cfg.stops_after == "evidence":
            return self._end(t, {"outcome": None, "kind": None, "code": None, "text": None, "answer": None, "sentences": [], "skipped": None, "says_something_about_the_circulars": None, "stopped_after": "evidence_preparation", "evidence_bundle": bundle},
                             "evidence_preparation", "this configuration ends at the evidence")

        with t.stage("sufficiency_and_skipping") as s:
            s.update(skipped=p["skip"], texts=len(bundle["cards"]), semantic_sufficiency="not_assessed", never_a_reason=C2.NOT_A_REASON)
        if p["skip"]:
            t.skip("generation", p["skip"]["code"], model_called=False)
            g = C2.not_asked(p)
        else:
            with t.stage("generation") as s:
                s.update(model=p["request"]["model"], options=p["request"]["options"], request=p["request"], request_sha256=C2.sha(p["request"]))
                self._save(t)                                   # a computer that stops here leaves the request behind
                try:
                    if self.free:
                        self.free()
                    g = self.runtime.generate(copy.deepcopy(p["request"]))
                except Exception as e:
                    g = C2.Generation("failed", code="runtime_failure", detail=f"{type(e).__name__}: {e}")
                s.update(state=g.state, code=g.code, detail=g.detail, halt=g.halt, done_reason=g.done_reason, raw_output=g.text, record=g.record, runtime=self.runtime.describe())
            self.halted = g.halt or ((g.detail or "a safety limit") if g.state == "safety_stop" else None)
        with t.stage("claim_checking") as s:
            r = C2.conclude(p, g, {"retrieval_state": s5["state"], "bundle_inputs": bundle["inputs"]["digest"], "runtime": self.runtime.describe()})
            s.update(decisions=r["trace"]["claim_decisions"], output_failure=r["trace"]["output_failure"], facts_not_shown=r["trace"]["facts_not_shown"], meaning=r["claims_checked"], material_omission=r["material_omission"])
        t.of("generation").setdefault("model_called", r["trace"]["model_called"])
        t.note("final_answer", within="claim_checking", outcome=r["outcome"], code=r["code"], written=self._written(r), passages_left_out=r["trace"]["passages_left_out"])
        r["evidence_bundle"] = bundle
        return self._end(t, r)
