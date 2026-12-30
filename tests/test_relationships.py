"""Extraction and classification of relationships (corrections.md C18-C21).

Runs the extractors and the builder on small synthetic inputs and on the cached
pages where each defect was found. The saved JSON is only checked at the end,
against a fresh build.

    ./venv/Scripts/python.exe -m tests.test_relationships
"""
import json
import pathlib
import sys

from bs4 import BeautifulSoup

sys.path.insert(0, ".")
from src.graph.build_relationships import build, load_inputs, load_reviewed   # noqa: E402
from src.graph.extract_relations import from_annex_links, from_prose          # noqa: E402
from src.graph.refs import OfficialList, instrument_key                       # noqa: E402

RAW = pathlib.Path("data/raw/circulars")
FAILURES = []


def check(label, got, want=True):
    ok = got == want
    print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        FAILURES.append(label)


def annex(heading, rows, doc_id=1):
    body = "".join(f"<tr>{''.join(f'<td>{c}</td>' for c in r)}</tr>" for r in rows)
    return from_annex_links(doc_id, BeautifulSoup(
        f'<div id="NotificationUser"><table class="td"><p class="head">{heading}</p><table>'
        f"<tr><td>S.No.</td><td>Circular No.</td><td>Date</td></tr>{body}</table></table></div>", "lxml"))


def link(i, text):
    return f'<a href="/Scripts/NotificationUser.aspx?Id={i}&Mode=0">{text}</a>'


# --- a tiny world for the builder -----------------------------------------

def doc(i, issued, **kw):
    return {"id": i, "issue_date": issued, "era": "x", "rbi_ref": f"RBI/{i}", "dept_ref": None,
            "text": "", "title": "", **kw}


def com(i, status="stated", eff="2020-01-01", **kw):
    return {"doc_id": i, "effective_date_status": status, "default_effective_from": eff, **kw}


def edge(sup, by, source="annex_link", rtype="replaces", scope="whole", **kw):
    return {"source": source, "superseded_id": sup, "superseding_id": by, "relation_type": rtype,
            "scope": scope, "evidence": "quoted words", "target_ref": None, "resolved": True, **kw}


def run(edges, status="stated", titles=None, official=(), **com_kw):
    docs = {1: doc(1, "2010-01-01"), 2: doc(2, "2020-01-01"), 3: doc(3, "2021-01-01")}
    coms = {i: com(i, status, **com_kw) for i in docs}
    return build(edges, docs, coms, titles or {}, OfficialList(official))


def main():
    print("=== a reference is the same instrument however RBI punctuates it ===")
    k = instrument_key
    check("slash or hyphen before the year", k("Notification No.DFC.118/DG(SPT)/98 dated January 31, 1998"),
          k("NO.DFC.118/DG(SPT)-98"))
    check("RBI's '193 dated DG (VL)-2007'", k("NOTIFICATIONNO.DNBS.193DATEDDG(VL)-2007DATEDFEBRUA"),
          k("Notification No.DNBS.193.DG(VL)-2007"))
    check("circular punctuation and long year", k("DNBS (PD) CC No. 134/03.10.001/2008-2009"),
          k("DNBS.(PD).C.C.No.134/03.10.001/2008-09"))
    check("RBI/ prefix ignored", k("RBI/2012-13/199 DBOD.BP.BC.No.40/21.04.172/2012-13"),
          k("DBOD.BP.BC.No.40/21.04.172/2012-13"))
    check("misprinted 1920 is 192", k("Notification No. DNBS. 1920/DG (VL)-2007"),
          k("Notification No.DNBS.192/DG (VL)-2007"))
    check("DFC.118 is not DFC.119", k("DFC.118/DG(SPT)-98") != k("DFC.119/DG(SPT)-98"))
    check("CC 19 is not CC 193", k("DNBS.PD.CC.No.19/03.02.01/2010-11") != k("DNBS.PD.CC.No.193/03.02.01/2010-11"))
    check("a bare number identifies nothing", k("Notification No.127"), None)
    check("empty reference", k(None), None)

    print("\n=== annex headings decide the relationship type ===")
    one = [["1.", link(7777, "DNBS.CC.PD.No.250/03.10.01/2011-12"), "02.12.2011"]]
    for heading, want in (("Annex III: List of circulars to be repealed", ("replaces", "whole")),
                          ("List of Circulars or part thereof repealed with the issuance of Master Direction",
                           ("replaces", "unspecified")),
                          ("List of Circulars Consolidated in the Master Circular", ("consolidates", "unspecified")),
                          ("List of Circulars", ("consolidates", "unspecified"))):
        check(heading[:60], [(e["relation_type"], e["scope"]) for e in annex(heading, one)], [want])
    check("the row's date is read", [e["target_date"] for e in annex("Annex", one)], ["2011-12-02"])
    check("dotted dates are day first", [e["target_date"] for e in annex("Annex", [
        ["1.", link(12382, "DOR.CRE.REC.66/21.07.001/2022-23"), "02.09.2022"]])], ["2022-09-02"])
    check("a link with no visible text is not evidence", annex("Annex", [["1.", link(8368, ""), "21-Aug-14"]]), [])
    unlinked = [["1.", "DOS.CO.FMG.No.S96/23.04.001/ 2022-23", "06-06-2022"]]
    got = annex("List of Circulars Repealed", unlinked)
    check("an unlinked repeal row is still a repeal", [(e["source"], e["superseded_id"]) for e in got],
          [("annex_row", None)])
    check("12704: three unlinked repeals", len(from_annex_links(12704, BeautifulSoup(
        (RAW / "12704.html").read_text(encoding="utf-8"), "lxml"))), 3)

    print("\n=== phrases decide the relationship type ===")
    def prose(text):
        return [(e["relation_type"], e["scope"], instrument_key(e["target_ref"]))
                for e in from_prose(1, text) if e["resolved"]]
    ref = "Notification No.DFC.118/DG(SPT)-98 dated January 31, 1998"
    check("stands amended", prose(f"directions contained in {ref} shall stand amended"), [("amends", "part", k(ref))])
    check("partial modification", prose(f"in partial modification of {ref}, the Bank"), [("amends", "part", k(ref))])
    check("in supersession of", prose(f"in supersession of {ref}, the Bank"), [("replaces", "whole", k(ref))])
    prev = "Previous guidelines superceded Master circular No. RBI/2007-08/52 " \
           "DBOD.BP.BC.No.13/08.12.01/2007-2008 dated July 1, 2007"
    check("'Previous guidelines superceded'", prose(prev),
          [("replaces", "whole", k("DBOD.BP.BC.No.13/08.12.01/2007-08"))])
    text = ("in supersession of said Directions the new Directions are being issued vide Notification No. "
            "DNBS(PD)201/DG(VL)/2008 dated September 18, 2008. RESERVE BANK OF INDIA Notification No. DNBS. 201 "
            "/DG(VL)-2008 dated September 18, 2008. The Reserve Bank of India, having considered")
    check("4494: a document never supersedes its own notification", prose(text), [])

    print("\n=== classification ===")
    r = run([edge(1, 2)])[0]
    check("direction: 2 replaces 1", (r["superseded_id"], r["superseding_id"]), (1, 2))
    check("whole replacement with a stated date closes the document",
          (r["closes_superseded"], r["closing_date"], r["date_basis"]), (True, "2020-01-01", "stated"))
    for rt, sc in (("amends", "part"), ("consolidates", "unspecified"),
                   ("partially_withdraws", "part"), ("replaces", "unspecified")):
        r = run([edge(1, 2, rtype=rt, scope=sc)])[0]
        check(f"{rt}/{sc} never closes the document", (r["closes_superseded"], r["closing_date"]), (False, None))
    r = run([edge(1, 2, source="prose")], titles={2: "Master Circular - Something"})[0]
    check("a reprint does not replace", (r["attribution"], r["closes_superseded"], r["date_basis"]),
          ("reprinted", False, "inherited_from_older_instrument"))
    r = run([edge(1, 2, source="prose", phrase="previous_guidelines")],
            titles={2: "Master Circular - Something"})[0]
    check("but a Master Circular's own 'previous guidelines' line does", r["attribution"], "direct")

    print("\n=== effective-date provenance ===")
    for status, want in (("stated", "stated"), ("assumed_issue_date", "assumed_from_issue_date"),
                         ("restated", "inherited_from_older_instrument"),
                         ("publication_date_unknown", "publication_date_unavailable"),
                         ("issue_date_unknown", "unknown"), ("unparsed_clause", "unknown"),
                         ("multiple", "multiple_stated")):
        r = run([edge(1, 2)], status=status)[0]
        check(f"{status} -> {want}", r["date_basis"], want)
        check(f"  closing date only if stated", r["closing_date"] is not None, status == "stated")
    r = run([edge(1, 2)], status="issue_date_unknown", eff=None)[0]
    check("a missing date stays missing", (r["effective_from"], r["closing_date"]), (None, None))
    r = run([edge(1, 2)], status="multiple", stated_dates=["2020-01-01", "2020-06-01"])[0]
    check("several dates are all kept", r["stated_dates"], ["2020-01-01", "2020-06-01"])
    r = run([edge(3, 2, rtype="consolidates")])[0]
    check("absorbed after issue: date unknown", (r["superseded_issued_later"], r["date_basis"]), (True, "unknown"))

    print("\n=== duplicates and evidence ===")
    rs = run([edge(1, 2, target_ref="A1", evidence="first"), edge(1, 2, target_ref="A2", evidence="second"),
              edge(1, 2, source="banner_link", evidence="banner")])
    check("one record per pair and type", len(rs), 1)
    check("every quote kept", [e["evidence"] for e in rs[0]["evidence_items"]], ["first", "second", "banner"])
    check("every reference kept", rs[0]["superseded_refs"], ["A1", "A2"])
    check("sources listed", rs[0]["all_sources"], ["annex_link", "banner_link"])
    check("amending and replacing are separate records",
          sorted(r["relation_type"] for r in run([edge(1, 2), edge(1, 2, rtype="amends", scope="part")])),
          ["amends", "replaces"])
    n = "Notification No.DFC.118/DG(SPT)-98"
    check("two spellings of one reference are one record",
          len(run([edge(None, 2, source="prose", target_ref=n), edge(None, 2, source="prose",
                   target_ref="NO.DFC.118/DG(SPT)/98")])), 1)
    check("unresolved statements make no record", run([edge(None, 2, resolved=False)]), [])

    print("\n=== the official list: agreement and disagreement are both recorded ===")
    row = {"circular_number": n, "date_iso": "1998-01-31", "doc_id": 1, "url": ""}
    r = run([edge(None, 2, source="prose", target_ref="NO.DFC.118/DG(SPT)/98")], official=[row])[0]
    check("reference resolved to an id through the list", (r["superseded_id"], r["superseded_id_source"]),
          (1, "official_list"))
    check("absent is flagged", run([edge(1, 2)])[0]["source_disagreement"], "absent_from_official_list")
    other = {**row, "doc_id": 9}
    r = run([edge(1, 2, target_ref=n)], official=[other])[0]
    check("link and reference naming different documents", (r["superseded_id"], r["source_disagreement"],
          r["reference_names_id"], r["closes_superseded"]), (1, "link_and_reference_differ", 9, False))

    # RBI used CC.No.8/SCRC/10.30.000/2007-08 twice: 2 July 2007 (doc 3628) and
    # 5 March 2008 (doc 4071). 12669 lists the second.
    r = run([edge(1, 2, target_ref=n, target_date="1999-05-05")], official=[other])[0]
    check("a reused number with another date is another circular",
          (r["on_official_list"], r["source_disagreement"], r["closes_superseded"]),
          (False, "absent_from_official_list", True))
    check("and is not resolved to it", run([edge(None, 2, source="annex_row", target_ref=n,
          target_date="1999-05-05")], official=[row])[0]["superseded_id"], None)

    print("\n=== reviewed relationships must quote the page ===")
    good = {"superseding_id": 2, "superseded_id": 1, "superseded_ref": None, "superseded_title": None,
            "relation_type": "amends", "scope": "part", "provision": "para 4", "quote": "para  4 is amended",
            "identified_by": "test"}
    texts = {2: doc(2, None, text="So para 4 is amended today")}
    check("quote found", len(load_reviewed([good], texts)), 1)
    try:
        load_reviewed([{**good, "quote": "para 5 is amended"}], texts)
        check("invented quote rejected", False)
    except ValueError:
        check("invented quote rejected", True)

    print("\n=== the real corpus ===")
    rels = build(**load_inputs())
    by = {(r["superseded_id"], r["superseding_id"], r["relation_type"]): r for r in rels}
    for a in (11920, 12382, 12514):
        check(f"12848 replaces {a} from 2025-05-08", by[a, 12848, "replaces"]["closing_date"], "2025-05-08")
    check("10621 replaces 4494", by[4494, 10621, "replaces"]["closing_date"], "2016-09-29")
    check("10622's misdated row is 7323", by[7323, 10622, "replaces"]["scope"], "unspecified")
    check("12719 withdraws one paragraph of 12030",
          (by[12030, 12719, "partially_withdraws"]["provision"],
           by[12030, 12719, "partially_withdraws"]["closes_superseded"]), ("para 40", False))
    check("9843 -> 8994 -> 8115 -> 7395 annual chain",
          all((a, b, "replaces") in by for a, b in ((7395, 8115), (8115, 8994), (8994, 9843))))
    check("the only wrong link is 7394's", [(r["superseding_id"], r["superseded_id"], r["reference_names_id"])
          for r in rels if r["reference_names_id"]], [(7394, 6242, 6196)])
    print("\n=== decisions of 2026-12-21 (findings.md F13) ===")
    r = by[10622, 12704, "replaces"]
    check("12704 replaces 10622, date only assumed", (r["scope"], r["closes_superseded"], r["effective_from"],
          r["date_basis"], r["closing_date"]), ("whole", True, "2024-07-15", "assumed_from_issue_date", None))
    check("10622 -> 9824 is not an edge", [k for k in by if k[0] == 9824 and k[1] == 10622], [])
    cand = [json.loads(l) for l in open("data/graph/unresolved_candidates.jsonl", encoding="utf-8")]
    check("it is kept as an unresolved candidate", [(c["superseded_id"], c["superseding_id"], c["status"],
          c["closes_superseded"]) for c in cand], [(9824, 10622, "unresolved", False)])
    amended = [(1113, 709), (6857, 9651)]
    check("709 amends 1113 and 9651 amends 6857", all((a, b, "amends") in by for a, b in amended))
    check("709's rule starts on 2003-03-31", by[1113, 709, "amends"]["provision_effective_from"], "2003-03-31")
    for b in (7778, 8600):
        check(f"{b} amends the two 2007 Directions", sum(r["superseding_id"] == b and r["relation_type"] == "amends"
              and any(n in (r["superseded_ref"] or "") for n in ("192", "193")) for r in rels), 2)
    check("only a complete, direct replacement ends a document", {(r["relation_type"], r["scope"], r["attribution"])
          for r in rels if r["closes_superseded"]}, {("replaces", "whole", "direct")})
    ext = [json.loads(l) for l in open("data/graph/external_references.jsonl", encoding="utf-8")]
    check("12079's 15 older circulars are kept outside the graph",
          (len(ext), {e["in_graph"] for e in ext}, [r for r in rels if r["superseding_id"] == 12079]),
          (15, {False}, []))
    check("no self-reference", [r["superseding_id"] for r in rels if r["superseded_id"] == r["superseding_id"]], [])
    check("C16's five dates", sorted((r["superseding_id"], r["effective_from"]) for r in rels
          if r["superseding_id"] in (419, 632, 1281)),
          [(419, "2001-06-27"), (632, "2002-03-31")] + [(1281, "2003-07-31")] * 3)
    saved = [json.loads(l) for l in open("data/graph/relationships.jsonl", encoding="utf-8")]
    check("saved file is what the code builds", saved == rels)

    print("\nPASS" if not FAILURES else f"\nFAIL ({len(FAILURES)})")
    return not FAILURES


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
