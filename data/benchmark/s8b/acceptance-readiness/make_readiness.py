"""Readiness records for the ten runs on frozen r6. Loads a tokenizer and no model. Changes no frozen or authored file.

    python data/benchmark/s8b/acceptance-readiness/make_readiness.py      # refuses to overwrite its records

The frozen runner looks for the cases in `s8b/independent-cases/`; they were delivered in `s8b/independent-acceptance/`.
Here the folder is replaced in this process only.
"""
import datetime, hashlib, json, re, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
opened = []
sys.addaudithook(lambda e, a: opened.append(str(a[0])) if e == "open" else None)

from src.generate import benchmark_generation as BG, benchmark_runner as BR, benchmark_runner_r6 as R, case_loader as CL, benchmark_pins_r6 as P

OUT, PKG = Path(__file__).parent, BR.S8B / "independent-acceptance"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
text_sha = lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()
NS = [f"N0{i}" for i in range(1, 9)]
ORDER = ["B09", *NS, "B01"]


def save(name, obj):
    with open(OUT / name, "x", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def kept(case, q):
    """Compares the author's file with the text that the model reads. {check: list of what is missing}"""
    t = q["messages"][1]["content"]
    lines, bad = t.split("\n"), {}
    def need(check, what, ok):
        bad.setdefault(check, [])
        if not ok:
            bad[check].append(what)
    quote = lambda s: json.dumps(s, ensure_ascii=False)
    row = lambda *parts: any(all(p in ln for p in parts) for ln in lines)
    question = case["question"]
    need("question", "text", row("question " + quote(question["text"])))
    for k, role in (("date", "asked_date"), ("first_period", "first_period"), ("second_period", "second_period")):
        if question[k]:
            need("periods", k, row(f"period {role} {question[k]['first']} {question[k]['last']}"))
    for g in question["groups"]:
        need("asked_groups", g["group"], row("asked ", f"group {g['group']} positive"))
    offered = next(ln for ln in lines if ln.startswith("can_cite ")).split()[1:]
    n = {"E": 0, "R": len(case["records"]["relationships"]), "W": len(case["records"]["withdrawals"])}
    where = {"asked_date": "asked_date", "first_period": "first_period", "second_period": "second_period"}
    by = {c["id"]: c for c in case["circulars"]}
    for c in case["circulars"]:
        d = [str(c["number"]), quote(c["title"]), quote(c["reference"]), "issued " + c["issued"]]
        need("circular_identity", c["id"], row(*d))
        a = c["applicability"]
        if a:
            need("applicability_words", c["id"], row("whom_it_covers", quote(a["text"])))
            for x in a["covers"]:
                need("applicability_groups", f"{c['id']}: {x['group']}", row(*d, "covers_part " + x["group"] + " " + quote(x["condition"])) if x["condition"] else row(*d, "covers ") and x["group"] in re.search(r"covers ([a-z ]+?) \|", next(ln for ln in lines if d[1] in ln))[1].split())
        for p in c["passages"]:
            n["E"] += 1
            m = re.search(r"<<<(P\d+) (\w+)\n" + re.escape(p["text"]) + r"\n\1 \2>>>", t)
            need("exact_passage", p["id"], m)
            i = next((j for j, ln in enumerate(lines) if ln.startswith("<<<") and lines[j + 1] == p["text"]), None)
            head, cite = lines[i - 2], lines[i - 1]
            need("passage_clause", p["id"], quote(p["clause"]) in cite and cite.startswith("E") and f"document {c['number']}" in cite)
            for u in p["use"]:
                need("passage_role", p["id"], where[u["period"]] in head and {"rule_text": "rule_text_for_this_period", "background": "background_only"}[u["role"]] in head)
            doc = next(ln for ln in lines if d[1] in ln)
            need("start_date", p["id"], (f"start_date {p['start']['day']} established" if p["start"]["known"] == "established" else "start_date not_established assumed_from_the_issue_date") in doc)
            if p["end_of_use"]:
                need("end_of_use", p["id"], "used_until " + p["end_of_use"] in doc + cite)
            if p["defect"]:
                w = next((ln for ln in lines if ln.startswith("source_warning ")), "")
                need("source_warning", p["id"], "has_source_warning" in cite and all(quote(s) in w for s in (p["defect"]["what_is_wrong"], p["defect"]["disclose"], *(x["quote"] for x in p["defect"]["words"]))) and "unresolved" in w)
    for r in case["records"]["relationships"]:
        x, y = by[r["acting"]], by[r["affected"]["circular"]]
        rep = r["type"] == "replacement"
        need("relationship", r["id"], row(f"{r['type']} | {'replacing' if rep else 'later'}_circular {x['number']} ", f"{'replaced' if rep else 'earlier'}_circular {y['number']} ", "states_direct_replacement " + ("yes" if rep else "no"),
                                          "_date " + (f"{r['date']['day']} established" if r["date"]["known"] == "established" else "not_established")))
    for w in case["records"]["withdrawals"]:
        need("withdrawal", w["id"], row("withdrawal ", f"document {by[w['circular']]['number']}", f"withdrawn_on {w['day']}", "names_no_replacement"))
    for k, want in n.items():
        ids = [i for i in offered if i[0] == k]
        need("citation_ids", k, len(set(ids)) == len(ids) == want and all(any(ln.startswith(("relationship " + i, "withdrawal " + i, i + " document")) for ln in lines) for i in ids))
    return bad


def strings(o):
    if isinstance(o, dict):
        return [s for v in o.values() for s in strings(v)]
    return [s for v in o for s in strings(v)] if isinstance(o, list) else [o] if isinstance(o, str) else []


def leaks(expected, case_text, everything):
    """Texts of the expectation, whole or as a run of seven words, that the model would read and that the case file does not hold."""
    norm = lambda s: re.sub(r"\W+", " ", s.lower()).strip()
    have, own, out = norm(everything), norm(case_text), []
    for s in strings(expected):
        w = norm(s).split()
        runs = [" ".join(w)] if 3 <= len(w) < 7 else [" ".join(w[i:i + 7]) for i in range(len(w) - 6)]
        out += [r for r in runs if r in have and r not in own]
    return sorted(set(out))


def main():
    assert P.PINS == (), "something is pinned"
    unpatched = None
    try:
        R.request("4B-R6-N01")
    except BR.Refused as e:
        unpatched = str(e)
    before = {p.name: sha(p) for p in sorted(PKG.iterdir())}
    record = {k: h for k, h in re.findall(r"`(N0\d\.\w+\.json)` \| `([0-9a-f]{64})`", (PKG / "authoring-report.md").read_text(encoding="utf-8"))}
    with tempfile.TemporaryDirectory() as tmp:                 # the case files alone, without any expectation
        for c in NS:
            shutil.copyfile(PKG / f"{c}.case.json", Path(tmp) / f"{c}.case.json")
        R.CASES = Path(tmp)
        alone = {c: BG._sha(R.request(f"4B-R6-{c}")["messages"]) for c in NS}
    R.CASES = PKG
    del opened[:]
    qs = {c: R.request(f"4B-R6-{c}") for c in ORDER}
    read = [p for p in opened if "expected" in p or "authoring-report" in p]

    stored = BR._json(R.R6 / "tokens.json")["cases"]
    inputs, requests, loader = [], [], {}
    for c in ORDER:
        q = qs[c]
        body = BG.chat_body(q["messages"], q["num_ctx"], model=q["model"], format=q["format"])
        rendered = BG.chatml(q["messages"])
        row = {"run_id": q["run_id"], "kind": "regression" if c[0] == "B" else "independent", "model": q["model"], "rendered_prompt_sha256": text_sha(rendered), "messages_sha256": BG._sha(q["messages"]),
               "request_body_sha256": BG._sha(body), "output_schema": {"version": q["contract"]["answer_schema"], "format_sha256": BG._sha(q["format"])},
               "evidence_sha256": BG._sha(q["evidence"]), "generation_input_sha256": q["generation_input_sha256"],
               "case_file_sha256": q["case_file_sha256"], "expectation_file_sha256": R._expectation_sha(c),
               "prompt_tokens": q["prompt_tokens"], "output_allowance": BR.OUTPUT_ALLOWANCE, "safety_allowance": BR.CONTEXT_SAFETY,
               "tokens_needed": q["prompt_tokens"] + BR.OUTPUT_ALLOWANCE + BR.CONTEXT_SAFETY, "num_ctx": q["num_ctx"],
               "minimum_free_mib": BR.environment(q["model"])["limits"][q["num_ctx"]], "contract": q["contract"]}
        if c[0] == "B":
            row["same_as_the_frozen_r6_record"] = (stored[c]["prompt_tokens"], stored[c]["num_ctx"]) == (q["prompt_tokens"], q["num_ctx"])
        inputs.append(row)
        requests.append({"run_id": q["run_id"], "body": body, "rendered_prompt": rendered})
    for c in NS:
        q, path = qs[c], PKG / f"{c}.case.json"
        case, exp = json.loads(path.read_text(encoding="utf-8")), json.loads((PKG / f"{c}.expected.json").read_text(encoding="utf-8"))
        x = CL.load(path)
        everything = BG.chatml(q["messages"]) + json.dumps(q["format"], ensure_ascii=False)
        loader[c] = {"loaded": True, "loader_problems": [], "expectation_format_problems": CL.expectation_problems(exp, x),
                     "kept": {k: "all" if not v else v for k, v in kept(case, q).items()}, "sources": x["sources"], "scope_reader_differs": x["report"]["scope_reader_differs"],
                     "notes_shown_to_the_model": [ln for ln in q["messages"][1]["content"].split("\n") if ln.startswith("note ")],
                     "leaks": leaks(exp, path.read_text(encoding="utf-8"), everything), "same_request_without_the_expectation_file": alone[c] == BG._sha(q["messages"])}
    # Drafts. Neither is approved or pinned.
    pilot = R.draft(["4B-R6-B09"], "s8b-r6-pilot")
    rest = R.draft([f"4B-R6-{c}" for c in ORDER[1:]], "s8b-r6-acceptance")
    rest["runs"][0]["after"] = "4B-R6-B09"
    entries = pilot["runs"] + rest["runs"]
    against = {e["run_id"]: BR.request_problems(qs[e["case_id"]], e) for e in entries}
    refused = {}
    for e in entries:
        try:
            BR.authorised(e["run_id"])
        except BR.Refused as err:
            refused[e["run_id"]] = str(err)
    after = {p.name: sha(p) for p in sorted(PKG.iterdir())}
    save("prepared-requests.json", {"note": "exactly what would be sent. Nothing was sent", "requests": requests})
    save("draft-1-pilot.json", pilot)
    save("draft-2-acceptance.json", rest)
    save("readiness.json", {
        "record_id": "s8b-r6-readiness-1", "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "nature": "agent-level validation, offline. No generator, reranker or encoder was loaded. It is not independent human validation",
        "integrity": {"files_match_the_author": {k: before.get(k) == h for k, h in record.items()}, "files": before, "unchanged_by_this_validation": before == after,
                      "contract_freeze_sha256": sha(R.CONTRACT_FREEZE), "infrastructure_freeze_sha256": sha(R.INFRA_FREEZE),
                      "files_changed_since_the_freezes": R._changed({**BR._json(R.CONTRACT_FREEZE)["implementation"], **BR._json(R.CONTRACT_FREEZE)["specification"], **BR._json(R.INFRA_FREEZE)["files"]}),
                      "independence_limitation": "disclosed by the author: a first repository status check showed project file names before the restriction was read. Recorded as minor"},
        "runner_without_the_folder_change": unpatched, "expectation_or_report_files_opened_while_requests_were_built": read,
        "tokenizer": {**BG.TOKENIZER, "note": "the tokenizer and template verified for qwen3:4b-instruct on Ollama 0.40.26; nothing was measured on the runtime here"},
        "loader": loader, "inputs": inputs, "draft_entries_against_requests": against, "authorisation_state": refused})


if __name__ == "__main__":
    main()
