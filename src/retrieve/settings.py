"""The one source of S5 retrieval settings: the `retrieve` block of `config.yaml`.

S5 review. Before it, `config.yaml` held stale values (`top_k_retrieve`, a server URL) that no code
read, while the approved values lived as dataclass defaults in `fusion.py`, `bm25.py` and
`search.py`. Now:

- the approved values are written once, in `config.yaml` `retrieve:`;
- `load()` reads that block and validates it strictly: every key is required, an unknown key is
  refused, every value has its type and range checked, and the fusion method must be `rrf`;
- the dataclasses `FusionParams`, `BM25Params` and `RetrievalConfig` have no default values, so
  the code cannot hold a second set; `Retriever.load()` uses `load()`;
- `RetrievalConfig.fingerprint` is a SHA-256 of the settings in use, recorded with every result,
  so a run says exactly which settings produced it.

Only implemented settings are read. The `not_implemented` block (generation) is never read here
and is not activated. Tests that need other values start from `load()` and change fields with
`dataclasses.replace`, which leaves the approved settings themselves untouched.

**S7 reranking** (`retrieve.rerank`) is validated with the rest of the block, by the same rules,
and read by `load_rerank()` into `rerank_model.RerankConfig`, which has no defaults either. It has
its own fingerprint, recorded with every S7 result; the S5 fingerprint does not include it, so S5
results and their fingerprint are unchanged by it. Only the implemented execution is accepted:
CPU, float32, batch size 1, no truncation, the exact question and `SearchEntry` text as input, the
raw logit, query-scoped score reuse and the piece-then-unscored over-length policy (D-S6b to
D-S6f). `models.reranker` must name the same model.

**S6 annotation** (`retrieve.annotate`) is validated the same way and read by `load_annotate()`
into `annotate.AnnotateConfig` (no defaults, its own fingerprint). Neither the S5 nor the S7
fingerprint includes it.

**S8-A evidence preparation** (`retrieve.evidence`) is validated the same way and read by
`load_evidence()` into `src.generate.evidence.EvidenceConfig` (no defaults, its own fingerprint).
Its budgets must equal the approved rerank budgets, so S5-only and S7 configurations select the
same amount of evidence. The expansion bounds were approved on 2026-12-23 (`status: approved`, the
only status accepted): one request per segment, three groups per request, twelve additional group
occurrences per question.
"""
import math
import pathlib
import re

import yaml

from src.retrieve.bm25 import BM25Params
from src.retrieve.contracts import EligibilityConfig
from src.retrieve.fusion import FusionParams

ROOT = pathlib.Path(__file__).resolve().parents[2]
_HEX40 = re.compile(r"[0-9a-f]{40}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
CONFIG_PATH = ROOT / "config.yaml"

SCHEMA = {
    "eligibility": str,
    "dense": {"budget": int},
    "bm25": {"budget": int, "k1": float, "b": float, "epsilon": float},
    "fusion": {"method": str, "rrf_k": int, "dense_weight": float, "bm25_weight": float,
               "fused_budget": int},
    "named_document_minimum": int,
    "group_score_tolerance": float,
    "excluded_evidence": {"limit": int, "per_document": int},
    "rerank": {"model": str, "revision": str, "weights_file": str, "weights_sha256": str,
               "tokenizer_sha256": str, "device": str, "dtype": str, "threads": int,
               "batch_size": int, "max_length": int, "truncation": bool, "input": str,
               "score": str, "ordinary_budget": int, "extended_budget": int,
               "score_reuse": str, "over_length": str},
    "annotate": {"registry": str, "registry_enabled": bool, "chain_depth": int},
    "evidence": {"ordinary_budget": int, "extended_budget": int, "context_budget": int,
                 "s5_selection": str,
                 "expansion": {"status": str, "max_requests_per_segment": int,
                               "max_groups_per_request": int, "max_groups_per_question": int}},
}
EVIDENCE_IMPLEMENTED = {"s5_selection": "fused_rank_order"}
EXPANSION_STATUSES = ("approved",)   # approved 2026-12-23 (S8-B brief, 2A)

# The one execution S7 implements (D-S6b to D-S6f). Any other value is refused, not ignored.
RERANK_IMPLEMENTED = {"device": "cpu", "dtype": "float32", "batch_size": 1, "truncation": False,
                      "input": "question_and_searchentry_text", "score": "raw_logit",
                      "score_reuse": "query_scoped", "over_length": "pieces_then_unscored",
                      "weights_file": "model.safetensors"}
POSITION_LIMIT = 8192   # bge-reranker-v2-m3: max_position_embeddings 8194 - pad id 1 - 1 (F22)


class SettingsError(ValueError):
    """The retrieval settings are missing, malformed or out of range."""


def _shape(block, schema, where):
    if not isinstance(block, dict):
        raise SettingsError(f"{where} must be a mapping")
    missing = sorted(set(schema) - set(block))
    unknown = sorted(set(block) - set(schema))
    if missing:
        raise SettingsError(f"{where}: missing {missing}")
    if unknown:
        raise SettingsError(f"{where}: unknown {unknown} (only implemented settings are read)")
    for k, t in schema.items():
        v = block[k]
        if isinstance(t, dict):
            _shape(v, t, f"{where}.{k}")
        elif t is int:
            if type(v) is not int:
                raise SettingsError(f"{where}.{k} must be an integer, got {v!r}")
        elif t is float:
            if type(v) not in (int, float) or isinstance(v, bool) or not math.isfinite(v):
                raise SettingsError(f"{where}.{k} must be a finite number, got {v!r}")
        elif t is bool:
            if type(v) is not bool:
                raise SettingsError(f"{where}.{k} must be true or false, got {v!r}")
        elif type(v) is not t:
            raise SettingsError(f"{where}.{k} must be {t.__name__}, got {v!r}")


def _ranges(r):
    def need(ok, msg):
        if not ok:
            raise SettingsError(f"retrieve: {msg}")
    try:
        EligibilityConfig(r["eligibility"])
    except ValueError:
        raise SettingsError(f"retrieve.eligibility {r['eligibility']!r} is not a configuration "
                            f"({', '.join(c.value for c in EligibilityConfig)})") from None
    need(r["dense"]["budget"] >= 1, "dense.budget must be at least 1")
    need(r["bm25"]["budget"] >= 1, "bm25.budget must be at least 1")
    need(r["bm25"]["k1"] >= 0, "bm25.k1 must be non-negative")
    need(0 <= r["bm25"]["b"] <= 1, "bm25.b must lie in [0, 1]")
    need(r["bm25"]["epsilon"] >= 0, "bm25.epsilon must be non-negative")
    need(r["fusion"]["method"] == "rrf", "fusion.method must be 'rrf' (the only one implemented)")
    need(r["fusion"]["rrf_k"] >= 1, "fusion.rrf_k must be at least 1")
    need(r["fusion"]["dense_weight"] > 0 and r["fusion"]["bm25_weight"] > 0,
         "fusion weights must be positive")
    need(1 <= r["fusion"]["fused_budget"] <= r["dense"]["budget"] + r["bm25"]["budget"],
         "fusion.fused_budget must lie between 1 and dense.budget + bm25.budget")
    need(r["named_document_minimum"] >= 0, "named_document_minimum must be non-negative")
    need(0 < r["group_score_tolerance"] < 1e-3, "group_score_tolerance must lie in (0, 1e-3)")
    need(r["excluded_evidence"]["limit"] >= 0 and r["excluded_evidence"]["per_document"] >= 0,
         "excluded_evidence limits must be non-negative")
    rr = r["rerank"]
    for k, v in RERANK_IMPLEMENTED.items():
        need(rr[k] == v and type(rr[k]) is type(v), f"rerank.{k} must be {v!r} (the only one implemented)")
    need(bool(rr["model"].strip()), "rerank.model must be named")
    need(_HEX40.fullmatch(rr["revision"]) is not None, "rerank.revision must be a 40-hex commit")
    for k in ("weights_sha256", "tokenizer_sha256"):
        need(_HEX64.fullmatch(rr[k]) is not None, f"rerank.{k} must be a 64-hex SHA-256")
    need(1 <= rr["threads"] <= 256, "rerank.threads must lie in [1, 256]")
    need(16 <= rr["max_length"] <= POSITION_LIMIT,
         f"rerank.max_length must lie in [16, {POSITION_LIMIT}] (the model's position limit)")
    need(1 <= rr["ordinary_budget"] < rr["extended_budget"],
         "rerank budgets need 1 <= ordinary_budget < extended_budget")
    need(rr["extended_budget"] <= r["fusion"]["fused_budget"],
         "rerank.extended_budget cannot exceed fusion.fused_budget")
    an = r["annotate"]
    need(an["registry"].endswith(".jsonl") and not pathlib.PurePosixPath(an["registry"]).is_absolute()
         and ".." not in pathlib.PurePosixPath(an["registry"]).parts,
         "annotate.registry must be a relative .jsonl path inside the project")
    need(1 <= an["chain_depth"] <= 20, "annotate.chain_depth must lie in [1, 20]")
    ev = r["evidence"]
    need(ev["ordinary_budget"] == rr["ordinary_budget"] and ev["extended_budget"] == rr["extended_budget"],
         "evidence budgets must equal the approved rerank budgets (the S5-only policy uses the same)")
    need(1 <= ev["context_budget"] <= r["fusion"]["fused_budget"],
         "evidence.context_budget must lie between 1 and fusion.fused_budget")
    for k, v in EVIDENCE_IMPLEMENTED.items():
        need(ev[k] == v, f"evidence.{k} must be {v!r} (the only one implemented)")
    ex = ev["expansion"]
    need(ex["status"] in EXPANSION_STATUSES, f"evidence.expansion.status must be one of {EXPANSION_STATUSES}")
    need(0 <= ex["max_requests_per_segment"] <= 3, "evidence.expansion.max_requests_per_segment must lie in [0, 3]")
    need(1 <= ex["max_groups_per_request"] <= 8, "evidence.expansion.max_groups_per_request must lie in [1, 8]")
    need(ex["max_groups_per_request"] <= ex["max_groups_per_question"] <= 24,
         "evidence.expansion.max_groups_per_question must lie between max_groups_per_request and 24")


def validate(block):
    """The validated `retrieve` block, or `SettingsError`."""
    _shape(block, SCHEMA, "retrieve")
    _ranges(block)
    return block


def read_block(path=CONFIG_PATH):
    data = yaml.safe_load(pathlib.Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "retrieve" not in data:
        raise SettingsError(f"{path} has no retrieve block")
    return data["retrieve"]


def from_block(block):
    """A `search.RetrievalConfig` from a validated block."""
    from src.retrieve.search import RetrievalConfig
    r = validate(block)
    f = r["fusion"]
    return RetrievalConfig(
        eligibility=EligibilityConfig(r["eligibility"]),
        fusion=FusionParams(dense_budget=r["dense"]["budget"], bm25_budget=r["bm25"]["budget"],
                            rrf_k=f["rrf_k"], dense_weight=float(f["dense_weight"]),
                            bm25_weight=float(f["bm25_weight"]), fused_budget=f["fused_budget"],
                            forced_per_document=r["named_document_minimum"],
                            group_score_tolerance=float(r["group_score_tolerance"])),
        bm25=BM25Params(k1=float(r["bm25"]["k1"]), b=float(r["bm25"]["b"]),
                        epsilon=float(r["bm25"]["epsilon"])),
        excluded_limit=r["excluded_evidence"]["limit"],
        excluded_per_document=r["excluded_evidence"]["per_document"],
        source="config.yaml:retrieve")


def load(path=CONFIG_PATH):
    """The approved retrieval settings, from `config.yaml`."""
    return from_block(read_block(path))


def read_models(path=CONFIG_PATH):
    data = yaml.safe_load(pathlib.Path(path).read_text(encoding="utf-8"))
    return (data or {}).get("models") or {}


def rerank_from_block(block, models=None):
    """A `rerank_model.RerankConfig` from a validated `retrieve` block. `models`, when given, is
    the `models` block, whose `reranker` must name the same model."""
    from src.retrieve.rerank_model import RerankConfig
    rr = validate(block)["rerank"]
    if models is not None and models.get("reranker") != rr["model"]:
        raise SettingsError(f"models.reranker {models.get('reranker')!r} is not retrieve.rerank.model "
                            f"{rr['model']!r}")
    return RerankConfig(**rr, source="config.yaml:retrieve.rerank")


def load_rerank(path=CONFIG_PATH):
    """The approved S7 reranking settings, from `config.yaml`."""
    return rerank_from_block(read_block(path), read_models(path))


def annotate_from_block(block):
    """An `annotate.AnnotateConfig` from a validated `retrieve` block."""
    from src.retrieve.annotate import AnnotateConfig
    an = validate(block)["annotate"]
    return AnnotateConfig(registry=an["registry"], registry_enabled=an["registry_enabled"],
                          chain_depth=an["chain_depth"], source="config.yaml:retrieve.annotate")


def load_annotate(path=CONFIG_PATH):
    """The S6 annotation settings, from `config.yaml`."""
    return annotate_from_block(read_block(path))


def evidence_from_block(block):
    """A `src.generate.evidence.EvidenceConfig` from a validated `retrieve` block."""
    from src.generate.evidence import EvidenceConfig
    ev = validate(block)["evidence"]
    ex = ev["expansion"]
    return EvidenceConfig(ordinary_budget=ev["ordinary_budget"], extended_budget=ev["extended_budget"],
                          context_budget=ev["context_budget"], s5_selection=ev["s5_selection"],
                          expansion_status=ex["status"],
                          expansion_max_requests_per_segment=ex["max_requests_per_segment"],
                          expansion_max_groups_per_request=ex["max_groups_per_request"],
                          expansion_max_groups_per_question=ex["max_groups_per_question"],
                          source="config.yaml:retrieve.evidence")


def load_evidence(path=CONFIG_PATH):
    """The S8-A evidence-preparation settings, from `config.yaml`."""
    return evidence_from_block(read_block(path))
