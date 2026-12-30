"""Redis dedupe, cache, retry tracking, coalescing and recovery.
Save as fastapi/app/ai/gateway.py
"""
import asyncio
import hashlib
import json
import os
from functools import lru_cache

import redis
import redis.asyncio as aioredis
from langgraph.checkpoint.redis import RedisSaver

from . import agent

REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
DEDUPE_MS = 300
CACHE_TTL = 3600
RETRY_TTL = 300   # how long a thread stays blocked after repeated failures
SHARED_TTL = 30   # how long a result is visible to waiting replicas
LOCK_TTL = 30     # renewed while running, so a crashed replica frees it quickly

_inflight: dict[str, asyncio.Task] = {}


class DuplicateRequest(Exception):
    pass


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@lru_cache(maxsize=1)
def clients():
    saver = RedisSaver(redis_url=REDIS_URL, ttl={"default_ttl": 60})  # minutes
    saver.setup()
    return (
        aioredis.from_url(REDIS_URL, decode_responses=True),
        redis.from_url(REDIS_URL, decode_responses=True),  # for graph threads
        agent.build(saver),
    )


async def ask(question: str, thread_id: str) -> dict:
    question = " ".join(question.split())
    db, _, _ = await asyncio.to_thread(clients)
    thread, q = digest(thread_id), digest(question)

    # same thread, same question, within 300 ms: cancel the duplicate
    if not await db.set(f"rag:dedupe:{thread}:{q}", 1, nx=True, px=DEDUPE_MS):
        raise DuplicateRequest()

    cached = await db.get(f"rag:answer:{thread}:{q}")
    if cached:
        return json.loads(cached)

    if int(await db.hget(f"rag:retry:{thread}", "_failed_runs") or 0) >= agent.RETRY_LIMIT:
        return {"answer": agent.UNAVAILABLE, "sources": [],
                "errors": ["Retry limit reached for this conversation."]}

    await db.set(f"rag:last:{thread}", question, ex=CACHE_TTL)

    # identical questions share one run in this process
    task = _inflight.get(q)
    if task is None:
        task = _inflight[q] = asyncio.create_task(_shared_run(question, thread, q))
        task.add_done_callback(lambda _: _inflight.pop(q, None))
    result = await asyncio.shield(task)  # one caller leaving must not cancel the rest

    if result["errors"]:  # never cache a degraded answer
        await db.hincrby(f"rag:retry:{thread}", "_failed_runs", 1)
        await db.expire(f"rag:retry:{thread}", RETRY_TTL)
    elif result.get("verified"):  # cache only answers that passed verification
        await db.set(f"rag:answer:{thread}:{q}", json.dumps(result), ex=CACHE_TTL)
        await db.delete(f"rag:retry:{thread}")
    return result


async def _shared_run(question: str, thread: str, q: str) -> dict:
    """Coalesce across replicas with a Redis lock."""
    db, sync_db, graph = clients()
    lock, shared = f"rag:lock:{q}", f"rag:shared:{q}"
    while True:
        done = await db.get(shared)
        if done:
            return json.loads(done)
        if await db.set(lock, 1, nx=True, ex=LOCK_TTL):
            break
        await asyncio.sleep(0.2)

    def on_retry(node: str) -> None:
        sync_db.hincrby(f"rag:retry:{thread}", node, 1)
        sync_db.expire(f"rag:retry:{thread}", RETRY_TTL)

    async def keep_alive():
        while True:
            await asyncio.sleep(LOCK_TTL / 3)
            await db.expire(lock, LOCK_TTL)

    heartbeat = asyncio.create_task(keep_alive())
    try:
        result = await asyncio.to_thread(agent.execute, graph, question, f"{thread}:{q}", on_retry)
        if result["verified"]:
            await db.set(shared, json.dumps(result), ex=SHARED_TTL)
        return result
    finally:
        heartbeat.cancel()
        await db.delete(lock)


async def recover(thread_id: str) -> dict | None:
    """Resume this thread's last question from its checkpoint."""
    db, _, _ = await asyncio.to_thread(clients)
    thread = digest(thread_id)
    question = await db.get(f"rag:last:{thread}")
    if question is None:
        return None
    await db.delete(f"rag:retry:{thread}", f"rag:dedupe:{thread}:{digest(question)}")
    return {**await ask(question, thread_id), "question": question}
