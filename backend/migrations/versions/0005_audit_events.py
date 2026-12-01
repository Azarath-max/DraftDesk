"""Add ticket audit trail and human approval states

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-01
"""

from enum import StrEnum

import sqlalchemy as sa
from alembic import op

from app.models import AuditAction

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


def upgrade() -> None:
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_email", sa.String(255), nullable=False),
        sa.Column(
            "action",
            sa.Enum(
                AuditAction,
                name="audit_action",
                native_enum=False,
                values_callable=values,
            ),
            nullable=False,
        ),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    for column in ("ticket_id", "actor_id", "action"):
        op.create_index(f"ix_audit_events_{column}", "audit_events", [column])


def downgrade() -> None:
    for column in ("action", "actor_id", "ticket_id"):
        op.drop_index(f"ix_audit_events_{column}", table_name="audit_events")
    op.drop_table("audit_events")
