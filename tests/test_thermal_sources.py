"""The sensor readers (`src/thermal_sources.py`): conversion, parsing and the identity of the computer. With `--live` also ten seconds of real
readings, read-only and without a model.

    python -m tests.test_thermal_sources [--live]
"""
import sys
import time

from src import thermal_sources as S


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:900] + f"\n     want {want!r}"[:700]))
    print("the zone")
    check("tenths of a kelvin, with the 2732 that the firmware adds", [S.celsius(x) for x in (3212, 3252, 3672, 4012)], [48.0, 52.0, 94.0, 128.0])
    check("no value stays no value", S.celsius(None), None)
    print("the card")
    check("temperature and both signs", S.card_line("65.20, Not Active, Not Active\n"), (65.2, ()))
    check("a sign that is on", S.card_line("91, Active, Not Active")[1], ("hw_thermal_slowdown",))
    check("a sign that cannot be read is no sign that all is well", [S.card_line(x) for x in ("65, [N/A], Not Active", "[Unknown Error], Not Active, Not Active", "65", "")], [(None, ())] * 4)
    bad_line = "58.40, [Unknown Error], [Unknown Error]"
    r = [S.card_reading(line, 7.0, state) for line, state in (("58.4, Not Active, Not Active", 1), (bad_line, 4), (bad_line, 1), (bad_line, None), ("91, Active, Not Active", 4))]
    check("switched off only if Windows says so; an unreadable card that is on stays unreadable", [(x.celsius, x.asleep, x.throttled) for x in r], [(58.4, False, ()), (None, True, ()), (None, False, ()), (None, False, ()), (91.0, False, ("hw_thermal_slowdown",))])
    print("the computer that the sensor was identified on")
    here = {"model": "20TK001JUS", "bios": "N2VET29W (1.14 )", "dsdt_sha256": "f" * 64, "zones": [r"\_TZ.THM0"], "card": "NVIDIA GeForce GTX 1650 Ti with Max-Q Design"}
    check("the same", S.differences(here, dict(here)), [])
    check("another firmware, table, zone list or card: named", [len(S.differences(here, {**here, k: v})) for k, v in (("bios", "N2VET30W"), ("dsdt_sha256", None), ("zones", [r"\_TZ.THM0", r"\_TZ.THM1"]), ("card", None))], [1] * 4)
    if "--live" in sys.argv:
        print("real readings, no model")
        with S.Zone() as z, S.Card() as c:
            t, zs, cs = time.monotonic(), [], []
            while time.monotonic() - t < 10:
                zs.append(z.read())
                cs.append(c.read())
                time.sleep(.25)
        zs, cs = [r for r in zs if r and r.celsius is not None], [r for r in cs if r and r.celsius is not None]
        check("the zone answers with a possible value", len(zs) >= 30 and all(20 < r.celsius < 100 for r in zs))
        check("the card answers about once a second, each reading with its own time", (len({r.t for r in cs}) >= 6, all(20 < r.celsius < 100 for r in cs)), (True, True))
        check("the reader of the card has ended", c.process.poll() is not None)
        with S.Card() as c:                      # nothing uses it here, so the computer switches it off after about ten seconds
            t, n, bad_s, seen = time.monotonic(), 0, 0.0, None
            while time.monotonic() - t < 40:
                r = c.read()
                n += bool(r and r.asleep)
                seen = r.t if r and (r.asleep or r.celsius is not None) else seen
                bad_s = max(bad_s, time.monotonic() - (seen or t))
                time.sleep(.25)
        check("over 40 seconds there is never a gap of 5 seconds, whether the card is on or off", bad_s < 5)
        print("     asleep in", n, "of 160 readings; longest gap", round(bad_s, 1), "s")
        print("     zone", min(r.celsius for r in zs), "to", max(r.celsius for r in zs), "card", min(r.celsius for r in cs), "to", max(r.celsius for r in cs))
        print("     computer", S.computer())
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
