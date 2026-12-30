"""Sentences copied from the stored evidence, and the same sentences with one figure changed.

A sentence in its source's own words, cited to that source, must not be rejected. A changed figure must be."""
import collections
import re

from src.generate import claim_check as CC

_END = re.compile(r"(?<=[a-z)\]”’]\.)\s+(?=[A-Z(])|\n")
_FIGURE = re.compile(r"(?<![\w/.,-])(\d+(?:\.\d+)?)(?=\s*(?:%|per ?cent|crore|lakh|days|months|years))")


def measure(cases):
    """(counts, rejected quotations, accepted changes)."""
    n, rejected, accepted, seen = collections.Counter(), [], [], set()
    for cid, c in cases.items():
        ev = CC.Evidence(c["generation_input"], c["scope_labels"], c["relation_labels"], c["record_names"])
        for s, x in ev.sources.items():
            for q in map(str.strip, _END.split(x["text"])):
                k = (q, x["document_id"], x["segment_id"])
                if not 40 <= len(q) <= 240 or k in seen:
                    continue
                seen.add(k)
                r = CC.check_item(ev, "claims", q, [s])
                n["quoted"] += 1
                n["quoted_" + r["outcome"]] += 1
                if r["outcome"] == "violation":
                    rejected.append((cid, s, q))
                m = _FIGURE.search(q)
                if m:
                    y = q[:m.start(1)] + str(int(float(m[1])) + 37) + q[m.end(1):]
                    n["changed_figure"] += 1
                    if CC.check_item(ev, "claims", y, [s])["outcome"] != "violation":
                        accepted.append((cid, s, y))
    return dict(n), rejected, accepted
