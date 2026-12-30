"""The approved limits of `operations.yaml` (review of 30 December 2026), tested with invented readings at the exact numbers, and the parts that
`src/thermal2.py` adds: temperatures by stage, and a graphics card that must answer while a model uses it. No sensor and no model.

    python -m tests.test_thermal_policy
"""
import json
import pathlib
import tempfile
import threading
import time
from dataclasses import replace

from src import operations as O
from src import thermal as H
from src import thermal2 as H2
from tests.test_thermal import Fake

P = O.thermal_policy()
ZONE, CARD = P.sensors["zone"], P.sensors["card"]


def feed(values, sensor, step=1.0, j=None, t0=0.0, asleep=()):
    """(kind of the first stop, its second, limit). `values`: degrees of `sensor`, one each second; the other sensor stays cool. None: no reading."""
    j = j or H.Judge(P, now=t0)
    other = "card" if sensor == "zone" else "zone"
    for i, v in enumerate(values):
        t = t0 + i * step
        s = j.see(H.Reading(other, t, 50 + i % 2)) or j.see(H.Reading(sensor, t, None if i in asleep else v, asleep=i in asleep)) or j.tick(t)
        if s:
            return s.kind, t - t0, s.limit
    return None


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:900] + f"\n     want {want!r}"[:700]))
    wave = lambda n, a: [a + i % 2 / 10 for i in range(n)]               # a living sensor does not repeat one number for minutes

    print("the numbers of the review, and no others")
    check("processor: at once at 90; 85 for 60 seconds; to start 70 or less for 60 seconds", (ZONE.stop_at, ZONE.sustained, ZONE.start_at_most, P.start_watch_s), (90, ((85, 60),), 70, 60))
    check("graphics card: at once at 85; 80 for 30 seconds; to start 65 or less for 60 seconds", (CARD.stop_at, CARD.sustained, CARD.start_at_most, P.start_watch_s), (85, ((80, 30),), 65, 60))
    check("approved by the review, for exactly these numbers", (P.active, P.approval["by"], str(P.approval["date"]), P.approval["policy_sha256"] == P.sha256), (True, "architecture review", "2026-12-30", True))
    old = O.thermal_policy(O.read(O.ROOT / "data/benchmark/s9.2/before/operations.yaml"))
    same = lambda p: ({n: (s.valid, s.placeholder, s.silence_s, s.frozen_s) for n, s in p.sensors.items()}, p.release_s, p.start_watch_s, p.start_wait_s, p.first_reading_s, p.cancel_s)
    check("what was proposed before is not in force, and nothing else changed", (old.active, old.policy_id != P.policy_id, same(old) == same(P)), (False, True, True))
    text = (O.ROOT / "operations.yaml").read_text(encoding="utf-8")
    check("the file says what these limits are not", " ".join(text.replace("#", " ").split()).count("not manufacturer-certified safe operating thresholds"), 1)

    print("just below, at, and above each limit")
    for n, lim in (("zone", ZONE), ("card", CARD)):
        level, seconds = lim.sustained[0]
        check(f"{n}: {lim.stop_at - .1:g} is not the stop limit", feed([70, lim.stop_at - .1, 70], n), None)
        check(f"{n}: {lim.stop_at:g} stops at the first reading", feed([70, lim.stop_at, 70], n), ("emergency", 1, lim.stop_at))
        check(f"{n}: above it as well", feed([70, lim.stop_at + 4], n), ("emergency", 1, lim.stop_at))
        check(f"{n}: just below {level} for ten minutes is no stop", feed([level - .2 + i % 2 / 10 for i in range(600)], n), None)
        check(f"{n}: exactly {level}, one second less than {seconds}", feed([level] * seconds + [60] * 30, n), None)
        check(f"{n}: exactly {level} for {seconds} seconds", feed([level] * (seconds + 1), n), ("sustained", seconds, level))
        check(f"{n}: between the two limits for {seconds} seconds", feed(wave(seconds + 1, lim.stop_at - 1), n), ("sustained", seconds, level))
        r = int(P.release_s)
        check(f"{n}: cooler for {r} seconds, then the time starts again", feed([level] * (seconds - 1) + [60] * (r + 1) + [level] * (seconds - 1) + [60] * 20, n), None)
        check(f"{n}: cooler for a moment only, the time goes on", feed([level] * (seconds - 5) + [60] * 3 + [level] * 5, n), ("sustained", seconds, level))

    print("before a model starts")
    for n, lim in (("zone", ZONE), ("card", CARD)):
        for add, want in ((-.1, True), (0, True), (.1, False)):
            j = H.Judge(P, now=0)
            feed([lim.start_at_most + add] * 61, n, j=j)
            check(f"{n}: {lim.start_at_most + add:g} degrees for 60 seconds: " + ("may start" if want else "may not"), j.cool_for(60) >= P.start_watch_s, want)
        j = H.Judge(P, now=0)
        feed([lim.start_at_most] * 60, n, j=j)
        check(f"{n}: 59 seconds are not enough", j.cool_for(59) >= P.start_watch_s, False)
        j = H.Judge(P, now=0)
        feed([60] * 40 + [lim.start_at_most + 1] + [60] * 30, n, j=j)
        check(f"{n}: one warmer second begins the minute again", j.cool_for(70) >= P.start_watch_s, False)

    print("readings that are missing or stand still")
    for n, lim in (("zone", ZONE), ("card", CARD)):
        s = int(lim.silence_s)
        check(f"{n}: silent for {s} seconds is not yet a stop, one more is", feed([70.5] * 3 + [None] * 20, n), ("missing", 3 + s, None))
        check(f"{n}: no first reading", feed([None] * 30, n)[:2], ("missing", P.first_reading_s + 1))
        check(f"{n}: one value for {lim.frozen_s:g} seconds", feed([60] * int(lim.frozen_s + 1), n)[:2], ("stale", lim.frozen_s))
        check(f"{n}: one second less", feed([60] * int(lim.frozen_s), n), None)
        check(f"{n}: an impossible value", feed([70.5] * 3 + [400] * 20, n)[0], "invalid")
    check("processor: a jump to the 48 of the firmware", feed([70] * 3 + [48] * 20, "zone")[0], "invalid")
    j = H.Judge(P, now=0)
    check("the hardware says that it slows down for heat: at once, however cool it is", [j.see(H.Reading("card", 1, 40, throttled=(x,))).kind for x in ("hw_thermal_slowdown",)], ["throttling"])

    # ------------------------------------------------------------ thermal2, with threads and short times
    tmp, n = pathlib.Path(tempfile.mkdtemp()), iter(range(10 ** 7))
    quick = replace(P, status="proposed", approval=None, sensors={"zone": replace(ZONE, silence_s=.4, frozen_s=30), "card": replace(CARD, silence_s=.4, frozen_s=30)}, start_watch_s=.05, start_wait_s=.5, first_reading_s=.5, release_s=.1, cancel_s={"generator": .5, "in_process": .5})

    def guard(zone, card, hang=lambda: None, stop=None):
        """`card[0]`: degrees, None for no reading, or "off"."""
        def of_card():
            v = card[0]
            return H.Reading("card", time.monotonic(), None, asleep=True) if v == "off" else None if v is None else v + next(n) % 2 / 10
        return H2.Guard(quick, [Fake("zone", lambda: zone[0] + next(n) % 2 / 10), Fake("card", of_card)], stop_file=stop or tmp / f"STOP-{next(n)}.json", period=.005, on_hang=hang)

    print("temperatures by stage")
    z, c = [55], [50]
    g = guard(z, c)
    with g:
        g.before_model("encoder")
        for name, zz, cc in (("encoder", 66, 51), ("reranker", 77, 52), ("generator", 80, 71)):
            with g.stage(name):
                z[0], c[0] = zz, cc
                time.sleep(.08)
            z[0], c[0] = 55, 50
            time.sleep(.04)
    r = g.record()
    of = {s["stage"]: s["sensors"] for s in r["by_stage"]}
    top = lambda s, n: of[s][n]["highest"]
    check("each stage has its own highest value", [(round(top(s, "zone")), round(top(s, "card"))) for s in ("encoder", "reranker", "generator")], [(66, 51), (77, 52), (80, 71)])
    check("... in order, and the time outside a model stands apart", ([s["stage"] for s in r["by_stage"] if s["stage"] in ("encoder", "reranker", "generator")], {"outside a model", "waiting to start: encoder"} <= {s["stage"] for s in r["by_stage"]}), (["encoder", "reranker", "generator"], True))
    check("... with seconds, and whether the hardware slowed down", all(s["seconds"] >= 0 and s["throttled"] == [] for s in r["by_stage"]))
    check("the course of the temperature is kept with its stage", ({x[1] for x in r["history"]["rows"]} >= {"encoder", "reranker", "generator"}, r["history"]["columns"], [x[0] for x in r["history"]["rows"]] == sorted(x[0] for x in r["history"]["rows"])),
          (True, ["seconds", "stage", "zone", "card"], True))
    check("nothing that was in the record before is missing", {"policy_id", "policy_sha256", "policy_status", "sensors", "stop", "stage_at_stop", "cancellation", "cancel_errors", "read_errors", "waits"} <= set(r))

    print("a graphics card that is off, and one that must answer")

    def stage(card, at, seconds, use=True):
        """The stop, if any, of a generator stage in which the card's reading changes to `at`."""
        c = [card]
        g = guard([60], c)
        with g:
            with g.stage("generator"):
                if use:
                    g.card_in_use(True)
                time.sleep(.05)
                c[0] = at
                t = time.monotonic()
                while time.monotonic() - t < seconds and not g.trouble():
                    time.sleep(.01)
                if use:
                    g.card_in_use(False)
            return g.judge.stop
    s = stage("off", "off", .9, use=False)
    check("switched off while nothing uses it: no fault", s, None)
    s = stage(60, "off", 1.5)
    check("switched off while the model is said to use it: that is no reading, and it stops", (s.kind, s.sensor), ("missing", "card"))
    s = stage(60, None, 1.5)
    check("no reading while the model uses it: stops", (s.kind, s.sensor), ("missing", "card"))
    s = stage(60, None, 1.5, use=False)
    check("no reading, and Windows does not say that it is off: stops as well when nothing uses it", (s.kind, s.sensor), ("missing", "card"))
    c = [60]
    g = guard([60], c)
    with g, g.stage("generator"):
        g.card_in_use(True)
        time.sleep(.05)
        g.card_in_use(False)
        c[0] = "off"
        time.sleep(.7)
    check("after unloading it may switch itself off", g.judge.stop, None)

    class BG:
        log = []
        load = staticmethod(lambda n, tag=None: BG.log.append("load") or {"ollama_ps": BG.ps})
        unload = staticmethod(lambda tag=None: BG.log.append("unload"))
        other = 7
    g = guard([60], [60])
    seen = []
    g.card_in_use = seen.append
    h = H2.card_aware((BG, 1, 2, 3), g)
    BG.ps = "NAME SIZE PROCESSOR\nq 4 GB 30%/70% CPU/GPU 4096"
    h[0].load(4096, tag="q"), h[0].unload("q")
    BG.ps = "NAME SIZE PROCESSOR\nq 4 GB 100% CPU 4096"
    h[0].load(4096, tag="q"), h[0].unload("q")
    check("the card is in use from the load to the unload, and not for a model that is wholly in the processor", (seen, BG.log, h[1:], h[0].other), ([True, False, False, False], ["load", "unload"] * 2, (1, 2, 3), 7))
    BG.load = staticmethod(lambda n, tag=None: (_ for _ in ()).throw(OSError("x")))
    seen.clear()
    try:
        H2.card_aware((BG,), g)[0].load(1)
    except OSError:
        pass
    check("a load that failed says nothing about the card", seen, [])

    print("stopping, cancelling, and staying stopped")
    z, calls, course = [60], [], []
    g = guard(z, [60])
    with g:
        g.before_model("generator")
        with g.stage("generator", cancel=lambda: calls.append("unload")):
            z[0] = 90
            t = time.monotonic()
            while not g.trouble() and time.monotonic() - t < 2:
                time.sleep(.005)
            time.sleep(.05)
        g.cancelled(True)
    d = json.loads(g.stop_file.read_text(encoding="utf-8"))
    course = d["history"]["rows"]
    check("at 90 the model is cancelled once, and the file has reading, limit, stage and policy", (calls, d["kind"], d["celsius"] >= 90, d["limit"], d["stage"], d["cancellation"], d["policy_id"]), (["unload"], "emergency", True, 90, "generator", "confirmed", P.policy_id))
    check("the file has the course of the temperature up to the stop", (len(course) > 1, next(x[1] for x in course if x[2] is not None and x[2] >= 90)), (True, "generator"))

    def starts(stop):
        try:
            with guard([50], [50], stop=stop):
                return "started"
        except H.ThermalRefused as e:
            return "refused" if "cleared" in str(e) else str(e)
    check("cool again: still nothing starts, and the file stays", ([starts(g.stop_file) for _ in range(2)], g.stop_file.exists()), (["refused"] * 2, True))
    src = [p for p in (O.ROOT / "src").rglob("*.py") if any(w in p.read_text(encoding="utf-8") for w in ("stop_file.unlink", "STOP_FILE.unlink", "THERMAL_STOP.json\").unlink"))]
    check("no code removes it", src, [])
    gone, hung = [], threading.Event()
    z = [60]
    g = guard(z, [60], hang=lambda: (gone.append(1), hung.set()))
    with g:
        with g.stage("generator", cancel=lambda: hung.wait(3)):
            z[0] = 95
            hung.wait(3)
    d = json.loads(g.stop_file.read_text(encoding="utf-8"))
    check("a cancellation that fails: the process is ended, and a person is told what to do", (gone, d["cancellation"], "closing Ollama" in d["what_now"]), ([1], "failed", True))
    z = [60]
    g = guard(z, [60])
    with g:
        try:
            def work():
                z[0] = 91
                while True:
                    g.check()
                    time.sleep(.005)
            g.run("reranker", work)
            e = None
        except H.ThermalStop as x:
            e = x.stop
    check("work in this process ends at its next step", (e.kind, e.limit, json.loads(g.stop_file.read_text(encoding="utf-8"))["cancellation"]), ("emergency", 90, "confirmed"))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
