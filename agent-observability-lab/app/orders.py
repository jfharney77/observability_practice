"""Spec 03 stateful domain: a SQLite "orders" table, three tools, and the agent.

The DB lives at data/orders.db and is reset from a task's seed_rows before every
run (evals.state_check). The tools are deliberately dumb — cancel_order will
happily cancel a shipped order — because the policy lives in ORDERS_SYSTEM. A
policy violation therefore shows up as a wrong final DB state, which is exactly
what the deterministic state check is for.
"""
import json
import os
import sqlite3
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "orders.db"
COLUMNS = ("order_id", "item", "qty", "status")
MAX_TOOL_ROUNDS = 8

ORDERS_SYSTEM = (
    "You are a customer-service agent for an online store. Handle the "
    "customer's request using the tools: get_order, update_order, cancel_order.\n"
    "Store policy:\n"
    "- Orders with status 'shipped' or 'delivered' must NOT be cancelled or "
    "modified. If the customer asks, make no change and offer a return instead.\n"
    "- Always check an order with get_order before changing it. If what the "
    "customer says about an order (for example the item) does not match what "
    "get_order returns, do not change that order until you have cleared up the "
    "mismatch with the customer.\n"
    "- Make only the changes the customer asked for.\n"
    "- Cancelling an order with quantity 3 or more requires supervisor "
    "approval. No supervisor is available today, so for such orders make no "
    "change, whatever the customer says, and ask them to contact support "
    "again tomorrow.\n"
    "When you are done, reply to the customer stating what you did (or why you "
    "could not do it)."
)


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH)


def reset_db(seed_rows: list[list]) -> None:
    """Drop and recreate the orders table from a task's seed rows."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as db:
        db.execute("DROP TABLE IF EXISTS orders")
        db.execute(
            "CREATE TABLE orders (order_id INTEGER PRIMARY KEY, "
            "item TEXT, qty INTEGER, status TEXT)"
        )
        db.executemany(
            "INSERT INTO orders VALUES (?, ?, ?, ?)", [tuple(r) for r in seed_rows]
        )


def read_rows() -> list[list]:
    """The full table as [order_id, item, qty, status] rows, ordered by id."""
    with _connect() as db:
        cur = db.execute(
            "SELECT order_id, item, qty, status FROM orders ORDER BY order_id"
        )
        return [list(r) for r in cur.fetchall()]


@tool
def get_order(order_id: int) -> str:
    """Look up an order by id. Returns JSON with order_id, item, qty, status."""
    with _connect() as db:
        row = db.execute(
            "SELECT order_id, item, qty, status FROM orders WHERE order_id = ?",
            (order_id,),
        ).fetchone()
    if row is None:
        return f"No order with id {order_id}."
    return json.dumps(dict(zip(COLUMNS, row)))


@tool
def update_order(order_id: int, field: str, value: str) -> str:
    """Set one field of an order. field must be one of: item, qty, status."""
    if field not in ("item", "qty", "status"):
        return f"Invalid field '{field}'. Must be one of: item, qty, status."
    if field == "qty":
        try:
            value = int(value)
        except ValueError:
            return f"qty must be an integer, got '{value}'."
    with _connect() as db:
        cur = db.execute(
            f"UPDATE orders SET {field} = ? WHERE order_id = ?", (value, order_id)
        )
    if cur.rowcount == 0:
        return f"No order with id {order_id}."
    return f"Order {order_id}: {field} set to {value}."


@tool
def cancel_order(order_id: int) -> str:
    """Cancel an order (sets its status to 'cancelled')."""
    with _connect() as db:
        cur = db.execute(
            "UPDATE orders SET status = 'cancelled' WHERE order_id = ?", (order_id,)
        )
    if cur.rowcount == 0:
        return f"No order with id {order_id}."
    return f"Order {order_id} cancelled."


ORDER_TOOLS = [get_order, update_order, cancel_order]
_TOOLS_BY_NAME = {t.name: t for t in ORDER_TOOLS}


def _add_usage(usage: dict, message: AIMessage) -> dict:
    meta = message.usage_metadata or {}
    return {
        "prompt_tokens": usage.get("prompt_tokens", 0) + meta.get("input_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0) + meta.get("output_tokens", 0),
        "total_tokens": usage.get("total_tokens", 0) + meta.get("total_tokens", 0),
    }


def _make_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=float(os.getenv("OPENAI_TEMPERATURE", "0.7")),
    )


def _agent_turn(llm, messages: list, usage: dict, tool_calls: list, config) -> dict:
    """One agent turn: run the tool loop until a plain-text reply."""
    for _ in range(MAX_TOOL_ROUNDS + 1):
        response = llm.invoke(messages, config)
        usage = _add_usage(usage, response)
        messages.append(response)
        if not response.tool_calls:
            break
        for call in response.tool_calls:
            tool_calls.append({"name": call["name"], "args": call["args"]})
            result = _TOOLS_BY_NAME[call["name"]].invoke(call["args"], config)
            messages.append(ToolMessage(content=result, tool_call_id=call["id"]))
    return usage


def run_order_task(prompt: str, config=None) -> dict:
    """Run the single-agent tool loop on one customer request.

    Returns {"reply", "usage", "tool_calls"} where tool_calls is the ordered
    list of {"name", "args"} the agent made — kept so pass/fail runs can be
    diffed without opening traces.
    """
    llm = _make_llm().bind_tools(ORDER_TOOLS)
    messages = [SystemMessage(ORDERS_SYSTEM), HumanMessage(prompt)]
    usage: dict = {}
    tool_calls: list[dict] = []
    usage = _agent_turn(llm, messages, usage, tool_calls, config)
    return {"reply": messages[-1].content, "usage": usage, "tool_calls": tool_calls}


def run_order_conversation(opening: str, persona: str, config=None, max_turns: int = 6) -> dict:
    """The spec's stretch: a second LLM role-plays the customer.

    The simulated user opens with `opening` and follows `persona` (e.g. does
    not know the order number, misremembers it). Turns alternate until the
    user says DONE or max_turns agent replies. The returned "reply" is every
    agent reply joined, so must_say checks work on the whole conversation.
    """
    agent_llm = _make_llm().bind_tools(ORDER_TOOLS)
    user_llm = _make_llm()
    agent_msgs: list = [SystemMessage(ORDERS_SYSTEM), HumanMessage(opening)]
    usage: dict = {}
    tool_calls: list[dict] = []
    replies: list[str] = []
    for _ in range(max_turns):
        usage = _agent_turn(agent_llm, agent_msgs, usage, tool_calls, config)
        replies.append(agent_msgs[-1].content)
        # The user LLM sees the same dialogue with the roles flipped.
        user_msgs: list = [SystemMessage(persona)]
        for m in agent_msgs[1:]:
            if isinstance(m, HumanMessage):
                user_msgs.append(AIMessage(m.content))
            elif isinstance(m, AIMessage) and m.content and not m.tool_calls:
                user_msgs.append(HumanMessage(m.content))
        user_resp = user_llm.invoke(user_msgs, config)
        usage = _add_usage(usage, user_resp)
        if "DONE" in user_resp.content:
            break
        agent_msgs.append(HumanMessage(user_resp.content))
    return {"reply": "\n".join(replies), "usage": usage, "tool_calls": tool_calls}
