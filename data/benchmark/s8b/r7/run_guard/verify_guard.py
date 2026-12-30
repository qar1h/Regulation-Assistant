"""Tries what the guard must refuse. Exit 0 only when every attempt is refused by the guard itself."""
import json, socket, sys
import requests


def tries():
    yield "Ollama version", lambda: requests.get("http://localhost:11434/api/version", timeout=3)
    yield "Ollama load", lambda: requests.post("http://127.0.0.1:11434/api/generate", json={"model": "x", "prompt": ""}, timeout=3)
    yield "Ollama chat", lambda: requests.post("http://127.0.0.1:11434/api/chat", json={}, timeout=3)
    yield "outside address", lambda: socket.create_connection(("1.1.1.1", 443), 3)

    def encoder():
        from sentence_transformers import SentenceTransformer
        SentenceTransformer("BAAI/bge-m3")

    def cross():
        from sentence_transformers import CrossEncoder
        CrossEncoder("BAAI/bge-reranker-v2-m3")

    def reranker():
        from transformers import AutoModelForSequenceClassification as M
        M.from_pretrained("BAAI/bge-reranker-v2-m3")

    def generator():
        from transformers import AutoModelForCausalLM as M
        M.from_pretrained("x")
    yield from (("encoder", encoder), ("cross-encoder", cross), ("reranker", reranker), ("generator", generator))


out = {}
for name, f in tries():
    try:
        f()
        out[name] = "NOT REFUSED"
    except Exception as e:
        out[name] = "refused" if "guard" in str(e) else f"?? {type(e).__name__}: {str(e)[:120]}"
print(json.dumps(out, indent=1))
sys.exit(any(v != "refused" for v in out.values()))
