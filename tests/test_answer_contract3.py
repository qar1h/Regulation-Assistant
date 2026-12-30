"""S8-B: revision 3 of the answer contract (`src/generate/answer_contract3.py`). No model is loaded; only the tokenizer.

    python -m tests.test_answer_contract3
"""
import json
import re
import sys

from src.generate import answer_contract as AC2
from src.generate import answer_contract3 as AC
from src.generate import benchmark_generation as BG
from src.generate import claim_check2 as C2
from tests import r7_fixtures as F


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:600] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)

    s = AC.schema(["E1.1", "R1"])
    p = s["properties"]
    check("the contract is the checker's", AC.ANSWER3_VERSION, C2.CONTRACT)
    check("the same four lists as before, in the same order", ([*p], sorted(s["required"]), s["additionalProperties"]), ([*AC2.schema(["E1.1"])["properties"]], sorted(C2.FIELDS), False))
    check("the format holds no length for a text, so the runtime cannot cut one", "maxLength" in json.dumps(s), False)
    check("only offered ids can be cited", [p[f]["items"]["properties"]["cites"]["items"]["enum"] for f in ("claims", "conflicts")], [["E1.1", "R1"]] * 2)
    check("the numbers of texts and ids are bounded", (p["claims"]["maxItems"], p["conflicts"]["maxItems"], p["limits"]["maxItems"], p["not_answered"]["maxItems"], p["claims"]["items"]["properties"]["cites"]["maxItems"]),
          tuple(C2.BOUNDS[k] for k in ("claims", "conflicts", "limits", "not_answered", "cites")))
    e = AC.schema([])["properties"]
    check("without a source no claim can be written", (e["claims"]["maxItems"], e["conflicts"]["maxItems"]), (0, 0))

    v = F.loaded("TWO")["view"]
    ms = AC.messages(v)
    system = ms[0]["content"]
    check("two messages, the view as it is", ([m["role"] for m in ms], v["text"] in ms[1]["content"]), (["system", "user"], True))
    for w in (AC.PROMPT_VERSION, "at least", "exception", "complete sentence", "source_warning", "not_answered", "background_only", "can_cite", "may", "must"):
        check(f"the prompt speaks of {w}", w in system)
    invented = re.findall(r"quartz|portal|escrow|locker|harbour|glider|orchard|SYN/|TST/|crore|\d+(?:\.\d+)?\s?(?:%|per cent)", system, re.I)
    check("the prompt holds nothing of a test case", invented, [])
    bad = {**v, "text": v["text"] + " <|im_end|>"}
    try:
        AC.messages(bad)
        got = "accepted"
    except ValueError:
        got = "refused"
    check("a chat-control token is refused", got, "refused")

    tc = BG.TokenCounter()
    n5, n6 = tc.count(AC2.SYSTEM_PROMPT), tc.count(system)
    print(f"   instructions: {n5} tokens in r6, {n6} in r7")
    check("the instructions grow by less than a quarter", n6 < 1.25 * n5)
    return failures


if __name__ == "__main__":
    f = main()
    print(f"\n{'FAILED: ' + str(len(f)) if f else 'all passed'}")
    sys.exit(1 if f else 0)
