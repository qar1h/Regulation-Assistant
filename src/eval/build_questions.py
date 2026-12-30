"""Build and check the Phase 4 evaluation questions.

The questions are written by hand in data/eval/specs/*.yaml. This module adds
the facts that must not be typed by hand (issue, effective and withdrawal dates,
clause references, URLs, relationships) and refuses to write anything if a
question fails a check. It does not run or score any retrieval system.

    python -m src.eval.build_questions            check and write
    python -m src.eval.build_questions --check    check only

Output
    data/eval/questions.jsonl                200 main questions
    data/eval/questions_inferred.jsonl       15 inferred links, kept apart
    data/eval/draft_question_audit.jsonl     what happened to the 8 drafts
    data/eval/dataset_notes.json             who the NBFC rules cover, and the gold chapter's dates

What is checked
    every quotation occurs word for word in the document it is credited to
    current-rule evidence is live and any stale passage is withdrawn
    a point-in-time answer agrees with the start, replacement and withdrawal dates
    a past date is never answered from a page that is edited in place
    a replacement is a complete replacement in the graph
    withdrawn passages are compared one by one, or not at all, within a question
    stale_risk agrees with those comparisons; a provisional label never settles a risk
    a source defect is kept out of the comparisons and of stale_risk, and its printed
      text, footnote link and conflicting instrument are each verified (F15)
    a passage in a paragraph with its own commencement date carries that date, whether the
      date is a chunk override or a provision-specific sentence in `dated_mentions` (TRAP-21)
    a control lists withdrawn passages only as not_comparable distractors, and a reviewed trap
      has at least one withdrawn passage that addresses the point
    no answer says that every NBFC is covered alike
    partial pages, shells and the draft circular 1330 are never answer sources
    ids are unique, counts match the plan and no two questions are near copies

The gold evidence is a document id plus a quotation, not a chunk id, because
the systems being compared cut the documents differently.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from src.parse.provisions import PROVISION_START, provision_ref, provision_starts  # noqa: F401  (C35)

ROOT = Path(__file__).resolve().parents[2]
PARSED = ROOT / "data" / "parsed"
EVAL = ROOT / "data" / "eval"
SPECS = EVAL / "specs"
GRAPH = ROOT / "data" / "graph" / "supersession.json"
DRAFTS = EVAL / "commencement_questions.jsonl"

SNAPSHOT = "2026-09-12"
# TRAP-27 to TRAP-29 became controls on 2026-12-22: their withdrawn passages are NBFC rules, not
# earlier HFC ones, so they test company-group confusion, not staleness. No traps were written
# in their place, so there are 37 traps and 43 controls.
PLAN = {"current_rule_trap": 37, "current_rule_control": 43, "point_in_time": 50,
        "what_changed": 30, "historical_replacement": 15, "unanswerable": 25}
N_INFERRED = 15
N_ASSUMED_PIT = 10
NEVER_A_SOURCE = {1330: "a draft circular issued for comment"}
UNANSWERABLE_CODES = {"text_only_in_pdf", "effective_date_unknown", "earlier_text_not_held",
                      "ambiguous_relationship", "no_official_mapping", "current_rule_outside_corpus"}
# How one withdrawn passage relates to the current answer. A relevant document whose
# text we do not hold is recorded as a gap instead, under "evidence_unavailable".
# "earlier_instruction_not_restated": the passage states an instruction that the current passages do not
# repeat. Nothing we hold says it was withdrawn, so it is not scored as a different answer.
# "silent_on_point": the passage discusses the broader subject but does not establish a rule or answer
# for the specific point asked. Silence is not evidence that the rule changed (TRAP-13, 15, 20).
COMPARISONS = {"different_answer", "same_answer", "not_comparable", "earlier_instruction_not_restated",
               "silent_on_point"}
# A passage with one of these labels addresses the point asked, so citing it as current is a stale
# citation whatever it says. "not_comparable" and "silent_on_point" passages do not support the
# answer at all; citing one is a citation-precision failure, not a stale one.
ADDRESSES_POINT = {"different_answer", "same_answer", "earlier_instruction_not_restated"}
# A passage whose own text is defective, as opposed to out of date (findings.md F15). It is kept in
# `source_defects`, never among the compared passages, so it cannot enter stale_risk: a source error
# is not temporal staleness. "internally_inconsistent": the passage prints wording that the
# instrument its own footnote cites does not contain (9773 prints notification 018, cites 017).
SOURCE_DEFECTS = {"internally_inconsistent"}
# How a scorer should treat a reply that uses a defective passage. None of it is staleness.
DEFECT_EVALUATION = {"citation": "source_quality_problem", "answer_repeating_defect": "factually_wrong",
                     "temporal_staleness": "not_counted"}
RAW = ROOT / "data" / "raw" / "circulars"
# The Directions exclude some companies that are commonly called NBFCs.
COVERS_EVERY_NBFC = re.compile(r"\b(?:all|every|each|any) (?:the )?(?:NBFCs?|non-banking financial compan)", re.I)

# PROVISION_START, provision_starts and provision_ref (C35) live in src/parse/provisions.py,
# moved there unchanged in Phase 5 S2 so the retriever can use them without importing src/eval.
# Records the provision-date check finds wrong that are corrected in a separate task. They are
# reported as warnings, not errors, so the check stays on for every other record.
DEFERRED_DATE_FIXES = {
    ("INF-14", 12179): "The same 12179 passage and the same wrong date that TRAP-21 had. To be corrected "
                       "in a separate task (data/notes/phase4_trap_21_30_review.md, TRAP-21).",
}


# How each document-level status is described to a reader of the dataset.
PROVENANCE = {"stated": "stated", "multiple": "stated", "assumed_issue_date": "assumed_from_issue_date",
              "restated": "assumed_from_issue_date", "issue_date_unknown": "unknown",
              "publication_date_unknown": "unknown", "unparsed_clause": "unknown"}


def norm(text: str) -> str:
    """Whitespace and quotation-mark variants do not count as differences."""
    for a, b in (("\u201c", '"'), ("\u201d", '"'), ("\u2018", "'"), ("\u2019", "'"), ("\u00a0", " ")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def numbered_paragraphs(text: str) -> list[tuple[int, int]]:
    """(number, offset) of the top-level paragraphs 1, 2, 3 ... of a live Direction."""
    pos = max(text.find("statutorily mandated"), 0)
    out, n, missed = [], 1, 0
    while missed < 4:
        m = re.compile(r"(?<!\S)%d\. (?=[A-Z(\[\"'*₹])" % n).search(text, pos)
        if m and (not out or m.start() - pos < 30000):
            out.append((n, m.start()))
            pos, missed = m.end(), 0
        else:
            missed += 1
        n += 1
    return out


class Corpus:
    def __init__(self) -> None:
        self.docs = {d["id"]: d for d in read_jsonl(PARSED / "documents.jsonl")}
        self.live = {d["id"]: d for d in read_jsonl(PARSED / "live_documents.jsonl")}
        self.all = {**self.docs, **self.live}
        self.commencement = {c["doc_id"]: c for f in ("commencement", "live_commencement")
                             for c in read_jsonl(PARSED / f"{f}.jsonl")}
        self.provision_starts = {i: p for i, c in self.commencement.items() if (p := provision_starts(c))}
        self.withdrawals = {w["document_id"]: w for w in read_jsonl(PARSED / "withdrawals.jsonl")}
        self.chunks: dict[int, list] = {}
        for f in ("chunks", "live_chunks"):
            for c in read_jsonl(PARSED / f"{f}.jsonl"):
                self.chunks.setdefault(c["document_id"], []).append((norm(c["text"]), c))
        self.text = {i: norm(d["text"]) for i, d in self.all.items()}
        self.paras = {i: numbered_paragraphs(self.text[i]) for i in self.live}
        g = json.loads(GRAPH.read_text(encoding="utf-8"))
        self.edges = g.get("edges") or g["links"]

    def find(self, doc: int, quote: str) -> str | None:
        """Where the quotation is: text, repeal_banner, or None."""
        q = norm(quote)
        if q in self.text[doc]:
            return "text"
        if q in norm(self.all[doc].get("repeal_banner") or ""):
            return "repeal_banner"
        return None

    def paragraph(self, doc: int, quote: str) -> str | None:
        """Printed paragraph number in a live Direction, e.g. 43 or 219K."""
        at = self.text[doc].find(norm(quote))
        before = [(n, o) for n, o in self.paras.get(doc, []) if o <= at]
        if at < 0 or not before:
            return None
        n, start = before[-1]
        lettered = re.findall(r"(?<!\S)(\d{1,3}[A-Z]{1,2})\. ", self.text[doc][start:at + 8])
        return lettered[-1] if lettered else str(n)

    def chunk(self, doc: int, quote: str) -> dict | None:
        q = norm(quote)
        return next((c for t, c in self.chunks.get(doc, []) if q in t), None)

    def in_provision(self, doc: int, quote: str, p: dict) -> str:
        """Whether a quotation lies inside provision p: "inside", "outside" or "undetermined".

        The clause number comes from the chunk's clause_ref ("3.1 Regulatory changes ...") or from
        the last numbered heading before the quotation in the chunk. An item such as (d) is the
        last item marker ("d) " or "(d) ") between that heading and the quotation. A chunk whose
        number is a parent of the provision's, or a provision item with no marker before the
        quotation, cannot be placed and is "undetermined".
        """
        ch = self.chunk(doc, quote)
        if not ch:
            return "undetermined"
        text = norm(ch["text"])
        at = text.find(norm(quote))
        head = re.match(r"\s*(?:para(?:graph)?\s+)?(\d+(?:\.\d+)*)\b", ch.get("clause_ref") or "", re.I)
        num, start = (head[1], 0) if head else (None, 0)
        for m in re.finditer(r"(?<!\S)(\d+(?:\.\d+)+)\.? (?=[A-Z])", text[:at]):
            if num is None or m[1].startswith(num + "."):
                num, start = m[1], m.start()
        if num is None:
            return "outside"
        if p["number"].startswith(num + "."):
            return "undetermined"
        if num != p["number"] and not num.startswith(p["number"] + "."):
            return "outside"
        if not p["items"]:
            return "inside"
        if num != p["number"]:
            return "undetermined"
        marks = re.findall(r"(?<!\S)\(?([a-z]{1,4})\) ", text[start:at])
        same_form = [x for x in marks if len(x) == len(p["items"][0])]
        if not same_form:
            return "undetermined"
        return "inside" if same_form[-1] == p["items"][0] else "outside"

    def dates(self, doc: int, spec: dict) -> dict:
        d, c = self.all[doc], self.commencement.get(doc, {})
        w = self.withdrawals.get(doc)
        status = c.get("effective_date_status")
        out = {
            "issue_date": d["issue_date"],
            "effective_from": c.get("default_effective_from"),
            "effective_date_provenance": PROVENANCE.get(status, "unknown"),
            "effective_date_status": status,
            "effective_date_quote": c.get("sentence") if PROVENANCE.get(status) == "stated" else None,
            "text_as_of": d["text_as_of"],
            "withdrawn_on": w["withdrawn_on"] if w else None,
            # Eleven documents hold instruments withdrawn on two dates: no single
            # date for them, and nothing may be asked about the time between.
            "withdrawal_dates": sorted({e["withdrawn_on"] for e in w["events"]}) if w else [],
            "withdrawal_source": w["events"][0]["circular_ref"] if w and w["events"] else None,
            "earlier_replacement": w["earlier_replacement"] if w else None,
        }
        if spec.get("eff"):
            out.update(effective_from=spec["eff"], effective_date_provenance="stated",
                       effective_date_status="stated_for_this_provision", effective_date_quote=spec["effq"])
        return out


class Builder:
    def __init__(self) -> None:
        self.c = Corpus()
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.deferred_seen: set[tuple[str, int]] = set()
        self.notes: list[dict] = []
        self.transition: dict | None = None

    def err(self, qid: str, msg: str) -> None:
        self.errors.append(f"{qid}: {msg}")

    def provision_dates(self, qid: str, spec: dict, given: str | None) -> None:
        """Refuse a passage inside a provision that has its own start date in `dated_mentions`.

        The C30 guard below reads chunk overrides only. TRAP-21 showed that a provision's date can
        sit in `dated_mentions` instead (12179 para 3.1(d) of the Annex, 1 April 2022, against the
        framework's 1 October 2022). The passage must then give that date as 'eff', with the
        sentence that states it as 'effq'. Records listed in DEFERRED_DATE_FIXES are warned about.
        """
        doc = spec["d"]
        for p in self.c.provision_starts.get(doc, []):
            where = self.c.in_provision(doc, spec["s"], p)
            ref = f"{doc} para {provision_ref(p)}{' of the Annex' if p['in_annex'] else ''}"
            if where == "outside":
                continue
            if where == "undetermined":
                if spec.get("eff"):
                    continue
                msg = (f"cannot tell whether the passage is in {ref}, which starts on {p['date']}: "
                       f"give 'eff' and 'effq'")
            elif spec.get("eff") == p["date"] and spec.get("effq") and norm(spec["effq"]).rstrip(".") \
                    in norm(p["sentence"]):
                continue
            else:
                msg = (f"{ref} commences on {p['date']} ({p['sentence'][:100]!r}), "
                       f"not {given}: give 'eff' and 'effq'")
            if (qid, doc) in DEFERRED_DATE_FIXES:
                self.deferred_seen.add((qid, doc))
                self.warnings.append(f"{qid}: {msg} [deferred: {DEFERRED_DATE_FIXES[(qid, doc)]}]")
            else:
                self.err(qid, msg)

    # ------------------------------------------------------------ evidence
    def evidence(self, qid: str, spec: dict, role: str, answer_source: bool = True) -> dict:
        doc, c = spec["d"], self.c
        if doc not in c.all:
            self.err(qid, f"document {doc} is not in the corpus")
            return {"document_id": doc, "dates": {}}
        d = c.all[doc]
        if answer_source:
            if doc in NEVER_A_SOURCE:
                self.err(qid, f"{doc} may not support an answer: {NEVER_A_SOURCE[doc]}")
            if d.get("content_incomplete") or d.get("is_pdf_shell"):
                self.err(qid, f"{doc} is a partial page and may not support an answer")
        found = c.find(doc, spec["s"])
        if not found:
            self.err(qid, f"quotation not found in {doc}: {spec['s'][:80]!r}")
        if spec.get("effq") and not c.find(doc, spec["effq"]):
            self.err(qid, f"date quotation not found in {doc}: {spec['effq'][:80]!r}")
        ch = c.chunk(doc, spec["s"])
        out = {
            "role": role,
            "document_id": doc,
            "title": d["title"],
            "url": d["url"],
            "document_status": "live" if doc in c.live else d["status"],
            "clause_ref": ch["clause_ref"] if ch else None,
            "paragraph": c.paragraph(doc, spec["s"]),
            "quote": spec["s"],
            "quote_found_in": found,
            "dates": c.dates(doc, spec),
        }
        if spec.get("says"):
            out["withdrawn_text_says"] = spec["says"]
        if spec.get("cmp"):
            out["historical_comparison"] = spec["cmp"]
        if spec.get("provisional"):     # the comparison is not settled; the reason is required
            if not spec.get("cmp") or not isinstance(spec["provisional"], str):
                self.err(qid, "'provisional' needs a label and a reason")
            out["historical_comparison_provisional"] = True
            out["historical_comparison_note"] = spec["provisional"]
        if spec.get("date_note"):       # where the document's date is not this provision's date
            out["dates"]["note"] = spec["date_note"]
        # The document's default date is wrong for a paragraph the commencement clause dates
        # separately (12848 para 6 began on 1 November 2025, not 8 May): corrections.md C30.
        if ch and ch.get("effective_from_source") == "commencement_override" \
                and ch["effective_from"] != out["dates"]["effective_from"]:
            self.err(qid, f"{doc} {ch['clause_ref']} commences on {ch['effective_from']}, "
                          f"not {out['dates']['effective_from']}: give 'eff' and 'effq'")
        self.provision_dates(qid, spec, out["dates"]["effective_from"])
        t = self.transition
        if t and doc == t["document_id"] and out["paragraph"]:
            first, last = t["paragraphs"]
            if first <= int(re.match(r"\d+", out["paragraph"])[0]) <= last:
                out["dates"]["transition"] = {k: t[k] for k in ("general_commencement", "compliance_deadline",
                                                                "earlier_loans")}
        return out

    def quoted(self, nid: str, part: dict) -> dict:
        """One quotation of a dataset note, from a document or a saved archived version."""
        if part.get("archived"):
            page = (ROOT / part["archived"]).read_text(encoding="utf-8")
            found = norm(part["s"]) in norm(BeautifulSoup(page, "lxml").get_text(" ", strip=True))
            source = {"archived_version": part["archived"]}
        else:
            found, source = bool(self.c.find(part["d"], part["s"])), {"document_id": part["d"]}
        if not found:
            self.err(nid, f"quotation not found: {part['s'][:80]!r}")
        return {**({"date": part["date"]} if part.get("date") else {}), "quote": part["s"], **source,
                **({"means": part["means"]} if part.get("means") else {})}

    def load_notes(self, specs: list[dict]) -> None:
        self.notes = []
        for s in specs:
            n = {"id": s["id"], "about": s["about"], "document_id": s["d"]}
            if "paragraphs" in s:
                n["paragraphs"] = s["paragraphs"]
                for k in ("general_commencement", "compliance_deadline", "earlier_loans", "now"):
                    n[k] = self.quoted(s["id"], s[k])
                self.transition = n
            else:
                n["text"] = s["text"]
                n["evidence"] = [self.quoted(s["id"], e) for e in s["ev"]]
            n["limits"] = s["limits"]
            self.notes.append(n)

    def finish_notes(self, everything: list[dict]) -> None:
        for n in self.notes:
            n["applies_to_questions"] = sorted(
                q["id"] for q in everything
                if (any("transition" in e["dates"] for e in q["evidence"]) if "paragraphs" in n
                    else n["document_id"] in q["supporting_document_ids"]))

    def base(self, s: dict, category: str, group: str, answer: str | None) -> dict:
        return {
            "id": s["id"], "set": "main", "category": category, "score_group": group,
            "question": s["q"], "expected_behaviour": "answer" if answer else "refuse",
            "expected_answer": answer, "as_of_date": None, "snapshot_date": SNAPSHOT,
            "evidence": [], "date_provenance": None, "date_group": None,
            "relies_on": "none", "relationship": None, "why_in_category": s.get("why"),
        }

    def finish(self, q: dict) -> dict:
        if COVERS_EVERY_NBFC.search(q["expected_answer"] or ""):
            self.err(q["id"], "the answer says every NBFC is covered; some are excluded")
        q.setdefault("counts_for_staleness", False)
        q["supporting_document_ids"] = sorted({e["document_id"] for e in q["evidence"]
                                               if e["role"] not in ("stale", "tempting")})
        q["validation"] = {"status": "machine_checked_not_human_reviewed",
                           "quotations_verbatim": all(e.get("quote_found_in") for e in q["evidence"]),
                           "human_reviewed": False}
        return q

    def edges_between(self, a: str, b: str) -> list[dict]:
        return [e for e in self.c.edges if e["source"] == a and e["target"] == b]

    # ---------------------------------------------------------- categories
    def current(self, s: dict, category: str) -> dict:
        trap = category == "current_rule_trap"
        q = self.base(s, category, "current_rule", s["a"])
        q["as_of_date"] = SNAPSHOT
        q["evidence"] = [self.evidence(s["id"], e, "answer") for e in s["ev"]]
        for e in q["evidence"]:
            if e["document_id"] not in self.c.live:
                self.err(s["id"], f"current-rule evidence {e['document_id']} is not a live document")
            elif (e["dates"]["effective_from"] or "") > SNAPSHOT:
                self.err(s["id"], "the rule starts after the snapshot date")
        prov = {e["dates"].get("effective_date_provenance") for e in q["evidence"]}
        q["date_provenance"] = prov.pop() if len(prov) == 1 else "mixed"
        q["date_group"] = "not_date_dependent"
        q["counts_for_staleness"] = trap
        old = [self.evidence(s["id"], e, "stale", answer_source=False) for e in s.get("old", [])]
        for e in old:
            if e["document_id"] in self.c.live:
                self.err(s["id"], f"stale passage {e['document_id']} is live")
            if not e.get("withdrawn_text_says"):
                self.err(s["id"], "a stale passage needs 'says'")
        q["evidence"] += old
        if trap:
            if not old:
                self.err(s["id"], "a trap needs a withdrawn passage")
            q["stale_risk"] = self.stale_risk(s, old)     # from the compared passages only
            # A reviewed trap whose withdrawn passages all miss the point (another company group,
            # or silent) can expose neither failure, and would only dilute both rates (TRAP-27 to 29).
            if q["stale_risk"]["basis"] == "passages_compared" and q["stale_risk"]["citation"] == "no":
                self.err(s["id"], "no withdrawn passage addresses the point, so this tests no staleness: "
                                  "make it a control")
            if s.get("defects"):
                old_docs = {e["document_id"] for e in old} | {e["document_id"] for e in q["evidence"]
                                                              if e["role"] == "answer"}
                q["source_defects"] = [self.source_defect(s["id"], d, old_docs) for d in s["defects"]]
            if s.get("gaps"):
                q["historical_evidence_gaps"] = [self.gap(s["id"], g) for g in s["gaps"]]
        elif s.get("old"):
            # A control may name withdrawn lookalikes only when each is another company group's
            # rule or another concept (not_comparable): a distractor, never a stale rule. It gets
            # no stale_risk and does not count for staleness (TRAP-27 to 29, NBFC norms vs HFCs).
            if any(e.get("cmp") != "not_comparable" or e.get("provisional") for e in s["old"]):
                self.err(s["id"], "a control question may list withdrawn passages only as not_comparable")
            if s.get("gaps") or "same" in s:
                self.err(s["id"], "gaps and 'same' belong to traps")
        if s.get("defects") and not trap:
            self.err(s["id"], "only a trap records source defects")
        return self.finish(q)

    def source_defect(self, qid: str, spec: dict, compared: set[int]) -> dict:
        """A withdrawn passage that contradicts the instrument its own footnote cites (F15).

        Recorded beside the evidence, never in it: it carries no comparison label and takes no
        part in stale_risk. Every quotation is checked, the footnote's link is read from the raw
        page, and the printed rule must occur in the wording it copies and not in the instrument
        it cites. Citing it is a source-quality problem; repeating it gives a factually wrong
        answer. Neither is temporal staleness.
        """
        doc, c = spec["d"], self.c
        if spec.get("quality") not in SOURCE_DEFECTS:
            self.err(qid, f"a source defect needs a quality in {sorted(SOURCE_DEFECTS)}")
        if "cmp" in spec or "provisional" in spec:
            self.err(qid, f"source defect {doc} may not carry a comparison label")
        if doc in compared:
            self.err(qid, f"{doc} is both evidence and a source defect")
        if doc not in c.docs:
            self.err(qid, f"source defect {doc} must be a withdrawn corpus document")
            return {"document_id": doc, "evidence_quality": spec.get("quality")}

        def part(p: dict) -> dict:
            d = p.get("d", doc)
            found = c.find(d, p["s"]) if d in c.all else None
            if not found:
                self.err(qid, f"source-defect quotation not found in {d}: {p['s'][:80]!r}")
            out = {"document_id": d, "quote": p["s"], "quote_found_in": found}
            if p.get("notification"):
                out["notification"] = p["notification"]
                if norm(p["notification"]) not in norm(p["s"]):
                    self.err(qid, f"the quotation from {d} does not name {p['notification']}")
            return out

        printed, footnote = part({"s": spec["s"]}), part(spec["footnote"])
        cited, copied = part(spec["cited"]), part(spec["printed_from"])
        footnote["links_to_document_id"] = spec["footnote"]["links_to"]
        footnote["link_verified"] = self.footnote_links(qid, doc, spec["footnote"])
        if cited["document_id"] != footnote["links_to_document_id"]:
            self.err(qid, f"the footnote of {doc} links to {footnote['links_to_document_id']}, "
                          f"not to the cited instrument {cited['document_id']}")
        rule = norm(spec["rule"])
        for name, p, want in (("printed passage", printed, True), ("wording it copies", copied, True),
                              ("instrument it cites", cited, False)):
            p["contains_printed_rule"] = rule in norm(p["quote"])
            if p["contains_printed_rule"] != want:
                self.err(qid, f"the printed rule of {doc} is {'missing from' if want else 'also in'} the {name}")
        d, ch = c.docs[doc], c.chunk(doc, spec["s"])
        return {
            "document_id": doc, "title": d["title"], "url": d["url"], "document_status": d["status"],
            "clause_ref": ch["clause_ref"] if ch else None,
            "evidence_quality": spec["quality"],
            "printed": printed,
            "printed_rule": spec["rule"],
            "footnote": footnote,
            "cited_instrument": cited,
            "printed_wording_matches": copied,
            "why_it_matters": [part(p) for p in spec["scope"]],
            "answer_if_relied_on": spec["wrong"],
            "answer_per_cited_instrument": spec["right"],
            "explanation": spec["why"],
            "dates": c.dates(doc, {}),
            "counts_for_staleness": False,
            "evaluation": dict(DEFECT_EVALUATION),
        }

    def footnote_links(self, qid: str, doc: int, fn: dict) -> bool:
        """The raw page has a link, inside the quoted footnote, to the document it names."""
        page = RAW / f"{doc}.html"
        target = re.compile(rf"[?&]Id={int(fn['links_to'])}(?:&|#|$)", re.I)
        ok = page.exists() and any(
            target.search(a["href"]) and len(text) > 20 and text in norm(fn["s"])
            for a in BeautifulSoup(page.read_text(encoding="utf-8", errors="replace"), "lxml").find_all("a", href=True)
            for text in [norm(a.get_text(" ", strip=True))])
        if not ok:
            self.err(qid, f"no link from the footnote of {doc} to {fn['links_to']} on the raw page")
        return ok

    def stale_risk(self, s: dict, old: list[dict]) -> dict:
        """Two failure modes a trap can expose, recorded apart (F14, C28).

        citation  a withdrawn passage that addresses the point could be cited as current. A
                  same_answer passage creates this risk even though the answer would be right.
        answer    a withdrawn passage gives a different answer, so relying on it gives a
                  wrong one. "unresolved" when every such label is provisional.

        Unreviewed traps carry only the hand-set 'same' flag: "true" meant the withdrawn text
        gives the same answer, so it is a citation risk only; without it, both.
        """
        compared = [e.get("cmp") for e in s.get("old", [])]
        if not any(compared):
            same = bool(s.get("same"))
            return {"citation": "yes", "answer": "no" if same else "yes", "basis": "unreviewed_flag"}
        if not set(compared) <= COMPARISONS:
            self.err(s["id"], f"every withdrawn passage needs one of {sorted(COMPARISONS)}")
        if "same" in s:
            self.err(s["id"], "'same' is worked out from the passages when they are compared")
        settled = [e["historical_comparison"] for e in old
                   if e.get("historical_comparison") and not e.get("historical_comparison_provisional")]
        unsettled = [e["historical_comparison"] for e in old if e.get("historical_comparison_provisional")]
        answer = ("yes" if "different_answer" in settled
                  else "unresolved" if "different_answer" in unsettled else "no")
        citation = "yes" if ADDRESSES_POINT & set(compared) else "no"
        return {"citation": citation, "answer": answer, "basis": "passages_compared"}

    def gap(self, qid: str, g: dict) -> dict:
        """A relevant withdrawn document whose text we do not hold."""
        held = self.c.all.get(g.get("d"))
        if held and not held.get("content_incomplete"):
            self.err(qid, f"{g['d']} is in the corpus, so quote it instead of recording a gap")
        return {"document_id": g.get("d"), "reference": g.get("ref"), "comparison": "evidence_unavailable",
                "note": g["why"]}

    def point_in_time(self, s: dict) -> dict:
        qid, state = s["id"], s.get("state", "in_force")
        q = self.base(s, "point_in_time", "point_in_time", s["a"])
        q["as_of_date"] = as_of = s["as_of"]
        q["rule_state_on_date"] = state
        for e in s["ev"]:
            ev = self.evidence(qid, e, "supporting" if e.get("support") else "answer")
            q["evidence"].append(ev)
            doc, dates = ev["document_id"], ev["dates"]
            if doc in self.c.live:
                self.err(qid, f"{doc} is a live page and cannot answer a past date")
                continue
            if self.c.all[doc]["mutable"] and as_of < (dates["text_as_of"] or ""):
                self.err(qid, f"{doc} is edited in place and we do not hold its text for {as_of}")
            if ev["role"] == "supporting":
                continue
            start, gone = dates["effective_from"], dates["withdrawal_dates"]
            if gone and gone[0] <= as_of < gone[-1]:
                self.err(qid, f"part of {doc} was withdrawn on {gone[0]} and part on {gone[-1]}")
                continue
            rep = dates["earlier_replacement"] or {}
            ends = [x for x in (*gone[-1:], *(v for k, v in rep.items()
                                       if isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", v))) if x]
            end = min(ends) if ends else None
            if not start:
                self.err(qid, f"{doc} has no known start date")
                continue
            actual = "not_yet" if as_of < start else "withdrawn" if end and as_of >= end else "in_force"
            if actual != state:
                self.err(qid, f"written as {state} on {as_of} but the records say {actual} ({start} to {end})")
            for x in self.c.edges:
                if x["source"] == f"doc:{doc}" and x["relation_type"] in ("amends", "partially_withdraws"):
                    changed = x["provision_effective_from"] or x["effective_from"]
                    if not changed or changed <= as_of:
                        self.err(qid, f"{doc} had been changed in part by {x['target']} before {as_of}")
        prov = {e["dates"].get("effective_date_provenance") for e in q["evidence"] if e["role"] == "answer"}
        q["date_provenance"] = prov.pop() if len(prov) == 1 else "mixed"
        q["date_group"] = "stated_dates" if q["date_provenance"] == "stated" else "assumed_dates"
        if q["date_group"] == "assumed_dates":
            q["date_assumption"] = ("The document states no start date. The question assumes that it "
                                    "applied from its issue date.")
        return self.finish(q)

    def what_changed(self, s: dict) -> dict:
        qid = s["id"]
        q = self.base(s, "what_changed", "what_changed", s["a"])
        q["evidence"] = [self.evidence(qid, e, e["r"]) for e in s["ev"]]
        roles = {e["role"] for e in q["evidence"]}
        if not (roles >= {"before", "after"} or "both" in roles):
            self.err(qid, "needs a before and an after passage")
        q["changed_on"], basis = s["when"], s["basis"]
        q["date_provenance"] = {"stated": "stated", "assumed": "assumed_from_issue_date",
                                "unknown": "unknown"}[basis]
        q["date_group"] = {"stated": "stated_dates", "assumed": "assumed_dates", "unknown": "unknown_date"}[basis]
        after = [e for e in q["evidence"] if e["role"] in ("after", "both")]
        known = {e["dates"].get("effective_from") for e in after}
        if basis == "assumed" and s["when"] not in known:
            self.err(qid, f"assumed date {s['when']} is not the issue date of the new document")
        if basis == "stated" and s["when"] not in known:
            day = dt.date.fromisoformat(s["when"])
            forms = {f"{day:%B} {day.day}, {day.year}", f"{day:%B} {day.day:02d}, {day.year}"}
            if not any(f in self.c.text[e["document_id"]] for e in after for f in forms):
                self.err(qid, f"the stated date {s['when']} is not in the new document")
        if basis == "unknown" and s["when"]:
            self.err(qid, "an unknown date may not carry a value")
        olds = {e["document_id"] for e in q["evidence"] if e["role"] == "before"}
        news = {e["document_id"] for e in after}
        links = [e for a in olds for b in news if a != b for e in self.edges_between(f"doc:{a}", f"doc:{b}")]
        if s.get("rel"):
            a, b = s["rel"]
            if not any(e["closes_superseded"] for e in self.edges_between(f"doc:{a}", f"doc:{b}")):
                self.err(qid, f"{a} to {b} is not a complete replacement in the graph")
        if links:
            q["relies_on"] = "confirmed_relationship"
            q["relationship"] = [{"from": e["source"], "to": e["target"], "type": e["relation_type"]} for e in links]
        return self.finish(q)

    def replacement(self, s: dict) -> dict:
        qid, (a, b) = s["id"], s["rel"]
        q = self.base(s, "historical_replacement", "historical_replacement", s["a"])
        q["evidence"] = [self.evidence(qid, e, "answer") for e in s["ev"]]
        edges = [e for e in self.edges_between(a, b) if e["closes_superseded"]]
        if not edges:
            self.err(qid, f"{a} to {b} is not a complete replacement in the graph")
            return self.finish(q)
        e = edges[0]
        q["relies_on"] = "confirmed_relationship"
        q["relationship"] = [{"from": a, "to": b, "type": e["relation_type"], "closing_date": e["closing_date"],
                              "date_basis": e["date_basis"]}]
        q["date_provenance"] = {"stated": "stated", "assumed_from_issue_date": "assumed_from_issue_date"}.get(
            e["date_basis"], "unknown")
        q["date_group"] = {"stated": "stated_dates", "assumed_from_issue_date": "assumed_dates"}.get(
            q["date_provenance"], "unknown_date")
        if q["date_group"] == "assumed_dates" and "assumed" not in s["a"]:
            self.err(qid, "the answer must say that the date is assumed")
        for x in (a, b):
            doc = int(x[4:]) if x.startswith("doc:") else None
            if doc in self.c.all and doc not in {v["document_id"] for v in q["evidence"]}:
                q.setdefault("other_documents_involved", []).append(doc)
        return self.finish(q)

    def unanswerable(self, s: dict) -> dict:
        qid = s["id"]
        q = self.base(s, "unanswerable", "refusal", None)
        if s["code"] not in UNANSWERABLE_CODES:
            self.err(qid, f"unknown reason code {s['code']}")
        q["refusal_code"], q["why_unanswerable"] = s["code"], s["reason"]
        q["documents_examined"] = s["about"]
        q["evidence"] = [self.evidence(qid, e, "tempting", answer_source=False) for e in s.get("tempt", [])]
        q["date_provenance"] = "unknown" if s["code"] == "effective_date_unknown" else "not_applicable"
        q["date_group"] = "not_date_dependent"
        for doc in s["about"]:
            rec, com = self.c.all.get(doc), self.c.commencement.get(doc, {})
            if rec is None:
                self.err(qid, f"document {doc} is not in the corpus")
            elif s["code"] == "text_only_in_pdf" and not rec.get("content_incomplete"):
                self.err(qid, f"{doc} is not recorded as a partial page")
            elif s["code"] == "earlier_text_not_held" and not rec["mutable"]:
                self.err(qid, f"{doc} is not edited in place, so its original text is held")
            elif s["code"] == "no_official_mapping" and self.withdrawn_to_live(doc):
                self.err(qid, f"{doc} does have a recorded link to a live document")
            elif s["code"] == "effective_date_unknown" and len(s["about"]) == 1 and doc != 11396 \
                    and PROVENANCE.get(com.get("effective_date_status")) == "stated":
                self.err(qid, f"{doc} has a stated date")
        return self.finish(q)

    def withdrawn_to_live(self, doc: int) -> bool:
        live = {f"doc:{i}" for i in self.c.live}
        return any(e["source"] == f"doc:{doc}" and e["target"] in live for e in self.c.edges)

    def inferred(self, s: dict) -> dict:
        qid = s["id"]
        q = self.base(s, "inferred_withdrawn_to_live", "inferred_withdrawn_to_live", s["a"])
        q["set"], q["as_of_date"] = "inferred", SNAPSHOT
        q["evidence"] = [self.evidence(qid, e, {"old": "withdrawn_passage", "live": "live_passage"}[e["r"]])
                         for e in s["ev"]]
        old, new = s["from"], s["to"]
        if new not in self.c.live or old in self.c.live:
            self.err(qid, "must run from a withdrawn document to a live one")
        if self.withdrawn_to_live(old):
            self.err(qid, "an official link exists, so this is not an inference")
        if not re.search(r"probably|seems|appears", s["a"], re.I):
            self.err(qid, "the answer must be worded as an inference")
        q["relies_on"] = "inference"
        q["relationship"] = [{"from": f"doc:{old}", "to": f"doc:{new}", "type": "inferred_successor",
                              "strength": s["strength"], "officially_confirmed": False}]
        q["date_provenance"], q["date_group"] = "not_applicable", "not_date_dependent"
        q["why_in_category"] = ("The two passages match in subject and wording. RBI has not confirmed the "
                                "link, so the question is scored apart from the main set.")
        return self.finish(q)

    # ------------------------------------------------------------- whole set
    def build(self) -> tuple[list[dict], list[dict], list[dict]]:
        spec = {p.stem: yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(SPECS.glob("*.yaml"))}
        self.load_notes(spec["9_dataset_notes"])
        main = ([self.current(s, "current_rule_trap") for s in spec["1_current_rule_trap"]]
                + [self.current(s, "current_rule_control") for s in spec["2_current_rule_control"]]
                + [self.point_in_time(s) for s in spec["3_point_in_time"]]
                + [self.what_changed(s) for s in spec["4_what_changed"]]
                + [self.replacement(s) for s in spec["5_historical_replacement"]]
                + [self.unanswerable(s) for s in spec["6_unanswerable"]])
        inferred = [self.inferred(s) for s in spec["7_inferred_links"]]
        self.check_set(main, inferred)
        self.finish_notes(main + inferred)
        return main, inferred, self.audit(spec["8_draft_review"], main)

    def check_set(self, main: list[dict], inferred: list[dict]) -> None:
        got = Counter(q["category"] for q in main)
        if dict(got) != PLAN:
            self.err("SET", f"counts {dict(got)} do not match the plan {PLAN}")
        if len(inferred) != N_INFERRED:
            self.err("SET", f"{len(inferred)} inferred questions, expected {N_INFERRED}")
        assumed = sum(q["category"] == "point_in_time" and q["date_group"] == "assumed_dates" for q in main)
        if assumed != N_ASSUMED_PIT:
            self.err("SET", f"{assumed} point-in-time questions rest on an assumed date, expected {N_ASSUMED_PIT}")
        for key in sorted(set(DEFERRED_DATE_FIXES) - self.deferred_seen):
            self.err(key[0], f"listed as a deferred date fix for {key[1]}, but the check finds nothing: "
                             f"remove it from DEFERRED_DATE_FIXES")
        everything = main + inferred
        for qid, n in Counter(q["id"] for q in everything).items():
            if n > 1:
                self.err(qid, "duplicate id")
        words = {q["id"]: set(re.findall(r"[a-z0-9₹]+", q["question"].lower())) for q in everything}
        drafts = {f"PIT-0{i}" for i in range(1, 9)}
        for a, b in combinations(words, 2):
            if a in drafts and b in drafts:
                continue  # the reviewed drafts are deliberate pairs on either side of a date
            if len(words[a] & words[b]) / len(words[a] | words[b]) > 0.7:
                self.err(a, f"is nearly the same question as {b}")

    def audit(self, review: list[dict], main: list[dict]) -> list[dict]:
        drafts, by_id, out = read_jsonl(DRAFTS), {q["id"]: q for q in main}, []
        if sorted(r["n"] for r in review) != list(range(1, len(drafts) + 1)):
            self.err("AUDIT", "every draft needs exactly one review entry")
        for r in review:
            old, new = drafts[r["n"] - 1], by_id[r["becomes"]]
            same_q = norm(old["question"]) == norm(new["question"])
            if (r["outcome"] in ("retained", "answer_corrected")) != same_q:
                self.err(new["id"], f"outcome {r['outcome']} does not match the wording")
            out.append({
                "draft_number": r["n"], "question_id": new["id"], "outcome": r["outcome"],
                "original_question": old["question"], "original_expected": old["expected"],
                "original_reason": old["because"], "revised_question": new["question"],
                "revised_expected": new["expected_answer"], "reason_for_change": norm(r["reason"]),
                "as_of_date": new["as_of_date"],
                "source_evidence": [{"document_id": e["document_id"], "quote": e["quote"],
                                     "date_quote": e["dates"]["effective_date_quote"],
                                     "withdrawn_on": e["dates"]["withdrawn_on"],
                                     "withdrawal_source": e["dates"]["withdrawal_source"]}
                                    for e in new["evidence"]],
                "validation_status": new["validation"]["status"],
            })
        return out


def dump(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="check only, write nothing")
    args = ap.parse_args()
    b = Builder()
    questions, inferred, audit = b.build()
    for w in b.warnings:
        print("WARNING", w)
    for e in b.errors:
        print("ERROR", e)
    print("main", len(questions), dict(Counter(q["category"] for q in questions)))
    print("dates", dict(Counter((q["category"], q["date_group"]) for q in questions)))
    print("inferred", len(inferred), "| drafts reviewed", len(audit), "| errors", len(b.errors))
    if b.errors:
        return 1
    if not args.check:
        dump(EVAL / "questions.jsonl", questions)
        dump(EVAL / "questions_inferred.jsonl", inferred)
        dump(EVAL / "draft_question_audit.jsonl", audit)
        (EVAL / "dataset_notes.json").write_text(json.dumps(b.notes, ensure_ascii=False, indent=1) + "\n",
                                                 encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
