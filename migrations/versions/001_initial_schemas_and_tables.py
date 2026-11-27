"""Initial migration: guardrail and business schemas and tables

Revision ID: 001_initial
Revises: 
Create Date: 2026-10-03 14:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create schemas
    op.execute("CREATE SCHEMA IF NOT EXISTS guardrail;")
    op.execute("CREATE SCHEMA IF NOT EXISTS business;")

    # 2. Schema guardrail tables
    # guardrail.audit
    op.create_table(
        'audit',
        sa.Column('request_id', sa.String(length=64), primary_key=True),
        sa.Column('ts', sa.Float(), nullable=False),
        sa.Column('agent_id', sa.String(length=128), nullable=True),
        sa.Column('role', sa.String(length=64), nullable=True),
        sa.Column('tool', sa.String(length=128), nullable=True),
        sa.Column('decision', sa.String(length=32), nullable=False),
        sa.Column('policy_version', sa.String(length=32), nullable=True),
        sa.Column('latency_ms', sa.Float(), nullable=True),
        sa.Column('payload_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('verdict_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        schema='guardrail'
    )
    op.create_index('idx_audit_agent_id', 'audit', ['agent_id'], schema='guardrail')
    op.create_index('idx_audit_decision', 'audit', ['decision'], schema='guardrail')
    op.create_index('idx_audit_ts', 'audit', [sa.text('ts DESC')], schema='guardrail')

    # guardrail.tool_registry
    op.create_table(
        'tool_registry',
        sa.Column('tool_name', sa.String(length=128), primary_key=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('parameters_schema', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('allowed_roles', postgresql.ARRAY(sa.String(length=64)), nullable=True),
        sa.Column('blast_radius', sa.String(length=32), nullable=True),
        sa.Column('reversible', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('undo_tool', sa.String(length=128), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        schema='guardrail'
    )

    # guardrail.approvals
    op.create_table(
        'approvals',
        sa.Column('approval_id', sa.String(length=64), primary_key=True),
        sa.Column('request_id', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=32), server_default='PENDING', nullable=False),
        sa.Column('reviewed_by', sa.String(length=128), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('comments', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['request_id'], ['guardrail.audit.request_id'], ondelete='CASCADE'),
        schema='guardrail'
    )

    # guardrail.sessions
    op.create_table(
        'sessions',
        sa.Column('session_id', sa.String(length=64), primary_key=True),
        sa.Column('agent_id', sa.String(length=128), nullable=False),
        sa.Column('cumulative_risk', sa.Float(), server_default='0.0', nullable=False),
        sa.Column('status', sa.String(length=32), server_default='ACTIVE', nullable=False),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        schema='guardrail'
    )

    # guardrail.access_grants
    op.create_table(
        'access_grants',
        sa.Column('grant_id', sa.String(length=64), primary_key=True),
        sa.Column('role', sa.String(length=64), nullable=False),
        sa.Column('tool_name', sa.String(length=128), nullable=False),
        sa.Column('scope', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('granted_by', sa.String(length=128), nullable=True),
        sa.Column('granted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        schema='guardrail'
    )

    # guardrail.policy_proposals
    op.create_table(
        'policy_proposals',
        sa.Column('proposal_id', sa.String(length=64), primary_key=True),
        sa.Column('proposer', sa.String(length=128), nullable=True),
        sa.Column('diff_yaml', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=32), server_default='DRAFT', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        schema='guardrail'
    )

    # guardrail.undo_snapshots
    op.create_table(
        'undo_snapshots',
        sa.Column('snapshot_id', sa.String(length=64), primary_key=True),
        sa.Column('request_id', sa.String(length=64), nullable=True),
        sa.Column('tool_name', sa.String(length=128), nullable=False),
        sa.Column('state_before', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('revert_action', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['request_id'], ['guardrail.audit.request_id'], ondelete='SET NULL'),
        schema='guardrail'
    )

    # 3. Schema business tables
    # business.customers
    op.create_table(
        'customers',
        sa.Column('customer_id', sa.String(length=64), primary_key=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False, unique=True),
        sa.Column('tier', sa.String(length=32), server_default='standard', nullable=False),
        sa.Column('balance', sa.Numeric(precision=14, scale=2), server_default='0.00', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        schema='business'
    )

    # business.orders
    op.create_table(
        'orders',
        sa.Column('order_id', sa.String(length=64), primary_key=True),
        sa.Column('customer_id', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=32), server_default='pending', nullable=False),
        sa.Column('total_amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('items', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['customer_id'], ['business.customers.customer_id'], ondelete='CASCADE'),
        schema='business'
    )

    # business.ledger
    op.create_table(
        'ledger',
        sa.Column('entry_id', sa.String(length=64), primary_key=True),
        sa.Column('from_account', sa.String(length=64), nullable=False),
        sa.Column('to_account', sa.String(length=64), nullable=False),
        sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('currency', sa.String(length=8), server_default='USD', nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        schema='business'
    )


def downgrade() -> None:
    # business tables
    op.drop_table('ledger', schema='business')
    op.drop_table('orders', schema='business')
    op.drop_table('customers', schema='business')

    # guardrail tables
    op.drop_table('undo_snapshots', schema='guardrail')
    op.drop_table('policy_proposals', schema='guardrail')
    op.drop_table('access_grants', schema='guardrail')
    op.drop_table('sessions', schema='guardrail')
    op.drop_table('approvals', schema='guardrail')
    op.drop_table('tool_registry', schema='guardrail')
    op.drop_index('idx_audit_ts', table_name='audit', schema='guardrail')
    op.drop_index('idx_audit_decision', table_name='audit', schema='guardrail')
    op.drop_index('idx_audit_agent_id', table_name='audit', schema='guardrail')
    op.drop_table('audit', schema='guardrail')

    # schemas
    op.execute("DROP SCHEMA IF EXISTS business CASCADE;")
    op.execute("DROP SCHEMA IF EXISTS guardrail CASCADE;")
