"""Indexing and Ollama calls. Save as fastapi/app/ai/rag.py"""
import hashlib
import json
import math
import os
import threading
import urllib.request
from functools import lru_cache
from pathlib import Path

import psycopg

from ..database.audit import connect  # same Postgres, same verified TLS

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://ollama:11434")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "llama3.2")
FOLDERS = ("examples", "scripts", "sources")
_lock = threading.Lock()
TIMEOUT = float(os.environ.get("OLLAMA_TIMEOUT", "120"))

_index: list[tuple[str, str, list[float]]] = []  # (source, text, vector)
_signature: list[tuple[str, int, int]] = []  # documents the index was built from


def _current_signature() -> list[tuple[str, int, int]]:
    """Path, modified time and size of every document: cheap to check on each search."""
    return [(str(path), stat.st_mtime_ns, stat.st_size)
            for folder in FOLDERS
            for path in sorted(Path(folder).rglob("*.md"))
            for stat in (path.stat(),)]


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
    keys = [hashlib.sha256(f"{EMBED_MODEL}\0{text}".encode()).hexdigest() for _, text in docs]
    try:
        with connect() as db:  # one transaction
            db.execute("""
                CREATE TABLE IF NOT EXISTS doc_chunks (
                    id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    key       text NOT NULL,  -- hash of model + text
                    source    text NOT NULL,
                    content   text NOT NULL,
                    embedding real[] NOT NULL)""")
            db.execute("LOCK TABLE doc_chunks IN EXCLUSIVE MODE")  # one writer across replicas
            saved = dict(db.execute("SELECT key, embedding FROM doc_chunks").fetchall())
            missing = {k: text for k, (_, text) in zip(keys, docs) if k not in saved}
            todo = list(missing)
            for i in range(0, len(todo), 32):  # only new or changed chunks are embedded
                batch = todo[i:i + 32]
                saved.update(zip(batch, _embed([f"search_document: {missing[k]}" for k in batch])))
            db.execute("DELETE FROM doc_chunks")
            db.cursor().executemany(
                "INSERT INTO doc_chunks (key, source, content, embedding) VALUES (%s, %s, %s, %s)",
                [(k, source, text, saved[k]) for k, (source, text) in zip(keys, docs)])
    except psycopg.OperationalError as error:
        raise ConnectionError("Postgres unavailable") from error  # so the node retries
    _index[:] = [(source, text, saved[k]) for k, (source, text) in zip(keys, docs)]


@lru_cache(maxsize=512)
def _query_vector(query: str) -> tuple[float, ...]:
    return tuple(_embed([f"search_query: {query}"])[0])


def search(query: str, k: int = 4, folder: str | None = None) -> list[dict]:
    with _lock:  # one rebuild at a time
        signature = _current_signature()
        if signature != _signature:
            _build_index()  # only new or changed chunks are embedded
            _signature[:] = signature
        index = list(_index)
    if not index:
        return []
    vector = _query_vector(query)
    docs = [d for d in index if folder is None or Path(d[0]).parts[0] == folder]
    top = sorted(docs, key=lambda d: -sum(a * b for a, b in zip(vector, d[2])))[:k]
    return [{"source": source, "text": text} for source, text, _ in top]


def chat(system: str, user: str, model: str = CHAT_MODEL, schema: dict | None = None) -> str:
    reply = _ollama("/api/chat", {
        "model": model,
        "stream": False,
        "options": {"num_ctx": 8192, **({"temperature": 0} if schema else {})},
        **({"format": schema} if schema else {}),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    })
    return reply["message"]["content"]
