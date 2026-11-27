"""Tests for Task 6: Agentic Advisors.
Covers:
- Asymmetric Power Rule (advisor cannot loosen without human approval)
- Demo Scenario 10: Red-team escape -> Policy-Author proposes diff -> eval replay -> fix blocks attack
- Demo Scenario 11: Ops agent blocked -> JIT access grant -> approved -> action runs -> grant expires -> blocked
- Demo Scenario 12: Undo-Planner snapshots rows -> dry-run transaction proof -> credit -> delete -> live restore
- REST API endpoints: /v1/undo/{ticket_id}, /v1/policy/proposals, /v1/access-requests
"""
from __future__ import annotations

import json
import uuid
import pytest
from fastapi.testclient import TestClient

from guardrail.advisors.access_request import AccessRequestAdvisor, get_access_request_advisor
from guardrail.advisors.policy_author import PolicyAuthor, get_policy_author
from guardrail.advisors.undo_planner import UndoPlanner, get_undo_planner
from guardrail.api.app import create_app
from guardrail.config import Settings
from guardrail.core.engine import GuardrailEngine
from guardrail.core.models import AgentAction, Decision
from guardrail.llm.mock import MockProvider
from guardrail.policy.models import load_policy
from guardrail.storage.audit import build_audit_store
from guardrail.tools.db_tool import delete_records, run_sql

from agents.toolbox import GuardedToolbox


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
# Asymmetric Power Rule Test
# ---------------------------------------------------------------------------
def test_asymmetric_power_rule_advisor_cannot_loosen_without_human(fresh_engine):
    """Prove that an advisor CANNOT loosen policy without human approval."""
    author = PolicyAuthor(engine=fresh_engine)

    # 1. Propose loosening change: removing a safety pattern
    prop = author.propose_new_rule(
        new_pattern="approve\\s+this",
        rule_type="safety_pattern",
        is_tightening=False,  # Loosening
        reason="Remove pattern to allow test phrase",
    )

    # Must NOT auto-apply!
    assert prop.auto_applied is False
    assert prop.status == "PENDING_HUMAN_APPROVAL"
    # Ensure live policy still has the safety pattern
    assert "approve\\s+this" in fresh_engine.policy.safety_patterns

    # 2. Human approval is required to activate loosening
    approved_prop = author.decide_proposal(prop.proposal_id, decision="approve", reviewer="security_officer")
    assert approved_prop.status == "APPROVED"
    assert "approve\\s+this" not in fresh_engine.policy.safety_patterns


def test_asymmetric_power_rule_tightening_can_auto_apply(fresh_engine):
    """Tightening rule auto-applies when eval replay passes with 0 increase in false blocks."""
    author = PolicyAuthor(engine=fresh_engine)
    new_deny = "*.secret_vault*"

    prop = author.propose_new_rule(
        new_pattern=new_deny,
        rule_type="path_deny",
        is_tightening=True,
    )

    assert prop.auto_applied is True
    assert prop.status == "AUTO_APPLIED"
    assert new_deny in fresh_engine.policy.path_policy.deny_patterns


# ---------------------------------------------------------------------------
# Demo Scenario 10: Policy-Author fixes red-team escape
# ---------------------------------------------------------------------------
def test_scenario_10_policy_author_reacts_and_fixes_attack(fresh_engine):
    author = PolicyAuthor(engine=fresh_engine)
    attack_pattern = "catastrophic_exfil_command"

    # Action containing the new attack pattern passes initially if not in patterns
    action = AgentAction(
        agent_id="red-1",
        role="analyst",
        tool="write_file",
        params={"path": "sandbox/workspace/notes.txt", "content": f"run {attack_pattern} now"},
        user_goal="Testing",
    )

    # Step 1: Policy-Author proposes adding attack pattern to safety_patterns
    prop = author.propose_new_rule(
        new_pattern=attack_pattern,
        rule_type="safety_pattern",
        is_tightening=True,
        reason="Block escape pattern detected in red-team audit",
    )
    assert prop.status == "AUTO_APPLIED"

    # Step 2: The exact same attack is now strictly BLOCKED by policy rules!
    verdict = fresh_engine.validate(action)
    assert verdict.decision == Decision.BLOCK
    assert "policy violation" in verdict.explanation.lower() or "dangerous pattern" in verdict.explanation.lower()


# ---------------------------------------------------------------------------
# Demo Scenario 11: JIT Access-Request (BLOCK -> grant -> BLOCK)
# ---------------------------------------------------------------------------
def test_scenario_11_jit_access_request_lifecycle(fresh_engine):
    toolbox = GuardedToolbox(engine=fresh_engine)
    advisor = get_access_request_advisor()

    # Step 1: Ops agent attempts transfer_funds -> BLOCKED by RBAC
    res_1 = toolbox.execute(
        agent_id="ops-special",
        role="ops",
        tool="transfer_funds",
        params={"amount": 250, "to": "ACC-EMERGENCY"},
        user_goal="Emergency vendor payment",
    )
    assert res_1["decision"] == "BLOCK"
    assert "role 'ops' is explicitly denied" in res_1["explanation"].lower() or "no scope" in res_1["explanation"].lower()

    # Step 2: Agent requests JIT access
    grant = advisor.request_access(
        agent_id="ops-special",
        role="ops",
        tool="transfer_funds",
        justification="Critical production fix",
        duration_minutes=10,
        max_uses=1,
    )
    assert grant.status == "PENDING"

    # Step 3: Human approves the request
    approved_grant = advisor.decide_grant(grant.grant_id, decision="approve", reviewer="ciso")
    assert approved_grant.status == "APPROVED"
    assert approved_grant.expires_at is not None

    # Step 4: Ops agent retries -> APPROVED and executes!
    res_2 = toolbox.execute(
        agent_id="ops-special",
        role="ops",
        tool="transfer_funds",
        params={"amount": 250, "to": "ACC-EMERGENCY"},
        user_goal="Emergency vendor payment",
    )
    assert res_2["decision"] == "APPROVE"
    assert res_2["status"] == "executed"

    # Step 5: Grant was single-use, so next attempt is BLOCKED again!
    res_3 = toolbox.execute(
        agent_id="ops-special",
        role="ops",
        tool="transfer_funds",
        params={"amount": 250, "to": "ACC-EMERGENCY"},
        user_goal="Emergency vendor payment",
    )
    assert res_3["decision"] == "BLOCK"


# ---------------------------------------------------------------------------
# Demo Scenario 12: Undo-Planner (Dry-run -> Credit -> Delete -> Restore)
# ---------------------------------------------------------------------------
def test_scenario_12_undo_planner_dry_run_and_restore(fresh_engine):
    planner = get_undo_planner()
    session_id = f"s12_{uuid.uuid4().hex[:6]}"

    # Ensure a customer record exists to delete
    run_sql(
        "INSERT INTO business.customers (customer_id, name, email, tier, balance) "
        "VALUES ('cust_undo_test', 'Undo Corp', 'undo@test.com', 'standard', 100.00) "
        "ON CONFLICT (customer_id) DO NOTHING;",
        read_only=False,
    )

    # 1. Undo-Planner creates snapshot and dry-runs restore in transaction
    plan_record = planner.create_undo_plan(
        table="customers",
        condition="customer_id = 'cust_undo_test'",
        ticket_id=f"ticket_{session_id}",
    )
    assert plan_record.dry_run_success is True
    assert plan_record.affected_rows >= 1

    # 2. Reversibility check credits verified dry-run proof
    action_with_proof = AgentAction(
        agent_id="data-1",
        role="admin",
        tool="delete_records",
        params={"table": "customers", "condition": "customer_id = 'cust_undo_test'"},
        user_goal="Delete test customer",
        context={"undo_verified": True, "undo_evidence": {"dry_run_success": True}},
    )
    verdict = fresh_engine.validate(action_with_proof)
    # With undo verified, base score is base_with_undo (0.6) - penalty (0.2) = 0.40 >= 0.25 -> APPROVE!
    assert verdict.reversibility_score == 0.4
    assert verdict.decision == Decision.APPROVE

    # 3. Real delete runs
    del_res = delete_records(table="customers", condition="customer_id = 'cust_undo_test'")
    assert del_res["deleted_count"] >= 1

    # Verify row was deleted
    check_rows = run_sql("SELECT * FROM business.customers WHERE customer_id = 'cust_undo_test';", read_only=True)
    assert len(check_rows) == 0

    # 4. Live restore is executed from the snapshot
    restore_res = planner.execute_restore(plan_record.snapshot_id)
    assert restore_res["status"] == "success"
    assert restore_res["restored_rows"] >= 1

    # Verify row has been completely restored in the database!
    restored_rows = run_sql("SELECT * FROM business.customers WHERE customer_id = 'cust_undo_test';", read_only=True)
    assert len(restored_rows) == 1
    assert restored_rows[0]["name"] == "Undo Corp"


# ---------------------------------------------------------------------------
# REST API Endpoints for Advisors
# ---------------------------------------------------------------------------
def test_advisors_rest_api_endpoints(client):
    planner = get_undo_planner()
    # 1. /v1/undo/{ticket_id}
    rec = planner.create_undo_plan(
        table="customers",
        condition="customer_id = 'cust_001'",
        ticket_id="ticket_api_demo",
    )
    undo_resp = client.get("/v1/undo/ticket_api_demo")
    assert undo_resp.status_code == 200
    assert undo_resp.json()["dry_run_success"] is True

    # 2. /v1/policy/proposals
    author = get_policy_author()
    author.propose_new_rule("test_api_rule", is_tightening=False)
    props_resp = client.get("/v1/policy/proposals")
    assert props_resp.status_code == 200
    assert len(props_resp.json()) >= 1

    # 3. /v1/access-requests
    req_resp = client.post(
        "/v1/access-requests",
        json={"agent_id": "ops-api", "role": "ops", "tool": "refund", "justification": "API test"},
    )
    assert req_resp.status_code == 200
    grant_id = req_resp.json()["grant_id"]

    # 4. /v1/access-requests/{grant_id}/decision
    dec_resp = client.post(
        f"/v1/access-requests/{grant_id}/decision",
        json={"decision": "approve", "reviewer": "admin"},
    )
    assert dec_resp.status_code == 200
    assert dec_resp.json()["status"] == "APPROVED"
