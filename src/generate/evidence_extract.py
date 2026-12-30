"""S8-B: verbatim extracts of supplied passages, for when a generated answer gives no usable statement (`EXTRACT_VERSION`).

    r = select(Evidence2(...), segment_ids)    # {"extracts", "not_quoted", "left_out"}

An extract is evidence, not an answer: `supports_an_answer` is always False and `answer_build2` never raises a status
because of one. No text of the model is read here.

**Which passages.** Only those with a role for rule text; valid for the whole part of the period; not stated for another
group; and with at least half of the subject words of the question. Background, ended, future and undated texts, and a
text that was revised after the period, are left out, even if the input should offer them. The words shared with the
question decide the choice, never a retrieval score, and they do not show that a passage answers the question.

| kind | when |
|---|---|
| `rule_text_for_asked_group` | the circular is stated for the asked group, its start date is established, and nothing below holds |
| `reference` | scope not shown, start date not established, text of a named circular only, amendment not located, another supplied circular with another figure, or not a whole clause |
| `defective_text` | the source register names a defect in this passage |

**The text** is one unbroken stretch of the stored passage, character for character. Nothing is shortened or joined. A
passage that does not fit into the bounds is named in `not_quoted` with its clause and length.
"""
import re

from src.generate import claim_check as CC
from src.generate import claim_check2 as C2
from src.generate.answer_build import SCOPE_STATES, START, _source
from src.generate.model_view5 import RULE_ROLES, group_name
from src.retrieve.query_refs import extract_institutions

EXTRACT_VERSION = "s8-evidence-extract-1"
MAX_EXTRACTS, MAX_CHARACTERS, MIN_SHARE = 4, 6000, 0.5
KINDS = ("rule_text_for_asked_group", "reference", "defective_text")
MEANS = "shared words only; it does not show that the passage answers the question"


def subject_words(ev):
    """The words of the question that say what it is about, without the words for the institutions."""
    groups = {t for m in extract_institutions(ev.question) for t in C2.terms(m.raw)}
    # "banks that finance river ferries": the condition says who, not what
    groups |= {t for lb in ev.labels.values() for g in lb["stated_categories"] if g["narrowed_by"] and ev.asks_with(g["category"], g["narrowed_by"]) for t in C2.terms(g["narrowed_by"])}
    return {w: t for w, t in C2.terms(ev.question).items() if w not in groups}


def _shared(words, text):
    own = set(C2.terms(text).values())
    return [w for w, t in words.items() if C2._near(t, own, 5)]


def other_figures(ev):
    """{source: [(other source, own sentence, other sentence)]}: the same sentence with another figure, in one part of a period."""
    out, seen = {}, {}
    amounts = lambda x: {n for n in C2.quantities(x) if n[1]}     # a bare number may be the number of a paragraph
    for c, s in ev.sources.items():
        if s["role"] in RULE_ROLES:
            for x in C2.sentences(s["text"]):
                if len(x) >= 30 and CC._masked(x) != CC._flat(x).lower():
                    seen.setdefault((s["segment_id"], CC._masked(x)), []).append((c, x))
    for xs in seen.values():
        for c, x in xs:
            for d, y in xs:
                if d != c and amounts(x) != amounts(y) and ev.sources[c]["text"] != ev.sources[d]["text"]:
                    out.setdefault(c, []).append((d, x, y))
    return out


def _excluded(ev, c, seg):
    """Why a source must not be shown at all, or None."""
    s, v, p = ev.sources[c], ev.sources[c]["validity"], ev.segments[seg]
    if s["role"] not in RULE_ROLES:
        return "background text only" if s["role"] == "historical_context" else "not confirmed to be the named paragraph"
    if v["valid_from"] is None or v["valid_from"] > p["first"] or (v["valid_until"] is not None and v["valid_until"] <= p["last"]):
        return "not valid for the whole period"
    if s["mutable"] is not False and any(x > p["last"] for x in s["text_as_of"] or []):
        return "the text held is younger than the period"
    rs = [ev.asked_outcome(c, a)["outcome"] for a in ev.asked_groups]
    if rs and all(r == "mismatch" for r in rs):
        return "stated for another group"
    return None


def reasons(ev, c, figures):
    """What keeps a passage from being called rule text for the asked group. [{"code", "text", "sources"}]"""
    s, lb, out = ev.sources[c], ev.labels[c], []
    add = lambda code, text, *more: out.append({"code": code, "text": text, "sources": [c, *more]})
    if s["source_quality_warnings"] or c in ev.defects:
        add("known_defect", "The printed text has a known defect. Do not read its disputed words as the rule.")
    for d in dict.fromkeys(d for d, _, _ in figures.get(c, [])):
        add("another_figure", f"{_source(ev, d)['reference']} has the same sentence with another figure. Which one governs is not shown.", d)
    if not any(ev.asked_outcome(c, a)["outcome"] == "match" for a in ev.asked_groups):
        if lb["state"] in SCOPE_STATES:
            add("scope_not_shown", SCOPE_STATES[lb["state"]])
        elif ev.asked_groups:
            who = " and ".join(dict.fromkeys(group_name(g) + (f" ({g['narrowed_by']})" if g["narrowed_by"] else "") for g in lb["stated_categories"]))
            add("scope_not_shown", f"The circular is stated for {who}. It is not shown to cover {' or '.join(dict.fromkeys(group_name(a) for a in ev.asked_groups))} as asked.")
    if ev.start_unestablished(s):
        why = dict.fromkeys(START[u["start_date_state"]] for u in s["start_dates"] or [{"start_date_state": "unknown"}] if not u.get("established"))
        add("start_date_not_established", f"Its start date is not established: {'; '.join(why)}.")
    if s["role"] == "document_specific_evidence":
        add("named_circular_only", "It is the text of the circular named in the question. It is not shown to be a general rule.")
    if s["documented_amendments"]:
        add("amendment_not_located", "An amendment of this circular is recorded. Whether it changed this passage is not known.")
    ids = [u["unit_id"] for u in s["start_dates"] or []]
    if any(re.search(r"-\d+\.\d+$", i) for i in ids):
        add("not_a_whole_clause", "It is one part of a longer clause.")
    elif any("::para-" in i for i in ids):
        add("not_a_whole_clause", "The circular marks no clauses, so this may not be a whole provision.")
    return out


def select(ev, segments, max_extracts=MAX_EXTRACTS, max_characters=MAX_CHARACTERS):
    words, figures, found, left = subject_words(ev), other_figures(ev), {}, {}
    for e in ev.gi["evidence"]:
        if e["segment_id"] not in segments:
            continue
        for s in e["sources"]:
            c = s["citation_id"]
            why = _excluded(ev, c, e["segment_id"])
            body = [w for w in _shared(words, " ".join(e["text"][slice(*p["text_span"])] for p in s["pieces"]) + " " + (s["clause_ref"] or ""))]
            if why is None and (not words or len(body) < MIN_SHARE * len(words)):
                why = "too few words of the question"
            if why:
                left.setdefault((c, why), {"source": c, "why": why})
                continue
            rs = reasons(ev, c, figures)
            kind = KINDS[2] if any(r["code"] == "known_defect" for r in rs) else KINDS[1] if rs else KINDS[0]
            for p in s["pieces"]:
                text = e["text"][slice(*p["text_span"])]
                old = found.get((s["document_id"], text))
                if old:
                    old["periods"] += [e["segment_id"]] * (e["segment_id"] not in old["periods"])
                    old["sources"] += [_source(ev, c)] * (e["segment_id"] == old["_seg"])
                    continue
                found[s["document_id"], text] = {
                    "kind": kind, "text": text, "text_span": list(p["text_span"]), "piece_id": p["piece_id"], "card_id": e["card_id"], "characters": len(text), "sources": [_source(ev, c)], "periods": [e["segment_id"]],
                    "dates": {"valid_from": s["validity"]["valid_from"], "valid_until": s["validity"]["valid_until"], "start_established": not ev.start_unestablished(s),
                              "start_dates": s["start_dates"], "text_as_of": s["text_as_of"], "revised_in_place": s["mutable"] is not False},
                    "applicability": {"state": ev.labels[c]["state"], "statement": (ev.labels[c]["statement"] or {}).get("quote"),
                                      "asked_groups": [{"group": group_name(a), "outcome": ev.asked_outcome(c, a)["outcome"]} for a in ev.asked_groups]},
                    "reasons": rs, "warnings": [q["registry_id"] for q in ev.defects.get(c, [])], "supports_an_answer": False,
                    "relevance": {"question_words": list(words), "found": body, "means": MEANS}, "_seg": e["segment_id"], "_head": len(_shared(words, s["clause_ref"] or ""))}
    # most of the question's words first, then those in the heading, then the fewer doubts; the order of the input decides the rest
    xs = sorted(found.values(), key=lambda x: (-len(x["relevance"]["found"]), -x["_head"], len(x["reasons"])))
    best = max((x["_head"] for x in xs), default=0)
    out, named, size, texts = [], [], 0, {}
    for x in xs:
        x.pop("_seg")
        why = "a passage whose heading has the words of the question is quoted instead" if best * 2 >= max(len(words), 1) and not x["_head"] else \
            f"the same words are quoted from {texts[x['text']]}" if x["text"] in texts else \
            "it is too long to quote here" if size + x["characters"] > max_characters else "no more than " + str(max_extracts) + " passages are quoted" if len(out) == max_extracts else None
        x.pop("_head")
        if why:
            named.append({"sources": x["sources"], "characters": x["characters"], "why": why, "kind": x["kind"]})
        else:
            out.append(x)
            size += x["characters"]
            texts[x["text"]] = x["sources"][0]["reference"]
    order = list(ev.sources)
    return {"extracts": sorted(out, key=lambda x: (KINDS.index(x["kind"]), order.index(x["sources"][0]["id"]))), "not_quoted": named, "left_out": list(left.values())}
