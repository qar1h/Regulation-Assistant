"""The local language model under the thermal guard: `runtime.OllamaRuntime` with one more watcher. Every older guard stays as it was.

    GuardedRuntime(harness, guard)             # harness: the safety functions, handed in by the caller as for `runtime.py`; guard: running

`runtime.py` builds its watchdog from the harness that it is given. Here that watchdog also asks the thermal guard, so that heat ends a load
or a request on the same path as low memory: the connection is cut, the model is unloaded, and it is checked that it is gone. If it is
not gone, unloading is tried once more; then the stop file says that a person must end it. Heat gives a `safety_stop`; being too warm before
the load gives a refusal. One request for each runtime, as before.
"""
from src.generate.component import Generation
from src.generate.runtime import OllamaRuntime
from src.thermal import ThermalRefused, ThermalStop

RUNTIME_GUARDED_VERSION = "s91-runtime-1"


class _Harness:
    """The memory, load and request functions of the harness with another watchdog. Everything else is passed on."""

    def __init__(self, module, watchdog):
        self._module, self.Watchdog = module, watchdog

    def __getattr__(self, name):
        return getattr(self._module, name)


def _watchdog(BG, guard):
    class Watchdog(BG.Watchdog):
        def __enter__(self):
            self._stage = guard.stage("generator", cancel=self.on_trip)
            self._stage.__enter__()
            return super().__enter__()

        def __exit__(self, *a):
            try:
                return super().__exit__(*a)
            finally:
                self._stage.__exit__(None, None, None)

        def trouble(self):
            return super().trouble() or guard.trouble()

        def ready(self, *a, **k):
            return super().ready(*a, **k) and not guard.trouble()

        def record(self):
            return {**super().record(), "thermal": guard.record()}
    return Watchdog


class GuardedRuntime:
    def __init__(self, harness, guard):
        self.BG, *rest = harness
        self.guard, self.inner = guard, OllamaRuntime(enabled=True, harness=(_Harness(self.BG, _watchdog(self.BG, guard)), *rest))

    def describe(self):
        return {**self.inner.describe(), "runtime_guarded": RUNTIME_GUARDED_VERSION, "thermal_policy": self.guard.policy.policy_id}

    def generate(self, request):
        if self.inner.sent >= self.inner.max_requests:
            return self.inner.generate(request)                     # refuses; no waiting for a cool computer before that
        try:
            self.guard.before_model("generator")
            g = self.inner.generate(request)
        except ThermalRefused as e:
            return Generation("failed", code="refused_before_load", detail=str(e))
        except ThermalStop as e:
            return Generation("safety_stop", code="safety_interruption", detail=str(e), halt=str(e))
        stop = self.guard.judge.stop
        if stop:
            gone = g.record.get("unload", {}).get("unloaded", False)
            if not gone:
                self.BG.unload(request["model"])
                gone = self.BG.wait_unloaded()["unloaded"]
                g.record["unload_again"] = gone
            self.guard.cancelled(gone)
            g.halt = g.halt or stop.text
        return g
