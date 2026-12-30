"""Offline validation of P01 to P04 on the frozen r7.3 path. No model. Usage: guarded.sh LABEL validate.py SCRATCH
Writes case-validation.json beside itself. The frozen case files are only read; every changed copy is in SCRATCH."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

from src.generate import benchmark_runner_r73 as X

R, HERE, S = X.R, Path(__file__).resolve().parent, Path(sys.argv[1])
SRC = R.CASES["P"]
APPROVED = {  # from the approval brief
    "P01.case.json": "dc3f37bcd43b6d278fda3c0c3273e13f88286c630c0f7b628b2e757f55b7b7bb", "P01.expected.json": "d39f6e58c92baa9b066d2c32b7067f5509d6e4320dc47203c2fef7fff3064393",
    "P02.case.json": "ac975a8910cb5638f82a1628619ae88bb601bd2be97163d709f4ee610a46375f", "P02.expected.json": "b07ed8cff65981565b4c71f40f368224684841d434bfcf404f034c3fb06abff9",
    "P03.case.json": "4201bc7f264d3bde09ea6c8704d78d7eb83f8d6476cd3cbe69a7cacf5d063e9f", "P03.expected.json": "ca517a2f7415445fa965dd98110a14749e8552599682eaf847ac16668569217a",
    "P04.case.json": "c24c51cf975996e44aa4c18caa01902927cf676542913a353e85966db66959dd", "P04.expected.json": "3dc37adacd14b4213cd78d4abcc41fdccfe8158edcfbc95459e8941b173c0049"}
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
hashes = lambda: {p.name: sha(p) for p in sorted(SRC.iterdir())}


def sent(c):
    q = R.request(f"4B-R73-{c}")
    return q, json.dumps(R.body(q)).encode()


def complete(case, text):
    """Every text and fact of the case that is not in the model's input."""
    need = []
    for c in case["circulars"]:
        need += [c["title"], c["reference"], c["issued"], str(c["number"])] + ([c["applicability"]["text"]] if c["applicability"] else [])
        for p in c["passages"]:
            need += [p["clause"], p["text"]] + [d for d in (p["start"]["day"], p["end_of_use"]) if d]
    for r in case["records"]["relationships"]:
        need += [r["date"]["day"], r["affected"].get("reference_only", "relationship R")]
    need += [w["day"] for w in case["records"]["withdrawals"]]
    need += ["text_not_supplied"] * bool(case["records"]["texts_not_supplied"]) + [case["question"]["text"]]
    return [x for x in need if x not in text]


out = {"record_id": "s8b-r73-acceptance-validation-1", "freeze_sha256": sha(R.FREEZE), "file_hashes_as_approved": hashes() == APPROVED, "cases": {}}
for c in ("P01", "P02", "P03", "P04"):
    case = json.loads((SRC / f"{c}.case.json").read_text(encoding="utf-8"))
    try:
        q, raw = sent(c)
    except R.Refused as e:
        out["cases"][c] = {"loads": False, "refused": str(e)}
        continue
    same = {}
    for name, change in (("changed", lambda p: p.write_text(p.read_text(encoding="utf-8").replace("answered", "SENTINEL-7391"), encoding="utf-8")), ("removed", lambda p: p.unlink()), ("corrupt", lambda p: p.write_bytes(b"\xff{not json SENTINEL-7391"))):
        d = S / "expected-test"
        shutil.rmtree(d, ignore_errors=True)
        shutil.copytree(SRC, d)
        change(d / f"{c}.expected.json")
        R.CASES = {"P": d}
        same[name] = sent(c)[1] == raw
        R.CASES = {"P": SRC}
    out["cases"][c] = {"loads": True, "prompt_tokens": q["prompt_tokens"], "num_ctx": q["num_ctx"], "room_left_after_output": q["num_ctx"] - q["prompt_tokens"] - 1024, "evidence_not_in_the_input": complete(case, q["messages"][1]["content"]),
                       "request_bytes": len(raw), "request_bytes_sha256": hashlib.sha256(raw).hexdigest(), "same_request_when_expected_file_is": same}
out["frozen_files_after"] = hashes() == APPROVED
(HERE / "case-validation.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(out, indent=1))
