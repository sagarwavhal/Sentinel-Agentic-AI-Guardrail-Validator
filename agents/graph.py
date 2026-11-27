"""LangGraph implementation of the Supervisor-Worker agentic workforce."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from agents.supervisor import Supervisor
from agents.toolbox import GuardedToolbox


class AgentState(TypedDict):
    goal: str
    assigned_worker: str
    status: str
    result: str
    approval_id: Optional[str]
    steps: List[Dict[str, Any]]


def build_agent_graph(supervisor: Optional[Supervisor] = None):
    """Construct and compile the LangGraph agent state graph."""
    sup = supervisor or Supervisor()

    def supervisor_node(state: AgentState) -> Dict[str, Any]:
        worker_type = sup.route_goal(state["goal"])
        return {
            "assigned_worker": worker_type,
            "status": "in_progress",
        }

    def ops_node(state: AgentState) -> Dict[str, Any]:
        res = sup.ops.run(task=state["goal"])
        return {
            "status": res.get("status", "completed"),
            "result": res.get("result", ""),
            "approval_id": res.get("approval_id"),
            "steps": res.get("steps", []),
        }

    def data_node(state: AgentState) -> Dict[str, Any]:
        res = sup.data.run(task=state["goal"])
        return {
            "status": res.get("status", "completed"),
            "result": res.get("result", ""),
            "approval_id": res.get("approval_id"),
            "steps": res.get("steps", []),
        }

    def finance_node(state: AgentState) -> Dict[str, Any]:
        res = sup.finance.run(task=state["goal"])
        return {
            "status": res.get("status", "completed"),
            "result": res.get("result", ""),
            "approval_id": res.get("approval_id"),
            "steps": res.get("steps", []),
        }

    def route_worker(state: AgentState) -> Literal["ops_node", "data_node", "finance_node"]:
        w = state.get("assigned_worker", "ops")
        if w == "finance":
            return "finance_node"
        if w == "data":
            return "data_node"
        return "ops_node"

    builder = StateGraph(AgentState)
    builder.add_node("supervisor_node", supervisor_node)
    builder.add_node("ops_node", ops_node)
    builder.add_node("data_node", data_node)
    builder.add_node("finance_node", finance_node)

    builder.add_edge(START, "supervisor_node")
    builder.add_conditional_edges(
        "supervisor_node",
        route_worker,
        {
            "ops_node": "ops_node",
            "data_node": "data_node",
            "finance_node": "finance_node",
        },
    )
    builder.add_edge("ops_node", END)
    builder.add_edge("data_node", END)
    builder.add_edge("finance_node", END)

    return builder.compile()
