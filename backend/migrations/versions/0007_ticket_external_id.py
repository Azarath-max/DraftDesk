"""Store the provider message id so inbound retries are idempotent

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("external_id", sa.String(200), nullable=True))
    op.create_unique_constraint(
        "uq_tickets_owner_external_id", "tickets", ["owner_id", "external_id"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_tickets_owner_external_id", "tickets", type_="unique")
    op.drop_column("tickets", "external_id")
