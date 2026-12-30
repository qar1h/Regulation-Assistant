"""The thermal guard (`src/thermal.py`): invented readings, an invented clock, no sensor and no model.

    python -m tests.test_thermal
"""
import json
import pathlib
import tempfile
import threading
import time
from dataclasses import replace

from src import thermal as H

ZONE = H.Limits(stop_at=95, sustained=((90, 30), (85, 120)), start_at_most=70, valid=(5, 150), placeholder=48, silence_s=5, frozen_s=300)
CARD = H.Limits(stop_at=92, sustained=((85, 30),), start_at_most=65, valid=(5, 150), placeholder=None, silence_s=5, frozen_s=300)
POLICY = H.Policy(policy_id="invented", sensors={"zone": ZONE, "card": CARD}, release_s=10, start_watch_s=60, start_wait_s=600, first_reading_s=10, cancel_s={"generator": 90, "in_process": 30}, status="proposed", approval=None)
R = lambda t, c, sensor="zone", **k: H.Reading(sensor, t, c, **k)


def feed(values, policy=POLICY, t0=0.0, step=1.0, sensor="zone"):
    """The first stop for a row of zone readings, and the time of it. The card stays cool."""
    j = H.Judge(policy, now=t0)
    for i, v in enumerate(values):
        t = t0 + i * step
        s = j.see(R(t, 50 + i % 2, "card" if sensor == "zone" else "zone")) or j.see(R(t, v, sensor)) or j.tick(t)
        if s:
            return s, t - t0
    return None, None


class Fake:
    """A sensor that gives what a function says."""
    simulated = True

    def __init__(self, name, f):
        self.name, self.f, self.closed = name, f, False

    def open(self):
        return self

    def read(self):
        return self.f()

    def close(self):
        self.closed = True


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:900] + f"\n     want {want!r}"[:700]))

    def refuses(f, kind):
        try:
            f()
        except kind as e:
            return str(e)
        return None
    kind = lambda s: s[0] and s[0].kind
    wave = lambda n, a, b: [a if i % 2 else b for i in range(n)]

    print("ordinary readings")
    check("ten minutes between 75 and 84 degrees: no stop", feed(wave(600, 75, 84)), (None, None))
    check("short peaks, as measured in earlier runs, do not stop it", feed(([80] * 40 + [93] * 20) * 5), (None, None))

    print("a graphics card that the computer has switched off")
    off = lambda t: H.Reading("card", t, None, asleep=True)

    def night(rows, until, policy=POLICY):
        """`rows(t)`: what the card gives at second t. The zone stays cool. The first stop."""
        j = H.Judge(policy, now=0.0)
        for t in range(until):
            s = j.see(R(t, 50 + t % 2)) or j.see(rows(t)) or j.tick(t)
            if s:
                return s, t, j
        return None, None, j
    s = night(lambda t: R(t, 58, "card") if t < 10 else off(t), 1200)
    check("switched off for twenty minutes: no missing sensor, and cool enough to start", (s[0], s[2].cool_for(1199) >= 60, s[2].told()["card"]["asleep"]), (None, True, 1190))
    s = night(lambda t: R(t, 58, "card") if t < 10 else R(t, None, "card"), 1200)
    check("not readable and not switched off: missing", (s[0].kind, s[0].sensor, s[1]), ("missing", "card", 15))
    s = night(lambda t: off(t) if t < 400 else R(t, 95, "card"), 1200)
    check("awake again and too hot: stopped at once", (s[0].kind, s[1]), ("emergency", 400))
    s = night(lambda t: R(t, 80, "card") if t < 100 else off(t), 130)
    check("being switched off is no minute of being cool", s[2].cool_for(129), 29)
    s = night(lambda t: R(t, 58, "card") if t % 700 < 350 else off(t), 1400, replace(POLICY, sensors={**POLICY.sensors, "card": replace(CARD, frozen_s=400)}))
    check("one value before and after the sleep is not a value that stands still", s[0], None)

    print("too hot for too long")
    s = feed([80] * 10 + wave(100, 90, 91))
    check("90 degrees for 30 seconds", (kind(s), s[1], s[0].sensor), ("sustained", 40, "zone"))
    check("one cooler reading in between does not start the time again", feed([80] + [91] * 15 + [89] + [91, 92] * 30)[1], 31)
    check("ten cooler seconds do", feed([91] * 20 + [80] * 11 + [91] * 29 + [80] * 20), (None, None))
    s = feed(wave(300, 86, 88))
    check("the lower level has its own, longer time", (kind(s), s[1]), ("sustained", 120))
    check("the card has its own limits", (kind(feed(wave(60, 86, 87), sensor="card")), feed(wave(60, 86, 87), sensor="card")[1]), ("sustained", 30))

    print("at once")
    s = feed([80, 80, 95, 80])
    check("the first reading at the stop limit is enough", (kind(s), s[1]), ("emergency", 2))
    check("what the firmware gives when its own critical sign is set (128 degrees)", kind(feed([80, 128])), "emergency")
    j = H.Judge(POLICY, now=0)
    check("the hardware says that it slows down for heat", j.see(R(1, 70, "card", throttled=("hw_thermal_slowdown",))).kind, "throttling")

    print("readings that cannot be used")
    check("none at all, from the start", (kind(feed([None] * 30)), feed([None] * 30)[1] <= 11), ("missing", True))
    s = feed([80, 81] * 5 + [None] * 20)
    check("they stop coming", (kind(s), 5 < s[1] - 9 <= 7), ("missing", True))
    for name, v in (("a text", "80"), ("not a number", float("nan")), ("endless", float("inf")), ("below zero", -20), ("impossible", 400), ("true", True)):
        s = feed([80, 81] * 5 + [v] * 20)
        check(f"invalid: {name}", (kind(s), 5 < s[1] - 9 <= 7), ("invalid", True))
    s = feed([80, 81] * 5 + [48] * 20)
    check("the 48 degrees that the firmware gives in place of a sensor that does not answer are no reading", kind(s), "invalid")
    check("... but passing through 48 is no fault", feed([51, 50, 49, 48, 47, 46, 47] * 5), (None, None))
    check("a real 48, reached degree by degree and kept for ten seconds as measured at rest, is a temperature", feed([51, 50, 49] + [48] * 10 + [49, 48, 47]), (None, None))
    s = feed([50, 49] + [48] * 400)
    check("... but not for ever: then it stands still", (kind(s), s[1]), ("stale", 302))
    check("48 as the very first readings says nothing", kind(feed([48] * 20)), "invalid")
    check("48 after a jump, also at rest", kind(feed([56, 55] + [48] * 20)), "invalid")
    s = feed([80] * 400)
    check("the same value for five minutes: the sensor may be stuck", (kind(s), s[1]), ("stale", 300))
    check("almost three minutes of one value were normal in earlier runs", feed([80] * 170 + [81] * 170), (None, None))
    j = H.Judge(POLICY, now=0)
    for t in range(4):
        j.see(R(t, 60 + t)), j.see(R(t, 50 + t, "card"))
    for t in range(4, 12):
        j.see(R(2, 60)), j.see(R(t, 50 + t % 2, "card"))
    check("a reading with an old time does not count as a new one", j.tick(11).kind, "missing")
    j = H.Judge(POLICY, now=0)
    for t in range(12):
        j.see(R(t, 60 + t % 2))
    check("one sensor alone is not enough: every required one must answer", (j.tick(11).kind, j.tick(11).sensor), ("missing", "card"))
    check("the first stop stays", (lambda j: (j.see(R(1, 99)).kind, j.see(R(2, 50)).kind, j.tick(99).kind))(H.Judge(POLICY, now=0)), ("emergency",) * 3)
    check("an unknown sensor is refused", bool(refuses(lambda: H.Judge(POLICY, now=0).see(R(1, 50, "nose")), KeyError)))

    print("the policy itself")
    check("a stop limit below a sustained one is refused", bool(refuses(lambda: replace(ZONE, stop_at=80), ValueError)))
    check("a start limit above the sustained ones is refused", bool(refuses(lambda: replace(ZONE, start_at_most=90), ValueError)))
    check("an approval must name exactly these numbers", (replace(POLICY, status="approved", approval={"by": "x", "date": "2026-12-30", "policy_sha256": POLICY.sha256}).active,
                                                       bool(refuses(lambda: replace(POLICY, status="approved", approval={"by": "x", "date": "2026-12-30", "policy_sha256": "0" * 64}), ValueError)),
                                                       bool(refuses(lambda: replace(POLICY, status="approved"), ValueError)), POLICY.active), (True, True, True, False))

    # ------------------------------------------------------------ with threads, in tenths of a second
    fast = lambda **k: replace(POLICY, sensors={"zone": replace(ZONE, sustained=((90, .3),), silence_s=.5, frozen_s=30)}, start_watch_s=.2, start_wait_s=.6, first_reading_s=.5, release_s=.1, cancel_s={"generator": .5, "in_process": .5}, **k)
    folder = pathlib.Path(tempfile.mkdtemp())
    n = iter(range(10 ** 6))

    def guard(value, on_exit=None, policy=None, **k):
        g = H.Guard(policy or fast(), [Fake("zone", lambda: (value[0] + next(n) % 2 / 10) if isinstance(value[0], (int, float)) else value[0])], stop_file=folder / f"STOP-{next(n)}.json", period=.01, on_hang=on_exit or (lambda: None), **k)
        return g

    print("watching while something runs")
    v = [60]
    g = guard(v)
    with g:
        g.before_model("reranker")
        got = g.run("reranker", lambda: 7)
    check("a cool run goes through, the sensor is closed, no stop file", (got, g.record()["stop"], g.stop_file.exists(), g.sources[0].closed), (7, None, False, True))
    v, done = [60], []
    g = guard(v)

    def work():
        for i in range(200):
            g.check()
            done.append(i)
            if i == 3:
                v[0] = 99
            time.sleep(.01)
    with g:
        g.before_model("reranker")
        e = None
        try:
            g.run("reranker", work)
        except H.ThermalStop as x:
            e = x
    check("safe cancellation: the work in this process ends at its next step", (type(e), e.stop.kind, 4 <= len(done) < 60), (H.ThermalStop, "emergency", True))
    rec = json.loads(g.stop_file.read_text(encoding="utf-8"))
    check("the stop is on disk, with reading, limit, stage and what a person must do", (rec["kind"], rec["stage"], rec["celsius"] >= 99, rec["limit"], rec["cancellation"], "person" in rec["what_now"]), ("emergency", "reranker", True, 95, "confirmed", True))

    v = [60]
    g = guard(v)

    def wraps():
        v[0] = 99
        while True:
            try:
                g.check()
            except Exception as x:
                raise ValueError("scoring failed") from x
            time.sleep(.01)
    with g:
        try:
            g.run("reranker", wraps)
        except Exception as x:
            e = x
    check("a library that hides the stop in an error of its own does not hide it here", (type(e).__name__, type(e.__cause__).__name__), ("ThermalStop", "ValueError"))
    g = guard([60])
    with g:
        why = refuses(lambda: g.run("reranker", lambda: int("x")), ValueError)
    check("an ordinary error stays what it is", bool(why))

    calls = []
    v = [60]
    g = guard(v)
    with g:
        g.before_model("generator")
        with g.stage("generator", cancel=lambda: calls.append("unload")):
            v[0] = 99
            t = time.monotonic()
            while not g.trouble() and time.monotonic() - t < 2:
                time.sleep(.01)
            time.sleep(.1)
            why = g.trouble()
    check("a model in another program: its cancellation is called once, from the watching thread", (calls, "emergency" in why), (["unload"], True))

    hung, exits = threading.Event(), []
    v = [60]
    g = guard(v, on_exit=lambda: (exits.append(1), hung.set()))
    with g:
        g.before_model("generator")
        with g.stage("generator", cancel=lambda: hung.wait(5)):
            v[0] = 99
            hung.wait(5)
    rec = json.loads(g.stop_file.read_text(encoding="utf-8"))
    check("failed cancellation: after its time the process is ended, and the file says that a person must look", (exits, rec["cancellation"], "end the model" in rec["what_now"]), ([1], "failed", True))
    v = [60]
    g = guard(v)

    def broken():
        raise OSError("no answer")
    with g:
        with g.stage("generator", cancel=broken):
            v[0] = 99
            time.sleep(.2)
        g.cancelled(False)
    check("a cancellation that raises, and a model that is still there, are told", (json.loads(g.stop_file.read_text(encoding="utf-8"))["cancellation"], "OSError" in str(g.record()["cancel_errors"])), ("failed", True))

    print("before a model is loaded")
    v = [80]
    g = guard(v)
    with g:
        why = refuses(lambda: g.before_model("reranker"), H.ThermalRefused)
    check("too warm: refused after the waiting time, and that is no safety stop", ("80" in (why or ""), g.stop_file.exists()), (True, False))
    v = [80]
    g = guard(v)
    threading.Timer(.2, lambda: v.__setitem__(0, 60)).start()
    with g:
        g.before_model("reranker")
    check("it waits until it is cool", g.record()["waits"][0]["seconds"] >= .3)
    check("nothing can start before the watch begins or after it ends", [bool(refuses(lambda: x.before_model("reranker"), RuntimeError)) for x in (g, guard([60]))], [True, True])

    print("no restart on its own")
    g = guard([99])
    with g:
        time.sleep(.1)
    p = g.stop_file
    again = H.Guard(fast(), [Fake("zone", lambda: 50)], stop_file=p, period=.01)
    check("a new guard refuses while the file is there", "THERMAL" in (refuses(lambda: again.__enter__(), H.ThermalRefused) or "").upper())
    check("... also with a cool sensor and after time", (time.sleep(.2), bool(refuses(lambda: again.__enter__(), H.ThermalRefused)))[1])
    src = (pathlib.Path(H.__file__)).read_text(encoding="utf-8")
    check("no line of the module removes a file", [w for w in ("unlink", "os.remove", "rmtree", ".rename(") if w in src], [])
    before = p.read_text(encoding="utf-8")
    g = H.Guard(fast(), [Fake("zone", lambda: 99)], stop_file=p, period=.01)
    refuses(lambda: g.__enter__(), H.ThermalRefused)
    check("the first record is kept as it was", p.read_text(encoding="utf-8"), before)

    print("a policy that nobody approved")
    real = Fake("zone", lambda: 50)
    real.simulated = False
    why = refuses(lambda: H.Guard(fast(), [real], stop_file=folder / "x.json").__enter__(), H.ThermalRefused)
    check("with a real sensor the guard does not start", "not approved" in (why or ""))
    check("a sensor that the policy requires is missing", bool(refuses(lambda: H.Guard(POLICY, [Fake("zone", lambda: 50)], stop_file=folder / "y.json"), ValueError)))

    print("the watching thread dies")
    g = guard([60])
    with g:
        g.before_model("reranker")
        g._stop_loop = True
        time.sleep(.7)
        why = g.trouble()
    check("the run notices it by itself", "watching" in (why or ""))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
