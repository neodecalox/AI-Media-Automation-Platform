"""M0 bootstrap schema marker.

Revision ID: 0001_m0_bootstrap
Revises:
Create Date: 2026-12-26
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_m0_bootstrap"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.create_table(
        "platform_bootstrap",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("schema_label", sa.Text(), nullable=False),
        sa.Column(
            "applied_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.execute(
        "INSERT INTO platform_bootstrap (id, schema_label) VALUES (1, 'm0')"
    )


def downgrade() -> None:
    op.drop_table("platform_bootstrap")
