"""Hashes of the handoff: its files, the tools, the saved pages and the inputs. make_manifest.py [--check]"""
import hashlib, json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); import pagetext as T
R = T.ROOT; sha = lambda p: hashlib.sha256((R / p).read_bytes()).hexdigest()
rel = lambda p: p.relative_to(R).as_posix()
OUT = HERE / "handoff/manifest.json"
ids = [json.loads(x)["document_id"] for x in (HERE / "handoff/1-source-first/source_packet.jsonl").read_text(encoding="utf-8").splitlines()]
made = sorted(rel(p) for p in HERE.rglob("*") if p.is_file() and p != OUT and "__pycache__" not in p.parts)
inputs = ["data/notes/temporal_review_inventory.json", "data/notes/temporal_status_review.json", "src/parse/measure_temporal_status.py", "src/parse/plan_temporary_review.py", "data/parsed/documents.jsonl", "data/parsed/live_documents.jsonl",
          "data/parsed/chunks.jsonl", "data/parsed/live_chunks.jsonl", "data/parsed/temporary_validity.jsonl", "data/graph/regulatory_status.jsonl", "data/index/v3/search_entries.jsonl", "data/lists/withdrawn_dor.csv", "data/lists/withdrawn_dos.csv", "data/lists/withdrawn_rra2.csv", "data/lists/version_index.csv"]
out = {"what": "SHA-256 of the handoff for the independent reading", "made_here": {p: sha(p) for p in made}, "inputs_unchanged": {p: sha(p) for p in inputs},
       "saved_pages_of_the_76": {str(i): {"page": T.page(i)[2], "sha256": T.page(i)[1]} for i in sorted(ids)},
       "other_pages_quoted_or_compared": {p: sha(p) for p in [T.page(4845)[2], T.page(4716)[2], "data/raw/live_versions/12952_209.html"]}}
text = json.dumps(out, indent=1) + "\n"
if "--check" in sys.argv:
    ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text; print("current" if ok else "DIFFERS"); sys.exit(not ok)
OUT.write_text(text, encoding="utf-8", newline="\n"); print(len(made), "files,", len(ids), "pages")
for p in made: print(out["made_here"][p], p)
