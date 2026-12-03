"""Add admin flag and the per-account performance index

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-03 17:30:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

# The one account that should get admin privileges on an existing database.
ADMIN_EMAIL = "cpe.panopio.johngabriel@gmail.com"


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "is_admin", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    # Supports per-account counts grouped by audit action.
    op.create_index(
        "ix_audit_events_actor_id_action",
        "audit_events",
        ["actor_id", "action"],
        unique=False,
    )
    # No-op on a fresh database; promotes the account on an existing one.
    op.execute(
        sa.text("UPDATE users SET is_admin = true WHERE email = :email").bindparams(
            email=ADMIN_EMAIL
        )
    )


def downgrade() -> None:
    op.drop_index("ix_audit_events_actor_id_action", table_name="audit_events")
    op.drop_column("users", "is_admin")
