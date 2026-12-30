"""Execution guard `s8b-run-guard-4` for P01, P02, P03 version 2 and P04 on r7.3. Loaded by Python at start (PYTHONPATH). Changes no project file.

It is guard 3 of the r7.1 runs with another table and nothing else changed. It first runs the offline guard (`offline_guard.py`, an unchanged copy, checked
by hash), so rerankers, encoders, other generators and outside connections stay blocked. It then opens one way only: complete HTTP requests to the
local Ollama that are on the list below. A request is held until it is complete, and nothing of a request that is not on the list is sent.

    GET  /api/version, /api/tags, /api/ps
    POST /api/show      for the approved model
    POST /api/generate  the runner's empty load of the approved model, at the context of the run named in RUN_GUARD_RUN, once for each run
    POST /api/generate  the runner's unload of the approved model, always
    POST /api/chat      the approved request of the run named in RUN_GUARD_RUN, byte for byte, once

Without RUN_GUARD_RUN nothing can be loaded or generated. A run needs the request of the run before it to have been sent, and no file `STOP`.
"Once" is a file that is made before the request leaves and is never removed. No earlier request is in the table. Other programs that may start: the runner's own readings.
"""
import hashlib, json, os, re, socket, subprocess, sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_USED = os.environ.get("RUN_GUARD_STATE") or os.path.join(_HERE, "used")
_PORT = int(os.environ.get("RUN_GUARD_PORT") or 11434)          # another port is for the rehearsal; 11434 is then blocked
_OFFLINE_SHA = "de3c263f00780b06898da315c02dbf54b2c04e592951b20aeccc4dd258f4e87e"
VERSION, MODEL = "s8b-run-guard-4", "qwen3:4b-instruct"
# run id: (context, length and SHA-256 of the exact bytes of the request), in the approved order
RUNS = {
    "4B-R73-P01": (4096, 5448, "223eeb92c85d0be48901af7c7b762385328c7d6eac83215dd2038c8412a647e1"),
    "4B-R73-P02": (4096, 6925, "f08546b75f1c646c941fdf2903e5d6d4542fd159e932b9a68fe6f2798a8eb006"),
    "4B-R73-P03": (4096, 8102, "db1210b1b98e0b0efadc5b55f4cfd39f98fe4a30ed2f7d21ec6667b5bd30a1c0"),
    "4B-R73-P04": (4096, 4942, "169c7dc8d1b9e34472137551ab754a0544ea1339c4a0330e34d3e7f443e7691e")}
RUN = os.environ.get("RUN_GUARD_RUN")
LOAD = {"model": MODEL, "prompt": "", "keep_alive": "30m", "options": {"num_ctx": RUNS[RUN][0]}} if RUN in RUNS else None
UNLOAD = {"model": MODEL, "keep_alive": 0}
READS = ("/api/version", "/api/tags", "/api/ps")
PROGRAMS = (r"ollama ps", r"nvidia-smi --query-gpu=[\w.,]+ --format=csv,noheader(,nounits)?( -lms? \d+| -l \d+)?", r"tasklist /FO CSV /NH", r"typeperf .*")

_real_connect, _real_send, _real_sendall = socket.socket.connect, socket.socket.send, socket.socket.sendall
_src = open(os.path.join(_HERE, "offline_guard.py"), "rb").read()
if hashlib.sha256(_src).hexdigest() != _OFFLINE_SHA:
    sys.exit("run guard: the offline guard is not the approved one")
exec(compile(_src, "offline_guard.py", "exec"), globals())
_offline_connect = socket.socket.connect
_open = {}                                                       # socket -> bytes held back


def decide(method, path, raw):
    """(allowed, what it is). Pure."""
    if method == "GET":
        return path in READS and not raw, "read"
    try:
        body = json.loads(raw)
    except ValueError:
        return False, "unreadable body"
    if method != "POST":
        return False, "method"
    if path == "/api/show":
        return body == {"model": MODEL}, "show"
    if path == "/api/generate":
        return (True, "unload") if body == UNLOAD else (LOAD is not None and body == LOAD, "load")
    if path == "/api/chat":
        return RUN in RUNS and (len(raw), hashlib.sha256(raw).hexdigest()) == RUNS[RUN][1:], "chat"
    return False, "path"


def _turn():
    """Why this run may not go on, or None."""
    if os.path.exists(os.path.join(_USED, "STOP")):
        return "the series was stopped"
    before = list(RUNS)[:list(RUNS).index(RUN)][-1:]
    return next((f"{r} has not been sent" for r in before if not os.path.exists(os.path.join(_USED, r + ".chat"))), None)


def _once(what):
    os.makedirs(_USED, exist_ok=True)
    try:
        with open(os.path.join(_USED, what), "x") as f:
            f.write(time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        return True
    except FileExistsError:
        return False


def _request(sock, data):
    buf = _open[sock] = _open[sock] + bytes(data)
    head, sep, rest = buf.partition(b"\r\n\r\n")
    if not sep:
        return
    first, *lines = head.decode("latin-1").split("\r\n")
    h = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in lines)}
    method, path, _ = first.split(" ")
    size = int(h.get("content-length") or 0)
    if "transfer-encoding" not in h and len(rest) < size:
        return
    ok, what = decide(method, path, rest)
    ok = ok and "transfer-encoding" not in h and len(rest) == size
    if ok and what in ("load", "chat"):
        why = _turn() or (None if _once(f"{RUN}.{what}") else what + " a second time")
        ok, what = (False, why) if why else (True, f"{what} {RUN}")
    if what != "read" or not ok:
        _say(f"{'allowed' if ok else 'BLOCKED'} {method} {path} ({what})")
    if not ok:
        raise OSError(f"run guard: {method} {path} is not approved ({what})")
    _open[sock] = b""
    _real_sendall(sock, buf)


def _connect2(self, addr):
    if isinstance(addr, tuple) and addr[1] == _PORT and addr[0] in ("127.0.0.1", "localhost", "::1"):
        _open[self] = b""
        return _real_connect(self, addr)
    return _offline_connect(self, addr)


def _sendall2(self, data, *a):
    return _request(self, data) if self in _open else _real_sendall(self, data, *a)


def _send2(self, data, *a):
    if self in _open:
        _request(self, data)
        return len(data)
    return _real_send(self, data, *a)


socket.socket.connect, socket.socket.sendall, socket.socket.send = _connect2, _sendall2, _send2
_popen = subprocess.Popen.__init__


def _start(self, args, *a, **k):
    line = args if isinstance(args, str) else " ".join(map(str, args))
    if not any(re.fullmatch(p, line) for p in PROGRAMS):
        _say(f"BLOCKED program {line[:200]}")
        raise OSError("run guard: this program may not be started")
    return _popen(self, args, *a, **k)


subprocess.Popen.__init__ = _start
