"""The two temperature sensors of this computer, read only (`src/thermal.py` judges what they say). Nothing is installed or set.

    with Zone() as z, Card() as c: z.read().celsius, c.read().celsius, c.read().throttled
    differences(expected, computer())          # is this still the computer that the zone was identified on?
    python -m src.thermal_sources SECONDS OUT.json     # watch and write down, without a model

| Sensor | Source | What it is |
|---|---|---|
| `zone` | Windows counter `Thermal Zone Information(\\_TZ.THM0)`, tenths of a kelvin | the register of the embedded controller that Lenovo's firmware calls "Sensor 0 CPU". Whether it lies in the processor or beside it is not documented |
| `card` | NVIDIA's own `nvidia-smi`, once a second | the core of the graphics card, and its two signs for slowing down because of heat |

Two things that the firmware does and a reader must know: the zone gives **48 degrees when the sensor does not answer** or is out of range,
and 128 degrees when the controller's own critical sign is set. The controller renews the value about every two seconds.

The computer switches the graphics card off about ten seconds after its last work. `nvidia-smi` then gives "[Unknown Error]" for the signs and
repeats an old temperature. That is told as `asleep`, and only if Windows itself has the card in power state D3.
"""
import ctypes
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
import uuid
from ctypes import wintypes

from src.thermal import Reading

ZONE = r"\_TZ.THM0"
COUNTER = r"\Thermal Zone Information({})\High Precision Temperature"
CARD_QUERY = "temperature.gpu,clocks_event_reasons.hw_thermal_slowdown,clocks_event_reasons.sw_thermal_slowdown"
CARD_SIGNS = ("hw_thermal_slowdown", "sw_thermal_slowdown")


def celsius(tenths_of_kelvin):
    """The firmware adds 2732 to tenths of a degree (`\\_TZ._C2K`); this takes it away again."""
    return None if tenths_of_kelvin is None else round((tenths_of_kelvin - 2732) / 10, 1)


def card_power():
    """1 to 4 for the power states D0 (on) to D3 (off) of the graphics card, as Windows has them. None: not known. Asking does not wake the card."""
    class Key(ctypes.Structure):
        _fields_ = [("guid", ctypes.c_ubyte * 16), ("pid", wintypes.ULONG)]
    display, present = "{4d36e968-e325-11ce-bfc1-08002be10318}", 0x200 | 0x100
    try:
        cm, n, node = ctypes.WinDLL("cfgmgr32"), wintypes.ULONG(), wintypes.DWORD()
        cm.CM_Get_Device_ID_List_SizeW(ctypes.byref(n), display, present)
        names = ctypes.create_unicode_buffer(n.value)
        cm.CM_Get_Device_ID_ListW(display, names, n, present)
        cards = [x for x in names[:n.value].split("\0") if "VEN_10DE" in x.upper()]
        if len(cards) != 1 or cm.CM_Locate_DevNodeW(ctypes.byref(node), cards[0], 0):
            return None
        key, data, size, kind = Key((ctypes.c_ubyte * 16)(*uuid.UUID("a45c254e-df1c-4efd-8020-67d146a850e0").bytes_le), 32), (ctypes.c_ubyte * 256)(), wintypes.ULONG(256), wintypes.ULONG()     # DEVPKEY_Device_PowerData
        if cm.CM_Get_DevNode_PropertyW(node, ctypes.byref(key), ctypes.byref(kind), data, ctypes.byref(size), 0):
            return None
        state = int.from_bytes(bytes(data[4:8]), "little")                    # CM_POWER_DATA.PD_MostRecentPowerState
        return state if state in (1, 2, 3, 4) else None
    except OSError:
        return None


def card_reading(line, t, power):
    """A line that cannot be read means "switched off" only if Windows says D3. Otherwise it is no reading."""
    c, signs = card_line(line)
    return Reading("card", t, c, signs, asleep=c is None and not signs and power == 4)


def card_line(line):
    """(degrees, signs that are on). Anything that is not whole gives (None, ())."""
    v = [x.strip() for x in line.split(",")]
    if len(v) != 3 or not re.fullmatch(r"\d+(\.\d+)?", v[0]) or any(x not in ("Active", "Not Active") for x in v[1:]):
        return None, ()
    return float(v[0]), tuple(n for n, x in zip(CARD_SIGNS, v[1:]) if x == "Active")


class _Value(ctypes.Structure):
    _fields_ = [("status", wintypes.DWORD), ("_", wintypes.DWORD), ("double", ctypes.c_double)]


class _Open:
    simulated = False

    def __enter__(self):
        return self.open()

    def __exit__(self, *a):
        self.close()


class Zone(_Open):
    name = "zone"

    def __init__(self, zone=ZONE):
        self.zone, self.pdh, self.query = zone, None, None

    def open(self):
        self.pdh, self.query, self.counter = ctypes.WinDLL("pdh"), ctypes.c_void_p(), ctypes.c_void_p()
        for what, r in (("query", self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(self.query))), ("counter", self.pdh.PdhAddEnglishCounterW(self.query, COUNTER.format(self.zone), 0, ctypes.byref(self.counter)))):
            if r:
                raise OSError(f"{what} {self.zone}: {r & 0xFFFFFFFF:#x}")
        return self

    def read(self):
        v = _Value()
        ok = self.pdh.PdhCollectQueryData(self.query) == 0 and self.pdh.PdhGetFormattedCounterValue(self.counter, 0x200, None, ctypes.byref(v)) == 0 and v.status in (0, 1)
        return Reading(self.name, time.monotonic(), celsius(v.double) if ok else None)

    def close(self):
        if self.query:
            self.pdh.PdhCloseQuery(self.query)
            self.query = None


class Card(_Open):
    """One `nvidia-smi` that prints a line every second. `read` gives the newest line with the time at which it came."""
    name = "card"

    def open(self):
        self.last = None
        self.process = subprocess.Popen(["nvidia-smi", f"--query-gpu={CARD_QUERY}", "--format=csv,noheader,nounits", "-l", "1"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
        threading.Thread(target=self._lines, daemon=True).start()
        return self

    def _lines(self):
        for line in self.process.stdout:
            readable = card_line(line)[0] is not None
            self.last = card_reading(line, time.monotonic(), None if readable else card_power())

    def read(self):
        return self.last

    def close(self):
        self.process.terminate()
        self.process.wait(5)


def _zones():
    out = subprocess.run(["typeperf", "-qx", "Thermal Zone Information"], capture_output=True, text=True, timeout=30).stdout
    return sorted(set(re.findall(r"\\Thermal Zone Information\((.+)\)\\Temperature", out)))


def computer():
    """What the identification of the sensor rests on, read again: model, firmware, its table, the zones, the card."""
    import winreg
    out = {}
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS") as k:
        out["model"], out["bios"] = (winreg.QueryValueEx(k, n)[0].strip() for n in ("SystemProductName", "BIOSVersion"))
    try:
        path = r"HARDWARE\ACPI\DSDT"
        while True:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                if winreg.QueryInfoKey(k)[1]:
                    out["dsdt_sha256"] = hashlib.sha256(winreg.QueryValueEx(k, "00000000")[0]).hexdigest()
                    break
                path += "\\" + winreg.EnumKey(k, 0)
    except OSError:
        out["dsdt_sha256"] = None
    out["zones"] = _zones()
    try:
        out["card"] = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=30).stdout.strip() or None
    except OSError:
        out["card"] = None
    return out


def differences(expected, found):
    return [f"{k}: {found.get(k)!r} instead of {v!r}" for k, v in expected.items() if found.get(k) != v]


def observe(seconds, period=1.0):
    """[(seconds since the start, zone, card, signs)]. Reads and stops nothing."""
    rows = []
    with Zone() as z, Card() as c:
        t = time.monotonic()
        while time.monotonic() - t < seconds:
            a, b = z.read(), c.read()
            rows.append((round(time.monotonic() - t, 2), a.celsius, b and b.celsius, (["asleep"] if b.asleep else list(b.throttled)) if b else []))
            time.sleep(period)
    return rows


if __name__ == "__main__":
    rows = observe(float(sys.argv[1]))
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump({"computer": computer(), "columns": ["seconds", "zone_c", "card_c", "signs"], "rows": rows}, f, indent=0)
    z = [r[1] for r in rows if r[1] is not None]
    print(len(rows), "rows; zone", min(z), "to", max(z))
