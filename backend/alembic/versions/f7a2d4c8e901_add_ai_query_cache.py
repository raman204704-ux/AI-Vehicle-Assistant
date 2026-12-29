"""add ai_query_cache table

Revision ID: f7a2d4c8e901
Revises: e5f1c8a9d203
Create Date: 2026-12-29 13:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f7a2d4c8e901"
down_revision: Union[str, Sequence[str], None] = "e5f1c8a9d203"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_query_cache",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=False),
        sa.Column("documents_retrieved", sa.Integer(), server_default="0", nullable=False),
        sa.Column("documents_indexed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("hit_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_query_cache_id"), "ai_query_cache", ["id"], unique=False)
    op.create_index(
        op.f("ix_ai_query_cache_cache_key"),
        "ai_query_cache",
        ["cache_key"],
        unique=True,
    )
    op.create_index(
        op.f("ix_ai_query_cache_expires_at"),
        "ai_query_cache",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_ai_query_cache_expires_at"), table_name="ai_query_cache")
    op.drop_index(op.f("ix_ai_query_cache_cache_key"), table_name="ai_query_cache")
    op.drop_index(op.f("ix_ai_query_cache_id"), table_name="ai_query_cache")
    op.drop_table("ai_query_cache")
