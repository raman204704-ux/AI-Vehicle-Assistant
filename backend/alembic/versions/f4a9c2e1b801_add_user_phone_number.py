"""add user phone_number

Revision ID: f4a9c2e1b801
Revises: dd81ac42d986
Create Date: 2026-12-14 18:36:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f4a9c2e1b801"
down_revision: Union[str, None] = "dd81ac42d986"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("phone_number", sa.String(length=30), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "phone_number")
