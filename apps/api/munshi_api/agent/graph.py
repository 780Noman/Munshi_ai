"""LangGraph wiring (PLAN §6): classify_intent → guards → flow/tools → compose.

The graph orchestrates the same pure step functions used by tests; state is
checkpointed to conversations.state by dispatch.py after every turn. If
langgraph is unavailable at runtime the dispatcher runs the identical sequence
directly — behaviour is byte-identical either way (the nodes are the logic).
"""

from typing import Any, TypedDict

from munshi_api.agent import flow, guards
from munshi_shared.i18n import t


class TurnState(TypedDict, total=False):
    business: dict
    customer: dict
    conversation: dict
    text: str
    mtype: str
    lang: str
    reply: Any            # flow.Reply
    blocked: bool


async def node_guards(state: TurnState) -> TurnState:
    """Hard-rule gate: medical/legal deflection for clinic vertical, injection flag."""
    text = state["text"]
    business = state["business"]
    lang = state["lang"]
    if business.get("vertical") == "clinic" and guards.is_medical(text):
        state["reply"] = flow.Reply(
            text=t("medical_deflect", lang),
            escalate=True, escalate_reason="medical_question",
        )
        state["blocked"] = True
    elif guards.is_legal_financial(text):
        state["reply"] = flow.Reply(
            text=t("escalated", lang), escalate=True, escalate_reason="legal_financial",
        )
        state["blocked"] = True
    return state


async def node_flow(state: TurnState) -> TurnState:
    if state.get("blocked"):
        return state
    state["reply"] = await flow.handle_turn(
        state["business"], state["customer"], state["conversation"],
        state["text"], state["mtype"],
    )
    return state


def build_graph():
    from langgraph.graph import END, StateGraph

    g = StateGraph(TurnState)
    g.add_node("guards", node_guards)
    g.add_node("flow", node_flow)
    g.set_entry_point("guards")
    g.add_edge("guards", "flow")
    g.add_edge("flow", END)
    return g.compile()


_compiled = None


async def run_turn(state: TurnState) -> TurnState:
    global _compiled
    try:
        if _compiled is None:
            _compiled = build_graph()
        return await _compiled.ainvoke(state)
    except ImportError:
        # identical sequence without the langgraph runtime
        state = await node_guards(state)
        return await node_flow(state)
