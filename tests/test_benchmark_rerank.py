"""S6 investigation: checks for the isolated reranker benchmark harness (`src/retrieve/benchmark_rerank.py`).

What is shown:

- the model is the pinned revision from the local cache, safetensors only, with the recorded
  weights and tokenizer hashes; nothing is downloaded
- pair lengths come from the reranker's own tokenizer, include the special tokens, and are never
  truncated
- the scorer refuses a pair longer than its limit instead of cutting it, refuses a limit beyond
  the position embeddings, returns raw logits, and repeats them exactly at batch size 1
- the score-reuse counts keep every segment's occurrences, separate fused from forced groups,
  and count a segment that reuses a search
- the proposed cache key changes with any scoring input, and the model fingerprint with any
  model setting
- the sample is deterministic and respects its length bins
- the harness reads no gold file and nothing in retrieval imports it

    ./venv/Scripts/python.exe -m tests.test_benchmark_rerank
"""
import ast
import pathlib
import sys

import numpy as np

sys.path.insert(0, ".")
from src.retrieve import benchmark_rerank as B                             # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _synthetic_result():
    pool_a = [{"text_hash": "h1", "origin": "fused"}, {"text_hash": "h2", "origin": "fused"},
              {"text_hash": "h3", "origin": "forced"}]
    pool_b = [{"text_hash": "h1", "origin": "fused"}, {"text_hash": "h4", "origin": "fused"}]
    return {"endpoints": [
        {"role": "compare_from", "segments": [
            {"search_key": "A"}, {"search_key": "B"}, {"search_key": None}]},
        {"role": "compare_to", "segments": [{"search_key": "A"}]}],
        "searches": {"A": {"pool": pool_a, "named_overflow": ["x", "y"], "fused_overflow": 3},
                     "B": {"pool": pool_b, "named_overflow": [], "fused_overflow": 1}}}


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    print("pinned model in the local cache")
    path = B.local_reranker(check_weights=False)
    check("snapshot is the pinned revision", path.name, B.REVISION)
    check("every required file is present", all((path / f).exists() for f in B.REQUIRED_FILES))
    check("only safetensors weights", (path / "pytorch_model.bin").exists(), False)
    check("weights blob is the recorded LFS SHA-256",
          pathlib.Path(__import__("os").path.realpath(path / B.WEIGHTS_FILE)).name, B.WEIGHTS_SHA256)

    print("lengths from the reranker's tokenizer, never truncated")
    tok = B.load_tokenizer(path)
    check("fast tokenizer", tok.is_fast)
    q, p = "What is the limit?", "The limit is 50 per cent."
    nq = len(tok(q, add_special_tokens=False)["input_ids"])
    nps = len(tok(p, add_special_tokens=False)["input_ids"])
    check("a pair carries 4 special tokens (<s> q </s></s> p </s>)",
          len(B.pair_ids(tok, q, p)) - nq - nps, 4)
    long_p = " ".join(["The regulated entity shall maintain records of every transaction."] * 400)
    n_long = B.pair_lengths(tok, [(q, long_p)])[0]
    check("a long passage is measured in full, beyond the model card's 512", n_long > 4000)
    check("pair_lengths agrees with pair_ids", B.pair_lengths(tok, [(q, p)])[0], len(B.pair_ids(tok, q, p)))
    san5 = next(c for c in B.SANITY if c["id"] == "SAN-5")
    lens5 = B.pair_lengths(tok, [(san5["question"], x) for _, x in san5["passages"]])
    check("the long sanity passages exceed 512 tokens, so the no-truncation check means something",
          all(n > 512 for n in lens5))
    check("and stay within the benchmark guard of 2048", all(n <= 2048 for n in lens5))

    print("scorer: raw logits, refusal instead of truncation, exact repeats")
    s = B.Scorer(max_length=64, path=path)
    check("position limit read from the model config (8194 - 1 - 1)", s.limit, 8192)
    try:
        B.Scorer.__init__(object.__new__(B.Scorer), max_length=9000, path=path)
        check("a limit beyond the position embeddings is refused", "accepted", "ValueError")
    except ValueError:
        check("a limit beyond the position embeddings is refused", "ValueError", "ValueError")
    try:
        s.score([(q, long_p)])
        check("an over-long pair is refused, not truncated", "scored", "InputTooLong")
    except B.InputTooLong:
        check("an over-long pair is refused, not truncated", "InputTooLong", "InputTooLong")
    pairs = [(q, p), (q, "Banknotes of a new design will be issued.")]
    a, secs, toks = s.score(pairs, 1)
    b, _, _ = s.score(pairs, 1)
    c, _, _ = s.score(pairs, 2)
    check("one raw logit per pair, as floats", (len(a), all(isinstance(x, float) for x in a)), (2, True))
    check("batch size 1 repeats exactly", a, b)
    check("batch size 2 agrees with batch size 1 within 1e-4", max(abs(x - y) for x, y in zip(a, c)) < 1e-4)
    check("the relevant passage scores above the unrelated one", a[0] > a[1])
    check("token accounting: real tokens equal the pair lengths at batch size 1",
          [t[0] for t in toks], B.pair_lengths(tok, pairs))
    d = s.describe()
    check("described as float32, CPU, raw logit, no truncation",
          (d["dtype"], d["device"], d["score"], d["truncation"]), ("torch.float32", "cpu", "raw logit", False))
    check("sigmoid is reported as a rescaling, not a probability", "not a probability" in d["transform_reported"])

    print("score reuse counts")
    r = B.reuse_counts(_synthetic_result())
    check("segments and searched segments", (r["segments"], r["segments_searched"]), (4, 3))
    check("distinct searches", r["distinct_searches"], 2)
    check("ordinary and mandatory occurrences, every segment counted",
          (r["ordinary_occurrences"], r["mandatory_occurrences"]), (6, 2))
    check("distinct pairs and evaluations avoided", (r["distinct_pairs"], r["evaluations_avoided"]), (4, 4))
    check("overflow counted per distinct search, never reranked",
          (r["named_overflow_groups"], r["fused_overflow_groups"]), (2, 4))

    print("cache key and model fingerprint")
    fp = B.model_fingerprint(d)
    k = B.score_cache_key(fp, q, p)
    check("same inputs, same key", B.score_cache_key(fp, q, p), k)
    check("question change changes the key", B.score_cache_key(fp, q + " ", p) != k)
    check("passage change of one space changes the key", B.score_cache_key(fp, q, p + " ") != k)
    check("model fingerprint change changes the key", B.score_cache_key("other", q, p) != k)
    check("revision is in the fingerprint", B.model_fingerprint({**d, "revision": "x"}) != fp)
    check("max length guard is in the fingerprint", B.model_fingerprint({**d, "max_length_guard": 1}) != fp)

    print("percentiles and sampling")
    pc = B.percentiles([10, 600, 1100, 1600, 2100])
    check("threshold counts", (pc["over_512"], pc["over_1024"], pc["over_1536"], pc["over_2048"]), (4, 3, 2, 1))
    occ = [{"qkey": f"q{i % 7}", "text_hash": f"t{i}"} for i in range(300)]
    lens = [(i * 37) % 900 + 1 for i in range(300)]
    s1 = B._stratified_sample(occ, lens, np.random.default_rng(B.SEED))
    s2 = B._stratified_sample(occ, lens, np.random.default_rng(B.SEED))
    check("the sample is deterministic", s1, s2)
    check("each bin holds only its lengths", all(lo <= lens[i] <= hi for name, lo, hi in B.BINS for i in s1[name]))
    check("the longest pair is in the long bin", max(range(300), key=lambda i: lens[i]) in s1["long"])
    check("each bin is spread over several questions", all(len({occ[i]["qkey"] for i in s1[n]}) >= 5 for n in s1))

    print("isolation")
    src = (ROOT / "src/retrieve/benchmark_rerank.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    check("no gold file is named in the harness",
          [x for x in strings if any(g in x for g in ("questions.jsonl", "questions_inferred",
                                                       "commencement_questions", "eval/specs"))], [])
    for mod in ("search.py", "handoff.py", "fusion.py", "dense.py", "bm25.py", "settings.py"):
        check(f"{mod} does not import the benchmark harness",
              "benchmark_rerank" in (ROOT / "src/retrieve" / mod).read_text(encoding="utf-8"), False)

    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
