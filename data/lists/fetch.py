"""
Fetch RBI circular pages by document ID.

Usage:
    python fetch.py ../lists/pilot_ids.txt ../data/raw/circulars

Cached: a file that already exists is skipped, so re-running is free.
Rate limited to one request per 1.5s. Do not lower this.
"""
import sys, time, pathlib, requests
from tqdm import tqdm

HEADERS = {"User-Agent": "student-research-project/1.0"}
URL = "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id={}&Mode=0"

def fetch(doc_id, outdir):
    out = outdir / f"{doc_id}.html"
    if out.exists():
        return "cached"
    try:
        r = requests.get(URL.format(doc_id), headers=HEADERS, timeout=30)
        if r.status_code != 200:
            return f"http_{r.status_code}"
        # Decode explicitly. requests guesses the encoding from headers and
        # guessed ISO-8859-1 for pre-2002 pages, which leaves Windows-1252
        # punctuation as raw U+0080-U+009F control chars. UTF-8 first, cp1252
        # only if the bytes are not valid UTF-8.
        try:
            text = r.content.decode("utf-8")
        except UnicodeDecodeError:
            text = r.content.decode("cp1252", errors="replace")
        if len(text) < 2000:
            return "too_short"
        out.write_text(text, encoding="utf-8")
        return "ok"
    except Exception as e:
        return f"error:{type(e).__name__}"
    finally:
        # 1.5s applies to EVERY request, not just successful ones -- a run of
        # 404s must not turn into a burst of un-delayed requests.
        time.sleep(1.5)

if __name__ == "__main__":
    ids = pathlib.Path(sys.argv[1]).read_text().split()
    outdir = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "raw")
    outdir.mkdir(parents=True, exist_ok=True)

    log = []
    for doc_id in tqdm(ids):
        status = fetch(doc_id, outdir)
        log.append(f"{doc_id}\t{status}")
        if status not in ("ok", "cached"):
            tqdm.write(f"  {doc_id}: {status}")

    pathlib.Path("fetch_log.tsv").write_text("\n".join(log))
    ok = sum(1 for l in log if l.endswith(("ok", "cached")))
    print(f"\n{ok}/{len(ids)} fetched. See fetch_log.tsv for failures.")
