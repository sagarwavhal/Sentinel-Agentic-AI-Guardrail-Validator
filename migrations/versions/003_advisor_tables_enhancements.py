"""Add columns for advisor tables: undo_snapshots, policy_proposals, access_grants

Revision ID: 003_advisor_tables
Revises: 002_dynamic_tools
Create Date: 2026-10-03 16:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '003_advisor_tables'
down_revision: Union[str, None] = '002_dynamic_tools'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. undo_snapshots
    op.add_column(
        'undo_snapshots',
        sa.Column('ticket_id', sa.String(length=64), nullable=True),
        schema='guardrail'
    )
    op.add_column(
        'undo_snapshots',
        sa.Column('plan', sa.Text(), nullable=True),
        schema='guardrail'
    )
    op.add_column(
        'undo_snapshots',
        sa.Column('dry_run_success', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        schema='guardrail'
    )
    op.add_column(
        'undo_snapshots',
        sa.Column('restored_at', sa.DateTime(timezone=True), nullable=True),
        schema='guardrail'
    )
    op.create_index('idx_undo_ticket_id', 'undo_snapshots', ['ticket_id'], schema='guardrail')

    # 2. policy_proposals
    op.add_column(
        'policy_proposals',
        sa.Column('proposal_type', sa.String(length=32), server_default='tightening', nullable=False),
        schema='guardrail'
    )
    op.add_column(
        'policy_proposals',
        sa.Column('eval_replay_summary', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        schema='guardrail'
    )
    op.add_column(
        'policy_proposals',
        sa.Column('auto_applied', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        schema='guardrail'
    )

    # 3. access_grants
    op.add_column(
        'access_grants',
        sa.Column('agent_id', sa.String(length=128), nullable=True),
        schema='guardrail'
    )
    op.add_column(
        'access_grants',
        sa.Column('status', sa.String(length=32), server_default='PENDING', nullable=False),
        schema='guardrail'
    )
    op.alter_column('access_grants', 'granted_at', nullable=True, schema='guardrail')
    op.add_column(
        'access_grants',
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        schema='guardrail'
    )
    op.add_column(
        'access_grants',
        sa.Column('max_uses', sa.Integer(), server_default='1', nullable=False),
        schema='guardrail'
    )
    op.add_column(
        'access_grants',
        sa.Column('uses_count', sa.Integer(), server_default='0', nullable=False),
        schema='guardrail'
    )


def downgrade() -> None:
    # 3. access_grants
    op.drop_column('access_grants', 'uses_count', schema='guardrail')
    op.drop_column('access_grants', 'max_uses', schema='guardrail')
    op.drop_column('access_grants', 'expires_at', schema='guardrail')
    op.drop_column('access_grants', 'status', schema='guardrail')
    op.drop_column('access_grants', 'agent_id', schema='guardrail')

    # 2. policy_proposals
    op.drop_column('policy_proposals', 'auto_applied', schema='guardrail')
    op.drop_column('policy_proposals', 'eval_replay_summary', schema='guardrail')
    op.drop_column('policy_proposals', 'proposal_type', schema='guardrail')

    # 1. undo_snapshots
    op.drop_index('idx_undo_ticket_id', table_name='undo_snapshots', schema='guardrail')
    op.drop_column('undo_snapshots', 'restored_at', schema='guardrail')
    op.drop_column('undo_snapshots', 'dry_run_success', schema='guardrail')
    op.drop_column('undo_snapshots', 'plan', schema='guardrail')
    op.drop_column('undo_snapshots', 'ticket_id', schema='guardrail')
