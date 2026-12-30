"""Example traces of the pipeline with stand-ins for all three models. They show the form of a trace, not the quality of an answer.

    bash tests/offline/guarded.sh traces tests/offline/make_traces.py FOLDER
"""
import json
import pathlib
import sys

from src import pipeline as P
from src import pipeline_config as PC
from src import trace as T
from src.generate import component2 as C2
from src.generate import evidence_v3 as E3
from src.generate import record_names as RN
from src.generate import runtime as RT
from src.retrieve import rerank as RR
from tests.rig_v4 import REF, Rig
from tests.test_pipeline import Reranks

NOTE = "Made offline: saved vectors instead of the question encoder, a stand-in reranker, a prepared output instead of the language model."
EMPTY = json.dumps({"claims": [], "conflicts": [], "limits": [], "not_answered": []})
RELAX = "The above dispensation shall be applicable to securitisation/assignment transactions carried out during a period of six months from the date of issuance of this circular."
CASES = (("1-one-day", "What relaxation of the minimum holding period applied to NBFC securitisation on 15 September 2019?", "11422::docu-0", RELAX),
         ("2-current", "What is the current liquidity coverage ratio requirement for NBFCs?", "12957::", None),
         ("3-comparison-open-validity", "How did the liquidity support of the special purpose vehicle for NBFCs differ between 1 March 2009 and 1 June 2012?", "4845::docu-0", None),
         ("4-relationship", "Which circular replaced RBI/2022-23/111?", "11422::docu-0", None),
         ("5-date-not-read", "What holding period applied from 1 July to 30 September 2021?", "11422::docu-0", None),
         ("6-skipped", "What was the liquidity rule for NBFCs on 1 January 1950?", "11422::docu-0", None),
         ("7-safety-stop", "What relaxation of the minimum holding period applied to NBFC securitisation on 15 September 2019?", "11422::docu-0", "STOP"))


class Prepared:
    def __init__(self, sentence):
        self.sentence = sentence

    def generate(self, request):
        if self.sentence == "STOP":
            return C2.Generation("safety_stop", "", None, "safety_interruption", "invented: watchdog tripped", "invented: watchdog tripped")
        if not self.sentence:
            return C2.Generation("completed", EMPTY, "stop")
        ids = request["format"]["properties"]["claims"]["items"]["properties"]["cites"]["items"]["enum"]
        return C2.Generation("completed", json.dumps({"claims": [{"cites": [self.pick(ids)], "text": self.sentence}], "conflicts": [], "limits": [], "not_answered": []}), "stop")

    def describe(self):
        return {"runtime": "simulated", "version": RT.RUNTIME_VERSION}


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    rig, scorer = Rig(), None
    scorer = Reranks(rig.rcfg.max_length)
    reranker, cfg = RR.Reranker(scorer, rig.rcfg), PC.resolve("final")
    parts = P.configured(P.Parts(rig.data, rig.retriever, rig.graph, rig.registry, rig.acfg, rig.ecfg, rig.scope, E3.registries(), E3.qualified(), RN.catalogue(), P.identities(), rig.rcfg.to_dict()), cfg)
    for name, q, about, sentence in CASES:
        about = about if about in rig.hash else next(i for i in rig.hash if i.startswith(about))
        rig.about(about)
        scorer.about = rig.data.text_of[about]
        rt = Prepared(sentence)
        rt.pick = lambda ids: next(c["citation_id"] for card in rt.cards for c in card["citations"] if c["entry_id"] == about)
        p = P.Pipeline(cfg, parts, rt, lambda s5: (reranker.rerank(s5, rig.data).result, []), trace_folder=None)
        prepare = P.C2.prepare
        P.C2.prepare = lambda b, *a: setattr(rt, "cards", b["cards"]) or prepare(b, *a)
        try:
            r = p.ask(q, reference_date=REF)
        finally:
            P.C2.prepare = prepare
        found = T.check(r["trace"])
        (folder / f"{name}.json").write_text(json.dumps({"note": NOTE, **r["trace"]}, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print(name, r["outcome"], r["code"], {s["stage"]: s["status"] for s in r["trace"]["stages"] if s["status"] != "ran"}, round((folder / f"{name}.json").stat().st_size / 1024), "KB", found)


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
