"""add user last_active_at

Revision ID: c9d4e1f2a701
Revises: b7c3d9e2a410
Create Date: 2026-12-16 16:17:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c9d4e1f2a701"
down_revision: Union[str, Sequence[str], None] = "b7c3d9e2a410"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "last_active_at")
