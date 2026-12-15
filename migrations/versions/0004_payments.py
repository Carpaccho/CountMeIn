"""payments

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-15 16:46:55.194001

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('payment_sessions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('creator_user_id', sa.Uuid(), nullable=False),
        sa.Column('payment_reference', sa.String(), nullable=False),
        sa.Column('merchant_details', sa.String(), nullable=False),
        sa.Column('total_amount', sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column('currency', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('draft','awaiting_confirmations','ready_to_pay','completed','failed','expired')"),
        sa.CheckConstraint('total_amount > 0'),
        sa.ForeignKeyConstraint(['creator_user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('creator_user_id', 'payment_reference')
    )
    op.create_index(op.f('ix_payment_sessions_expires_at'), 'payment_sessions', ['expires_at'], unique=False)
    op.create_table('participant_shares',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('payment_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('participant_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=True),
        sa.Column('friend_id', sa.Uuid(), nullable=True),
        sa.Column('amount', sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.CheckConstraint("status IN ('pending','confirmed','rejected','expired')"),
        sa.CheckConstraint('amount > 0'),
        sa.ForeignKeyConstraint(['friend_id'], ['friends.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['payment_id'], ['payment_sessions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('payment_id', 'participant_id'),
        sa.UniqueConstraint('payment_id', 'position')
    )
    op.create_index(op.f('ix_participant_shares_friend_id'), 'participant_shares', ['friend_id'], unique=False)
    op.create_table('bank_operations',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('share_id', sa.Uuid(), nullable=False),
        sa.Column('payment_details', sa.String(), nullable=False),
        sa.Column('amount', sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.CheckConstraint("status IN ('pending','confirmed','rejected','expired')"),
        sa.ForeignKeyConstraint(['share_id'], ['participant_shares.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('share_id')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('bank_operations')
    op.drop_index(op.f('ix_participant_shares_friend_id'), table_name='participant_shares')
    op.drop_table('participant_shares')
    op.drop_index(op.f('ix_payment_sessions_expires_at'), table_name='payment_sessions')
    op.drop_table('payment_sessions')
