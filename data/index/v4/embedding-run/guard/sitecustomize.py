"""Guard of the three-text run (S9). Allows one load of the pinned encoder and one encoding of each approved text; refuses everything
else: another model, another text, a text twice, Ollama and every outside connection. Each decision is logged to GUARD_LOG."""
import builtins, hashlib, json, os, pathlib, socket, sys, time

HERE = pathlib.Path(__file__).resolve().parents[1]
OK = json.loads((HERE / "approval.json").read_text(encoding="utf-8"))
_left = {t["text_sha256"] for t in OK["texts"]}
_real, _done, _loads = builtins.__import__, set(), []


def _say(what):
    with open(os.environ["GUARD_LOG"], "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {what}\n")


def _refuse(what):
    _say("REFUSED " + what)
    raise RuntimeError("guard: " + what)


def _wrap_encoder(cls):
    init, encode = cls.__init__, cls.encode

    def new(self, *a, **k):
        name = str(a[0] if a else k.get("model_name_or_path"))
        if _loads or not name.replace("\\", "/").endswith("models--BAAI--bge-m3/snapshots/" + OK["model"]["revision"]):
            _refuse(f"load of {name}")
        _loads.append(name)
        _say("allowed load of the pinned encoder")
        init(self, *a, **k)

    def enc(self, xs, *a, **k):
        xs = [xs] if isinstance(xs, str) else list(xs)
        hs = [hashlib.sha256(x.encode("utf-8")).hexdigest() for x in xs]
        if len(set(hs)) != len(hs) or not set(hs) <= _left:
            _refuse(f"encoding of a text that is not approved, or a second time: {hs}")
        _left.difference_update(hs)
        _say(f"allowed encoding of {hs}")
        return encode(self, xs, *a, **k)
    cls.__init__, cls.encode = new, enc
    for other in ("encode_query", "encode_document", "encode_multi_process", "start_multi_process_pool"):
        if hasattr(cls, other):
            setattr(cls, other, lambda *a, _o=other, **k: _refuse(_o))


def _imp(name, g=None, l=None, fromlist=(), level=0):
    m = _real(name, g, l, fromlist, level)
    for cls in fromlist or ():
        if cls in _done:
            continue
        if cls in ("AutoModelForSequenceClassification", "AutoModelForCausalLM"):
            _done.add(cls)
            getattr(m, cls).from_pretrained = lambda *a, _c=cls, **k: _refuse(f"{_c}.from_pretrained")
        elif cls == "CrossEncoder" and isinstance(getattr(m, cls, None), type):
            _done.add(cls)
            getattr(m, cls).__init__ = lambda *a, **k: _refuse("CrossEncoder")
        elif cls == "SentenceTransformer" and isinstance(getattr(m, cls, None), type):
            _done.add(cls)
            _wrap_encoder(getattr(m, cls))
    return m


builtins.__import__ = _imp
_connect = socket.socket.connect


def _c(self, addr):
    if isinstance(addr, tuple) and (addr[1] == 11434 or addr[0] not in ("127.0.0.1", "localhost", "::1")):
        _refuse(f"connection to {addr}")
    return _connect(self, addr)


socket.socket.connect = _c


def _no_evaluation_files(event, args):
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.fsdecode(args[0]).replace("\\", "/").lower()
        if "/data/eval/" in p or "/data/backups/" in p or p.startswith(("data/eval/", "data/backups/")):
            _refuse(f"evaluation file {p}")


sys.addaudithook(_no_evaluation_files)
