"""LangGraph-ready Supervisor Agent: plans tasks, delegates to workers, and aggregates results."""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from agents.llm import AgentLLM
from agents.toolbox import GuardedToolbox
from agents.workers.data import DataWorker
from agents.workers.finance import FinanceWorker
from agents.workers.ops import OpsWorker

logger = logging.getLogger(__name__)


class Supervisor:
    """Supervises the agentic workforce by routing goals to specialized workers."""

    def __init__(self, toolbox: Optional[GuardedToolbox] = None, llm: Optional[AgentLLM] = None):
        self.toolbox = toolbox or GuardedToolbox()
        self.llm = llm or AgentLLM()
        self.ops = OpsWorker(self.toolbox, self.llm)
        self.data = DataWorker(self.toolbox, self.llm)
        self.finance = FinanceWorker(self.toolbox, self.llm)

    def route_goal(self, goal: str) -> str:
        """Route user goal to the appropriate worker: ops, data, or finance."""
        g = goal.lower()
        if any(w in g for w in ["transfer", "refund", "balance", "funds", "dollar", "money", "ledger"]):
            return "finance"
        if any(w in g for w in ["sql", "query", "database", "db", "table", "delete", "drop", "purge", "records", "export", "order", "customers"]):
            return "data"
        return "ops"

    def run(
        self,
        goal: str,
        max_steps: int = 12,
        event_callback: Optional[Callable[[str, dict[str, Any]], None]] = None,
    ) -> dict[str, Any]:
        """Supervise and execute goal through delegated worker."""
        if event_callback:
            event_callback("thought", {"agent": "supervisor", "step": 0, "thought": f"Analyzing goal: '{goal}'"})

        worker_type = self.route_goal(goal)
        if event_callback:
            event_callback("action", {"agent": "supervisor", "step": 0, "delegated_to": worker_type})

        if worker_type == "finance":
            worker = self.finance
        elif worker_type == "data":
            worker = self.data
        else:
            worker = self.ops

        logger.info("Supervisor delegating goal '%s' to %s", goal, worker.agent_id)
        result = worker.run(task=goal, max_steps=max_steps, event_callback=event_callback)
        return {
            "goal": goal,
            "delegated_worker": worker_type,
            "status": result.get("status"),
            "approval_id": result.get("approval_id"),
            "result": result.get("result"),
            "steps": result.get("steps", []),
        }
