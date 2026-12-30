"""S8-C: the input text of revision 6 (`VIEW6_VERSION`): revision 5, with a note for each fact of the status layer that a model must not miss.

    view = render(gi, labels, relations, names, layer)
    problems = check(view, gi, labels, relations, names, layer)

`model_view5` is frozen and does the rendering. The notes are `note` rows, a kind that the instructions already explain ("what is
missing or uncertain"), directly before the row `can_cite`. **The instructions, the output format and every other row stay the same,
and a question that touches no temporary provision, draft or scope note gets the r7.3 text to the letter.**

A note never gives the last day of a temporary provision: that day stands in the row of the document (`used_until`), and a day that is
not in a cited text would only be withheld by the claim check. The answer tells it from the register. A note names a draft's existence
and nothing of its contents.

**One word was missing (C116).** The frozen vocabulary has no word for a relationship whose circular is effective on publication when that
day is not shown (12669, 37 relationships). Every dated question that touched one stopped with an error. It is written as `date_unknown`,
the word for any other relationship without a known date.

**A group named twice counted twice (C117).** "What applied to NBFCs, and may an NBFC ..." gave the note on that group two times, which the
frozen check refused, so the question ended as a failure; the answer told the same gap two times. `Evidence6` has each asked group once.
The frozen check also knows a group only by its kind, so it refused a right note for "banks" beside covered "commercial banks". Its
finding on the notes is replaced by `_group_notes`, which reads the labels for each asked group with its detail.

`V4` and `V5` here are second instances of the frozen modules, which are not changed.
"""
import re

from src.generate import model_view4 as V41
from src.generate import model_view4_check as V41C
from src.generate import model_view5 as V51
from src.generate.claim_check3 import revised
from src.generate.claim_check4 import Evidence2

V4 = revised(V41, HISTORY={**V41.HISTORY, "timing_unverified_publication_date_unknown": V41.HISTORY["timing_unknown_not_assumed_to_have_occurred"]})
V4.check = revised(V41C, T=V4).check


class Evidence6(Evidence2):
    """The same objects. An asked group that the question names more than once is there once."""

    def __init__(self, *a):
        super().__init__(*a)
        self.asked_groups = [a for i, a in enumerate(self.asked_groups) if (a["category"], a["detail"]) not in {(b["category"], b["detail"]) for b in self.asked_groups[:i]}]


V5 = revised(V51, V4=V4, Evidence2=Evidence6)

VIEW6_VERSION = "s8-model-view-6"
DRAFT = "A draft that RBI published for comments matches this question. A draft is not a rule. Its text is not supplied."
UNSETTLED = "A document of unsettled status matches this question. It supports no rule. Its text is not supplied."
TEMPORARY = {("in_its_period", False): "The rule of these sources was temporary.", ("in_its_period", True): "One provision of these sources was temporary.",
             ("no_end_in_source", False): "These sources speak of a temporary measure and give no end for it."}
EXTENDED = " A later circular extended its period."


def rows(layer, view):
    """[line] for one view, in the order of the layer."""
    name = {v: k for k, v in view["id_map"]["periods"].items()}
    out = []

    def note(period, text, sources=()):
        out.append(f"note {period} {V4._atom(V4._q(text))}" + (" | sources " + " ".join(sources) if sources else ""))
    for x in layer["temporary"]:
        text = TEMPORARY.get((x["state"], x["part_of_the_passage"]))
        if text:                                               # an ended provision is already in the row `text_not_supplied`
            note("whole_question" if len(x["segment_ids"]) != 1 else name[x["segment_ids"][0]], text + (EXTENDED if x["extensions"] and x["state"] == "in_its_period" else ""), x["citation_ids"])
    for role, text in (("draft_for_consultation", DRAFT), ("regulatory_status_unresolved", UNSETTLED)):
        if any(x["role"] == role and x["bears_on_the_question"] for x in layer["drafts"]):
            note("whole_question", text)
    by = {}
    for x in layer["scope_notes"]:                             # eleven circulars to banks have the same note
        by.setdefault(x["note"] + (f" It says: {x['quotes'][1]}" if x["kind"] == "amends" and len(x["quotes"]) > 1 else ""), []).extend(x["citation_ids"])
    for text, ids in by.items():
        note("whole_question", text, list(dict.fromkeys(ids)))
    return list(dict.fromkeys(out))


def _place(lines):
    return next(i for i in V5._outside(lines) if lines[i].startswith("can_cite"))


def render(gi, labels, relations, names, layer):
    view = V5.render(gi, labels, relations, names)
    new, lines = rows(layer, view), view["text"].split("\n")
    at = _place(lines)
    return {**view, "view_version": VIEW6_VERSION, "based_on": V5.VIEW5_VERSION, "text": "\n".join(lines[:at] + new + lines[at:]), "added": {"at": at, "rows": new}, "status_layer_sha256": layer["sha256"]}


def _group_notes(view, gi, labels, relations, names):
    """Problems of the notes on institutions. Reads the comparisons of the labels, never `coverage`."""
    asked = [i for i in gi["task"]["institutions"] if i["polarity"] == "positive"]
    q = re.sub(r"\s+", " ", gi["task"]["question"]["text"]).lower()
    state = {}
    for e in gi["evidence"]:
        for s in e["sources"] if e["role"] in V5.RULE_ROLES else ():
            lb = labels["labels"][s["citation_id"]]
            if [x["question_category"] for x in lb["comparison"]] != [i["category"] for i in asked]:
                return [f"{s['citation_id']}: its comparisons are not those of the question"]
            for i, x in zip(asked, lb["comparison"]):
                own = [g for g in lb["stated_categories"] if g["category"] == i["category"]]
                same_part = any(g["narrowed_by"] and re.sub(r"\s+", " ", g["narrowed_by"]).lower() in q for g in own)
                ok = x["outcome"] == "match" or (x["outcome"] == "overlap_not_established" and same_part)
                state.setdefault((e["segment_id"], V5.group_name(i), i["category"]), []).append("covered" if ok else "part" if own else "not_shown")
    about = {a["category"] for a in Evidence6(gi, labels, relations, names).asked_groups}
    had = {c["was"].split(" ")[1] for c in view["changes"] if c["was"].startswith("note ")}
    periods = {v: k for k, v in view["id_map"]["periods"].items()}
    want = sorted((periods[seg], who, "part" if "part" in xs else "not_shown") for (seg, who, cat), xs in state.items() if periods[seg] in had and cat in about and "covered" not in xs)
    lines, got = view["text"].split("\n"), []
    for i in V5._outside(lines):
        for kind, t in V5.GAP.items():
            head, tail = map(re.escape, t.split("{}"))
            m = re.fullmatch(rf'note (\S+) "{head}(.+?){tail}" \| sources .+', lines[i])
            got += [(m[1], m[2], kind)] if m else []
    return [] if sorted(got) == want else [f"the notes on groups are {sorted(got)}, the labels say {want}"]


def check(view, gi, labels, relations, names, layer):
    """Problems, as text. Without its notes the text must be a correct view of revision 5."""
    lines, at, new = view["text"].split("\n"), view["added"]["at"], view["added"]["rows"]
    bad = []
    if lines[at:at + len(new)] != new:
        bad.append("the notes are not where the view says")
    rest = {k: v for k, v in view.items() if k not in ("added", "status_layer_sha256")}
    rest.update(text="\n".join(lines[:at] + lines[at + len(new):]), view_version=V5.VIEW5_VERSION, based_on=V4.VIEW4_VERSION)
    bad += [x for x in V5.check(rest, gi, labels, relations, names) if not x.startswith("the group notes are ")] + _group_notes(rest, gi, labels, relations, names)
    if view["status_layer_sha256"] != layer["sha256"]:
        bad.append("the notes are of another status layer")
    if not all(x.startswith("note ") for x in new):
        bad.append("a row that is no note was added")
    cite = set(view["can_cite"])
    for x in new:
        if " | sources " in x and not set(x.rsplit(" | sources ", 1)[1].split()) <= cite:
            bad.append(f"a note names an id that cannot be cited: {x}")
    told = " ".join(x.rsplit(" | sources ", 1)[1] for x in new if " | sources " in x).split()
    need = {c for x in [*layer["temporary"], *layer["scope_notes"]] for c in x["citation_ids"]}
    if need - set(told):
        bad.append(f"no note for {sorted(need - set(told))}")
    if any(x["bears_on_the_question"] for x in layer["drafts"]) != any("not a rule" in x or "supports no rule" in x for x in new if " | sources " not in x):
        bad.append("a draft is not told, or told without one")
    for x in layer["drafts"]:
        if any(str(x["document_id"]) in n or (x["title"] and x["title"] in n) for n in new):
            bad.append("a note identifies a draft as if it were a source")
    return bad
