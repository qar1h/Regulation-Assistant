"""Test guard: blocks the reranker, Ollama and outside connections; logs encoder loads and queries."""
import builtins, os, socket, sys, time
_LOG, _real, _done = os.environ.get("GUARD_LOG"), builtins.__import__, set()
def _say(what):
    if _LOG:
        with open(_LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {os.environ.get('GUARD_SUITE')} | {what}\n")
def _imp(name, g=None, l=None, fromlist=(), level=0):
    m = _real(name, g, l, fromlist, level)
    for cls in ("AutoModelForSequenceClassification", "AutoModelForCausalLM"):
        if fromlist and cls in fromlist and cls not in _done:
            _done.add(cls)
            def no(*a, _c=cls, **k):
                _say(f"BLOCKED {_c}.from_pretrained {a[:1]}")
                raise RuntimeError("guard: no generator or reranker may be loaded")
            getattr(m, cls).from_pretrained = no
    for cls in ("SentenceTransformer", "CrossEncoder"):
        if fromlist and cls in fromlist and cls not in _done:
            _done.add(cls)
            c = getattr(m, cls); init = c.__init__
            def new(self, *a, _c=cls, _i=init, **k):
                _say(f"{'BLOCKED'} {_c} {os.path.basename(os.path.dirname(os.path.dirname(str(a[0] if a else k.get('model_name_or_path')))))}")
                if True:
                    raise RuntimeError("guard: no reranker may be loaded")
                return _i(self, *a, **k)
            c.__init__ = new
    return m
builtins.__import__ = _imp
_connect = socket.socket.connect
def _c(self, addr):
    if isinstance(addr, tuple) and (addr[1] == 11434 or addr[0] not in ("127.0.0.1", "localhost", "::1")):
        _say(f"BLOCKED connection {addr}")
        raise OSError("guard: no connection")
    return _connect(self, addr)
socket.socket.connect = _c
