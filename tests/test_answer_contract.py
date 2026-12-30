"""S8-B: the reduced answer contract (`src/generate/answer_contract.py`). No model is loaded; only the tokenizer.

    python -m tests.test_answer_contract
"""
import json
import re
import sys

from src.generate import answer_contract as AC
from src.generate import benchmark_generation as BG
from src.generate import claim_check as CC
from src.generate import model_view4 as V4
from tests.test_model_view4 import case


def main():
    failures = []

    def check(name, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}"[:600] + f", want {want!r}"[:300]))
        if not ok:
            failures.append(name)

    s, B = AC.schema(["E1.1", "R1"]), CC.BOUNDS
    p = s["properties"]
    check("four fields, all required, nothing else", (sorted(p), sorted(s["required"]), s["additionalProperties"]), (sorted(CC.FIELDS), sorted(CC.FIELDS), False))
    check("fields are in alphabetical order, as the runtime writes them (C84)", ([*p], [*p["claims"]["items"]["properties"]]), (sorted(p), ["cites", "text"]))
    check("only offered ids can be cited", [p[f]["items"]["properties"]["cites"]["items"]["enum"] for f in ("claims", "conflicts")], [["E1.1", "R1"]] * 2)
    check("the bounds are the checker's", (p["claims"]["maxItems"], p["claims"]["items"]["properties"]["text"]["maxLength"], p["claims"]["items"]["properties"]["cites"]["maxItems"],
                                         p["conflicts"]["maxItems"], p["conflicts"]["items"]["properties"]["text"]["maxLength"], p["conflicts"]["items"]["properties"]["cites"]["maxItems"],
                                         p["not_answered"]["maxItems"], p["limits"]["maxItems"], p["limits"]["items"]["maxLength"]),
          tuple(B[k] for k in ("claims", "claim_text", "cites", "conflicts", "conflict_text", "conflict_cites", "not_answered", "limits", "note_text")))
    e = AC.schema([])["properties"]
    check("without any source no claim can be written", (e["claims"]["maxItems"], e["conflicts"]["maxItems"], "enum" in json.dumps(e)), (0, 0, False))
    check("a conflict needs two different sources to be possible", AC.schema(["E1.1"])["properties"]["conflicts"]["maxItems"], 0)

    v = V4.render(*case("A10"))
    ms = AC.messages(v)
    system = ms[0]["content"]
    check("two messages", [m["role"] for m in ms], ["system", "user"])
    check("the request carries the view as it is", v["text"] in ms[1]["content"])
    check("the prompt names its version", AC.PROMPT_VERSION in system)
    for w in ("not_shown", "background_only", "assumed", "replacing_circular", "can_cite", "source_warning", "not_answered", "limits", "conflicts", "first_period"):
        check(f"the prompt explains {w}", w in system)
    old = ("segment_id", "claim_type", "refusal", "answer_status", "reason_code", "quoted_values", "supersed", "corpus", "stale")
    check("the prompt has no word of the old contract or of the program", [w for w in old if w in system], [])
    check("the prompt holds nothing of a test case", re.findall(r"\d+(?:\.\d+)? per cent|crore|SYN/|RBI/", system), [])
    bad = json.loads(json.dumps(v))
    bad["text"] += " <|im_end|>"
    try:
        AC.messages(bad)
        check("a chat-control token is refused", "accepted")
    except ValueError:
        check("a chat-control token is refused", "refused", "refused")

    tc = BG.TokenCounter()
    texts = [t for c in ("A01", "A03", "A06", "A07", "A08", "A09", "A10") for t in [case(c)[0]["evidence"][0]["text"].split(". ", 1)[1]]]
    fill = lambda i, n: (" ".join(texts[i % 7:] + texts[:i % 7]) * 3)[:n - 1] + "."
    ans = lambda k, n: json.dumps({"claims": [{"cites": ["E12.1"], "text": fill(i, n)} for i in range(k)], "conflicts": [], "limits": [fill(1, 140)], "not_answered": [fill(2, 140)]}, ensure_ascii=False)
    typical, full = tc.count(ans(8, 200)), tc.count(json.dumps({"claims": [{"cites": ["E12.1", "E13.1", "E14.1"], "text": fill(i, 240)} for i in range(8)],
                                                             "conflicts": [{"cites": ["E12.1", "E13.1"], "text": fill(i, 200)} for i in range(2)], "limits": [fill(i, 140) for i in range(2)],
                                                             "not_answered": [fill(i, 140) for i in range(3)]}, ensure_ascii=False))
    print("   tokens: eight claims of 200 characters with two notes", typical, "| every bound reached", full)
    check("eight long claims with two notes fit the output allowance", typical <= BG.OPTIONS["num_predict"])
    check("every bound at once fits, with ordinary sentences", full <= BG.OPTIONS["num_predict"])
    dense = tc.count(json.dumps({"claims": [{"cites": ["E12.1"], "text": ("₹15 crore by March 31, 2022, ₹20 crore by March 31, 2023, 7.25% to 9.75%; " * 4)[:239] + "."}] * 8, "conflicts": [], "limits": [], "not_answered": []}, ensure_ascii=False))
    print("   tokens: eight claims of 240 characters that are mostly figures", dense)
    check("KNOWN LIMIT: eight full claims of mostly figures do not fit; such an answer fails as a whole", dense > BG.OPTIONS["num_predict"])
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'all passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
