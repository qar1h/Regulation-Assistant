"""S8-B: the alternative paging rule, RECORD ONLY (`RULE_VERSION`).

    PR.assess(samples)["signals"]       # what the rule would have said about a finished run

The active protection is unchanged: 10 samples over 2,000 pages input/s in total, however long the
answer is, stops a run. B01 tripped it with 24 short bursts, none longer than 3 s, while 9 GB of RAM
was free. This rule asks for persistence or for a second sign of memory pressure instead. It reads a
finished series and returns a description. It holds no handle on a model, and nothing that guards a
run may import it until a comparison over real runs has been reviewed.

| signal | condition, for `RUN_S` consecutive one-second readings |
|---|---|
| `sustained_page_input` | pages input/s above the active rule's 2,000 |
| `page_file_growing` | page-file use never falls and ends higher, while pages are written out in every reading |
| `model_hard_faults_rising` | the model process's own hard faults higher than one second before |
| `low_memory_notification` | Windows' low-memory notice stays on |

`not_collected` means that nothing measured it; it is never reported as quiet, and one such signal makes
the whole assessment `incomplete`. Records made before 2026-12-27 lack the last two signals. The numbers
are starting points, not findings.
"""
RULE_VERSION = "s8b-paging-rule-proposal-1"
PAGES_INPUT_PER_S = 2000        # the active threshold, so that the two rules differ only in persistence
RUN_S = 10
MAX_GAP_S = 2.5                 # readings further apart than this are not consecutive

SIGNALS = {
    "sustained_page_input": (("pages_input_per_s",), lambda a, b: b["pages_input_per_s"] > PAGES_INPUT_PER_S, None),
    "page_file_growing": (("page_file_usage", "pages_output_per_s"),
                          lambda a, b: b["pages_output_per_s"] > 0 and (a is None or b["page_file_usage"] >= a["page_file_usage"]),
                          lambda run: run[-1]["page_file_usage"] > run[0]["page_file_usage"]),
    "model_hard_faults_rising": (("model_hard_faults_per_s",),
                                 lambda a, b: a is None or b["model_hard_faults_per_s"] > a["model_hard_faults_per_s"], None),
    "low_memory_notification": (("low_memory_notification",), lambda a, b: b["low_memory_notification"] is True, None),
}


def _longest(samples, fields, holds, extra):
    """(longest run that also meets `extra`, when a run of RUN_S was first reached)."""
    best, first, run = 0, None, []
    for s in samples:
        if any(s.get(f) is None for f in fields):
            run = []
            continue
        prev = run[-1] if run and s["t"] - run[-1]["t"] <= MAX_GAP_S else None
        if prev is None:
            run = []
        if holds(prev, s):
            run.append(s)
        else:
            run = [s] if holds(None, s) else []
        if extra is None or (len(run) > 1 and extra(run)):
            best = max(best, len(run))
            if len(run) >= RUN_S and first is None:
                first = s["t"]
    return best, first


def assess(samples):
    out = {}
    for name, (fields, holds, extra) in SIGNALS.items():
        have = [s for s in samples if all(s.get(f) is not None for f in fields)]
        if not have:
            out[name] = {"state": "not_collected"}
            continue
        best, first = _longest(samples, fields, holds, extra)
        out[name] = {"state": "signal" if best >= RUN_S else "quiet", "longest_run": best, "first_signal_t": first,
                     "missing_readings": len(samples) - len(have)}
    gaps = [k for k, v in out.items() if v["state"] == "not_collected"]
    hit = any(v["state"] == "signal" for v in out.values())
    return {"rule_version": RULE_VERSION, "mode": "record_only", "samples": len(samples),
            "assessment": "incomplete" if gaps else "complete", "not_collected": gaps,
            "would_stop": True if hit else None if gaps else False, "signals": out}


def from_monitor(record, start, end):
    """The Windows stream of a saved monitor file between two phase marks, in this rule's terms."""
    marks, extra = dict(map(tuple, record["marks"])), record["streams"].get("paging", [])

    def near(t, field):
        """The reading taken closest to `t`, if one was taken within a second."""
        x = min(extra, key=lambda r: abs(r["t"] - t), default=None)
        return x.get(field) if x and abs(x["t"] - t) <= 1.0 else None
    return [{"t": r["t"], "pages_input_per_s": r.get("pages_input_per_s"), "pages_output_per_s": r.get("pages_output_per_s"),
             "page_file_usage": r.get("page_file_usage_pct"), "model_hard_faults_per_s": near(r["t"], "model_hard_faults_per_s"),
             "low_memory_notification": near(r["t"], "low_memory_notification")}
            for r in record["streams"]["windows"] if marks[start] <= r["t"] < marks[end]]
