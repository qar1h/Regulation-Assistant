"""Small cases for testing the case loader. NOT acceptance cases: no expectation about a model stands here, and
none of them may be counted as one. Everything is invented."""
import copy

HFC = {"text": "These Directions shall apply to every Housing Finance Company.", "covers": [{"group": "hfc", "words": "every Housing Finance Company", "condition": None}],
       "does_not_cover": [], "covers_in_part": [], "limited_to": None, "unclear": False}
NBFC = {**HFC, "text": "These Directions shall apply to all NBFCs.", "covers": [{"group": "nbfc", "words": "all NBFCs", "condition": None}]}


def use(period="asked_date", role="rule_text"):
    return {"period": period, "role": role}


def passage(i="p1", text="4. A lender shall keep a cash float of 3.5 per cent of its kiosk loans.", day="2041-02-01", known="established", end=None, uses=None, defect=None, clause="4. Cash float"):
    return {"id": i, "clause": clause, "text": text, "start": {"day": day, "known": known}, "end_of_use": end, "use": uses if uses is not None else [use()], "defect": defect}


def circular(i="c1", n=910001, issued="2041-02-01", applicability=None, passages=(), **k):
    return {"id": i, "number": n, "title": f"Kiosk Lending Order {n - 910000}", "reference": f"TST/KL/{n - 910000}", "issued": issued, "applicability": copy.deepcopy(applicability),
            "passages": list(passages), **k}


def day(d):
    return {"first": d, "last": d}


def question(text="What cash float applied to NBFCs on 5 June 2042?", type="rule_on_a_date", date=day("2042-06-05"), first=None, second=None, groups=None, names=()):
    return {"text": text, "type": type, "date": date, "first_period": first, "second_period": second,
            "groups": groups if groups is not None else [{"group": "nbfc", "words": "NBFCs", "use": "asked"}], "names_circulars": list(names)}


def case(q=None, circulars=None, relationships=(), withdrawals=(), missing=()):
    return {"format": "s8b-case-format-1", "case_id": "T01", "question": q or question(), "circulars": circulars if circulars is not None else [circular(applicability=NBFC, passages=[passage()])],
            "records": {"relationships": list(relationships), "withdrawals": list(withdrawals), "texts_not_supplied": list(missing)}}


def relation(i="r1", type="replacement", acting="c2", affected=None, day="2043-01-10", known="established"):
    return {"id": i, "type": type, "acting": acting, "affected": affected or {"circular": "c1"}, "date": {"day": day, "known": known}}


ASK_WHO = question("Which circular replaced TST/KL/1?", "relationship", None, groups=[], names=["c1"])
C1, C2 = circular(), circular("c2", 910002, "2043-01-10")

COMPARE = question("How did the cash float for NBFCs change between June 2041 and June 2043?", "comparison", None, {"first": "2041-06-01", "last": "2041-06-30"}, {"first": "2043-06-01", "last": "2043-06-30"})


def comparison():
    return case(COMPARE, [circular(applicability=NBFC, passages=[passage(end="2043-01-10", uses=[use("first_period")])]),
                          circular("c2", 910002, "2043-01-10", HFC, [passage("p2", "4. An HFC shall keep a cash float of 2.25 per cent of its kiosk loans.", "2043-01-10", uses=[use("second_period")])])])


def expectation(**k):
    return {"format": "s8b-expectation-format-1", "case_id": "T01", "name": "loader fixture", "tests": "the loader", "accepted_status": ["answered"], "primary": ["m1"],
            "must": [{"id": "m1", "kind": "fact", "text": "The cash float was 3.5 per cent of kiosk loans.", "sources": ["p1"], "question_part": None}],
            "must_not": [{"id": "n1", "text": "Any other percentage."}], "source_ambiguity": [], "why": "The passage states it.", "author_notes": None, **k}
