"""S5 keyword search: the tokenizer on real regulatory text, and BM25 over the eligible set only.

What is shown:

- references in their printed variants become the same `ref:` token (`refs.instrument_key`), and
  the compound and its parts are kept: department references, RBI references, notification
  numbers, spaced and unspaced forms, RBI's `DNBS. 193`
- paragraph labels (`3.1(d)`), dates in the corpus's three formats (and RBI's `Febraury`),
  percentages (`per cent`, `percent`, `%`), amounts (`₹`, `Rs.`, grouped digits), quantities
  (`90 days`, `100 crore`) and hyphenated terms keep their numbers
- the query side drops only plain function words, never a number or a compound
- BM25 statistics come from the eligible entries alone: adding ineligible entries, however many
  and however similar, changes no eligible score or rank
- membership is query-token overlap, never the score's sign: a matching entry scoring zero or
  below is kept with its genuine score, an entry with no query token never enters the list, and
  no-match is an empty list (S5 review, C53)
- scores and orders are identical across runs and independent of input order

    ./venv/Scripts/python.exe -m tests.test_bm25
"""
import dataclasses
import random
import sys
from datetime import date

sys.path.insert(0, ".")
from src.retrieve.bm25 import (STOPWORDS, EligibleBM25, query_tokens,  # noqa: E402
                               tokenize)
from src.retrieve.contracts import EligibilityConfig                       # noqa: E402
from src.retrieve.eligibility import CONFIGS                               # noqa: E402
from src.retrieve.fusion import group_ranking                              # noqa: E402

from src.retrieve import settings as ST                                    # noqa: E402

from tests.test_search import mk                                           # noqa: E402

D = date
CFG = EligibilityConfig.DATES_AND_GRAPH
SET = ST.load()                 # the approved settings, from config.yaml
P = SET.bm25
TOL = SET.fusion.group_score_tolerance


def main():
    failures = []

    def check(label, got, want=True):
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
        if not ok:
            failures.append(label)

    def has(text, *toks):
        t = tokenize(text)
        return all(x in t for x in toks)

    print("tokenizer: references")
    a = tokenize("DNBS.PD. CC No. 85 / 03.02.089 /2006-07")
    b = tokenize("DNBS.PD.CC No.85/03.02.089/2006-07")
    check("spaced and unspaced department references share their ref: token",
          [t for t in a if t.startswith("ref:")] == [t for t in b if t.startswith("ref:")] != [], True)
    check("the compound and its parts are both tokens",
          has("DBOD.BP.BC.No.60/08.12.01/2007-08", "dbod.bp.bc.no.60/08.12.01/2007-08", "dbod", "60",
              "2007", "ref:c:dbod/60/8.12.1/2007"), True)
    check("RBI reference: compound, parts and key",
          has("RBI/2025-26/36", "rbi/2025-26/36", "36", "ref:rbi:2025/36"), True)
    check("department reference of 12848",
          has("DOR.STR.REC.19/21.07.001/2025-26", "dor.str.rec.19/21.07.001/2025-26",
              "ref:c:dor/19/21.7.1/2025"), True)
    check("notification number with brackets",
          has("Notification No.DFC.117/DG(SPT)/98 dated January 2,1998", "ref:n:117/dgspt/1998",
              "117", "date:1998-01-02"), True)
    check("a broken year range is closed up (BP.BC.51/21.04.137/2000- 01)",
          has("BP.BC.51/21.04.137/2000- 01", "bp.bc.51/21.04.137/2000-01"), True)
    check("'DNBS. 193' is read as dnbs.193 (CLAUDE.md §10)", has("DNBS. 193", "dnbs.193", "193"), True)

    print("tokenizer: labels, dates, quantities")
    check("paragraph label 3.1(d): label, base and parts",
          has("para 3.1(d) of the Annex", "3.1(d)", "3.1", "3", "1", "d"), True)
    check("written dates, a space before the comma, RBI's typo, day-first",
          has("October 22 , 2009; Febraury 10, 2022; 8 May 2025; September 02, 2022",
              "date:2009-10-22", "date:2022-02-10", "date:2025-05-08", "date:2022-09-02"), True)
    check("dotted dates are day first; an invalid one adds no date token",
          [t for t in tokenize("24.06.2020 and 02.09.2022 and 31.02.2020") if t.startswith("date:")],
          ["date:2020-06-24", "date:2022-09-02"])
    check("per cent, percent and % are one token, number kept",
          [t for t in tokenize("50 per cent, 50 percent, 50%") if t == "50%"], ["50%"] * 3)
    check("decimal percentages", has("12.5 per cent", "12.5%"), True)
    check("rupee forms and grouped digits",
          has("₹1 crore, Rs. 100 crore, Rs 1,00,000 and 10,000", "rs", "1crore", "100crore",
              "100000", "10000"), True)
    check("a date-like '30,2013' and a list '3,4' are not merged",
          ("302013" in tokenize("June 30,2013"), "34" in tokenize("paragraphs 3,4")), (False, False))
    check("quantities: 90 days, 6 months, 25 lakh",
          has("90 days, 6 months, Rs 25 lakhs", "90days", "6months", "25lakh"), True)
    check("hyphenated terms keep compound and parts",
          has("Non-Banking Financial Companies (NBFCs-ND-SI)", "non-banking", "non", "banking",
              "nbfcs-nd-si", "nbfcs", "si"), True)
    check("tokenizing is deterministic", tokenize("RBI/2025-26/36 on May 8, 2025") ==
          tokenize("RBI/2025-26/36 on May 8, 2025"), True)

    print("query tokens")
    q = query_tokens("What was the 50 per cent limit under RBI/2025-26/36 on 1 July 2025?")
    check("function words dropped", [t for t in q if t in STOPWORDS], [])
    check("numbers, compounds, references and dates kept",
          all(t in q for t in ("50%", "50", "limit", "rbi/2025-26/36", "ref:rbi:2025/36",
                                "date:2025-07-01", "1", "2025")), True)
    check("repeats removed, first-seen order", query_tokens("limit limit cap limit"), ["limit", "cap"])

    print("BM25 over the eligible set only")
    base = [mk(f"{i}::para-0", i, t, [(D(2020, 1, 1), None)]) for i, t in enumerate([
        "The ceiling on bank credit to NBFCs shall be 10 per cent of capital funds.",
        "NBFCs shall maintain a leverage ratio not exceeding 7 times.",
        "Gold loans: loan-to-value ratio not exceeding 75 per cent.",
        "Cooling-off period of three days for digital loans.",
        "Banks may lend to NBFCs subject to prudential limits."], start=1)]
    noise = [mk(f"{i}::para-0", i, "The ceiling on bank credit to NBFCs shall be 15 per cent of "
                                     "capital funds. NBFCs ceiling credit.", [(D(2010, 1, 1), D(2015, 1, 1))])
             for i in range(100, 160)]

    def run(entries, as_of, qtext):
        el = sorted(e.entry_id for e in entries if e.covers(as_of, CFG))
        tok = {e.entry_id: tokenize(e.text) for e in entries}
        idx = EligibleBM25(el, [tok[k] for k in el], P)
        return idx, idx.score(query_tokens(qtext))

    q1 = "What is the ceiling on bank credit to NBFCs?"
    idx_a, s_a = run(base, D(2021, 1, 1), q1)
    idx_b, s_b = run(base + noise, D(2021, 1, 1), q1)
    check("adding 60 ineligible, highly similar entries changes no eligible score",
          s_a == s_b and s_a != [], True)
    check("...and the BM25 statistics are the eligible set's", (idx_a.stats(), idx_b.stats()[
        "documents"]), (idx_b.stats(), 5))
    _, s_c = run(base + noise, D(2012, 1, 1), q1)
    check("on a date when the noise is eligible and the base is not, only noise is scored",
          {k for k, _ in s_c} <= {e.entry_id for e in noise}, True)
    check("entries with no query token never enter the list (3 and 4 share none)",
          sorted(k for k, _ in s_a), ["1::para-0", "2::para-0", "5::para-0"])
    check("every listed entry holds a query token", all(
        set(query_tokens(q1)) & set(tokenize(e.text)) for e in base if e.entry_id in dict(s_a)), True)
    check("no-match: a question with no token in the eligible set gives an empty list",
          run(base, D(2021, 1, 1), "xylophone quasar")[1], [])
    check("no usable token at all gives an empty list", run(base, D(2021, 1, 1), "what is the")[1], [])
    check("an empty eligible set gives an empty list", run(base, D(2000, 1, 1), q1)[1], [])
    shuffled = base[:]
    random.Random(3).shuffle(shuffled)
    check("input order does not change any score", run(shuffled, D(2021, 1, 1), q1)[1] == s_a, True)
    check("repeated runs give identical scores", run(base, D(2021, 1, 1), q1)[1] == s_a, True)
    check("the approved parameters are rank_bm25's own defaults, recorded",
          (P.to_dict()["implementation"], P.k1, P.b, P.epsilon), ("rank_bm25.BM25Okapi", 1.5, 0.75, 0.25))

    print("identical texts are separate BM25 documents and one group")
    twins = base + [mk("6::para-0", 6, base[0].text, [(D(2020, 1, 1), None)])]
    _, s_t = run(twins, D(2021, 1, 1), q1)
    sc = dict(s_t)
    check("both sources of the same text score identically", sc["1::para-0"] == sc["6::para-0"], True)
    by_hash = {}
    for e in twins:
        by_hash.setdefault(e.text_hash, []).append(e.entry_id)
    g = group_ranking("bm25", s_t, by_hash, {e.entry_id: e.text for e in twins},
                      {e.entry_id: e.text_hash for e in twins}, 50, True, TOL)
    top = [x for x in g.selected if "1::para-0" in x.members][0]
    check("...and are grouped, both members kept", top.members, ("1::para-0", "6::para-0"))

    signs(check)

    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'all passed'}")
    return 1 if failures else 0


def signs(check):
    """Membership by overlap, scores by BM25 as they are: zero and negative scores (C53)."""
    print("membership is overlap, not the score's sign")

    def index(texts, params=P, start=1):
        keys = [f"{i}::para-0" for i in range(start, start + len(texts))]
        return EligibleBM25(keys, [tokenize(t) for t in texts], params)

    def group(scored, texts, start=1):
        ents = [mk(f"{i}::para-0", i, t, [(D(2020, 1, 1), None)]) for i, t in enumerate(texts, start)]
        by_hash = {}
        for e in ents:
            by_hash.setdefault(e.text_hash, []).append(e.entry_id)
        return group_ranking("bm25", scored, by_hash, {e.entry_id: e.text for e in ents},
                             {e.entry_id: e.text_hash for e in ents}, 50, True, TOL)

    homo = ["ceiling on credit", "ceiling on credit", "ceiling on credit to banks"]
    idx = index(homo)
    s = idx.score(query_tokens("ceiling"))
    check("a collection where every entry holds the term: all three returned", len(s), 3)
    check("...with BM25's own negative scores, unchanged",
          [round(x, 12) for _, x in s] == [round(float(x), 12) for x in idx._bm.get_scores(["ceiling"])]
          and all(x < 0 for _, x in s), True)
    check("...and ranked by them: the longer entry's higher (less negative) score first",
          [g.members for g in group(s, homo).selected], [("3::para-0",), ("1::para-0", "2::para-0")])

    one = index(["ceiling on credit"])
    s1 = one.score(query_tokens("ceiling"))
    check("a one-entry eligible set: its only match scores below zero and is still returned",
          (len(s1), s1[0][1] < 0), (1, True))

    zero = ["ceiling credit", "ceiling credit nbfc", "ceiling bank", "loan"]
    iz = index(zero, dataclasses.replace(P, epsilon=0.0))
    sz = iz.score(query_tokens("ceiling"))
    check("zero-score matches (IDF floor 0) are returned with score 0.0",
          sorted(sz), [("1::para-0", 0.0), ("2::para-0", 0.0), ("3::para-0", 0.0)])
    check("the non-matching entry scores 0.0 in BM25 too, and is not returned",
          (float(iz._bm.get_scores(["ceiling"])[3]), "4::para-0" in dict(sz)), (0.0, False))
    check("zero-score ties are ordered by stable identity",
          [g.members for g in group(sz, zero).selected],
          [("1::para-0",), ("2::para-0",), ("3::para-0",)])

    neg = ["ceiling on credit", "ceiling on credit", "deposits accepted"]
    ineg = index(neg)
    sn = ineg.score(query_tokens("ceiling"))
    raw = [float(x) for x in ineg._bm.get_scores(["ceiling"])]
    check("matches score below zero while the non-matching entry scores 0.0",
          (all(x < 0 for _, x in sn), raw[2]), (True, 0.0))
    check("...so the non-matching entry, which would outscore them, is not in the list",
          sorted(k for k, _ in sn), ["1::para-0", "2::para-0"])
    check("...and the grouped list holds only the matches",
          [g.members for g in group(sn, neg).selected], [("1::para-0", "2::para-0")])
    mixed = ["ceiling on credit", "ceiling on credit", "bank finance"]
    sm = index(mixed).score(query_tokens("ceiling bank"))
    check("a rarer matching term outranks a negative-scoring common one; both are kept",
          [g.members for g in group(sm, mixed).selected], [("3::para-0",), ("1::para-0", "2::para-0")])
    check("no-match on a homogeneous collection is still an empty list",
          idx.score(query_tokens("xylophone")), [])

    extra = homo + ["ceiling ceiling ceiling", "credit to banks"] * 20
    ents = [mk(f"{i}::para-0", i, t, [(D(2020, 1, 1), None)] if i < 4 else [(D(2001, 1, 1), D(2002, 1, 1))])
            for i, t in enumerate(extra, 1)]
    el = sorted(e.entry_id for e in ents if e.covers(D(2021, 1, 1), CFG))
    tok = {e.entry_id: tokenize(e.text) for e in ents}
    check("adding 40 excluded entries leaves the negative scores and their order unchanged",
          EligibleBM25(el, [tok[k] for k in el], P).score(query_tokens("ceiling")), s)
    check("repeated scoring is identical", index(homo).score(query_tokens("ceiling")), s)


if __name__ == "__main__":
    sys.exit(main())
