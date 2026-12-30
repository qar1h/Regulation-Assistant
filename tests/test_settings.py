"""S5 review: one authoritative source of retrieval settings (`config.yaml` `retrieve:`).

What is shown:

- `config.yaml` holds the approved S5 values, and `settings.load()` returns exactly them
- the code holds no second set: `FusionParams`, `BM25Params` and `RetrievalConfig` have no
  default values, and `Retriever` without a config uses `settings.load()`
- every key is required, an unknown key is refused, and types and ranges are checked
- the `not_implemented` block (generation) is never read and changes nothing
- S7 reranking (`retrieve.rerank`): the approved values, the same strict validation, only the
  implemented execution accepted, its own fingerprint (the S5 fingerprint does not move),
  `models.reranker` in agreement, and no reranking entry left in `not_implemented`
- the settings are reproducible: the same file gives the same fingerprint, and a changed value a
  different one
- the `index` and `models` blocks agree with the code that builds and reads the index

    ./venv/Scripts/python.exe -m tests.test_settings
"""
import copy
import dataclasses
import pathlib
import sys
import tempfile

import yaml

sys.path.insert(0, ".")
from src.index import build_index as X                                     # noqa: E402
from src.index import embed                                                # noqa: E402
from src.retrieve import search as S                                       # noqa: E402
from src.retrieve import settings as ST                                    # noqa: E402
from src.retrieve.bm25 import BM25Params                                   # noqa: E402
from src.retrieve.contracts import EligibilityConfig                       # noqa: E402
from src.retrieve.fusion import FusionParams                               # noqa: E402

APPROVED = {"eligibility": EligibilityConfig.DATES_AND_GRAPH, "dense_budget": 50, "bm25_budget": 50,
            "rrf_k": 60, "dense_weight": 1.0, "bm25_weight": 1.0, "fused_budget": 30,
            "forced_per_document": 5, "k1": 1.5, "b": 0.75, "epsilon": 0.25,
            "excluded_limit": 10, "excluded_per_document": 5}


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    def refused(label, block):
        try:
            ST.validate(block)
            check(label, "accepted", "SettingsError")
        except ST.SettingsError:
            check(label, "SettingsError", "SettingsError")

    print("the approved values, from config.yaml")
    c = ST.load()
    got = {"eligibility": c.eligibility, "dense_budget": c.fusion.dense_budget,
           "bm25_budget": c.fusion.bm25_budget, "rrf_k": c.fusion.rrf_k,
           "dense_weight": c.fusion.dense_weight, "bm25_weight": c.fusion.bm25_weight,
           "fused_budget": c.fusion.fused_budget, "forced_per_document": c.fusion.forced_per_document,
           "k1": c.bm25.k1, "b": c.bm25.b, "epsilon": c.bm25.epsilon,
           "excluded_limit": c.excluded_limit, "excluded_per_document": c.excluded_per_document}
    check("dense 50, BM25 50, RRF k=60, equal weights, fused 30, named minimum 5, dates_and_graph, "
          "BM25 1.5/0.75/0.25, excluded 10/5", got, APPROVED)
    check("the source is recorded", c.source, "config.yaml:retrieve")
    check("the default configuration is not a labelled sensitivity one",
          c.to_dict()["eligibility_labelled"], False)

    print("no second set of defaults in the code")
    for cls in (FusionParams, BM25Params, S.RetrievalConfig):
        check(f"{cls.__name__} has no default values",
              [f.name for f in dataclasses.fields(cls) if f.default is not dataclasses.MISSING
               or f.default_factory is not dataclasses.MISSING], [])
    r = S.Retriever(None, None, None)
    check("a Retriever without a config uses settings.load()", r.config.fingerprint, c.fingerprint)

    print("validation")
    block = ST.read_block()
    ST.validate(copy.deepcopy(block))
    check("the file's block validates", True)
    b = copy.deepcopy(block); del b["fusion"]["rrf_k"]
    refused("a missing key is refused (no fallback to a code default)", b)
    b = copy.deepcopy(block); b["rerank_top_k"] = 5
    refused("an unknown key is refused (no unimplemented setting is activated)", b)
    b = copy.deepcopy(block); b["fusion"]["cross_encoder"] = "bge-reranker"
    refused("an unknown nested key is refused", b)
    for path, value, label in (
            (("dense", "budget"), 50.0, "a float budget"), (("dense", "budget"), True, "a boolean budget"),
            (("fusion", "rrf_k"), "60", "a string rrf_k"), (("bm25", "b"), float("nan"), "b = NaN"),
            (("bm25", "b"), 1.5, "b outside [0, 1]"), (("bm25", "k1"), -0.1, "negative k1"),
            (("fusion", "rrf_k"), 0, "rrf_k 0"), (("fusion", "dense_weight"), 0.0, "a zero weight"),
            (("fusion", "fused_budget"), 101, "a fused budget above dense + BM25"),
            (("fusion", "method"), "linear", "a fusion method not implemented"),
            (("eligibility",), "dates_and_graphs", "an unknown eligibility configuration"),
            (("named_document_minimum",), -1, "a negative named minimum"),
            (("group_score_tolerance",), 0.0, "a zero tolerance"),
            (("excluded_evidence", "limit"), -1, "a negative excluded limit")):
        b = copy.deepcopy(block)
        t = b
        for k in path[:-1]:
            t = t[k]
        t[path[-1]] = value
        refused(f"{label} is refused", b)

    print("reproducible, and only the retrieve block is read")
    check("two loads give the same fingerprint", ST.load().fingerprint, c.fingerprint)
    changed = dataclasses.replace(c, fusion=dataclasses.replace(c.fusion, fused_budget=20))
    check("a changed value changes the fingerprint", changed.fingerprint != c.fingerprint, True)
    full = yaml.safe_load(pathlib.Path(ST.CONFIG_PATH).read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        f = full.copy()
        f["not_implemented"] = {"rerank": {"top_k_rerank": 99}, "generation": {"remember_pruned": False}}
        f["eval"] = {"n_questions": 1}
        q = pathlib.Path(tmp) / "config.yaml"
        q.write_text(yaml.safe_dump(f), encoding="utf-8")
        check("changing the not_implemented and eval blocks changes no retrieval setting",
              ST.load(q).fingerprint, c.fingerprint)
        f = copy.deepcopy(full)
        f["retrieve"]["bm25"]["k1"] = 1.2
        q.write_text(yaml.safe_dump(f), encoding="utf-8")
        check("changing a retrieve value is picked up", ST.load(q).bm25.k1, 1.2)
    check("the result records the settings and their fingerprint",
          (c.to_dict()["fingerprint"], c.to_dict()["fusion"]["rrf_k"]), (c.fingerprint, 60))

    print("S7 reranking settings (retrieve.rerank)")
    rr = ST.load_rerank()
    check("the approved reranking values, from config.yaml",
          rr.values(), {"model": "BAAI/bge-reranker-v2-m3",
                        "revision": "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
                        "weights_file": "model.safetensors",
                        "weights_sha256": "d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286",
                        "tokenizer_sha256": "69564b696052886ed0ac63fa393e928384e0f8caada38c1f4864a9bfbf379c15",
                        "device": "cpu", "dtype": "float32", "threads": 8, "batch_size": 1,
                        "max_length": 2048, "truncation": False,
                        "input": "question_and_searchentry_text", "score": "raw_logit",
                        "ordinary_budget": 5, "extended_budget": 8, "score_reuse": "query_scoped",
                        "over_length": "pieces_then_unscored"})
    check("its source is recorded", rr.source, "config.yaml:retrieve.rerank")
    from src.retrieve.rerank_model import RerankConfig
    check("RerankConfig has no default values",
          [f.name for f in dataclasses.fields(RerankConfig) if f.default is not dataclasses.MISSING
           or f.default_factory is not dataclasses.MISSING], [])
    check("models.reranker names the same model", full["models"]["reranker"], rr.model)
    check("no reranking entry is left in not_implemented; generation stays there",
          ("rerank" in full["not_implemented"], "generation" in full["not_implemented"]), (False, True))
    b = copy.deepcopy(block); del b["rerank"]
    refused("a missing rerank block is refused", b)
    b = copy.deepcopy(block); del b["rerank"]["max_length"]
    refused("a missing rerank key is refused (no code default)", b)
    b = copy.deepcopy(block); b["rerank"]["threshold"] = 0.5
    refused("an unknown rerank key (a threshold) is refused", b)
    for key, value, label in (
            ("device", "cuda", "GPU execution"), ("dtype", "float16", "half precision"),
            ("dtype", "int8", "quantisation"), ("batch_size", 8, "batch size 8"),
            ("truncation", True, "truncation"), ("truncation", "false", "a string for a boolean"),
            ("input", "title_header_and_text", "a header in the input"), ("score", "sigmoid", "a sigmoid score"),
            ("score_reuse", "persistent", "persistent score storage"),
            ("over_length", "truncate", "truncation as the over-length policy"),
            ("weights_file", "pytorch_model.bin", "another weights format"),
            ("max_length", 9000, "a limit above the position limit"), ("max_length", 0, "a zero limit"),
            ("max_length", 2048.0, "a float limit"), ("threads", 0, "zero threads"),
            ("ordinary_budget", 8, "ordinary budget equal to the extended one"),
            ("ordinary_budget", 0, "a zero ordinary budget"), ("extended_budget", 31, "an extended budget above the pool"),
            ("revision", "main", "a branch name for the revision"), ("weights_sha256", "abc", "a short hash"),
            ("model", " ", "an empty model name")):
        b = copy.deepcopy(block)
        b["rerank"][key] = value
        refused(f"rerank: {label} is refused", b)
    with tempfile.TemporaryDirectory() as tmp:
        q = pathlib.Path(tmp) / "config.yaml"
        f = copy.deepcopy(full)
        f["models"]["reranker"] = "BAAI/bge-reranker-large"
        q.write_text(yaml.safe_dump(f), encoding="utf-8")
        try:
            ST.load_rerank(q)
            check("a models.reranker that disagrees is refused", "accepted", "SettingsError")
        except ST.SettingsError:
            check("a models.reranker that disagrees is refused", True)
        f = copy.deepcopy(full)
        f["retrieve"]["rerank"]["ordinary_budget"] = 4
        f["retrieve"]["evidence"]["ordinary_budget"] = 4     # S8-A budgets must equal S7's
        q.write_text(yaml.safe_dump(f), encoding="utf-8")
        check("a changed rerank value changes the rerank fingerprint, not the S5 one",
              (ST.load_rerank(q).fingerprint != rr.fingerprint, ST.load(q).fingerprint), (True, c.fingerprint))
    check("two loads give the same rerank fingerprint", ST.load_rerank().fingerprint, rr.fingerprint)

    print("S8-A evidence settings (retrieve.evidence)")
    ev = ST.load_evidence()
    check("the approved evidence values, from config.yaml",
          {k: v for k, v in ev.to_dict().items() if k != "source"},
          {"ordinary_budget": 5, "extended_budget": 8, "context_budget": 8, "s5_selection": "fused_rank_order",
           "expansion_status": "approved", "expansion_max_requests_per_segment": 1,
           "expansion_max_groups_per_request": 3, "expansion_max_groups_per_question": 12})
    check("its source is recorded", ev.source, "config.yaml:retrieve.evidence")
    from src.generate.evidence import EvidenceConfig
    check("EvidenceConfig has no default values",
          [f.name for f in dataclasses.fields(EvidenceConfig) if f.default is not dataclasses.MISSING
           or f.default_factory is not dataclasses.MISSING], [])
    b = copy.deepcopy(block); del b["evidence"]
    refused("a missing evidence block is refused", b)
    b = copy.deepcopy(block); del b["evidence"]["expansion"]["max_groups_per_question"]
    refused("a missing question-level expansion limit is refused", b)
    b = copy.deepcopy(block); b["evidence"]["token_budget"] = 4000
    refused("an unknown evidence key (a token budget) is refused", b)
    for path, value, label in (
            (("ordinary_budget",), 4, "an ordinary budget that differs from S7's"),
            (("extended_budget",), 9, "an extended budget that differs from S7's"),
            (("context_budget",), 0, "a zero context budget"), (("context_budget",), 31, "a context budget above the pool"),
            (("s5_selection",), "dense_rank_order", "an S5 policy not implemented"),
            (("expansion", "status"), "proposed", "an expansion status other than approved"),
            (("expansion", "max_groups_per_question"), 2, "a question limit below the per-request limit"),
            (("expansion", "max_groups_per_question"), 25, "a question limit above 24"),
            (("expansion", "max_requests_per_segment"), 4, "more than 3 requests per segment"),
            (("expansion", "max_groups_per_request"), 0, "zero groups per request"),
            (("expansion", "max_groups_per_request"), 9, "more than 8 groups per request")):
        b = copy.deepcopy(block)
        t = b["evidence"]
        for k in path[:-1]:
            t = t[k]
        t[path[-1]] = value
        refused(f"evidence: {label} is refused", b)
    check("two loads give the same evidence fingerprint", ST.load_evidence().fingerprint, ev.fingerprint)

    print("index and model blocks agree with the code")
    idx = full["index"]
    check("collection and local path are build_index's",
          (idx["collection"], (X.ROOT / idx["path"]).resolve()), (X.COLLECTION, X.QDRANT_DIR.resolve()))
    check("embedding model and dimension are the approved embedding configuration's",
          (full["models"]["embedding"], idx["vector_size"]),
          (embed.EmbeddingConfig.local().model_id, embed.EmbeddingConfig.local().dimension))

    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
