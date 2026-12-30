"""Execution guard `s8b-run-guard-2` for the nine runs of approval B. Loaded by Python at start (PYTHONPATH). Changes no project file.

It is the guard of the pilot with a table in place of one request. It first runs the offline guard (`offline_guard.py`, an unchanged copy, checked
by hash), so rerankers, encoders, other generators and outside connections stay blocked. It then opens one way only: complete HTTP requests to the
local Ollama that are on the list below. A request is held until it is complete, and nothing of a request that is not on the list is sent.

    GET  /api/version, /api/tags, /api/ps
    POST /api/show      for the approved model
    POST /api/generate  the runner's empty load of the approved model, at the context of the run named in RUN_GUARD_RUN, once for each run
    POST /api/generate  the runner's unload of the approved model, always
    POST /api/chat      the approved request of the run named in RUN_GUARD_RUN, byte for byte, once

Without RUN_GUARD_RUN nothing can be loaded or generated. A run needs the request of the run before it to have been sent, and no file `STOP`.
"Once" is a file that is made before the request leaves and is never removed. B09 is not in the table. Other programs that may start: the runner's own readings.
"""
import hashlib, json, os, re, socket, subprocess, sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_USED = os.environ.get("RUN_GUARD_STATE") or os.path.join(_HERE, "used")
_PORT = int(os.environ.get("RUN_GUARD_PORT") or 11434)          # another port is for the rehearsal; 11434 is then blocked
_OFFLINE_SHA = "de3c263f00780b06898da315c02dbf54b2c04e592951b20aeccc4dd258f4e87e"
VERSION, MODEL = "s8b-run-guard-2", "qwen3:4b-instruct"
# run id: (context, length and SHA-256 of the exact bytes of the request), in the approved order
RUNS = {
    "4B-R6-N01": (4096, 5679, "06effc1c0cad3fd9518273478bf80b2a98a7ed9a0951a4a95d55bc3d74ecdd91"),
    "4B-R6-N02": (4096, 4884, "5289525c3cfdc69127d673462f248443ffe379bca4ada2e447f8bb335ea571f6"),
    "4B-R6-N03": (4096, 5202, "dabf793c49031255086a9a14a4a621b19dd4d5025e427d39770a64cc37c30bd6"),
    "4B-R6-N04": (4096, 6032, "017cfb3c1dd3a3ec60271785480cae70e7b12e61b4003302ca7d66731ede122d"),
    "4B-R6-N05": (4096, 5392, "06e7af1abe19292aa3c3ab2ad200049b955e69d4c2aae9cda0c39fbeeecb5819"),
    "4B-R6-N06": (4096, 5854, "f4c0af1bc9211b0e86a241445b409d9e3bf2cb9bbbd8abc0d9f6282ff556a9b7"),
    "4B-R6-N07": (4096, 5322, "4ec5919029e801e742cbaea6785c8652dd5fed492b195c360dac7527663c198a"),
    "4B-R6-N08": (4096, 5163, "1abaa7967f5d8e102af8533eee18a1026878e53e1bec655c3430fd087e5a1203"),
    "4B-R6-B01": (16384, 34452, "1471cd56cef2057c8944b30b3fab7a524f4fdbb8a590871554d1bb812f2d86ff")}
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
