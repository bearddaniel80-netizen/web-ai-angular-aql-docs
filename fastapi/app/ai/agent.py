"""LangGraph document search with grading, verification and citations.
Save as fastapi/app/ai/agent.py

supervisor -> {examples,scripts,sources}_agent (parallel) -> grade
grade   -> rewrite -> agents again      (once, if no chunk is relevant)
grade   -> summary -> verify
verify  -> summary                      (once, if a claim is unsupported)

The longest path is 9 supersteps, so it fits recursion_limit=10.
"""
import hashlib
import logging
import os
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from typing import Literal, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, RetryPolicy
from pydantic import BaseModel, Field

from . import rag

log = logging.getLogger(__name__)

RECURSION_LIMIT = 10
RETRY_LIMIT = 3       # total attempts per node, including the first
MAX_REWRITES = 1      # raising either loop limit needs a higher RECURSION_LIMIT
MAX_GENERATIONS = 2
CHUNKS_PER_AGENT = 3
GRADER_MODEL = os.environ.get("GRADER_MODEL", "llama3.2:1b")
VERIFIER_MODEL = os.environ.get("VERIFIER_MODEL", rag.CHAT_MODEL)
FALLBACK_MODEL = os.environ.get("FALLBACK_MODEL", "llama3.2:1b")
UNAVAILABLE = "Sorry, the assistant could not answer because of an error. Please try again later."
NOT_FOUND = "I couldn't find anything about that in the documents."
UNVERIFIED = "I couldn't produce an answer that the documents fully support."
AGENTS = tuple(f"{folder}_agent" for folder in rag.FOLDERS)


class Grade(BaseModel):
    relevant: Literal["yes", "no"]


class Citation(BaseModel):
    exact_quote: str = Field(min_length=10, description="copied word for word from the source")
    source_id: str


class CitedAnswer(BaseModel):
    answer: str = Field(min_length=1)
    citations: list[Citation] = Field(min_length=1)


class Verdict(BaseModel):
    unsupported_claims: list[str]
    grounded: bool


class Chunk(TypedDict):
    id: str
    source: str
    text: str


class Finding(TypedDict):
    chunks: list[Chunk]
    error: str | None


class State(TypedDict, total=False):
    question: str
    search_query: str
    # one field per document folder: each agent writes only its own
    examples: Finding | None
    scripts: Finding | None
    sources: Finding | None
    relevant: list[Chunk]
    rewrites: int
    attempts: int
    feedback: str
    answer: str
    citations: list[dict]
    cited: list[str]
    errors: list[str]
    verified: bool


def is_transient(error: Exception) -> bool:
    if isinstance(error, urllib.error.HTTPError):  # check first: subclass of URLError
        return error.code == 429 or error.code >= 500
    return isinstance(error, (urllib.error.URLError, TimeoutError, ConnectionError))


RETRY = RetryPolicy(max_attempts=RETRY_LIMIT, initial_interval=0.5,
                    backoff_factor=2.0, retry_on=is_transient)


def _handle(error: Exception, node: str, config: RunnableConfig, runtime: Runtime) -> str:
    """Re-raise while RetryPolicy has attempts left, otherwise describe the error."""
    if is_transient(error):
        on_retry = config["configurable"].get("on_retry")
        if on_retry:
            on_retry(node)
        if runtime.execution_info.node_attempt < RETRY_LIMIT:
            raise error
    log.error("%s failed", node, exc_info=error)
    return f"{node} failed: {type(error).__name__}: {error}"


def _ask_json(schema: type[BaseModel], system: str, user: str, model: str):
    """Constrain Ollama to the schema, then validate with Pydantic."""
    return schema.model_validate_json(
        rag.chat(system, user, model=model, schema=schema.model_json_schema()))


def _context(chunks: list[Chunk]) -> str:
    return "\n\n".join(f"[source_id: {c['id']}]\n{c['text']}" for c in chunks)


def _end(answer: str, errors: list[str], verified: bool = False) -> Command:
    return Command(update={"answer": answer, "citations": [], "cited": [],
                           "errors": errors, "verified": verified}, goto=END)


def _notify(errors: list[str], question: str) -> Command:
    """Fallback model tells the user what went wrong."""
    try:
        answer = rag.chat("Tell the user briefly and politely that an error stopped you from "
                          "answering. Do not answer the question.",
                          f"Error: {errors[-1]}\nQuestion: {question}", model=FALLBACK_MODEL)
    except Exception:
        log.exception("fallback model failed")
        answer = UNAVAILABLE
    return _end(answer, errors)


def supervisor(state: State) -> list[str]:
    """Choose which agents to run. They run in parallel."""
    return list(AGENTS)


def make_agent(folder: str):
    def agent(state: State, config: RunnableConfig, runtime: Runtime) -> Command:
        try:
            docs = rag.search(state["search_query"], k=CHUNKS_PER_AGENT, folder=folder)
            chunks = [Chunk(id=f"{d['source']}#{hashlib.sha1(d['text'].encode()).hexdigest()[:8]}",
                            source=d["source"], text=d["text"]) for d in docs]
            finding = Finding(chunks=chunks, error=None)
        except Exception as error:
            finding = Finding(chunks=[], error=_handle(error, f"{folder}_agent", config, runtime))
        return Command(update={folder: finding}, goto="grade")

    return agent


def grade(state: State, config: RunnableConfig, runtime: Runtime) -> Command:
    """A fast model says yes or no for every retrieved chunk."""
    findings = [state[f] for f in rag.FOLDERS if state.get(f)]
    chunks = [c for finding in findings for c in finding["chunks"]]
    errors = [finding["error"] for finding in findings if finding["error"]]

    def is_relevant(chunk: Chunk) -> bool:
        return _ask_json(
            Grade, "Does the text help answer the question? Reply yes or no.",
            f"Question: {state['question']}\n\nText:\n{chunk['text']}", GRADER_MODEL,
        ).relevant == "yes"

    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            relevant = [c for c, keep in zip(chunks, pool.map(is_relevant, chunks)) if keep]
    except Exception as error:
        errors.append(_handle(error, "grade", config, runtime))
        relevant = chunks  # keep them: verification still checks the answer

    if relevant:
        return Command(update={"relevant": relevant, "errors": errors}, goto="summary")
    if chunks and state["rewrites"] < MAX_REWRITES:
        return Command(goto="rewrite")
    if errors:
        return _notify(errors, state["question"])
    return _end(NOT_FOUND, errors)


def rewrite(state: State, config: RunnableConfig, runtime: Runtime) -> Command:
    try:
        query = rag.chat("Rewrite the question as a better document search query. "
                         "Reply with the query only.", state["question"], model=GRADER_MODEL).strip()
    except Exception as error:
        _handle(error, "rewrite", config, runtime)
        query = state["question"]
    return Command(update={"search_query": query or state["question"],
                           "rewrites": state["rewrites"] + 1}, goto=list(AGENTS))


def summary(state: State, config: RunnableConfig, runtime: Runtime) -> Command:
    """Draft an answer as JSON with verbatim quotes."""
    attempts = state["attempts"] + 1
    system = ("Answer only from the context. Support every claim with a citation: exact_quote "
              "copied word for word from the context, and the source_id it came from.")
    user = f"Context:\n{_context(state['relevant'])}\n\nQuestion: {state['question']}"
    if state.get("feedback"):
        user += f"\n\nYour last answer was rejected: {state['feedback']}"
    try:
        draft = _ask_json(CitedAnswer, system, user, rag.CHAT_MODEL)
    except ValueError as error:  # the reply did not match the schema (ValidationError)
        return Command(update={"attempts": attempts, "answer": "", "citations": [],
                               "feedback": f"invalid output: {error}"}, goto="verify")
    except Exception as error:
        return _notify(state["errors"] + [_handle(error, "summary", config, runtime)],
                       state["question"])
    return Command(update={"attempts": attempts, "answer": draft.answer, "feedback": "",
                           "citations": [c.model_dump() for c in draft.citations]}, goto="verify")


def _bad_quotes(citations: list[dict], chunks: list[Chunk]) -> list[str]:
    """Plain-code check: each quote must really appear in the chunk it names."""
    def flat(text: str) -> str:
        return " ".join(text.split())

    texts = {c["id"]: flat(c["text"]) for c in chunks}
    return [c["exact_quote"] for c in citations
            if flat(c["exact_quote"]) not in texts.get(c["source_id"], "")]


def verify(state: State, config: RunnableConfig, runtime: Runtime) -> Command:
    """Hallucination grader: check the quotes, then every claim."""
    errors = state["errors"]
    problem = state.get("feedback") or ""
    if not problem:
        bad = _bad_quotes(state["citations"], state["relevant"])
        if bad:
            problem = f"these quotes are not in their source: {bad}"
    if not problem:
        try:
            verdict = _ask_json(
                Verdict,
                "Check every claim in the answer against the context. List each claim the "
                "context does not support. grounded is true only if there are none.",
                f"Context:\n{_context(state['relevant'])}\n\nAnswer:\n{state['answer']}",
                VERIFIER_MODEL)
            if not verdict.grounded or verdict.unsupported_claims:
                problem = f"unsupported claims: {verdict.unsupported_claims}"
        except Exception as error:  # fail closed: an unchecked answer is never shown
            return _notify(errors + [_handle(error, "verify", config, runtime)], state["question"])

    if not problem:
        ids = {c["source_id"] for c in state["citations"]}
        cited = sorted({c["source"] for c in state["relevant"] if c["id"] in ids})
        return Command(update={"cited": cited, "verified": True}, goto=END)
    if state["attempts"] < MAX_GENERATIONS:
        return Command(update={"feedback": problem}, goto="summary")
    log.warning("answer rejected: %s", problem)
    return _end(UNVERIFIED, errors)


def build(checkpointer):
    builder = StateGraph(State)
    for folder, name in zip(rag.FOLDERS, AGENTS):
        builder.add_node(name, make_agent(folder), retry_policy=RETRY, destinations=("grade",))
    builder.add_node("grade", grade, retry_policy=RETRY, destinations=("rewrite", "summary", END))
    builder.add_node("rewrite", rewrite, retry_policy=RETRY, destinations=AGENTS)
    builder.add_node("summary", summary, retry_policy=RETRY, destinations=("verify", END))
    builder.add_node("verify", verify, retry_policy=RETRY, destinations=("summary", END))
    builder.add_conditional_edges(START, supervisor, list(AGENTS))
    return builder.compile(checkpointer=checkpointer)


def execute(graph, question: str, checkpoint_id: str, on_retry=None) -> dict:
    """Run the graph, resuming from the last checkpoint if a run was interrupted."""
    config = {
        "recursion_limit": RECURSION_LIMIT,
        "configurable": {"thread_id": checkpoint_id, "on_retry": on_retry},
    }
    if graph.get_state(config).next:  # unfinished run: finished nodes are not redone
        data = None
    else:  # fresh run: clear values left over from an earlier one
        data = {"question": question, "search_query": question, "rewrites": 0, "attempts": 0,
                "feedback": "", "relevant": [], "errors": [], **{f: None for f in rag.FOLDERS}}
    result = graph.invoke(data, config, durability="sync")
    return {"answer": result["answer"], "sources": result["cited"],
            "citations": result["citations"], "errors": result["errors"],
            "verified": result["verified"]}
