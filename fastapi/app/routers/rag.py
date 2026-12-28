"""Indexing and Ollama calls. Save as fastapi/app/routers/rag.py"""
import hashlib
import json
import math
import os
import threading
import urllib.request
from functools import lru_cache
from pathlib import Path

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://ollama:11434")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "llama3.2")
FOLDERS = ("examples", "scripts", "sources")
CACHE_FILE = Path(os.environ.get("RAG_CACHE_DIR", "/cache")) / "embeddings.json"
_lock = threading.Lock()
TIMEOUT = float(os.environ.get("OLLAMA_TIMEOUT", "120"))

_index: list[tuple[str, str, list[float]]] = []  # (source, text, vector)


def _ollama(path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"{OLLAMA_URL}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
        return json.load(res)


def _embed(texts: list[str]) -> list[list[float]]:
    vectors = _ollama("/api/embed", {"model": EMBED_MODEL, "input": texts})["embeddings"]
    # normalise so that a dot product is the cosine similarity
    return [[x / (math.hypot(*v) or 1.0) for x in v] for v in vectors]


def _chunks(text: str, size: int = 1200, overlap: int = 200):
    for start in range(0, len(text), size - overlap):
        yield text[start:start + size]


def _build_index() -> None:
    docs = [
        (str(path), chunk)
        for folder in FOLDERS
        for path in sorted(Path(folder).rglob("*.md"))
        for chunk in _chunks(path.read_text(errors="ignore"))
        if chunk.strip()
    ]
    # embeddings are keyed by a hash of model + text, so only changed chunks are redone
    try:
        cache = json.loads(CACHE_FILE.read_text())
    except (OSError, ValueError):
        cache = {}
    keys = [hashlib.sha256(f"{EMBED_MODEL}\0{text}".encode()).hexdigest() for _, text in docs]
    missing = {k: text for k, (_, text) in zip(keys, docs) if k not in cache}
    todo = list(missing)
    for i in range(0, len(todo), 32):
        batch = todo[i:i + 32]
        vectors = _embed([f"search_document: {missing[k]}" for k in batch])
        cache.update(zip(batch, vectors))

    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({k: cache[k] for k in keys}))
    tmp.replace(CACHE_FILE)
    _index[:] = [(source, text, cache[k]) for k, (source, text) in zip(keys, docs)]


@lru_cache(maxsize=512)
def _query_vector(query: str) -> tuple[float, ...]:
    return tuple(_embed([f"search_query: {query}"])[0])


def search(query: str, k: int = 4, folder: str | None = None) -> list[dict]:
    with _lock:  # stops two first requests from both building the index
        if not _index:
            _build_index()
    if not _index:
        return []
    vector = _query_vector(query)
    docs = [d for d in _index if folder is None or Path(d[0]).parts[0] == folder]
    top = sorted(docs, key=lambda d: -sum(a * b for a, b in zip(vector, d[2])))[:k]
    return [{"source": source, "text": text} for source, text, _ in top]


def chat(system: str, user: str, model: str = CHAT_MODEL) -> str:
    reply = _ollama("/api/chat", {
        "model": model,
        "stream": False,
        "options": {"num_ctx": 8192},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    })
    return reply["message"]["content"]
