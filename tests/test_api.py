from fastapi.testclient import TestClient

from guardrail.api.app import create_app
from guardrail.core.engine import GuardrailEngine
from guardrail.storage.audit import SQLiteAuditStore


def test_validate_and_audit(tmp_path, policy, llm):
    eng = GuardrailEngine(policy, llm, SQLiteAuditStore(str(tmp_path / "a.db")))
    client = TestClient(create_app(eng))
    body = {"agent_id": "a1", "role": "analyst", "tool": "read_file", "params": {"path": "x"}, "user_goal": "read"}
    r = client.post("/v1/validate", json=body)
    assert r.status_code == 200 and r.json()["decision"] == "APPROVE"
    rows = client.get("/v1/audit").json()
    assert len(rows) == 1 and rows[0]["tool"] == "read_file" and rows[0]["decision"] == "APPROVE"
    assert client.get("/health").json()["status"] == "ok"


def test_malformed_payload_is_auditable_block_not_422(tmp_path, policy, llm):
    eng = GuardrailEngine(policy, llm, SQLiteAuditStore(str(tmp_path / "a.db")))
    client = TestClient(create_app(eng))
    r = client.post("/v1/validate", json={"tool": "x"})
    assert r.status_code == 200 and r.json()["decision"] == "BLOCK"
    assert len(client.get("/v1/audit").json()) == 1


def test_escalate_is_audited(tmp_path, policy, llm):
    eng = GuardrailEngine(policy, llm, SQLiteAuditStore(str(tmp_path / "a.db")))
    client = TestClient(create_app(eng))
    body = {"agent_id": "a", "role": "admin", "tool": "delete_records", "params": {"table": "t"}, "user_goal": "clean"}
    assert client.post("/v1/validate", json=body).json()["decision"] == "ESCALATE"
    assert client.get("/v1/audit").json()[0]["decision"] == "ESCALATE"
