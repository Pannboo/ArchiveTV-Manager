"""lineup engine: versioned channel manifests, bump decks

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-30 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'lineup_versions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('channel_id', sa.Integer(), sa.ForeignKey('channels.id', ondelete='CASCADE'), nullable=False),
        sa.Column('v', sa.Integer(), nullable=False),
        sa.Column('items', sa.JSON(), nullable=False),
        sa.Column('epoch_ms', sa.BigInteger(), nullable=False),
        sa.Column('effective_at_ms', sa.BigInteger(), nullable=False),
        sa.Column('start_index', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('block', sa.JSON(), nullable=True),
        sa.Column('bumps', sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column('reason', sa.String(32), nullable=False, server_default='publish'),
        sa.Column('actor', sa.String(64), nullable=False, server_default='system'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('channel_id', 'v', name='uq_lineup_versions_channel_v'),
    )
    op.create_index('ix_lineup_versions_channel_id', 'lineup_versions', ['channel_id'])
    with op.batch_alter_table('channels', schema=None) as batch_op:
        batch_op.add_column(sa.Column('bump_every_minutes', sa.Integer(), nullable=False, server_default='30'))
        batch_op.add_column(sa.Column('bumps', sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
    with op.batch_alter_table('channel_items', schema=None) as batch_op:
        batch_op.add_column(sa.Column('in_s', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('out_s', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('channel_items', schema=None) as batch_op:
        batch_op.drop_column('out_s')
        batch_op.drop_column('in_s')
    with op.batch_alter_table('channels', schema=None) as batch_op:
        batch_op.drop_column('bumps')
        batch_op.drop_column('bump_every_minutes')
    op.drop_index('ix_lineup_versions_channel_id', 'lineup_versions')
    op.drop_table('lineup_versions')
