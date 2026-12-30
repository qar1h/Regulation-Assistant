"""No path loads or asks a real model without the guard (`src/model_gate.py`): the libraries, the older pipeline, the baseline, the harness functions.
Invented libraries and an invented Ollama module stand in for the real ones. The real libraries are only looked at, and nothing is loaded.

    python -m tests.test_model_gate
"""
import importlib
import pathlib
import re
import subprocess
import sys
import tempfile
import textwrap
import types
from datetime import date

from src import model_gate as G
from src import operations as O
from src import thermal as H
from src import thermal2 as H2
from tests.test_thermal import Fake

ROOT = O.ROOT


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:900] + f"\n     want {want!r}"[:700]))

    def locked(f, *a, **k):
        try:
            f(*a, **k)
        except G.ModelsLocked as e:
            return "locked" if "pipeline2" in str(e) else str(e)
        return "open"
    tmp = pathlib.Path(tempfile.mkdtemp())
    policy = O.thermal_policy()

    def guard(simulated=False, p=policy):
        import itertools
        n, sources = itertools.count(), []
        for s in p.sensors:
            f = Fake(s, lambda: 50 + next(n) % 7 / 10)
            f.simulated = simulated
            sources.append(f)
        return H2.Guard(p, sources, stop_file=tmp / "STOP.json", period=.005)

    print("who is let through")
    check("nobody without a guard", locked(G.need, "encoder"), "locked")
    g = guard()
    with g:
        check("a guard that runs and is not handed over opens nothing", locked(G.need, "encoder"), "locked")
        with G.opened(g):
            check("handed over, and outside a stage: not yet", locked(G.need, "encoder"), "locked")
            with g.stage("encoder"):
                check("in its stage", locked(G.need, "encoder"), "open")
                check("... for that kind of model only", [locked(G.need, x) for x in ("reranker", "generator")], ["locked"] * 2)
        with g.stage("encoder"):
            check("afterwards it is closed again", locked(G.need, "encoder"), "locked")
    with G.opened(g), H.Guard.stage(types.SimpleNamespace(check=lambda: None, _lock=H.threading.RLock(), _told=False), "x"):
        check("a guard that has ended opens nothing", locked(G.need, "encoder"), "locked")
    g = guard(simulated=True)
    with g, G.opened(g), g.stage("encoder"):
        check("invented sensors open nothing", locked(G.need, "encoder"), "locked")
    g = guard()
    with g, G.opened(g):
        with g.stage("generator"):
            g.judge._stop("emergency", "zone", "test", 0.0)
            check("nor does a guard that has stopped", locked(G.need, "generator"), "locked")
    (tmp / "STOP.json").unlink(missing_ok=True)

    print("where the lock sits: libraries that load a model, and modules that speak to Ollama")
    lib = tmp / "lib"
    lib.mkdir()
    (lib / "sentence_transformers.py").write_text("class SentenceTransformer:\n    def __init__(self, *a, **k): self.loaded = a\nclass CrossEncoder(SentenceTransformer): pass\n", encoding="utf-8")
    auto = lib / "transformers/models/auto"
    auto.mkdir(parents=True)
    for d in (auto, auto.parent):
        (d / "__init__.py").write_text("", encoding="utf-8")
    (lib / "transformers/__init__.py").write_text("from transformers.models.auto.modeling_auto import *\n", encoding="utf-8")
    (auto / "modeling_auto.py").write_text("class _Auto:\n    @classmethod\n    def from_pretrained(cls, *a, **k): return cls.__name__\nclass AutoModelForSequenceClassification(_Auto): pass\nclass AutoModelForCausalLM(_Auto): pass\nclass AutoTokenizer(_Auto): pass\n", encoding="utf-8")
    script = tmp / "libs.py"
    script.write_text(textwrap.dedent("""
        import sys
        sys.path[:0] = [sys.argv[1], sys.argv[2]]
        import src
        from sentence_transformers import SentenceTransformer, CrossEncoder
        import transformers as T
        def t(f):
            try: f(); return 'open'
            except Exception as e: return type(e).__name__
        print(t(lambda: SentenceTransformer('m')), t(lambda: CrossEncoder('m')), t(lambda: T.AutoModelForSequenceClassification.from_pretrained('m')), t(lambda: T.AutoModelForCausalLM.from_pretrained('m')), t(lambda: T.AutoTokenizer.from_pretrained('m')))
    """), encoding="utf-8")
    r = subprocess.run([sys.executable, "-S", str(script), str(lib), str(ROOT)], capture_output=True, text=True, cwd=tmp)
    check("importing any part of `src` is enough to lock the libraries; a tokenizer is no model", r.stdout.split() or r.stderr[-400:], ["ModelsLocked"] * 4 + ["open"])
    script.write_text(script.read_text(encoding="utf-8").replace("import src\n", "").replace("import transformers as T\n", "import transformers as T\nimport src\n"), encoding="utf-8")
    r = subprocess.run([sys.executable, "-S", str(script), str(lib), str(ROOT)], capture_output=True, text=True, cwd=tmp)
    check("also when the library was there first", r.stdout.split() or r.stderr[-400:], ["ModelsLocked"] * 4 + ["open"])

    r = subprocess.run([sys.executable, "-c", "import src, importlib as i\nfor m, c, f in (('transformers.models.auto.modeling_auto', 'AutoModelForSequenceClassification', 'from_pretrained'), ('transformers.models.auto.modeling_auto', 'AutoModelForCausalLM', 'from_pretrained'), ('sentence_transformers', 'SentenceTransformer', None)):\n"
                        "    x = getattr(i.import_module(m), c)\n    try: (getattr(x, f) if f else x)('no-such-model')\n    except Exception as e: print(type(e).__name__)"], capture_output=True, text=True, cwd=ROOT)
    check("the real libraries of this environment, asked for a model that does not exist", r.stdout.split() or r.stderr[-400:], ["ModelsLocked"] * 3)
    talks = [p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*.py") if re.search(r"/api/(?:chat|generate|embed)", p.read_text(encoding="utf-8")) and p.name != "model_gate.py"]
    loads = [p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*.py") if re.search(r"(?:SentenceTransformer\(|CrossEncoder\(|AutoModel\w*\.from_pretrained)", p.read_text(encoding="utf-8")) and p.name != "model_gate.py"]
    check("one file speaks to Ollama", talks, ["src/generate/benchmark_generation.py"])
    check("the files that load a model are the known ones", sorted(loads), ["src/baseline/naive_rag.py", "src/baseline/naive_rag_live.py", "src/index/embed.py", "src/retrieve/benchmark_pipeline.py", "src/retrieve/benchmark_rerank.py", "src/retrieve/rerank_model.py", "src/retrieve/session.py"])
    others = [f for f in loads for m in re.findall(r"^\s*(?:from|import) (torch|onnxruntime|llama_cpp|vllm|ctranslate2)\b.*(?:load|LLM|InferenceSession)", (ROOT / f).read_text(encoding="utf-8"), re.M)]
    check("no other library loads one", others, [])
    BG = importlib.import_module(talks[0][:-3].replace("/", "."))
    check("its load and its request are locked, as they are used by every runner and by the runtime", [locked(BG.load, 4096), locked(BG.chat, [], 4096)], ["locked"] * 2)
    check("unloading is never locked", locked(BG.unload), "open")
    was, BG.OLLAMA = BG.OLLAMA, "http://127.0.0.1:9"
    try:
        BG.load(4096)
        x = None
    except G.ModelsLocked:
        x = "locked"
    except Exception as e:
        x = "tried"
    BG.OLLAMA = was
    check("a test server on another port is no model", x, "tried")

    print("the older ways in")
    from src import pipeline as P1
    from src.generate import component as C1
    from src.generate import runtime as RT
    from src.index import embed as E
    p = P1.Pipeline.load("final", RT.Simulated([]), trace_folder=None)
    r = p.ask("What relaxation of the minimum holding period applied to NBFC securitisation on 15 September 2019?", reference_date=date(2026, 9, 12))
    st = {s["stage"]: s for s in r["trace"]["stages"]}
    check("`src/pipeline.py` with the real encoder: it fails before the model is loaded, and says nothing about the circulars",
          (r["outcome"], r["says_something_about_the_circulars"], "ModelsLocked" in st["retrieval"]["error"], p.parts.retriever.encoder._embedder, p.session.scorer), ("runtime_failure", False, True, None, None))
    try:
        p.session.load_reranker()
        x = "loaded"
    except G.ModelsLocked:
        x = "locked"
    except RuntimeError as e:                                   # the offline guard of the tests sits deeper and may answer first
        x = "blocked by the test guard" if "guard:" in str(e) else str(e)
    check("... its reranker too (in this test the offline guard replaces the function; the lock on the real one is shown above)", x in ("locked", "blocked by the test guard"))
    p.parts.retriever.dense.client.close()
    check("the encoder of the index", locked(E.Embedder, E.EmbeddingConfig.local()), "locked")
    from src.baseline import naive_rag as B
    check("the baseline too, whose files are unchanged", locked(B.search, "x"), "locked")
    check("the older component names no guard, and the lock below it holds", ("guard" in pathlib.Path(C1.__file__).read_text(encoding="utf-8").lower().replace("range_guard", ""), True), (False, True))

    print("the lock itself")
    text = (ROOT / "src/model_gate.py").read_text(encoding="utf-8")
    check("it imports nothing of the project, so the baseline learns nothing from it", re.findall(r"^\s*(?:from|import) (?:src|\.)", text, re.M), [])
    check("nothing in `src` opens it except the guarded pipeline", [p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*.py") if "opened(" in p.read_text(encoding="utf-8") and p.name != "model_gate.py"], ["src/pipeline2.py"])
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
