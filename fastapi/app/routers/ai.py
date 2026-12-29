"""HTTP route and MCP server. Save as fastapi/app/routers/ai.py"""
import asyncio
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel

from ..security import oauth
from ..security.api_key_check import verify_internal_key
from . import audit, gateway, rag

log = logging.getLogger(__name__)

mcp = MCPServer(
    "aql-docs",
    token_verifier=oauth.JwtVerifier(),
    auth=AuthSettings(
        issuer_url=oauth.ISSUER,
        resource_server_url=oauth.RESOURCE,
        required_scopes=[oauth.SCOPE],  # least privilege: the only scope accepted or advertised
        validate_token_resource=True,
    ),
)


@mcp.tool()
async def search_docs(query: str) -> list[dict]:
    """Search the AQL docs and return the closest passages."""
    return await asyncio.to_thread(rag.search, query)


@mcp.tool()
async def ask_docs(question: str, thread_id: str = "") -> dict:
    """Answer a question about AQL from the docs, with sources."""
    # namespace by user, so nobody can read another user's thread
    user = get_access_token()
    thread_id = thread_id or str(uuid.uuid4())
    result = await _ask(question, f"mcp:{user.subject}:{thread_id}")
    if not result.get("duplicate"):
        await _audit(question, result["answer"])
    return {**result, "thread_id": thread_id}


class Question(BaseModel):
    question: str
    thread_id: str | None = None


async def _ask(question: str, thread_id: str) -> dict:
    try:
        result = await gateway.ask(question, thread_id)
    except gateway.DuplicateRequest:
        return {"thread_id": thread_id, "duplicate": True}
    return {**result, "thread_id": thread_id}


async def _audit(question: str, answer: str) -> None:
    """Fail closed: no answer is returned unless it was recorded."""
    try:
        await asyncio.to_thread(audit.record, question, answer)
    except Exception:
        log.exception("audit write failed")
        raise HTTPException(503, "Audit log unavailable")


def install(app: FastAPI) -> None:
    @app.post("/api/rag/ask")
    async def ask(body: Question, x_internal_key: str | None = Header(default=None)):
        verify_internal_key(x_internal_key)
        thread_id = body.thread_id or str(uuid.uuid4())
        result = await _ask(body.question, f"web:{thread_id}")
        if result.get("duplicate"):
            raise HTTPException(409, "Duplicate request cancelled")
        await _audit(body.question, result["answer"])
        return {**result, "thread_id": thread_id}

    @app.post("/api/rag/recover/{thread_id}")
    async def recover(thread_id: str, x_internal_key: str | None = Header(default=None)):
        verify_internal_key(x_internal_key)
        try:
            result = await gateway.recover(f"web:{thread_id}")
        except gateway.DuplicateRequest:
            raise HTTPException(409, "Duplicate request cancelled")
        if result is None:
            raise HTTPException(404, "Nothing to recover")
        await _audit(result.pop("question"), result["answer"])
        return {**result, "thread_id": thread_id}

    @app.get("/api/rag/history")
    async def history(x_internal_key: str | None = Header(default=None)):
        verify_internal_key(x_internal_key)
        return await asyncio.to_thread(audit.history)

    mcp_app = mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=["localhost:*", "127.0.0.1:*", "fastapi:8000"],
        ),
    )

    # a mounted app's lifespan never runs, so start the MCP session manager here
    previous = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(a):
        async with previous(a) as state, mcp.session_manager.run():
            yield state

    app.router.lifespan_context = lifespan
    app.mount("/", mcp_app)  # serves /mcp and its OAuth metadata; call install() last
