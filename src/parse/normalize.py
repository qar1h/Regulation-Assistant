"""Text normalisation applied before any regex or matching.

Three separate problems, in order:

1. RBI's own mojibake. Some pre-2002 pages carry U+0080-U+009F characters,
   served as valid UTF-8 (the bytes on the wire are C2 96, not a bare 96, and
   the Content-Type header correctly declares charset=utf-8). So this is not a
   decoding bug on our side -- cp1252 punctuation was double-encoded upstream
   in RBI's own store. The only fix is at parse time: map the C1 range back
   through cp1252 to recover the intended character.
2. Unicode form. Curly quotes, en-dashes and NBSP make naive patterns miss.
3. Whitespace inside reference numbers: circular text writes
   "DNBS. 193" where the withdrawal list holds "DNBS.193".
"""
import re
import unicodedata

# U+0080-U+009F never appear in real text. Anything in that range came from
# cp1252 bytes that were encoded as if they were code points.
_C1 = re.compile(r"[-]")


def repair_mojibake(text: str) -> str:
    """Map stray C1 control chars back through cp1252. U+0096 -> U+2013."""
    def fix(m):
        try:
            return bytes([ord(m.group(0))]).decode("cp1252")
        except UnicodeDecodeError:
            return ""          # unmapped in cp1252; drop it
    return _C1.sub(fix, text)


def normalize_text(text: str) -> str:
    """Full pipeline for body text: repair, NFKC, NBSP, collapse whitespace."""
    text = repair_mojibake(text)
    text = unicodedata.normalize("NFKC", text)
    text = text.replace(" ", " ")
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


def normalize_ref(ref: str) -> str:
    """Canonical form of a circular/notification reference for matching.

    Strips all internal whitespace and uppercases, so
    'DOR.CRE.REC .66/21.07.001/2022-23' and 'DOR.CRE.REC.66/21.07.001/2022-23'
    compare equal.
    """
    out = re.sub(r"\s+", "", repair_mojibake(ref)).upper()
    # Drop a document-type word the match absorbed from in front of the actual
    # reference: "CIRCULARDNBS(PD).CC68/..." -> "DNBS(PD).CC68/...".
    out = re.sub(r"^(?:CIRCULAR|MASTERDIRECTION|MASTERCIRCULAR|NOTIFICATION)"
                 r"(?=[A-Z]{2,6}[.(])", "", out)
    return out
