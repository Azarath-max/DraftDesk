"""Add the admin flag to users

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-03 18:05:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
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
    # No-op on a fresh database; promotes the account on an existing one.
    op.execute(
        sa.text("UPDATE users SET is_admin = true WHERE email = :email").bindparams(
            email=ADMIN_EMAIL
        )
    )


def downgrade() -> None:
    op.drop_column("users", "is_admin")
