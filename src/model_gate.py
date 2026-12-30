"""Real models only under a thermal guard, whatever code asks for them (`GATE_VERSION`).

    with guard, opened(guard):                 # src/pipeline2.py, and nobody else
        with guard.stage("encoder"): ...       # now, and only for this kind of model, a load or a request goes through

The older ways to a real model (`src/pipeline.py`, `component.py`, the baseline, the index builders, the benchmark runners) are frozen and know no guard.
`src/__init__.py` installs this lock, so it holds for all of them without a change to their files. It sits where every path must pass:

- the classes of `sentence_transformers` and `transformers` that load an encoder, a reranker or a language model. Tokenizers stay open;
- `load` and `chat` of any module of `src.generate` that speaks to the local Ollama. **Unloading is never locked.**

Refused is an error with a reason (`ModelsLocked`); the caller tells it as a technical failure. This module imports nothing of the project.

Limits: it is no protection against code that wants to go round it, nor for a program outside this repository that uses Ollama.
"""
import functools
import importlib.abc
import importlib.util
import sys
from contextlib import contextmanager

GATE_VERSION = "s92-model-gate-1"
LIBRARIES = {"sentence_transformers": {"SentenceTransformer": "encoder", "CrossEncoder": "reranker"}, "transformers.models.auto.modeling_auto": {"AutoModelForSequenceClassification": "reranker", "AutoModelForCausalLM": "generator"}}
PORT = ":11434"
_open = None


class ModelsLocked(RuntimeError):
    """A real model was asked for without a running guard. Nothing was loaded and nothing was sent."""


def need(kind):
    g = _open
    why = "no thermal guard is running" if g is None else "its sensors are invented" if any(getattr(s, "simulated", False) for s in g.sources) else "the thermal policy is not approved" if not g.policy.active else \
        g.trouble() or (None if g._stage == kind else f"the guard is not in the stage {kind!r}")
    if why:
        raise ModelsLocked(f"real models are locked ({kind}): {why}. The only way in is src/pipeline2.py")


@contextmanager
def opened(guard):
    global _open
    was, _open = _open, guard
    try:
        yield
    finally:
        _open = was


def _locked(kind, f, when=lambda: True):
    @functools.wraps(f)
    def g(*a, **k):
        if when():
            need(kind)
        return f(*a, **k)
    g._model_gate = kind
    return g


def _library(name, m):
    for cls, kind in LIBRARIES[name].items():
        c = getattr(m, cls, None)
        if c is None:
            continue
        if name.startswith("transformers"):
            f = c.__dict__.get("from_pretrained") or c.from_pretrained
            if not hasattr(getattr(f, "__func__", f), "_model_gate"):
                c.from_pretrained = classmethod(_locked(kind, getattr(c.from_pretrained, "__func__", c.from_pretrained)))
        elif not hasattr(c.__dict__.get("__init__"), "_model_gate"):
            c.__init__ = _locked(kind, c.__init__)


def _speaks(m):
    if isinstance(getattr(m, "OLLAMA", None), str) and callable(getattr(m, "load", None)) and callable(getattr(m, "chat", None)):
        for n in ("load", "chat"):
            setattr(m, n, _locked("generator", getattr(m, n), lambda: PORT in m.OLLAMA))


class _Loader(importlib.abc.Loader):
    def __init__(self, loader, after):
        self._loader, self._after = loader, after

    def __getattr__(self, name):
        return getattr(self._loader, name)

    def create_module(self, spec):
        return self._loader.create_module(spec)

    def exec_module(self, module):
        self._loader.exec_module(module)
        self._after(module)


class _Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name not in LIBRARIES and not name.startswith("src.generate."):
            return None
        for f in sys.meta_path:
            spec = None if isinstance(f, _Finder) else f.find_spec(name, path, target)
            if spec is not None:
                if spec.loader is not None:
                    spec.loader = _Loader(spec.loader, functools.partial(_library, name) if name in LIBRARIES else _speaks)
                return spec
        return None


def install():
    if any(isinstance(f, _Finder) for f in sys.meta_path):
        return
    sys.meta_path.insert(0, _Finder())
    for name in LIBRARIES:
        if name in sys.modules:
            _library(name, sys.modules[name])
