"""Every file of every protected list and freeze record against its hash, except evaluation files, which are counted and never opened.

    bash tests/offline/guarded.sh protected tests/offline/verify_protected.py [report.json]
"""
import hashlib
import json
import pathlib
import re
import sys

import sitecustomize as G

ROOT = pathlib.Path(__file__).resolve().parents[2]
LISTS = sorted((ROOT / "data/benchmark/manifests").glob("protected-*")) + [ROOT / "data/benchmark/s8b/protected_manifest.json"] + sorted((ROOT / "data/benchmark/s8b").glob("*/*freeze.json"))


MOVED = {"data/benchmark/s8b/r7.1/run_guard/used/STOP": "data/benchmark/s8b/r7.2/stop-file-relocation.json"}      # moved with approval; the record says where


def entries(p):
    if p.suffix == ".sha256":
        return [(m[2], m[1]) for m in re.finditer(r"^([0-9a-f]{64}) [ *](.+)$", p.read_text(encoding="utf-8"), re.M)]
    out = []

    def walk(x, name=None):
        if isinstance(x, dict):
            if isinstance(x.get("sha256"), str) and isinstance(x.get("path"), str):
                out.append((x["path"], x["sha256"]))
                return
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) and name and ("/" in name or (ROOT / name).is_file()):
            out.append((name, x))
    walk(json.loads(p.read_text(encoding="utf-8")))
    return out


def main():
    seen, report = {}, {}
    for p in LISTS:
        r = report[p.relative_to(ROOT).as_posix()] = {"entries": 0, "same": 0, "not_opened": 0, "changed": [], "missing": []}
        for f, want in entries(p):
            r["entries"] += 1
            f = f if p.name != "protected_manifest.json" else (p.parent / f).relative_to(ROOT).as_posix()
            if f in MOVED and not (ROOT / f).exists():
                r["moved"] = [f, MOVED[f]]
                continue
            q = ROOT / f
            if G.refused(q):
                r["not_opened"] += 1
                continue
            if f not in seen:
                seen[f] = hashlib.sha256(q.read_bytes()).hexdigest() if q.exists() else None
            if seen[f] is None:
                r["missing"].append(f)
            elif seen[f] != want:
                r["changed"].append(f)
            else:
                r["same"] += 1
    bad = 0
    for n, r in report.items():
        bad += len(r["changed"]) + len(r["missing"])
        print(f"{n}: {r['entries']} entries, {r['same']} same, {r['not_opened']} not opened, changed {r['changed'][:6]}, missing {r['missing'][:6]}" + (f", moved: {r['moved'][0]}" if "moved" in r else ""))
    print(f"{len(seen)} different files checked; {bad} differences")
    if len(sys.argv) > 1:
        pathlib.Path(sys.argv[1]).write_text(json.dumps({"files_checked": len(seen), "differences": bad, "lists": report}, indent=1), encoding="utf-8")
    return bad == 0


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
