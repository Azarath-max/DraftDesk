"""Add knowledge approval status and import metadata

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-03 20:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing documents were already trusted, so they start approved. New
    # rows default to pending unless an admin creates them through the API.
    op.add_column(
        "knowledge_documents",
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "approved",
                "rejected",
                name="knowledge_status",
                native_enum=False,
            ),
            nullable=False,
            server_default="approved",
        ),
    )
    op.alter_column("knowledge_documents", "status", server_default="pending")
    op.create_index(
        "ix_knowledge_documents_status", "knowledge_documents", ["status"]
    )

    op.add_column(
        "knowledge_documents",
        sa.Column(
            "source_type",
            sa.Enum(
                "manual",
                "pdf",
                "docx",
                "xlsx",
                "link",
                name="knowledge_source",
                native_enum=False,
            ),
            nullable=False,
            server_default="manual",
        ),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("source_url", sa.String(length=2048), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("source_filename", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("knowledge_documents", "source_filename")
    op.drop_column("knowledge_documents", "source_url")
    op.drop_column("knowledge_documents", "source_type")
    op.drop_index("ix_knowledge_documents_status", table_name="knowledge_documents")
    op.drop_column("knowledge_documents", "status")
