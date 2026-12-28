"""LangGraph multi-agent search. Save as fastapi/app/routers/agent.py

supervisor (entry router) -> examples_agent | scripts_agent | sources_agent (parallel)
                          -> summary

That is 2 supersteps. recursion_limit must exceed the step count, so 3 leaves
exactly this shape; adding one more node step would need a higher limit.
"""
import logging
import os
import urllib.error
from typing import TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, RetryPolicy

from . import rag

log = logging.getLogger(__name__)

RECURSION_LIMIT = 3
RETRY_LIMIT = 3  # total attempts per node, including the first
FALLBACK_MODEL = os.environ.get("FALLBACK_MODEL", "llama3.2:1b")
UNAVAILABLE = "Sorry, the assistant could not answer because of an error. Please try again later."


class Finding(TypedDict):
    context: str  # facts found, or the error description
    sources: list[str]
    error: str | None


class State(TypedDict, total=False):
    question: str
    # one field per document folder: each agent writes only its own
    examples: Finding | None
    scripts: Finding | None
    sources: Finding | None
    # written by summary only
    answer: str
    cited: list[str]
    errors: list[str]


def is_transient(error: Exception) -> bool:
    if isinstance(error, urllib.error.HTTPError):  # check first: subclass of URLError
        return error.code == 429 or error.code >= 500
    return isinstance(error, (urllib.error.URLError, TimeoutError, ConnectionError))


RETRY = RetryPolicy(max_attempts=RETRY_LIMIT, initial_interval=0.5,
                    backoff_factor=2.0, retry_on=is_transient)


def _should_retry(error: Exception, node: str, config: RunnableConfig, runtime: Runtime) -> bool:
    """Record a transient failure and say whether RetryPolicy should run the node again."""
    if not is_transient(error):
        return False
    on_retry = config["configurable"].get("on_retry")
    if on_retry:
        on_retry(node)
    return runtime.execution_info.node_attempt < RETRY_LIMIT


def supervisor(state: State) -> list[str]:
    """Choose which agents to run. They run in parallel."""
    return [f"{folder}_agent" for folder in rag.FOLDERS]


def make_agent(folder: str):
    def agent(state: State, config: RunnableConfig, runtime: Runtime) -> Command:
        try:
            docs = rag.search(state["question"], folder=folder)
            context, sources = "", sorted({d["source"] for d in docs})
            if docs:
                text = "\n\n".join(f"[{d['source']}]\n{d['text']}" for d in docs)
                context = rag.chat(
                    "List only the facts in the context that help answer the question. "
                    "If there are none, reply NONE.",
                    f"Context:\n{text}\n\nQuestion: {state['question']}",
                )
            if context.strip().upper().startswith("NONE") or not context:
                context, sources = "", []
            finding = Finding(context=context, sources=sources, error=None)
        except Exception as error:
            if _should_retry(error, f"{folder}_agent", config, runtime):
                raise
            log.exception("%s agent failed", folder)
            description = f"The {folder} search failed: {type(error).__name__}: {error}"
            finding = Finding(context=description, sources=[], error=description)
        # atomic handoff: the state update and the routing happen together
        return Command(update={folder: finding}, goto="summary")

    return agent


def summary(state: State, config: RunnableConfig, runtime: Runtime) -> State:
    findings = {f: state[f] for f in rag.FOLDERS if state.get(f)}
    errors = [v["error"] for v in findings.values() if v["error"]]
    cited = sorted({s for v in findings.values() for s in v["sources"]})
    context = "\n\n".join(f"## {name}\n{v['context']}" for name, v in findings.items() if v["context"])
    system = ("Answer only from the context. If it is not there, say you don't know. "
              "If the context reports a failed search, tell the user the answer may be incomplete.")
    user = f"Context:\n{context}\n\nQuestion: {state['question']}"
    try:
        answer = rag.chat(system, user)
    except Exception as error:
        if _should_retry(error, "summary", config, runtime):
            raise
        log.exception("primary model failed")
        description = f"The main model failed: {type(error).__name__}: {error}"
        errors.append(description)
        try:
            answer = rag.chat(
                "Tell the user briefly and politely that an error occurred, then give "
                "whatever help the context allows.",
                f"Error: {description}\n\n{user}",
                model=FALLBACK_MODEL,
            )
        except Exception:
            log.exception("fallback model failed")
            answer = UNAVAILABLE
    return {"answer": answer, "cited": cited, "errors": errors}


def build(checkpointer):
    builder = StateGraph(State)
    agents = tuple(f"{folder}_agent" for folder in rag.FOLDERS)
    for folder, name in zip(rag.FOLDERS, agents):
        builder.add_node(name, make_agent(folder), retry_policy=RETRY, destinations=("summary",))
    builder.add_node("summary", summary, retry_policy=RETRY, defer=True)
    builder.add_conditional_edges(START, supervisor, list(agents))
    return builder.compile(checkpointer=checkpointer)


def execute(graph, question: str, checkpoint_id: str, on_retry=None) -> dict:
    """Run the graph, resuming from the last checkpoint if a run was interrupted."""
    config = {
        "recursion_limit": RECURSION_LIMIT,
        "configurable": {"thread_id": checkpoint_id, "on_retry": on_retry},
    }
    if graph.get_state(config).next:  # unfinished run: finished agents are not redone
        data = None
    else:  # fresh run: clear findings left over from an earlier one
        data = {"question": question, **{f: None for f in rag.FOLDERS}}
    result = graph.invoke(data, config, durability="sync")
    return {"answer": result["answer"], "sources": result["cited"], "errors": result["errors"]}
