"""Quoted evidence for the whole question, not for its first part or period (`EXTRACT2_VERSION`, C112).

    r = select(ev, segments, told=..., forced=..., parts=...)   # {"extracts", "coverage", "not_quoted", "few_words", "left_out", "parts"}

**What was wrong.** `evidence_extract` (frozen) asked each passage for half of the words of the *whole* question. In a question about
two things every passage speaks of one of them, so the texts on one thing could all fail; the four places then went to the best
texts, whatever they were about; and a passage with too few words was named in the trace only.

**What is done.** The question is cut into parts at its own joints: comma, semicolon, "and", "or", "as well as". Each part, for each
piece of a period and each asked group, is one *cell*. A cell gets the supplied rule text that has most of the words of that part.
Parts are the outer loop and periods the inner one, so both sides of a comparison are served before the next part. Then, as far as
the bounds allow, follow the other side of a disagreement, passages that fit a cell equally well, and the choice of the frozen module.

| state of a cell | meaning |
|---|---|
| `quoted` | its best passage is quoted |
| `same_words_quoted` | its best passage has the words of a quoted passage of another circular |
| `not_quoted` | its best passage does not fit the bounds; it is named with its clause and length |
| `told_by_a_statement` | a checked statement of the answer speaks of it |
| `few_words` | rule text is supplied, but none of it has enough words of this part |
| `not_for_group` | the supplied rule text is stated for other groups |
| `no_text` | no rule text that may be quoted is supplied for this piece of the period |

What may be quoted at all, the kinds, the reasons and the text itself are those of the frozen module: only rule text that is valid for
the whole piece of the period, never background, ended or future text, character for character. **An extract is evidence, not an
answer**: `supports_an_answer` is always False.

**Limits.** Parts and relevance are shared words, nothing more. A cut in the wrong place costs a place, not a passage. A part that
uses other words than the circular ends as `few_words`, and the reader is told so. No text of the model is read here.
"""
import re

from src.generate import answer_build5 as AB5
from src.generate import claim_check4 as C4
from src.generate.model_view5 import RULE_ROLES, group_name
from src.retrieve.query_refs import extract_institutions

EXTRACT2_VERSION = "s8-evidence-extract-2"
MAX_EXTRACTS, MAX_CHARACTERS = 8, 10000
EX, AB, C2 = AB5.EX, AB5.AB, C4.C2
KINDS, MIN_SHARE = EX.KINDS, EX.MIN_SHARE
STATES = ("quoted", "same_words_quoted", "not_quoted", "told_by_a_statement", "few_words", "not_for_group", "no_text")
_JOINT = re.compile(r"\s*(?:[;?]|,(?=\s)|\b(?:and\s*/\s*or|and|or|as\s+well\s+as|along\s+with|together\s+with|plus)\b|(?<=[a-z])\s*/\s*(?=[a-z]))\s*", re.I)
# words that ask, and do not say about what
_ASKING = {C2._stem(w) for w in "compare compared comparing comparison differ differs differed difference differences change changed changes changing vary varied varies explain describe tell please know happen happened latest present".split()}
# of the words that every text shares, those that can still name a part: "... and the time limit", "... and how often to report"
_NAMING = set("""submit submits submitted lodge lodged file filed filing furnish send provide provided keep kept maintain maintained hold held report reported reach receive received deadline date dates time period periods monthly quarterly
 annually limit limits limited amount amounts value minimum maximum ceiling floor threshold calculate calculated calculation compute computed computation count counted include included includes start starts started begin ends ended effective often""".split())
_WORD = re.compile(r"[a-z]{4,}")


def _cut(question):
    """[(from, to)] of the pieces between the joints. A joint inside the name of an institution or its condition is found all the same: such a piece has no words."""
    out, at = [], 0
    for m in _JOINT.finditer(question):
        out.append((at, m.start()))
        at = m.end()
    return [(a, b) for a, b in [*out, (at, len(question))] if question[a:b].strip()]


def _who(ev):
    """The places in the question that say who is asked about: the groups, each with the condition that the question gives it."""
    q, out = ev.question, []
    for m in extract_institutions(q):
        out.append(tuple(m.span))
        for cond in {g["narrowed_by"] for lb in ev.labels.values() for g in lb["stated_categories"] if g["category"] == m.category.value and g["narrowed_by"] and ev.asks_with(g["category"], g["narrowed_by"])}:
            c = re.compile(r"\s+".join(map(re.escape, cond.split())), re.I).search(q, m.span[1])
            out += [c.span()] if c else []
    return out


def question_parts(ev):
    """[{"text", "words": {word: short form}, "hints": [word]}]: at least one. A piece that names nothing (a date, a group) is no part.
    A word that says who is asked about is left out in that place only: it can say what is asked about in another."""
    q, about = ev.question, {w: t for w, t in C2.terms(ev.question).items() if t not in _ASKING}
    who, out = _who(ev), []
    for a, b in _cut(q):
        low = "".join(" " if any(x <= i < y for x, y in who) else ch for i, ch in enumerate(q[a:b].lower(), a))
        words = {w: about[w] for w in _WORD.findall(low) if w in about}
        hints = [w for w in dict.fromkeys(_WORD.findall(low)) if w in _NAMING]
        if words or (hints and out):
            # how the part is called: without "how did ...", the dates and the verb after it
            at = [m.span() for m in _WORD.finditer(low) if m[0] in words or m[0] in hints]
            end = max(y for m in _WORD.finditer(low) for y in [m.end()] if m[0] in (words or hints))
            out.append({"text": q[a + at[0][0]:a + end], "words": words, "hints": hints})
    for i, p in enumerate(out):                       # "... guarantee and the time limit": the limit of what the part before it is about
        if not p["words"]:
            p["words"], p["about_the_part_before"] = dict(out[i - 1]["words"]), True
    same = lambda p: (tuple(p["words"].values()), tuple(p["hints"]))
    out = [p for i, p in enumerate(out) if same(p) not in [same(x) for x in out[:i]]]
    return out or [{"text": q.strip(), "words": EX.subject_words(ev), "hints": []}]


def _candidates(ev, segments):
    """(passages that may be quoted, [(source, segment, why not)]). One passage for each piece of a source, with all its periods."""
    words, figures, found, left = EX.subject_words(ev), EX.other_figures(ev), {}, []
    for n, e in enumerate(ev.gi["evidence"]):
        if e["segment_id"] not in segments:
            continue
        for s in e["sources"]:
            c = s["citation_id"]
            why = EX._excluded(ev, c, e["segment_id"])
            if why:
                left.append((c, e["segment_id"], why))
                continue
            rs = EX.reasons(ev, c, figures)
            kind = KINDS[2] if any(r["code"] == "known_defect" for r in rs) else KINDS[1] if rs else KINDS[0]
            own = " ".join(e["text"][slice(*p["text_span"])] for p in s["pieces"]) + " " + (s["clause_ref"] or "")
            for p in s["pieces"]:
                text = e["text"][slice(*p["text_span"])]
                old = found.get((s["document_id"], text))
                if old:
                    old["periods"] += [e["segment_id"]] * (e["segment_id"] not in old["periods"])
                    old["sources"] += [AB._source(ev, c)] * (c not in [x["id"] for x in old["sources"]])
                    old["_in"].setdefault(e["segment_id"], c)
                    continue
                found[s["document_id"], text] = {
                    "kind": kind, "text": text, "text_span": list(p["text_span"]), "piece_id": p["piece_id"], "card_id": e["card_id"], "characters": len(text), "sources": [AB._source(ev, c)], "periods": [e["segment_id"]],
                    "dates": {"valid_from": s["validity"]["valid_from"], "valid_until": s["validity"]["valid_until"], "start_established": not ev.start_unestablished(s),
                              "start_dates": s["start_dates"], "text_as_of": s["text_as_of"], "revised_in_place": s["mutable"] is not False},
                    "applicability": {"state": ev.labels[c]["state"], "statement": (ev.labels[c]["statement"] or {}).get("quote"),
                                      "asked_groups": [{"group": group_name(a), "outcome": ev.asked_outcome(c, a)["outcome"]} for a in ev.asked_groups]},
                    "reasons": rs, "warnings": [q["registry_id"] for q in ev.defects.get(c, [])], "supports_an_answer": False,
                    "relevance": {"question_words": list(words), "found": EX._shared(words, own), "means": EX.MEANS}, "chosen_for": [],
                    "_own": own, "_low": set(_WORD.findall(own.lower())), "_head": s["clause_ref"] or "", "_in": {e["segment_id"]: c}, "_n": n}
    return list(found.values()), left


def _enough(part, x):
    return bool(part["words"]) and len(EX._shared(part["words"], x["_own"])) >= MIN_SHARE * len(part["words"])


def _fit(ev, part, group, seg, x):
    return (group is not None and ev.asked_outcome(x["_in"][seg], group)["outcome"] != "match", -len(EX._shared(part["words"], x["_own"])), -len(EX._shared(part["words"], x["_head"])))


def _best(ev, part, group, seg, xs):
    """The passages that have enough words of a part, the best one first."""
    key = lambda x: (*_fit(ev, part, group, seg, x), -sum(h in x["_low"] for h in part["hints"]), -len(x["relevance"]["found"]), len(x["reasons"]), x["_n"])
    return sorted((x for x in xs if _enough(part, x)), key=key)


def _spoken_of(part, group, seg, told):
    return any(seg in t["segments"] and (group is None or not t["groups"] or group["category"] in t["groups"]) and part["words"]
               and len(EX._shared(part["words"], t["text"])) >= MIN_SHARE * len(part["words"]) for t in told)


def select(ev, segments, told=(), forced=(), parts=None, max_extracts=MAX_EXTRACTS, max_characters=MAX_CHARACTERS):
    """`told`: checked statements, [{"text", "segments", "groups", "cites"}]. `forced`: the pieces of a period in which a statement was rejected.
    There a passage is quoted although a statement rests on it. `parts`: only these parts (all by default)."""
    segments = [i for i in ev.segments if i in set(segments)]
    parts = question_parts(ev) if parts is None else parts
    xs, left = _candidates(ev, segments)
    used = {c for t in told for c in t["cites"]}
    out, size, cells, seen_cells = [], 0, [], set()

    def quote(x):
        """None: it is quoted now or was before; else why not."""
        nonlocal size
        if any(x is y for y in out):
            return None
        same = next((y for y in out if y["text"] == x["text"]), None)
        if same:
            return ("same_words_quoted", f"the same words are quoted from {same['sources'][0]['reference']}")
        if len(out) >= max_extracts:
            return ("not_quoted", f"no more than {max_extracts} passages are quoted")
        if size + x["characters"] > max_characters:
            return ("not_quoted", "it is too long to quote here")
        out.append(x)
        size += x["characters"]
        return None
    waiting = {}
    todo = [(i, p, g, seg) for i, p in enumerate(parts) for g in ev.asked_groups or [None] for seg in segments]
    # what no statement speaks of comes first
    for i, p, g, seg in sorted(todo, key=lambda t: _spoken_of(t[1], t[2], t[3], told)):
        here = [x for x in xs if seg in x["_in"]]
        fits = [x for x in here if g is None or ev.asked_outcome(x["_in"][seg], g)["outcome"] != "mismatch"]
        ranked = _best(ev, p, g, seg, fits)
        cell = {"part": i, "part_text": p["text"], "segment_id": seg, "group": group_name(g) if g else None, "state": None, "sources": [], "why": None, "characters": None}
        cells.append(cell)
        spoken = _spoken_of(p, g, seg, told)
        if spoken and (seg not in forced or not ranked):
            cell["state"] = "told_by_a_statement"
        elif ranked and seg not in forced and ranked[0]["_in"][seg] in used:
            cell["state"] = "told_by_a_statement"
        elif ranked:
            x = ranked[0]
            why = quote(x)
            cell.update(state=why[0] if why else "quoted", why=why and why[1], sources=[AB._source(ev, x["_in"][seg])], characters=x["characters"])
            if why is None:
                x["chosen_for"].append({"part": p["text"], "segment_id": seg, "group": cell["group"]})
                other = {d for r in x["reasons"] if r["code"] == "another_figure" for d in r["sources"][1:]}      # the other side of a disagreement
                waiting.update({id(y): y for y in fits if other & set(y["_in"].values())})
                waiting.update({id(y): y for y in ranked[1:] if _fit(ev, p, g, seg, y) == _fit(ev, p, g, seg, x)})        # words cannot choose between them
            else:
                waiting.setdefault(id(x), x)
        else:
            may = [c for c, sg, w in left if sg == seg and w == "stated for another group"]
            cell["state"] = "few_words" if fits else "not_for_group" if may or here else "no_text"
            cell["sources"] = [AB._source(ev, x["_in"][seg]) for x in fits] if fits else [AB._source(ev, c) for c in dict.fromkeys(may)]
    for x in list(waiting.values()):
        quote(x)
    # then what the frozen module would have shown
    whole = {(s["document_id"], x["text"]) for x in EX.select(ev, segments)["extracts"] for s in x["sources"]}
    for x in xs:
        if (x["sources"][0]["document_id"], x["text"]) in whole and not (set(x["_in"].values()) & used and not set(x["_in"]) & set(forced)):
            quote(x)
    for c in cells:                                              # quoted after all, by one of the two steps above
        if c["state"] == "not_quoted" and c["sources"][0]["id"] in [i for x in out for i in x["_in"].values()] and any(c["sources"][0]["id"] in x["_in"].values() and x["characters"] == c["characters"] for x in out):
            c.update(state="quoted", why=None)
    named, few = [], []
    for x in xs:
        if any(x is y for y in out) or (set(x["_in"].values()) & used and not set(x["_in"]) & set(forced)):
            continue
        row = {"sources": x["sources"], "characters": x["characters"], "kind": x["kind"], "periods": x["periods"]}
        if any(_enough(p, x) for p in parts) or len(x["relevance"]["found"]) >= MIN_SHARE * max(len(x["relevance"]["question_words"]), 1):
            why = next((c["why"] for c in cells if c["why"] and any(s["id"] in x["_in"].values() for s in c["sources"]) and c["characters"] == x["characters"]), None)
            named.append({**row, "why": why or "another passage has more words of this part of the question"})
        else:
            few.append({**row, "why": "it has few words of the question"})
    order = list(ev.sources)
    cells.sort(key=lambda c: (c["part"], [group_name(a) for a in ev.asked_groups].index(c["group"]) if c["group"] else 0, segments.index(c["segment_id"])))
    part_of = lambda x: min([c["part"] for c in cells if c["state"] == "quoted" and c["sources"][0]["id"] in x["_in"].values()], default=len(parts))
    out.sort(key=lambda x: (KINDS.index(x["kind"]), part_of(x), order.index(x["sources"][0]["id"])))
    seen, gone = set(), []
    for c, _, why in left:
        if (c, why) not in seen:
            seen.add((c, why))
            gone.append({"source": c, "why": why})
    public = [{k: v for k, v in x.items() if k[0] != "_"} for x in out]
    return {"extract_version": EXTRACT2_VERSION, "parts": [{**p, "words": list(p["words"])} for p in parts], "extracts": public, "coverage": cells, "not_quoted": named, "few_words": few, "left_out": gone,
            "bounds": {"max_extracts": max_extracts, "max_characters": max_characters, "used_characters": size}}
