"""One simulated merchant transfer per payment."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.create_table(
        "merchant_transfers",
        sa.Column("payment_id", sa.Uuid(), sa.ForeignKey("payment_sessions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("merchant_details", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table("merchant_transfers")
