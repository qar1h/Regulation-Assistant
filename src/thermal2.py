"""The guard of `src/thermal.py` with two additions for running real models (`GUARD_VERSION`). What is judged, and what a stop does, is unchanged.

    with Guard(policy, [Zone(), Card()]) as g:   g.record()["by_stage"], g.record()["history"]
    harness = card_aware(harness, g)             # the guard learns when a model is in the graphics card

- **Temperatures by stage.** For each stage: the lowest, highest and last value of each sensor, the seconds at or above its sustained level, and whether the
  hardware slowed down. `history` is the course over the question, about one row a second. The stop file gets both, because after a cancellation that fails
  nothing else is left of the process.
- **A graphics card that is in use must answer.** The computer switches an idle card off, and that is told as `asleep`: valid, and cool. From the end of a
  load to the unload that cannot be. There `asleep` counts as no reading, and without a reading the guard stops as for any sensor.
"""
import json
import threading

from src import thermal as H

GUARD_VERSION = "s92-guard-2"
OUTSIDE = "outside a model"


class _Watched:
    """A sensor whose readings are also written down. Judging them is not its business."""

    def __init__(self, source, guard):
        self._source, self._guard, self.name, self.simulated = source, guard, source.name, getattr(source, "simulated", False)

    def open(self):
        self._source.open()
        return self

    def close(self):
        self._source.close()

    def read(self):
        r = self._source.read()
        if isinstance(r, H.Reading) and r.asleep and self._guard.in_use:
            r = None
        self._guard.noted(self.name, r)
        return r


class Guard(H.Guard):
    def __init__(self, policy, sources, *a, **k):
        self.in_use, self._waiting, self._stages, self._rows, self._now, self._last, self._notes = False, None, {}, [], {}, None, threading.RLock()
        super().__init__(policy, [_Watched(s, self) for s in sources], *a, **k)

    def card_in_use(self, on):
        """True from the end of a load to the unload, if the model is in the graphics card."""
        self.in_use = bool(on)

    def before_model(self, stage):
        self._waiting = f"waiting to start: {stage}"
        try:
            return super().before_model(stage)
        finally:
            self._waiting = None

    def noted(self, sensor, r):
        t, where = self.clock(), self._stage or self._waiting or OUTSIDE
        v, signs, off = (r.celsius, r.throttled, r.asleep) if isinstance(r, H.Reading) else (r, (), False)
        with self._notes:
            s = self._stages.setdefault(where, {"stage": where, "seconds": 0.0, "throttled": [], "sensors": {n: {"lowest": None, "highest": None, "last": None, "asleep": False, "seconds_at_the_sustained_level": 0.0} for n in self.policy.sensors}})
            if self._last is None:
                self._begin = t
            passed = 0.0 if self._last is None else t - self._last
            self._last = t
            s["seconds"] += passed
            s["throttled"] += [x for x in signs if x not in s["throttled"]]
            x, limits = s["sensors"][sensor], self.policy.sensors[sensor]
            if off:
                x["asleep"], v = True, "off"
            elif isinstance(v, (int, float)) and not isinstance(v, bool) and limits.valid[0] <= v <= limits.valid[1]:
                x.update(lowest=min(v, v if x["lowest"] is None else x["lowest"]), highest=max(v, v if x["highest"] is None else x["highest"]), last=v)
            else:
                v = None
            for n in self.policy.sensors:                                       # the time since the last note, whichever sensor gave it
                now = self._now.get(n)
                if isinstance(now, (int, float)) and now >= min(level for level, _ in self.policy.sensors[n].sustained):
                    s["sensors"][n]["seconds_at_the_sustained_level"] += passed
            self._now[sensor] = v
            row = [round(t - self._begin, 1), where, *(self._now.get(n) for n in self.policy.sensors)]
            old = self._rows[-1] if self._rows else None
            if old is None or old[1] != where or (row[0] - old[0] >= 1 and row[2:] != old[2:]) or (isinstance(v, (int, float)) and v >= limits.stop_at and row[2:] != old[2:]):
                self._rows.append(row)

    def _course(self):
        with self._notes:
            return {"guard_version": GUARD_VERSION, "by_stage": json.loads(json.dumps(list(self._stages.values()))), "history": {"columns": ["seconds", "stage", *self.policy.sensors], "rows": [list(r) for r in self._rows]}}

    def _write(self):
        super()._write()
        if getattr(self, "_mine", False):
            d = {**json.loads(self.stop_file.read_text(encoding="utf-8")), **self._course()}
            tmp = self.stop_file.with_suffix(".part")
            tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
            tmp.replace(self.stop_file)

    def record(self):
        return {**super().record(), **self._course()}


class _CardAware:
    """The functions for the local model, two of which also tell the guard whether the model is in the graphics card."""

    def __init__(self, module, guard):
        self._module, self._guard = module, guard

    def __getattr__(self, name):
        return getattr(self._module, name)

    def load(self, *a, **k):
        r = self._module.load(*a, **k)
        self._guard.card_in_use("100% CPU" not in str((r or {}).get("ollama_ps", "")))       # not known counts as in use
        return r

    def unload(self, *a, **k):
        self._guard.card_in_use(False)
        return self._module.unload(*a, **k)


def card_aware(harness, guard):
    return (_CardAware(harness[0], guard), *harness[1:])
