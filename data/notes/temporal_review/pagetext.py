"""The text of a saved page in data/raw/, one paragraph or table row on a line, and the place of a quotation in it. Reads nothing else."""
import hashlib, pathlib, re
from bs4 import BeautifulSoup
ROOT = pathlib.Path(__file__).resolve().parents[3]
_cache = {}


def norm(s):
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ").replace("\ufffd", "?")
    return re.sub(r"\s+", " ", s).strip()


def path(doc):
    found = sorted((ROOT / "data/raw").rglob(f"{doc}.html"))
    if len(found) != 1:
        raise ValueError(f"{doc}: {len(found)} saved pages")
    return found[0]


def page(doc):
    """(normalised text of the whole page, sha256 of the file, relative path)"""
    if doc not in _cache:
        p = path(doc); b = p.read_bytes()
        soup = BeautifulSoup(b.decode("utf-8", errors="replace"), "html.parser")
        for t in soup(["script", "style"]):
            t.decompose()
        _cache[doc] = (norm(soup.get_text(" ")), hashlib.sha256(b).hexdigest(), p.relative_to(ROOT).as_posix())
    return _cache[doc]


squash = lambda s: re.sub(r"[\W_]+", "", norm(s)).lower()


def find(doc, quote):
    """Character offsets of a quotation in the page text. Spaces and punctuation are ignored, letters and digits are not."""
    t = page(doc)[0]
    pos = [i for i, c in enumerate(t) if c.isalnum()]
    flat = "".join(t[i].lower()[0] for i in pos)
    q, out, i = squash(quote), [], -1
    while q and (i := flat.find(q, i + 1)) >= 0:
        out.append((pos[i], pos[i + len(q) - 1] + 1))
    return out
