"""S8-B: read the metadata of a GGUF weights file: the tokenizer and architecture a model really has.

    md = metadata(path)          # {"general.name": ..., "tokenizer.ggml.tokens": [...], ...}

Read-only, and only the header: no tensor is read and no model is loaded.
"""
import struct

_FMT = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}


def metadata(path):
    with open(path, "rb") as f:
        def num(fmt):
            return struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))[0]

        def value(t):
            if t == 8:
                return f.read(num("Q")).decode("utf-8", "replace")
            if t == 9:
                inner, n = num("I"), num("Q")
                return [value(inner) for _ in range(n)]
            return num(_FMT[t])
        if f.read(4) != b"GGUF":
            raise ValueError("not a GGUF file")
        num("I"), num("Q")                      # version, tensor count
        out = {}
        for _ in range(num("Q")):
            k = value(8)
            out[k] = value(num("I"))
        return out
