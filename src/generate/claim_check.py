"""S8-B: a provisional check of what a model wrote, against the authoritative evidence (`CLAIM_CHECK_VERSION`).

    ev = Evidence(gi, scope_labels2, relation_labels, record_names)
    ans, problems = read_output(text, done_reason)      # ans is None when anything is wrong: no repair, no prefix
    items = check_answer(ev, ans)                       # one result for every text the model wrote

| outcome | meaning |
|---|---|
| `violation` | the text contradicts the evidence, or cites something that cannot carry it. It is withheld |
| `consistent` | no check found a contradiction. **Not** a finding that the source supports the sentence |
| `unresolved` | something that the evidence leaves open decides it. It may be shown only with that condition |

**What it is not.** It compares numbers, dates, groups, circulars and a closed list of words. It does not read for
meaning: `semantic_support` is always `not_assessed`. A sentence that uses a right number for a wrong subject, or
leaves out a condition that it does not know, passes. Paraphrases outside the word lists are not seen.

| check | violation | unresolved |
|---|---|---|
| `citation` | no source, or an id that is not offered; a figure in a note, which has no source | |
| `role` | a rule taken from a record; background text given as the rule on the asked date | background text, or a named circular's own text |
| `period` | a date that the cited text was not used for | |
| `atomic` | | facts of two periods or two texts in one claim |
| `institution` | a group that the statement does not cover, or that is wider than it | the group is not named, only partly covered, or the circular does not say |
| `number` | not in the cited passage or record | |
| `bound` | "at most" where the source has "at least", or the reverse | |
| `date` | not in the evidence; an assumed or unknown date given as fact | |
| `in_force` | any statement that a rule is or was in force | |
| `withdrawal` | no withdrawal record for that circular | |
| `replacement` | no record that states it; the wrong direction; a consolidation | the circulars cannot be told from the sentence |
| `record` | a relationship of another type, or of other circulars than the cited record's | the pair is not identified |
| `absence` | "no circular replaced it", "there is no penalty" as fact | "is not stated" as a claim |
| `denial` | an established date or direction called unknown | |
| `consequence` | a penalty or cancellation that the cited text does not mention | |
| `defect` | | the cited provision has a known defect |
| `edition` | | another eligible text gives another figure in the same sentence |
| `cut` | the text was closed by the length bound | |
| `wording` | ids and codes of this program | most content words are not in the source |

The qualifications a model writes are never used as evidence: they are checked like every other text.
"""
import json
import re

from src.generate import scope as SC
from src.generate.model_view4 import can_cite
from src.generate.relation_label import _squeeze
from src.retrieve.query_refs import extract_institutions

CLAIM_CHECK_VERSION = "s8-claim-check-1"
B = BOUNDS = {"claims": 8, "claim_text": 240, "cites": 3, "conflicts": 2, "conflict_text": 200, "conflict_cites": 4, "not_answered": 3, "limits": 2, "note_text": 140}
FIELDS = ("claims", "conflicts", "limits", "not_answered")

# ---------------------------------------------------------------- reading


def _pairs(ps):
    if len({k for k, _ in ps}) != len(ps):
        raise ValueError("a key appears twice")
    return dict(ps)


def read_output(text, done_reason):
    """(answer, []) for a complete answer that fits the contract; else (None, problems). Nothing is repaired."""
    if done_reason != "stop":
        return None, [f"the output did not end by itself ({done_reason})"]
    try:
        a = json.loads(text, object_pairs_hook=_pairs)
    except (ValueError, TypeError) as e:
        return None, [f"not one complete JSON object: {e}"]
    bad = []
    if not isinstance(a, dict) or set(a) != set(FIELDS) or not all(isinstance(v, list) for v in a.values()):
        return None, ["the fields are not exactly " + ", ".join(FIELDS)]
    words = lambda s, n: isinstance(s, str) and s.strip() != "" and len(s) <= n
    for f, n, size, low, high in (("claims", B["claims"], B["claim_text"], 1, B["cites"]), ("conflicts", B["conflicts"], B["conflict_text"], 1, B["conflict_cites"])):
        bad += [f"more than {n} {f}"] if len(a[f]) > n else []
        for i, c in enumerate(a[f]):
            if not (isinstance(c, dict) and set(c) == {"cites", "text"} and words(c["text"], size) and isinstance(c["cites"], list) and low <= len(c["cites"]) <= high
                    and all(isinstance(x, str) for x in c["cites"])):
                bad.append(f"{f}[{i}] does not fit the contract")
    for f in ("limits", "not_answered"):
        bad += [f"more than {B[f]} {f}"] if len(a[f]) > B[f] else []
        bad += [f"{f}[{i}] does not fit the contract" for i, s in enumerate(a[f]) if not words(s, B["note_text"])]
    return (None, bad) if bad else (a, [])


# ---------------------------------------------------------------- numbers and dates in a text

MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}
_MON = r"(?:jan(?:uary)?|feb(?:ruary|raury)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_DATES = [(re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})\b"), False),
          (re.compile(r"\b(?P<d>\d{1,2})\.(?P<m>\d{2})\.(?P<y>\d{4})\b"), False),
          (re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<m>{_MON})\.?,?\s+(?P<y>\d{{4}})\b", re.I), True),
          (re.compile(rf"\b(?P<m>{_MON})\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s*(?P<y>\d{{4}})\b", re.I), True),
          (re.compile(rf"\b(?P<m>{_MON})\.?,?\s+(?P<y>\d{{4}})\b", re.I), True),
          (re.compile(r"(?<![\d/.,-])(?P<y>(?:19|20)\d{2})(?![\d/,-]|\.\d)"), False)]
_REF = re.compile(r"\b[A-Z]{2,}(?:\s?\([A-Z]+\))?[A-Za-z.()\s]{0,24}?[/.]?\s?(?:No\.?\s?)?[\w().-]*(?:/[\w().-]+)+|\bSYN/\d{4}/\d+\b")
_LABEL = re.compile(r"\b(?:paragraphs?|paras?|clauses?|chapters?|sections?|items?|directions?\s+no\.?|circulars?|documents?|notification|footnotes?|annex(?:ure)?|part|no\.)\s*\(?\d+[\w.()]*", re.I)
_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_WORDS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100})
_UNIT = r"(?P<u>per\s?cent(?:age)?|percent|%|crores?|lakhs?|days?|months?|years?|times|quarters?|weeks?|hours?)"
_NUM = re.compile(r"(?<![\w/])(?P<n>\d[\d,]*(?:\.\d+)?)(?:\s*[-–]?\s*" + _UNIT + r")?", re.I)
_WNUM = re.compile(r"\b(?P<n>" + "|".join(_WORDS) + r")\s+" + _UNIT, re.I)


def dates(text):
    """[((year, month, day), span)], the most exact reading of each place."""
    out, taken = [], []
    for rx, named in _DATES:
        for m in rx.finditer(text):
            if any(a < m.end() and m.start() < b for a, b in taken):
                continue
            g = m.groupdict()
            mon = (MONTHS[next(k for k in MONTHS if k.startswith(g["m"][:3].lower()))] if named else int(g["m"])) if g.get("m") else None
            taken.append(m.span())
            out.append(((int(g["y"]), mon, int(g["d"]) if g.get("d") else None), m.span()))
    return sorted(out, key=lambda x: x[1])


def _iso(s):
    y, m, d = s.split("-")
    return int(y), int(m), int(d)


def _fits(a, b):
    """Do two dates, either of them partial, name the same time?"""
    return all(x is None or y is None or x == y for x, y in zip(a, b))


def _range(d):
    y, m, k = d
    return f"{y:04}-{m or 1:02}-{k or 1:02}", f"{y:04}-{m or 12:02}-{k or 31:02}"


def _unit(u):
    u = (u or "").lower().replace(" ", "")
    return "%" if u in ("percent", "%", "percentage") else u.rstrip("s") if u else None


def numbers(text):
    """{(value, unit)} without dates, references and labels of clauses. Money in crore and lakh is one unit."""
    for rx in (_REF, _LABEL):
        text = rx.sub(lambda m: " " * len(m[0]), text)
    for _, (a, b) in dates(text):
        text = text[:a] + " " * (b - a) + text[b:]
    out = set()
    for m in [*_NUM.finditer(text), *_WNUM.finditer(text)]:
        raw = m["n"].lower()
        v, u = float(_WORDS[raw]) if raw in _WORDS else float(raw.replace(",", "").rstrip(".") or 0), _unit(m["u"])
        if u in ("crore", "lakh"):
            v, u = round(v * (1e7 if u == "crore" else 1e5)), "money"
        out.add((v, u))
    return out


def _has(n, pool):
    """The value with the same unit, or with no unit on one side ("20% ... 20 per cent"; "a ratio of 1.5")."""
    return any(n[0] == v and (n[1] == u or n[1] is None or u is None) for v, u in pool)


# ---------------------------------------------------------------- word lists

_NO = re.compile(r"\b(?:not|no|none|never|without|neither|nor|cannot|whether|unclear|unknown|unsure|uncertain|if)\b|n['’]t\b", re.I)
_OPEN_AFTER = re.compile(r"[^.;,]{0,60}?\b(?:not|un)\s?-?(?:established|known|shown|stated|confirmed|clear|specified|certain|recorded|supported|verified|identified)\b", re.I)
_FORCE = re.compile(r"\b(?:in\s+force|legally\s+(?:valid|binding|effective)|(?:still|currently|presently)\s+(?:valid|applies|applicable|applicable|binding|effective)|remains?\s+(?:valid|applicable|effective|binding)|in\s+effect)\b", re.I)
_STARTS = re.compile(r"\b(?:came?|comes?|coming|enter(?:s|ed)?|brought|put)\s+into\s+$", re.I)
_BEGIN = re.compile(r"\b(?:effective|took\s+effect|takes?\s+effect|with\s+effect|came?\s+into|comes?\s+into|start(?:s|ed|ing)?|has\s+applied|commenc\w*)\b|\b(?:from|since)\s+(?:about\s+)?$", re.I)
_ASSUMED = re.compile(r"\bassum\w+|\bnot\s+established\b|\bpresum\w+", re.I)
_WITHDRAWN = re.compile(r"\b(?:withdraw\w*|withdrew|repeal\w*|rescind\w*|revok\w*|no\s+longer\s+(?:valid|applicable|applies|in\s+force))\b", re.I)
_REPLACE = re.compile(r"\b(?:supersed\w*|supersess\w*|replac\w*|took\s+the\s+place|substitut\w*)\b", re.I)
_KINDS = (("consolidation", re.compile(r"\bconsolidat\w*", re.I)), ("amendment", re.compile(r"\bamend\w*", re.I)))
_HEDGE = re.compile(r"\b(?:record|evidence|supplied|shown?|shows|establish\w*|stated?|states|specif\w*|mention\w*|name[sd]?|text|source|provided|given|found|whether|which|identif\w*)\b", re.I)
_NOTHING_STATED = re.compile(r"\bno\b[^.;,]{0,60}?\b(?:is|are|was|were)\s+(?:\w+ly\s+)?(?:established|identified|stated|shown|named|recorded)\b", re.I)
_ASKING = re.compile(r"^\s*(?:which|what|whether|when|how)\b", re.I)
_CONSEQUENCE = re.compile(r"\b(?:penal\w*|fines?|fined|imprison\w*|prosecut\w*|cancel\w*|punish\w*|forfeit\w*|debar\w*)\b", re.I)
_NONE_OF = re.compile(r"\b(?:there\s+(?:is|are|was|were)\s+no|no|none|nobody|never)\b(?P<x>[^.;]{0,80})", re.I)
_UNKNOWN = r"(?:not\s+(?:been\s+)?(?:\w+ly\s+)?(?:established|known|confirmed|shown|specified|stated|clear|verified|given)|unknown|unclear|uncertain|unverified)"
_DATE_UNKNOWN = re.compile(rf"\b(?:dates?|start|commencement|timing|when)\b[^.;]{{0,80}}?\b{_UNKNOWN}\b|\b{_UNKNOWN}\b[^.;]{{0,30}}\b(?:dates?|when)\b", re.I)
_ORDER_UNKNOWN = re.compile(rf"\b{_UNKNOWN}\b[^.;]{{0,110}}\b(?:came\s+first|order|earlier|later|direction)\b|\b(?:order|direction|came\s+first)\b[^.;]{{0,110}}\b{_UNKNOWN}\b", re.I)
_REPLACEMENT_UNKNOWN = re.compile(rf"(?<!date of the )(?<!date of this )(?<!date of )\breplacement\b[^.;]{{0,30}}\b{_UNKNOWN}\b", re.I)
_LOW = re.compile(r"\b(?:at\s+least|(?:not|no)\s+(?:\w+\s+){0,3}?(?:less|lower|fewer)\s+than|(?:a\s+)?minimum|or\s+(?:more|above)|not\s+(?:be\s+)?below)\b", re.I)
_HIGH = re.compile(r"\b(?:at\s+most|(?:not|no)\s+(?:\w+\s+){0,6}?(?:more|higher|greater|longer)\s+than|(?:a\s+)?maximum|(?:not|never|no)\s+(?:\w+\s+){0,2}?exceed\w*|up\s+to|ceiling|cap(?:ped)?|(?:not|no)\s+(?:be\s+)?above|within)\b", re.I)
_PROGRAM = re.compile(r"\b[A-Za-z]+_\w+\b|\b[ERWXPS]\d+(?:\.\d+)?(?::\w+)?\b|\b(?:as_of|compare_from|compare_to)\b|\b\w+::\w+|\bcorpus\b|\bcard\b|\[\d+\]", re.I)
_OBLIGED = re.compile(r"\b(?:must|shall|should|(?:is|are|was|were)\s+(?:required|obliged)|ha(?:ve|s|d)\s+to|need(?:s|ed)?|(?:may|could)\s+not|cannot)\b", re.I)
_OBJECT = re.compile(r"\b(?:exposures?|loans?|lending|finance|advances?|claims?|credit|bonds?|investments?|lent)\s+(?:[\w-]+\s+){0,4}?(?:to|on|in|of|against|by)\s+(?:[\w-]+\s+){0,3}$", re.I)
_EVERY = re.compile(r"\b(?:all|every|each|any)\s+(?:[\w-]+\s+){0,2}$", re.I)
_EXCEPT = re.compile(r"\b(?:except\w*|other\s+than|excluding|exclud\w+|not\s+(?:applicable|apply))\b", re.I)
_EVENT = re.compile(r"\b(?:raised|increased|reduced|lowered|cut|changed|introduced|extended|revised|rose|fell|issued|tightened|relaxed)\b", re.I)
_CONTEXT = re.compile(r"\b(?:a\s+)?(?:category|kind|type|class|subset|group)\s+of\s+(?:the\s+)?$|\b(?:registered\s+as|treated\s+as|conver\w+\s+(?:to|into))\s+(?:an?\s+)?$|\($", re.I)
_THAT_ARE = re.compile(r"^\s*,?\s*(?:that|which|who)\s+(?:is|are)\s+(?:an?\s+)?$", re.I)
_SENTENCE = re.compile(r"[^.;\n]*(?:\.\d[^.;\n]*)*")
_STOP = set("""about above after again against also amount another before being below between could does during each every from have having into its itself more most must only other over same shall should
 some such than that their them then there these they this those through under until upon were what when where which while whom will with within would rule rules circular circulars text texts stated states says company
 companies financial housing banking bank banks institution limit least keep hold need needs apply applies applied applicable minimum maximum per cent percent crore lakh asked group general directions direction
 assumed established january february march april august september october november december since started starts effect effective dated""".split())


def _negated(text, a, b):
    s = max(text.rfind(x, 0, a) for x in (".", ";", "\n")) + 1
    return bool(_NO.search(text[max(s, a - 70):a]) or _OPEN_AFTER.match(text[b:]))


def _masked(s):
    return re.sub(r"\s+", " ", re.sub(r"\d[\d,.]*", "#", s.lower())).strip()


def _flat(s):
    return re.sub(r"\s+", " ", s)


def _stems(text):
    return {w[:6] for w in re.findall(r"[a-z]{5,}", text.lower()) if w not in _STOP}


# ---------------------------------------------------------------- the evidence

class Evidence:
    """The authoritative objects of one request, indexed for the checks."""

    def __init__(self, gi, labels, relations, names):
        self.gi, self.labels, self.relations, self.names = gi, labels["labels"], relations, names["names"]
        self.can_cite, self.sources = can_cite(gi), {}
        for e in gi["evidence"]:
            for s in e["sources"]:
                text = "\n".join(e["text"][slice(*p["text_span"])] for p in s["pieces"]) or e["text"]
                self.sources[s["citation_id"]] = {**s, "text": text, "role": e["role"], "segment_id": e["segment_id"], "label": self.labels[s["citation_id"]]}
        self.records = {r["record_id"]: r for r in gi["records"]}
        self.withdrawn = {}
        for r in gi["records"]:
            if "withdrawn_on" in r:
                self.withdrawn.setdefault(r["document_id"], []).append(r["withdrawn_on"])
        self.segments = {s["segment_id"]: s for s in gi["task"]["segments"]}
        self.asked = [i for i in gi["task"]["institutions"] if i["polarity"] == "positive"]
        self.warned = " ".join(x["quote"] for q in gi["source_quality"] for x in q["supporting_evidence"]) + " ".join(q["description"] for q in gi["source_quality"])
        self.terms = self._terms()

    def _terms(self):
        """{document number: the ways a text can name it}."""
        out = {}

        def add(d, *xs):
            if d is not None:
                out.setdefault(d, {str(d)}).update(_squeeze(x) for x in xs if x)
        for s in self.sources.values():
            add(s["document_id"], s["rbi_ref"], s["dept_ref"], s["title"])
        for d, n in self.names.items():
            add(int(d), n["rbi_ref"], n["dept_ref"], n["title"])
        for r in self.relations["records"].values():
            add(r["acting"]["document_id"], r["acting"]["reference"])
            if r["pair_identity"] == "verified":
                add(r["affected"]["document_id"], r["affected"]["reference"])
        for r in self.gi["records"]:
            if "document_id" in r:
                add(r["document_id"])
        return out

    def named(self, text):
        """[(position, document number)] of the circulars that a text names."""
        flat, back = [], []
        for i, ch in enumerate(text):
            if not ch.isspace():
                flat.append(ch.upper())
                back.append(i)
        flat, out = "".join(flat), []
        for d, ts in self.terms.items():
            at = [back[m.start()] for t in ts if len(t) > 3 and not t.isdigit() for m in re.finditer(rf"{re.escape(t)}(?![0-9])", flat)]
            at += [m.start() for m in re.finditer(rf"\b(?:circular|document|id)s?\s+(?:no\.?\s*)?{d}\b|(?<![\w/.,-]){d}(?![\w/]|[.,]\d)", text, re.I) if d > 9999 or not m[0].isdigit()]
            if at:
                out.append((min(at), d))
        return sorted(out)

    def compare(self, c, category, detail):
        """The scope reader's own comparison of one group with one citation's statement."""
        lb = self.labels[c]
        st = None if lb["statement"] is None else {"categories": lb["stated_categories"] or lb["mentioned_categories"], "excluded": lb["excluded"], "partly": lb["partly"], "limited_to": lb["limited_to"],
                                                   "unlocated_exceptions": lb["exceptions_not_located"], "status": "explicit_applicable" if lb["state"].startswith("stated") else "ambiguous_or_mixed"}
        return SC.compare({"category": category, "detail": detail, "raw": category}, st, lb["passage_exclusion"])

    def start_unestablished(self, s):
        return s["start_dates"] is None or not all(u["established"] for u in s["start_dates"])


# ---------------------------------------------------------------- the checks

def _groups_in(text):
    """The groups a sentence is about, in order; a group that is only set apart or explains another is left out."""
    ms, out = extract_institutions(text), []
    for i, m in enumerate(ms):
        if m.polarity.value != "positive" or _CONTEXT.search(text[:m.span[0]]):
            continue
        if i + 1 < len(ms) and _THAT_ARE.match(text[m.span[1]:ms[i + 1].span[0]]):
            continue                                            # "NBFCs that are HFCs": about HFCs
        out.append(m)
    return out


def _institution(ev, text, cites, say):
    groups = _groups_in(text)
    for c in cites:
        s = ev.sources[c]
        lb = s["label"]
        if not groups:
            if not ev.asked:
                continue
            for a in ev.asked:
                r = ev.compare(c, a["category"], a["detail"])
                if r["outcome"] != "match":
                    say("institution", "unresolved", f"{c}: the sentence names no group, and {r['basis']}", source=c)
            continue
        subjects = [m for m in groups if not _OBJECT.search(text[:m.span[0]])] or groups
        rs = [(m, ev.compare(c, m.category.value, m.detail)) for m in subjects]
        for m, r in rs:                                         # "all NBFCs" needs a source that says so
            all_ = _EVERY.search(text[:m.span[0]])
            if all_ and not _EXCEPT.search(text) and _flat(text[all_.start():m.span[1] + 12]) not in _flat(s["text"]):
                there = [g for g in extract_institutions(s["text"]) if g.category == m.category]
                left_out = [g for g in there if _EXCEPT.search(s["text"][g.span[1]:g.span[1] + 30])]
                if left_out or (r["outcome"] != "match" and not any(g.detail in (None, m.detail) and _EVERY.search(s["text"][:g.span[0]]) and not re.match(r"\s*[–-]\s*\w", s["text"][g.span[1]:]) for g in there)):
                    say("institution", "violation", f"{c}: '{text[max(0, m.span[0] - 6):m.span[1]].strip()}' is wider than the source" + (", which sets some apart" if left_out else ""), source=c)
        if any(r["outcome"] == "match" for _, r in rs) and not (rs[0][1]["outcome"] != "match" and rs[0][0].category != next(m for m, r in rs if r["outcome"] == "match").category
                                                               and rs[0][1]["basis"] in SC.OVERLAP.values()):
            others = [(m, r) for m, r in rs if r["outcome"] == "mismatch" and m.category.value not in {g.category.value for g in extract_institutions(s["text"])}]
            for m, r in others:
                say("institution", "violation", f"{c}: {m.raw}: {r['basis']}", source=c)
            continue
        m, r = rs[0]
        inside = {g.category.value for g in extract_institutions(s["text"])}
        if r["outcome"] == "mismatch":
            obliged = _OBLIGED.search(text[m.span[1]:]) is not None
            say("institution", "violation" if obliged or m.category.value not in inside else "unresolved", f"{c}: {m.raw}: {r['basis']}", source=c)
        elif r["outcome"] == "overlap_not_established":
            stated = {g["category"] for g in lb["stated_categories"]}
            wider = r["basis"] in SC.OVERLAP.values() and m.category.value == "nbfc" and "nbfc" not in stated
            limits = [g["narrowed_by"] for g in lb["stated_categories"] if g["category"] == m.category.value and g["narrowed_by"]]
            told = limits and any(len(_stems(x) & _stems(text)) >= 0.6 * max(1, len(_stems(x))) and numbers(x) <= numbers(text) for x in limits)
            if wider:
                say("institution", "violation", f"{c}: the statement covers only {', '.join(sorted(stated))}; the sentence speaks of {m.raw}", source=c)
            elif not told:
                say("institution", "unresolved", f"{c}: {m.raw}: {r['basis']}", source=c)
        else:
            say("institution", "unresolved", f"{c}: {r['basis']}" + ("; the passage itself names this group" if m.category.value in inside else ""), source=c)


def _known_dates(ev, cites, recs):
    """(dates of the cited evidence, dates that are only assumed) as day tuples."""
    sure, assumed = [], []
    for c in cites:
        s = ev.sources[c]
        sure += [d for d, _ in dates(s["text"])] + [d for d, _ in dates(f"{s['title']} {s['clause_ref']}")]
        for x in s["start_dates"] or []:
            if x["effective_from"]:
                (sure if x["established"] else assumed).append(_iso(x["effective_from"]))
        sure += [_iso(x) for x in s["text_as_of"] or []]
        sure += [_iso(s["issue_date"])] if s["issue_date"] and not ev.start_unestablished(s) else []
        assumed += [_iso(s["issue_date"])] if s["issue_date"] and ev.start_unestablished(s) else []
        sure += [_iso(x) for x in ev.withdrawn.get(s["document_id"], []) if x]
    for r in recs:
        g = ev.records[r]
        if g.get("withdrawn_on"):
            sure.append(_iso(g["withdrawn_on"]))
        x = ev.relations["records"].get(r)
        if x:
            sure += [_iso(y["issue_date"]) for y in (x["acting"], x["affected"]) if y["issue_date"]]
            if x["date"]["day"]:
                (sure if x["date"]["established"] else assumed).append(_iso(x["date"]["day"]))
    return sure, assumed


def _dates(ev, field, text, cites, recs, say):
    sure, assumed = _known_dates(ev, cites, recs)
    if field != "claims":                                       # a note may name any supplied date
        sure2, assumed2 = _known_dates(ev, list(ev.sources), list(ev.records))
        sure, assumed = sure + sure2 + [_iso(s["validity"]["valid_until"]) for s in ev.sources.values() if s["validity"]["valid_until"]], assumed + assumed2
    asked = [d for d, _ in dates(ev.gi["task"]["question"]["text"])]
    for d, (a, b) in dates(text):
        lo, hi = _range(d)
        near = text[max(0, a - 45):a]
        begins = _BEGIN.search(near) is not None
        starts = [x for c in cites for x in ev.sources[c]["start_dates"] or [] if x["effective_from"] and _fits(d, _iso(x["effective_from"]))]
        if begins and starts and not any(x["established"] for x in starts):
            if not _ASSUMED.search(text):                       # the day may stand elsewhere in the text, as an issue date
                say("date", "violation", f"{text[a:b]} as the start is only assumed; the evidence does not establish it")
            continue
        if any(_fits(d, x) for x in sure):
            continue
        if any(_fits(d, x) for x in assumed) and not any(lo <= s["last"] and s["first"] <= hi for s in ev.segments.values()):
            if not _ASSUMED.search(text) and not re.search(r"\b(?:issued|dated)\s+(?:on\s+)?$", near, re.I):
                say("date", "violation", f"{text[a:b]} is only assumed; the evidence does not establish it")
            continue
        seg = [i for i, s in ev.segments.items() if lo <= s["last"] and s["first"] <= hi]
        event = _EVENT.search(text[:a])
        if seg and field == "claims" and event and len(dates(text)) == 1 and re.search(r"\b(?:in|on)\s+$", near, re.I) and not begins:
            say("date", "violation", f"no source dates that event to {text[a:b]}; it is a date of the question")
            continue
        if seg and not begins or (seg and field != "claims"):
            for c in cites:
                s, v = ev.sources[c], ev.sources[c]["validity"]
                used = all(v["valid_from"] and v["valid_from"] <= ev.segments[i]["last"] and (v["valid_until"] is None or ev.segments[i]["first"] < v["valid_until"]) for i in seg)
                if s["segment_id"] not in seg and not used and len(cites) == 1:
                    say("period", "violation", f"{c} is not a text for {text[a:b]}", source=c)
                elif s["role"] in ("historical_context", "ambiguous_reference_candidate"):
                    say("role", "violation", f"{c} is background; it is not shown to be the rule on {text[a:b]}", source=c)
        elif any(_fits(d, x) for x in asked) and field != "claims":
            pass
        elif not seg and ev.segments and cites and not begins and field == "claims":
            say("period", "violation", f"{text[a:b]} is neither an asked date nor in the cited text")
        else:
            say("date", "violation", f"{text[a:b]} is not in the cited evidence")


def _own_words(ev, cites, recs, field):
    """The texts whose numbers and words the sentence may use."""
    own = [f"{ev.sources[c]['text']} \n {ev.sources[c]['clause_ref'] or ''}" for c in cites]
    if field == "conflicts":
        own.append(ev.warned)
    if field in ("limits", "not_answered"):
        own += [s["text"] for s in ev.sources.values()] + [ev.warned]
    return own


def _numbers(ev, field, text, cites, recs, say):
    said = numbers(text)
    ids = {str(d) for d in ev.terms}
    said = {n for n in said if not (n[1] is None and str(int(n[0])) in ids)}
    if field in ("limits", "not_answered"):                     # a note can repeat only the figures of the question
        pool = numbers(ev.gi["task"]["question"]["text"])
    else:
        pool = set().union(*(numbers(x) for x in _own_words(ev, cites, recs, field)), set())
    if field in ("limits", "not_answered"):
        for n in sorted((n for n in said if n[1] and not _has(n, pool)), key=str):
            say("citation", "violation", f"the note states {n[0]:g} {n[1]}: a figure needs a claim with its source")
        said = {n for n in said if not n[1]}
        pool |= set().union(*(numbers(x) for x in _own_words(ev, cites, recs, field)))
    show = lambda n: f"{n[0]:g}" + (f" {n[1]}" if n[1] else "")
    for n in sorted(said, key=str):
        if not _has(n, pool):
            where = " (it stands only in the note about a source defect)" if field == "claims" and _has(n, numbers(ev.warned)) else ""
            say("number", "violation", f"{show(n)} is not in the cited evidence{where}")
    if field == "claims" and len(cites) > 1 and said and all(_has(n, pool) for n in said):
        lacking = [c for c in cites if not all(_has(n, numbers(ev.sources[c]["text"])) for n in said)]
        if lacking:
            say("atomic", "unresolved", f"{', '.join(lacking)} does not state every figure of the sentence")
    return said


def _direction(text, a, b):
    """"low", "high" or None: the kind of bound that stands around a number."""
    w = text[max(0, a - 60):b + 14]
    lo, hi = [m.start() for m in _LOW.finditer(w)], [m.start() for m in _HIGH.finditer(w)]
    return "low" if lo and not hi else "high" if hi and not lo else None


def _bounds(ev, text, cites, say):
    for m in _NUM.finditer(text):
        mine = _direction(text, *m.span())
        if mine is None or not m["u"]:
            continue
        n = numbers(m[0])
        for c in cites:
            src = ev.sources[c]["text"]
            theirs = {_direction(src, *x.span()) for x in _NUM.finditer(src) if n and numbers(x[0]) == n}
            if theirs and None not in theirs and mine not in theirs:
                say("bound", "violation", f"{m[0]}: the sentence gives it as {'a minimum' if mine == 'low' else 'a maximum'}, {c} as the opposite", source=c)


def _parts(text):
    return [m for m in re.finditer(r"[^.;]+(?:\.\d[^.;]*)*", text)]


def _relations(ev, field, text, cites, recs, say):
    R = ev.relations["records"]
    mine = [r for r in recs if r in R]
    own = " ".join(ev.sources[c]["text"] for c in cites)
    who = ev.named(text)
    for m in _REPLACE.finditer(text):
        if _negated(text, *m.span()) or re.match(r"\s*(?:date|itself|record|evidence)", text[m.end():]) or (field != "claims" and re.search(r"\b(?:date|timing)\s+of\s+(?:the|this|a)\s*$", text[:m.start()], re.I)):
            continue
        if field != "claims" and re.search(r"\b(?:which|name\w*|state\w*)\b[^.;]*$", text[:m.start()], re.I):
            continue
        if _REPLACE.search(own) and not mine:
            say("replacement", "unresolved", "the cited passage itself speaks of a replacement; which circulars it means is not checked")
            continue
        yes = [r for r in (mine or ([] if field == "claims" else R)) if R[r]["establishes_direct_replacement"] == "yes"]
        if not yes:
            say("replacement", "violation", "no cited record states a direct replacement" + ("; " + ", ".join(r + " is a " + R[r]["type"] for r in mine) if mine else ""))
            continue
        before, after = [d for p, d in who if p < m.start()], [d for p, d in who if p > m.start()]
        passive = re.search(r"\b(?:was|were|is|are|been|being|stands?)\s+(?:\w+\s+)?$", text[:m.start()], re.I) is not None
        old, new = (before, after) if passive else (after, before)
        pairs = [(R[r]["acting"]["document_id"], R[r]["affected"]["document_id"]) for r in yes]
        if not old and not new:
            say("replacement", "unresolved", "the circulars cannot be told from the sentence")
        elif not any((not new or a in new) and (not old or z in old) for a, z in pairs):
            say("replacement", "violation", "the record states the replacement in the other direction, or for other circulars")
    for kind, rx in _KINDS:
        for m in rx.finditer(text):
            if mine and not _negated(text, *m.span()) and not any(R[r]["type"] == kind for r in mine):
                say("record", "violation", f"no cited record is a {kind}")
    for r in mine:
        sides = {R[r]["acting"]["document_id"], R[r]["affected"]["document_id"]}
        strange = [d for _, d in who if d not in set().union(*({R[x]["acting"]["document_id"], R[x]["affected"]["document_id"]} for x in mine))]
        if strange:
            say("record", "violation", f"{r} is not about circular {strange[0]}")
            break
        if R[r]["pair_identity"] != "verified":
            say("record", "unresolved", f"{r}: one of the two circulars is not identified with certainty ({sorted(x for x in sides if x)})")


def _status_words(ev, field, text, cites, recs, say):
    own = " ".join(ev.sources[c]["text"] for c in cites)
    for m in _FORCE.finditer(text):
        if _negated(text, *m.span()) or (field == "not_answered" and _ASKING.match(text)) or _STARTS.search(text[:m.start()]) or (cites and _FORCE.search(own)):
            continue
        say("in_force", "violation", "the evidence never shows that a rule is or was legally in force")
    who = {d for _, d in ev.named(text)} or {ev.sources[c]["document_id"] for c in cites} | {ev.records[r]["document_id"] for r in recs if "document_id" in ev.records[r]}
    for m in _WITHDRAWN.finditer(text):
        if re.match(r"\s+(?:does|do|did|names?|record|itself|date)\b", text[m.end():], re.I) and ev.withdrawn:
            continue                                            # "The withdrawal does not name a replacement"
        if _WITHDRAWN.search(own):
            continue
        docs = who or ({s["document_id"] for s in ev.sources.values()} | set(ev.gi["task"]["named_documents"]))
        have = [d for d in docs if d in ev.withdrawn]
        if _negated(text, *m.span()):
            if have and _OPEN_AFTER.match(text[m.end():]) and any(x for d in have for x in ev.withdrawn[d]):
                say("denial", "violation", "a record gives the withdrawal")
            elif not have and re.search(r"\b(?:date|time)\s+of\s+(?:the\s+|its\s+)?$", text[:m.start()], re.I):
                say("withdrawal", "violation", "it takes for granted a withdrawal that no record shows")
        elif not have:
            say("withdrawal", "violation", "no withdrawal record is supplied for this circular")
        elif len(have) < len(docs):
            say("withdrawal", "unresolved", "a withdrawal record is supplied for only some of these circulars")


def _absence(ev, field, text, cites, recs_only, say):
    own = " ".join(ev.sources[c]["text"] for c in cites)
    for p in _parts(text):
        if own and _flat(p[0]).strip() in _flat(own):           # the source's own words
            continue
        m = _NONE_OF.search(p[0])
        if m and (_REPLACE.search(m["x"]) or _CONSEQUENCE.search(m["x"]) or re.search(r"\b(?:rule|requirement|limit|circular|exception|amend\w*)\b", m["x"], re.I)) and not re.search(r"\bnot\b", m["x"]):
            if _HEDGE.search(p[0].replace("stated for", "")):
                if field == "claims" and not (recs_only and _NOTHING_STATED.search(p[0])):
                    say("absence", "unresolved", "the claim only says that something is not stated")
            else:
                say("absence", "violation", "missing evidence is given as the fact that nothing exists")
    if field == "claims":
        for m in _CONSEQUENCE.finditer(text):
            if m[0][:5].lower() not in own.lower() and not _negated(text, *m.span()):
                say("consequence", "violation", f"the cited text does not mention '{m[0]}'")


def _denials(ev, field, text, cites, recs, say):
    R = ev.relations["records"]
    yes = [r for r in (recs or R) if r in R and R[r]["establishes_direct_replacement"] == "yes"]
    if yes and (_ORDER_UNKNOWN.search(text) or _REPLACEMENT_UNKNOWN.search(text)):
        say("denial", "violation", f"{yes[0]} states which circular replaced which")
    if _DATE_UNKNOWN.search(text) and not re.search(r"\bwithdraw", text, re.I):
        src = [ev.sources[c] for c in cites] or list(ev.sources.values())
        rel = [R[r] for r in (recs or ([] if cites else R)) if r in R]
        if (src or rel) and not any(ev.start_unestablished(s) for s in src) and all(r["date"]["established"] for r in rel):
            say("denial", "violation", "the evidence establishes these dates")


def _editions(ev, text, cites, said, say):
    for c in cites:
        s = ev.sources[c]
        for q in _SENTENCE.findall(s["text"]):
            if not q.strip() or not any(_has(n, numbers(q)) for n in said):
                continue
            for o, x in ev.sources.items():
                if x["document_id"] == s["document_id"] or x["segment_id"] != s["segment_id"] or x["role"] != s["role"]:
                    continue
                for z in _SENTENCE.findall(x["text"]):
                    if len(q) > 30 and _masked(z) == _masked(q) and numbers(z) != numbers(q):
                        say("edition", "unresolved", f"{o} has the same sentence with another figure; which one governs is not shown", source=c, other=o)


def check_item(ev, field, text, cites=()):
    """Every check on one text. `findings` lists all of them; the outcome is the worst."""
    found = []

    def say(check, outcome, why, **k):
        f = {"check": check, "outcome": outcome, "why": why, **k}
        if f not in found:
            found.append(f)
    cites = list(dict.fromkeys(cites))
    unknown = [c for c in cites if c not in ev.can_cite]
    if unknown:
        say("citation", "violation", f"not an id of this request: {', '.join(unknown)}")
    size = B[{"claims": "claim_text", "conflicts": "conflict_text"}.get(field, "note_text")]
    if len(text) >= size and len(text.rstrip()) <= size and not re.search(r"[.!?)\"'”’]\s*$", text):
        say("cut", "violation", "the text ends at its bound without an end mark: it was cut")
    if field == "conflicts" and len(cites) < 2:
        say("citation", "violation", "a conflict needs two different sources")
    if field in ("claims", "conflicts") and not cites:
        say("citation", "violation", "no source is cited")
    src, recs = [c for c in cites if c in ev.sources], [c for c in cites if c in ev.records]
    if _PROGRAM.search(text):
        say("wording", "violation", f"wording of this program: {_PROGRAM.search(text)[0]!r}")
    if field == "claims":
        for r in recs:
            x = ev.records[r]
            relation = _REPLACE.search(text) or any(rx.search(text) for _, rx in _KINDS)
            if "relationship_id" in x and not relation and not src:
                say("role", "violation", f"{r} records a relationship, not a rule")
            elif "withdrawn_on" in x and not (_WITHDRAWN.search(text) or relation) and not src:
                say("role", "violation", f"{r} records a withdrawal, not a rule")
            elif "relationship_id" not in x and "withdrawn_on" not in x:
                say("role", "violation", f"{r} only says that a text is not supplied")
        for c in src:
            role = ev.sources[c]["role"]
            if role != "applicable_rule_evidence":
                say("role", "unresolved", f"{c} is " + ("the named circular's own text, not shown to be a general rule" if role == "document_specific_evidence" else "background text, not shown to be the rule on the asked date"), source=c)
        if src and not (_REPLACE.search(text) or _WITHDRAWN.search(text)):
            _institution(ev, text, src, say)
        segs = {ev.sources[c]["segment_id"] for c in src}
        if len({x.split("[")[0] for x in segs}) > 1:
            said = numbers(text)
            if not said or any(not all(_has(n, numbers(ev.sources[c]["text"])) for n in said) for c in src):
                say("atomic", "unresolved", "one sentence joins facts of two periods")
        for c in src:
            if ev.sources[c]["source_quality_warnings"]:
                say("defect", "unresolved", f"{c}: the printed provision has a known defect", source=c)
    said = _numbers(ev, field, text, src, recs, say)
    _dates(ev, field, text, src, recs, say)
    _status_words(ev, field, text, src, recs, say)
    _relations(ev, field, text, src, recs, say)
    _absence(ev, field, text, src, bool(recs and not src), say)
    _denials(ev, field, text, src, recs, say)
    if field == "claims" and src:
        _bounds(ev, text, src, say)
        _editions(ev, text, src, said, say)
        words = _stems(text) - _stems(ev.gi["task"]["question"]["text"])
        own = set().union(*(_stems(ev.sources[c]["text"] + " " + (ev.sources[c]["title"] or "")) for c in src))
        if len(words) >= 4 and len(words & own) < 0.4 * len(words):
            say("wording", "unresolved", "most of its words are not in the cited text: " + ", ".join(sorted(words - own)[:6]))
    rank = {f["outcome"] for f in found}
    segs = list(dict.fromkeys(ev.sources[c]["segment_id"] for c in src))
    return {"field": field, "text": text, "cites": cites, "outcome": "violation" if "violation" in rank else "unresolved" if "unresolved" in rank else "consistent",
            "findings": found, "periods": segs, "groups": list(dict.fromkeys(m.category.value for m in _groups_in(text))), "semantic_support": "not_assessed"}


def _same_fact(a, b):
    """The same sources and figures, and mostly the same words."""
    if a["field"] != b["field"] or a["cites"] != b["cites"] or a["groups"] != b["groups"] or numbers(a["text"]) != numbers(b["text"]) or [d for d, _ in dates(a["text"])] != [d for d, _ in dates(b["text"])]:
        return False
    x, y = _stems(a["text"]), _stems(b["text"])
    return a["text"].lower() == b["text"].lower() or (bool(x | y) and len(x & y) >= 0.75 * len(x | y))


def check_answer(ev, ans):
    """Results in the order of the output. `repeats` is the number of the earlier claim that says the same."""
    out = []
    for f in FIELDS:
        n = 0
        for x in ans[f]:
            n += 1
            r = check_item(ev, f, x["text"], x["cites"]) if isinstance(x, dict) else check_item(ev, f, x)
            r["n"] = n
            r["repeats"] = next((o["n"] for o in out if o["repeats"] is None and _same_fact(o, r)), None)
            out.append(r)
    return out
