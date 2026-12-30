"""Build data/parsed/scope_notes.jsonl: what a circular says about its readers without saying whom it applies to.

The scope reader (`src/generate/scope.py`, frozen) records a scope only where a sentence states it. For these circulars it
rightly says "not established", and that does not change: a letter's address is not an applicability clause, and neither is a
title. But the reader of an answer was left with nothing, although the source has two facts that prevent a wrong use:

| `kind` | fact | why it matters |
|---|---|---|
| `addressed_to` | the address line, with a sentence that shows on whom the duty lies | circulars for **banks** that speak about lending to NBFCs were found by questions on NBFCs |
| `amends` | the Directions that a notification amends, for the passages of that notification only | pages that print nearly the same words two or three times, for different Directions |

A note changes no scope status, no eligibility, no text and no ranking. `evidence_v2` puts the notes of the cited passages into
the bundle as `scope_notes`. Every quotation is checked against the parsed chunk and the saved page. The documents are the ones that
the reviews had named (F45), and 11396 and 11442, read for C92. It is no survey of the corpus.

    python -m src.parse.build_scope_notes            # verify and write
    python -m src.parse.build_scope_notes --check    # verify and compare
"""
import json
import pathlib
import sys

from src.parse.build_temporary_validity import Context, _ws

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "parsed" / "scope_notes.jsonl"
NOTES_VERSION = "scope-notes-1"
_DEPOSIT = "Non-Banking Financial (Deposit Accepting or Holding) Companies Prudential Norms (Reserve Bank) Directions, 2007"
_NON_DEPOSIT = "Non-Banking Financial (Non-Deposit Accepting or Holding) Companies Prudential Norms (Reserve Bank) Directions, 2007"
_NON_DEPOSIT_2015 = _NON_DEPOSIT.replace("2007", "2015")

BANKS = {
    5504: ("All Commercial Banks (excluding RRBs and LABs)", "banks\u2019 exposures to NBFC-IFCs will henceforth be risk weighted"),
    7222: ("All Scheduled Commercial Banks (excluding RRBs)", "banks are advised to"),
    10569: ("All Scheduled Commercial Banks (Excluding Local Area Banks and Regional Rural Banks)", "having aggregate exposure from banking system"),
    11396: ("All Scheduled Commercial Banks (Excluding RRBs) & Small Finance Banks (SFBs)", "banks will be permitted to also reckon Government securities"),
    11442: ("All Scheduled Commercial Banks (Excluding RRBs) & Small Finance Banks (SFBs)", "banks shall be guided by the instructions"),
    11624: ("All Scheduled Commercial Banks (Excluding RRBs) & Small Finance Banks (SFBs)", "banks will be permitted to reckon this increase"),
}
AMENDS = [
    (["6914::para-5", "6914::para-6", "6914::para-7", "6914::para-8"], "Notification DNBS. PD.No.239", f"it is necessary to amend the {_DEPOSIT}"),
    (["6914::para-9", "6914::para-10", "6914::para-11", "6914::para-12"], "Notification DNBS. PD.No.240", f"it is necessary to amend the {_NON_DEPOSIT}"),
    (["7486::clau-2", "7486::clau-3"], "Notification No.DNBS(PD). 249", f"it is necessary to amend the {_NON_DEPOSIT}"),
    (["7486::clau-4", "7486::clau-5"], "Notification No.DNBS(PD). 248", f"it is necessary to amend the {_DEPOSIT}"),
    (["9658::clau-2", "9658::clau-3"], "DNBR(PD) 016/CGM(CDS)-2015", f"it is necessary to amend the {_DEPOSIT}"),
    (["9658::clau-4", "9658::clau-5"], "DNBR (PD) 017/CGM(CDS)-2015", f"it is necessary to amend the Non-Systemically Important {_NON_DEPOSIT_2015}"),
    (["9658::clau-6", "9658::clau-7"], "DNBR (PD) 018/CGM(CDS)-2015", f"it is necessary to amend the Systemically Important {_NON_DEPOSIT_2015}"),
]


def entries():
    out = [{"document_id": d, "kind": "addressed_to", "chunk_ids": None, "quotes": [a, b],
            "note": "Addressed to banks, and the duty in it lies on banks. NBFCs are the borrowers that it speaks about."} for d, (a, b) in BANKS.items()]
    return out + [{"document_id": int(cs[0].split("::")[0]), "kind": "amends", "chunk_ids": cs, "quotes": [n, q],
                   "note": "These passages are the text of this notification only. The page prints nearly the same words for other Directions too."}
                  for cs, n, q in AMENDS]


def verify(e, ctx):
    d, bad = e["document_id"], []
    if d not in ctx.documents:
        return [f"document {d} is not in the corpus"]
    texts = [_ws(ctx.chunks[c]["text"]) for c in e["chunk_ids"][:1] if c in ctx.chunks] if e["chunk_ids"] else [_ws(ctx.documents[d]["text"])]
    for q in map(_ws, e["quotes"]):
        if not q or not any(q in t for t in texts) or q not in ctx.page(d)[1]:
            bad.append(f"{d}: not found word for word: {q[:70]!r}")
    if e["kind"] == "addressed_to" and _ws(e["quotes"][0]) not in _ws(ctx.documents[d]["text"])[:400]:
        bad.append(f"{d}: the address is not at the head of the letter")
    if e["chunk_ids"]:
        order = [c for c in ctx.chunks if ctx.chunks[c]["document_id"] == d]
        at = [order.index(c) for c in e["chunk_ids"] if c in order]
        if len(at) != len(e["chunk_ids"]) or at != list(range(at[0], at[0] + len(at))):
            bad.append(f"{d}: the passages are not one run of this document")
    return bad


def build(ctx=None, rows=None):
    ctx, rows = ctx or Context.load(), rows or entries()
    bad = [b for e in rows for b in verify(e, ctx)]
    seen = [c for e in rows for c in e["chunk_ids"] or []]
    if len(seen) != len(set(seen)):
        bad.append("a passage is given to two notifications")
    if bad:
        raise ValueError("; ".join(bad))
    return [{"notes_version": NOTES_VERSION, **e, "establishes_scope": False, "raw_page": f"data/raw/circulars/{e['document_id']}.html",
             "raw_page_sha256": ctx.page(e["document_id"])[0],
             "verification": "each quotation was compared with the parsed text and the saved page; read by an agent, not confirmed by a person"} for e in rows]


def render(rows):
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)


def main():
    text = render(build())
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("the file is current" if same else "the file differs from its builder")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {text.count(chr(10))} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
