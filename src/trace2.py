"""Local traces with a rule for the words of the question (`TRACE2_VERSION`). The twelve stages, the scrubbing and the checker are those of
`src/trace.py`, which stays as it was accepted.

| Purpose (`operations.yaml`) | Kept |
|---|---|
| `development`, `evaluation`, and `debugging` with its switch | the question as asked and its hash; every other field |
| `interactive`, and a trace without a purpose | the hash and the length of the question. **Texts only from a closed list of fields** |

**Hash only means that no field can bring the question back.** Prompt, raw output, statements, explanations of a check, quoted dates and names,
error messages and the answer can all repeat it. So `KEEP` names the fields whose text comes from the program or from the circulars, and
the text of every other field, also of one that is added later, becomes `<withheld sha256:... chars:n>`. Numbers stay.

What stays can still show the *subject*: days, groups, circulars named or found. That is needed to find a fault. A hash of a short question
can be found by guessing. Both are limits of the approved rule, not faults of this module.
"""
import hashlib
import json
import re

from src import trace as _T1
from src.trace import FOLDER, ROOT, STAGES, STATUS, check, scrub  # noqa: F401 (offered here for the pipeline)

TRACE_VERSION = TRACE2_VERSION = "s91-trace-2"
# whole blocks that the program writes before or without looking at the question
TREES = frozenset(("components", "artifacts", "models", "configuration", "privacy", "settings", "scorer", "registry", "fingerprints", "model_events", "options", "versions", "runtime", "precedence", "never_a_reason", "relationships", "format", "thermal"))
KEEP = frozenset("""trace_version trace_id started_at state question_sha256 reference_date ui_date stage status timed_within status_of_the_question intent intent_candidates issue
 kind category polarity granularity start end first last role date_source read_by endpoints date_limits limits problem anchor given_by_the_caller segment_id segment_ids search_key setting config rule applicable_rule_support
 unit_id entry_id entry_ids chunk_id row_id row_ids card_id citation_id citation_ids clause_ref reason_date basis as_of search_date tokenizer implementation text_hash text_hashes origin forced_reasons mandatory_reasons band scope
 code severity staleness outcome check field decision periods cites sources support part written_by method order note structural_status coverage compare_from compare_to semantic_sufficiency semantic_support material_omission meaning
 done_reason request_sha256 status_layer_sha256 relation_type relationship_id path expansion_status sources_allowed can_cite cards supporting_cards drafts retrieval_state refusal_code_candidate run_kind stopped_after model version name
 reranker supports validity reason halt safety_monitoring_lost source_id last_day standing""".split())
# texts with a fixed wording in these stages, and with words of the question elsewhere
ONLY_IN = {"detail": ("evidence_preparation", "retrieval"), "reference": ("eligibility",), "sentence": ("eligibility",), "end_stated_in": ("eligibility",)}
FIXED = frozenset(("safety_interruption", "refused_before_load", "runtime_not_enabled", "input_too_large"))       # codes whose detail the runtime writes itself


def withheld(s):
    return f"<withheld sha256:{hashlib.sha256(s.encode('utf-8')).hexdigest()[:16]} chars:{len(s)}>"


def _kind(s):
    """`ValueError: ...` -> the kind of the error, and the rest withheld."""
    m = re.match(r"([A-Za-z_]\w*)(: )", s)
    return f"{m[1]} {withheld(s[m.end():])}" if m else withheld(s)


def _hide(x, path, stage=None):
    """`path`: the keys above `x`. The last one decides."""
    if isinstance(x, dict):
        if path[-1:] == ("stages",):
            stage = x["stage"]
        return {k: v if k in TREES else _hide(v, (*path, k), stage) for k, v in x.items()}
    if isinstance(x, list):
        return [_hide(v, path, stage) for v in x]
    if not isinstance(x, str):
        return x
    key = path[-1]
    if "expansion_requests" in path and key == "reason":             # written by the caller
        return withheld(x)
    if key == "error":
        return _kind(x)
    if key == "date_basis":
        return x.split(":")[0]
    return x if key in KEEP or stage in ONLY_IN.get(key, ()) else withheld(x)


class Trace(_T1.Trace):
    def __init__(self, question, configuration, **about):
        super().__init__(question, configuration, **about)
        rule = (configuration or {}).get("tracing") or {"purpose": None, "question": "hash_only", "source": "no purpose was given"}
        q = self.data["question"]
        self.data.update(trace_version=TRACE_VERSION, question_sha256=hashlib.sha256(q.encode("utf-8", "surrogatepass")).hexdigest(), question_chars=len(q), privacy=dict(rule))
        self.keeps_text = rule["question"] == "text_and_hash"

    def record(self):
        if self.keeps_text:
            return super().record()
        d = json.loads(json.dumps(self.data, ensure_ascii=False, default=str))
        d["question"] = None
        fixed = {x["stage"]: x["detail"] for x in d["stages"] if x.get("code") in FIXED and isinstance(x.get("detail"), str)}
        d = _hide(d, ())
        for x in d["stages"]:
            if x["stage"] in fixed:
                x["detail"] = fixed[x["stage"]]
        return scrub(d)
