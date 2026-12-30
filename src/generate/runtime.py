"""S8-C: what may run the model for the component (`RUNTIME_VERSION`). Two of them: a simulated one, and the local Ollama.

    Simulated([Generation(...), ...])         # tests: gives back what it was given
    OllamaRuntime()                           # refuses every request
    OllamaRuntime(enabled=True, harness=...)  # one request, then it refuses: see below

`OllamaRuntime` makes the request of r7.3 in the order of the frozen runner: mains power, the approved model and Ollama version, no other
large model in memory, enough free memory; then the watchdog, load, one request, unload in every case, and a check that the memory
came back. The safety functions are those of the benchmark harness. **They are handed in by the caller**: this module depends on no
benchmark module, and without them it refuses.

**It is switched off by default, and even switched on it takes one request.** Two things are missing before it may serve questions:
a review that allows it, and a rule for stopping on heat (the hottest sensor reached 93 °C in S8-B; which part it is and what its limit
is are not known). No limit is invented here. `thermal_policy` stays "none", and `max_requests` above 1 is refused while it does.
"""
import time

from src.generate.component import Generation

RUNTIME_VERSION = "s8c-runtime-1"
THERMAL_POLICY = "none"


class Simulated:
    """Gives back prepared generations, in order. Loads nothing."""

    def __init__(self, generations):
        self.waiting, self.requests = list(generations), []

    def generate(self, request):
        self.requests.append(request)
        g = self.waiting.pop(0)
        if isinstance(g, Exception):
            raise g
        return g

    def describe(self):
        return {"runtime": "simulated", "version": RUNTIME_VERSION}


class OllamaRuntime:
    def __init__(self, enabled=False, max_requests=1, harness=None):
        if max_requests != 1 and THERMAL_POLICY == "none":
            raise ValueError("more than one request needs a rule for stopping on heat; there is none")
        self.enabled, self.max_requests, self.sent, self._harness = enabled, max_requests, 0, harness

    def describe(self):
        return {"runtime": "ollama", "version": RUNTIME_VERSION, "enabled": self.enabled, "requests_sent": self.sent, "max_requests": self.max_requests, "thermal_policy": THERMAL_POLICY}

    def generate(self, request):
        if not self.enabled:
            return Generation("failed", code="runtime_not_enabled", detail="the local model is not released for use")
        if self.sent >= self.max_requests:
            return Generation("failed", code="refused_before_load", detail="this runtime has sent its one request")
        if self._harness is None:
            return Generation("failed", code="runtime_not_enabled", detail="the safety functions of the harness were not handed over")
        BG, BR, M, tokens = self._harness
        no = lambda why: Generation("failed", code="refused_before_load", detail=why)
        tag = request["model"]
        prompt = tokens(request["messages"])
        try:
            n = BR.context_for(prompt)
        except BR.Refused as e:
            return Generation("failed", code="input_too_large", detail=str(e))
        if request["options"] != BG.OPTIONS:
            return no("the options are not the approved ones")
        try:
            if M.power()["source"] != "mains":
                return no("the computer is not on mains power")
            env = BR.environment(tag)
            bad = BR.differences(env, BR.live_identity(env)) or BR.other_models() or BR.preflight(env, n)[0]
        except Exception as e:                      # an answer that did not come is no permission
            return no(f"{type(e).__name__}: {e}")
        if bad:
            return no("; ".join(bad))
        self.sent += 1
        ans = stop = None
        before = BG.memory()
        with BG.Watchdog(on_trip=lambda: BG.unload(tag)) as wd:
            try:
                if not wd.ready():
                    stop = wd.trouble() or "safety monitoring did not start"
                else:
                    BG.load(n, tag=tag)
                    stop = wd.trouble()
                if not stop:
                    i = wd.mark()
                    ans = BG.chat(request["messages"], n, trouble=wd.trouble, model=tag, **({} if env["think"] is None else {"think": env["think"]}), format=request["format"])
                    stop = wd.trouble() or ("severe paging" if wd.severe_paging_since(i) else None)
            finally:
                BG.unload(tag)
                unloaded = BG.wait_unloaded()
                time.sleep(BG.RECOVERY_S)
        after = BG.memory()
        lost = {k: before[k] - after[k] for k in ("available_mib", "commit_available_mib")}
        halt = stop or (None if unloaded["unloaded"] and max(lost.values()) <= BR.RECOVERY_TOLERANCE_MIB else "the memory of the model did not come back")
        rec = {"num_ctx": n, "prompt_tokens": prompt, "watchdog": wd.record(), "unload": unloaded, "memory_not_returned_mib": lost, "answer": None if ans is None else {k: v for k, v in ans.items() if k != "text"}}
        if ans is None:
            return Generation("safety_stop", code="safety_interruption", detail=stop, halt=halt, record=rec)
        if ans["interrupted"]:                      # by the watchdog, or by the time limit or Ollama itself
            safety = wd.trouble() is not None
            return Generation("safety_stop" if safety else "failed", ans["text"], None, "safety_interruption" if safety else "runtime_failure", ans["interrupted"], halt, rec)
        if ans["prompt_eval_count"] != prompt:
            return Generation("failed", ans["text"], None, "runtime_failure", f"the model read {ans['prompt_eval_count']} of {prompt} prompt tokens", halt, rec)
        # a whole answer stays an answer, also if paging was found afterwards: then nothing more is sent
        return Generation("completed", ans["text"], ans["done_reason"], None, None, halt, rec)
