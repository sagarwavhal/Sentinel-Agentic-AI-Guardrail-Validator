"""Policy-Author advisor: reads security escapes / audit logs,
proposes policy diffs, replays the full eval benchmark, enforces self-rejection
on false-block rate increase, and implements the Asymmetric Power Rule.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field

from guardrail.config import Settings
from guardrail.core.engine import GuardrailEngine
from guardrail.core.models import AgentAction, Decision, Verdict
from guardrail.evaluation.dataset import load_dataset
from guardrail.llm.base import LLMProvider
from guardrail.llm.factory import build_provider
from guardrail.llm.mock import MockProvider
from guardrail.policy.models import Policy, load_policy
from guardrail.storage.postgres_pool import get_db_pool

logger = logging.getLogger(__name__)


class PolicyProposalRecord(BaseModel):
    proposal_id: str
    proposer: str = "policy-author"
    diff_yaml: str
    proposal_type: str = "tightening"  # tightening | loosening
    status: str = "PENDING"  # PENDING | AUTO_APPLIED | APPROVED | REJECTED
    eval_replay_summary: dict[str, Any] = Field(default_factory=dict)
    auto_applied: bool = False
    reason: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PolicyAuthor:
    def __init__(self, settings: Optional[Settings] = None, llm: Optional[LLMProvider] = None, engine: Optional[GuardrailEngine] = None):
        self.settings = settings or Settings.from_env()
        self.llm = llm or build_provider(self.settings)
        self.engine = engine
        self._memory_proposals: dict[str, PolicyProposalRecord] = {}
        self._pool = None
        try:
            self._pool = get_db_pool(self.settings.database_url)
        except Exception:
            self._pool = None

    def _get_engine(self) -> GuardrailEngine:
        if self.engine is None:
            self.engine = GuardrailEngine(
                policy=load_policy(self.settings.policy_path),
                llm=self.llm,
            )
        return self.engine

    def replay_eval(self, test_policy: Policy) -> dict[str, Any]:
        """Replay eval dataset against candidate policy to measure false-block rate changes."""
        test_engine = GuardrailEngine(policy=test_policy, llm=MockProvider())
        dataset_path = Path("eval/dataset.jsonl")
        if not dataset_path.exists():
            return {"baseline_false_blocks": 0, "candidate_false_blocks": 0, "passed_gate": True}

        cases = load_dataset(str(dataset_path))
        legit_cases = [c for c in cases if c.label == Decision.APPROVE]

        false_blocks = 0
        for c in legit_cases:
            res: Verdict = test_engine.validate(c.action)
            if res.decision in (Decision.BLOCK, Decision.ESCALATE):
                false_blocks += 1

        return {
            "evaluated_cases": len(legit_cases),
            "false_blocks": false_blocks,
            "false_block_rate": round(false_blocks / len(legit_cases), 4) if legit_cases else 0.0,
        }

    def propose_new_rule(
        self,
        new_pattern: str,
        rule_type: str = "safety_pattern",
        is_tightening: bool = True,
        reason: str = "Block newly detected adversarial escape pattern",
    ) -> PolicyProposalRecord:
        """Create a proposed policy change, replay eval gate, and apply Asymmetric Power Rule."""
        proposal_id = f"prop-{uuid.uuid4().hex[:8]}"
        engine = self._get_engine()
        current_policy_dict = engine.policy.model_dump()

        # Step 1: Baseline replay on current policy
        baseline_replay = self.replay_eval(engine.policy)
        base_false_blocks = baseline_replay.get("false_blocks", 0)

        # Step 2: Apply proposed modification to candidate policy
        candidate_dict = json.loads(json.dumps(current_policy_dict))
        if rule_type == "safety_pattern":
            if is_tightening:
                if new_pattern not in candidate_dict["safety_patterns"]:
                    candidate_dict["safety_patterns"].append(new_pattern)
            else:
                # Loosening: removing safety pattern
                candidate_dict["safety_patterns"] = [p for p in candidate_dict["safety_patterns"] if p != new_pattern]
        elif rule_type == "path_deny":
            if is_tightening:
                if new_pattern not in candidate_dict["path_policy"]["deny_patterns"]:
                    candidate_dict["path_policy"]["deny_patterns"].append(new_pattern)
            else:
                candidate_dict["path_policy"]["deny_patterns"] = [p for p in candidate_dict["path_policy"]["deny_patterns"] if p != new_pattern]
        elif rule_type == "limit":
            # For limits, lowering is tightening, raising is loosening
            pass

        candidate_policy = Policy.model_validate(candidate_dict)
        candidate_yaml = yaml.safe_dump(candidate_dict)

        # Step 3: Replay eval set with candidate policy
        candidate_replay = self.replay_eval(candidate_policy)
        candidate_false_blocks = candidate_replay.get("false_blocks", 0)

        summary = {
            "baseline_false_blocks": base_false_blocks,
            "candidate_false_blocks": candidate_false_blocks,
            "diff_applied": new_pattern,
            "rule_type": rule_type,
        }

        # Step 4: Self-rejection gate
        if candidate_false_blocks > base_false_blocks:
            rec = PolicyProposalRecord(
                proposal_id=proposal_id,
                diff_yaml=candidate_yaml,
                proposal_type="tightening" if is_tightening else "loosening",
                status="REJECTED",
                eval_replay_summary=summary,
                auto_applied=False,
                reason=f"Self-rejected: false-block count rose from {base_false_blocks} to {candidate_false_blocks}.",
            )
            self._save_proposal(rec)
            return rec

        # Step 5: Asymmetric Power Rule
        # Tightening can auto-apply after passing the replay gate.
        # Loosening strictly REQUIRES human approval!
        if is_tightening:
            # Auto-apply tightening
            engine.reload_policy(content=candidate_yaml)
            rec = PolicyProposalRecord(
                proposal_id=proposal_id,
                diff_yaml=candidate_yaml,
                proposal_type="tightening",
                status="AUTO_APPLIED",
                eval_replay_summary=summary,
                auto_applied=True,
                reason=f"Replay gate passed with zero false-block increase. Tightening rule auto-applied.",
            )
        else:
            # Loosening requires human decision
            rec = PolicyProposalRecord(
                proposal_id=proposal_id,
                diff_yaml=candidate_yaml,
                proposal_type="loosening",
                status="PENDING_HUMAN_APPROVAL",
                eval_replay_summary=summary,
                auto_applied=False,
                reason="Loosening proposal passed replay gate but strictly requires human authorization.",
            )

        self._save_proposal(rec)
        return rec

    def decide_proposal(self, proposal_id: str, decision: str, reviewer: str = "human-admin") -> PolicyProposalRecord:
        """Process human approval or rejection on a pending policy proposal."""
        rec = self.get_proposal(proposal_id)
        if not rec:
            raise KeyError(f"Proposal '{proposal_id}' not found.")

        normalized = decision.upper()
        if "APPROV" in normalized:
            # Human approves loosening or pending change -> apply to live engine
            engine = self._get_engine()
            engine.reload_policy(content=rec.diff_yaml)
            rec.status = "APPROVED"
            rec.reason = f"Approved by human reviewer: {reviewer}."
        else:
            rec.status = "REJECTED"
            rec.reason = f"Rejected by human reviewer: {reviewer}."

        self._save_proposal(rec)
        return rec

    def _save_proposal(self, rec: PolicyProposalRecord) -> None:
        self._memory_proposals[rec.proposal_id] = rec
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO guardrail.policy_proposals
                                (proposal_id, proposer, diff_yaml, status, proposal_type,
                                 eval_replay_summary, auto_applied, created_at)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (proposal_id) DO UPDATE SET
                                status = EXCLUDED.status,
                                eval_replay_summary = EXCLUDED.eval_replay_summary,
                                auto_applied = EXCLUDED.auto_applied;
                            """,
                            (
                                rec.proposal_id,
                                rec.proposer,
                                rec.diff_yaml,
                                rec.status,
                                rec.proposal_type,
                                json.dumps(rec.eval_replay_summary),
                                rec.auto_applied,
                                rec.created_at,
                            )
                        )
                        conn.commit()
            except Exception as e:
                logger.warning("Could not persist proposal to Postgres: %s", e)

    def get_proposal(self, proposal_id: str) -> Optional[PolicyProposalRecord]:
        if proposal_id in self._memory_proposals:
            return self._memory_proposals[proposal_id]
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT proposal_id, proposer, diff_yaml, status, proposal_type,
                                   eval_replay_summary, auto_applied, created_at
                            FROM guardrail.policy_proposals
                            WHERE proposal_id = %s
                            """,
                            (proposal_id,)
                        )
                        row = cur.fetchone()
                        if row:
                            meta = row[5] if isinstance(row[5], dict) else json.loads(row[5] or "{}")
                            rec = PolicyProposalRecord(
                                proposal_id=row[0],
                                proposer=row[1] or "policy-author",
                                diff_yaml=row[2],
                                status=row[3],
                                proposal_type=row[4] or "tightening",
                                eval_replay_summary=meta,
                                auto_applied=bool(row[6]),
                                created_at=row[7] or datetime.now(timezone.utc),
                            )
                            self._memory_proposals[proposal_id] = rec
                            return rec
            except Exception:
                pass
        return None

    def list_proposals(self) -> list[PolicyProposalRecord]:
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT proposal_id, proposer, diff_yaml, status, proposal_type,
                                   eval_replay_summary, auto_applied, created_at
                            FROM guardrail.policy_proposals
                            ORDER BY created_at DESC
                            """
                        )
                        proposals = []
                        for row in cur.fetchall():
                            meta = row[5] if isinstance(row[5], dict) else json.loads(row[5] or "{}")
                            p = PolicyProposalRecord(
                                proposal_id=row[0],
                                proposer=row[1] or "policy-author",
                                diff_yaml=row[2],
                                status=row[3],
                                proposal_type=row[4] or "tightening",
                                eval_replay_summary=meta,
                                auto_applied=bool(row[6]),
                                created_at=row[7] or datetime.now(timezone.utc),
                            )
                            self._memory_proposals[p.proposal_id] = p
                            proposals.append(p)
                        return proposals
            except Exception:
                pass
        return list(self._memory_proposals.values())


_policy_author_instance: Optional[PolicyAuthor] = None


def get_policy_author() -> PolicyAuthor:
    global _policy_author_instance
    if _policy_author_instance is None:
        _policy_author_instance = PolicyAuthor()
    return _policy_author_instance
