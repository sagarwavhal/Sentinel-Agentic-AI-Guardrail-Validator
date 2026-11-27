"""Add status and code to tool_registry, add action/verdict/expires_at to approvals

Revision ID: 002_dynamic_tools
Revises: 001_initial
Create Date: 2026-10-03 15:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '002_dynamic_tools'
down_revision: Union[str, None] = '001_initial'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. tool_registry additions
    op.add_column(
        'tool_registry',
        sa.Column('status', sa.String(length=32), server_default='PENDING', nullable=False),
        schema='guardrail'
    )
    op.add_column(
        'tool_registry',
        sa.Column('code', sa.Text(), nullable=True),
        schema='guardrail'
    )

    # 2. approvals additions
    op.add_column(
        'approvals',
        sa.Column('action_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        schema='guardrail'
    )
    op.add_column(
        'approvals',
        sa.Column('verdict_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        schema='guardrail'
    )
    op.add_column(
        'approvals',
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        schema='guardrail'
    )


def downgrade() -> None:
    op.drop_column('approvals', 'expires_at', schema='guardrail')
    op.drop_column('approvals', 'verdict_json', schema='guardrail')
    op.drop_column('approvals', 'action_json', schema='guardrail')
    op.drop_column('tool_registry', 'code', schema='guardrail')
    op.drop_column('tool_registry', 'status', schema='guardrail')
