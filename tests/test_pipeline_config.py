"""The named configurations of the pipeline (S9): read whole, checked, and never replaced by another one. No model.

    python -m tests.test_pipeline_config
"""
import copy
import dataclasses

from src import pipeline_config as PC
from src.generate.component2 import MODEL


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:1200] + f"\n     want {want!r}"[:900]))

    def why(f, kind=PC.ConfigurationError):
        try:
            f()
            return None
        except kind as e:
            return str(e)
    block = PC.read_block()
    get = lambda n: PC.resolve(n)
    print("the configurations of the plan")
    rows = {n: (get(n).row, get(n).run_kind.value, get(n).eligibility.value, get(n).date_reading, get(n).reranker, get(n).registry, get(n).stops_after) for n in PC.names() if block["configurations"][n]["available"]}
    check("each differs from the one before it in one thing", rows, {
        "date_filter": ("2", "headline", "dates_only", "snapshot", False, True, "evidence"),
        "graph_closure": ("3", "headline", "dates_and_graph", "snapshot", False, True, "evidence"),
        "reranked": ("4", "headline", "dates_and_graph", "snapshot", True, True, "evidence"),
        "question_dates": ("5", "headline", "dates_and_graph", "question", True, True, "evidence"),
        "final": ("6", "headline", "dates_and_graph", "question", True, True, "answer"),
        "given_date": ("5", "diagnostic", "dates_and_graph", "given", True, True, "evidence"),
        "without_registry": ("6", "diagnostic", "dates_and_graph", "question", True, False, "answer"),
        "assumed_dates": ("6", "labelled_assumption", "dates_and_graph_assumed_dates", "question", True, True, "answer"),
        "unverified_closures": ("6", "sensitivity", "sensitivity_unverified_closures", "question", True, True, "answer")})
    print("nothing is chosen for the caller")
    check("no name, an empty name and an unknown one are refused", [bool(why(lambda n=n: PC.resolve(n))) for n in (None, "", "finale", "Final")], [True] * 4)
    check("the refusal names what exists", "final" in why(lambda: PC.resolve("finale")))
    check("the baseline is not run here, and the refusal says where it is", "src/baseline" in (why(lambda: PC.resolve("vanilla"), PC.ConfigurationUnavailable) or ""))
    check("the row without any date filter is refused until it has its own index", "index" in (why(lambda: PC.resolve("without_time"), PC.ConfigurationUnavailable) or ""))

    print("a wrong file is refused")

    def with_(f):
        b = copy.deepcopy(block)
        f(b)
        return bool(why(lambda: PC.resolve("final", b)))
    c = lambda b: b["configurations"]["final"]
    check("a missing key, an unknown key, a wrong type, an unknown value", [with_(lambda b: c(b).pop("reranker")), with_(lambda b: c(b).update(rerank=True)), with_(lambda b: c(b).update(reranker="yes")), with_(lambda b: c(b).update(eligibility="dates"))], [True] * 4)
    check("an assumption, an unproved closure, a given date and a registry that is off cannot be a headline",
          [with_(lambda b: b["configurations"][n].update(run_kind="headline")) for n in ("assumed_dates", "unverified_closures", "given_date", "without_registry")], [True] * 4)
    check("a label without its assumption is refused too", with_(lambda b: c(b).update(run_kind="labelled_assumption")))
    check("a mistake in another configuration is not passed over", with_(lambda b: b["configurations"]["date_filter"].update(date_reading="guess")))
    check("another language model than the one of the component is refused", with_(lambda b: b["generation"].update(model="qwen3:8b")))
    check("generation without a rule for heat allows one request", with_(lambda b: b["generation"].update(max_requests=5)))
    print("identity")
    a = get("final")
    check("a configuration has a fingerprint of its own values", (a.fingerprint == get("final").fingerprint, len({get(n).fingerprint for n in rows})), (True, len(rows)))
    check("a changed value changes it", dataclasses.replace(a, reranker=False).fingerprint != a.fingerprint)
    check("the model is the one of the component", block["generation"]["model"], MODEL)
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
