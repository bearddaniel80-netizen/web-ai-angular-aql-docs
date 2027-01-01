"""HTTP endpoints for /api/rag."""
import asyncio
import uuid
import json
import urllib.request

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from ..ai import ai, gateway, rag
from ..database import audit
from ..security.api_key_check import verify_internal_key


def internal_key(x_internal_key: str | None = Header(default=None)) -> None:
    verify_internal_key(x_internal_key)


router = APIRouter(prefix="/api/rag", dependencies=[Depends(internal_key)])


class Question(BaseModel):
    question: str
    thread_id: str | None = None


REQUIRED_MODELS = ("nomic-embed-text:latest", "llama3.2:latest", "llama3.2:1b")


def _model_status() -> dict:
    try:
        with urllib.request.urlopen(f"{rag.OLLAMA_URL}/api/tags", timeout=3) as res:
            have = {m["name"] for m in json.load(res)["models"]}
    except OSError:  # Ollama isn't up yet
        have = set()
    missing = [m for m in REQUIRED_MODELS if m not in have]
    return {"ready": not missing, "missing": missing}

async def _record(question: str, answer: str) -> None:
    try:
        await ai.record(question, answer)
    except ai.AuditUnavailable as error:
        raise HTTPException(503, str(error))


@router.post("/ask")
async def ask(body: Question):
    thread_id = body.thread_id or str(uuid.uuid4())
    result = await ai.ask(body.question, f"web:{thread_id}")
    if result.get("duplicate"):
        raise HTTPException(409, "Duplicate request cancelled")
    await _record(body.question, result["answer"])
    return {**result, "thread_id": thread_id}


@router.post("/recover/{thread_id}")
async def recover(thread_id: str):
    try:
        result = await gateway.recover(f"web:{thread_id}")
    except gateway.DuplicateRequest:
        raise HTTPException(409, "Duplicate request cancelled")
    if result is None:
        raise HTTPException(404, "Nothing to recover")
    await _record(result.pop("question"), result["answer"])
    return {**result, "thread_id": thread_id}


@router.get("/history")
async def history():
    return await asyncio.to_thread(audit.history)


@router.delete("/history", status_code=204)
async def clear_history():
    await asyncio.to_thread(audit.clear)



@router.get("/status")
async def status():
    return await asyncio.to_thread(_model_status)

def install(app: FastAPI) -> None:
    app.include_router(router)
    ai.mount_mcp(app)  # last: it mounts at "/"
