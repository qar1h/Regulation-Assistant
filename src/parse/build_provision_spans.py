"""Build data/parsed/provision_spans.jsonl: the provision-date overlay (Phase 5, S2).

The overlay is additive. It never changes a chunk, a commencement record or a document. Each row
says one thing about one provision: where it is (if it can be fixed), what start date it has (if
the source states one), and how that reaches eligibility. Eligibility (`src/retrieve/eligibility`)
and the unit builder (`src/index/build_units`) read it; nothing else does.

Two kinds of row:

1. Found by rule. `provision_starts` (C35, unchanged) over every commencement record, and
   `on_and_from_starts` (the narrow S2 addition) over every commencement sentence, dated mention
   and document sentence. C35 finds one provision, 12179 para 3.1(d) of the Annex. The "on and
   from" expression finds none.
2. Read by hand (`REVIEWED`), each with the quotation that supports it. The builder refuses to
   write a row whose quotation is not in the chunk it names, whose date is not printed in its
   evidence sentence, or whose span cannot be located as described. A reviewed row never
   creates a date: `effective_from` is either a date printed in the quoted sentence, or null.

`applied` says what eligibility does with the row:

| applied | effect |
|---|---|
| `provision_unit` | a retrieval unit `<chunk_id>#<provision>` for the span, with its own start; the parent chunk unit stays, and masks the span on any date the span is not eligible |
| `replaces_chunk_unit` | the provision is the whole chunk: the provision unit stands in for the chunk unit |
| `parent_start_raised` | the provision is in this chunk but its boundaries cannot be fixed (Tier B): the chunk unit is not eligible before the provision's date (`provision_date_unlocated`) |
| `not_applied` | recorded for review; eligibility is unchanged, and the note says why |

    ./venv/Scripts/python.exe -m src.parse.build_provision_spans
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .extract_html import DATE_TEXT, parse_date
from .provisions import (Declined, locate, on_and_from_starts, provision_ref, provision_starts,
                         sentences)

ROOT = Path(__file__).resolve().parents[2]
PARSED = ROOT / "data" / "parsed"
OUT = PARSED / "provision_spans.jsonl"

STATED = "stated_for_this_provision"
UNKNOWN = "start_unknown"

# ---------------------------------------------------------------------------------------------
# Reviewed rows. Every quotation was read in the chunk text; the builder checks it again.
# ---------------------------------------------------------------------------------------------

# Commencement-complex documents (§9): the commencement sentence scopes itself to paragraphs.
REVIEWED = [
    # 229: Tier B, no issue date. "While the modified norms referred to in paragraphs 2(1) and
    # 2(6) above shall come into effect immediately, those referred to in other paragraphs shall be
    # deemed to have come into force retrospectively with effect from January 31, 1998."
    # "Immediately" means the issue date (§9 rule 2), and the page has none, so the start of 2(1)
    # and 2(6) is unknown. 31 January 1998 belongs to the OTHER paragraphs and is not theirs.
    # The detector cut the document exactly at these paragraphs: clau-2 is all of "(1) Income
    # recognition norms" (clau-3 opens "(2)"), clau-16 is all of "(6) Default in repayment ..."
    # (clau-17 opens "3. Commencement").
    dict(document_id=229, chunk_id="229::clau-2", provision="2(1)", locate=dict(clause="(1)", whole_chunk=True),
         quote="(1) Income recognition norms", next_chunk_opens="(2)",
         status=UNKNOWN, date_basis="issue_date_unknown", applied="replaces_chunk_unit",
         evidence_chunk="229::clau-17",
         sentence="While the modified norms referred to in paragraphs 2(1) and 2(6) above shall come into effect "
                  "immediately, those referred to in other paragraphs shall be deemed to have come into force "
                  "retrospectively with effect from January 31, 1998.",
         note="Comes into effect 'immediately', which is the issue date, and 229 prints none. 31 January 1998 "
              "is the date of the other paragraphs and is not used. The chunk is exactly this paragraph, so "
              "the provision unit replaces the chunk unit; it is never eligible (provision_start_unknown)."),
    dict(document_id=229, chunk_id="229::clau-16", provision="2(6)", locate=dict(clause="(6)", whole_chunk=True),
         quote="(6) Default in repayment of public deposits", next_chunk_opens="3. Commencement",
         status=UNKNOWN, date_basis="issue_date_unknown", applied="replaces_chunk_unit",
         evidence_chunk="229::clau-17",
         sentence="While the modified norms referred to in paragraphs 2(1) and 2(6) above shall come into effect "
                  "immediately, those referred to in other paragraphs shall be deemed to have come into force "
                  "retrospectively with effect from January 31, 1998.",
         note="As 2(1): 'immediately' with no issue date on the page. Never eligible."),

    # 12567: "The above instructions, other than paragraph 2C(a), shall come into force with
    # immediate effect. All REs shall endeavour to comply with the provisions at paragraph 2C(a) at
    # the earliest, but in any case shall implement them by no later than February 29, 2024."
    # 2C(a) is item (a) under heading "C. Strengthening credit standards" (clau-4); paragraph 2
    # opens in clau-1. 29 February 2024 is a compliance deadline, not a start date (C27, C31).
    dict(document_id=12567, chunk_id="12567::clau-4", provision="2C(a)", locate=dict(clause="C", item="a"),
         quote="(a) The REs shall review their extant sectoral exposure limits for consumer credit",
         status=UNKNOWN, date_basis="deadline_not_start", applied="provision_unit",
         evidence_chunk="12567::clau-4",
         sentence="The above instructions, other than paragraph 2C(a), shall come into force with immediate effect. "
                  "All REs shall endeavour to comply with the provisions at paragraph 2C(a) at the earliest, but in "
                  "any case shall implement them by no later than February 29, 2024.",
         note="Excluded from 'immediate effect'; the only date given is a deadline to implement by, which is "
              "not a start date. Start unknown: the span is masked in its parent on every date. The gold "
              "passages of PIT-34, PIT-35, DIFF-18 and DIFF-19 are in 2A (clau-2), outside this span."),

    # 12721: "The amended provisions contained in this circular except item I(f)(ii) of the
    # enclosed Annex shall come into effect immediately. Item I(f)(ii) of the Annex shall be
    # effective from ninety days of the date of this circular." Dated 16 August 2024. "Ninety days
    # of" the date is 14 November 2024 counting the date as day one, 15 November counting from
    # the day after; the text does not say which.
    dict(document_id=12721, chunk_id="12721::clau-2.2", provision="I(f)(ii)",
         locate=dict(clause="I", row="f", item="ii"),
         quote="(ii) The funds transferred into the Lenders\u2019 Escrow Account and Borrowers\u2019 Escrow Account",
         status=UNKNOWN, date_basis="relative_date_ambiguous", applied="provision_unit",
         evidence_chunk="12721::clau-1",
         sentence="Item I(f)(ii) of the Annex shall be effective from ninety days of the date of this circular.",
         note="The start is relative ('ninety days of the date of this circular', 16 August 2024): 14 or 15 "
              "November 2024 depending on how the days are counted. Neither is printed, so neither is used. "
              "Start unknown: masked in its parent on every date. No gold passage is in this span."),

    # 12256: "1.2 These directions shall be effective from April 01, 2022, subject to stipulations
    # as at paragraphs 5.3 and 9.3." 5.3 lets existing over-limit loans run to maturity; 9.3 gives
    # 'not for profit' companies three months to apply for registration. Neither states a start
    # date of its own. 12256 is mutable, so it is never eligible in any case (text as of 2026).
    dict(document_id=12256, chunk_id="12256::clau-7", provision="5.3", locate=dict(clause="5", sub="5.3"),
         quote="5.3 Existing loans, for which outflows on account of repayment",
         status=None, date_basis="no_separate_start_date", applied="not_applied",
         evidence_chunk="12256::clau-3",
         sentence="1.2 These directions shall be effective from April 01, 2022, subject to stipulations as at "
                  "paragraphs 5.3 and 9.3.",
         note="A transition stipulation (existing loans may mature), not a separate start date. Located for the "
              "record; nothing is applied. 12256 is mutable and never eligible."),
    dict(document_id=12256, chunk_id="12256::clau-16", provision="9.3", locate=dict(clause="9", sub="9.3"),
         quote="9.3 \u2018Not for profit\u2019 companies that are not eligible for the exemptions",
         status=None, date_basis="no_separate_start_date", applied="not_applied",
         evidence_chunk="12256::clau-3",
         sentence="1.2 These directions shall be effective from April 01, 2022, subject to stipulations as at "
                  "paragraphs 5.3 and 9.3.",
         note="'within three months of the issuance of this circular' is a deadline to apply for registration, "
              "not a start date. Located for the record; nothing is applied."),

    # 225: status unparsed_clause. The sentence the commencement parser took as the document's is
    # the last sentence of item A(4)(i) (term deposits counted as liquid assets), in a paragraph
    # window (Tier B). Its date can be read (1 January 2000) but belongs to that item only, which
    # cannot be located; the rest of 225 has no stated start.
    dict(document_id=225, chunk_id="225::para-5", provision="A(4)(i)", locate=None,
         quote="These instructions are effective retrospectively from the first day of the quarter beginning "
               "January 1, 2000.",
         status=STATED, date_basis="stated", effective_from="2000-01-01", applied="not_applied",
         evidence_chunk="225::para-5",
         sentence="These instructions are effective retrospectively from the first day of the quarter beginning "
                  "January 1, 2000.",
         note="Not the circular's commencement clause: it closes item A(4)(i) only. The date is printed but "
              "the item cannot be located in a Tier B paragraph window, and it cannot date the rest of 225. "
              "225 stays start_date_unknown (the S1 rule that opened it on its issue date is withdrawn: S2 "
              "decision 4, corrections C38)."),

    # 6727 / DIFF-15: issued 22 September 2011, amending 'with immediate effect'. The covering
    # letter says "The first such return in NBS 1, NBS 2 and NBS 7 may be submitted beginning from
    # the quarter ended June 2011". So 30 June 2011 is the first reporting quarter, not the date
    # the obligation began.
    dict(document_id=6727, chunk_id="6727::clau-4", provision="8(3) proviso", locate=None,
         quote="provided that with effect from June 30, 2011 such return shall be submitted quarterly online",
         status=None, date_basis="reporting_reference_date", effective_from=None, applied="not_applied",
         evidence_chunk="6727::clau-1",
         sentence="The first such return in NBS 1, NBS 2 and NBS 7 may be submitted beginning from the quarter "
                  "ended June 2011",
         note="'With effect from June 30, 2011' names the first quarter reported on; the obligation was created "
              "on 22 September 2011 'with immediate effect'. A 'with effect from' mention is not a provision "
              "start (C35), and no text of 6727 existed before its issue date. Not applied (DIFF-15)."),
    dict(document_id=6727, chunk_id="6727::clau-6", provision="21", locate=None,
         quote="21. With effect from June 30, 2011, all Non-banking financial companies",
         status=None, date_basis="reporting_reference_date", effective_from=None, applied="not_applied",
         evidence_chunk="6727::clau-1",
         sentence="The first such return in NBS 1, NBS 2 and NBS 7 may be submitted beginning from the quarter "
                  "ended June 2011",
         note="As the 8(3) proviso: the first quarter reported on, not a start date. Not applied (DIFF-15)."),
]

# Operative "on and from <date>" in a document's own provisions, later than the chunk's start.
# Found by measuring every chunk (findings F17), then each read. None of these is a commencement
# sentence, so `on_and_from_starts` rightly does not match them. All are Tier B (paragraph
# windows or detected boundaries): the provision is in the chunk, its boundaries are not fixed.
ON_AND_FROM_READ = [
    # (chunk_id, provision label, quotation holding the date, date, applied, note)
    ("480::para-1", "covering letter, ceiling rate",
     "to 12.5 per cent per annum on and from November 1, 2001", "2001-11-01", "parent_start_raised",
     "The new ceiling applies on and from 1 November 2001; the circular is dated 31 October 2001. PIT-09."),
    ("480::para-2", "covering letter para 2", "2. On and from November 1, 2001, the ceiling rate of interest",
     "2001-11-01", "parent_start_raised", "Extends the 1 November 2001 ceiling to chit fund and nidhi companies."),
    ("480::para-5", "Notification 151: para 4(7) as substituted",
     "(7) On and from November 1, 2001 no non-banking financial company shall invite", "2001-11-01",
     "parent_start_raised", "The substituted sub-paragraph states its own start."),
    ("1080::para-1", "covering letter, ceiling rate",
     "should be revised to 11 per cent per annum on and from March 4, 2003", "2003-03-04", "parent_start_raised",
     "The new ceiling applies on and from 4 March 2003; the circular is dated 3 March 2003. PIT-10, PIT-11."),
    ("1080::para-5", "Notification 165: para 4(7) as substituted",
     "(7) On and from March 4, 2003 no non-banking financial company shall invite", "2003-03-04",
     "parent_start_raised", "The substituted sub-paragraph states its own start."),
    ("1173::para-4", "covering letter item (ii)",
     "The above changes would be applicable to deposits received on and from April 1, 2003", "2003-04-01",
     "parent_start_raised", "The changed investment rule applies to deposits received from 1 April 2003."),
    ("1343::para-5", "Notification: para 4(7A) as inserted",
     "\"(7A)On and from September 18, 2003, no non-banking financial company shall invite", "2003-09-18",
     "parent_start_raised", "Same form as 480 and 1080: the inserted sub-paragraph states its own start."),
    ("1343::para-8", "Notification: para 9A(2) as inserted",
     "\"(2)On and from September 18, 2003, no non-banking financial company shall invite", "2003-09-18",
     "parent_start_raised", "Same form: the inserted sub-paragraph states its own start."),
    ("1699::clau-8", "para 2: para 10(2)(1)(ii) substituted",
     "2.On and from April 1, 2005, sub-clause (ii) of clause (1) of sub-paragraph (2) of paragraph 10 shall be "
     "substituted", "2005-04-01", "parent_start_raised",
     "The substitution takes effect on 1 April 2005; the circular (15 June 2004) is otherwise immediate."),
    ("9::para-32", "covering letter, liquid assets",
     "will be 15 percent of such deposits on and from April 1, 1999 as already notified vide our Notification "
     "No.122 of January 31, 1998", "1999-04-01", "not_applied",
     "A cross-reference: the date belongs to Notification 122 of 31 January 1998 ('as already notified'), "
     "not to a provision of this document (§9 rule 3). Not applied."),
]


# Chunks that print no "on and from" date themselves, but whose text the source itself ties to a
# provision that does (S2 review, step 2). Similar wording is not enough: each row names the words
# in the source that make the link, and the builder checks them. Tier B throughout.
# (chunk_id, label, quotation in the chunk, linking quotation, its chunk, dated chunk,
#  dated quotation, date, note)
LINKED_READ = [
    ("480::para-7", "Notification 152: para 9A of the 1977 Directions amended",
     "In paragraph 9A, in clause (a), for the word", "the word & figures \"November 1, 2001\" shall be substituted",
     "480::para-7", "480::para-2",
     "2. On and from November 1, 2001, the ceiling rate of interest of 12.5 per cent per annum is also applicable to "
     "the deposits accepted / renewed, as per the directions prescribed by RBI, by miscellaneous non-banking companies "
     "(chit fund companies)", "2001-11-01",
     "Notification 152 amends the Miscellaneous Non-Banking Companies Directions (480::para-6), puts 'November 1, "
     "2001' into paragraph 9A as its date and sets clause (a) to twelve and a half. The covering letter states that "
     "the 12.5 per cent ceiling applies to miscellaneous non-banking companies on and from 1 November 2001, and "
     "encloses 'the amending Notifications No. 151 and 152'."),
    ("1080::para-2", "covering letter para 2",
     "The above ceiling rate of interest of 11 per cent per annum is also applicable to the deposits accepted",
     "The above ceiling rate of interest of 11 per cent per annum", "1080::para-2", "1080::para-1",
     "should be revised to 11 per cent per annum on and from March 4, 2003", "2003-03-04",
     "'The above ceiling rate' is the rate paragraph 1 sets 'on and from March 4, 2003'. Paragraph 2 extends that "
     "ceiling to chit fund companies; it does not set a ceiling of its own."),
    ("1080::para-7", "Notification 166: para 9A(a) of the 1977 Directions amended",
     "In paragraph 9A, in clause (a), for the word \"twelve and a half\", the words \"eleven\" shall be substituted",
     "the words and figures \"March 4, 2003\" shall be substituted", "1080::para-6", "1080::para-1",
     "should be revised to 11 per cent per annum on and from March 4, 2003", "2003-03-04",
     "Item 2 of Notification 166, whose item 1 (1080::para-6) puts 'March 4, 2003' into the same paragraph 9A. "
     "The covering letter dates the 11 per cent ceiling for chit fund companies ('The above ceiling rate ... is "
     "also applicable', para 2) from 4 March 2003 and encloses 'the amending Notifications No. 165 and 166'."),
    ("1343::para-6", "Notification 174: Explanation to para 4(7A)",
     "The period of above deposits shall be not less than one year and not more than three years.\"",
     "The period of above deposits", "1343::para-6", "1343::para-5",
     "\"(7A)On and from September 18, 2003, no non-banking financial company shall invite", "2003-09-18",
     "The Explanation closes the quotation that opens at '\"(7A)On and from September 18, 2003' in para-5: it is "
     "part of the inserted sub-paragraph (7A), and 'above deposits' are the deposits (7A) governs."),
    ("1343::para-9", "Notification 175: Explanation to para 9A(2)",
     "Explanation The period of above deposits shall be not less than one year and not more than three years.\"",
     "The period of above deposits", "1343::para-9", "1343::para-8",
     "\"(2)On and from September 18, 2003, no non-banking financial company shall invite", "2003-09-18",
     "The Explanation closes the quotation that opens at '\"(2)On and from September 18, 2003' in para-8: it is part "
     "of the inserted sub-paragraph 9A(2)."),
    ("1699::clau-9", "para 2: the substituted para 10(2)(1)(ii), continued",
     "(a) Approved securities", "'(ii) Investments", "1699::clau-8", "1699::clau-8",
     "2.On and from April 1, 2005, sub-clause (ii) of clause (1) of sub-paragraph (2) of paragraph 10 shall be "
     "substituted", "2005-04-01",
     "The table (a) to (d) continues the substituted sub-clause '(ii) Investments' opened in clau-8; the closing "
     "quotation mark is in this chunk. 1699 is mutable, so the change has no effect on eligibility."),
]

# Read in the same pass and left on the issue date: the chunk prints the date only as a
# substituted word, and holds the notification's own operative words, which took immediate effect.
LINKED_NOT_APPLIED = [
    ("1080::para-6", "Notification 166: heading and item 1",
     "the words and figures \"March 4, 2003\" shall be substituted", "2003-03-04",
     "The notification heading 'shall stand amended with immediate effect' is in force on 3 March 2003, and item 1 "
     "only replaces one date with another; the chunk states no ceiling. Raising it would hide the heading for a day "
     "and remove no stale rule, so it keeps 3 March 2003."),
]


def norm(text: str) -> str:
    for a, b in (("\u201c", '"'), ("\u201d", '"'), ("\u2018", "'"), ("\u2019", "'"), ("\u00a0", " ")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text or "").strip()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


class BuildError(ValueError):
    pass


def printed_dates(sentence: str) -> set[str]:
    return {d for m in DATE_TEXT.finditer(sentence) if (d := parse_date(m.group(1)))}


def load(root: Path = ROOT):
    parsed = root / "data" / "parsed"
    chunks = {}
    for corpus, f in (("withdrawn", "chunks"), ("live", "live_chunks")):
        for c in read_jsonl(parsed / f"{f}.jsonl"):
            chunks[c["chunk_id"]] = (corpus, c)
    docs = {d["id"]: d for f in ("documents", "live_documents") for d in read_jsonl(parsed / f"{f}.jsonl")}
    coms = {c["doc_id"]: c for f in ("commencement", "live_commencement")
            for c in read_jsonl(parsed / f"{f}.jsonl")}
    return chunks, docs, coms


def row(corpus, chunk, *, provision, in_annex, placement, located, effective_from, status, date_basis,
        rule, evidence_chunk, sentence, applied, note, locator):
    return {
        "row_id": f"{chunk['chunk_id']}#{provision}",
        "document_id": chunk["document_id"],
        "corpus": corpus,
        "chunk_id": chunk["chunk_id"],
        "provision": provision,
        "in_annex": in_annex,
        "placement": placement,
        "start_char": located.start if located else None,
        "end_char": located.end if located else None,
        "text": located.text if located else None,
        "locator": locator,
        "effective_from": effective_from,
        "effective_from_status": status,
        "date_basis": date_basis,
        "evidence": {"rule": rule, "chunk_id": evidence_chunk, "sentence": sentence},
        "applied": applied,
        "tier": chunk.get("tier") or ("live" if corpus == "live" else None),
        "boundary_confidence": chunk["boundary_confidence"],
        "chunk_effective_from": chunk["effective_from"],
        "note": note,
        "link": None,
    }


def build(root: Path = ROOT) -> list[dict]:
    chunks, docs, coms = load(root)
    by_doc: dict[int, list[dict]] = {}
    for corpus, c in chunks.values():
        by_doc.setdefault(c["document_id"], []).append(c)
    out = []

    def chunk_text_has(cid, quote):
        if cid not in chunks:
            raise BuildError(f"{cid}: no such chunk")
        if norm(quote) not in norm(chunks[cid][1]["text"]):
            raise BuildError(f"{cid}: quotation not in the chunk: {quote[:70]!r}")

    # 1. C35, over every commencement record.
    for doc_id in sorted(coms):
        for p in provision_starts(coms[doc_id]):
            ref = provision_ref(p)
            cands = [c for c in by_doc.get(doc_id, []) if c.get("clause_ref")
                     and re.match(r"\s*%s(?!\.?\d)" % re.escape(p["number"]), c["clause_ref"])
                     and c.get("part_index", 1) == 1]
            evidence = next((c["chunk_id"] for c in by_doc.get(doc_id, [])
                             if norm(p["sentence"]) in norm(c["text"])), None)
            if len(cands) != 1:
                raise BuildError(f"{doc_id} para {ref}: {len(cands)} chunks carry clause {p['number']}; "
                                 "add a reviewed row rather than guessing")
            corpus, c = chunks[cands[0]["chunk_id"]]
            if p["in_annex"] and not any(norm(x["text"]).startswith("Annex") for x in by_doc[doc_id]
                                         if _order(x["chunk_id"]) < _order(c["chunk_id"])):
                raise BuildError(f"{doc_id} para {ref} of the Annex: no Annex heading before {c['chunk_id']}")
            loc = locate(c, clause=p["number"], item=p["items"][-1] if p["items"] else None)
            if isinstance(loc, Declined):
                raise BuildError(f"{doc_id} para {ref}: {loc.why}")
            if p["date"] not in printed_dates(p["sentence"]):
                raise BuildError(f"{doc_id} para {ref}: {p['date']} is not printed in its sentence")
            out.append(row(corpus, c, provision=ref, in_annex=p["in_annex"], placement="located", located=loc,
                           effective_from=p["date"], status=STATED, date_basis="stated", rule="C35",
                           evidence_chunk=evidence, sentence=p["sentence"], applied="provision_unit",
                           note="Found by the C35 expression in dated_mentions. The rest of the chunk keeps the "
                                "document's date; the span has its own.", locator=loc.how))

    # 2. "on and from" commencement wording: commencement sentences, dated mentions, documents.
    hits = []
    for doc_id in sorted(set(coms) | set(docs)):
        com = coms.get(doc_id, {})
        texts = [com.get("sentence") or ""] + [m["sentence"] for m in com.get("dated_mentions", [])]
        texts += sentences((docs.get(doc_id) or {}).get("text") or "")
        hits += [(doc_id, p) for p in on_and_from_starts(texts)]
    if hits:
        # None in the corpus at S2. A new one must be read before it is applied.
        raise BuildError(f"'shall come into effect on and from' found, review before applying: "
                         f"{[(d, provision_ref(p), p['date']) for d, p in hits]}")

    # 3. Reviewed rows.
    for r in REVIEWED:
        cid = r["chunk_id"]
        chunk_text_has(cid, r["quote"])
        chunk_text_has(r["evidence_chunk"], r["sentence"])
        corpus, c = chunks[cid]
        eff = r.get("effective_from")
        if eff is not None and eff not in printed_dates(r["sentence"]):
            raise BuildError(f"{cid}: {eff} is not printed in its evidence sentence")
        if (eff is None) != (r["status"] in (UNKNOWN, None)):
            raise BuildError(f"{cid}: status {r['status']} and date {eff} disagree")
        loc, placement, how = None, "undetermined", "not attempted: Tier B paragraph window"
        if r["locate"] is not None:
            loc = locate(c, **r["locate"])
            if isinstance(loc, Declined):
                raise BuildError(f"{cid} {r['provision']}: {loc.why}")
            if not norm(loc.text).startswith(norm(r["quote"])[:40]):
                raise BuildError(f"{cid} {r['provision']}: the span does not open with the quotation")
            placement, how = ("whole_chunk" if r["locate"].get("whole_chunk") else "located"), loc.how
            if r.get("next_chunk_opens"):
                sibs = sorted(by_doc[c["document_id"]], key=lambda x: _order(x["chunk_id"]))
                nxt = sibs[sibs.index(c) + 1]
                if not norm(nxt["text"]).startswith(r["next_chunk_opens"]):
                    raise BuildError(f"{cid}: the next chunk does not open with {r['next_chunk_opens']!r}")
        elif r["applied"] in ("provision_unit", "replaces_chunk_unit"):
            raise BuildError(f"{cid}: a unit needs a located span")
        out.append(row(corpus, c, provision=r["provision"], in_annex=False, placement=placement, located=loc,
                       effective_from=eff, status=r["status"], date_basis=r["date_basis"], rule="reviewed",
                       evidence_chunk=r["evidence_chunk"], sentence=r["sentence"], applied=r["applied"],
                       note=r["note"], locator=how))

    # 4. Operative "on and from" dates, read by hand.
    pat = re.compile(r"\bon\s+and\s+from\s+(?:the\s+)?(" + DATE_TEXT.pattern + ")", re.I)
    for cid, label, quote, date, applied, note in ON_AND_FROM_READ:
        chunk_text_has(cid, quote)
        dates = {parse_date(m.group(1)) for m in pat.finditer(quote)}
        if dates != {date}:
            raise BuildError(f"{cid}: the quotation gives {dates}, not {date}")
        corpus, c = chunks[cid]
        if not c["effective_from"] or c["effective_from"] >= date:
            raise BuildError(f"{cid}: {date} is not later than the chunk's start {c['effective_from']}")
        if c["boundary_confidence"] == "structural":
            raise BuildError(f"{cid}: Tier A: locate the provision instead")
        out.append(row(corpus, c, provision=f"on-and-from-{date}", in_annex=False, placement="undetermined",
                       located=None, effective_from=date, status=STATED, date_basis="stated", rule="reviewed",
                       evidence_chunk=cid, sentence=quote, applied=applied,
                       note=f"{label}. {note}", locator="not attempted: Tier B"))

    # 5. Linked by the source to a stated "on and from" date (S2 review, step 2).
    for cid, label, quote, link, link_chunk, dated_chunk, dated, date, note in LINKED_READ:
        chunk_text_has(cid, quote)
        chunk_text_has(link_chunk, link)
        chunk_text_has(dated_chunk, dated)
        corpus, c = chunks[cid]
        docs_named = {chunks[x][1]["document_id"] for x in (cid, link_chunk, dated_chunk)}
        if len(docs_named) != 1:
            raise BuildError(f"{cid}: a link must stay inside one document, got {sorted(docs_named)}")
        if {parse_date(m.group(1)) for m in pat.finditer(dated)} != {date}:
            raise BuildError(f"{cid}: the dated quotation does not give {date} 'on and from'")
        if pat.search(c["text"]):
            raise BuildError(f"{cid}: prints its own 'on and from' date; list it in ON_AND_FROM_READ")
        if not c["effective_from"] or c["effective_from"] >= date or c["boundary_confidence"] == "structural":
            raise BuildError(f"{cid}: not a Tier B chunk starting before {date}")
        r = row(corpus, c, provision=f"linked-to-{date}", in_annex=False, placement="undetermined", located=None,
                effective_from=date, status=STATED, date_basis="stated_by_linked_provision", rule="reviewed_link",
                evidence_chunk=dated_chunk, sentence=dated, applied="parent_start_raised",
                note=f"{label}. {note}", locator="not attempted: Tier B")
        r["link"] = {"chunk_id": link_chunk, "quote": link}
        out.append(r)
    for cid, label, quote, date, note in LINKED_NOT_APPLIED:
        chunk_text_has(cid, quote)
        corpus, c = chunks[cid]
        if date not in printed_dates(quote):
            raise BuildError(f"{cid}: {date} is not printed in the quotation")
        out.append(row(corpus, c, provision=f"linked-to-{date}", in_annex=False, placement="undetermined",
                       located=None, effective_from=None, status=None, date_basis="substituted_date_only",
                       rule="reviewed_link", evidence_chunk=cid, sentence=quote, applied="not_applied",
                       note=f"{label}. {note}", locator="not attempted: Tier B"))

    ids = [r["row_id"] for r in out]
    if len(set(ids)) != len(ids):
        raise BuildError("row ids repeat")
    return sorted(out, key=lambda r: (r["document_id"], _order(r["chunk_id"]), r["row_id"]))


def _order(chunk_id: str):
    """Chunk order inside a document: clau-2 < clau-2.1 < clau-10."""
    tail = chunk_id.split("::")[1].split("-", 1)[1]
    return tuple(int(x) for x in tail.split("."))


def serialise(rows: list[dict]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def main() -> int:
    rows = build()
    OUT.write_text(serialise(rows), encoding="utf-8", newline="\n")
    by = {}
    for r in rows:
        by[r["applied"]] = by.get(r["applied"], 0) + 1
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rows)} rows {by}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
