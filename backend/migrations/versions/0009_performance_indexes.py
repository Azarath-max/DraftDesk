"""Add performance tracking indexes

Revision ID: 0009_performance_indexes
Revises: 0008_ticket_draft_edited
Create Date: 2026-12-03 17:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


def upgrade():
    # Add index for fast per-user audit event counting
    op.create_index(
        "ix_audit_events_actor_id_action",
        "audit_events",
        ["actor_id", "action"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_audit_events_actor_id_action",
        table_name="audit_events",
    )