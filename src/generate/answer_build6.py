"""S8-C: revision 6 of the answer construction (`BUILD6_VERSION`): r7.3, with quoted evidence for the whole question (C112) and what the
status layer knows about the passages (C91, C92).

    a = build(Evidence2(gi, labels, relations, names), model_output, done_reason, layer=status_layer)
    text = render_text(a)

`answer_build5` (frozen) builds the answer. Its claims, gaps, limits, conflicts, status and status reasons are not touched here. New:

| field | from | written by |
|---|---|---|
| `extracts`, `not_quoted` | `evidence_extract2`, in place of the first extract module | the source |
| `question_parts`, `coverage` | the same: one state for each part of the question, piece of a period and asked group | the program |
| `temporary_provisions` | the register of temporary provisions: last day, who states it, extensions | the program |
| `drafts` | the register of drafts: that a draft exists, with the source's words. Never its rule text | the program |
| `scope_context` | the reviewed scope notes of passages that are used or quoted. A note establishes no scope | the program |

**When evidence is quoted.** As in r7.3: a period or group without a usable statement, a rejected statement, a failed output. One case
is new: the output itself names an open part, and supplied rule text has the words of that part. It is still no answer: **an extract
or a note never raises or lowers the status**.

`sentences(a)` lists every text a reader sees with its origin: `model`, `program` or `source`.
"""
from types import SimpleNamespace

from src.generate import answer_build5 as AB51
from src.generate import claim_check4 as C4
from src.generate import evidence_extract2 as EX2
from src.generate import open_parts as OP
from src.generate.claim_check3 import revised

BUILD6_VERSION = "s8-answer-6"
CONTRACT = C4.CONTRACT


def _asked_for(ev, segments, *a, **k):
    """Stands in the place of the first extract module: it keeps the periods for which the frozen construction wants a quotation."""
    return {"extracts": [], "not_quoted": [], "left_out": [{"wanted": list(segments)}]}


_AB5 = revised(AB51)                              # an instance of its own: the replaced name must not reach r7.3
_AB2, AB = _AB5.AB2, _AB5.AB
_AB2.EX = SimpleNamespace(**{**vars(_AB2.EX), "select": _asked_for})
day, span = AB.day, AB.span
HEAD_OF, KINDS = _AB2.HEAD_OF, _AB2.EX.KINDS
SHARED = "It was chosen by shared words, which do not show that it answers the question."


# ---------------------------------------------------------------- the quoted evidence

def _when(ev, segs):
    """Words for pieces of the asked periods: the whole period, or the days of it."""
    out = []
    for words, ss in AB._periods(ev).values():
        mine = [i for i in ss if i in segs]
        if mine:
            out.append(words if set(mine) == set(ss) else f"{', '.join(span(ev.segments[i]['first'], ev.segments[i]['last']) for i in mine)} (part of {words})")
    return out


def _names_what_is_missing(ev, x):
    """The circulars that a quoted passage names and whose text of that time is recorded as not supplied."""
    gone = {r["document_id"]: r for r in ev.gi["records"] if r.get("role") in AB.MISSING and r["segment_id"] in x["periods"]}
    name = AB._Names(ev)
    say = lambda role: AB.MISSING[role].replace("their", "its").replace("they start", "it starts")
    return [{"document_id": d, "record_id": gone[d]["record_id"], "text": f"It names {name(d)}, which is not supplied: {say(gone[d]['role'])}."}
            for d in dict.fromkeys(d for _, d in ev.named(x["text"])) if d in gone and d not in {s["document_id"] for s in x["sources"]}]


def _evidence_part(ev, a):
    items = a["trace"]["items"]
    asked = a["trace"].pop("passages_left_out")
    wanted = {i for x in asked for i in x["wanted"]}
    asks = not a["cells"]                                  # a question about records; its answer is in the records
    failed = a["status"] == "output_failed"
    shown = [r for r in items if r["field"] == "claims" and r["shown"]]
    told = [{"text": r["text"], "segments": AB._segments_of(ev, r), "groups": r["groups"], "cites": r["cites"]} for r in shown]
    forced = set() if asks else set(ev.segments) if failed else {i for r in items if r["field"] == "claims" and r["outcome"] == "violation" for i in r["periods"] or ev.segments}
    parts = EX2.question_parts(ev)
    none = {"extracts": [], "coverage": [], "not_quoted": [], "few_words": [], "left_out": [], "bounds": None}
    got = EX2.select(ev, wanted, told, forced, parts) if wanted else none
    if not wanted and not asks:
        named = [EX2.C2.terms(r["text"]) for r in items if r["field"] == "not_answered" and r.get("coverage") in (OP.OPEN, OP.NOT_DETERMINED)]
        open_ = [p for p in parts if any(t and len(EX2.EX._shared(p["words"], " ".join(t))) >= EX2.MIN_SHARE * min(len(t), len(p["words"])) for t in named)]
        got = EX2.select(ev, ev.segments, told, (), open_) if open_ else none
    for x in got["extracts"]:
        x["names_texts_not_supplied"] = _names_what_is_missing(ev, x)
        x["periods"] = _when(ev, x["periods"])
        x["chosen_for"] = [{"part": c["part"], "period": " and ".join(_when(ev, [c["segment_id"]])), "group": c["group"]} for c in x["chosen_for"]]
    for x in got["not_quoted"] + got["few_words"]:
        x["periods"] = _when(ev, x["periods"])
    for c in got["coverage"]:
        c["period"] = " and ".join(_when(ev, [c["segment_id"]]))
    a.update(extract_version=EX2.EXTRACT2_VERSION, extracts=got["extracts"], not_quoted=got["not_quoted"], few_words=got["few_words"], coverage=got["coverage"], question_parts=[p["text"] for p in parts])
    a["trace"].update(passages_left_out=got["left_out"], quotation_wanted_for=sorted(wanted), quotation_bounds=got["bounds"])


def _coverage_lines(a):
    """What a reader is told about the parts without a quotation. Nothing here is a finding about the circulars."""
    many = len(a["question_parts"]) > 1
    out = {}
    for c in a["coverage"]:
        if c["state"] in ("quoted", "told_by_a_statement"):
            continue
        s = c["sources"][:4]
        ref = "; ".join(x["reference"] + (f", \"{x['clause']}\"" if x["clause"] else "") for x in s) + (f" and {len(c['sources']) - 4} more" if len(c["sources"]) > 4 else "")
        what = {"same_words_quoted": f"{ref}: {c['why']}.", "not_quoted": f"{ref} ({c['characters'] or 0:,} characters) has most of its words, but {c['why']}.",
                "few_words": f"rule text is supplied, but no passage has enough of its words to be chosen. Supplied: {ref}. This does not show that the circulars are silent.",
                "not_for_group": "the supplied rule text is stated for others" + (f" than {c['group']}" if c["group"] else "") + ".", "no_text": "no rule text that can be quoted is supplied."}[c["state"]]
        head = (f"\"{c['part_text']}\", " if many else "") + c["period"] + (f", {c['group']}" if c["group"] and len({x["group"] for x in a["coverage"]}) > 1 else "")
        out.setdefault((what, tuple(x["id"] for x in s)), ([], s))[0].append(head)
    return [{"text": f"{'; '.join(dict.fromkeys(heads))}: {what}", "sources": s} for (what, _), (heads, s) in out.items()]


# ---------------------------------------------------------------- what the status layer adds

def _shown_sources(a):
    return list({s["id"]: s for p in [*a["points"], *a["points_to_confirm"], *a["conflicts"], *a["extracts"], *a["disputed_sources"]] for s in p["sources"]}.values())


def _status_part(ev, a, layer):
    T, here = _AB2.Told(ev), {s["id"] for s in _shown_sources(a)}
    a.update(temporary_provisions=[], drafts=[], scope_context=[], status_layer=None)
    if layer is None:
        return
    a["status_layer"] = layer["status_layer_version"]
    for x in layer["temporary"]:
        ids = [c for c in x["citation_ids"] if c in here]
        if x["citation_ids"] and not ids or not x["citation_ids"] and not x["bears_on_the_question"]:
            continue
        a["temporary_provisions"].append({**{k: x[k] for k in ("row_id", "state", "commencement", "last_day", "date_basis", "end_stated_in", "extensions", "evidence", "text")},
                                          "sources": [T.source(c) for c in ids or x["record_ids"][:1]], "support": ids or x["record_ids"]})
    a["drafts"] = [{**x, "sources": []} for x in layer["drafts"] if x["bears_on_the_question"]]
    for x in layer["scope_notes"]:
        ids = [c for c in x["citation_ids"] if c in here]
        if ids:
            a["scope_context"].append({"document_id": x["document_id"], "kind": x["kind"], "text": x["text"], "quotes": x["quotes"], "establishes_scope": False, "sources": [T.source(c) for c in ids], "support": ids})


def build(ev, output, done_reason, contract=CONTRACT, layer=None):
    """`layer`: `status_layer.build(...)` of the same bundle, or None (then nothing is said about drafts, ends or scope notes)."""
    a = _AB5.build(ev, output, done_reason, contract)
    a["answer_version"] = BUILD6_VERSION
    _evidence_part(ev, a)
    _status_part(ev, a, layer)
    return a


# ---------------------------------------------------------------- for the reader

def render_text(a):
    """What a reader sees. The parts and their order are those of r7.3; without the new parts the text is the same."""
    refs, out = {}, [AB.HEADS[a["status"]]]

    def mark(sources):
        ms = [refs.setdefault((s["reference"], s["clause"]), (len(refs) + 1, s))[0] for s in sources]
        return " " + "".join(f"[{n}]" for n in dict.fromkeys(ms)) if ms else ""

    def part(head, lines):
        if lines:
            out.extend(["", head, *lines])
    out += [a["refusal"]["text"]] if a["refusal"] else []
    part("From the records:", [f"- {f['text']}{mark(f['sources'])}" for f in a["record_facts"]])
    part("What the sources state:", [f"- {p['text']}{mark(p['sources'])}" for p in a["points"]])
    part("Only with these conditions:", [ln for p in a["points_to_confirm"] for ln in [f"- {p['text']}{mark(p['sources'])}", *(f"  Condition: {c}" for c in p["conditions"])]])
    part("Temporary provisions:", [f"- {x['text']}{mark(x['sources'])}" for x in a["temporary_provisions"]])
    part("The sources disagree:", [f"- {c['text']}{mark(c['sources'])}" for c in a["conflicts"]])
    lines = []
    for d in a["disputed_sources"]:
        lines.append(f"- {d['text']} This is not settled, and nothing here corrects it.{mark(d['sources'])}")
        lines += [f"  {'Disputed words, not a rule' if e['disputed'] else 'Compare circular ' + str(e['document_id'])}: \"{e['quote']}\"" for e in d["printed"]]
    part("A supplied text has a known defect:", lines)
    many = len(a["question_parts"]) > 1
    for kind in KINDS:
        lines = []
        for x in (x for x in a["extracts"] if x["kind"] == kind):
            s, d = x["sources"][0], x["dates"]
            start = next((u["effective_from"] for u in d["start_dates"] or [] if u.get("established")), None)
            facts = [f"Supplied for {' and '.join(x['periods'])}." if x["periods"] else "", f"Start date {day(start)}, established." if d["start_established"] and start else "",
                     f"Used here only for dates before {day(d['valid_until'])}." if d["valid_until"] else "", f"The text is that of {', '.join(day(t) for t in d['text_as_of'] or [])}." if d["revised_in_place"] and d["text_as_of"] else ""]
            lines += [f"- {s['reference']}" + (f", \"{s['clause']}\"" if s["clause"] else "") + f".{mark(x['sources'])} " + " ".join(filter(None, facts)), *(f"  Open: {r['text']}" for r in x["reasons"] if r["code"] != "known_defect"), *(f"  Open: {r['text']}" for r in x["names_texts_not_supplied"])]
            lines += [f"  Part of the question: {'; '.join(dict.fromkeys(chr(34) + c['part'] + chr(34) for c in x['chosen_for']))}. {SHARED}"] if many and x["chosen_for"] else []
            lines.append(f"  Text: \"{x['text']}\"")
        part(HEAD_OF[kind], lines)
    part("Parts of the question without a quotation:", [f"- {x['text']}{mark(x['sources'])}" for x in _coverage_lines(a)])
    nq = [*a["not_quoted"], *a["few_words"]]
    part("Also supplied, not quoted:", [f"- {x['sources'][0]['reference']}" + (f", \"{x['sources'][0]['clause']}\"" if x["sources"][0]["clause"] else "") + f" ({x['characters']:,} characters): {x['why']}.{mark([{**x['sources'][0], 'scope_statement': None}])}" for x in nq[:5]]
         + ([f"- {len(nq) - 5} more passage{'s' if len(nq) > 6 else ''}."] if len(nq) > 5 else []))
    part("Not answered:", [f"- {x['text']}" for x in a["not_answered"]])
    part("Left open by the generated answer. This does not show that the sources are silent:", [f"- {x}" for x in a["left_open_by_the_output"]])
    part("Drafts, not rules:", [f"- {x['text']}" for x in a["drafts"]])
    part("Whom these circulars address. This does not settle whom the rule covers:", [f"- {x['text']}{mark(x['sources'])}" for x in a["scope_context"]])
    W = _AB2.WITHHELD
    lines = [f"- {x['text']}{mark(x['sources'])}" for x in a["limitations"]]
    lines += [f"- {n} generated statement{'s were' if n > 1 else ' was'} {W[k] if n == 1 else W[k].replace('it held', 'they held').replace('because it did', 'because they did').replace('settle it', 'settle them').replace('its form', 'their form')}"
              for k, n in a["withheld"].items()]
    lines.append("- Whether every part of the question is answered was not checked." if a["completeness"] == "not_established" else "- Other parts of the question may be open too. That was not checked.")
    lines.append("- The statements were compared with their sources by simple checks only. Read the sources before relying on them. This is a research project, not legal or financial advice.")
    part("Limits:", lines)
    part("Sources:", [f"[{n}] {s['reference']}" + (f", \"{s['clause']}\"" if s["clause"] else "") + (f", issued {day(s['issued'])}" if s["issued"] else "")
                      + (f". Whom it covers, in its own words: \"{s['scope_statement']}\"" if s["scope_statement"] else "") for n, s in refs.values()])
    return "\n".join(out)


def sentences(a):
    """Every text that the answer shows: who wrote it and what it rests on."""
    def row(part, text, by, sources=(), support=()):
        return {"part": part, "text": text, "written_by": by, "sources": [{k: s.get(k) for k in ("kind", "id", "document_id", "reference", "clause")} for s in sources], "support": list(support)}
    out = [row("refusal", a["refusal"]["text"], "program", support=[a["refusal"]["code"]])] if a["refusal"] else []
    out += [row("claim", p["text"], "model", p["sources"]) for p in a["points"] + a["points_to_confirm"]]
    out += [row("condition", c, "program", p["sources"]) for p in a["points_to_confirm"] for c in p["conditions"]]
    out += [row("record_fact", f["text"], "program", f["sources"]) for f in a["record_facts"]]
    out += [row("conflict", c["text"], "program" if c["basis"] == "evidence" else "model", c["sources"]) for c in a["conflicts"]]
    out += [row("known_defect", d["text"], "program", d["sources"], [d["registry_id"]]) for d in a["disputed_sources"]]
    out += [row("temporary_provision", x["text"], "program", x["sources"], [x["row_id"]]) for x in a["temporary_provisions"]]
    out += [row("draft", x["text"], "program", support=[x["registry_id"], *x["record_ids"]]) for x in a["drafts"]]
    out += [row("scope_context", x["text"], "program", x["sources"]) for x in a["scope_context"]]
    out += [row("extract", x["text"], "source", x["sources"]) for x in a["extracts"]]
    out += [row("open_point_of_an_extract", r["text"], "program", x["sources"], [r.get("record_id") or r["code"]]) for x in a["extracts"] for r in [*x["reasons"], *x["names_texts_not_supplied"]] if r.get("code") != "known_defect"]
    out += [row("coverage", x["text"], "program", x["sources"], ["the parts of the question"]) for x in _coverage_lines(a)]
    out += [row("not_quoted", f"{x['sources'][0]['reference']}: {x['why']}.", "program", x["sources"]) for x in [*a["not_quoted"], *a["few_words"]]]
    out += [row("gap", x["text"], "program", support=x["support"]) for x in a["not_answered"]]
    out += [row("limitation", x["text"], "program", x["sources"], x["support"]) for x in a["limitations"]]
    return out + [row("open_part_named_by_the_output", x, "model") for x in a["left_open_by_the_output"]]
