"""Offline validation of P03 version 2 and of the identities of P01, P02 and P04. No model. Usage: guarded.sh LABEL validate_v2.py SCRATCH"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import launch as LA
from src.generate import case_loader as CL

R, S, B = LA.ready(), Path(sys.argv[1]), HERE.parents[1]
L = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
V1, V2 = B / "independent-cases-r7.3", B / "independent-cases-r7.3-revisions/P03-v2"
src = (HERE / "validate.py").read_text(encoding="utf-8")
ns = {}
exec("def complete" + src.split("def complete", 1)[1].split("\n\n\n")[0], ns)          # the same completeness check as before


def sent(c):
    q = R.request(f"4B-R73-{c}")
    return q, json.dumps(R.body(q)).encode()


def leaves(x, at=""):
    if isinstance(x, (dict, list)):
        return {k2: v2 for k, v in (x.items() if isinstance(x, dict) else enumerate(x)) for k2, v2 in leaves(v, f"{at}/{k}").items()}
    return {at: x}


def differs(name):
    a, b = leaves(L(V1 / name)), leaves(L(V2 / name))
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


old = L(HERE / "case-validation.json")["cases"]
out = {"record_id": "s8b-r73-acceptance-validation-2", "freeze_sha256": hashlib.sha256(R.FREEZE.read_bytes()).hexdigest(), "input_folder": "execution-input, eight byte-identical copies", "cases": {}}
for c in ("P01", "P02", "P04"):
    q, raw = sent(c)
    out["cases"][c] = {"same_request_as_validated_before": hashlib.sha256(raw).hexdigest() == old[c]["request_bytes_sha256"], "prompt_tokens": q["prompt_tokens"], "num_ctx": q["num_ctx"]}
case, (q, raw) = L(V2 / "P03.case.json"), sent("P03")
text, ev = q["messages"][1]["content"], q["evidence"]
same = {}
for name, change in (("changed", lambda p: p.write_text(p.read_text(encoding="utf-8").replace("answered", "SENTINEL-7391"), encoding="utf-8")), ("removed", lambda p: p.unlink()), ("corrupt", lambda p: p.write_bytes(b"\xff{not json SENTINEL-7391"))):
    d = S / "expected-test-v2"
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(LA.FOLDER, d)
    change(d / "P03.expected.json")
    R.CASES = {"P": d}
    same[name] = sent("P03")[1] == raw
R.CASES = {"P": LA.FOLDER}
days = [x for x in case["circulars"] for x in x["passages"]]
fits = all((p["start"]["day"] <= case["question"][per["period"]]["first"]) and (p["end_of_use"] is None or p["end_of_use"] > case["question"][per["period"]]["last"]) for p in days for per in p["use"])
out["cases"]["P03 version 2"] = {
    "internal_case_id": case["case_id"], "loads": True, "changed_fields_of_the_case": differs("P03.case.json"), "changed_fields_of_the_expected_file": differs("P03.expected.json"),
    "task_as_loaded": ev["generation_input"]["task"], "both_months_inside_the_use_of_their_passages": fits, "evidence_not_in_the_input": ns["complete"](case, text),
    "prompt_tokens": q["prompt_tokens"], "num_ctx": q["num_ctx"], "room_left_after_output": q["num_ctx"] - q["prompt_tokens"] - 1024, "request_bytes": len(raw), "request_bytes_sha256": hashlib.sha256(raw).hexdigest(), "same_request_when_expected_file_is": same}
# roles and citation identities: version 1 cannot be loaded, so its passages are loaded with the periods and wording of version 2
mix = L(V1 / "P03.case.json")
mix["question"] = case["question"]
d = S / "v1-evidence"
shutil.rmtree(d, ignore_errors=True)
d.mkdir(parents=True)
(d / "P03.case.json").write_text(json.dumps(mix), encoding="utf-8")
out["cases"]["P03 version 2"]["version_1_evidence_gives_the_same_evidence_object"] = {k: CL.load(d / "P03.case.json")[k] for k in R.EVIDENCE} == ev
(HERE / "case-validation-v2.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(out, indent=1, ensure_ascii=False, default=str)[:7000])
print(text)
