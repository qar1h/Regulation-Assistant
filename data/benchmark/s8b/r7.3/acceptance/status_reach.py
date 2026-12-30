"""Which status can the frozen r7.3 path give P01, P02 and P04, if the model writes a correct output? No model: the outputs are written by hand by the
implementation agent, from the evidence. A construction check, not a result of any case. P03 cannot be loaded. Writes status-reach.json."""
import json
from pathlib import Path

from src.generate import benchmark_runner_r73 as X

R = X.R
B = "a bank that provides online funds transfers to customers"
cl = lambda *x: [{"cites": c, "text": t} for c, t in x]
REP = "submit a service restoration report to the Merevale Financial Authority within two business days after service is restored"
CON = "shall state when the interruption began, when service was restored and the number of transfer instructions that the bank had accepted before the interruption and that were still pending when it began"
OUT = {
    "P01 two claims": ("P01", cl((["E1.1"], "For each mortgage application received through a broker, a housing finance company shall give the applicant a copy of the valuation summary within four business days after the company receives the final valuation report."),
                                 (["E1.1"], "The company may omit a separate copy if it provides the applicant with the same summary in its written credit decision within that period of four business days.")), []),
    "P02 printed words": ("P02", cl((["E3.1"], f"For every reportable interruption, the bank shall {REP}."), (["E4.1"], f"The service restoration report {CON}.")), []),
    "P02 condition in the first claim": ("P02", cl((["E3.1"], f"For every reportable interruption, {B} shall {REP}."), (["E4.1"], f"The service restoration report {CON}.")), []),
    "P02 condition in both claims": ("P02", cl((["E3.1"], f"For every reportable interruption, {B} shall {REP}."), (["E4.1"], f"The service restoration report of {B} {CON}.")), []),
    "P02 condition and definition in one claim": ("P02", cl((["E3.1", "E4.1"], f"For every unplanned interruption that prevents customers from initiating online funds transfers for at least 45 consecutive minutes, {B} shall {REP}, and the report {CON}.")), []),
    "P04 gap only": ("P04", [], ["which circular replaced the Escrow Reconciliation Circular"]),
    "P04 uncertain link as a claim": ("P04", cl((["R1"], "The replacement record names MEREVALE-ESCROW-064 as the replacing circular and MEREVALE-ESCROW-037A as the replaced one, and the replaced circular is not identified with certainty.")), ["which circular replaced the Escrow Reconciliation Circular"]),
}
rows = {}
for name, (case, claims, gaps) in OUT.items():
    q = R.request(f"4B-R73-{case}")
    s = R.stages(q["evidence"], {"text": json.dumps({"claims": claims, "conflicts": [], "limits": [], "not_answered": gaps}), "done_reason": "stop"})
    rows[name] = {"case": case, "status": s["status"]["status"], "reasons": s["status"]["status_reasons"], "fates": [[i["field"], i["fate"], [f["why"] for f in i["findings"]]] for i in s["checks"]["items"]],
                  "not_answered": [x["text"] for x in s["added"]["not_answered"]], "text": s["answer"]["text"]}
    print("==", name, rows[name]["status"], rows[name]["reasons"], rows[name]["fates"], rows[name]["not_answered"])
Path(__file__).with_name("status-reach.json").write_text(json.dumps({"note": __doc__, "rows": rows}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print(rows["P04 uncertain link as a claim"]["text"])
