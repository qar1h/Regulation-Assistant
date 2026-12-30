"""Document status (C91): a draft published for comments is not a rule. No model, no network, no evaluation file.

    python -m tests.test_regulatory_status
"""
import copy
import json

from src.graph import build_regulatory_status as RS


def main():
    bad = 0

    def check(label, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))

    ctx = RS.Context.load()
    by_id = {e["document_id"]: e for e in RS.ENTRIES}

    # genuine consultation drafts
    check("the drafts are 3543, 1149 and 1330", sorted(d for d, e in by_id.items() if e["status"] == "draft_for_consultation"), [1149, 1330, 3543])
    for d in (3543, 1149, 1330):
        check(f"{d}: every quotation and heading holds", RS.verify(by_id[d], ctx), [])

    # an operative instrument that refers to an earlier draft
    for d in (4243, 4395):
        check(f"{d}: refers to a draft, and is operative", (by_id[d]["status"], RS.verify(by_id[d], ctx)), ("operative", []))
        fake = copy.deepcopy(by_id[3543])
        fake.update(document_id=d, evidence=[
            {"role": "page_heading", "document_id": d, "quote": ctx.headings(d)[-1]},
            {"role": "later_circular_names_the_draft", "document_id": d,
             "quote": {4243: "a draft circular on enhancement of minimum NOF level for deposit taking NBFCs was placed on web-site",
                       4395: "the draft guidelines for NBFCs-ND-SI as regards the above aspects for receiving the comments of the public"}[d]}])
        check(f"{d}: a mention of a draft is refused as proof that it is one", bool(RS.verify(fake, ctx)))

    # the evidence must hold
    for name, change in (
            ("a changed quotation", lambda e: e["evidence"][1].update(quote="requested to send their feedback on the draft")),
            ("no page heading", lambda e: e.update(evidence=[x for x in e["evidence"] if x["role"] != "page_heading"])),
            ("a heading and nothing else", lambda e: e.update(evidence=[x for x in e["evidence"] if x["role"] == "page_heading"])),
            ("a heading that is only in the body", lambda e: e["evidence"][0].update(quote="Draft Circular \u2013 For Comments")),
            ("another document's quotation", lambda e: e["evidence"][1].update(document_id=4243)),
            ("an unknown status", lambda e: e.update(status="probably_draft")),
            ("a document outside the corpus", lambda e: e.update(document_id=999999))):
        e = copy.deepcopy(by_id[3543])
        change(e)
        check(f"refused: {name}", bool(RS.verify(e, ctx)))
    u = {"registry_id": "RS-T", "document_id": 4243, "status": "unresolved", "evidence": [], "note": "", "unresolved_because": ""}
    check("an unresolved status must say why", bool(RS.verify(u, ctx)))
    check("... and holds when it does", RS.verify({**u, "unresolved_because": "test"}, ctx), [])

    # the file
    rows = [json.loads(x) for x in RS.OUT.read_text(encoding="utf-8").splitlines()]
    check("the saved file is what the builder makes", RS.OUT.read_text(encoding="utf-8"), RS.render(RS.build(ctx)))
    check("one row per document", len({r["document_id"] for r in rows}), len(rows))
    check("every row records where its evidence was read", all(x["raw_page"].endswith(f"/{x['document_id']}.html") and len(x["raw_page_sha256"]) == 64 for r in rows for x in r["evidence"]))
    check("the evaluation set is not read", "data/eval" in RS.__doc__ and "eval" not in open(RS.__file__, encoding="utf-8").read().replace(RS.__doc__, ""))
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
