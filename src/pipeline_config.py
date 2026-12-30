"""The named configurations of the pipeline (S9), from `pipeline.yaml` and nowhere else.

    cfg = resolve("final")          # a frozen `PipelineConfig`
    resolve("finale")               # ConfigurationError: unknown
    resolve("vanilla")              # ConfigurationUnavailable: with the reason

**Nothing is chosen for the caller.** There is no default name. The whole block is checked each time, so a mistake in one configuration
is not passed over because another was asked for; a missing key, an unknown key, a wrong type and an unknown value are refused.

A configuration differs from the final one in what it switches off, and it says what kind of result it gives (`run_kind`, the labels of
`contracts.RunKind`). The rules of `contracts.RunRow` hold here too, so that a run cannot start under a wrong label: an assumed date is
`labelled_assumption`, an unproved closure is `sensitivity`, and a date given by the caller or a registry that is off is never `headline`.
The rows are those of the approved plan (§1 item 11, D1, D2, D10). This module fixes no evaluation protocol.
"""
import hashlib
import json
import pathlib
from dataclasses import asdict, dataclass

import yaml

from src.generate.component import MODEL
from src.index.build_index_v4 import INDEX_VERSION
from src.retrieve.contracts import EligibilityConfig, RunKind

FILE = pathlib.Path(__file__).resolve().parents[1] / "pipeline.yaml"
DATE_READING = ("snapshot", "question", "given")
STOPS = ("evidence", "answer")
_KEYS = {"row": str, "run_kind": str, "eligibility": str, "date_reading": str, "reranker": bool, "registry": bool, "stops_after": str, "available": bool, "what": str}
_ABSENT = {"row": str, "available": bool, "why": str}
_TOP = {"index": str, "rerank_strategy": str, "generation": dict, "configurations": dict}
_GEN = {"model": str, "status": str, "max_requests": int, "thermal_policy": str}


class ConfigurationError(ValueError):
    """The configuration is unknown or wrong. Nothing else is used in its place."""


class ConfigurationUnavailable(ConfigurationError):
    """It is named in the plan and cannot be run here."""


@dataclass(frozen=True)
class PipelineConfig:
    name: str
    row: str
    run_kind: RunKind
    eligibility: EligibilityConfig
    date_reading: str
    reranker: bool
    registry: bool
    stops_after: str
    what: str
    index: str
    rerank_strategy: str
    model: str

    @property
    def headline(self):
        return self.run_kind is RunKind.HEADLINE

    def to_dict(self):
        return {k: getattr(v, "value", v) for k, v in asdict(self).items()} | {"headline": self.headline, "source": "pipeline.yaml", "fingerprint": self.fingerprint}

    @property
    def fingerprint(self):
        return hashlib.sha256(json.dumps({k: getattr(v, "value", v) for k, v in asdict(self).items() if k != "what"}, sort_keys=True).encode("utf-8")).hexdigest()


def _need(ok, message):
    if not ok:
        raise ConfigurationError(message)


def _shape(x, schema, where):
    _need(isinstance(x, dict), f"{where} is not a block")
    _need(set(x) == set(schema), f"{where}: missing {sorted(set(schema) - set(x))}, unknown {sorted(set(x) - set(schema))}")
    for k, t in schema.items():
        _need(type(x[k]) is t, f"{where}.{k} must be {t.__name__}, got {x[k]!r}")


def _enum(kind, value, where):
    _need(value in {x.value for x in kind}, f"{where}: {value!r} is not one of {[x.value for x in kind]}")
    return kind(value)


def _read(name, x, block):
    where = f"pipeline.configurations.{name}"
    if isinstance(x, dict) and x.get("available") is False:
        _shape(x, _ABSENT, where)
        _need(x["why"], f"{where} gives no reason")
        return None
    _shape(x, _KEYS, where)
    e, kind = _enum(EligibilityConfig, x["eligibility"], where), _enum(RunKind, x["run_kind"], where)
    _need(x["date_reading"] in DATE_READING, f"{where}: date_reading {x['date_reading']!r} is not one of {DATE_READING}")
    _need(x["stops_after"] in STOPS, f"{where}: stops_after {x['stops_after']!r} is not one of {STOPS}")
    _need((e is EligibilityConfig.DATES_AND_GRAPH_ASSUMED) == (kind is RunKind.LABELLED_ASSUMPTION), f"{where}: assumed dates and the label labelled_assumption belong together")
    _need((e is EligibilityConfig.SENSITIVITY_UNVERIFIED) == (kind is RunKind.SENSITIVITY), f"{where}: unproved closures and the label sensitivity belong together")
    _need(kind is not RunKind.HEADLINE or (x["date_reading"] != "given" and x["registry"]), f"{where}: a given date or a registry that is off is never a headline")
    return PipelineConfig(name=name, row=x["row"], run_kind=kind, eligibility=e, date_reading=x["date_reading"], reranker=x["reranker"], registry=x["registry"], stops_after=x["stops_after"], what=x["what"],
                          index=block["index"], rerank_strategy=block["rerank_strategy"], model=block["generation"]["model"])


def read_block(path=FILE):
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    _need(isinstance(data, dict), f"{path} is empty or no block")
    return data


def validate(block):
    """{name: PipelineConfig, or None for one that is not available}"""
    _shape(block, _TOP, "pipeline")
    g = block["generation"]
    _shape(g, _GEN, "pipeline.generation")
    _need(block["index"] == INDEX_VERSION, f"pipeline.index is {block['index']!r}; the code reads {INDEX_VERSION!r}")
    _need(block["rerank_strategy"] in ("resident", "sequential"), "pipeline.rerank_strategy must be resident or sequential")
    _need(g["model"] == MODEL, f"pipeline.generation.model is {g['model']!r}; the component was built and tested with {MODEL!r}")
    _need(g["status"] == "development_only", "no language model is approved for production")
    _need(g["thermal_policy"] != "none" or g["max_requests"] == 1, "without a rule for stopping on heat, one request is all that may be sent")
    return {n: _read(n, x, block) for n, x in block["configurations"].items()}


def names(block=None):
    return list(validate(block or read_block()))


def resolve(name, block=None):
    block = block or read_block()
    all_ = validate(block)
    if not isinstance(name, str) or name not in all_:
        raise ConfigurationError(f"no configuration is named {name!r}. There are {sorted(all_)}. None is chosen for you")
    if all_[name] is None:
        raise ConfigurationUnavailable(f"{name!r} cannot be run here: {block['configurations'][name]['why']}")
    return all_[name]
