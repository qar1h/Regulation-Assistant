"""Writes r7/limits-measurement.json: how long regulatory sentences are, and what a claim at the limit costs in tokens. Tokenizer only."""
import json

from src.generate import benchmark_generation as BG
from src.generate import claim_check2 as C2

tc = BG.TokenCounter()
q = lambda xs, p: xs[min(len(xs) - 1, int(len(xs) * p))]
S = []
for line in open("data/parsed/chunks.jsonl", encoding="utf-8"):
    c = json.loads(line)
    if c.get("part_index", 1) == 1:
        S += [s for s in C2.sentences(c["text"]) if len(s) >= 40 and any(ch.isalpha() for ch in s)]
n = sorted(map(len, S))
long_ = sorted((s for s in S if 900 <= len(s) <= 1000), key=lambda s: (len(s), s))
step = max(1, len(long_) // 200)
tok = sorted(tc.count(s) for s in long_[::step])
wrap = lambda xs: tc.count(json.dumps({"claims": [{"cites": ["E1.1"], "text": x} for x in xs], "conflicts": [], "limits": [], "not_answered": ["the channel for the schedule"]}, ensure_ascii=False))
near = lambda m: min(S, key=lambda s: (abs(len(s) - m), s))
out = {"sentences": len(n), "characters": {k: q(n, p) for k, p in (("median", .5), ("p90", .9), ("p95", .95), ("p99", .99))},
       "longer_than": {str(k): round(sum(x > k for x in n) / len(n), 3) for k in (140, 240, 400, 600, 1000)},
       "tokens_of_sentences_of_900_to_1000_characters": {"measured": len(tok), "median": q(tok, .5), "p95": q(tok, .95), "largest": tok[-1]},
       "whole_outputs_in_tokens": {"8 claims of the median length": wrap([near(q(n, .5))] * 8), "8 claims of the p90 length": wrap([near(q(n, .9))] * 8), "3 claims of 1,000 characters": wrap([near(1000)] * 3), "4 claims of 1,000 characters": wrap([near(1000)] * 4)},
       "allowance": 1024, "limits": {k: C2.BOUNDS[k] for k in ("claim_text", "conflict_text", "note_text")},
       "reading": "the limit for one text is generous; the allowance bounds the whole output. An output that passes the allowance fails as output_truncated, never as missing evidence"}
open("data/benchmark/s8b/r7/limits-measurement.json", "w", encoding="utf-8", newline="\n").write(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
