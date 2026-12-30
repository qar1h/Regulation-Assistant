"""The S2 provision overlay: recognition, location, eligibility, presentation and rebuilds.

Covers `src/parse/provisions.py`, `src/parse/build_provision_spans.py`,
`data/parsed/provision_spans.jsonl`, the provision units in `data/index/units.jsonl`, and the S2
rules in `src/retrieve/eligibility.py`. Nothing is written: every build runs in memory and is
compared with the saved file byte for byte.

    ./venv/Scripts/python.exe -m tests.test_provisions
"""
import collections
import copy
import hashlib
import json
import pathlib
import re
import sys
from datetime import date, timedelta

sys.path.insert(0, ".")
from src.index import build_units                                          # noqa: E402
from src.parse import build_provision_spans as B                           # noqa: E402
from src.parse import provisions as P                                      # noqa: E402
from src.parse.extract_html import DATE_TEXT, parse_date                   # noqa: E402
from src.retrieve import eligibility as E                                  # noqa: E402
from src.retrieve.contracts import (Corpus, EffectiveFromStatus,           # noqa: E402
                                    ExclusionReason, RetrievalUnit, UnitKind)

RSN = ExclusionReason
D = date
CONFIGS = E.CONFIGS
PROTECTED = ["data/parsed/chunks.jsonl", "data/parsed/live_chunks.jsonl",
             "data/parsed/documents.jsonl", "data/parsed/live_documents.jsonl",
             "data/parsed/commencement.jsonl", "data/parsed/live_commencement.jsonl",
             "data/parsed/withdrawals.jsonl", "data/graph/relationships.jsonl",
             "data/eval/questions.jsonl", "data/eval/questions_inferred.jsonl"]

# C35 exactly as Phase 4 wrote it in src/eval/build_questions.py. S2 moved it; it must not change.
C35_PATTERN = (
    r"\bpara(?:graph)?s?\.?\s*(?P<num>\d+(?:\.\d+)*)(?P<items>(?:\s*\([a-z]{1,4}\))*)"
    r"(?P<annex>\s+of\s+the\s+(?:Annex(?:ure)?|Appendix|Schedule)\b)?"
    r"[^.;]{0,40}?\b(?:shall|will)\s+(?:come\s+into\s+(?:effect|force)|(?:be|become)\s+effective|take\s+effect)"
    r"\s+(?:from|on|with\s+effect\s+from)\b")


def norm_in(quote, text):
    return B.norm(quote) in B.norm(text)


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def rows(path):
    return [json.loads(x) for x in pathlib.Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    def raises(fn, exc):
        try:
            fn()
        except exc:
            return True
        return False

    before = {p: sha(p) for p in PROTECTED}

    # ------------------------------------------------------------------------------------------
    print("=== C35 is moved, not changed ===")
    from src.eval import build_questions as bq
    check("PROVISION_START's expression and flags are C35's, character for character",
          (P.PROVISION_START.pattern, P.PROVISION_START.flags & re.I), (C35_PATTERN, re.I))
    check("the question builder uses the very same objects (import only)",
          (bq.PROVISION_START is P.PROVISION_START, bq.provision_starts is P.provision_starts,
           bq.provision_ref is P.provision_ref), (True, True, True))
    check("build_questions no longer defines its own copy",
          [n for n in ("PROVISION_START = re.compile", "def provision_starts", "def provision_ref")
           if n in pathlib.Path("src/eval/build_questions.py").read_text(encoding="utf-8")], [])
    coms = {c["doc_id"]: c for f in ("commencement", "live_commencement")
            for c in rows(f"data/parsed/{f}.jsonl")}
    check("over every commencement record C35 still finds only 12179 para 3.1(d) of the Annex",
          [(d, p["number"], p["items"], p["in_annex"], p["date"]) for d, c in sorted(coms.items())
           for p in P.provision_starts(c)], [(12179, "3.1", ["d"], True, "2022-04-01")])
    check("C35's false positives stay excluded ('applicable with effect from', 'with effect from')",
          P.provision_starts({"dated_mentions": [
              {"date": "2012-10-01", "sentence": "While NBFCs should make serious efforts to comply with the "
               "guidelines contained in paragraphs 2.1 to 2.3, the higher risk weight of 667% will be applicable "
               "with effect from October 01, 2012."},
              {"date": "2011-06-30", "sentence": "With effect from June 30, 2011, all Non-banking financial "
               "companies, excluding residuary non-banking companies referred to in paragraphs 1(3)(i)(a) and "
               "(b), shall submit on line a quarterly return"}]}), [])
    check("C35's 'dated' guard holds",
          P.provision_starts({"dated_mentions": [{"date": "2022-04-01", "sentence":
              "Para 4 of the circular dated March 3, 2022 shall come into effect from April 01, 2022."}]}), [])

    # ------------------------------------------------------------------------------------------
    print("\n=== 'shall come into effect on and from <date>': narrow, separate from C35 ===")
    pos = [
        ("The provisions of paragraph 4 shall come into effect on and from March 4, 2003.",
         [("4", [], False, "2003-03-04")]),
        ("Para 3.1(d) of the Annex shall come into force on and from April 01, 2022.",
         [("3.1", ["d"], True, "2022-04-01")]),
        ("Paragraph 6 will take effect on and from November 1, 2025, and the rest immediately.",
         [("6", [], False, "2025-11-01")]),
        ("Paragraph 17 shall become effective on and from the June 15, 2025",
         [("17", [], False, "2025-06-15")]),
        ("paragraph 2 shall come into effect on and from Febraury 10, 2022.",          # RBI's typo
         [("2", [], False, "2022-02-10")]),
    ]
    for s, want in pos:
        check(f"recognised: {s[:62]!r}",
              [(p["number"], p["items"], p["in_annex"], p["date"]) for p in P.on_and_from_starts([s])], want)
    neg = [
        "(7) On and from March 4, 2003 no non-banking financial company shall invite or accept",
        "the maximum interest rate payable on public deposits of NBFCs should be revised to 11 per cent per "
        "annum on and from March 4, 2003.",
        "2. On and from November 1, 2001, the ceiling rate of interest of 12.5 per cent per annum is also "
        "applicable",
        "Paragraph 4 of the circular dated March 3, 2003 shall come into effect on and from March 4, 2003.",
        "Paragraph 4 shall come into effect from March 4, 2003.",              # C35's form, not this one
        "Paragraph 4 shall be applicable on and from March 4, 2003.",          # not a commencement verb
        "Paragraph 4 shall come into effect with effect from March 4, 2003.",
        "These Directions shall come into effect on and from March 4, 2003.",  # no paragraph: the default
        "Paragraph 4 shall come into effect on and from the date of this circular.",   # no date printed
        "Paragraph 4 shall come into effect on and from Smarch 4, 2003.",      # not a month
        "Paragraph 4 shall come into effect on and after March 4, 2003.",
    ]
    for s in neg:
        check(f"not recognised: {s[:62]!r}", P.on_and_from_starts([s]), [])
    check("PROVISION_START is not widened: the commencement parser never puts 'on and from' sentences into "
          "dated_mentions, so C35 cannot apply one", sum("on and from" in m["sentence"].lower()
                                                          for c in coms.values()
                                                          for m in c.get("dated_mentions", [])), 0)
    docs = {d["id"]: d for f in ("documents", "live_documents") for d in rows(f"data/parsed/{f}.jsonl")}
    corpus_hits = [(i, p["number"], p["date"]) for i, d in docs.items()
                   for p in P.on_and_from_starts(P.sentences(d.get("text") or ""))]
    corpus_hits += [(i, p["number"], p["date"]) for i, c in coms.items()
                    for p in P.on_and_from_starts([c.get("sentence") or ""] +
                                                  [m["sentence"] for m in c.get("dated_mentions", [])])]
    check(f"the wording occurs in none of the {len(docs)} documents or their commencement records",
          corpus_hits, [])

    # ------------------------------------------------------------------------------------------
    print("\n=== locating a provision, or declining ===")
    chunks = {}
    for corpus, f in (("withdrawn", "chunks"), ("live", "live_chunks")):
        for c in rows(f"data/parsed/{f}.jsonl"):
            chunks[c["chunk_id"]] = c
    c9 = chunks["12179::clau-9"]
    items = {k: P.locate(c9, clause="3.1", item=k) for k in "abcd"}
    check("12179 clau-9: items (a) to (d) each located once, in order, without overlap",
          [(k, v.start, v.end) for k, v in items.items()],
          [("a", 137, 833), ("b", 834, 1309), ("c", 1310, 1516), ("d", 1517, 1692)])
    check("3.1(d) runs to the end of the chunk, which is the clause's last (single) part",
          (items["d"].text.startswith("d) Ceiling on IPO Funding"), items["d"].end == len(c9["text"].rstrip()),
           c9["part_index"], c9["n_parts"]), (True, True, 1, 1))
    check("the IPO ceiling is in (d) only", [k for k, v in items.items() if "IPO" in v.text], ["d"])
    check("a wrong clause number is declined",
          isinstance(P.locate(c9, clause="3.2", item="d"), P.Declined))
    check("an absent item is declined", isinstance(P.locate(c9, clause="3.1", item="e"), P.Declined))
    twice = dict(c9, text=c9["text"] + " (d) again")
    check("an item marker occurring twice is declined, not guessed",
          P.locate(twice, clause="3.1", item="d"), P.Declined("item marker (d) occurs 2 times in its bounds"))
    check("a Tier B chunk is never given a span",
          isinstance(P.locate(chunks["480::para-5"], clause=None, item="a"), P.Declined)
          and isinstance(P.locate(dict(c9, boundary_confidence="detected"), clause="3.1", item="d"), P.Declined))
    split = dict(c9, part_index=1, n_parts=2)
    check("a span reaching the end of a part that is not the last is declined",
          isinstance(P.locate(split, clause="3.1", item="d"), P.Declined), True)
    check("12721 I(f)(ii): row f. of clause I, item (ii) to the next row, inside the core text",
          (lambda x: (x.start, x.end, x.start >= chunks["12721::clau-2.2"]["overlap_chars"],
                      x.text.endswith("received in these Escrow Accounts.")))(
              P.locate(chunks["12721::clau-2.2"], clause="I", row="f", item="ii")), (1979, 2224, True, True))
    check("12567 2C(a): item (a) under heading C, ending where (b) begins",
          (lambda x: (x.start, x.end, chunks["12567::clau-4"]["text"][x.end:x.end + 5]))(
              P.locate(chunks["12567::clau-4"], clause="C", item="a")), (34, 520, " (b) "))
    check("12256 5.3 and 9.3 located by their numbered headings",
          [(lambda x: (x.start, x.end))(P.locate(chunks[c], clause=n.split(".")[0], sub=n))
           for c, n in (("12256::clau-7", "5.3"), ("12256::clau-16", "9.3"))], [(760, 1108), (692, 1266)])
    check("a whole-chunk provision must be a single part",
          isinstance(P.locate(dict(c9, part_index=1, n_parts=2), clause="3.1", whole_chunk=True), P.Declined))

    # ------------------------------------------------------------------------------------------
    print("\n=== the overlay file ===")
    built = B.build()
    saved = rows("data/parsed/provision_spans.jsonl")
    check("provision_spans.jsonl equals a fresh build, byte for byte",
          pathlib.Path(B.OUT).read_text(encoding="utf-8") == B.serialise(built))
    check("27 rows, by action", collections.Counter(r["applied"] for r in saved),
          {"provision_unit": 3, "replaces_chunk_unit": 2, "parent_start_raised": 15, "not_applied": 7})
    linked = {r["chunk_id"]: r for r in saved if r["row_id"].split("#")[1].startswith("linked-to-")}
    check("source-linked rows (S2 review, step 2): which chunks, which date, which action",
          sorted((c, r["effective_from"], r["applied"]) for c, r in linked.items()),
          [("1080::para-2", "2003-03-04", "parent_start_raised"), ("1080::para-6", None, "not_applied"),
           ("1080::para-7", "2003-03-04", "parent_start_raised"), ("1343::para-6", "2003-09-18", "parent_start_raised"),
           ("1343::para-9", "2003-09-18", "parent_start_raised"), ("1699::clau-9", "2005-04-01", "parent_start_raised"),
           ("480::para-7", "2001-11-01", "parent_start_raised")])
    check("each applied link names the words that make it and a dated 'on and from' passage in the same document",
          [c for c, r in linked.items() if r["applied"] == "parent_start_raised" and not (
              r["link"] and norm_in(r["link"]["quote"], chunks[r["link"]["chunk_id"]]["text"])
              and chunks[r["link"]["chunk_id"]]["document_id"] == r["document_id"]
              and chunks[r["evidence"]["chunk_id"]]["document_id"] == r["document_id"]
              and "on and from" in r["evidence"]["sentence"].lower())], [])
    check("no row other than a linked one carries a link", [r["row_id"] for r in saved if r["link"]
                                                             and r["row_id"] not in {x["row_id"] for x in linked.values()}], [])
    check("every located row's text is exactly its chunk's characters",
          [r["row_id"] for r in saved if r["start_char"] is not None
           and chunks[r["chunk_id"]]["text"][r["start_char"]:r["end_char"]] != r["text"]], [])
    check("every row names a chunk of its own document",
          [r["row_id"] for r in saved if chunks[r["chunk_id"]]["document_id"] != r["document_id"]], [])
    check("every stated date is printed in its evidence sentence; nothing else is dated",
          [r["row_id"] for r in saved if r["effective_from"] and r["effective_from"] not in
           {parse_date(m.group(1)) for m in DATE_TEXT.finditer(r["evidence"]["sentence"])}], [])
    check("start_unknown rows carry no date; stated rows carry one",
          [r["row_id"] for r in saved if (r["effective_from"] is None) !=
           (r["effective_from_status"] in (None, "start_unknown"))], [])
    check("units are made only from located spans",
          [r["row_id"] for r in saved if r["applied"] in ("provision_unit", "replaces_chunk_unit")
           and r["placement"] not in ("located", "whole_chunk")], [])
    check("Tier A only for spans inside a chunk; the whole-chunk rows are 229's",
          sorted((r["row_id"], r["boundary_confidence"]) for r in saved
                 if r["placement"] in ("located", "whole_chunk")),
          [("12179::clau-9#3.1(d)", "structural"), ("12256::clau-16#9.3", "structural"),
           ("12256::clau-7#5.3", "structural"), ("12567::clau-4#2C(a)", "structural"),
           ("12721::clau-2.2#I(f)(ii)", "structural"), ("229::clau-16#2(6)", "detected"),
           ("229::clau-2#2(1)", "detected")])
    complex_docs = {d for d, c in coms.items() if c.get("commencement_complex")}
    check("every commencement-complex document has a reviewed or found row",
          sorted(complex_docs - {r["document_id"] for r in saved}), [])
    pat = re.compile(r"\bon\s+and\s+from\s+(?:the\s+)?(" + DATE_TEXT.pattern + ")", re.I)
    later = sorted({c["chunk_id"] for c in chunks.values() for m in pat.finditer(c["text"][c["overlap_chars"]:])
                    if c["effective_from"] and (parse_date(m.group(1)) or "") > c["effective_from"]})
    check("every chunk printing an operative 'on and from' date later than its own start was read and has "
          "a row (the measurement repeated)", sorted(later),
          sorted(r["chunk_id"] for r in saved if r["row_id"].split("#")[1].startswith("on-and-from-")))
    check("the 12179 span carries the covering letter's sentence and C35 as its rule",
          next((r["evidence"]["rule"], r["evidence"]["chunk_id"], r["effective_from"]) for r in saved
               if r["row_id"] == "12179::clau-9#3.1(d)"), ("C35", "12179::clau-1", "2022-04-01"))
    check("229: start unknown in the overlay, and 31 January 1998 is not used",
          sorted((r["row_id"], r["effective_from"], r["effective_from_status"]) for r in saved if r["document_id"] == 229),
          [("229::clau-16#2(6)", None, "start_unknown"), ("229::clau-2#2(1)", None, "start_unknown")])
    check("225: the retrospective date is recorded for item A(4)(i) and not applied",
          next((r["effective_from"], r["applied"]) for r in saved if r["document_id"] == 225),
          ("2000-01-01", "not_applied"))
    check("6727: 30 June 2011 is a reporting date, never a provision start",
          sorted((r["row_id"], r["effective_from"], r["date_basis"], r["applied"]) for r in saved
                 if r["document_id"] == 6727),
          [("6727::clau-4#8(3) proviso", None, "reporting_reference_date", "not_applied"),
           ("6727::clau-6#21", None, "reporting_reference_date", "not_applied")])
    check("12721: the relative date is left unknown, not computed",
          next((r["effective_from"], r["date_basis"]) for r in saved if r["document_id"] == 12721),
          (None, "relative_date_ambiguous"))
    check("12567: the February 2024 deadline is not a start date",
          next((r["effective_from"], r["date_basis"]) for r in saved if r["document_id"] == 12567),
          (None, "deadline_not_start"))

    # Negative controls: the builder refuses what it cannot verify.
    held = copy.deepcopy(B.REVIEWED)
    try:
        B.REVIEWED[2]["quote"] = "(a) The REs shall review their consumer credit"           # not in the text
        check("a reviewed quotation not in its chunk is refused", raises(B.build, B.BuildError))
        B.REVIEWED[:] = copy.deepcopy(held)
        B.REVIEWED[6]["effective_from"] = "2000-01-13"                                     # not printed
        check("a reviewed date not printed in its sentence is refused", raises(B.build, B.BuildError))
        B.REVIEWED[:] = copy.deepcopy(held)
        B.REVIEWED[2]["locate"] = dict(clause="C", item="z")
        check("a reviewed span that cannot be located is refused", raises(B.build, B.BuildError))
    finally:
        B.REVIEWED[:] = held
    held_link = list(B.LINKED_READ)
    try:
        x = B.LINKED_READ[1]
        B.LINKED_READ[1] = x[:3] + ("The ceiling rate mentioned in paragraph 9",) + x[4:]
        check("a link whose words are not in the source is refused", raises(B.build, B.BuildError))
        B.LINKED_READ[:] = held_link
        B.LINKED_READ[1] = x[:5] + ("480::para-1", "to 12.5 per cent per annum on and from November 1, 2001",
                                    "2001-11-01") + x[8:]
        check("a link to another document's date is refused", raises(B.build, B.BuildError))
        B.LINKED_READ[:] = held_link
        B.LINKED_READ.append(("480::para-1", "letter", "The new rate of interest is applicable", "The new rate of interest",
                              "480::para-1", "480::para-2", B.LINKED_READ[0][6], "2001-11-01", "test"))
        check("a chunk that prints its own 'on and from' date cannot be linked instead", raises(B.build, B.BuildError))
    finally:
        B.LINKED_READ[:] = held_link
    held_oaf = list(B.ON_AND_FROM_READ)
    try:
        B.ON_AND_FROM_READ[0] = ("480::para-1",) + B.ON_AND_FROM_READ[0][1:3] + ("2001-11-02",) + \
            B.ON_AND_FROM_READ[0][4:]
        check("an 'on and from' row whose date differs from its quotation is refused",
              raises(B.build, B.BuildError))
    finally:
        B.ON_AND_FROM_READ[:] = held_oaf

    # ------------------------------------------------------------------------------------------
    print("\n=== units: traceable, no duplication, no inheritance ===")
    units, rejected, src = build_units.build()
    check("units.jsonl equals a fresh build, byte for byte",
          build_units.OUT.read_text(encoding="utf-8") == build_units.serialise(units))
    check("no chunk or overlay row rejected", rejected, [])
    by_id = {u.unit_id: u for u in units}
    spans = [u for u in units if u.unit_kind is UnitKind.PROVISION_SPAN]
    check("each provision unit: id is '<chunk_id>#<provision>', its chunk exists, same document, its "
          "row exists with the same span",
          [u.unit_id for u in spans if u.unit_id != f"{u.chunk_id}#{u.provision}"
           or chunks[u.chunk_id]["document_id"] != u.document_id
           or next(r for r in saved if r["row_id"] == u.unit_id)["start_char"] != u.span[0]], [])
    check("a whole-chunk provision replaces its chunk unit; a span inside a chunk does not",
          (sorted(c for c in ("229::clau-2", "229::clau-16", "12179::clau-9", "12567::clau-4", "12721::clau-2.2")
                  if c in by_id)), ["12179::clau-9", "12567::clau-4", "12721::clau-2.2"])
    check("every chunk is still covered: its own unit or its whole-chunk provision unit",
          [c for c in chunks if c not in by_id and not any(u.chunk_id == c for u in spans)], [])
    check("the parent 12179::clau-9 keeps the framework's date; (a) to (c) are never dated 2022-04-01",
          (by_id["12179::clau-9"].effective_from, [u.unit_id for u in units if u.document_id == 12179
                                                  and u.effective_from == D(2022, 4, 1)
                                                  and any(items[k].text in u.text for k in "abc")]),
          (D(2022, 10, 1), []))
    check("no unit other than the span carries 3.1(d)'s date",
          [u.unit_id for u in units if u.effective_from == D(2022, 4, 1) and u.document_id == 12179],
          ["12179::clau-9#3.1(d)"])
    check("stated and unknown stay distinct: provision units are stated_for_this_provision with a date or "
          "start_unknown without one",
          {(u.effective_from_status.value, u.effective_from is None) for u in spans},
          {("stated_for_this_provision", False), ("start_unknown", True)})

    F = {}
    for corpus, c in build_units.read_chunks():
        F[c["chunk_id"]] = (corpus, c)

    def fx(uid):
        u = by_id[uid]
        corpus, c = F[u.chunk_id]
        if u.unit_kind is UnitKind.PROVISION_SPAN:
            return src.span_facts(c, corpus, next(r for r in saved if r["row_id"] == uid))
        return src.facts(c, corpus)

    def rs(uid, d, cfg=E.DEFAULT_CONFIG):
        dec = E.decide(fx(uid), d, cfg)
        return "eligible" if dec.eligible else dec.reason.value

    def shown(cid, d, cfg=E.DEFAULT_CONFIG):
        group = [u for u in units if u.chunk_id == cid]
        parent = next((u for u in group if u.unit_kind is UnitKind.CHUNK), None)
        return E.present((parent, fx(parent.unit_id)) if parent else None,
                         [(u, fx(u.unit_id)) for u in group if u.unit_kind is UnitKind.PROVISION_SPAN], d, cfg,
                         overlap=F[cid][1]["overlap_chars"])

    print("\n=== eligibility on, before and after every new start date, in every configuration ===")
    for cfg in CONFIGS:
        sp, pa = "12179::clau-9#3.1(d)", "12179::clau-9"
        check(f"[{cfg.value}] 3.1(d): 2022-03-31 not yet, 2022-04-01 and 04-02 eligible; 2025-11-28 withdrawn",
              [rs(sp, d, cfg) for d in (D(2022, 3, 31), D(2022, 4, 1), D(2022, 4, 2), D(2025, 11, 27),
                                        D(2025, 11, 28))],
              ["provision_not_yet", "eligible", "eligible", "eligible", "withdrawn"])
        check(f"[{cfg.value}] its parent: 2022-09-30 not yet, 2022-10-01 and 10-02 eligible",
              [rs(pa, d, cfg) for d in (D(2022, 9, 30), D(2022, 10, 1), D(2022, 10, 2))],
              ["not_yet_in_force", "eligible", "eligible"])
        check(f"[{cfg.value}] 229 2(1) and 2(6), 12567 2C(a), 12721 I(f)(ii): never eligible",
              {rs(u, d, cfg) for u in ("229::clau-2#2(1)", "229::clau-16#2(6)", "12567::clau-4#2C(a)",
                                       "12721::clau-2.2#I(f)(ii)")
               for d in (D(1998, 1, 31), D(1998, 3, 22), D(2023, 11, 16), D(2024, 3, 1), D(2024, 11, 15))},
              {"provision_start_unknown"})
        check(f"[{cfg.value}] 229's other paragraphs keep 31 January 1998 (PIT-01, PIT-02)",
              [rs("229::clau-14", d, cfg) for d in (D(1998, 1, 30), D(1998, 1, 31), D(1998, 2, 1))],
              ["not_yet_in_force", "eligible", "eligible"])
        for cid, start in (("480::para-1", D(2001, 11, 1)), ("480::para-2", D(2001, 11, 1)),
                           ("480::para-5", D(2001, 11, 1)), ("1080::para-1", D(2003, 3, 4)),
                           ("1080::para-5", D(2003, 3, 4)), ("1173::para-4", D(2003, 4, 1)),
                           ("1343::para-5", D(2003, 9, 18)), ("1343::para-8", D(2003, 9, 18)),
                           ("480::para-7", D(2001, 11, 1)), ("1080::para-2", D(2003, 3, 4)),
                           ("1080::para-7", D(2003, 3, 4)), ("1343::para-6", D(2003, 9, 18)),
                           ("1343::para-9", D(2003, 9, 18))):
            check(f"[{cfg.value}] {cid}: the day before {start} waits for the provision; on and after, eligible",
                  [rs(cid, start + timedelta(days=k), cfg) for k in (-1, 0, 1)],
                  ["provision_date_unlocated", "eligible", "eligible"])
        check(f"[{cfg.value}] the notification headings and letterheads keep the issue date; so does 1080 "
              "item 1, which only substitutes a date (not applied)",
              [rs(c, d, cfg) for c, d in (("480::para-4", D(2001, 10, 31)), ("480::para-0", D(2001, 10, 31)),
                                          ("480::para-6", D(2001, 10, 31)), ("1080::para-4", D(2003, 3, 3)),
                                          ("1080::para-6", D(2003, 3, 3)), ("1343::para-4", D(2003, 9, 17)),
                                          ("1343::para-7", D(2003, 9, 17)))], ["eligible"] * 7)
        check(f"[{cfg.value}] 225 is never eligible; 6727 still starts on its issue date (DIFF-15)",
              ({rs(f"225::para-{i}", d, cfg) for i in range(5) for d in (D(2000, 1, 1), D(2000, 1, 13))},
               [rs("6727::clau-4", d, cfg) for d in (D(2011, 6, 30), D(2011, 9, 21), D(2011, 9, 22))]),
              ({"start_date_unknown"}, ["not_yet_in_force", "not_yet_in_force", "eligible"]))

    print("\n=== the established reason order, other reasons kept (decision 3) ===")
    dec = E.decide(fx("480::para-1"), D(2001, 10, 30))
    check("before both dates: not_yet_in_force is primary, provision_date_unlocated is kept beside it",
          (dec.reason, [x.reason for x in dec.also_excluded_by]),
          (RSN.NOT_YET_IN_FORCE, [RSN.PROVISION_DATE_UNLOCATED]))
    dec = E.decide(fx("480::para-1"), D(2001, 10, 31))
    check("on the issue date: provision_date_unlocated, resting on 2001-11-01, with the sentence",
          (dec.reason, dec.exclusion.reason_date, dec.exclusion.sentence),
          (RSN.PROVISION_DATE_UNLOCATED, D(2001, 11, 1), "to 12.5 per cent per annum on and from November 1, 2001"))
    dec = E.decide(fx("12179::clau-9#3.1(d)"), D(2022, 3, 1))
    check("a span's own start: provision_not_yet with the covering letter's sentence",
          (dec.reason, dec.exclusion.reason_date, "3.1(d) of the Annex" in dec.exclusion.sentence),
          (RSN.PROVISION_NOT_YET, D(2022, 4, 1), True))
    dec = E.decide(fx("12179::clau-9#3.1(d)"), D(2026, 1, 1))
    check("ended: the withdrawal is primary for the span as for its parent",
          (dec.reason, E.decide(fx("12179::clau-9"), D(2026, 1, 1)).reason), (RSN.WITHDRAWN, RSN.WITHDRAWN))
    dec = E.decide(fx("12567::clau-4#2C(a)"), D(2024, 1, 1))
    check("start unknown is a never reason, and the only one recorded",
          (dec.reason, dec.also_excluded_by, "February 29, 2024" in dec.exclusion.sentence),
          (RSN.PROVISION_START_UNKNOWN, (), True))

    print("\n=== presentation: each text once, ineligible spans cut out ===")
    s = shown("12179::clau-9", D(2022, 5, 1))
    check("2022-05-01 (PIT-30): only item (d) is shown, through its own unit",
          [(x.unit_id, x.text == items["d"].text) for x in s], [("12179::clau-9#3.1(d)", True)])
    check("... so (a) to (c) are not shown on that date", [k for k in "abc" if any(items[k].text in x.text for x in s)], [])
    check("2022-03-31: nothing of clau-9 is shown", shown("12179::clau-9", D(2022, 3, 31)), ())
    s = shown("12179::clau-9", D(2022, 10, 1))
    check("2022-10-01: the parent is shown whole, once; (d) is not shown a second time",
          [(x.unit_id, x.masked, sum(items["d"].text in y.text for y in s)) for x in s],
          [("12179::clau-9", (), 1)])
    s = shown("12567::clau-4", D(2024, 1, 1))
    a_text = next(r["text"] for r in saved if r["row_id"] == "12567::clau-4#2C(a)")
    check("12567 clau-4 on 2024-01-01: shown with 2C(a) cut out (no note in the text), item (b) still there",
          [(x.unit_id, x.masked, a_text in x.text, "2C(a)" in x.text and "start" in x.text,
            "(b) All top-up" in x.text) for x in s],
          [("12567::clau-4", ("12567::clau-4#2C(a)",), False, False, True)])
    check("... the cut is metadata (D-S3c): provision, offsets in the chunk, reason; the text is the source "
          "minus those offsets",
          [([(c.provision, c.span, c.reason) for c in x.cuts], x.segments,
            x.text == "".join(F["12567::clau-4"][1]["text"][a:b] for a, b in x.segments)) for x in s],
          [([("2C(a)", (34, 520), RSN.PROVISION_START_UNKNOWN)], ((0, 34), (520, len(F["12567::clau-4"][1]["text"]))),
            True)])
    s = shown("12721::clau-2.2", D(2024, 12, 1))
    ii = next(r["text"] for r in saved if r["row_id"] == "12721::clau-2.2#I(f)(ii)")
    check("12721 clau-2.2 on 2024-12-01: shown with I(f)(ii) masked, the rest of row f there",
          [(x.unit_id, ii in x.text, "(i) Fund transfer between the participants" in x.text) for x in s],
          [("12721::clau-2.2", False, True)])
    check("229 clau-2 is never shown: its only unit is the never-eligible provision",
          {shown("229::clau-2", d) for d in (D(1998, 1, 31), D(2000, 1, 1))}, {()})
    dup = []
    for u in spans:
        for d in E.change_dates(fx(u.unit_id)) + E.change_dates(fx(u.chunk_id) if u.chunk_id in by_id else fx(u.unit_id)):
            for k in (-1, 0, 1):
                for cfg in CONFIGS:
                    texts = [x.text for x in shown(u.chunk_id, d + timedelta(days=k), cfg)]
                    if sum(u.text in t for t in texts) > 1:
                        dup.append((u.unit_id, d + timedelta(days=k), cfg.value))
    check("no span's text is shown twice on any change date, the day before or after, in any configuration",
          dup, [])
    tampered = RetrievalUnit.from_dict(dict(by_id["12567::clau-4#2C(a)"].to_dict(), span=[35, 521]))
    check("present() refuses a span whose offsets do not match its parent's text",
          raises(lambda: E.present((by_id["12567::clau-4"], fx("12567::clau-4")),
                                   [(tampered, fx("12567::clau-4#2C(a)"))], D(2024, 1, 1)), E.EligibilityError))

    print("\n=== date ranges are split at every new start, never collapsed ===")
    r = E.decide_range(fx("12179::clau-9#3.1(d)"), *E.calendar_year(2022))
    check("3.1(d) over 2022: not yet to 31 March, then eligible", (r.coverage, [(x.first, x.last, x.reason)
                                                                    for x in r.segments]),
          ("partly", [(D(2022, 1, 1), D(2022, 3, 31), RSN.PROVISION_NOT_YET), (D(2022, 4, 1), D(2022, 12, 31), None)]))
    r = E.decide_range(fx("12179::clau-9"), *E.calendar_year(2022))
    check("its parent over 2022: not yet to 30 September, then eligible", [(x.first, x.last, x.reason) for x in r.segments],
          [(D(2022, 1, 1), D(2022, 9, 30), RSN.NOT_YET_IN_FORCE), (D(2022, 10, 1), D(2022, 12, 31), None)])
    r = E.decide_range(fx("480::para-1"), D(2001, 10, 1), D(2001, 11, 30))
    check("480 para-1 over October-November 2001: not yet, one day waiting for the provision, then eligible",
          [(x.first, x.last, x.reason) for x in r.segments],
          [(D(2001, 10, 1), D(2001, 10, 30), RSN.NOT_YET_IN_FORCE),
           (D(2001, 10, 31), D(2001, 10, 31), RSN.PROVISION_DATE_UNLOCATED),
           (D(2001, 11, 1), D(2001, 11, 30), None)])
    r = E.decide_range(fx("12567::clau-4#2C(a)"), *E.calendar_year(2024))
    check("2C(a) over 2024: never", (r.coverage, [x.reason for x in r.segments]),
          ("never", [RSN.PROVISION_START_UNKNOWN]))

    print("\n=== flags ===")
    check("the S2 flags, on the expected units",
          {fl: sorted(u.unit_id for u in units if fl in u.flags) for fl in
           ("provision_span", "replaces_chunk_unit", "contains_dated_provision")},
          {"provision_span": sorted(u.unit_id for u in spans),
           "replaces_chunk_unit": ["229::clau-16#2(6)", "229::clau-2#2(1)"],
           "contains_dated_provision": ["12179::clau-9", "12567::clau-4", "12721::clau-2.2"]})
    # S2 review, step 3, found that a unit's text is its chunk's core text, so two parents hold the
    # characters of a never-eligible span: indexed as units, 2C(a) and I(f)(ii) would reach dense and
    # BM25 ranking whenever their parent is eligible. S3 indexes search entries instead (D-S3b). The
    # unit-level fact still holds (units are unchanged on purpose); the check is that no search entry
    # ever carries such text, and that 12179 (d) is never searchable twice on one date.
    from src.index import build_search_entries as BSE
    leaky = sorted(u.unit_id for u in units if u.unit_kind is UnitKind.CHUNK and any(
        s.chunk_id == u.chunk_id and s.text in u.text and E.window(fx(s.unit_id), E.DEFAULT_CONFIG).is_empty
        for s in spans))
    check("units still hold never-eligible span text in exactly the two parents (unchanged by S4)",
          leaky, ["12567::clau-4", "12721::clau-2.2"])
    entries = BSE.load()
    check("SearchEntry prevents the leak: no entry of any unit carries a never-eligible span's text",
          [(s.unit_id, e.entry_id) for s in spans if E.window(fx(s.unit_id), E.DEFAULT_CONFIG).is_empty
           for e in entries if s.text in e.text], [])
    twice = [(d, cfg.value) for cfg in CONFIGS for d in (D(2022, 4, 1), D(2022, 9, 30), D(2022, 10, 1),
                                                         D(2023, 1, 1), D(2025, 11, 27))
             if sum(items["d"].text in e.text for e in entries if e.covers(d, cfg)) != 1]
    check("... and 12179 (d) is searchable exactly once on each date it is in force", twice, [])
    check("provision_date_unlocated on the fifteen chunks with a raised start",
          sorted(u.unit_id for u in units if "provision_date_unlocated" in u.flags),
          sorted(r["chunk_id"] for r in saved if r["applied"] == "parent_start_raised"))
    check("S1's issue-date flag for 225 is gone", [u.unit_id for u in units
                                                   if "start_from_issue_date_clause_unparsed" in u.flags], [])

    # ------------------------------------------------------------------------------------------
    print("\n=== nothing protected was written ===")
    check("chunks, documents, commencement, withdrawals, relationships and questions are byte-identical "
          "after every build in this run", {p: sha(p) for p in PROTECTED}, before)
    check("no chunk record carries an overlay field",
          [c for c, ch in chunks.items() if {"provision", "span", "start_char", "masked"} & set(ch)], [])
    check("the overlay's chunks keep their own dates",
          [(c, chunks[c]["effective_from"]) for c in ("12179::clau-9", "229::clau-2", "229::clau-16",
                                                      "480::para-1", "1080::para-1", "225::para-5")],
          [("12179::clau-9", "2022-10-01"), ("229::clau-2", "1998-01-31"), ("229::clau-16", "1998-01-31"),
           ("480::para-1", "2001-10-31"), ("1080::para-1", "2003-03-03"), ("225::para-5", "2000-01-13")])

    print("\nPASS" if not failures else f"\nFAIL ({len(failures)})")
    for f_ in failures:
        print("  -", f_)
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
