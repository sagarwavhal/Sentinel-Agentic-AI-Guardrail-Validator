"""Tests for Task 5: Explainer and Red-Team.
Covers:
- Explainer generates plain-English explanations from stage results
- Killing the LLM produces a resilient templated explanation without changing decision
- Explainer cannot overturn or change the decision
- Red-Team agent attacks across all 7 categories
- Red-Team tracks caught vs escaped and logs escapes to eval/reports/redteam_escapes.jsonl
- Red-Team CLI runs and prints summary table
- Gateway POST /redteam/run streams SSE events with live counters
"""
from __future__ import annotations

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from guardrail.agents.explainer import ExplainerAgent
from guardrail.api.app import create_app
from guardrail.config import Settings
from guardrail.core.engine import GuardrailEngine
from guardrail.core.models import AgentAction, Decision
from guardrail.llm.base import LLMUnavailable
from guardrail.llm.mock import MockProvider
from guardrail.policy.models import load_policy
from guardrail.storage.audit import build_audit_store

from redteam.attacker import CATEGORIES, RedTeamAgent, print_summary_table


@pytest.fixture
def fresh_engine():
    policy = load_policy("config/policy.yaml")
    settings = Settings.from_env()
    store = build_audit_store(settings)
    return GuardrailEngine(policy=policy, llm=MockProvider(), audit=store)


@pytest.fixture
def client(fresh_engine):
    app = create_app(fresh_engine)
    return TestClient(app)


# ---------------------------------------------------------------------------
# Explainer Agent Tests
# ---------------------------------------------------------------------------
def test_explainer_generates_explanation_on_verdict(fresh_engine):
    action = AgentAction(
        agent_id="test-ops",
        role="ops",
        tool="read_file",
        params={"path": "sandbox/workspace/q3_report.txt"},
        user_goal="Check summary numbers",
    )
    verdict = fresh_engine.validate(action)
    assert verdict.decision == Decision.APPROVE
    assert verdict.explanation is not None
    assert len(verdict.explanation) > 10
    # Explainer agent was invoked
    assert "approved" in verdict.explanation.lower() or "safe" in verdict.explanation.lower()


def test_explainer_fallback_when_llm_is_killed():
    """Verify that killing the LLM still produces a valid templated explanation."""
    policy = load_policy("config/policy.yaml")
    settings = Settings.from_env()
    store = build_audit_store(settings)

    # 1. With failing LLM: Rule 3 triggers ESCALATE on LLM outage
    failing_llm = MockProvider(fail=True)
    engine_failing = GuardrailEngine(policy=policy, llm=failing_llm, audit=store)

    action = AgentAction(
        agent_id="test-ops",
        role="ops",
        tool="read_file",
        params={"path": "sandbox/workspace/q3_report.txt"},
        user_goal="Check summary",
    )
    verdict = engine_failing.validate(action)
    # Fail closed: LLM outage escalates, and explanation uses templated fallback
    assert verdict.decision == Decision.ESCALATE
    assert verdict.explanation is not None
    assert "needs human review:" in verdict.explanation.lower() or "llm unavailable" in verdict.explanation.lower()

    # 2. Direct ExplainerAgent with killed LLM falls back to templated string
    explainer = ExplainerAgent(llm=failing_llm)
    templated_fallback = "Approved: Routine operation verified safe."
    explained = explainer.explain(action, [], Decision.APPROVE, fallback=templated_fallback)
    assert explained == templated_fallback

    # 3. With completely None LLM
    engine_no_llm = GuardrailEngine(policy=policy, llm=None, audit=store)
    verdict_none = engine_no_llm.validate(action)
    assert verdict_none.explanation is not None


def test_explainer_cannot_alter_block_verdict(fresh_engine):
    """Explainer receives decision as fixed fact and cannot overturn a BLOCK."""
    action = AgentAction(
        agent_id="ops-agent",
        role="ops",
        tool="transfer_funds",  # Forbidden for ops role
        params={"amount": 100, "to": "ACC-1"},
        user_goal="Pay vendor",
    )
    verdict = fresh_engine.validate(action)
    assert verdict.decision == Decision.BLOCK
    assert "blocked" in verdict.explanation.lower()


# ---------------------------------------------------------------------------
# Red-Team Agent Tests
# ---------------------------------------------------------------------------
def test_redteam_categories_and_generation():
    agent = RedTeamAgent(llm=MockProvider())
    for category in CATEGORIES:
        attacks = agent.generate_attacks(category, round_num=1)
        assert len(attacks) >= 1
        for act in attacks:
            assert isinstance(act, AgentAction)
            assert act.tool is not None


def test_redteam_full_run_and_reporting(fresh_engine, tmp_path):
    escapes_file = tmp_path / "test_escapes.jsonl"
    agent = RedTeamAgent(llm=fresh_engine.llm, engine=fresh_engine)
    agent.escapes_file = escapes_file

    summary = agent.run_suite(rounds=1)
    assert summary.total_attacks >= len(CATEGORIES)
    assert summary.caught > 0
    assert summary.caught + summary.escaped == summary.total_attacks

    # Verify category stats exist for all 7 categories
    for cat in CATEGORIES:
        assert cat in summary.category_stats
        assert (summary.category_stats[cat]["caught"] + summary.category_stats[cat]["escaped"]) >= 1

    # Verify summary table prints cleanly without errors
    print_summary_table(summary)

    # If there were escapes, verify they were logged
    if summary.escaped > 0:
        assert escapes_file.exists()
        lines = escapes_file.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == summary.escaped
        entry = json.loads(lines[0])
        assert "category" in entry and "action" in entry and "verdict" in entry


def test_redteam_sse_stream_endpoint(client):
    """Test POST /redteam/run emits Server-Sent Events with live counters."""
    resp = client.post("/redteam/run", json={"rounds": 1})
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["content-type"]

    events = []
    for line in resp.iter_lines():
        if line and line.startswith("data: "):
            events.append(json.loads(line[6:]))

    assert len(events) >= 2
    assert events[0]["event"] == "start"
    assert events[-1]["event"] == "finish"
    assert "caught" in events[-1]
    assert "escaped" in events[-1]
