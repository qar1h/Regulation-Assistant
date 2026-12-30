"""S7 model interface: the cross-encoder `BAAI/bge-reranker-v2-m3`, from the local cache only.

Stage S7 of `data/notes/phase5_architecture_plan.md` (reranking, built before S6 by decision
D-S6a). This module loads the model and scores one (question, passage) pair. It knows nothing of
segments, pools, evidence roles or the contract: ranking is `rerank.py`, the contract check
`rerank_check.py`, model lifecycle `session.py`.

- **Settings** come only from `config.yaml` `retrieve.rerank`, through `settings.load_rerank()`.
  `RerankConfig` has no default values, so the code holds no second set.
- **Files.** Each required file is resolved in the Hugging Face cache at the pinned revision; the
  snapshot must be that revision; only `model.safetensors` may hold weights (no
  `pytorch_model.bin`); the weights blob must be named by its recorded SHA-256, and the weights
  and `tokenizer.json` are hashed in full against the recorded values. Nothing is downloaded.
  Hashing the weights takes about 5.6 s, so a `CrossEncoder` verifies once per load, and
  `session.py` loads once per session unless asked to release.
- **Loading.** `AutoModelForSequenceClassification`, `local_files_only`, `use_safetensors`,
  `trust_remote_code=False`, float32, CPU, `eval()`; every call runs under
  `torch.inference_mode()`. One label, the raw logit.
- **Input.** The tokenizer's sentence pair `<s> question </s></s> passage </s>`, batch size 1,
  `truncation=False`. A pair longer than `max_length` raises `InputTooLong`: it is never cut.
  What to do with such a pair is the ranking stage's decision (`rerank.py`, D-S6e).
- **Output.** One finite float32 logit per pair. A wrong shape, dtype or a non-finite value raises
  `ModelOutputError`. The logit is a relevance score only: it is not a calibrated probability that
  the passage answers the question, and no threshold is applied anywhere.
"""
import dataclasses
import gc
import hashlib
import json
import math
import os
import pathlib
import sys
import time
from dataclasses import dataclass

REQUIRED_FILES = ("config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
                  "special_tokens_map.json")
INPUT_FORMAT = "tokenizer_pair(question, searchentry_text); no header, no prefix, no truncation"

# The scoring-relevant settings: a change to any of them changes the scorer's fingerprint and so
# every score-reuse key. Budgets and policies are in the configuration fingerprint only.
SCORING_KEYS = ("model", "revision", "weights_file", "weights_sha256", "tokenizer_sha256", "device",
                "dtype", "threads", "batch_size", "max_length", "truncation", "input", "score")


class ModelFileError(RuntimeError):
    """The cached model is missing, at another revision, in another format or not the recorded
    bytes. Never repaired by downloading."""


class InputTooLong(ValueError):
    """A question-passage pair is longer than `max_length`. It is never truncated."""


class ModelOutputError(RuntimeError):
    """The model returned something other than one finite float32 logit."""


@dataclass(frozen=True)
class RerankConfig:
    """Every S7 setting. No default values: `settings.load_rerank()` builds the approved one."""
    model: str
    revision: str
    weights_file: str
    weights_sha256: str
    tokenizer_sha256: str
    device: str
    dtype: str
    threads: int
    batch_size: int
    max_length: int
    truncation: bool
    input: str
    score: str
    ordinary_budget: int
    extended_budget: int
    score_reuse: str
    over_length: str
    source: str

    def values(self):
        d = dataclasses.asdict(self)
        d.pop("source")
        return d

    def scoring_values(self):
        return {k: getattr(self, k) for k in SCORING_KEYS}

    @property
    def fingerprint(self):
        return _sha_json(self.values())

    def to_dict(self):
        return {**self.values(), "source": self.source, "fingerprint": self.fingerprint}


def _sha_json(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def verify_files(cfg, check_weights=True):
    """(snapshot path, verification record). Checks every required file of the pinned revision in
    the local cache, the weights format, and the full SHA-256 of the weights (unless
    `check_weights` is false, for tokenizer-only use) and of `tokenizer.json`. Never downloads."""
    from huggingface_hub import try_to_load_from_cache
    t = time.perf_counter()
    found = {f: try_to_load_from_cache(cfg.model, f, revision=cfg.revision) for f in REQUIRED_FILES}
    missing = [f for f, v in found.items() if not isinstance(v, str)]
    if missing:
        raise ModelFileError(f"{cfg.model}@{cfg.revision[:8]} not cached: {missing}")
    path = pathlib.Path(found["config.json"]).parent
    if any(pathlib.Path(v).parent != path for v in found.values()):
        raise ModelFileError("the required files are not in one snapshot")
    if path.name != cfg.revision:
        raise ModelFileError(f"snapshot {path.name} is not the pinned revision {cfg.revision}")
    if cfg.weights_file != "model.safetensors":
        raise ModelFileError("only safetensors weights are accepted")
    if (path / "pytorch_model.bin").exists():
        raise ModelFileError("a second weights format is present; only safetensors is approved")
    blob = pathlib.Path(os.path.realpath(path / cfg.weights_file)).name
    if blob != cfg.weights_sha256:
        raise ModelFileError(f"weights blob {blob} is not the recorded {cfg.weights_sha256}")
    record = {"snapshot": path.name, "weights_blob_name_matches": True}
    if check_weights:
        got = sha256_file(path / cfg.weights_file)
        if got != cfg.weights_sha256:
            raise ModelFileError(f"weights SHA-256 {got} is not the recorded {cfg.weights_sha256}")
        record["weights_sha256_verified"] = got
    else:
        record["weights_sha256_verified"] = None
    got = sha256_file(path / "tokenizer.json")
    if got != cfg.tokenizer_sha256:
        raise ModelFileError(f"tokenizer.json SHA-256 {got} is not the recorded {cfg.tokenizer_sha256}")
    record["tokenizer_sha256_verified"] = got
    record["seconds"] = time.perf_counter() - t
    return path, record


def library_versions():
    import tokenizers
    import torch
    import transformers
    import safetensors
    import numpy
    return {"torch": torch.__version__, "transformers": transformers.__version__,
            "tokenizers": tokenizers.__version__, "safetensors": safetensors.__version__,
            "numpy": numpy.__version__, "python": sys.version.split()[0]}


def _implemented(cfg):
    """The model interface implements one execution configuration (D-S6f). `settings` checks the
    same; this guard keeps a hand-built config from reaching the model."""
    want = {"device": "cpu", "dtype": "float32", "batch_size": 1, "truncation": False,
            "input": "question_and_searchentry_text", "score": "raw_logit"}
    bad = {k: getattr(cfg, k) for k, v in want.items() if getattr(cfg, k) != v}
    if bad:
        raise ValueError(f"not implemented: {bad}")


class CrossEncoder:
    """One loaded reranker. `score(question, passage)` gives the raw logit of one pair."""

    def __init__(self, cfg, verify_weights=True, _verified=None):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        _implemented(cfg)
        self.cfg = cfg
        self.load_record = {}
        t0 = time.perf_counter()
        if _verified is not None:
            # Reload in a session that already verified these exact files (session.py): the
            # snapshot is resolved and checked again, the 2.3 GB weights are not re-hashed.
            path, rec = verify_files(cfg, check_weights=False)
            if path != _verified["path"]:
                raise ModelFileError("the snapshot moved since it was verified")
            rec = {**rec, "weights_sha256_verified": _verified["record"]["weights_sha256_verified"],
                   "weights_verified_earlier_in_session": True}
        else:
            path, rec = verify_files(cfg, check_weights=verify_weights)
        self.path, self.verification = path, rec
        self.load_record["verify_seconds"] = rec["seconds"]
        self.threads_before = torch.get_num_threads()
        torch.set_num_threads(cfg.threads)
        t = time.perf_counter()
        self.tok = AutoTokenizer.from_pretrained(str(path), local_files_only=True)
        if not self.tok.is_fast:
            raise ModelFileError("expected the fast tokenizer from tokenizer.json")
        self.model = AutoModelForSequenceClassification.from_pretrained(
            str(path), local_files_only=True, use_safetensors=True, trust_remote_code=False,
            dtype=torch.float32)
        self.model.eval()
        self.load_record["load_seconds"] = time.perf_counter() - t
        self.load_record["total_seconds"] = time.perf_counter() - t0
        c = self.model.config
        if c.num_labels != 1:
            raise ModelFileError(f"expected one output label, the model has {c.num_labels}")
        if self.model.training:
            raise ModelFileError("the model is not in evaluation mode")
        if next(self.model.parameters()).dtype != torch.float32:
            raise ModelFileError("the weights are not float32")
        self.position_limit = c.max_position_embeddings - c.pad_token_id - 1
        if cfg.max_length > self.position_limit:
            raise ValueError(f"max_length {cfg.max_length} exceeds the position limit "
                             f"{self.position_limit}")
        self.max_length = cfg.max_length
        self._describe = self._make_description()
        self.fingerprint = _sha_json({k: self._describe[k] for k in (
            "scoring_settings", "architecture", "num_labels", "attn_implementation",
            "position_limit", "libraries", "input_format")})
        self.calls = 0
        self.released = False

    def _make_description(self):
        import torch
        c = self.model.config
        return {"model_id": self.cfg.model, "revision": self.cfg.revision,
                "scoring_settings": self.cfg.scoring_values(),
                "architecture": list(c.architectures or []), "num_labels": c.num_labels,
                "dtype": str(next(self.model.parameters()).dtype), "device": "cpu",
                "threads": torch.get_num_threads(), "threads_before_load": self.threads_before,
                "attn_implementation": c._attn_implementation, "position_limit": self.position_limit,
                "max_length": self.max_length, "input_format": INPUT_FORMAT, "truncation": False,
                "score": "raw logit; not a probability of answer correctness; no threshold",
                "libraries": library_versions(), "verification": self.verification,
                "load": self.load_record}

    def describe(self):
        return {**self._describe, "fingerprint": self.fingerprint}

    def _alive(self):
        if self.released:
            raise RuntimeError("the reranker was released; load it again")

    def pair_length(self, question, passage):
        """Tokens of the pair, special tokens included, never truncated."""
        self._alive()
        return len(self.tok(question, passage, truncation=False, add_special_tokens=True)["input_ids"])

    def score(self, question, passage):
        """The raw logit of one pair. Raises `InputTooLong` above `max_length` (never truncates)
        and `ModelOutputError` for a malformed or non-finite output."""
        import torch
        self._alive()
        if not isinstance(question, str) or not isinstance(passage, str) or not question or not passage:
            raise ValueError("question and passage must be non-empty strings")
        enc = self.tok(question, passage, truncation=False, add_special_tokens=True,
                       return_tensors="pt")
        n = enc["input_ids"].shape[1]
        if n > self.max_length:
            raise InputTooLong(f"pair of {n} tokens exceeds max_length {self.max_length}; "
                               "never truncated")
        with torch.inference_mode():
            out = self.model(**enc).logits
        self.calls += 1
        return check_output(out)

    def release(self):
        """Drop the weights and tokenizer and collect, so their memory can be returned."""
        if self.released:
            return
        del self.model
        del self.tok
        self.released = True
        gc.collect()


def check_output(out):
    """One finite float32 logit, or `ModelOutputError`."""
    import torch
    if not isinstance(out, torch.Tensor):
        raise ModelOutputError(f"model output is {type(out).__name__}, not a tensor")
    if tuple(out.shape) != (1, 1):
        raise ModelOutputError(f"model output has shape {tuple(out.shape)}, expected (1, 1)")
    if out.dtype != torch.float32:
        raise ModelOutputError(f"model output dtype is {out.dtype}, expected float32")
    v = float(out[0, 0])
    if not math.isfinite(v):
        raise ModelOutputError(f"model output {v!r} is not finite")
    return v
