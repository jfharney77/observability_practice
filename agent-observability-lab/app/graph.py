"""The 3-agent LangGraph graph: Planner -> Researcher -> Writer.

Task: research a topic and produce a 3-bullet brief with sources.
No streaming, no async, no memory store.
"""
import os
from typing import TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from app.tools import save_brief, web_search

MAX_TOOL_ROUNDS = 4

PLANNER_SYSTEM = (
    "You are the Planner agent in a small research pipeline. Given a topic, "
    "produce a short research plan: 2-3 specific questions to answer and, for "
    "each, a suggested search query. Be concise; output plain text."
)

RESEARCHER_SYSTEM = (
    "You are the Researcher agent. Follow the research plan by calling the "
    "web_search tool (one query at a time, at most 4 searches total). When you "
    "have enough material, respond with your findings: the key facts you "
    "learned, each attributed to its source title and URL. Do not write the "
    "final brief."
)

WRITER_SYSTEM = (
    "You are the Writer agent. From the research findings, write a brief on "
    "the topic as exactly 3 markdown bullet points. Every bullet must end "
    "with its source in the form (Source: <title>, <url>), using only sources "
    "that appear in the findings. Output only the 3 bullets."
)


class RunState(TypedDict):
    topic: str
    run_id: str
    plan: str
    findings: str
    brief: str
    brief_path: str
    usage: dict  # cumulative {prompt_tokens, completion_tokens, total_tokens}


def _make_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=float(os.getenv("OPENAI_TEMPERATURE", "0.7")),
    )


def _add_usage(usage: dict, message: AIMessage) -> dict:
    meta = message.usage_metadata or {}
    return {
        "prompt_tokens": usage.get("prompt_tokens", 0) + meta.get("input_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0) + meta.get("output_tokens", 0),
        "total_tokens": usage.get("total_tokens", 0) + meta.get("total_tokens", 0),
    }


def planner(state: RunState, config) -> dict:
    llm = _make_llm()
    response = llm.invoke(
        [
            SystemMessage(PLANNER_SYSTEM),
            HumanMessage(f"Topic: {state['topic']}"),
        ],
        config,
    )
    return {"plan": response.content, "usage": _add_usage(state["usage"], response)}


def researcher(state: RunState, config) -> dict:
    llm = _make_llm().bind_tools([web_search])
    messages = [
        SystemMessage(RESEARCHER_SYSTEM),
        HumanMessage(f"Topic: {state['topic']}\n\nResearch plan:\n{state['plan']}"),
    ]
    usage = state["usage"]
    for _ in range(MAX_TOOL_ROUNDS + 1):
        response = llm.invoke(messages, config)
        usage = _add_usage(usage, response)
        messages.append(response)
        if not response.tool_calls:
            break
        for call in response.tool_calls:
            result = web_search.invoke(call["args"], config)
            messages.append(ToolMessage(content=result, tool_call_id=call["id"]))
    return {"findings": messages[-1].content, "usage": usage}


def writer(state: RunState, config) -> dict:
    llm = _make_llm()
    response = llm.invoke(
        [
            SystemMessage(WRITER_SYSTEM),
            HumanMessage(
                f"Topic: {state['topic']}\n\nResearch findings:\n{state['findings']}"
            ),
        ],
        config,
    )
    brief = response.content
    path = save_brief.invoke({"text": brief}, config)
    return {
        "brief": brief,
        "brief_path": path,
        "usage": _add_usage(state["usage"], response),
    }


def build_graph():
    g = StateGraph(RunState)
    g.add_node("planner", planner)
    g.add_node("researcher", researcher)
    g.add_node("writer", writer)
    g.add_edge(START, "planner")
    g.add_edge("planner", "researcher")
    g.add_edge("researcher", "writer")
    g.add_edge("writer", END)
    return g.compile()
