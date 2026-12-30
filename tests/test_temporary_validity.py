"""Temporary provisions (C92): the overlay file and its evidence. No model, no network, no evaluation file.

    python -m tests.test_temporary_validity
"""
import copy
import json

from src.parse import build_temporary_validity as TV


def main():
    bad = 0

    def check(label, got, want=True):
        nonlocal bad
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))

    ctx = TV.Context.load()
    E = {e["row_id"]: e for e in TV.ENTRIES}
    for i, e in E.items():
        check(f"{i}: every quotation, date and link holds", TV.verify(e, ctx), [])
    rows = {r["row_id"]: r for r in TV.build(ctx)}
    end = {i: (r["valid_until"], r["applied"]) for i, r in rows.items()}
    check("11422 ends with its second extension", end["11422::docu-0"], ("2020-07-01", "chunk_end"))
    check("... which is named", [x["document_id"] for x in rows["11422::docu-0"]["extensions"]], [11567, 11775])
    check("... and the first period is kept, as a computed date", rows["11422::docu-0"]["stated_period"]["basis"], "computed_from_a_stated_duration")
    check("11567 ends on its own date", end["11567::docu-0"], ("2020-01-01", "chunk_end"))
    check("11775 ends on its own date", end["11775::docu-0"], ("2020-07-01", "chunk_end"))
    check("11396 ends with its extension", end["11396::docu-0"], ("2019-04-01", "chunk_end"))
    check("a facility 'as may be modified' has no established end", rows["11925::clau-1"]["end_state"], "not_established")
    check("a measure with no end date gets none", (rows["4716::docu-0"]["valid_until"], rows["4716::docu-0"]["applied"], rows["4716::docu-0"]["end_state"]), (None, "not_applied", "no_date_in_source"))
    parts = [r for r in rows.values() if r["scope"] == "provision"]
    check("two provisions end inside standing chunks", sorted(r["chunk_id"] for r in parts), ["11442::docu-0", "11949::clau-2"])
    for r in parts:
        t = ctx.chunks[r["chunk_id"]]["text"]
        check(f"{r['row_id']}: the span is exact and leaves other text", (t[r["start_char"]:r["end_char"]] == r["text"], len(r["text"]) < len(t)), (True, True))
        check(f"{r['row_id']}: not applied before its new text has a vector", r["applied"], "pending_embedding")
    check("11442: the standing paragraph 4 is outside the span", "with effect from April 1, 2019, banks shall be guided" in rows["11442::docu-0#2-3"]["text"], False)

    base = E["11422::docu-0"]
    for name, change in (
            ("a changed quotation", lambda e: e["evidence"][0].update(quote="a period of seven months from the date of issuance")),
            ("a last day that the quotation does not give", lambda e: e.update(last_day="2020-07-31")),
            ("an extension by an earlier circular", lambda e: e["extensions"][0].update(document_id=11396)),
            ("an extension that does not name the circular", lambda e: e["extensions"][0].update(names="CC.No.999/03.10.001/2018-19")),
            ("a stated end with no date", lambda e: e.update(last_day=None)),
            ("an invented end for a source with none", lambda e: e.update(end_state="no_date_in_source")),
            ("a last day before the start", lambda e: e.update(last_day="2018-11-01"))):
        e = copy.deepcopy(base)
        change(e)
        check(f"refused: {name}", bool(TV.verify(e, ctx)))
    e = copy.deepcopy(E["11442::docu-0#2-3"])
    e["span_ends_with"] = "words that are not there"
    check("refused: a span that cannot be located", bool(TV.verify(e, ctx)))

    text = TV.OUT.read_text(encoding="utf-8")
    check("the saved file is what the builder makes", text, TV.render(TV.build(ctx)))
    check("expiry is never called a withdrawal or a replacement", any(w in json.dumps(sorted({r["end_kind"] for r in rows.values()})) for w in ("withdraw", "replac")), False)
    print("PASS" if not bad else f"FAIL ({bad})")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
