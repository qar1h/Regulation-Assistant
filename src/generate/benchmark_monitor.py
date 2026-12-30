"""S8-B: timestamped performance measurements during a benchmark run. Measurement only.

It decides nothing: memory floors, the paging stop and the time limit belong to the harness's own
watchdog, which reads its own sources. If a source here fails, its fields are listed under
`unavailable` with the reason and the run continues, still fully guarded.

Sources, one sample per second each, nothing installed:
- Windows counters through one `typeperf` process;
- the GPU through one `nvidia-smi` process (its load: one short call every 5 seconds);
- the Ollama processes through the Windows process API (read-only handles);
- their hard faults through Windows' process list (`NtQuerySystemInformation`, no administrator rights
  needed; the structure is only partly documented, so it was checked: reading 200 MiB of an uncached file
  raised our own count by exactly the system's total), and Windows' low-memory notice;
- Ollama's own log for layer placement and per-batch prompt timing (selected lines only, no paths).
"""
import csv
import ctypes
import os
import re
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path

INTERVAL_S = 1.0
# field -> counter. A counter that does not appear in typeperf's header is reported as unavailable.
COUNTERS = {
    "ram_available_mib": r"\Memory\Available MBytes",
    "commit_used_bytes": r"\Memory\Committed Bytes",
    "commit_limit_bytes": r"\Memory\Commit Limit",
    "pages_input_per_s": r"\Memory\Pages Input/sec",
    "page_reads_per_s": r"\Memory\Page Reads/sec",
    "pages_output_per_s": r"\Memory\Pages Output/sec",
    "page_file_usage_pct": r"\Paging File(_Total)\% Usage",
    "disk_read_bytes_per_s": r"\PhysicalDisk(_Total)\Disk Read Bytes/sec",
    "disk_write_bytes_per_s": r"\PhysicalDisk(_Total)\Disk Write Bytes/sec",
    "cpu_busy_pct": r"\Processor Information(_Total)\% Processor Time",
    "cpu_performance_pct": r"\Processor Information(_Total)\% Processor Performance",
    "cpu_performance_limit_pct": r"\Processor Information(_Total)\% Performance Limit",
    "cpu_performance_limit_flags": r"\Processor Information(_Total)\Performance Limit Flags",
    "thermal_zone_k": r"\Thermal Zone Information(*)\Temperature",
    "thermal_throttle_reasons": r"\Thermal Zone Information(*)\Throttle Reasons",
}
GPU_FIELDS = {
    "gpu_memory_mib": "memory.used", "gpu_clock_mhz": "clocks.sm",
    "gpu_power_w": "power.draw", "gpu_temperature_c": "temperature.gpu",
    "gpu_power_capped": "clocks_event_reasons.sw_power_cap",
    "gpu_thermal_slowdown_hw": "clocks_event_reasons.hw_thermal_slowdown",
    "gpu_thermal_slowdown_sw": "clocks_event_reasons.sw_thermal_slowdown",
}
# This driver answers "Unknown Error" for GPU load from its second reading on when nvidia-smi loops, so
# load is read by one short nvidia-smi call every few seconds instead.
GPU_LOAD_INTERVAL_S = 5.0
ALWAYS_UNAVAILABLE = {
    "hard_fault_backing_store": "no counter says whether a page read came from the page file or another file (needs an "
                                "administrator trace); page-file usage and disk reads are recorded instead",
}
PAGING_FIELDS = ("model_hard_faults_per_s", "low_memory_notification")
POWER_FIELDS = ("on_mains", "battery_pct")
LOG_LINES = re.compile(r"^(load_tensors: (offload|\s*\w+ model buffer|loading model)|llama_kv_cache:.*(buffer size|size =)"
                       r"|sched_reserve:.*buffer size|slot print_timing|cmn\s+init: llama threadpool|srv\s+init: init: chat template, thinking"
                       r'|time=\S+ level=INFO source=images\.go:\d+ msg="template selection")')


# ---------------------------------------------------------------- Ollama processes

class _Entry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("parent", wintypes.DWORD), ("pri", ctypes.c_long), ("flags", wintypes.DWORD), ("exe", ctypes.c_wchar * 260)]


class _Mem(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(k, ctypes.c_size_t) for k in (
        "peak_ws", "ws", "qpp", "qp", "qpnp", "qnp", "private", "peak_private")]


class _Io(ctypes.Structure):
    _fields_ = [(k, ctypes.c_ulonglong) for k in ("reads", "writes", "others", "read_bytes", "write_bytes", "other_bytes")]


def _api():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.OpenProcess.restype = wintypes.HANDLE
    for f in ("Process32FirstW", "Process32NextW"):
        getattr(k, f).argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    k.GetProcessIoCounters.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.c_void_p] * 4
    return k


def _cpu_seconds(k, h):
    t = [ctypes.c_ulonglong() for _ in range(4)]
    return (t[2].value + t[3].value) / 1e7 if k.GetProcessTimes(h, *map(ctypes.byref, t)) else None


def ollama_sample(k=None):
    """Totals over every process named *llama*: memory, CPU seconds, bytes read, page faults."""
    k = k or _api()
    snap = k.CreateToolhelp32Snapshot(2, 0)
    e, pids = _Entry(), []
    e.dwSize = ctypes.sizeof(_Entry)
    ok = k.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        if "llama" in e.exe.lower():
            pids.append(e.pid)
        ok = k.Process32NextW(snap, ctypes.byref(e))
    k.CloseHandle(snap)
    out = {"ollama_processes": 0, "ollama_working_set_mib": 0, "ollama_private_mib": 0, "ollama_cpu_s": 0.0,
           "ollama_read_mib": 0, "ollama_page_faults": 0}
    for pid in pids:
        h = k.OpenProcess(0x1000 | 0x0010, False, pid)
        if not h:
            continue
        m, io = _Mem(), _Io()
        m.cb = ctypes.sizeof(_Mem)
        if k.K32GetProcessMemoryInfo(h, ctypes.byref(m), m.cb):
            out["ollama_processes"] += 1
            out["ollama_working_set_mib"] += m.ws >> 20
            out["ollama_private_mib"] += m.private >> 20
            out["ollama_page_faults"] += m.faults
        if k.GetProcessIoCounters(h, ctypes.byref(io)):
            out["ollama_read_mib"] += io.read_bytes >> 20
        out["ollama_cpu_s"] += _cpu_seconds(k, h) or 0.0
        k.CloseHandle(h)
    return out


class _Proc(ctypes.Structure):
    """SYSTEM_PROCESS_INFORMATION, up to the memory fields."""
    _fields_ = [("next", ctypes.c_ulong), ("threads", ctypes.c_ulong), ("private_ws", ctypes.c_longlong), ("hard", ctypes.c_ulong),
                ("high_threads", ctypes.c_ulong), ("cycles", ctypes.c_ulonglong), ("created", ctypes.c_longlong), ("user", ctypes.c_longlong),
                ("kernel", ctypes.c_longlong), ("name_len", ctypes.c_ushort), ("name_max", ctypes.c_ushort), ("name", ctypes.c_void_p),
                ("priority", ctypes.c_long), ("pid", ctypes.c_void_p), ("parent", ctypes.c_void_p), ("handles", ctypes.c_ulong),
                ("session", ctypes.c_ulong), ("key", ctypes.c_size_t), ("peak_virtual", ctypes.c_size_t), ("virtual", ctypes.c_size_t),
                ("faults", ctypes.c_ulong)] + [(k, ctypes.c_size_t) for k in ("peak_ws", "ws", "qpp", "qp", "qpnp", "qnp", "pagefile", "peak_pagefile", "private")]


def processes():
    """Every process: pid, name, hard faults since it started, private memory."""
    q = ctypes.WinDLL("ntdll").NtQuerySystemInformation
    q.argtypes, q.restype = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)], ctypes.c_long
    n = ctypes.c_ulong(1 << 20)
    while True:
        buf = ctypes.create_string_buffer(n.value)
        r = q(5, buf, n.value, ctypes.byref(n)) & 0xFFFFFFFF
        if r == 0:
            break
        if r != 0xC0000004:                     # anything but "the buffer is too small"
            raise OSError(f"NtQuerySystemInformation {r:#x}")
        n.value += 1 << 16
    out, at = [], 0
    while True:
        p = _Proc.from_buffer(buf, at)
        out.append({"pid": p.pid or 0, "name": ctypes.wstring_at(p.name, p.name_len // 2) if p.name else "",
                    "hard_faults": p.hard, "private_mib": p.private >> 20})
        if not p.next:
            return out
        at += p.next


def fault_rate(before, after, seconds):
    """Hard faults per second of the processes in both readings; None when there are none."""
    old = {p["pid"]: p["hard_faults"] for p in before}
    d = [p["hard_faults"] - old[p["pid"]] for p in after if p["pid"] in old]
    return sum(d) / seconds if d and seconds > 0 else None


class LowMemory:
    """Windows' own low-memory notice."""

    def __init__(self):
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.CreateMemoryResourceNotification.restype = wintypes.HANDLE
        self.k.QueryMemoryResourceNotification.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
        self.h = self.k.CreateMemoryResourceNotification(0)

    def read(self):
        on = wintypes.BOOL()
        return bool(on.value) if self.h and self.k.QueryMemoryResourceNotification(self.h, ctypes.byref(on)) else None


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte), ("BatteryLifePercent", ctypes.c_ubyte),
                ("SystemStatusFlag", ctypes.c_ubyte), ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


def power_source(code):
    return {1: "mains", 0: "battery"}.get(code, "unknown")


def power():
    """Mains or battery, as Windows reports it. A failed reading is "unknown", never a guess."""
    s = _PowerStatus()
    if not ctypes.WinDLL("kernel32").GetSystemPowerStatus(ctypes.byref(s)):
        return {"source": "unknown", "battery_pct": None}
    return {"source": power_source(s.ACLineStatus), "battery_pct": s.BatteryLifePercent if s.BatteryLifePercent <= 100 else None}


# ---------------------------------------------------------------- parsing

def _num(s):
    s = s.strip().strip('"').strip()
    if s in ("Active", "Not Active"):
        return 1.0 if s == "Active" else 0.0
    try:
        return float(s)
    except ValueError:
        return None


def column_map(header):
    """typeperf's CSV header -> {column index: field}. The computer name is dropped."""
    out = {}
    for i, col in enumerate(header):
        name = re.sub(r"^\\\\[^\\]+", "", col)
        for f, c in COUNTERS.items():
            pat = "^" + re.escape(c).replace(r"\(\*\)", r"\([^)]*\)") + "$"
            if re.match(pat, name, re.I):
                out[i] = f
    return out


class HeaderMismatch(ValueError):
    """typeperf's header and rows have different lengths, so no column can be named (C74)."""


def summarise(rows, start, end):
    """{field: {n, min, mean, max}} of the samples taken in [start, end)."""
    vals = {}
    for r in rows:
        if start <= r["t"] < end:
            for k, v in r.items():
                if k != "t" and v is not None:
                    vals.setdefault(k, []).append(v)
    return {k: {"n": len(v), "min": round(min(v), 2), "mean": round(sum(v) / len(v), 2), "max": round(max(v), 2)}
            for k, v in vals.items()}


def server_log():
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Ollama" / "server.log"


class Monitor:
    """`with Monitor() as mon:` then `mon.mark(name)` at each phase boundary and `mon.record()` after."""

    def __init__(self, interval=INTERVAL_S):
        self.interval, self._stop = interval, False
        self.streams = {"windows": [], "gpu": [], "gpu_load": [], "ollama": [], "paging": [], "power": []}
        self.marks, self.unavailable, self._procs, self._cost = [], dict(ALWAYS_UNAVAILABLE), [], {}
        self._log = None

    def mark(self, name, t=None):
        self.marks.append((name, time.time() if t is None else t))

    def _fail(self, fields, why):
        for f in fields:
            if not self._stop:
                self.unavailable.setdefault(f, why)

    def _spawn(self, name, args, reader, fields, retries=5):
        try:
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
        except OSError as e:
            self._fail(fields, f"{name} could not start: {type(e).__name__}")
            return
        self._procs.append((name, p))

        def work():
            try:
                reader(p.stdout)
                self._fail(fields, f"{name} stopped before the run ended; earlier samples are kept")
            except HeaderMismatch:
                p.terminate()
                if retries:
                    self._spawn(name, args, reader, fields, retries - 1)
                else:
                    self._fail(fields, f"{name} kept printing a header that does not match its rows")
            except Exception as e:
                self._fail(fields, f"{name} output could not be read: {type(e).__name__}")
        threading.Thread(target=work, daemon=True).start()

    def _windows(self, lines):
        cols = None
        for row in csv.reader(lines):
            if cols is None:
                if row and row[0].startswith("(PDH-CSV"):
                    cols, width = column_map(row), len(row)
                    self._fail([f for f in COUNTERS if f not in cols.values()], "counter not offered by this Windows")
                continue
            if len(row) < 2:                # blank and closing lines
                continue
            if len(row) != width:
                # typeperf sometimes leaves one counter out of its header but not out of its rows, which
                # shifts every later label by one. Never guess: start it again.
                raise HeaderMismatch(f"{width} header columns, {len(row)} in a row")
            r = {"t": time.time()}
            for i, f in cols.items():
                v = _num(row[i])
                r[f] = v if r.get(f) is None else max(r[f], v or 0.0)       # several thermal zones: the hottest
            self.streams["windows"].append(r)

    def _gpu(self, lines):
        for line in lines:
            v = line.split(",")
            if len(v) == len(GPU_FIELDS):
                self.streams["gpu"].append({"t": time.time(), **{f: _num(x) for f, x in zip(GPU_FIELDS, v)}})

    def _gpu_load(self):
        while not self._stop:
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                                     capture_output=True, text=True, timeout=10).stdout
                self.streams["gpu_load"].append({"t": time.time(), "gpu_busy_pct": _num(out)})
            except Exception as e:
                self._fail(["gpu_busy_pct"], f"some GPU load readings failed: {type(e).__name__}")
            end = time.time() + GPU_LOAD_INTERVAL_S
            while time.time() < end and not self._stop:
                time.sleep(0.2)

    def _ollama(self):
        try:
            k = _api()
            while not self._stop:
                self.streams["ollama"].append({"t": time.time(), **ollama_sample(k)})
                self._cost["process_sampler_cpu_s"] = round(time.thread_time(), 2)
                time.sleep(self.interval)
        except Exception as e:
            self._fail(["ollama_*"], f"process readings failed: {type(e).__name__}")

    def _paging(self):
        try:
            low, old = LowMemory(), None
            while not self._stop:
                now, t = [p for p in processes() if "llama" in p["name"].lower()], time.time()
                self.streams["paging"].append({"t": t, "model_hard_faults_per_s": fault_rate(old[1], now, t - old[0]) if old else None,
                                               "low_memory_notification": low.read()})
                old = (t, now)
                self._cost["paging_sampler_cpu_s"] = round(time.thread_time(), 2)
                time.sleep(self.interval)
        except Exception as e:
            self._fail(PAGING_FIELDS, f"paging readings failed: {type(e).__name__}")

    def _power(self):
        try:
            while not self._stop:
                p = power()
                self.streams["power"].append({"t": time.time(), "on_mains": {"mains": 1, "battery": 0}.get(p["source"]), "battery_pct": p["battery_pct"]})
                time.sleep(self.interval)
        except Exception as e:
            self._fail(POWER_FIELDS, f"power readings failed: {type(e).__name__}")

    def __enter__(self):
        self.t0 = time.time()
        try:
            self._log = server_log().stat().st_size
        except OSError:
            pass
        s = str(max(1, int(self.interval)))
        self._spawn("typeperf", ["typeperf", *COUNTERS.values(), "-si", s], self._windows, COUNTERS)
        self._spawn("nvidia-smi", ["nvidia-smi", "--query-gpu=" + ",".join(GPU_FIELDS.values()),
                                   "--format=csv,noheader,nounits", "-l", s], self._gpu, GPU_FIELDS)
        threading.Thread(target=self._ollama, daemon=True).start()
        threading.Thread(target=self._gpu_load, daemon=True).start()
        threading.Thread(target=self._paging, daemon=True).start()
        threading.Thread(target=self._power, daemon=True).start()
        return self

    def __exit__(self, *a):
        self._stop, self.t1 = True, time.time()
        for name, p in self._procs:
            try:
                self._cost[name + "_cpu_s"] = round(_cpu_seconds(_api(), int(p._handle)) or 0.0, 2)
            except Exception:
                self._cost[name + "_cpu_s"] = None
            p.terminate()

    def log_lines(self):
        """Placement and timing lines Ollama logged since the monitor started, or the reason there are none."""
        try:
            f = server_log()
            if self._log is None or f.stat().st_size < self._log:
                return {"unavailable": "Ollama's log is missing or was rotated during the run"}
            with open(f, "rb") as h:
                h.seek(self._log)
                text = h.read().decode("utf-8", "replace")
        except OSError as e:
            return {"unavailable": f"Ollama's log could not be read: {type(e).__name__}"}
        return {"lines": [x.rstrip() for x in text.splitlines() if LOG_LINES.match(x)],
                "mmap_disabled": "disabling mmap" in text}

    def _empty_fields(self):
        """A field that never had a value is unavailable, not zero and not missing without a word."""
        for s, fields in (("windows", COUNTERS), ("gpu", GPU_FIELDS), ("gpu_load", ("gpu_busy_pct",)), ("paging", PAGING_FIELDS), ("power", POWER_FIELDS)):
            for f in fields:
                if not any(r.get(f) is not None for r in self.streams[s]):
                    self.unavailable.setdefault(f, "the source gave no numeric value")
        if not self.streams["ollama"]:
            self.unavailable.setdefault("ollama_*", "no process reading was taken")

    def record(self):
        self._empty_fields()
        marks = self.marks + [("end", self.t1)]
        phases = [{"phase": n, "start": round(t, 2), "seconds": round(e - t, 2),
                   **{s: summarise(rows, t, e) for s, rows in self.streams.items()}}
                  for (n, t), (_, e) in zip(marks, marks[1:])]
        nominal = None
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                nominal = winreg.QueryValueEx(key, "~MHz")[0]
        except OSError:
            self.unavailable["cpu_nominal_mhz"] = "not in the registry"
        return {"interval_s": self.interval, "gpu_load_interval_s": GPU_LOAD_INTERVAL_S, "cpu_nominal_mhz": nominal,
                "cpu_frequency": "effective MHz = cpu_performance_pct / 100 x cpu_nominal_mhz, averaged over all cores",
                "samples": {k: len(v) for k, v in self.streams.items()}, "unavailable": self.unavailable,
                "monitoring_cost": {**self._cost, "wall_s": round(self.t1 - self.t0, 1)},
                "phases": phases, "ollama_log": self.log_lines()}
