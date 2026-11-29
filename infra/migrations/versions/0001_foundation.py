"""Foundation metadata only; no business entities.

Revision ID: 0001_foundation
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    table = op.create_table(
        "system_metadata",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
    )
    op.bulk_insert(table, [{"key": "foundation", "value": {"contract_version": "0.1.0", "stage": "1"}}])


def downgrade() -> None:
    # Local development only; future business migrations need separate data-loss review.
    op.drop_table("system_metadata")
