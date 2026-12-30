"""Gold reachability: does the eligibility filter keep each gold passage on the date it is needed?

Stage S1 check (plan §9). This is NOT an evaluation run: no retrieval, ranking, generation or
scoring happens. It asks only whether the unit holding each gold passage would survive (or be
excluded by) the eligibility filter on the question's date, and why.

Questions, answers, labels and quotations are read, never written.

Which date and which expectation each passage gets:

| category | date | passage role | expected |
|---|---|---|---|
| current_rule_trap / control | `as_of_date` (the snapshot) | `answer` | eligible |
| | | `stale` | excluded, any reason |
| point_in_time | `as_of_date` | `answer`, `rule_state_on_date: in_force` | eligible |
| | | `answer`, `not_yet` | excluded as `not_yet_in_force` (or `provision_not_yet`) |
| | | `answer`, `withdrawn` | excluded as withdrawn, partially withdrawn or replaced |
| | | `supporting` | eligible (reported, not gated) |
| what_changed | `changed_on` | `after`, `both` | eligible |
| | | `before`, from a document that also supplies an `after`/`both` passage (the amending text states the old value) | eligible on `changed_on` |
| | `changed_on` minus one day | `before`, from another document | eligible |
| | none (`changed_on` null) | any | eligible on some date |
| historical_replacement | none | `answer` | eligible on some date (relationship questions go to the graph first; reported, not gated) |
| unanswerable | none | `tempting` | window shown only |

A passage is mapped to units by its normalised quotation, inside its own document. When it appears
in several units (overlapping parts, repeated sentences), "eligible" needs one of them and
"excluded" needs all of them.

From S2 a passage is "eligible" on a date only if it is SHOWN: `eligibility.present()` decides
which text of a chunk and its provision spans may be presented (the parent with ineligible spans
cut out, or else the eligible spans alone). A passage inside a cut span is not shown even though
its parent chunk is eligible, and the reason recorded is the span's.

From S4 every dated check is answered a second way, through the searchable entries
(`data/index/search_entries.jsonl`): is the passage inside an entry of its document whose own
windows cover the date? That is the set ranking will actually search. `entry_shown` records it, and
the report lists every row where the two routes disagree. Neither route measures retrieval: a
reachable passage may still never be ranked.

    ./venv/Scripts/python.exe -m src.eval.gold_reachability
"""
import collections
import json
import pathlib
import re
import sys
from datetime import date, timedelta

from src.retrieve.contracts import (SNAPSHOT_DATE, Corpus, EligibilityConfig, ExclusionReason,
                                    RetrievalUnit, UnitKind)
from src.retrieve.contracts import SearchEntry
from src.retrieve.eligibility import (CONFIGS, DEFAULT_CONFIG, ROOT, Sources, decide, present,
                                      window)

CFG = EligibilityConfig
RSN = ExclusionReason
QUESTIONS = ROOT / "data" / "eval" / "questions.jsonl"
UNITS = ROOT / "data" / "index" / "units.jsonl"
ENTRIES = ROOT / "data" / "index" / "search_entries.jsonl"
REPORT_MD = ROOT / "data" / "notes" / "phase5_s1_reachability.md"
REPORT_JSONL = ROOT / "data" / "notes" / "phase5_s1_reachability.jsonl"

NOT_YET = {RSN.NOT_YET_IN_FORCE, RSN.PROVISION_NOT_YET, RSN.PROVISION_DATE_UNLOCATED}
ENDED = {RSN.WITHDRAWN, RSN.PARTIALLY_WITHDRAWN_UNCERTAIN, RSN.REPLACED_BY}

CLASSES = {
    "pass": "behaves as the question requires",
    "needs_s2_provision_overlay": "the passage lies in a provision with its own start date; the "
                                  "chunk carries the document's date and no overlay row applies",
    "unavailable_historical_text": "we do not hold the text as it stood then (mutable text "
                                   "captured later, or text only in a PDF)",
    "conservative_eligibility": "a deliberately conservative rule excludes it (multi-instrument "
                                "page, labelled closure)",
    "missing_metadata": "a date the rule needs is absent from the source",
    "check_semantics": "the passage is excluded on the check date for a reason the question "
                       "itself records; the check, not the filter, is too strict",
    "likely_implementation_defect": "no rule explains it",
}

# Reviewer notes: written after reading each non-passing passage. They explain; they never
# change a result.
NOTES = {
    "DIFF-15": "6727 was issued on 22 September 2011 and amends 'with immediate effect'. 30 June 2011 "
               "is named twice ('with effect from June 30, 2011', clau-4 and clau-6), and the covering "
               "letter says what it is: 'The first such return in NBS 1, NBS 2 and NBS 7 may be "
               "submitted beginning from the quarter ended June 2011'. It is the first quarter to be "
               "reported on, not the day the obligation began, and no text of 6727 existed before 22 "
               "September. S2 reviewed it and did not make it a provision date (provision_spans.jsonl, "
               "not_applied, reporting_reference_date); a 'with effect from' mention is not a provision "
               "start (C35). The filter is right to exclude the passage on 30 June 2011: the question's "
               "change date is the reporting date. The check is kept strict rather than moved.",
    "PIT-11": "The supporting passage is from 3449, issued 24 April 2007, two weeks after the "
              "question's date. The question uses it as later confirmation of the old 11 per cent "
              "figure ('a later document confirms the older figure'), not as text in force on the "
              "day. The answer passage (1080) is eligible. Not gated.",
    "HIST-08": "1113 is mutable: our text is as of 7 September 2026, after its withdrawal on "
               "28 November 2025, so it is never eligible (decision B). A relationship question is "
               "answered from the graph first; the passage can appear only as excluded context.",
    "HIST-11": "12669 is mutable, text as of 6 September 2026, withdrawn 28 November 2025: never "
               "eligible, as for HIST-08. Answered from the graph, not from in-force text.",
}

# Explanations of the S2 cases, shown in section 5 whatever their result.
S2_NOTES = {
    "PIT-30": "S1's predicted failure, now passing. Annex 3.1(d), the IPO ceiling, starts on 1 April "
              "2022 (covering letter para 4: 'The instructions relating to ceiling on IPO funding given "
              "vide para 3.1(d) of the Annex shall come into effect from April 01, 2022'); the framework, "
              "and so the chunk 12179::clau-9 holding 3.1(a) to (d), on 1 October 2022. S2 adds the unit "
              "12179::clau-9#3.1(d), characters 1517 to 1692 of the chunk, with its own start. On "
              "2022-05-01 the chunk is not eligible and the span is, so only item (d) is shown; (a) to "
              "(c) cannot borrow its date. From 2022-10-01 the chunk is shown whole and the span is not "
              "shown again. The chunk is unchanged.",
    "TRAP-21": "The stale 12179 passage is in 3.1(d). Its window is now 2022-04-01 to 2025-11-28 "
               "through the span unit; on the snapshot date it is excluded (withdrawn), as required.",
    "PIT-09": "480 amends the 1998 Directions 'with immediate effect' on 31 October 2001, but the "
              "ceiling it sets applies 'on and from November 1, 2001'. The chunks that print that "
              "date (para-1, para-2, para-5), and para-7 (Notification 152, which puts 'November 1, 2001' "
              "into paragraph 9A of the 1977 Directions), are no longer eligible on 31 October "
              "(provision_date_unlocated): the one-day exposure is closed. The question's date (15 "
              "November 2001) is unaffected.",
    "PIT-10": "As PIT-09 for 1080: 'on and from March 4, 2003', circular of 3 March 2003. 1080::para-1 "
              "and para-5 wait for 4 March. So do para-2 ('The above ceiling rate of interest of 11 per "
              "cent', the rate para 1 dates) and para-7 (Notification 166 item 2, whose item 1 puts 'March "
              "4, 2003' into the same paragraph 9A), linked by the source's own words (S2 review). Para-6, "
              "the notification heading and item 1, keeps 3 March: it states no ceiling.",
    "PIT-11": "As PIT-10.",
    "CTRL-33": "12952 is a live Direction: its text is as of the snapshot, so it cannot be used before "
               "2026-09-12 whatever its provision's start (1 January 2026). Not an overlay case.",
}


def norm(text):
    """As `build_questions.norm`: whitespace and quotation-mark variants do not count."""
    for a, b in (("\u201c", '"'), ("\u201d", '"'), ("\u2018", "'"), ("\u2019", "'"), ("\u00a0", " ")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip()


def rows(path):
    return [json.loads(x) for x in pathlib.Path(path).read_text(encoding="utf-8").splitlines()
            if x.strip()]


def _d(s):
    return date.fromisoformat(s) if s else None


class Index:
    def __init__(self, units_path=UNITS):
        self.sources = Sources()
        self.units = [RetrievalUnit.from_dict(r) for r in rows(units_path)]
        self.by_id = {u.unit_id: u for u in self.units}
        self.by_doc = collections.defaultdict(list)
        self.groups = collections.defaultdict(list)          # chunk_id -> its units
        for u in self.units:
            self.by_doc[u.document_id].append(u)
            self.groups[u.chunk_id].append(u)
        self.chunks = {c["chunk_id"]: (corpus, c)
                       for corpus, f in ((Corpus.WITHDRAWN, "chunks"), (Corpus.LIVE, "live_chunks"))
                       for c in rows(ROOT / "data" / "parsed" / f"{f}.jsonl")}
        self.span_rows = {r["row_id"]: r for rs in self.sources.spans.values() for r in rs}
        self.norm_text = {u.unit_id: norm(u.text) for u in self.units}
        self._facts = {}
        self.entries = [SearchEntry.from_dict(r) for r in rows(ENTRIES)]
        self.entries_by_doc = collections.defaultdict(list)
        for e in self.entries:
            self.entries_by_doc[e.document_id].append((e, norm(e.text)))

    def entry_shown(self, doc, quote, d, config, holders, matched_on="unit_text"):
        """Is the quotation in a search entry of its document that is searchable on d (or, with d
        None, on some date)? A quotation running into a part's removed overlap counts when an
        uncut entry of a unit holding it is searchable, as in `shown`."""
        q = norm(quote)
        for e, text in self.entries_by_doc.get(doc, []):
            if d is None:
                live = bool(e.window(config).intervals)
            else:
                live = e.covers(d, config)
            if not live:
                continue
            if matched_on == "chunk_text":
                if holders.intersection(e.cited_units) and not e.cut:
                    return True
            elif q in text:
                return True
        return False

    def facts(self, unit_id):
        if unit_id not in self._facts:
            u = self.by_id[unit_id]
            corpus, chunk = self.chunks[u.chunk_id]
            self._facts[unit_id] = (self.sources.span_facts(chunk, corpus, self.span_rows[unit_id])
                                    if u.unit_kind is UnitKind.PROVISION_SPAN
                                    else self.sources.facts(chunk, corpus, unit_id))
        return self._facts[unit_id]

    def units_for(self, doc, quote):
        """Units whose text holds the quotation; falls back to the full chunk text (a quotation
        running into a part's removed overlap)."""
        q = norm(quote)
        hits = [u for u in self.by_doc.get(doc, []) if q in self.norm_text[u.unit_id]]
        if hits:
            return hits, "unit_text"
        hits = [u for u in self.by_doc.get(doc, []) if u.unit_kind is UnitKind.CHUNK
                and q in norm(self.chunks[u.chunk_id][1]["text"])]
        return hits, "chunk_text"

    def shown(self, chunk_id, quote, d, config, matched_on="unit_text"):
        """(shown, masking units): is the quotation presented on d from this chunk's units?"""
        group = self.groups[chunk_id]
        parent = next((u for u in group if u.unit_kind is UnitKind.CHUNK), None)
        spans = [u for u in group if u.unit_kind is UnitKind.PROVISION_SPAN]
        corpus, chunk = self.chunks[chunk_id]
        out = present((parent, self.facts(parent.unit_id)) if parent else None,
                      [(u, self.facts(u.unit_id)) for u in spans], d, config,
                      overlap=chunk.get("overlap_chars") or 0)
        q = norm(quote)
        if matched_on == "chunk_text":
            # The quotation runs into the removed overlap: shown when the parent is shown unmasked.
            ok = any(s.unit_id == (parent and parent.unit_id) and not s.masked for s in out)
        else:
            ok = any(q in norm(s.text) for s in out)
        masked = [self.by_id[m] for s in out for m in s.masked]
        # The spans that hide the quotation: those holding it, else (a quotation running across a
        # span's edge) every span masked in the chunk.
        return ok, [u for u in masked if q in self.norm_text[u.unit_id]] or masked

    def tier_era(self, unit_id):
        corpus, c = self.chunks[self.by_id[unit_id].chunk_id]
        tier = "live" if corpus is Corpus.LIVE else c["tier"]
        return tier, c["era"] or "unknown"


def plan_checks(q):
    """[(evidence, check date or None, expectation, gated)] for one question."""
    cat, ev = q["category"], q["evidence"]
    d = _d(q.get("as_of_date"))
    out = []
    if cat in ("current_rule_trap", "current_rule_control"):
        for e in ev:
            out.append((e, d, "eligible" if e["role"] == "answer" else "excluded", True))
    elif cat == "point_in_time":
        state = q.get("rule_state_on_date")
        for e in ev:
            if e["role"] == "supporting":
                out.append((e, d, "eligible", False))
            elif state == "in_force":
                out.append((e, d, "eligible", True))
            elif state == "not_yet":
                out.append((e, d, "not_yet", True))
            elif state == "withdrawn":
                out.append((e, d, "ended", True))
            else:
                out.append((e, d, "unknown_state", False))
    elif cat == "what_changed":
        changed = _d(q.get("changed_on"))
        new_docs = {e["document_id"] for e in ev if e["role"] in ("after", "both")}
        for e in ev:
            if changed is None:
                out.append((e, None, "ever", True))
            elif e["role"] == "before" and e["document_id"] not in new_docs:
                out.append((e, changed - timedelta(days=1), "eligible", True))
            else:
                out.append((e, changed, "eligible", True))
    elif cat == "historical_replacement":
        for e in ev:
            out.append((e, None, "ever", False))
    else:
        for e in ev:
            out.append((e, None, "window_only", False))
    return out


def classify(expect, reasons, d, e, units, idx):
    """Why a passage did not behave as required. `reasons` are the primary reasons of the
    excluded matching units (empty when one is eligible)."""
    dates = e.get("dates", {})
    gold_from = _d(dates.get("effective_from"))
    provision = dates.get("effective_date_status") == "stated_for_this_provision"
    unit_from = min((u.effective_from for u in units if u.effective_from), default=None)
    if expect in ("eligible", "ever"):
        rs = set(reasons)
        if rs & {RSN.TEXT_NEWER_THAN_DATE, RSN.CONTENT_INCOMPLETE, RSN.EXCLUDED_PDF_SHELL}:
            return "unavailable_historical_text"
        if rs & {RSN.START_DATE_UNKNOWN, RSN.PROVISION_START_UNKNOWN}:
            return "missing_metadata"
        if rs & {RSN.PROVISION_NOT_YET, RSN.PROVISION_DATE_UNLOCATED}:
            if d and gold_from and d < gold_from:
                return "check_semantics"
        if RSN.NOT_YET_IN_FORCE in rs:
            if provision and d and gold_from and gold_from <= d < (unit_from or d):
                return "needs_s2_provision_overlay"
            if d and gold_from and d < gold_from:
                return "check_semantics"
        if RSN.PARTIALLY_WITHDRAWN_UNCERTAIN in rs:
            return "conservative_eligibility"
        if RSN.REPLACED_BY in rs:
            return "conservative_eligibility"
        return "likely_implementation_defect"
    # expected an exclusion
    if not reasons:
        if provision and d and gold_from and unit_from and unit_from <= d < gold_from:
            return "needs_s2_provision_overlay"
        return "likely_implementation_defect"
    return "likely_implementation_defect"


def observe(idx, units, quote, d, config, matched_on):
    """(shown, decisions, effective reasons) for the units holding a quotation on date d.

    A unit that is eligible but whose quotation is masked inside it contributes the masking
    span's reason instead of none."""
    decisions, reasons, shown_any = [], [], False
    for u in units:
        dec = decide(idx.facts(u.unit_id), d, config)
        decisions.append(dec)
        ok, masking = idx.shown(u.chunk_id, quote, d, config, matched_on)
        if ok:
            shown_any = True
        elif dec.eligible:
            reasons += [decide(idx.facts(m.unit_id), d, config).reason for m in masking]
        else:
            reasons.append(dec.reason)
    return shown_any, decisions, ([] if shown_any else reasons)


def run_check(idx, q, e, d, expect, gated, config):
    units, matched_on = idx.units_for(e["document_id"], e["quote"])
    row = {"question": q["id"], "category": q["category"], "role": e["role"],
           "document_id": e["document_id"], "config": config.value,
           "date": d.isoformat() if d else None, "expect": expect, "gated": gated,
           "units": [u.unit_id for u in units], "matched_on": matched_on}
    if not units:
        row.update(result="fail", klass="likely_implementation_defect",
                   detail="the quotation is in no unit of its document")
        return row
    tier, era = idx.tier_era(units[0].unit_id)
    row.update(tier=tier, era=era)
    holders = {u.unit_id for u in units}
    if expect in ("ever", "window_only"):
        wins = [window(idx.facts(u.unit_id), config) for u in units]
        row["windows"] = [w.to_dict() for w in wins]
        reasons = [w.never_reason for w in wins if w.is_empty]
        row["reasons"] = [r.value for r in reasons]
        if expect == "window_only":
            row.update(result="info", klass=None)
            return row
        # Shown on some date: try the first day of every holder's window.
        ok = any(idx.shown(u.chunk_id, e["quote"], w.valid_from, config, matched_on)[0]
                 for u, w in zip(units, wins) if not w.is_empty)
        if not ok and not reasons:
            # Every holder has a window but the quotation is masked on its first day: the span's.
            reasons = [window(idx.facts(m.unit_id), config).never_reason or RSN.PROVISION_NOT_YET
                       for u, w in zip(units, wins)
                       for m in idx.shown(u.chunk_id, e["quote"], w.valid_from, config, matched_on)[1]]
        row["entry_shown"] = idx.entry_shown(e["document_id"], e["quote"], None, config, holders,
                                             matched_on)
        row["routes_agree"] = row["entry_shown"] == ok
        row.update(result="pass" if ok else "fail",
                   klass="pass" if ok else classify(expect, reasons, None, e, units, idx))
        return row

    shown, decisions, reasons = observe(idx, units, e["quote"], d, config, matched_on)
    row["decisions"] = [x.to_dict() for x in decisions]
    row["shown"] = shown
    row["entry_shown"] = idx.entry_shown(e["document_id"], e["quote"], d, config, holders, matched_on)
    row["routes_agree"] = row["entry_shown"] == shown
    row["reasons"] = [r.value for r in reasons]
    if expect == "eligible":
        ok = shown
    elif expect == "excluded":
        ok = not shown
    elif expect == "not_yet":
        ok = not shown and all(r in NOT_YET for r in reasons)
    elif expect == "ended":
        ok = not shown and all(r in ENDED for r in reasons)
    else:
        row.update(result="info", klass=None)
        return row
    if not ok and expect in ("not_yet", "ended") and not shown:
        row.update(result="fail", klass="likely_implementation_defect",
                   detail=f"excluded, but for {sorted(set(r.value for r in reasons))}")
        return row
    row.update(result="pass" if ok else "fail",
               klass="pass" if ok else classify(expect, reasons, d, e, units, idx))
    return row


def explain(row, e):
    """One sentence for a non-passing row, built from the facts it rests on."""
    dates = e.get("dates", {})
    gold = (f"gold dates: start {dates.get('effective_from')} "
            f"({dates.get('effective_date_status')}), withdrawn {dates.get('withdrawal_dates')}")
    parts = []
    for dec in row.get("decisions", []):
        ex = dec["exclusion"]
        if ex:
            parts.append(f"{dec['unit_id']} excluded: {ex['reason']} "
                         f"(rests on {ex['reason_date']}, basis {ex['basis']}"
                         + (f", by {ex['by_document_id']}" if ex["by_document_id"] else "") + ")")
        else:
            w = dec["window"]
            parts.append(f"{dec['unit_id']} eligible (window {w['valid_from']} to "
                         f"{(w['end'] or {}).get('on')})")
    for u, w in zip(row.get("units", []), row.get("windows", [])):
        parts.append(f"{u} window: " + (f"never ({w['never_reason']})" if w["never_reason"] else
                                        f"{w['valid_from']} to {(w['end'] or {}).get('on')}"))
    return "; ".join(parts) + f". {gold}."


def corpus_table(idx, dates, config):
    out = []
    for d in dates:
        docs, n, reasons = set(), 0, collections.Counter()
        for u in idx.units:
            if u.corpus is not Corpus.WITHDRAWN:
                continue
            if u.window(config).covers(d):
                docs.add(u.document_id)
                n += 1
            else:
                reasons[decide(idx.facts(u.unit_id), d, config).reason.value] += 1
        live = sum(1 for u in idx.units if u.corpus is Corpus.LIVE and u.window(config).covers(d))
        out.append((d, len(docs), n, live, reasons))
    return out


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "0/0"


def build_report(idx=None):
    idx = idx or Index()
    qs = rows(QUESTIONS)
    results = {cfg: [] for cfg in CONFIGS}
    for q in qs:
        for e, d, expect, gated in plan_checks(q):
            for cfg in CONFIGS:
                r = run_check(idx, q, e, d, expect, gated, cfg)
                results[cfg].append(r)
    return qs, results, idx


def s2_cases(idx, qs):
    """Gold passages whose own start date (`stated_for_this_provision`) differs from their chunk's.

    For each, whether the passage is shown (default configuration) on the day before the
    provision's start and on the start itself, the overlay rows that hold it, and whether the
    C35 expression (`src.parse.provisions.provision_starts`, unwidened) finds the date. The S1
    question, "does the unit's state differ from the provision's", is answered by `exposure`."""
    from src.parse.provisions import provision_starts
    out = []
    for q in qs:
        for e in q["evidence"]:
            dates = e.get("dates", {})
            if dates.get("effective_date_status") != "stated_for_this_provision":
                continue
            gold = _d(dates.get("effective_from"))
            units, matched_on = idx.units_for(e["document_id"], e["quote"])
            com = idx.sources.commencement.get(e["document_id"], {})
            found = {p["date"] for p in provision_starts(com)}
            chunks = sorted({u.chunk_id for u in units})
            before = any(idx.shown(c, e["quote"], gold - timedelta(days=1), DEFAULT_CONFIG,
                                   matched_on)[0] for c in chunks)
            on = any(idx.shown(c, e["quote"], gold, DEFAULT_CONFIG, matched_on)[0] for c in chunks)
            starts = sorted({u.window(DEFAULT_CONFIG).valid_from for u in units
                             if not u.window(DEFAULT_CONFIG).is_empty})
            overlay = sorted(r["row_id"] for r in idx.sources.provision_rows if r["chunk_id"] in chunks
                             and r["applied"] != "not_applied")
            if not starts:
                exposure = "none (never shown)"
            elif before:
                exposure = f"shown on {gold - timedelta(days=1)}, before the provision starts"
            elif not on and starts[0] > gold:
                exposure = f"{gold} to {starts[0]}: provision in force, not shown"
            else:
                exposure = "none"
            out.append({"question": q["id"], "role": e["role"], "units": [u.unit_id for u in units],
                        "unit_valid_from": [x.isoformat() for x in starts],
                        "gold_effective_from": gold.isoformat(),
                        "shown_day_before": before, "shown_on_start": on, "exposure": exposure,
                        "overlay_rows": overlay, "c35_finds_it": gold.isoformat() in found,
                        "question_date": q.get("as_of_date")})
    return out


def _entry_pass(r):
    """The gated result recomputed from `entry_shown`; exclusion reasons come from the units."""
    x = r["entry_shown"]
    if r["expect"] in ("eligible", "ever"):
        return x
    if r["expect"] == "excluded":
        return not x
    if r["expect"] in ("not_yet", "ended"):
        # Not searchable, and (from the units' ledger) excluded for the required reason.
        return not x and all(RSN(v) in (NOT_YET if r["expect"] == "not_yet" else ENDED)
                             for v in r["reasons"])
    return r["result"] == "pass"


def render(qs, results, idx):
    by_q = {q["id"]: q for q in qs}
    main = results[DEFAULT_CONFIG]
    gated = [r for r in main if r["gated"]]
    L = []
    w = L.append
    w("# Phase 5: gold reachability under the eligibility filter (S1 report, regenerated at S4)")
    w("")
    w("Generated by `python -m src.eval.gold_reachability` from `data/index/units.jsonl`, the parsed "
      "source files (including the S2 overlay `data/parsed/provision_spans.jsonl`) and "
      "`data/eval/questions.jsonl`. **Not an evaluation run**: nothing is retrieved, ranked, generated "
      "or scored. Each gold passage is checked against the eligibility filter on the date the question "
      "needs it (the module docstring gives the rules). From S2 a passage counts as eligible only if "
      "`present()` shows it: a passage inside a provision span cut from its parent is not shown. From S4 "
      "each check is also answered through the searchable entries that ranking will see (§1a). Questions, answers "
      "and labels were read only. Phase 6 scoring must judge answers independently against the "
      "reviewed gold evidence; it may not reuse this check (S2 decision 8).")
    w("")
    w(f"Default configuration: `{DEFAULT_CONFIG.value}`. Snapshot date: {SNAPSHOT_DATE}.")
    w("")
    w("## 1. Summary")
    w("")
    n_pass = sum(r["result"] == "pass" for r in gated)
    w(f"- Gated passage checks: **{pct(n_pass, len(gated))}** behave as required under "
      f"`{DEFAULT_CONFIG.value}`.")
    qres = collections.defaultdict(list)
    for r in gated:
        qres[r["question"]].append(r["result"] == "pass")
    nq = sum(all(v) for v in qres.values())
    w(f"- Questions with gated checks: **{pct(nq, len(qres))}** have every gated passage behaving "
      "as required.")
    info = [r for r in main if not r["gated"]]
    w(f"- Reported but not gated: {len(info)} passage checks (historical_replacement, "
      "unanswerable, point-in-time `supporting`).")
    w("")
    w("Per configuration (gated passage checks):")
    w("")
    w("| configuration | pass | not passing |")
    w("|---|---:|---:|")
    for cfg in CONFIGS:
        g = [r for r in results[cfg] if r["gated"]]
        p = sum(r["result"] == "pass" for r in g)
        w(f"| `{cfg.value}` | {p} | {len(g) - p} |")
    w("")
    w("### 1a. Through the searchable entries (S4)")
    w("")
    w("The same checks answered a second way: is the passage inside a search entry of its document "
      "whose own windows cover the date (`data/index/search_entries.jsonl`, the only text ranking "
      "will see)? Unanswerable questions' `window_only` rows have no date and are not compared. This "
      "is reachability, not retrieval: a reachable passage may still rank too low to be used.")
    w("")
    w("| configuration | checks compared | routes agree | gated pass through entries |")
    w("|---|---:|---:|---:|")
    disagree = []
    for cfg in CONFIGS:
        rs = [r for r in results[cfg] if "entry_shown" in r]
        agree = sum(r["routes_agree"] for r in rs)
        g = [r for r in results[cfg] if r["gated"] and "entry_shown" in r]
        gp = sum(_entry_pass(r) for r in g)
        w(f"| `{cfg.value}` | {len(rs)} | {agree} | {gp}/{len(g)} |")
        disagree += [(cfg.value, r) for r in rs if not r["routes_agree"]]
    w("")
    if disagree:
        for c, r in disagree:
            w(f"- `{c}` {r['question']} {r['role']} {r['document_id']} on {r['date']}: present() "
              f"{r.get('shown')}, entries {r['entry_shown']}")
    else:
        w("Every compared check gives the same answer through `present()` and through the search "
          "entries, under all four configurations.")
    w("")

    def table(title, key):
        w(f"### {title}")
        w("")
        w("| group | gated checks | pass | not passing | questions all-pass |")
        w("|---|---:|---:|---:|---:|")
        groups = collections.defaultdict(list)
        for r in gated:
            groups[key(r)].append(r)
        for g in sorted(groups, key=str):
            rs = groups[g]
            p = sum(r["result"] == "pass" for r in rs)
            qq = collections.defaultdict(list)
            for r in rs:
                qq[r["question"]].append(r["result"] == "pass")
            w(f"| {g} | {len(rs)} | {p} | {len(rs) - p} | {pct(sum(all(v) for v in qq.values()), len(qq))} |")
        w("")

    w("## 2. Reachability breakdowns (default configuration)")
    w("")
    table("By question category", lambda r: r["category"])
    table("By expectation", lambda r: r["expect"])
    table("By tier of the passage's document (A: `p.head` markup, B: none; live: the 13 live "
          "Directions)", lambda r: r.get("tier", "unmapped"))
    table("By era of the passage's document", lambda r: r.get("era", "unmapped"))

    w("## 3. Exclusions grouped by reason (default configuration)")
    w("")
    w("Primary ledger reason of every gold passage the filter excluded on its check date, by what "
      "the question required.")
    w("")
    w("| reason | expected exclusion (stale, not_yet, withdrawn) | unexpected (should be eligible) |")
    w("|---|---:|---:|")
    exp_c, unexp_c = collections.Counter(), collections.Counter()
    for r in main:
        if r["expect"] in ("eligible", "ever") and r["result"] == "fail":
            for x in r.get("reasons", []):
                unexp_c[x] += 1
        elif r["expect"] in ("excluded", "not_yet", "ended"):
            for x in r.get("reasons", []):
                exp_c[x] += 1
    for k in sorted(set(exp_c) | set(unexp_c)):
        w(f"| `{k}` | {exp_c[k]} | {unexp_c[k]} |")
    w("")
    w("Counts are per matching unit: a passage found in two units counts twice.")
    w("")

    w("## 4. Every gold passage that does not behave as required")
    w("")
    w("Classes: " + "; ".join(f"`{k}`: {v}" for k, v in CLASSES.items() if k != "pass") + ".")
    w("")
    fails = [r for r in main if r["result"] == "fail"]
    w(f"{len(fails)} under `{DEFAULT_CONFIG.value}` "
      f"({sum(r['gated'] for r in fails)} gated, {sum(not r['gated'] for r in fails)} reported only).")
    w("")
    w("| question | role | passage units | date | expected | class | gated |")
    w("|---|---|---|---|---|---|---|")
    for r in fails:
        w(f"| {r['question']} | {r['role']} | {', '.join(r['units']) or '—'} | {r['date'] or '—'} | "
          f"{r['expect']} | `{r['klass']}` | {'yes' if r['gated'] else 'no'} |")
    w("")
    for r in fails:
        q = by_q[r["question"]]
        e = next(e for e in q["evidence"] if e["document_id"] == r["document_id"]
                 and e["role"] == r["role"])
        w(f"- **{r['question']}** ({r['category']}, {r['role']} {r['document_id']}), "
          f"`{r['klass']}`: {r.get('detail') or explain(r, e)}"
          + (f" *Reviewer note:* {NOTES[r['question']]}" if r["question"] in NOTES else ""))
    w("")

    w("### Differences between configurations")
    w("")
    base = {(r["question"], r["role"], r["document_id"], tuple(r["units"])): r["result"]
            for r in results[CFG.DATES_ONLY]}
    any_diff = False
    for cfg in CONFIGS:
        for r in results[cfg]:
            k = (r["question"], r["role"], r["document_id"], tuple(r["units"]))
            if r["result"] != base[k]:
                any_diff = True
                w(f"- `{cfg.value}`: {r['question']} {r['role']} {r['document_id']}: "
                  f"{base[k]} under dates_only, {r['result']} here ({', '.join(r.get('reasons', []))})")
    if not any_diff:
        w("None: every passage check has the same result under all four configurations.")
    w("")

    w("## 5. The S2 provision overlay")
    w("")
    w("### 5a. Gold passages whose provision starts on a different day from their chunk")
    w("")
    w("*Shown day before* and *shown on start* are under the default configuration, through "
      "`present()`. The S1 exposure is closed when the passage is not shown on the day before its "
      "provision starts and is shown on the start day (or the question's date is unaffected). "
      "*C35 finds it* is whether the unwidened C35 expression finds the date in the commencement "
      "record.")
    w("")
    w("| question | role | units holding the passage | valid from | provision start | shown day before | shown on start | exposure | overlay rows | C35 finds it | question date |")
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for c in s2_cases(idx, qs):
        w(f"| {c['question']} | {c['role']} | {', '.join(c['units'])} | {', '.join(c['unit_valid_from']) or '—'} | "
          f"{c['gold_effective_from']} | {'yes' if c['shown_day_before'] else 'no'} | "
          f"{'yes' if c['shown_on_start'] else 'no'} | {c['exposure']} | "
          f"{', '.join(c['overlay_rows']) or '—'} | {'yes' if c['c35_finds_it'] else 'no'} | "
          f"{c['question_date'] or '—'} |")
    w("")
    for k, v in S2_NOTES.items():
        w(f"- **{k}.** {v}")
    w(f"- **DIFF-15.** {NOTES['DIFF-15']}")
    w("")
    w("### 5b. Documents whose commencement sentence dates paragraphs separately")
    w("")
    w("Every chunk unit of these documents carries `commencement_complex`. What S2 applied to each "
      "is in 5c.")
    w("")
    w("| document | units | gold passages in it | commencement sentence |")
    w("|---|---:|---:|---|")
    complex_units = collections.Counter(u.document_id for u in idx.units
                                        if "commencement_complex" in u.flags)
    gold_in = collections.Counter(e["document_id"] for q in qs for e in q["evidence"])
    for d, n in sorted(complex_units.items()):
        s = (idx.sources.commencement.get(d, {}).get("sentence") or "").replace("|", "/")
        w(f"| {d} | {n} | {gold_in[d]} | {s} |")
    w("")
    w("### 5c. Every overlay row")
    w("")
    w("From `data/parsed/provision_spans.jsonl`. `provision_unit`: a span unit with its own start, "
      "cut from its parent's searchable text on dates it is not eligible. `replaces_chunk_unit`: the provision is the "
      "whole chunk. `parent_start_raised`: the chunk waits for the provision's date "
      "(`provision_date_unlocated`). `not_applied`: recorded, nothing changes.")
    w("")
    w("| row | placement | characters | start | status | basis | applied |")
    w("|---|---|---|---|---|---|---|")
    for r in idx.sources.provision_rows:
        span = f"{r['start_char']}-{r['end_char']}" if r["start_char"] is not None else "—"
        w(f"| {r['row_id']} | {r['placement']} | {span} | {r['effective_from'] or '—'} | "
          f"{r['effective_from_status'] or '—'} | {r['date_basis']} | {r['applied']} |")
    w("")

    w("## 6. Withdrawn-corpus units eligible by date (regenerates plan §2.4)")
    w("")
    dates = [date(2003, 6, 1), date(2010, 6, 1), date(2016, 6, 1), date(2019, 6, 1),
             date(2023, 6, 1), date(2025, 10, 1), date(2026, 1, 1), SNAPSHOT_DATE]
    for cfg in (CFG.DATES_ONLY, DEFAULT_CONFIG):
        w(f"`{cfg.value}`:")
        w("")
        w("| date | withdrawn-corpus docs eligible | units | live units eligible | excluded units by reason |")
        w("|---|---:|---:|---:|---|")
        for d, nd, nu, live, reasons in corpus_table(idx, dates, cfg):
            w(f"| {d} | {nd} | {nu} | {live} | "
              + ", ".join(f"{k} {v}" for k, v in reasons.most_common()) + " |")
        w("")
    w("Units include the five S2 provision units; a span and its parent can both be eligible on "
      "one date (their text is then shown once, through the parent).")
    w("")
    w("On 2026-01-01 the date falls in the snapshot gap (plan D17): the July-round documents are "
      "still eligible and no live text is. S1 marks such dates (`date_context: snapshot_gap`) and "
      "excludes nothing for it; the refusal belongs to the query and answer stages.")
    w("")
    return "\n".join(L) + "\n"


def main():
    qs, results, idx = build_report()
    REPORT_MD.write_text(render(qs, results, idx), encoding="utf-8", newline="\n")
    with REPORT_JSONL.open("w", encoding="utf-8", newline="\n") as fh:
        for cfg in CONFIGS:
            for r in results[cfg]:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    g = [r for r in results[DEFAULT_CONFIG] if r["gated"]]
    print(f"gated checks pass: {sum(r['result'] == 'pass' for r in g)}/{len(g)}")
    print(collections.Counter(r["klass"] for r in results[DEFAULT_CONFIG] if r["result"] == "fail"))
    print(f"wrote {REPORT_MD.relative_to(ROOT)} and {REPORT_JSONL.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
