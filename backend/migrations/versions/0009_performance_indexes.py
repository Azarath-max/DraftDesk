"""Add performance tracking index on audit_events(actor_id, action)

Revision ID: 2ab13b1
Revises: a23eae1
Create Date: 2026-12-03 17:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "2ab13b1"
down_revision = "a23eae1"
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