"""S8-B: turns an independently written synthetic case into the frozen r6 input (`LOADER_VERSION`). Loads no model.

    c = load(path)                       # reads `<id>.case.json` and no other file
    c = build(case)                      # the same from an object; CaseError lists every problem with its place
    problems = check_folder(folder)      # cases and their expectations; [] when all of them fit
    python -m src.generate.case_loader check <folder>      # problems of the format; the author's command
    python -m src.generate.case_loader notes <folder>      # statements to read again; for the reviewer, NOT for the author

The specification of a case is `r6/acceptance-author-specification.md`; the file format is `author-handoff/case-format.md`.

**Two files.** `<id>.case.json` is the question and its evidence. `<id>.expected.json` is what the author expects. `build` takes
only the first, so an expectation cannot reach a model. A field that the format does not have is refused, so a note cannot stand
beside the evidence.

**The production code makes the input.** The case becomes an `s8-evidence-1` bundle; `sufficiency`, `generation_input`, the two
label modules, `record_names` and `model_view4` do the rest, and their own independent checks must find nothing.

**Nothing is repaired, guessed or completed.** A contradiction is refused with a code. Texts are copied character for character.

**Whom a circular covers** is what the author declares, tied to the words: each group and condition must stand in the statement,
and every group that the statement names must be declared. The frozen scope reader is not the source, because it misreads some
ordinary sentences ("NBFCs. They shall not apply to CICs" loses the exclusion). Where it differs, `report` says so. The comparison
with the asked group is the production one (`scope.compare`).

What the specification leaves open, and what is done here:

| open | here |
|---|---|
| a circular that is revised in place | cannot be expressed: every circular counts as never revised |
| which of two circulars is not identified | only the affected one, given by its reference alone |
| a defect's status | always `unresolved`; the specification says that a defect is never settled |
| rule text and a named circular's own text in one period | refused, as in the evidence contract |
| a rule that changes inside a period | the period is split at that day, as the production search does |
"""
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

from src.generate import evidence as EV
from src.generate import evidence_check as EC
from src.generate import generation_input as GI
from src.generate import model_view as V
from src.generate import model_view4 as V4
from src.generate import record_names as RN
from src.generate import relation_label as RL
from src.generate import scope as SC
from src.generate import scope_label as SL
from src.generate import sufficiency as SU
from src.graph.refs import page_identity
from src.retrieve import annotate as A
from src.retrieve import query_parser as QP
from src.retrieve.annotate import digest
from src.retrieve.query_refs import ReferenceIndex, extract_institutions

LOADER_VERSION = "s8-case-loader-1"
CASE_FORMAT, EXPECTATION_FORMAT = "s8b-case-format-1", "s8b-expectation-format-1"
FIRST_DAY, LAST_DAY = "2030-01-01", "2099-12-31"            # no real circular of the corpus is that late
NUMBERS = (900000, 999999)                                   # no page of the corpus is numbered so
GROUPS = ("bank", "nbfc", "hfc", "cic")
PERIODS = {"asked_date": "as_of", "first_period": "compare_from", "second_period": "compare_to"}
TYPES = {"rule_on_a_date": "point_in_time", "current_rule": "current", "comparison": "what_changed", "relationship": "relationship"}
ROLES = {"rule_text": "applicable_rule_evidence", "named_circular_only": "document_specific_evidence", "background": "historical_context"}
KNOWN = {"established": "established", "assumed_from_issue_date": "assumed_issue_date", "several_dates": "multiple_dates_not_resolved", "unknown": "unknown"}
RELATIONS = {"replacement": ("replaces", "whole"), "consolidation": ("consolidates", "unspecified"), "amendment": ("amends", "part"), "partial_withdrawal": ("partially_withdraws", "part")}
DATED = {"established": ("stated", "source_stated"), "assumed_from_issue_date": ("assumed_from_issue_date", "assumed_issue_date"), "unknown": ("unknown", "unknown")}
REASONS = {"ended_before_period": "legal_end", "starts_after_period": "not_yet", "start_unknown": "start_unknown", "text_of_that_time_not_held": "text_unavailable"}
WORDS = ("printed_text", "footnote", "cited_instrument_text", "text_printed_belongs_to")
STATUSES = ("answered", "partly_answered", "not_answered")
_REAL = re.compile(r"\s*(?:RBI|DOR|DOS|DBOD|DBR|DNBS|DNBR|NHB|DCBR|DPSS|FIDD|IDMD|FMRD|UBD|RPCD|IECD)\b", re.I)
_FILLER = re.compile(r"\b(?:every|all|any|each|the|an?)\b|[\s,.;:()]", re.I)


class CaseError(ValueError):
    """The case is refused. `problems` lists {code, at, why}."""

    def __init__(self, problems):
        self.problems = problems
        super().__init__("; ".join(f"{p['code']} at {p['at']}: {p['why']}" for p in problems))


class _Problems(list):
    def add(self, code, at, why):
        self.append({"code": code, "at": at, "why": why})

    def stop(self):
        if self:
            raise CaseError(list(self))


# ---------------------------------------------------------------- the shape of the files

def _ok(test, want):
    return lambda v, at, bad: None if test(v) else bad.add("wrong_value", at, f"{want} is needed, not {v!r}"[:200])


def _is_day(v):
    try:
        return isinstance(v, str) and datetime.date.fromisoformat(v).isoformat() == v
    except ValueError:
        return False


def _or_null(f):
    return lambda v, at, bad: None if v is None else f(v, at, bad)


def _one(*xs):
    return _ok(lambda v: isinstance(v, str) and v in xs, "one of " + ", ".join(xs))


def _many(f, low=0):
    def run(v, at, bad):
        if not isinstance(v, list) or len(v) < low:
            return bad.add("wrong_value", at, f"a list with at least {low} item(s) is needed")
        for i, x in enumerate(v):
            f(x, f"{at}[{i}]", bad)
    return run


def _obj(**fields):
    def run(v, at, bad):
        if not isinstance(v, dict):
            return bad.add("wrong_value", at, "an object is needed")
        for k in fields:
            if k not in v:
                bad.add("missing_field", f"{at}.{k}".lstrip("."), "the field is missing; write null or [] where there is nothing")
        for k in v:
            if k not in fields:
                bad.add("unknown_field", f"{at}.{k}".lstrip("."), "the format has no such field")
        for k, f in fields.items():
            if k in v:
                f(v[k], f"{at}.{k}".lstrip("."), bad)
    return run


TEXT = _ok(lambda v: isinstance(v, str) and v.strip() != "", "a text that is not empty")
ID = _ok(lambda v: isinstance(v, str) and re.fullmatch(r"[a-z][a-z0-9_-]{0,19}", v) is not None, "a short id (a small letter, then small letters, digits, - or _)")
DAY = _ok(_is_day, "a day that exists, as YYYY-MM-DD")
SPAN = _obj(first=DAY, last=DAY)
GROUP = _obj(group=_one(*GROUPS, "other"), words=TEXT, condition=_or_null(TEXT))
SCOPE = _obj(text=TEXT, covers=_many(GROUP), does_not_cover=_many(GROUP), covers_in_part=_many(GROUP), limited_to=_or_null(TEXT), unclear=_ok(lambda v: isinstance(v, bool), "true or false"))
DEFECT = _obj(what_is_wrong=TEXT, disclose=TEXT, words=_many(_obj(circular=ID, kind=_one(*WORDS), quote=TEXT), 1))
PASSAGE = _obj(id=ID, clause=TEXT, text=TEXT, start=_obj(day=_or_null(DAY), known=_one(*KNOWN)), end_of_use=_or_null(DAY),
               use=_many(_obj(period=_one(*PERIODS), role=_one(*ROLES)), 1), defect=_or_null(DEFECT))
CIRCULAR = _obj(id=ID, number=_ok(lambda v: type(v) is int, "a whole number"), title=TEXT, reference=TEXT, issued=DAY, applicability=_or_null(SCOPE), passages=_many(PASSAGE))


def _affected(v, at, bad):
    if not isinstance(v, dict) or len(v) != 1 or next(iter(v)) not in ("circular", "reference_only"):
        if isinstance(v, dict) and set(v) - {"circular", "reference_only"}:
            return bad.add("unknown_field", at, "only `circular` or `reference_only` can stand here")
        return bad.add("wrong_value", at, "exactly one of `circular` and `reference_only` is needed")
    (ID if "circular" in v else TEXT)(next(iter(v.values())), at, bad)


CASE = _obj(
    format=_one(CASE_FORMAT), case_id=_ok(lambda v: isinstance(v, str) and re.fullmatch(r"[A-Z]\d{2}", v) is not None, "a capital letter and two digits"),
    question=_obj(text=TEXT, type=_one(*TYPES), date=_or_null(SPAN), first_period=_or_null(SPAN), second_period=_or_null(SPAN),
                  groups=_many(_obj(group=_one(*GROUPS), words=TEXT, use=_one("asked", "set_apart"))), names_circulars=_many(ID)),
    circulars=_many(CIRCULAR),
    records=_obj(relationships=_many(_obj(id=ID, type=_one(*RELATIONS), acting=ID, affected=_affected, date=_obj(day=_or_null(DAY), known=_one(*DATED)))),
                 withdrawals=_many(_obj(id=ID, circular=ID, day=DAY)),
                 texts_not_supplied=_many(_obj(id=ID, circular=ID, period=_one(*PERIODS), reason=_one(*REASONS)))))
EXPECTATION = _obj(
    format=_one(EXPECTATION_FORMAT), case_id=TEXT, name=TEXT, tests=TEXT, accepted_status=_many(_one(*STATUSES), 1), primary=_many(ID, 1),
    must=_many(_obj(id=ID, kind=_one("fact", "condition", "gap"), text=TEXT, sources=_many(ID), question_part=_or_null(TEXT)), 1),
    must_not=_many(_obj(id=ID, text=TEXT), 1), source_ambiguity=_many(_obj(sources=_many(ID, 1), what=TEXT)), why=TEXT, author_notes=_or_null(TEXT))


# ---------------------------------------------------------------- what contradicts itself

def _spans(text, words):
    return [m.span() for m in re.finditer(re.escape(words), text)]


def _own_kind(words):
    """(category, detail, the words that are left when the group's own name is taken out) of the first group named, or None."""
    ms = extract_institutions(words)
    if not ms:
        return None
    a, b = ms[0].span
    return ms[0].category.value, ms[0].detail, words[:a] + " " + words[b:]


def _scope_problems(a, at, bad):
    text, taken = a["text"], []
    for field in ("covers", "does_not_cover", "covers_in_part"):
        for i, g in enumerate(a[field]):
            here = f"{at}.{field}[{i}]"
            for k in ("words", "condition"):
                if g[k] is not None:
                    where = _spans(text, g[k])
                    taken += where
                    if not where:
                        bad.add("words_not_in_the_text", f"{here}.{k}", f"the statement does not have the words {g[k]!r}")
            kind = _own_kind(g["words"])
            if g["group"] != "other" and kind and kind[0] != g["group"]:
                bad.add("group_does_not_fit_its_words", here, f"the words name {kind[0]}, not {g['group']}")
            rest = kind[2] if kind and g["group"] != "other" else ""
            if g["condition"] is None and _FILLER.sub("", rest):
                bad.add("condition_not_declared", here, f"{_FILLER.sub(' ', rest).strip()!r} limits the group; give it as the condition")
            if g["group"] != "other" and kind is None and g["condition"] is None:
                bad.add("condition_not_declared", here, "words that do not name the group need the condition that picks it out")
    if a["limited_to"] is not None:
        where = _spans(text, a["limited_to"])
        taken += where
        if not where:
            bad.add("words_not_in_the_text", f"{at}.limited_to", "the statement does not have these words")
    for m in extract_institutions(text):
        if not any(s <= m.span[0] and m.span[1] <= e for s, e in taken):
            bad.add("group_not_declared", at, f"the statement names {m.raw!r}, and no declared group has it")
    if not (a["covers"] or a["does_not_cover"] or a["covers_in_part"]):
        bad.add("scope_names_nobody", at, "a statement needs at least one group; where the circular does not say whom it covers, write null")
    whole = lambda f: {(g["group"], *(_own_kind(g["words"]) or (None, g["words"]))[1:2]) for g in a[f] if g["condition"] is None}
    if whole("covers") & whole("does_not_cover"):
        bad.add("contradictory_scope", at, "one group is both covered and not covered")


def _all_text(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, (dict, list)):
        for v in (o.values() if isinstance(o, dict) else o):
            yield from _all_text(v)


def _all_days(o, at=""):
    for k, v in (o.items() if isinstance(o, dict) else enumerate(o) if isinstance(o, list) else ()):
        here = f"{at}[{k}]" if isinstance(k, int) else f"{at}.{k}".lstrip(".")
        if k in ("day", "first", "last", "issued", "end_of_use") and isinstance(v, str):
            yield here, v
        yield from _all_days(v, here)


def _question_problems(q, circulars, rels, bad):
    asked = {k: q[f] for k, f in (("asked_date", "date"), ("first_period", "first_period"), ("second_period", "second_period")) if q[f] is not None}
    want = {"rule_on_a_date": {"asked_date"}, "current_rule": {"asked_date"}, "comparison": {"first_period", "second_period"}, "relationship": set()}[q["type"]]
    if set(asked) != want:
        bad.add("dates_do_not_fit_the_type", "question", f"a {q['type']} question needs {sorted(want) or 'no dates'}, and has {sorted(asked)}")
        asked = None
    backwards = [k for k, p in (asked or {}).items() if p["last"] < p["first"]]
    for k in backwards:
        bad.add("invalid_interval", f"question.{'date' if k == 'asked_date' else k}", "it ends before it starts")
    if asked and q["type"] == "comparison" and not backwards and asked["second_period"]["first"] <= asked["first_period"]["last"]:
        bad.add("invalid_interval", "question.second_period", "the second period must start after the first one has ended")
        backwards = True
    asked = None if backwards else asked                    # what depends on the periods is not looked at then
    if q["type"] != "current_rule" and asked is not None:
        text = q["text"]
        for c in circulars.values():                        # a date in a circular's own title or reference is not asked about
            text = text.replace(c["title"], "it").replace(c["reference"], "it")
        p = QP.parse(text, reference_date=datetime.date.fromisoformat(LAST_DAY), index=ReferenceIndex([]))
        said = {(t["period"]["start"], t["period"]["end"]) for t in p.to_dict()["temporal"] if t["period"]}
        have = {(x["first"], x["last"]) for x in asked.values()}
        if said != have:
            bad.add("date_differs_from_the_question", "question", f"the question speaks of {sorted(said)}, the case of {sorted(have)}")
    if q["type"] == "current_rule" and not re.search(r"\b(?:current|currently|now|today|present)\b", q["text"], re.I):
        bad.add("date_differs_from_the_question", "question", "a current_rule question asks for the current rule in its words")
    taken = []
    for i, g in enumerate(q["groups"]):
        where, kind = _spans(q["text"], g["words"]), _own_kind(g["words"])
        taken += where
        if not where:
            bad.add("words_not_in_the_text", f"question.groups[{i}].words", "the question does not have these words")
        if kind is None or kind[0] != g["group"]:
            bad.add("group_does_not_fit_its_words", f"question.groups[{i}]", f"the words do not name {g['group']}")
    for m in extract_institutions(q["text"]):
        if not any(a <= m.span[0] and m.span[1] <= b for a, b in taken):
            bad.add("group_not_declared", "question.groups", f"the question names {m.raw!r}")
    said = lambda c: re.search(rf"(?<![\w/]){re.escape(c['reference'])}(?![\w/])", q["text"]) is not None or c["title"] in q["text"]
    for i, d in enumerate(q["names_circulars"]):
        if d in circulars and not said(circulars[d]):
            bad.add("words_not_in_the_text", f"question.names_circulars[{i}]", "the question has neither the reference nor the title of this circular")
    for d, c in circulars.items():
        if said(c) and d not in q["names_circulars"]:
            bad.add("circular_not_declared_as_named", "question.names_circulars", f"the question names {d}")
    if q["type"] == "relationship" and not q["names_circulars"] and not any("reference_only" in r["affected"] and r["affected"]["reference_only"] in q["text"] for r in rels):
        bad.add("circular_not_declared_as_named", "question.names_circulars", "a relationship question names the circular it is about")
    return asked


def _duplicates(rows, code, bad):
    seen = {}
    for value, at in rows:
        if value in seen:
            bad.add(code, at, f"{value!r} stands also at {seen[value]}")
        seen.setdefault(value, at)


def _consistency(case):
    """({circular id: circular}, {period: span}), or a refusal."""
    bad, q, cs, rec = _Problems(), case["question"], case["circulars"], case["records"]
    if any("<|" in x for x in _all_text(case)):
        bad.add("chat_control_token", "", "no text may hold '<|': it is refused, never altered")
    for at, d in _all_days(case):
        if not FIRST_DAY <= d <= LAST_DAY:
            bad.add("date_could_be_real", at, f"{d} is outside {FIRST_DAY} to {LAST_DAY}")
    rows = [(c["id"], f"circulars[{i}]") for i, c in enumerate(cs)] + [(p["id"], f"circulars[{i}].passages[{j}]") for i, c in enumerate(cs) for j, p in enumerate(c["passages"])]
    rows += [(r["id"], f"records.{k}[{i}]") for k, rs in rec.items() for i, r in enumerate(rs)]
    _duplicates(rows, "duplicate_id", bad)
    for k in ("number", "reference", "title"):
        _duplicates([(c[k], f"circulars[{i}].{k}") for i, c in enumerate(cs)], "duplicate_identity", bad)
    by = {c["id"]: c for c in cs}
    refs = [(r["acting"], f"records.relationships[{i}].acting") for i, r in enumerate(rec["relationships"])]
    refs += [(r["affected"]["circular"], f"records.relationships[{i}].affected") for i, r in enumerate(rec["relationships"]) if "circular" in r["affected"]]
    refs += [(r["circular"], f"records.{k}[{i}].circular") for k in ("withdrawals", "texts_not_supplied") for i, r in enumerate(rec[k])]
    refs += [(d, f"question.names_circulars[{i}]") for i, d in enumerate(q["names_circulars"])]
    refs += [(w["circular"], f"circulars[{i}].passages[{j}].defect.words[{n}]") for i, c in enumerate(cs) for j, p in enumerate(c["passages"]) if p["defect"] for n, w in enumerate(p["defect"]["words"])]
    for d, at in refs:
        if d not in by:
            bad.add("unknown_id", at, f"no circular has the id {d!r}")
    bad.stop()
    used = {d for d, _ in refs} | {c["id"] for c in cs if c["passages"]}
    asked = _question_problems(q, by, rec["relationships"], bad)
    for i, c in enumerate(cs):
        at = f"circulars[{i}]"
        if not NUMBERS[0] <= c["number"] <= NUMBERS[1] or _REAL.match(c["reference"]):
            bad.add("identity_could_be_real", at, f"use a number from {NUMBERS[0]} to {NUMBERS[1]} and a reference that no department of RBI uses")
        if c["id"] not in used:
            bad.add("circular_not_used", at, "it has no passage and stands in no record: it would be left out without a word")
        if c["applicability"]:
            _scope_problems(c["applicability"], f"{at}.applicability", bad)
        else:
            for j, p in enumerate(c["passages"]):
                if SC.read_document([{"chunk_id": "x", "document_id": 0, "clause_ref": p["clause"], "part_index": 1, "text": p["text"]}])[0]:
                    bad.add("applicability_in_a_passage_not_declared", f"{at}.passages[{j}]", "the passage says whom the circular covers, and applicability is null")
        for j, p in enumerate(c["passages"]):
            _passage_problems(p, c, f"{at}.passages[{j}]", q, asked, by, bad)
    if asked is not None and q["type"] != "relationship":
        for k in asked:
            roles = {u["role"] for c in cs for p in c["passages"] for u in p["use"] if u["period"] == k}
            if {"rule_text", "named_circular_only"} <= roles:
                bad.add("mixed_roles_in_one_period", f"question.{k}", "rule text and a named circular's own text cannot stand in one period")
    if asked is not None:
        _record_problems(rec, by, q, asked, bad)
    bad.stop()
    return by, asked


def _passage_problems(p, c, at, q, asked, by, bad):
    day, known = p["start"]["day"], p["start"]["known"]
    if (day is None) != (known == "unknown"):
        bad.add("date_and_knowledge_disagree", f"{at}.start", "a day is needed unless the start is unknown, and only then is it null")
    elif known == "assumed_from_issue_date" and day != c["issued"]:
        bad.add("assumed_date_is_not_the_issue_date", f"{at}.start.day", f"the circular was issued on {c['issued']}")
    if day and p["end_of_use"] and p["end_of_use"] <= day:
        bad.add("invalid_interval", f"{at}.end_of_use", "the first day without the text must be later than its start")
    if q["type"] == "relationship":
        bad.add("not_in_a_relationship_question", at, "a relationship question is answered from records; it has no period for a passage")
    _duplicates([(u["period"], f"{at}.use[{i}]") for i, u in enumerate(p["use"])], "duplicate_id", bad)
    for i, u in enumerate(p["use"] if asked is not None and not any(x["code"] == "invalid_interval" and x["at"].startswith(at) for x in bad) else []):
        here = f"{at}.use[{i}]"
        if u["period"] not in asked:
            bad.add("unknown_period", here, f"the question has no {u['period']}")
            continue
        first, last = asked[u["period"]]["first"], asked[u["period"]]["last"]
        if u["role"] == "rule_text" and day is None:
            bad.add("rule_text_without_a_start_day", here, "a text whose start is unknown cannot be given as the rule of a period")
        elif u["role"] == "rule_text" and (day > last or (p["end_of_use"] and p["end_of_use"] <= first)):
            bad.add("rule_text_outside_its_period", here, f"the text is used from {day} to {p['end_of_use']}, the period is {first} to {last}")
        if u["role"] == "named_circular_only" and c["id"] not in q["names_circulars"]:
            bad.add("circular_not_named_in_the_question", here, "only a circular that the question names can be shown for its own text alone")
    for i, w in enumerate(p["defect"]["words"] if p["defect"] else []):
        here = f"{at}.defect.words[{i}]"
        if w["kind"] == "printed_text" and (w["circular"] != c["id"] or w["quote"] not in p["text"]):
            bad.add("words_not_in_the_text", here, "printed_text quotes this passage")
    if p["defect"] and not any(w["kind"] == "printed_text" for w in p["defect"]["words"]):
        bad.add("words_not_in_the_text", f"{at}.defect.words", "at least one quotation must be the printed_text of this passage")


def _record_problems(rec, by, q, asked, bad):
    texts = [(c["id"], p, u) for c in by.values() for p in c["passages"] for u in p["use"] if u["period"] in asked]
    after = lambda d, on: [p["id"] for c, p, u in texts if c == d and u["role"] == "rule_text" and asked[u["period"]]["last"] >= on and (p["end_of_use"] is None or p["end_of_use"] > on)]
    for i, r in enumerate(rec["relationships"]):
        at, a, old, day, known = f"records.relationships[{i}]", by[r["acting"]], r["affected"].get("circular"), r["date"]["day"], r["date"]["known"]
        if (day is None) != (known == "unknown"):
            bad.add("date_and_knowledge_disagree", f"{at}.date", "a day is needed unless the date is unknown, and only then is it null")
        elif known == "assumed_from_issue_date" and day != a["issued"]:
            bad.add("assumed_date_is_not_the_issue_date", f"{at}.date.day", f"the acting circular was issued on {a['issued']}")
        if old is None:
            if any(r["affected"]["reference_only"] == c["reference"] for c in by.values()):
                bad.add("duplicate_identity", f"{at}.affected", "a circular that is supplied is given by its id")
            continue
        if old == r["acting"]:
            bad.add("same_circular_twice", at, "a circular does not act on itself")
        elif r["type"] == "replacement":
            if by[old]["issued"] > a["issued"]:
                bad.add("replaced_by_an_earlier_circular", at, f"{old} was issued on {by[old]['issued']}, {r['acting']} on {a['issued']}")
            elif known == "established" and after(old, day):
                bad.add("used_after_replacement", at, f"{', '.join(after(old, day))} is given as rule text after {day}")
    _duplicates([(r["circular"], f"records.withdrawals[{i}]") for i, r in enumerate(rec["withdrawals"])], "same_circular_twice", bad)
    for i, r in enumerate(rec["withdrawals"]):
        if r["day"] < by[r["circular"]]["issued"]:
            bad.add("invalid_interval", f"records.withdrawals[{i}].day", "the withdrawal is earlier than the issue")
        elif after(r["circular"], r["day"]):
            bad.add("used_after_withdrawal", f"records.withdrawals[{i}]", f"{', '.join(after(r['circular'], r['day']))} is given as rule text after {r['day']}")
    _duplicates([((r["circular"], r["period"]), f"records.texts_not_supplied[{i}]") for i, r in enumerate(rec["texts_not_supplied"])], "same_circular_twice", bad)
    for i, r in enumerate(rec["texts_not_supplied"]):
        at = f"records.texts_not_supplied[{i}]"
        if r["period"] not in asked:
            bad.add("not_in_a_relationship_question" if q["type"] == "relationship" else "unknown_period", at, f"the question has no {r['period']}")
        elif any(c == r["circular"] and u["period"] == r["period"] for c, _, u in texts):
            bad.add("text_supplied_and_not_supplied", at, "a passage of this circular is given for the same period")
        elif r["reason"] in ("ended_before_period", "text_of_that_time_not_held") and by[r["circular"]]["issued"] > asked[r["period"]]["last"]:
            bad.add("invalid_interval", at, "the circular was issued after the period")


# ---------------------------------------------------------------- the evidence bundle

def _group(g):
    kind = _own_kind(g["words"]) if g["group"] != "other" else None
    return {"category": g["group"], "detail": kind[1] if kind else None, "raw": g["words"], "narrowed_by": g["condition"]}


class DeclaredScope(SC.ScopeIndex):
    """The production index with the author's statements in place of the ones its reader would find."""

    def __init__(self, circulars):
        chunk = lambda c, i, ref, t: {"chunk_id": f"{c['number']}::{i}", "document_id": c["number"], "clause_ref": ref, "part_index": 1, "text": t}
        docs = {c["number"]: {"title": c["title"], "issue_date": c["issued"], "text_as_of": c["issued"]} for c in circulars}
        super().__init__([chunk(c, p["id"], p["clause"], p["text"]) for c in circulars for p in c["passages"]], docs)
        self.differs, self.statements = [], {}
        for c in circulars:
            a, n = c["applicability"], c["number"]
            self.wording[n], self.other[n] = False, 0            # null: the author says that the circular does not say it
            if a is None:
                continue
            st = {k: [_group(g) for g in a[f]] for k, f in (("categories", "covers"), ("excluded", "does_not_cover"), ("partly", "covers_in_part"))}
            why = ["the words do not settle whom it covers"] if a["unclear"] else [] if a["covers"] else ["it only says whom the document does not cover"]
            self.statements[n] = [{"chunk_id": f"{n}::applicability", "clause_ref": "Applicability", "quote": a["text"], "reach": "document",
                                   "document_version": {"document_id": n, "text_as_of": c["issued"], "issue_date": c["issued"]}, "statement_chunks": {f"{n}::applicability": [0, len(a["text"])]},
                                   **st, "limited_to": a["limited_to"], "unlocated_exceptions": [], "qualifiers": [], "ambiguity": why,
                                   "status": "ambiguous_or_mixed" if why else "explicit_applicable", "covers": None}]
            self._compare_reader(c, st, why, chunk(c, "applicability", "Applicability", a["text"]))
        self.fingerprint = digest({"loader": LOADER_VERSION, "statements": self.statements, "exclusions": self.exclusions})

    def _compare_reader(self, c, st, why, chunk):
        blocks = SC.read_document([chunk])[0]
        b = blocks[0] if blocks else {"categories": [], "excluded": [], "partly": [], "status": "not_established", "quote": None}
        short = lambda gs: sorted(f"{g['category']}{'' if g['detail'] is None else '(' + g['detail'] + ')'}{'*' if g['narrowed_by'] else ''}" for g in gs)
        mine = {"covers": short(st["categories"]), "does_not_cover": short(st["excluded"]), "covers_in_part": short(st["partly"]), "settled": not why, "whole_text": True}
        read = {"covers": short(b["categories"]), "does_not_cover": short(b["excluded"]), "covers_in_part": short(b["partly"]), "settled": b["status"] == "explicit_applicable", "whole_text": b["quote"] == chunk["text"]}
        if mine != read:
            self.differs.append({"circular": c["id"], "declared": mine, "reader": read})


class Defects:
    """The case's defects in the form of the source-quality registry."""

    def __init__(self, circulars):
        self.entries = []
        num = {c["id"]: c["number"] for c in circulars}
        for c in circulars:
            for p in c["passages"]:
                d = p["defect"]
                if d is None:
                    continue
                unit = f"{c['number']}::{p['id']}"
                self.entries.append({
                    "registry_id": f"SQ-SYN-{len(self.entries) + 1}", "registry_version": LOADER_VERSION, "document_id": c["number"], "issue_type": "internally_inconsistent_text",
                    "document": {"title": c["title"], "rbi_ref": c["reference"], "dept_ref": None, "issue_date": c["issued"], "url": None},
                    "scope": {"unit_ids": [unit], "chunk_id": unit, "clause_ref": p["clause"], "provision": p["clause"], "span": None, "span_note": None, "rest_of_document": None},
                    "description": d["what_is_wrong"], "status": "unresolved", "status_note": "not settled and not corrected",
                    "evidence": [{"document_id": num[w["circular"]], "quote": w["quote"], "role": w["kind"], "unit_id": unit if w["kind"] == "printed_text" else None} for w in d["words"]],
                    "version_restriction": {"applies": "to this printed text", "document_mutable": False, "text_as_of": c["issued"]},
                    "downstream_interpretation": {"disclose": d["disclose"], "silently_correct": False}, "affects": {}, "provenance": {"found": "supplied with a synthetic case", "verification": "quotations of the passage compared with it"}})
        self.fingerprint = digest(self.entries)


def _segments(case, asked):
    """[{segment_id, endpoint_role, first, last, ...}]: each period, split where one of its rule texts starts or ends."""
    out, one = [], datetime.timedelta(days=1)
    D = datetime.date.fromisoformat
    for k, span in asked.items():
        ps = [(p, u["role"]) for c in case["circulars"] for p in c["passages"] for u in p["use"] if u["period"] == k]
        cuts = {d for p, role in ps if role == "rule_text" for d in (p["start"]["day"], p["end_of_use"]) if d and span["first"] < d <= span["last"]}
        starts = [span["first"], *sorted(cuts)]
        named = any(role == "named_circular_only" for _, role in ps)
        for i, a in enumerate(starts):
            z = (D(starts[i + 1]) - one).isoformat() if i + 1 < len(starts) else span["last"]
            out.append({"segment_id": f"{PERIODS[k]}[{i}]", "endpoint_role": PERIODS[k], "segment_index": i, "first": a, "last": z, "days": (D(z) - D(a)).days + 1, "period": k,
                        "status": "snapshot_gap" if named else "supported", "applicable_rule_support": "none" if named else "all", "verified_for_requested_date": None,
                        "requested_references": [], "named_notes": [], "coexisting_editions": [], "overflow_available": {}})
    return out


def _granularity(s):
    a, z = s["first"], s["last"]
    if a == z:
        return "day"
    if a[:7] == z[:7] and a[8:] == "01" and (datetime.date.fromisoformat(z) + datetime.timedelta(days=1)).day == 1:
        return "month"
    if a[5:] == "04-01" and z[5:] == "03-31" and int(z[:4]) == int(a[:4]) + 1:
        return "financial_year"
    return "year" if a[5:] == "01-01" and z[5:] == "12-31" and a[:4] == z[:4] else "range"


def _relationships(case, by):
    """{author's id: (relationship id, record)} in the form of the annotated graph."""
    out = {}
    for r in case["records"]["relationships"]:
        a, z = by[r["acting"]], by.get(r["affected"].get("circular"))
        kind, extent = RELATIONS[r["type"]]
        page = (lambda n: f"NotificationUser.aspx?Id={n}")(z["number"]) if z else None
        basis, date_kind = DATED[r["date"]["known"]]
        rec = {"relation_type": kind, "scope": extent, "attribution": "direct", "statement_kind": "direct_statement",
               "superseding": {"document_id": a["number"], "reference": a["reference"], "issue_date": a["issued"], "in_corpus": True},
               "superseded": {"document_id": z["number"] if z else None, "reference": z["reference"] if z else r["affected"]["reference_only"], "identity": "link_matches_document" if z else "reference_only",
                              "resolved": z is not None, "in_corpus": z is not None, "page": list(page_identity(page)) if z else None},
               "sources": {"primary": "prose_reviewed", "all": ["prose_reviewed"], "evidence_items": [{"source": "prose_reviewed", "target_date": z["issued"] if z else None, "target_url": page}]},
               "dates": {"relationship_date": r["date"]["day"], "date_basis": basis, "date_kind": date_kind, "effective_date_established": r["date"]["known"] == "established", "closing_date": None},
               "closure": {"closure_capable": r["type"] == "replacement"}}
        rid = "rel:" + hashlib.sha256(json.dumps([case["case_id"], r], sort_keys=True).encode()).hexdigest()[:16]
        out[r["id"]] = (rid, {"relationship_id": rid, **rec})
    return out


def _bundle(case, by, asked, scope, registry):
    q, segs, links = case["question"], _segments(case, asked), _relationships(case, by)
    who = [{"category": g["group"], "detail": _own_kind(g["words"])[1], "raw": g["words"], "polarity": "positive" if g["use"] == "asked" else "excluded"} for g in q["groups"]]
    cats = SC.question_categories({"institutions": who})
    documents = {str(c["number"]): {"document_id": c["number"], "title": c["title"], "issue_date": c["issued"], "url": None} for c in case["circulars"]}
    checked = {rid: EV.relationship_identity(rec, documents) for rid, rec in links.values()}
    cards, sources = [], {}
    for s in segs:
        for c in case["circulars"]:
            for p in c["passages"]:
                role = next((u["role"] for u in p["use"] if u["period"] == s["period"]), None)
                day, end = p["start"]["day"], p["end_of_use"]
                if role is None or (role == "rule_text" and not (day <= s["first"] and (end is None or s["last"] < end))):
                    continue
                n, unit = len(cards) + 1, f"{c['number']}::{p['id']}"
                cid, known, window = f"E{n}.1", p["start"]["known"], {"config": "dates_and_graph", "valid_from": day, "valid_until": end}
                rels = [{"relationship_id": rid, "role": A.ROLE.get((r["relation_type"], side, "direct")) or A.ROLE[(r["relation_type"], side)], **A.temporal(r, *(datetime.date.fromisoformat(s[k]) for k in ("first", "last"))),
                         "pair_identity_verified": checked[rid]["verified"]} for rid, r in links.values() for side in ("superseding", "superseded") if r[side]["document_id"] == c["number"]]
                sources.setdefault(p["id"], []).append(cid)
                cards.append({
                    "card_id": f"E{n}", "segment_id": s["segment_id"], "band": "ordinary", "role": ROLES[role], "supports_applicable_rule": role == "rule_text", "resolves_requested_reference": False, "text": p["text"],
                    "citations": [{
                        "citation_id": cid, "document_id": c["number"], "chunk_id": unit, "clause_ref": p["clause"], "corpus": "synthetic", "validity": window,
                        "document": {"title": c["title"], "rbi_ref": c["reference"], "dept_ref": None, "issue_date": c["issued"], "page_identity": None},
                        "units": [{"unit_id": unit, "effective_from": day, "start_date_state": KNOWN[known], "established": known == "established"}],
                        "mutability": {"mutable": False, "text_as_of": [c["issued"]]}, "pieces": [{"piece_id": f"{cid}:p1", "text_span": [0, len(p["text"])]}],
                        "scope": scope.member_scope(c["number"], unit, p["clause"], cats, validity=window, segment=(s["first"], s["last"])),
                        "relationships": rels, "documented_amendments": [{"relationship_id": x["relationship_id"], "masking": "none", "pull_in": "none", "invalidates_document": False} for x in rels if x["role"] in EV.AMENDING_ROLES],
                        "source_quality_warnings": [{"registry_id": e["registry_id"], "matched_units": [unit]} for e in registry.entries if e["scope"]["unit_ids"] == [unit]], "edition_group": None}]})
    excluded, last_of = [], {s["period"]: s["segment_id"] for s in reversed(segs)}
    for x in case["records"]["texts_not_supplied"]:
        kind = REASONS[x["reason"]]
        excluded.append({"record_id": f"X{len(excluded) + 1}", "role": EV.EXCLUDED_ROLES[kind], "document_id": by[x["circular"]]["number"], "kind": kind, "segment_id": last_of[x["period"]],
                         "decision_reason": "supplied_with_the_case", "supports_applicable_rule": False})
        sources[x["id"]] = [excluded[-1]["record_id"]]
    ends = list(dict.fromkeys((s["endpoint_role"], s["period"]) for s in segs))
    relationship_records = []
    for own, (rid, r) in links.items():
        ver = checked[rid]
        relationship_records.append({
            "record_id": f"R{len(relationship_records) + 1}", "document_id": r["superseding"]["document_id"], "relationship_id": rid, "evidence_kind": A._evidence_kind(r),
            "role": "verified_relationship_evidence" if ver["verified"] else "relationship_identity_unverified",
            "identities": {"superseding": r["superseding"]["document_id"], "superseded": r["superseded"]["document_id"], "superseded_identity": r["superseded"]["identity"], "both_resolved": ver["verified"]},
            "identity_verification": ver, "statement_kind": r["statement_kind"], "dates": r["dates"], "supports_applicable_rule": False,
            "per_endpoint": [{"endpoint_role": role, **A.temporal(r, *(datetime.date.fromisoformat(asked[k][x]) for x in ("first", "last")))} for role, k in ends] or [{"endpoint_role": "undated", **A.temporal(r, None, None)}]})
        sources[own] = [relationship_records[-1]["record_id"]]
    withdrawals = []
    for w in case["records"]["withdrawals"]:
        withdrawals.append({"record_id": f"W{len(withdrawals) + 1}", "role": "withdrawal_evidence", "document_id": by[w["circular"]]["number"], "withdrawn_on": w["day"], "supports_applicable_rule": False})
        sources[w["id"]] = [withdrawals[-1]["record_id"]]
    period = {role: {"start": asked[k]["first"], "end": asked[k]["last"], "granularity": _granularity(asked[k])} for role, k in ends}
    source = {"current_rule": "default_snapshot", "relationship": "none"}.get(q["type"], "explicit_text")
    comparing = q["type"] == "comparison"
    b = {"evidence_version": EV.EVIDENCE_VERSION, "boundary": EV.BOUNDARY, "inputs": {"kind": "synthetic_case", "loader": LOADER_VERSION, "fingerprints": {"registry": registry.fingerprint, "scope_rules": scope.fingerprint}},
         "request": {"question": q["text"], "state": "retrieved" if segs else "undated", "refusal": None, "intent": TYPES[q["type"]], "intent_candidates": [TYPES[q["type"]]], "date_source": source,
                     "date_limits": (["current_after_snapshot"] if q["type"] == "current_rule" else []) + (["snapshot_gap"] if any(s["status"] == "snapshot_gap" for s in segs) else []),
                     "named_documents": [by[d]["number"] for d in q["names_circulars"]], "named_paragraphs": [], "wants_official_link": False, "institutions": who,
                     "endpoints": [{"role": r, "absent": None, "requested": p, "provenance": {"date_source": source}, "snapshot_bound": False, "detail": None} for r, p in period.items()],
                     "compare": {"anchor": "dates", "from_date": None, "to_date": None, "from_period": period["compare_from"], "to_period": period["compare_to"], "open_ended": False,
                                 "to_implied_present": False, "to_snapshot_bound": False, "to_requested_date": None} if comparing else None},
         "segments": [{k: v for k, v in s.items() if k != "period"} for s in segs], "cards": cards, "excluded_records": excluded, "relationship_records": relationship_records, "withdrawal_records": withdrawals,
         "relationships": dict(links.values()), "documents": documents, "limitations": [{"code": "graph_incomplete"}, {"code": "semantic_sufficiency_not_assessed"}]}
    b["sufficiency"] = SU.assess(b, None)
    return b, sources


_plain = lambda o: json.loads(json.dumps(o, ensure_ascii=False))


def build(case):
    """The r6 input of one case, or CaseError. An expectation has no way in: this is all the builder gets."""
    bad = _Problems()
    CASE(case, "", bad)
    bad.stop()
    case = _plain(case)
    by, asked = _consistency(case)
    scope, registry = DeclaredScope(case["circulars"]), Defects(case["circulars"])
    bundle, sources = _bundle(case, by, asked, scope, registry)
    bundle = _plain(bundle)
    gi, L, R = _plain(GI.build(bundle, registry)), _plain(SL.labels2(bundle)), _plain(RL.labels(bundle))
    N = RN.names(gi, {c["number"]: {"title": c["title"], "rbi_ref": c["reference"], "dept_ref": None, "issue_date": c["issued"]} for c in case["circulars"]})
    try:
        view = V4.render(gi, L, R, N)
        found = V4.check(view, gi, L, R, N) + EC.check_generation_input(gi, bundle, registry)
    except V.ModelViewError as e:
        found = [str(e)]
    given = [p["text"] for c in case["circulars"] for p in c["passages"]]
    found += ["a passage was lost or altered"] if not {e["text"] for e in gi["evidence"]} == set(given) else []
    if found:
        raise CaseError([{"code": "input_check_failed", "at": "", "why": str(x)} for x in found])
    return {"loader_version": LOADER_VERSION, "case_id": case["case_id"], "case_digest": digest(case), "generation_input": gi, "scope_labels": L, "relation_labels": R, "record_names": N, "view": view, "sources": sources,
            "report": {"scope_reader_differs": scope.differs, "note": "for the assessor; no part of the request. The declared statement is used"}}


# ---------------------------------------------------------------- files

def _pairs(ps):
    if len({k for k, _ in ps}) != len(ps):
        raise ValueError("a key stands twice")
    return dict(ps)


def read(path):
    try:
        return json.loads(Path(path).read_bytes().decode("utf-8"), object_pairs_hook=_pairs)
    except ValueError as e:
        raise CaseError([{"code": "not_json", "at": Path(path).name, "why": str(e)}])


def load(path):
    path = Path(path)
    case = read(path)
    if isinstance(case, dict) and path.name != f"{case.get('case_id')}.case.json":
        raise CaseError([{"code": "file_name_differs_from_the_case", "at": path.name, "why": f"the case is {case.get('case_id')!r}"}])
    return build(case)


def expectation_problems(exp, loaded):
    """Shape and ids of an expectation. Whether it is right is not looked at, and nothing of it is kept."""
    bad = _Problems()
    EXPECTATION(exp, "", bad)
    if bad:
        return list(bad)
    if exp["case_id"] != loaded["case_id"]:
        bad.add("file_name_differs_from_the_case", "case_id", f"it is for {exp['case_id']!r}")
    _duplicates([(x["id"], f"{f}[{i}]") for f in ("must", "must_not") for i, x in enumerate(exp[f])], "duplicate_id", bad)
    for f in ("must", "source_ambiguity"):
        for i, x in enumerate(exp[f]):
            for s in x["sources"]:
                if s not in loaded["sources"]:
                    bad.add("unknown_id", f"{f}[{i}].sources", f"the case has no passage or record {s!r}")
    for i, x in enumerate(exp["must"]):
        if x["kind"] == "fact" and not x["sources"]:
            bad.add("fact_without_a_source", f"must[{i}]", "a fact needs the passage or record that states it")
        if x["kind"] == "gap" and x["question_part"] is None:
            bad.add("gap_without_its_question_part", f"must[{i}]", "name the part of the question that stays open")
    for x in exp["primary"]:
        if x not in {m["id"] for m in exp["must"] + exp["must_not"]}:
            bad.add("unknown_id", "primary", f"no must or must_not has the id {x!r}")
    return list(bad)


def check_folder(folder):
    """[{file, code, at, why}] for every case and expectation of a folder."""
    out, folder = [], Path(folder)
    for f in sorted(folder.glob("*.case.json")):
        exp, loaded = folder / f.name.replace(".case.json", ".expected.json"), None
        try:
            loaded = load(f)
        except CaseError as e:
            out += [{"file": f.name, **p} for p in e.problems]
        if not exp.exists():
            out.append({"file": f.name, "code": "no_expectation", "at": "", "why": f"{exp.name} is missing"})
        elif loaded:
            try:
                out += [{"file": exp.name, **p} for p in expectation_problems(read(exp), loaded)]
            except CaseError as e:
                out += [{"file": exp.name, **p} for p in e.problems]
    return out + [{"file": f.name, "code": "no_case", "at": "", "why": "an expectation without its case"} for f in sorted(folder.glob("*.expected.json")) if not (folder / f.name.replace(".expected.json", ".case.json")).exists()]


def notes(folder):
    """Statements in which more may stand than the author declared. A reason to read them again, never a refusal."""
    out = []
    for f in sorted(Path(folder).glob("*.case.json")):
        try:
            out += [{"file": f.name, "at": x["circular"], "why": "please read this applicability statement again: does it say more, or something else, than you declared? If your declaration is right, leave it"}
                    for x in load(f)["report"]["scope_reader_differs"]]
        except CaseError:
            pass
    return out


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if len(a) != 2 or a[0] not in ("check", "notes") or not Path(a[1]).is_dir():
        print("usage: python -m src.generate.case_loader check <folder>")
        return 2
    if a[0] == "notes":                     # apart, so that the frozen reader's weak points do not steer an author's wording
        for x in notes(a[1]):
            print(f"{x['file']}: note at {x['at']}: {x['why']}")
        return 0
    bad, n = check_folder(a[1]), len(list(Path(a[1]).glob("*.case.json")))
    for p in bad:
        print(f"{p['file']}: {p['code']} at {p['at'] or 'the file'}: {p['why']}")
    print(f"{n} case(s), {len(bad)} problem(s)")
    return 1 if bad or not n else 0


if __name__ == "__main__":
    sys.exit(main())
