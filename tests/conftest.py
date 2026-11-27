from pathlib import Path

import pytest

from guardrail.core.engine import GuardrailEngine
from guardrail.llm.mock import MockProvider
from guardrail.policy.models import load_policy

POLICY_PATH = Path(__file__).resolve().parents[1] / "config" / "policy.yaml"


@pytest.fixture
def policy():
    return load_policy(str(POLICY_PATH))


@pytest.fixture
def llm():
    return MockProvider()


@pytest.fixture
def engine(policy, llm):
    return GuardrailEngine(policy, llm)
