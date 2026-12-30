"""Keyword search for S5: a deterministic tokenizer for regulatory text, and BM25 over the entries
eligible on one date under one configuration.

Stage S5 of `data/notes/phase5_architecture_plan.md` (§4.D, superseded at S4 by "BM25 respects
the eligible collection"). In process, `rank_bm25.BM25Okapi`, no service.

**Statistics come only from the eligible set.** `EligibleBM25` is built from the entries eligible
on the segment's date, so IDF, average length and document count never see text that cannot be
shown on that date: never-eligible units, cut provision spans, withdrawn or not-yet-in-force
entries. Adding any number of ineligible entries to the collection cannot change an eligible
entry's score or rank (tested). One BM25 document per eligible ENTRY, not per distinct text: two
eligible entries with the same text are two documents, as they are two sources.

## The tokenizer (`tokenize`, version `TOKENIZER_VERSION`)

The same function reads entries and questions. Nothing is stemmed and no number is dropped.
Steps, in order:

1. Unicode NFKC (full-width digits, ligatures, non-breaking spaces).
2. **Reference keys.** Circular, notification and RBI references are found in the original
   casing and normalised with `src.graph.refs.instrument_key`, the project's one reference
   identity. Each adds a `ref:<key>` token, so `DNBS.PD. CC No. 85 / 03.02.089 /2006-07` in a
   2006 page and `DNBS.PD.CC No.85/03.02.089/2006-07` in a question are the same token.
3. **Dates** written with a month name (`May 8, 2025`, `September 02, 2022`, `8 May 2025`,
   `October 22 , 2009`, RBI's `Febraury`) and dotted day-first dates (`24.06.2020`) add a
   `date:YYYY-MM-DD` token. Invalid calendar dates add nothing. The words and numbers stay too.
4. Lower case. `₹`, `Rs.`, `Rs` and `INR` become `rs`. A number followed by `per cent`,
   `percent` or `%` becomes `<n>%` (`50 per cent` and `50%` are one token).
5. Grouped numbers lose their separators: `1,00,000` and `100,000` become `100000`. Only a whole
   grouped number (ending `,ddd`) is touched, so `30,2013` and `3,4` are not.
6. References are closed up: spaces around `/` between two alphanumerics, inside a year range
   (`2000- 01`), and after a department code's dot before a number (`DNBS. 193` to `dnbs.193`,
   CLAUDE.md §10).
7. **Quantities** add a joined token: `100 crore` adds `100crore`, `90 days` adds `90days`, and
   also lakh, million, billion, months and years (singular and plural are one unit).
8. **Words.** A compound token is a run of letters and digits joined by `.`, `/` or `-`,
   optionally followed by bracketed labels and `%`: `3.1(d)`, `non-banking`, `nbfcs-nd-si`,
   `2006-07`, `dbod.bp.bc.no.60/08.12.01/2007-08`, `50%`. The compound is a token, and so is
   each alphanumeric part inside it, and a label's base without its brackets (`3.1`). A plain
   word is one token.

The question is tokenized the same way. Then (`query_tokens`) English function words and
question words (`STOPWORDS`) are dropped, only when they are plain words, and repeats are
removed in first-seen order. Entries keep every token, so document statistics are unaltered.

**No-match cases.** An entry is a BM25 candidate only if it holds at least one of the query's
tokens and its score is above zero. A question with no usable token, or one whose tokens occur in
no eligible entry, gives an empty BM25 list, recorded as such: zero-score entries never fill it,
and fusion then uses the dense list alone (RRF treats a missing list as no votes).

**Reproducibility.** The eligible entries are sorted by entry id before the index is built, and
the query tokens are in a fixed order, so every score is computed in the same order of floating
point operations on every run. Ties are broken by stable identity in `fusion.py`.
"""
import re
import unicodedata
from dataclasses import dataclass
from datetime import date

from src.graph.refs import instrument_key

TOKENIZER_VERSION = "s5-tok-1"

_MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
           "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_MONTH = (r"(jan(?:uary)?|feb(?:ruary|raury)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
          r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_DATE_MDY = re.compile(r"\b" + _MONTH + r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?\s*,?\s*((?:19|20)\d{2})\b", re.I)
_DATE_DMY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+" + _MONTH + r"\.?\s*,?\s*((?:19|20)\d{2})\b", re.I)
_DATE_DOT = re.compile(r"(?<![\d.])(\d{1,2})\.(\d{1,2})\.((?:19|20)\d{2})(?![\d.])")

# References, in their printed form (case kept: instrument_key expects it).
_REF_RBI = re.compile(r"\bRBI\s*/\s*(?:[A-Z]{2,6}\s*/\s*)?\d{4}\s*-\s*\d{2,4}\s*/\s*\d{1,4}\b", re.I)
_REF_CIRCULAR = re.compile(
    r"\b[A-Z][A-Za-z]{1,7}(?:\s?[.(]\s?[A-Za-z()]{1,8}\)?)*\s?\.?\s?(?:No\s?\.?\s?)?"
    r"[SM]?\d{1,4}\s*/\s*[\d.]{2,14}\s*/\s*(?:19|20)\d{2}\s*-\s*\d{2,4}\b")
_REF_NOTIFICATION = re.compile(
    r"\b(?:DFC|DNBS|DNBR|DNBC)\s?(?:\([A-Z]+\))?\s?\.?\s?(?:No\s?\.?\s?)?\d{1,4}\s*/\s*"
    r"(?:[A-Z]{1,4}\s?\.?\s?)?(?:CGM|GM|DG|ED|PCGM|CGM-in-C)\s?\(?[A-Z.\s]{1,8}\)?\s*-?\s*/?\s*\d{2,4}\b")

_RUPEE = re.compile(r"₹\s*|\b(?:rs|inr)\b\.?\s*", re.I)
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:per\s*cent\b|percent\b|%)", re.I)
_GROUPED = re.compile(r"(?<![\d,.])\d{1,3}(?:,\d{2})*,\d{3}(?![\d,])")
_SLASH = re.compile(r"(?<=[a-z0-9)])\s*/\s*(?=[a-z0-9(])")
_YEAR_RANGE = re.compile(r"(?<=\b(?:19|20)\d{2})\s*-\s*(?=\d{2}\b)")
_CODE_DOT = re.compile(r"\b([a-z]{2,6})\.\s+(?=\d)")
_QUANTITY = re.compile(r"\b(\d+(?:\.\d+)?)\s*(crores?|lakhs?|lacs?|millions?|billions?|days?|"
                       r"months?|years?)\b")
_UNIT = {"crore": "crore", "crores": "crore", "lakh": "lakh", "lakhs": "lakh", "lac": "lakh",
         "lacs": "lakh", "million": "million", "millions": "million", "billion": "billion",
         "billions": "billion", "day": "days", "days": "days", "month": "months",
         "months": "months", "year": "years", "years": "years"}
_COMPOUND = re.compile(r"[a-z0-9]+(?:[./\-][a-z0-9]+)*(?:\([a-z0-9]{1,5}\))*%?")
_PART = re.compile(r"[a-z0-9]+")

STOPWORDS = frozenset("""
a an the of in on at to for from by with without about into onto over under as and or nor but
if then than so that this these those there here it its it's is are was were be been being am do
does did done doing have has had having can could should would will shall may might must
what which who whom whose when where why how whether any some all each every either neither
i me my we our us you your he she they them their his her
not no also just only very more most such same other another
please tell explain describe give show list say says said
""".split())


def _dates(text):
    out = []
    for m in _DATE_MDY.finditer(text):
        out.append((int(m[3]), _MONTHS[m[1].lower()[:3]], int(m[2])))
    for m in _DATE_DMY.finditer(text):
        out.append((int(m[3]), _MONTHS[m[2].lower()[:3]], int(m[1])))
    for m in _DATE_DOT.finditer(text):
        out.append((int(m[3]), int(m[2]), int(m[1])))      # day first (CLAUDE.md §9)
    toks = []
    for y, mo, d in out:
        try:
            toks.append("date:" + date(y, mo, d).isoformat())
        except ValueError:
            pass
    return toks


def _references(text):
    toks = []
    for rx in (_REF_RBI, _REF_CIRCULAR, _REF_NOTIFICATION):
        for m in rx.finditer(text):
            k = instrument_key(m[0])
            if k:
                toks.append("ref:" + k.lower())
    return toks


def _words(text):
    toks = []
    for m in _COMPOUND.finditer(text):
        c = m[0]
        parts = _PART.findall(c)
        if len(parts) == 1 and c == parts[0]:
            toks.append(c)
            continue
        toks.append(c)
        toks.extend(parts)
        base = c.rstrip("%")
        if "(" in base:
            stem = base.split("(", 1)[0]
            if stem and stem not in parts:
                toks.append(stem)
    return toks


def tokenize(text):
    """Every token of `text`, in order, repeats kept (term frequency counts them)."""
    s = unicodedata.normalize("NFKC", text or "")
    special = _references(s) + _dates(s)
    s = s.lower()
    s = _RUPEE.sub(" rs ", s)
    s = _PERCENT.sub(lambda m: m[1] + "% ", s)
    s = _GROUPED.sub(lambda m: m[0].replace(",", ""), s)
    s = _SLASH.sub("/", s)
    s = _YEAR_RANGE.sub("-", s)
    s = _CODE_DOT.sub(r"\1.", s)
    quantities = [f"{m[1]}{_UNIT[m[2]]}" for m in _QUANTITY.finditer(s)]
    return _words(s) + quantities + special


def query_tokens(text):
    """The question's tokens: plain function words dropped, repeats removed, order kept."""
    out = []
    for t in tokenize(text):
        if t in STOPWORDS:
            continue
        if t not in out:
            out.append(t)
    return out


# ---------------------------------------------------------------------------------------------
# BM25 over one eligible set
# ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class BM25Params:
    """The approved values (`config.yaml`, `settings.load()`) are `rank_bm25.BM25Okapi`'s own
    defaults, k1 1.5, b 0.75, epsilon 0.25. Not tuned (never on gold). No defaults here."""
    k1: float
    b: float
    epsilon: float

    def to_dict(self):
        return {"k1": self.k1, "b": self.b, "epsilon": self.epsilon,
                "tokenizer": TOKENIZER_VERSION, "implementation": "rank_bm25.BM25Okapi"}


class EligibleBM25:
    """BM25 over exactly the given entries. `token_lists[key]` are the entry's tokens."""

    def __init__(self, keys, token_lists, params):
        from rank_bm25 import BM25Okapi
        order = sorted(range(len(keys)), key=lambda i: keys[i])
        self.keys = [keys[i] for i in order]
        if len(set(self.keys)) != len(self.keys):
            raise ValueError("one BM25 document per entry")
        self.params = params
        self.n = len(self.keys)
        self._bm = None
        if self.n:
            self._bm = BM25Okapi([list(token_lists[i]) for i in order],
                                 k1=params.k1, b=params.b, epsilon=params.epsilon)

    def score(self, qtokens):
        """[(key, score)] for every entry that holds at least one query token, in key order
        (ranking is done by the caller). Empty when nothing matches.

        Membership is lexical overlap, never the score's sign. `BM25Okapi` floors the IDF of a
        term found in more than half the entries at `epsilon * average_idf`, and in a small or
        homogeneous eligible set that average can be zero or negative, so a genuinely matching
        entry can score zero or below. It is kept, with its score unchanged, and ranks below the
        others by score; an entry holding no query token is never returned, whatever it would
        score. (S5 dropped every score <= 0, which could empty the BM25 list for a narrow date:
        S5 review, C53.)"""
        if not self.n or not qtokens:
            return []
        present = [t for t in qtokens if t in self._bm.idf]
        if not present:
            return []
        scores = self._bm.get_scores(present)
        out = []
        for i, freqs in enumerate(self._bm.doc_freqs):
            if any(t in freqs for t in present):
                out.append((self.keys[i], float(scores[i])))
        return out

    def stats(self):
        if not self.n:
            return {"documents": 0, "avgdl": None, "vocabulary": 0}
        return {"documents": self.n, "avgdl": self._bm.avgdl, "vocabulary": len(self._bm.idf)}
