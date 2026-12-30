"""The operating settings (`operations.yaml`, `src/operations.py`): strict reading, nothing active by accident. No model.

    python -m tests.test_operations
"""
import copy
import subprocess

from src import operations as O


def main():
    bad = 0

    def check(name, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     got  {got!r}"[:900] + f"\n     want {want!r}"[:700]))
    block = O.read()

    def refuses(change, read):
        b = copy.deepcopy(block)
        change(b)
        try:
            read(b)
        except O.OperationsError:
            return True
        return False
    th, tr = O.thermal_policy, O.tracing
    print("heat")
    p = th(block)
    check("the numbers are read", (p.sensors["zone"].stop_at, p.sensors["zone"].sustained, p.sensors["card"].stop_at, p.policy_id), (95, ((90, 180), (85, 600)), 92, "thermal-policy-1"))
    check("active only as the file says", p.active, block["thermal"]["status"] == "approved")
    check("refused: a missing number", refuses(lambda b: b["thermal"]["sensors"]["zone"].pop("stop_at"), th))
    check("refused: an unknown key", refuses(lambda b: b["thermal"].update(fan="fast"), th))
    check("refused: a text where a number belongs", refuses(lambda b: b["thermal"]["sensors"]["zone"].update(stop_at="95"), th))
    check("refused: limits out of order", refuses(lambda b: b["thermal"]["sensors"]["zone"].update(stop_at=89), th))
    check("refused: a sensor less", refuses(lambda b: b["thermal"]["sensors"].pop("card"), th))
    check("refused: approved without an approval", refuses(lambda b: b["thermal"].update(status="approved", approval=None), th))
    check("refused: an approval of other numbers", refuses(lambda b: b["thermal"].update(status="approved", approval={"by": "x", "date": "2026-12-30", "policy_sha256": "0" * 64}), th))
    b = copy.deepcopy(block)
    b["thermal"].update(status="approved", approval={"by": "x", "date": "2026-12-30", "policy_sha256": p.sha256})
    check("an approval of these numbers holds", th(b).active)
    b["thermal"]["sensors"]["zone"]["start_at_most"] = 75
    check("... and not after a change", refuses(lambda x: x.update(b), th))
    check("the computer is described whole", sorted(block["thermal"]["computer"]), ["bios", "card", "dsdt_sha256", "model", "zones"])

    print("traces")
    t = lambda *a, **k: O.trace_rule(*a, block=block, **k)
    check("without a word it is a question of a user: hash only", (t().purpose, t().keeps_text), ("interactive", False))
    check("development and evaluation keep the question", [t(x).keeps_text for x in ("development", "evaluation")], [True, True])

    def fails(*a, **k):
        try:
            t(*a, **k)
        except O.OperationsError:
            return True
        return False
    check("debugging keeps it only with its own switch", (fails("debugging"), t("debugging", log_question=True).keeps_text), (True, True))
    check("the switch does nothing silently elsewhere: it is refused for a user's question", fails("interactive", log_question=True))
    check("an unknown purpose is refused", (fails("demo"), fails(None)), (True, True))
    check("refused: a file that would keep the text of users' questions", refuses(lambda b: b["tracing"]["purposes"]["interactive"].update(question="text_and_hash"), tr))
    check("refused: another default than the closed one", refuses(lambda b: b["tracing"].update(default_purpose="development"), tr))
    check("refused: debugging without its switch", refuses(lambda b: b["tracing"]["purposes"]["debugging"].update(needs_switch=False), tr))
    check("refused: a folder outside data/traces", refuses(lambda b: b["tracing"]["purposes"]["evaluation"].update(folder="data/notes"), tr))
    folders = [t(x, log_question=x == "debugging").folder for x in block["tracing"]["purposes"]]
    git = lambda p: subprocess.run(["git", "check-ignore", "-q", str(p / "x.json")], cwd=O.ROOT).returncode
    check("each purpose has a folder of its own, and Git ignores all of them", (len(set(folders)), [git(f) for f in folders]), (4, [0] * 4))
    check("Git also ignores the stop file", git(O.ROOT / "data" / "runtime"), 0)
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
