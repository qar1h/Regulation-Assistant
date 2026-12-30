"""S6 investigation: an isolated benchmark harness for the cross-encoder `BAAI/bge-reranker-v2-m3`.

**Naming (C59, D-S6a).** The investigation brief called reranking "S6". In the plan's numbering,
which stands, reranking is **S7** (built before S6, graph annotation). This file and its report
`phase5_s6_rerank_benchmark.json` keep their names for traceability. The production reranker is
`rerank.py` (contract `s7-rerank-1`); `tests/test_rerank.py` checks that it scores identical
inputs bit for bit as this harness does.

**Not the production reranker.** Nothing here is called by `search.py`, writes a handoff, changes
a ranking or reads `config.yaml`'s `not_implemented` block. It measures what the S6 design needs
before it is approved: input lengths under the reranker's own tokenizer, CPU cost by batch size,
memory, numerical reproducibility, score reuse across segments, and a few hand-written sanity
checks. No gold question, answer or evidence is read: the questions are the development phrasings
(`data/eval/dev_phrasings.jsonl`), the S5 benchmark cases and the synthetic examples below.

Two steps, in separate processes, so the reranker's memory is measured without bge-m3 loaded:

    ./venv/Scripts/python.exe -m src.retrieve.benchmark_rerank collect --work <pairs.json>
    ./venv/Scripts/python.exe -m src.retrieve.benchmark_rerank bench --work <pairs.json>

`collect` runs S5 (`Retriever.retrieve`, read only) and records every pool group of every searched
segment: the exact `SearchEntry` text by hash, its origin (`fused` or `forced`), and its members'
identities. `bench` writes `data/notes/phase5_s6_rerank_benchmark.json`.

**Model interface.** `AutoModelForSequenceClassification` from the local cache at the pinned
revision, safetensors weights only, no remote code, float32, CPU, `eval()` and
`torch.inference_mode()`. The input is the tokenizer's sentence pair, `<s> question </s></s>
passage </s>`, with the question unchanged and the passage the exact `SearchEntry` text. The score
is the raw logit. `sigmoid(logit)` is reported beside it as a monotone rescaling only: it is not a
calibrated probability that a passage answers the question, and no threshold is applied.

**No truncation.** `truncation=False` always. A pair longer than the scorer's limit raises
`InputTooLong`; it is never cut. One diagnostic in the sanity checks scores a deliberately
truncated copy, labelled as such, to show what truncation would lose.
"""
import argparse
import dataclasses
import hashlib
import json
import math
import os
import pathlib
import statistics
import sys
import time
from datetime import date

import numpy as np

from src.retrieve.eligibility import ROOT

MODEL_ID = "BAAI/bge-reranker-v2-m3"
REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
WEIGHTS_FILE = "model.safetensors"
WEIGHTS_SHA256 = "d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286"
TOKENIZER_SHA256 = "69564b696052886ed0ac63fa393e928384e0f8caada38c1f4864a9bfbf379c15"
REQUIRED_FILES = ("config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
                  "special_tokens_map.json")
INPUT_FORMAT = "tokenizer_pair(question, searchentry_text); no header, no prefix, no truncation"
THREADS = 8
OUT = ROOT / "data" / "notes" / "phase5_s6_rerank_benchmark.json"
REF = date(2026, 12, 23)
SEED = 20261223
BINS = (("short", 0, 128), ("medium", 129, 512), ("long", 513, 10 ** 9))
PER_BIN = 20
BATCH_SIZES = (1, 2, 4, 8)
THRESHOLDS = (512, 1024, 1536, 2048)

# The S5 benchmark cases (src/retrieve/benchmark_search.py), kept here so collect is standalone.
S5_CASES = [
    ("S5-single_date", "What was the prudential norm for NBFC investments on 15 March 2011?"),
    ("S5-month", "What were the rules on loans against gold jewellery in August 2013?"),
    ("S5-year", "What were the NBFC rules on bank finance in 2022?"),
    ("S5-comparison", "How did the cooling-off period rules differ between 2023 and 2025?"),
    ("S5-current", "What is the current minimum Net Owned Fund requirement for NBFCs?"),
]
# Retrieved again under the dates-only configuration, for a second temporal configuration.
DATES_ONLY_IDS = ("DEV-04", "DEV-05", "DEV-06", "DEV-09", "DEV-17", "DEV-26", "S5-year")
# The score-reuse examples (item 8 of the S6 brief).
REUSE_CASES = (("single_date", "S5-single_date"), ("month", "S5-month"), ("year", "S5-year"),
               ("year_fy", "DEV-07"), ("comparison", "S5-comparison"),
               ("since_comparison", "DEV-13"), ("named_document_overflow", "DEV-42"),
               ("named_provision_forced", "DEV-22"))
STABILITY_POOLS = ("S5-single_date", "DEV-42")


class InputTooLong(ValueError):
    """A question-passage pair is longer than the scorer's limit. It is never truncated."""


# ---------------------------------------------------------------------------------------------
# Model and tokenizer (local cache only, pinned revision, hashes checked)
# ---------------------------------------------------------------------------------------------

def _sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def local_reranker(check_weights=True):
    """The snapshot path of the pinned revision in the local Hugging Face cache, after checking
    that every required file is present and that the weights and tokenizer are the recorded ones.
    Never downloads."""
    # Each required file is resolved on its own: only these were downloaded, so the snapshot is
    # deliberately partial (no README or images), which `snapshot_download` refuses offline.
    from huggingface_hub import try_to_load_from_cache
    found = {f: try_to_load_from_cache(MODEL_ID, f, revision=REVISION) for f in REQUIRED_FILES}
    if not all(isinstance(v, str) for v in found.values()):
        raise ValueError(f"{MODEL_ID}@{REVISION[:8]}: not cached: "
                         f"{[f for f, v in found.items() if not isinstance(v, str)]}")
    path = pathlib.Path(found["config.json"]).parent
    if any(pathlib.Path(v).parent != path for v in found.values()):
        raise ValueError("the required files are not in one snapshot")
    if path.name != REVISION:
        raise ValueError(f"snapshot {path.name} is not the pinned revision {REVISION}")
    missing = [f for f in REQUIRED_FILES if not (path / f).exists()]
    if missing:
        raise ValueError(f"{MODEL_ID}@{REVISION[:8]}: missing {missing}")
    if (path / "pytorch_model.bin").exists():
        raise ValueError("a second weights format is present; only safetensors is approved")
    blob = pathlib.Path(os.path.realpath(path / WEIGHTS_FILE)).name
    if blob != WEIGHTS_SHA256:
        raise ValueError(f"weights blob {blob} is not the recorded {WEIGHTS_SHA256}")
    if check_weights and _sha_file(path / WEIGHTS_FILE) != WEIGHTS_SHA256:
        raise ValueError("weights file content does not match its recorded SHA-256")
    if _sha_file(path / "tokenizer.json") != TOKENIZER_SHA256:
        raise ValueError("tokenizer.json does not match its recorded SHA-256")
    return path


def load_tokenizer(path=None):
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(path or local_reranker(check_weights=False)),
                                        local_files_only=True)
    if not tok.is_fast:
        raise ValueError("expected the fast tokenizer from tokenizer.json")
    return tok


def pair_ids(tok, question, passage):
    """Token ids of one pair, special tokens included, never truncated."""
    return tok(question, passage, truncation=False, add_special_tokens=True)["input_ids"]


def pair_lengths(tok, pairs):
    if not pairs:
        return []
    enc = tok([q for q, _ in pairs], [p for _, p in pairs], truncation=False,
              add_special_tokens=True)
    return [len(x) for x in enc["input_ids"]]


def position_limit(config):
    """The longest input the position embeddings allow (XLM-R offsets positions by pad id + 1)."""
    return config.max_position_embeddings - config.pad_token_id - 1


def library_versions():
    import tokenizers
    import torch
    import transformers
    import safetensors
    return {"torch": torch.__version__, "transformers": transformers.__version__,
            "tokenizers": tokenizers.__version__, "safetensors": safetensors.__version__,
            "numpy": np.__version__, "python": sys.version.split()[0]}


class Scorer:
    """Raw-logit relevance scores for (question, passage) pairs. Benchmark use only."""

    def __init__(self, max_length, threads=THREADS, path=None):
        import torch
        from transformers import AutoModelForSequenceClassification
        torch.set_num_threads(threads)
        self.path = path or local_reranker()
        self.tok = load_tokenizer(self.path)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            str(self.path), local_files_only=True, use_safetensors=True, trust_remote_code=False,
            dtype=torch.float32)
        self.model.eval()
        self.limit = position_limit(self.model.config)
        if max_length > self.limit:
            raise ValueError(f"max_length {max_length} exceeds the position limit {self.limit}")
        self.max_length = max_length
        self.threads = threads

    def describe(self):
        import torch
        c = self.model.config
        return {"model_id": MODEL_ID, "revision": REVISION, "weights_file": WEIGHTS_FILE,
                "weights_sha256": WEIGHTS_SHA256, "tokenizer_sha256": TOKENIZER_SHA256,
                "architecture": c.architectures, "num_labels": c.num_labels,
                "dtype": str(next(self.model.parameters()).dtype), "device": "cpu",
                "threads": torch.get_num_threads(), "attn_implementation": c._attn_implementation,
                "max_position_embeddings": c.max_position_embeddings,
                "position_limit": self.limit, "max_length_guard": self.max_length,
                "tokenizer_model_max_length": self.tok.model_max_length,
                "input_format": INPUT_FORMAT, "truncation": False, "score": "raw logit",
                "transform_reported": "sigmoid(logit): monotone rescaling, not a probability "
                                      "of answer correctness"}

    def score(self, pairs, batch_size=1):
        """(logits, per-batch seconds, per-batch (real tokens, padded tokens)), in input order."""
        import torch
        out, secs, toks = [], [], []
        for i in range(0, len(pairs), batch_size):
            b = pairs[i:i + batch_size]
            enc = self.tok([q for q, _ in b], [p for _, p in b], padding=True, truncation=False,
                           return_tensors="pt")
            n = enc["input_ids"].shape[1]
            if n > self.max_length:
                raise InputTooLong(f"pair of {n} tokens exceeds max_length {self.max_length}; "
                                   "never truncated")
            t = time.perf_counter()
            with torch.inference_mode():
                logits = self.model(**enc).logits.view(-1).float()
            secs.append(time.perf_counter() - t)
            toks.append((int(enc["attention_mask"].sum()), int(enc["input_ids"].numel())))
            out.extend(float(x) for x in logits)
        return out, secs, toks


def sigmoid(x):
    return 1.0 / (1.0 + math.exp(-x))


# ---------------------------------------------------------------------------------------------
# Score reuse
# ---------------------------------------------------------------------------------------------

def score_cache_key(model_fingerprint, question, passage):
    """A query-scoped cache key: every scoring input, exactly. Proposed for S6; not used to skip
    any computation in this harness."""
    blob = json.dumps({"model": model_fingerprint, "question": question, "passage": passage},
                      sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def model_fingerprint(desc):
    keys = ("model_id", "revision", "weights_sha256", "tokenizer_sha256", "dtype", "device",
            "input_format", "truncation", "max_length_guard", "attn_implementation")
    return hashlib.sha256(json.dumps({k: desc.get(k) for k in keys}, sort_keys=True)
                          .encode("utf-8")).hexdigest()


def reuse_counts(result):
    """Occurrences of (question, text) pairs over every searched segment of one collected result.
    Ordinary = fused pool groups, mandatory = forced groups. A segment that reuses another
    segment's search still counts its own occurrences: each segment keeps its own pool."""
    segs = [s for ep in result["endpoints"] for s in ep["segments"] if s.get("search_key")]
    ordinary = mandatory = 0
    seen = []
    per_search = {}
    for s in segs:
        pool = result["searches"][s["search_key"]]["pool"]
        per_search.setdefault(s["search_key"], 0)
        per_search[s["search_key"]] += 1
        for g in pool:
            if g["origin"] == "forced":
                mandatory += 1
            else:
                ordinary += 1
            seen.append(g["text_hash"])
    distinct = len(set(seen))
    total = ordinary + mandatory
    return {"segments": len([s for ep in result["endpoints"] for s in ep["segments"]]),
            "segments_searched": len(segs), "distinct_searches": len(per_search),
            "ordinary_occurrences": ordinary, "mandatory_occurrences": mandatory,
            "total_occurrences": total, "distinct_pairs": distinct,
            "repeated_pairs": total - distinct, "evaluations_avoided": total - distinct,
            "named_overflow_groups": sum(len(result["searches"][k]["named_overflow"])
                                         for k in per_search),
            "fused_overflow_groups": sum(result["searches"][k]["fused_overflow"]
                                         for k in per_search)}


def percentiles(xs):
    if not xs:
        return {}
    a = np.array(sorted(xs))
    return {"n": len(xs), "min": int(a[0]), "median": float(np.median(a)),
            "p90": float(np.percentile(a, 90)), "p99": float(np.percentile(a, 99)),
            "max": int(a[-1]), **{f"over_{t}": int((a > t).sum()) for t in THRESHOLDS}}


# ---------------------------------------------------------------------------------------------
# collect: S5 handoffs for the development phrasings (retrieval only, read only)
# ---------------------------------------------------------------------------------------------

def _header(member):
    """The plan §4.E header variant, measured for length only; not an approved input."""
    return f"[{member['document'].get('title') or ''} | {member.get('clause_ref') or ''}]\n"


def _compact(res, qid, config_name):
    searches = {}
    texts = {}
    for k, s in res.get("searches", {}).items():
        pool = []
        for g in s["pool"]:
            texts[g["text_hash"]] = g["text"]
            pool.append({"text_hash": g["text_hash"], "origin": g["origin"],
                         "fused_rank": g["fused_rank"],
                         "forced_reasons": [r["reason"] for r in g["forced_reasons"]],
                         "headers": sorted({_header(m) for m in g["members"]}),
                         "members": [{"entry_id": m["entry_id"], "document_id": m["document_id"],
                                      "variant": m["variant"], "pieces": len(m["pieces"]),
                                      "corpus": m["corpus"]} for m in g["members"]]})
        searches[k] = {"search_date": s["search_date"], "eligible_entries": s["eligible_entries"],
                       "pool": pool, "named_overflow": [o["text_hash"] for o in s["named_overflow"]],
                       "fused_overflow": len(s["fused_overflow"])}
    eps = []
    for ep in res.get("endpoints", []):
        if ep.get("absent"):
            continue
        eps.append({"role": ep["role"], "requested": ep["requested"],
                    "segments": [{"first": s["first"], "last": s["last"], "status": s["status"],
                                  "search_key": s.get("search_key"),
                                  "reused_search_of": s.get("reused_search_of")}
                                 for s in ep.get("segments", [])]})
    return {"id": qid, "config": config_name, "question": res["question"], "state": res["state"],
            "intent": (res.get("plan") or {}).get("intent"),
            "named_documents": res.get("named_documents", []),
            "provisions": (res.get("parse") or {}).get("provisions", []),
            "endpoints": eps, "searches": searches}, texts


def collect(work):
    import dataclasses as dc
    from src.retrieve import query_parser as qp
    from src.retrieve import search as S
    from src.retrieve import settings as ST
    from src.retrieve.contracts import EligibilityConfig
    t0 = time.perf_counter()
    base = S.Retriever.load()
    dates_only = S.Retriever(base.data, base.dense, base.encoder, base.excluded,
                             dc.replace(ST.load(), eligibility=EligibilityConfig.DATES_ONLY))
    questions = []
    for row in (json.loads(x) for x in open(ROOT / "data/eval/dev_phrasings.jsonl", encoding="utf-8")):
        questions.append((row["id"], row["question"], date.fromisoformat(row["reference_date"]),
                          date.fromisoformat(row["ui_date"]) if row.get("ui_date") else None))
    questions += [(i, q, REF, None) for i, q in S5_CASES]
    results, texts = [], {}
    for qid, q, ref, ui in questions:
        runs = [("dates_and_graph", base)] + ([("dates_only", dates_only)] if qid in DATES_ONLY_IDS else [])
        for name, r in runs:
            res = r.retrieve(qp.parse(q, reference_date=ref, ui_date=ui))
            row, tx = _compact(res, qid, name)
            results.append(row)
            texts.update(tx)
    work = pathlib.Path(work)
    work.write_text(json.dumps({"collected_at_reference": REF.isoformat(),
                                "retrieval_settings_fingerprint": base.config.fingerprint,
                                "dates_only_fingerprint": dates_only.config.fingerprint,
                                "results": results, "texts": texts}, ensure_ascii=False),
                    encoding="utf-8")
    print(f"{len(results)} results, {len(texts)} distinct pool texts, "
          f"{time.perf_counter() - t0:.1f} s -> {work}")
    base.dense.client.close()
    return 0


# ---------------------------------------------------------------------------------------------
# Synthetic sanity checks (written for this harness; not taken from the gold set)
# ---------------------------------------------------------------------------------------------

_FILLER = [
    "Every regulated entity shall put in place a Board-approved policy on the outsourcing of "
    "financial services and shall review it at least once a year.",
    "The regulated entity shall maintain records of all transactions for a period of not less "
    "than five years from the date of the transaction.",
    "Returns under this chapter shall be submitted through the online reporting portal within "
    "the time specified for each return.",
    "The Board of Directors shall constitute an Audit Committee consisting of not less than three "
    "members of the Board.",
    "The fair practices code shall be displayed on the website of the regulated entity in English "
    "and in the vernacular language.",
    "Inspection reports shall be placed before the Board within one month of their receipt, "
    "together with the action taken on each observation.",
    "A regulated entity shall not appoint as statutory auditor any firm that has audited it for "
    "more than three consecutive years.",
    "Information technology systems shall have a documented business continuity plan that is "
    "tested at least annually.",
]
_RELEVANT_END = ("The minimum period for which a security deposit shall be held under these "
                 "Directions is forty-five days.")


def _long_passage(n_sentences, relevant_at=None):
    parts = []
    for i in range(n_sentences):
        if relevant_at == "start" and i == 0:
            parts.append(_RELEVANT_END)
        parts.append(f"({i + 1}) " + _FILLER[i % len(_FILLER)])
    if relevant_at == "end":
        parts.append(_RELEVANT_END)
    return " ".join(parts)


SANITY = [
    {"id": "SAN-1", "checks": "directly relevant vs related vs unrelated",
     "question": "What is the minimum Net Owned Fund that a non-banking financial company must maintain?",
     "passages": [
         ("direct", "Every non-banking financial company shall maintain a minimum Net Owned Fund "
                    "of ₹7 crore at all times."),
         ("related", "Net Owned Fund means the aggregate of paid-up equity capital and free "
                     "reserves, as reduced by accumulated losses and intangible assets."),
         ("unrelated", "The Reserve Bank will issue banknotes of ₹100 denomination in a new "
                       "colour scheme from the next financial year.")],
     "expect": "direct > related > unrelated"},
    {"id": "SAN-2", "checks": "different numerical requirements, identical wording",
     "question": "What loan-to-value ratio must an NBFC maintain on loans against gold jewellery?",
     "passages": [
         ("seventy", "An NBFC shall maintain a loan-to-value ratio not exceeding 70 per cent for "
                     "loans granted against the collateral of gold jewellery."),
         ("sixty", "An NBFC shall maintain a loan-to-value ratio not exceeding 60 per cent for "
                   "loans granted against the collateral of gold jewellery."),
         ("other_collateral", "An NBFC shall maintain a loan-to-value ratio not exceeding 70 per "
                              "cent for loans granted against the collateral of listed shares.")],
     "expect": "the two numbers score nearly equally (the model cannot know which is in force); "
               "other collateral lower"},
    {"id": "SAN-3", "checks": "different institution categories, identical rule",
     "question": "What minimum capital ratio must a housing finance company maintain?",
     "passages": [
         ("hfc", "Every housing finance company shall maintain a minimum capital ratio of 14 per "
                 "cent of its aggregate risk-weighted assets."),
         ("nbfc", "Every non-banking financial company shall maintain a minimum capital ratio of "
                  "14 per cent of its aggregate risk-weighted assets."),
         ("ucb", "Every urban co-operative bank shall maintain a minimum capital ratio of 14 per "
                 "cent of its aggregate risk-weighted assets.")],
     "expect": "hfc first; the margin is recorded, since the title header (plan §4.E) was meant "
               "to supply this signal"},
    {"id": "SAN-4", "checks": "explicit paragraph reference",
     "question": "What does paragraph 14 of the Directions require on grievance redress?",
     "passages": [
         ("para14_topic", "14. Grievance redress – Every regulated entity shall appoint a nodal "
                          "grievance redress officer and shall resolve each complaint within "
                          "thirty days."),
         ("other_para_topic", "9. Disclosures – The name and contact details of the grievance "
                              "redress officer shall be displayed on the website."),
         ("para14_other_topic", "14. Interest rates – The rate of interest shall be disclosed to "
                                "the borrower in the sanction letter.")],
     "expect": "para14_topic first; the other two orderings show whether the label or the topic "
               "dominates"},
    {"id": "SAN-5", "checks": "long passage, relevant text near the end (no truncation)",
     "question": "For how long must a security deposit be held under these Directions?",
     "passages": [
         ("relevant_at_end", _long_passage(28, "end")),
         ("relevant_at_start", _long_passage(28, "start")),
         ("no_relevant_text", _long_passage(28, None))],
     "expect": "relevant_at_end and relevant_at_start both above no_relevant_text",
     "diagnostic_truncated_512": "relevant_at_end"},
]


# ---------------------------------------------------------------------------------------------
# bench
# ---------------------------------------------------------------------------------------------

def _stratified_sample(pairs, lengths, rng):
    """PER_BIN pairs per length bin, round-robin across questions, seeded. The longest pair is
    always in the long bin."""
    picked = {}
    for name, lo, hi in BINS:
        cand = [i for i, n in enumerate(lengths) if lo <= n <= hi]
        by_q = {}
        for i in cand:
            by_q.setdefault(pairs[i]["qkey"], []).append(i)
        for v in by_q.values():
            rng.shuffle(v)
        order = sorted(by_q)
        rng.shuffle(order)
        out = []
        if name == "long" and cand:
            out.append(max(cand, key=lambda i: (lengths[i], pairs[i]["text_hash"])))
        while len(out) < PER_BIN and any(by_q.values()):
            for q in order:
                if by_q[q] and len(out) < PER_BIN:
                    i = by_q[q].pop()
                    if i not in out:
                        out.append(i)
        picked[name] = out
    return picked


def bench(work):
    import torch
    from src.index import build_search_entries as bse
    from src.index.benchmark_embed import memory
    W = json.loads(pathlib.Path(work).read_text(encoding="utf-8"))
    texts, results = W["texts"], W["results"]
    rep = {"harness": "src/retrieve/benchmark_rerank.py", "not_production": True,
           "gold_read": False, "reference_date": REF.isoformat(), "seed": SEED,
           "retrieval_settings_fingerprint": W["retrieval_settings_fingerprint"],
           "library_versions": library_versions(), "memory_mib": {}}
    rep["memory_mib"]["start"] = memory()

    # ---- lengths, tokenizer only
    t = time.perf_counter()
    path = local_reranker()
    rep["model_files_verified_seconds"] = time.perf_counter() - t
    tok = load_tokenizer(path)
    occ = []                                   # distinct (question, text) pairs over all pools
    seen = set()
    for r in results:
        for s in r["searches"].values():
            for g in s["pool"]:
                key = (r["question"], g["text_hash"])
                if key in seen:
                    continue
                seen.add(key)
                occ.append({"qid": r["id"], "qkey": r["question"], "config": r["config"],
                            "intent": r["intent"], "text_hash": g["text_hash"],
                            "origin": g["origin"], "headers": g["headers"],
                            "provision_question": bool(r["provisions"])})
    bare = pair_lengths(tok, [(o["qkey"], texts[o["text_hash"]]) for o in occ])
    headed = [max(pair_lengths(tok, [(o["qkey"], h + texts[o["text_hash"]]) for h in o["headers"]]))
              for o in occ]
    multi_header = sum(len(o["headers"]) > 1 for o in occ)
    passage_only = {h: len(tok(texts[h], add_special_tokens=True)["input_ids"]) for h in texts}
    qs = sorted({r["question"] for r in results})
    qlens = {q: len(tok(q, add_special_tokens=True)["input_ids"]) for q in qs}
    q_long = max(qs, key=lambda q: (qlens[q], q))
    q_med = sorted(qs, key=lambda q: (qlens[q], q))[len(qs) // 2]

    entries = bse.load()
    distinct = {}
    for e in entries:
        distinct.setdefault(e.text_hash, e)
    hs = sorted(distinct)
    corpus_long = pair_lengths(tok, [(q_long, distinct[h].text) for h in hs])
    corpus_med = pair_lengths(tok, [(q_med, distinct[h].text) for h in hs])
    top = sorted(zip(corpus_long, hs), reverse=True)[:10]
    cut = [e for e in entries if e.variant.value == "spans_cut"]
    combined = [e for e in entries if e.variant.value == "provisions_combined"]
    med_of = dict(zip(hs, corpus_med))
    by_len = sorted(hs, key=lambda h: (med_of[h], h))
    q1, q2 = len(by_len) // 4, len(by_len) // 2
    spans = [e for e in entries if "#" in e.shown_unit_id]
    # Synthetic combined-provision texts: parts joined with nothing between them, as the builder
    # joins a real `provisions_combined` entry (none exists in today's corpus).
    synth = {
        "two_lower_quartile_texts": distinct[by_len[q1]].text + distinct[by_len[q1 + 1]].text,
        "two_median_texts": distinct[by_len[q2]].text + distinct[by_len[q2 + 1]].text,
        "two_longest_texts": distinct[top[0][1]].text + distinct[top[1][1]].text,
    }
    if len(spans) >= 2:
        synth["two_real_provision_spans"] = spans[0].text + spans[1].text
    rep["input_lengths"] = {
        "tokenizer": {"file": "tokenizer.json", "sha256": TOKENIZER_SHA256, "fast": tok.is_fast,
                      "special_tokens_per_pair": len(pair_ids(tok, "a", "b")) - len(
                          tok("a", add_special_tokens=False)["input_ids"]) - len(
                          tok("b", add_special_tokens=False)["input_ids"]),
                      "same_file_as_bge_m3": False},
        "questions": {"n": len(qs), "tokens": percentiles(list(qlens.values())),
                      "longest": q_long, "median": q_med},
        "pool_pairs_bare": {**percentiles(bare), "what": "every distinct (question, pool text) "
                            "pair in the collected S5 handoffs, exact SearchEntry text"},
        "pool_pairs_with_plan_header": {**percentiles(headed), "what": "the same with the plan "
                                        "§4.E '[title | clause]' header (longest member header)",
                                        "groups_whose_members_have_different_headers": multi_header,
                                        "of_groups": len(occ)},
        "pool_pairs_provision_questions": percentiles(
            [n for n, o in zip(bare, occ) if o["provision_question"]]),
        "pool_passages_alone": percentiles(list(passage_only.values())),
        "corpus_all_texts_with_longest_question": {**percentiles(corpus_long),
                                                   "question_tokens": qlens[q_long]},
        "corpus_all_texts_with_median_question": {**percentiles(corpus_med),
                                                  "question_tokens": qlens[q_med]},
        "corpus_longest_10": [{"tokens": n, "text_hash": h, "entry_id": distinct[h].entry_id,
                               "chars": len(distinct[h].text)} for n, h in top],
        "cut_variants": [{"entry_id": e.entry_id, "chars": len(e.text),
                          "with_longest_question": pair_lengths(tok, [(q_long, e.text)])[0],
                          "with_median_question": pair_lengths(tok, [(q_med, e.text)])[0]}
                         for e in cut],
        "real_combined_entries": len(combined),
        "synthetic_combined_with_longest_question": {
            k: pair_lengths(tok, [(q_long, v)])[0] for k, v in synth.items()},
    }
    print("lengths", {k: v for k, v in rep["input_lengths"]["pool_pairs_bare"].items() if k != "what"})
    print("corpus worst", {k: v for k, v in rep["input_lengths"]["corpus_all_texts_with_longest_question"].items()})

    # ---- model load
    rep["memory_mib"]["after_tokenizer_and_lengths"] = memory()
    t = time.perf_counter()
    scorer = Scorer(max_length=2048, path=path)
    rep["model_load_seconds"] = time.perf_counter() - t
    rep["model"] = scorer.describe()
    rep["model"]["fingerprint"] = model_fingerprint(rep["model"])
    rep["memory_mib"]["after_model_load"] = memory()
    t = time.perf_counter()
    scorer.score([("warm-up", "warm-up")])
    rep["first_call_seconds"] = time.perf_counter() - t

    # ---- sanity checks (batch size 1)
    san = []
    for case in SANITY:
        pairs = [(case["question"], p) for _, p in case["passages"]]
        lg, _, tk = scorer.score(pairs, 1)
        row = {"id": case["id"], "checks": case["checks"], "question": case["question"],
               "expect": case["expect"],
               "scores": [{"label": lab, "tokens": tk[i][0], "logit": lg[i], "sigmoid": sigmoid(lg[i])}
                          for i, (lab, _) in enumerate(case["passages"])],
               "observed_order": [lab for _, lab in sorted(zip(lg, [l for l, _ in case["passages"]]),
                                                         reverse=True)]}
        if case.get("diagnostic_truncated_512"):
            lab = case["diagnostic_truncated_512"]
            p = dict(case["passages"])[lab]
            enc = scorer.tok(case["question"], p, truncation="only_second", max_length=512,
                             return_tensors="pt")
            with torch.inference_mode():
                v = float(scorer.model(**enc).logits.view(-1)[0])
            row["diagnostic_truncated_512"] = {
                "label": lab, "logit": v, "note": "DIAGNOSTIC ONLY: the same pair cut to 512 tokens "
                "(the model card's example setting), to show what silent truncation loses. Never "
                "used for ranking"}
        san.append(row)
        print(case["id"], row["observed_order"], [round(x["logit"], 3) for x in row["scores"]])
    rep["sanity_checks"] = san

    # ---- throughput sample
    rng = np.random.default_rng(SEED)
    bins = _stratified_sample(occ, bare, rng)
    sample = {name: [{"qid": occ[i]["qid"], "config": occ[i]["config"], "intent": occ[i]["intent"],
                      "text_hash": occ[i]["text_hash"], "tokens": bare[i],
                      "pair": (occ[i]["qkey"], texts[occ[i]["text_hash"]])}
                     for i in sorted(idx, key=lambda i: (-bare[i], occ[i]["text_hash"]))]
              for name, idx in bins.items()}
    rep["sample"] = {name: {"n": len(v), "tokens": percentiles([x["tokens"] for x in v]),
                            "questions": len({x["qid"] for x in v}),
                            "configs": sorted({x["config"] for x in v}),
                            "intents": sorted({str(x["intent"]) for x in v}),
                            "pairs": [{k: x[k] for k in ("qid", "config", "text_hash", "tokens")}
                                      for x in v]}
                     for name, v in sample.items()}
    runs = {}
    plan = [("bs1_a", 1), ("bs1_b", 1)] + [(f"bs{b}", b) for b in BATCH_SIZES if b > 1]
    for label, bsz in plan:
        per = {}
        for name, v in sample.items():
            pairs = [x["pair"] for x in v]
            lg, secs, tk = scorer.score(pairs, bsz)
            real = sum(a for a, _ in tk)
            padded = sum(b for _, b in tk)
            per[name] = {"logits": lg, "seconds": sum(secs), "batch_seconds": secs,
                         "pairs_per_second": len(pairs) / sum(secs),
                         "real_tokens_per_second": real / sum(secs),
                         "padded_tokens": padded, "real_tokens": real}
        tot = sum(p["seconds"] for p in per.values())
        n = sum(len(v) for v in sample.values())
        runs[label] = {"batch_size": bsz, "bins": per, "total_seconds": tot,
                       "pairs_per_second": n / tot,
                       "real_tokens_per_second": sum(p["real_tokens"] for p in per.values()) / tot,
                       "peak_memory_after_mib": memory()}
        print(label, f"{tot:.1f}s", {k: round(p["pairs_per_second"], 2) for k, p in per.items()},
              "peak", [round(x) for x in runs[label]["peak_memory_after_mib"]])

    def diff(a, b):
        return max(abs(x - y) for n in sample for x, y in
                   zip(runs[a]["bins"][n]["logits"], runs[b]["bins"][n]["logits"]))

    def rank_changes(a, b):
        """Pairs of the same question (and configuration) whose relative order differs."""
        flips = comps = 0
        groups = {}
        for n, v in sample.items():
            for i, x in enumerate(v):
                groups.setdefault((x["qid"], x["config"]), []).append(
                    (runs[a]["bins"][n]["logits"][i], runs[b]["bins"][n]["logits"][i]))
        for g in groups.values():
            for i in range(len(g)):
                for j in range(i + 1, len(g)):
                    comps += 1
                    if (g[i][0] - g[j][0]) * (g[i][1] - g[j][1]) < 0:
                        flips += 1
        return {"pair_comparisons": comps, "order_flips": flips}

    rep["batch_runs"] = {k: {kk: vv for kk, vv in v.items() if kk != "bins"} |
                         {"bins": {n: {kk: vv for kk, vv in p.items() if kk != "logits"}
                                   for n, p in v["bins"].items()}}
                         for k, v in runs.items()}
    rep["sample_logits_bs1"] = {n: runs["bs1_a"]["bins"][n]["logits"] for n in sample}
    rep["reproducibility"] = {
        "bs1_repeat_max_abs_diff": diff("bs1_a", "bs1_b"),
        **{f"bs{b}_vs_bs1_max_abs_diff": diff("bs1_a", f"bs{b}") for b in BATCH_SIZES if b > 1},
        **{f"bs{b}_vs_bs1_rank": rank_changes("bs1_a", f"bs{b}") for b in BATCH_SIZES if b > 1},
        "bs1_repeat_rank": rank_changes("bs1_a", "bs1_b")}
    print("repro", {k: v for k, v in rep["reproducibility"].items()})

    # ---- per-pair time model from batch size 1 (both runs): t = a + b n + c n^2
    xs, ys = [], []
    for lab in ("bs1_a", "bs1_b"):
        for n_, v in sample.items():
            for x, s in zip(v, runs[lab]["bins"][n_]["batch_seconds"]):
                xs.append(x["tokens"])
                ys.append(s)
    A = np.vstack([np.ones(len(xs)), xs, np.square(xs)]).T
    coef, *_ = np.linalg.lstsq(A, np.array(ys), rcond=None)
    pred = A @ coef
    rep["time_model_bs1"] = {"form": "seconds = a + b*tokens + c*tokens^2", "a": coef[0],
                             "b": coef[1], "c": coef[2],
                             "max_abs_residual_seconds": float(np.max(np.abs(pred - ys))),
                             "points": len(xs)}

    def est(tokens):
        return float(sum(coef[0] + coef[1] * n + coef[2] * n * n for n in tokens))

    # ---- full-pool ranking stability on two real pools (bs1 twice, bs8)
    stab = []
    for qid in STABILITY_POOLS:
        r = next(x for x in results if x["id"] == qid and x["config"] == "dates_and_graph")
        key = next(s["search_key"] for ep in r["endpoints"] for s in ep["segments"] if s["search_key"])
        pool = r["searches"][key]["pool"]
        pairs = [(r["question"], texts[g["text_hash"]]) for g in pool]
        lens = pair_lengths(tok, pairs)
        order = sorted(range(len(pairs)), key=lambda i: -lens[i])      # length-sorted batches
        sp = [pairs[i] for i in order]
        out = {}
        for lab, bsz in (("bs1_a", 1), ("bs1_b", 1), ("bs8", 8)):
            t = time.perf_counter()
            lg, _, _ = scorer.score(sp, bsz)
            out[lab] = {"seconds": time.perf_counter() - t, "logits": [0.0] * len(pairs)}
            for j, i in enumerate(order):
                out[lab]["logits"][i] = lg[j]

        def ranking(lg):
            return [pool[i]["text_hash"] for i in sorted(range(len(pool)),
                                                         key=lambda i: (-lg[i], pool[i]["text_hash"]))]
        ra, rb, r8 = (ranking(out[x]["logits"]) for x in ("bs1_a", "bs1_b", "bs8"))
        pos = {g["text_hash"]: i for i, g in enumerate(pool)}
        stab.append({"qid": qid, "search_key": key, "pool_groups": len(pool),
                     "forced_groups": sum(g["origin"] == "forced" for g in pool),
                     "tokens": percentiles(lens), "total_tokens": sum(lens),
                     "seconds": {k: v["seconds"] for k, v in out.items()},
                     "predicted_bs1_seconds": est(lens),
                     "bs1_repeat_max_abs_diff": max(abs(a - b) for a, b in zip(out["bs1_a"]["logits"], out["bs1_b"]["logits"])),
                     "bs8_vs_bs1_max_abs_diff": max(abs(a - b) for a, b in zip(out["bs1_a"]["logits"], out["bs8"]["logits"])),
                     "bs1_repeat_same_ranking": ra == rb, "bs8_same_ranking": ra == r8,
                     "bs8_top5_same": ra[:5] == r8[:5],
                     "min_gap_between_adjacent_bs1_scores": min(
                         abs(a - b) for a, b in zip(sorted(out["bs1_a"]["logits"]),
                                                    sorted(out["bs1_a"]["logits"])[1:])),
                     "reranked_top8_vs_s5": [{"text_hash": h[:12], "s5_origin": pool[pos[h]]["origin"],
                                              "s5_fused_rank": pool[pos[h]]["fused_rank"],
                                              "logit": out["bs1_a"]["logits"][pos[h]]}
                                             for h in ra[:8]]})
        print("pool", qid, len(pool), {k: round(v["seconds"], 1) for k, v in out.items()},
              "same", ra == rb, ra == r8)
    rep["full_pool_stability"] = stab
    rep["memory_mib"]["end"] = memory()

    # ---- score reuse, with estimated latency from the bs1 time model
    reuse = []
    for label, qid in REUSE_CASES:
        r = next(x for x in results if x["id"] == qid and x["config"] == "dates_and_graph")
        c = reuse_counts(r)
        occ_tokens, dist_tokens, d_seen = [], [], set()
        for ep in r["endpoints"]:
            for s in ep["segments"]:
                if not s["search_key"]:
                    continue
                for g in r["searches"][s["search_key"]]["pool"]:
                    n = pair_lengths(tok, [(r["question"], texts[g["text_hash"]])])[0]
                    occ_tokens.append(n)
                    if g["text_hash"] not in d_seen:
                        d_seen.add(g["text_hash"])
                        dist_tokens.append(n)
        headed_distinct = len({(g["text_hash"], h) for ep in r["endpoints"] for s in ep["segments"]
                               if s["search_key"] for g in r["searches"][s["search_key"]]["pool"]
                               for h in g["headers"]})
        reuse.append({"case": label, "qid": qid, "question": r["question"], "intent": r["intent"],
                      "named_documents": r["named_documents"], **c,
                      "distinct_pairs_if_title_header": headed_distinct,
                      "estimated_seconds_without_reuse": est(occ_tokens),
                      "estimated_seconds_with_query_scoped_reuse": est(dist_tokens),
                      "estimated_tokens_without_reuse": sum(occ_tokens),
                      "estimated_tokens_with_reuse": sum(dist_tokens)})
        print("reuse", label, c["segments_searched"], c["total_occurrences"], c["distinct_pairs"],
              round(est(occ_tokens), 1), round(est(dist_tokens), 1))
    rep["score_reuse"] = reuse
    rep["score_cache_key_proposal"] = {
        "key": "sha256(canonical JSON {model fingerprint, exact question, exact SearchEntry text})",
        "model_fingerprint_fields": ["model_id", "revision", "weights_sha256", "tokenizer_sha256",
                                     "dtype", "device", "input_format", "truncation",
                                     "max_length_guard", "attn_implementation"],
        "model_fingerprint": rep["model"]["fingerprint"],
        "example_key": score_cache_key(rep["model"]["fingerprint"], "q", "p"),
        "scope": "one query (in memory); never persisted, never shared across questions",
        "carries": "the number only; never eligibility, provenance, members, forced reasons or support"}
    OUT.write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    print("wrote", OUT)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("step", choices=("collect", "bench"))
    ap.add_argument("--work", required=True, help="the collected pairs file (outside data/)")
    a = ap.parse_args(argv)
    return collect(a.work) if a.step == "collect" else bench(a.work)


if __name__ == "__main__":
    sys.exit(main())
