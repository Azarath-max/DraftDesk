"""Track whether a human edited the AI draft before approving it

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tickets",
        sa.Column("draft_edited", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_tickets_owner_status", "tickets", ["owner_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_tickets_owner_status", table_name="tickets")
    op.drop_column("tickets", "draft_edited")
