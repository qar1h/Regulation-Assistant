"""Scope notes: source-backed context that never becomes a scope. No model, no network, no evaluation file.

    python -m tests.test_scope_notes
"""
import copy

from src.generate import evidence_v2 as E2
from src.generate import scope as SC
from src.parse import build_scope_notes as SN


def main():
    bad = 0

    def check(label, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))

    ctx = SN.Context.load()
    rows = SN.entries()
    check("every quotation stands in the parsed text and on the page", [b for e in rows for b in SN.verify(e, ctx)], [])
    check("the saved file is what the builder makes", SN.OUT.read_text(encoding="utf-8"), SN.render(SN.build(ctx)))
    check("no note establishes a scope", {r["establishes_scope"] for r in SN.build(ctx)}, {False})
    by = {c: e for e in rows for c in e["chunk_ids"] or []}
    check("the same words in two notifications are told apart", ["Non-Deposit" in by[c]["quotes"][1] for c in ("6914::para-8", "6914::para-12")], [False, True])
    check("9658: paragraph 23 of the small and of the large companies", [by[c]["quotes"][1].count("Non-Systemically") for c in ("9658::clau-5", "9658::clau-7")], [1, 0])
    check("a passage outside every notification has no note", "9658::clau-8" in by, False)
    for name, change in (("a changed quotation", lambda e: e.update(quotes=["All NBFCs", e["quotes"][1]])), ("another document", lambda e: e.update(document_id=11422)),
                         ("an address from the body", lambda e: e.update(quotes=[e["quotes"][1]]))):
        e = copy.deepcopy(rows[1])
        change(e)
        check(f"refused: {name}", bool(SN.verify(e, ctx)))
    e = copy.deepcopy(next(e for e in rows if e["chunk_ids"] and e["document_id"] == 6914))
    e["chunk_ids"].append("6914::para-12")
    check("refused: passages of another notification", bool(SN.verify(e, ctx)))

    new, old = E2.scope_index(), SC.ScopeIndex.load()
    check("no scope statement of the frozen reader is changed", (new.statements, new.exclusions, new.other), (old.statements, old.exclusions, old.other))
    q = [{"category": "nbfc", "detail": None, "raw": "NBFC"}]
    diff = [c for c, k in ctx.chunks.items() if new.member_scope(k["document_id"], c, k["clause_ref"], q) != old.member_scope(k["document_id"], c, k["clause_ref"], q)]
    check("and no verdict", diff, [])
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
