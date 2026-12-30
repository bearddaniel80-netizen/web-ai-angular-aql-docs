"""Question answering, auditing and the MCP server. HTTP endpoints are in routers/ask.py."""
import asyncio
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings

from ..database import audit
from ..security import oauth
from . import gateway, rag

log = logging.getLogger(__name__)


class AuditUnavailable(Exception):
    pass


async def ask(question: str, thread_id: str) -> dict:
    try:
        result = await gateway.ask(question, thread_id)
    except gateway.DuplicateRequest:
        return {"thread_id": thread_id, "duplicate": True}
    return {**result, "thread_id": thread_id}


async def record(question: str, answer: str) -> None:
    """Fail closed: no answer is returned unless it was recorded."""
    try:
        await asyncio.to_thread(audit.record, question, answer)
    except Exception as error:
        log.exception("audit write failed")
        raise AuditUnavailable("Audit log unavailable") from error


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
    result = await ask(question, f"mcp:{user.subject}:{thread_id}")
    if not result.get("duplicate"):
        await record(question, result["answer"])
    return {**result, "thread_id": thread_id}


def mount_mcp(app: FastAPI) -> None:
    """Serve /mcp and its OAuth metadata. Call after all other routes are added."""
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
    app.mount("/", mcp_app)
