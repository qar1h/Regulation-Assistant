"""Execution guard for the one approved run 4B-R6-B09. Loaded by Python at start (PYTHONPATH). Changes no project file.

It first runs the offline guard (`offline_guard.py`, an unchanged copy, checked by hash), so rerankers, encoders, other generators and
outside connections stay blocked. It then opens one way only: complete HTTP requests to the local Ollama that are on the list below.
A request is held until it is complete, and nothing of a request that is not on the list is sent.

    GET  /api/version, /api/tags, /api/ps
    POST /api/show      for the approved model
    POST /api/generate  the runner's empty load of the approved model at 4,096 tokens, once
    POST /api/generate  the runner's unload of the approved model, always
    POST /api/chat      the approved B09 request, by the hash of its body, once

"Once" is a file that is made before the request leaves and is never removed. Other programs that may start: the runner's own readings.
"""
import hashlib, json, os, re, socket, subprocess, sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_USED = os.environ.get("RUN_GUARD_STATE") or os.path.join(_HERE, "used")
_PORT = int(os.environ.get("RUN_GUARD_PORT") or 11434)          # another port is for the rehearsal; 11434 is then blocked
_OFFLINE_SHA = "de3c263f00780b06898da315c02dbf54b2c04e592951b20aeccc4dd258f4e87e"
MODEL, CONTEXT = "qwen3:4b-instruct", 4096
BODY_SHA = "bb063b6f86801859b9d937de3dadfc11f98f628cf5bb7a7fc0fb90f60153ac2d"
LOAD = {"model": MODEL, "prompt": "", "keep_alive": "30m", "options": {"num_ctx": CONTEXT}}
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
        return (True, "unload") if body == UNLOAD else (body == LOAD, "load")
    if path == "/api/chat":
        return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest() == BODY_SHA, "chat"
    return False, "path"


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
    if ok and what in ("load", "chat") and not _once(what):
        ok, what = False, what + " a second time"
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
