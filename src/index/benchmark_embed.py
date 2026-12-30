"""Benchmark bge-m3 on a sample of the searchable texts before any bulk embedding (S4).

Writes nothing under `data/`: results and sample vectors go to the directory given by `--out`
(use a scratch directory). The embedding cache is not touched.

- **Sample:** deterministic. The distinct searchable texts are split by token length (special tokens
  included) into short (<= 128), medium (129-512) and long (> 512); a fixed number is drawn from each
  with a seeded generator over the texts sorted by hash.
- **Runs:** one subprocess per batch size, so each run's peak memory is its own (Windows
  `PeakWorkingSetSize`, via `psapi`; no new dependency). Each run loads the model, encodes the three
  bins separately and saves the vectors.
- **Consistency:** every run's vectors are compared with the batch-size-1 run's.
- **Estimate:** per bin, seconds per token at a batch size, times the tokens of that bin in the full
  set of distinct texts.

    ./venv/Scripts/python.exe -m src.index.benchmark_embed --out <scratch dir>
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import pathlib
import subprocess
import sys
import time

import numpy as np

BINS = (("short", 0, 128), ("medium", 129, 512), ("long", 513, 10 ** 6))
SAMPLE = {"short": 32, "medium": 24, "long": 16}
SEED = 20261222


class _PMC(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


def memory():
    """(peak working set, peak private bytes) of this process, in MiB."""
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(pmc)
    k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    # Declared types matter: the pseudo-handle is -1, which an undeclared c_int return truncates
    # on 64-bit Windows, and the call then fails silently with zeros.
    k32.GetCurrentProcess.restype = wt.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
    psapi.GetProcessMemoryInfo.restype = wt.BOOL
    if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        raise OSError("GetProcessMemoryInfo failed")
    return pmc.PeakWorkingSetSize / 2 ** 20, pmc.PeakPagefileUsage / 2 ** 20


def sample(out):
    from src.index import build_search_entries as bse
    from src.index import embed
    entries = bse.load()
    texts = embed.distinct_texts(entries)
    hashes = sorted(texts)
    lens = dict(zip(hashes, embed.token_lengths([texts[h] for h in hashes], embed.tokenizer())))
    rng = np.random.default_rng(SEED)
    picked, full = {}, {}
    for name, lo, hi in BINS:
        pool = [h for h in hashes if lo <= lens[h] <= hi]
        full[name] = {"texts": len(pool), "tokens": int(sum(lens[h] for h in pool))}
        idx = sorted(rng.choice(len(pool), size=min(SAMPLE[name], len(pool)), replace=False))
        picked[name] = [{"hash": pool[i], "tokens": lens[pool[i]], "text": texts[pool[i]]}
                        for i in idx]
    spec = {"seed": SEED, "bins": picked, "full": full,
            "total_texts": len(hashes), "total_tokens": int(sum(lens.values()))}
    (out / "sample.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    return spec


def worker(out, batch_size, threads, bins=None, tag="run"):
    from src.index import embed
    spec = json.loads((out / "sample.json").read_text(encoding="utf-8"))
    t0 = time.perf_counter()
    config = embed.EmbeddingConfig.local()
    model = embed.Embedder(config, threads)
    import torch
    res = {"batch_size": batch_size, "threads": torch.get_num_threads(),
           "load_seconds": time.perf_counter() - t0, "bins": {}}
    res["after_load_peak_mib"] = memory()
    model.encode(["warm up"], batch_size=1)
    for name, items in spec["bins"].items():
        if bins and name not in bins:
            continue
        texts = [x["text"] for x in items]
        t = time.perf_counter()
        v = model.encode(texts, batch_size=batch_size)
        dt = time.perf_counter() - t
        toks = sum(x["tokens"] for x in items)
        if tag == "run":
            np.save(out / f"vec_bs{batch_size}_{name}.npy", v)
        res["bins"][name] = {"texts": len(texts), "tokens": toks, "seconds": dt,
                             "texts_per_second": len(texts) / dt, "tokens_per_second": toks / dt}
    ws, priv = memory()
    res.update(peak_working_set_mib=ws, peak_private_mib=priv, fingerprint=config.fingerprint,
               versions=embed.library_versions())
    (out / f"{tag}_bs{batch_size}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--batch-sizes", default="1,4,8,16")
    ap.add_argument("--threads", type=int)
    ap.add_argument("--worker", type=int)
    ap.add_argument("--bins", help="worker only: comma-separated bins, e.g. long")
    ap.add_argument("--tag", default="run", help="worker only: output name; 'mem' saves no vectors")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.worker:
        return worker(out, a.worker, a.threads, a.bins.split(",") if a.bins else None, a.tag)
    if a.report_only:
        spec = json.loads((out / "sample.json").read_text(encoding="utf-8"))
        return report(out, spec, [int(x) for x in a.batch_sizes.split(",")])
    spec = sample(out)
    print("sample:", {k: (len(v), sum(x["tokens"] for x in v)) for k, v in spec["bins"].items()},
          "full:", spec["full"])
    sizes = [int(x) for x in a.batch_sizes.split(",")]
    for bs in sizes:
        cmd = [sys.executable, "-m", "src.index.benchmark_embed", "--out", str(out), "--worker", str(bs)]
        if a.threads:
            cmd += ["--threads", str(a.threads)]
        t = time.perf_counter()
        subprocess.run(cmd, check=True)
        print(f"batch {bs}: wall {time.perf_counter() - t:.1f}s")
    report(out, spec, sizes)


def report(out, spec, sizes):
    runs = {bs: json.loads((out / f"run_bs{bs}.json").read_text()) for bs in sizes}
    ref = sizes[0]
    lines = []
    for bs, r in runs.items():
        est = sum(spec["full"][b]["tokens"] * r["bins"][b]["seconds"] / r["bins"][b]["tokens"]
                  for b in r["bins"])
        cons = []
        for b in r["bins"]:
            v = np.load(out / f"vec_bs{bs}_{b}.npy")
            w = np.load(out / f"vec_bs{ref}_{b}.npy")
            cons.append((float(np.abs(v - w).max()), float((v * w).sum(1).min())))
        r["estimate_full_seconds"] = est
        r["vs_batch_1"] = {"max_abs_diff": max(c[0] for c in cons), "min_cosine": min(c[1] for c in cons)}
        lines.append(r)
        print(f"bs={bs}: " + ", ".join(f"{b} {x['texts_per_second']:.2f} t/s {x['tokens_per_second']:.0f} tok/s"
                                       for b, x in r["bins"].items())
              + f"; peak {r['peak_working_set_mib']:.0f} MiB ws / {r['peak_private_mib']:.0f} MiB private"
              + f"; full estimate {est / 3600:.2f} h; vs bs{ref} max|d| {r['vs_batch_1']['max_abs_diff']:.2e}"
              + f" min cos {r['vs_batch_1']['min_cosine']:.8f}")
    (out / "report.json").write_text(json.dumps({"sample": {k: [(x['hash'], x['tokens']) for x in v]
                                                            for k, v in spec["bins"].items()},
                                                 "full": spec["full"], "runs": lines}, indent=2))


if __name__ == "__main__":
    main()
