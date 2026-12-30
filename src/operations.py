"""The operating settings of the application, from `operations.yaml` and nowhere else: heat, and what a trace may keep.

    thermal_policy()                                   # src/thermal.Policy; `active` only with an approval of exactly these numbers
    trace_rule("development")                          # what a trace of this purpose keeps, and where it is saved
    trace_rule("debugging", log_question=True)         # needs the switch
    trace_rule()                                       # interactive: the hash of the question, never its words

**The rules for questions are held here and not only in the file:** a file in which users' questions are kept in words, in which another
purpose is the default, or in which debugging needs no switch, is refused as a whole.
"""
import pathlib
from dataclasses import dataclass

import yaml

from src.thermal import Limits, Policy

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILE = ROOT / "operations.yaml"
NUM = (int, float)
_THERMAL = {"policy_id": str, "status": str, "approval": (dict, type(None)), "computer": dict, "sensors": dict, "release_s": NUM, "start_watch_s": NUM, "start_wait_s": NUM, "first_reading_s": NUM, "cancel_s": dict}
_COMPUTER = {"model": str, "bios": str, "dsdt_sha256": str, "zones": list, "card": str}
_SENSOR = {"stop_at": NUM, "sustained": list, "start_at_most": NUM, "valid": list, "placeholder": (*NUM, type(None)), "silence_s": NUM, "frozen_s": NUM}
_CANCEL = {"generator": NUM, "in_process": NUM}
_TRACING = {"default_purpose": str, "purposes": dict}
_PURPOSE = {"question": str, "folder": str, "needs_switch": bool}
PURPOSES = {"development": ("text_and_hash", False), "evaluation": ("text_and_hash", False), "interactive": ("hash_only", False), "debugging": ("text_and_hash", True)}


class OperationsError(ValueError):
    """The settings are wrong, or something was asked that they do not allow. Nothing else is used in their place."""


@dataclass(frozen=True)
class TraceRule:
    purpose: str
    keeps_text: bool
    folder: pathlib.Path

    def to_dict(self):
        return {"purpose": self.purpose, "question": "text_and_hash" if self.keeps_text else "hash_only", "source": "operations.yaml"}


def _need(ok, why):
    if not ok:
        raise OperationsError(why)


def _shape(x, schema, where):
    _need(isinstance(x, dict), f"{where} is not a block")
    _need(set(x) == set(schema), f"{where}: missing {sorted(set(schema) - set(x))}, unknown {sorted(set(x) - set(schema))}")
    for k, t in schema.items():
        _need(isinstance(x[k], t) and (t is bool or not isinstance(x[k], bool)), f"{where}.{k}: {x[k]!r}")


def read(path=FILE):
    with open(path, encoding="utf-8") as f:
        b = yaml.safe_load(f)
    _shape(b, {"thermal": dict, "tracing": dict}, "operations.yaml")
    return b


def thermal_policy(block=None):
    b = (block or read())["thermal"]
    _shape(b, _THERMAL, "thermal")
    _shape(b["computer"], _COMPUTER, "thermal.computer")
    _shape(b["cancel_s"], _CANCEL, "thermal.cancel_s")
    _shape(b["sensors"], {"zone": dict, "card": dict}, "thermal.sensors")
    for n, s in b["sensors"].items():
        _shape(s, _SENSOR, f"thermal.sensors.{n}")
        _need(len(s["valid"]) == 2 and all(isinstance(p, list) and len(p) == 2 for p in s["sustained"]) and all(type(v) in NUM for v in (*s["valid"], *(v for p in s["sustained"] for v in p))), f"thermal.sensors.{n}: pairs of numbers")
    try:
        return Policy(b["policy_id"], {n: Limits(**{**s, "sustained": tuple(map(tuple, s["sustained"])), "valid": tuple(s["valid"])}) for n, s in b["sensors"].items()},
                      *(b[k] for k in ("release_s", "start_watch_s", "start_wait_s", "first_reading_s", "cancel_s", "status", "approval")))
    except ValueError as e:
        raise OperationsError(f"thermal: {e}") from e


def computer(block=None):
    return dict((block or read())["thermal"]["computer"])


def tracing(block=None):
    b = (block or read())["tracing"]
    _shape(b, _TRACING, "tracing")
    _shape(b["purposes"], dict.fromkeys(PURPOSES, dict), "tracing.purposes")
    _need(b["default_purpose"] == "interactive", "the default purpose must be interactive, which keeps no words")
    for n, (question, switch) in PURPOSES.items():
        p = b["purposes"][n]
        _shape(p, _PURPOSE, f"tracing.purposes.{n}")
        _need((p["question"], p["needs_switch"]) == (question, switch), f"tracing.purposes.{n}: the approved policy is {question}, needs_switch {switch}")
        _need((ROOT / p["folder"]).resolve().parent == ROOT / "data" / "traces", f"tracing.purposes.{n}: traces belong into a folder of data/traces")
    return b


def trace_rule(purpose="interactive", log_question=False, block=None):
    b = tracing(block)["purposes"]
    _need(purpose in b, f"no purpose is named {purpose!r}; there are {sorted(b)}")
    _need(log_question == b[purpose]["needs_switch"], f"{purpose}: " + ("the words of a question are kept only with log_question=True" if b[purpose]["needs_switch"] else "log_question belongs to debugging only"))
    return TraceRule(purpose, b[purpose]["question"] == "text_and_hash", ROOT / b[purpose]["folder"])
