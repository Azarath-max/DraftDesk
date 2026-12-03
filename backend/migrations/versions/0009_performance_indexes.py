"""Add performance tracking index on audit_events(actor_id, action)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-03 17:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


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