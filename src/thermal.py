"""Stopping on heat (`THERMAL_VERSION`): what is judged, and what happens then. No sensor is named here and no number stands here.

    policy = operations.thermal_policy()                       # the numbers, from operations.yaml; "proposed" until the review approves them
    with Guard(policy, [zone, card]) as g:                     # sensors: src/thermal_sources.py, or invented ones in tests
        g.before_model("reranker")                             # waits until it is cool; ThermalRefused if it does not get cool
        scores = g.run("reranker", work)                       # `work` calls g.check() between two steps; ThermalStop ends it
        with g.stage("generator", cancel=unload): ...          # a model in another program: `cancel` is called once
        g.trouble()                                            # why everything must stop now, or None

**Six reasons to stop** (`Stop.kind`): `emergency` (one reading at the stop limit), `sustained` (a level held for its time; cooler readings
shorter than `release_s` do not start the time again), `throttling` (the hardware itself says that it slows down for heat), `missing`,
`stale` (one unchanged value for too long) and `invalid` (no number, outside the possible range, or the value that the firmware gives in
place of a sensor that does not answer). A required sensor without a valid reading is a stop, never a reason to go on.

**After a stop**
1. The work in this process ends at its next step; a model in another program is cancelled from the watching thread.
2. If that does not finish in its time, this process ends itself. That cuts the connection, which cancels the request.
3. The stop stands in a file. **While the file is there no guard starts, and no code removes it.** A person looks, and the review decides.

Being too warm *before* a model is loaded is a refusal (`ThermalRefused`): nothing ran, so nothing was stopped, and no file is written.

**A policy that is not approved works with invented sensors only.** With a real one the guard refuses to start.
"""
import hashlib
import json
import math
import os
import pathlib
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime

THERMAL_VERSION = "s9-thermal-1"
STOP_FILE = pathlib.Path(__file__).resolve().parents[1] / "data" / "runtime" / "THERMAL_STOP.json"
KINDS = ("emergency", "sustained", "throttling", "missing", "stale", "invalid")
_LOOK = ("A person must look at the computer: is it in a cool place, are the vents free, does the fan turn? Then the review decides whether to go on. "
         "Only a person removes this file, after that decision.")
_LOADED = "The model may still be loaded and working: end the model by closing Ollama, and check the processes named llama. "


class ThermalRefused(RuntimeError):
    """Nothing was started."""


class ThermalStop(RuntimeError):
    def __init__(self, stop):
        super().__init__(stop.text)
        self.stop = stop


@dataclass(frozen=True)
class Limits:
    """One sensor. `sustained`: ((degrees, seconds), ...)."""
    stop_at: float
    sustained: tuple
    start_at_most: float
    valid: tuple
    placeholder: float | None
    silence_s: float
    frozen_s: float

    def __post_init__(self):
        levels = [x for x, _ in self.sustained]
        if not levels or not self.valid[0] < self.start_at_most < min(levels) <= max(levels) < self.stop_at < self.valid[1]:
            raise ValueError(f"the limits are not in order: start {self.start_at_most}, sustained {levels}, stop {self.stop_at}, possible {self.valid}")
        if min(self.silence_s, self.frozen_s, *(s for _, s in self.sustained)) <= 0:
            raise ValueError("every time must be above zero")


@dataclass(frozen=True)
class Policy:
    policy_id: str
    sensors: dict
    release_s: float
    start_watch_s: float
    start_wait_s: float
    first_reading_s: float
    cancel_s: dict
    status: str
    approval: dict | None

    def __post_init__(self):
        if self.status not in ("proposed", "approved") or not self.sensors:
            raise ValueError(f"status {self.status!r} with {len(self.sensors)} sensors")
        a = self.approval or {}
        if self.status == "approved" and not (a.get("by") and a.get("date") and a.get("policy_sha256") == self.sha256):
            raise ValueError("an approval names who, when, and the hash of exactly these numbers")

    @property
    def sha256(self):
        d = {k: v for k, v in asdict(self).items() if k not in ("status", "approval")}
        return hashlib.sha256(json.dumps(d, sort_keys=True).encode("utf-8")).hexdigest()

    @property
    def active(self):
        return self.status == "approved"


NEXT_TO = 3                                     # degrees between two readings that follow each other in an ordinary way


@dataclass(frozen=True)
class Reading:
    sensor: str
    t: float                                    # when it arrived, by the guard's clock
    celsius: object
    throttled: tuple = ()
    asleep: bool = False                        # the computer has switched the part off: no temperature, and no heat either


@dataclass(frozen=True)
class Stop:
    kind: str
    sensor: str
    text: str
    t: float
    celsius: float | None = None
    limit: float | None = None


class Judge:
    """Readings in, the first reason to stop out. It has no clock and no thread of its own."""

    def __init__(self, policy, now):
        self.policy, self.start, self.stop = policy, now, None
        self.of = {s: {"t": None, "valid": None, "invalid": None, "value": None, "same": None, "cool": None, "over": {}, "under": {}, "n": 0, "bad": 0, "asleep": 0, "low": None, "high": None} for s in policy.sensors}

    def _stop(self, kind, sensor, text, t, celsius=None, limit=None):
        self.stop = self.stop or Stop(kind, sensor, f"thermal stop ({kind}) at {sensor}: {text}", t, celsius, limit)
        return self.stop

    @staticmethod
    def _near(v, before):
        """The value that the firmware gives for a dead sensor is a real temperature if the last one was next to it (measured: 49, then 48 for ten seconds)."""
        return before is not None and abs(v - before) <= NEXT_TO

    def see(self, r):
        x, lim = self.of[r.sensor], self.policy.sensors[r.sensor]
        if self.stop:
            return self.stop
        if x["t"] is not None and r.t <= x["t"]:
            return None                         # the old reading once more
        x["t"], v = r.t, r.celsius
        if r.throttled:
            return self._stop("throttling", r.sensor, f"the hardware reports {', '.join(r.throttled)}", r.t, v if isinstance(v, (int, float)) else None)
        if r.asleep:                            # a valid answer. What was measured before the sleep says nothing about after it
            x.update(valid=r.t, value=None, same=None, cool=r.t if x["cool"] is None else x["cool"], over={}, under={}, asleep=x["asleep"] + 1)
            return None
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lim.valid[0] <= v <= lim.valid[1] or (v == lim.placeholder and not self._near(v, x["value"])):
            x["invalid"], x["bad"] = r.t, x["bad"] + 1
            return None
        x["n"] += 1
        x["low"], x["high"] = min(v, v if x["low"] is None else x["low"]), max(v, v if x["high"] is None else x["high"])
        if v != x["value"]:
            x["value"], x["same"] = v, r.t
        x["valid"] = r.t
        x["cool"] = (r.t if x["cool"] is None else x["cool"]) if v <= lim.start_at_most else None
        if v >= lim.stop_at:
            return self._stop("emergency", r.sensor, f"{v:g} degrees; the limit is {lim.stop_at:g}", r.t, v, lim.stop_at)
        for level, seconds in lim.sustained:
            if v >= level:
                since = x["over"].setdefault(level, r.t)
                x["under"].pop(level, None)
                if r.t - since >= seconds:
                    return self._stop("sustained", r.sensor, f"{level:g} degrees or more for {seconds:g} seconds, now {v:g}", r.t, v, level)
            elif level in x["over"] and r.t - x["under"].setdefault(level, r.t) >= self.policy.release_s:
                x["over"].pop(level), x["under"].pop(level)
        if r.t - x["same"] >= lim.frozen_s:
            return self._stop("stale", r.sensor, f"{v:g} degrees without any change for {lim.frozen_s:g} seconds", r.t, v)
        return None

    def tick(self, now):
        for s, x in self.of.items():
            if self.stop:
                break
            seconds = self.policy.first_reading_s if x["valid"] is None else self.policy.sensors[s].silence_s
            since = self.start if x["valid"] is None else x["valid"]
            if now - since > seconds:
                wrong = x["invalid"] is not None and x["invalid"] >= since
                self._stop("invalid" if wrong else "missing", s, f"no usable reading for {seconds:g} seconds" + (", only impossible ones" if wrong else ""), now, x["value"])
        return self.stop

    def cool_for(self, now):
        """Seconds for which every sensor has been at or below its start limit."""
        return min((0.0 if x["cool"] is None else now - x["cool"]) for x in self.of.values())

    def told(self):
        return {s: {"readings": x["n"], "asleep": x["asleep"], "unusable": x["bad"], "lowest": x["low"], "highest": x["high"], "last": x["value"]} for s, x in self.of.items()}


class Guard:
    """Reads the sensors in a thread of its own while the block runs."""

    def __init__(self, policy, sources, stop_file=STOP_FILE, period=0.25, clock=time.monotonic, on_hang=None):
        if {s.name for s in sources} != set(policy.sensors):
            raise ValueError(f"the policy needs exactly the sensors {sorted(policy.sensors)}, got {sorted(s.name for s in sources)}")
        self.policy, self.sources, self.stop_file, self.period, self.clock = policy, list(sources), pathlib.Path(stop_file), period, clock
        self.on_hang = on_hang or (lambda: os._exit(75))
        self.judge, self._stop_loop, self._running, self._beat, self._lock = None, False, False, None, threading.RLock()
        self._stage, self._cancel, self._done, self._told, self._stage_at_stop = None, None, None, False, None
        self.cancellation, self.cancel_errors, self.waits, self.read_errors = None, [], [], {}

    # ------------------------------------------------------------ start and end

    def __enter__(self):
        if self.stop_file.exists():
            raise ThermalRefused(f"there was a thermal stop, and a person has not cleared it yet: {self.stop_file.name}")
        if not self.policy.active and not all(getattr(s, "simulated", False) for s in self.sources):
            raise ThermalRefused("the thermal policy is not approved, so nothing may run under it")
        opened = []
        try:
            for s in self.sources:
                s.open()
                opened.append(s)
        except Exception as e:
            for s in opened:
                s.close()
            raise ThermalRefused(f"a sensor could not be opened: {type(e).__name__}: {e}") from e
        self.judge, self._stop_loop = Judge(self.policy, self.clock()), False
        self._beat, self._running = self.clock(), True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *a):
        self._stop_loop, self._running = True, False
        self._thread.join(2)
        for s in self.sources:
            s.close()

    def _loop(self):
        while not self._stop_loop:
            for s in self.sources:
                try:
                    v = s.read()
                except Exception as e:
                    v = None
                    self.read_errors[s.name] = f"{type(e).__name__}: {e}"
                with self._lock:
                    self.judge.see(v if isinstance(v, Reading) else Reading(s.name, self.clock(), v))
            with self._lock:
                self.judge.tick(self.clock())
                self._beat = self.clock()
                if self.judge.stop:
                    self._stopped()
            time.sleep(self.period)

    # ------------------------------------------------------------ the stop

    def _stopped(self):
        if self._told:
            return
        self._told, self._stage_at_stop = True, self._stage
        self._write()
        if self._stage:
            threading.Thread(target=self._cancel_now, args=(self._cancel, self._done, self._stage), daemon=True).start()

    def _cancel_now(self, cancel, done, stage):
        end = time.monotonic() + self.policy.cancel_s["generator" if cancel else "in_process"]
        if cancel:
            def call():
                try:
                    cancel()
                except Exception as e:
                    self.cancel_errors.append(f"{type(e).__name__}: {e}")
            threading.Thread(target=call, daemon=True).start()
        if not done.wait(max(0.0, end - time.monotonic())):
            self.cancel_errors.append(f"{stage} did not end in its time")
            self.cancelled(False)
            self.on_hang()

    def cancelled(self, ok):
        """Told by the stage, or by the runtime that looked whether the model is gone. "failed" is not taken back."""
        with self._lock:
            if self.cancellation != "failed":
                self.cancellation = "confirmed" if ok else "failed"
            if self._told:
                self._write()

    def _write(self):
        s = self.judge.stop
        if self.stop_file.exists() and not getattr(self, "_mine", False):
            return
        self.stop_file.parent.mkdir(parents=True, exist_ok=True)
        state = self.cancellation or ("nothing_was_running" if self._stage_at_stop is None else "not_confirmed")
        d = {"thermal_version": THERMAL_VERSION, "written_at": datetime.now().astimezone().isoformat(timespec="seconds"), "policy_id": self.policy.policy_id, "policy_sha256": self.policy.sha256,
             "kind": s.kind, "sensor": s.sensor, "celsius": s.celsius, "limit": s.limit, "why": s.text, "stage": self._stage_at_stop, "sensors": self.judge.told(), "cancellation": state,
             "what_now": (_LOADED if state in ("failed", "not_confirmed") else "") + _LOOK}
        tmp = self.stop_file.with_suffix(".part")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        tmp.replace(self.stop_file)
        self._mine = True

    def trouble(self):
        """Why everything must stop now, or None. Asked by the work itself, so a dead watching thread is noticed too."""
        if self.judge is None or not (self._running or self.judge.stop):
            return "nothing is watching the temperature"
        with self._lock:
            quiet = min(x.silence_s for x in self.policy.sensors.values())
            if not self.judge.stop and self.clock() - self._beat > quiet:
                self.judge._stop("missing", "guard", f"the watching thread gave no sign for {quiet:g} seconds", self.clock())
                self._stopped()
            return self.judge.stop.text if self.judge.stop else None

    def check(self):
        why = self.trouble()
        if why:
            raise ThermalStop(self.judge.stop) if self.judge and self.judge.stop else RuntimeError(why)

    # ------------------------------------------------------------ around a model

    def before_model(self, stage):
        """Returns once all sensors were cool for `start_watch_s`. Too warm after `start_wait_s`: ThermalRefused."""
        self.check()
        t0 = self.clock()
        while True:
            self.check()
            with self._lock:
                cool, last = self.judge.cool_for(self.clock()), {s: x["value"] for s, x in self.judge.of.items()}
            waited = self.clock() - t0
            if cool >= self.policy.start_watch_s:
                self.waits.append({"stage": stage, "seconds": waited, "readings": last})
                return
            if waited > self.policy.start_wait_s:
                raise ThermalRefused(f"{stage} was not started: not cool for {self.policy.start_watch_s:g} seconds within {self.policy.start_wait_s:g}; last readings {last}")
            time.sleep(min(self.period, 0.25))

    @contextmanager
    def stage(self, name, cancel=None):
        self.check()
        done = threading.Event()
        with self._lock:
            self._stage, self._cancel, self._done = name, cancel, done
        try:
            yield self
        finally:
            done.set()
            with self._lock:
                self._stage = self._cancel = None
                if self._told and cancel is None and self.cancellation is None:
                    self.cancelled(True)            # it was running here, and it has ended

    def run(self, name, work):
        with self.stage(name):
            try:
                out = work()
            except Exception as e:
                if self.judge.stop and not isinstance(e, ThermalStop):       # a library put the stop into an error of its own
                    raise ThermalStop(self.judge.stop) from e
                raise
            self.check()
            return out

    def record(self):
        s = self.judge.stop if self.judge else None
        return {"thermal_version": THERMAL_VERSION, "policy_id": self.policy.policy_id, "policy_sha256": self.policy.sha256, "policy_status": self.policy.status, "sensors": self.judge.told() if self.judge else {},
                "stop": asdict(s) if s else None, "stage_at_stop": self._stage_at_stop, "cancellation": self.cancellation, "cancel_errors": self.cancel_errors, "read_errors": self.read_errors, "waits": self.waits}
