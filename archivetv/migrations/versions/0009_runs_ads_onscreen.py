"""show runs, commercial pods, on-screen graphics, sign-off hours

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-30 21:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('channels', schema=None) as batch_op:
        batch_op.add_column(sa.Column('series_run', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('ads_channel_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('ad_seconds', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('on_screen', sa.String(16), nullable=False, server_default='off'))
        batch_op.add_column(sa.Column('signoff', sa.JSON(), nullable=True))
        batch_op.create_foreign_key('fk_channels_ads_channel_id', 'channels', ['ads_channel_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('channels', schema=None) as batch_op:
        batch_op.drop_constraint('fk_channels_ads_channel_id', type_='foreignkey')
        batch_op.drop_column('signoff')
        batch_op.drop_column('on_screen')
        batch_op.drop_column('ad_seconds')
        batch_op.drop_column('ads_channel_id')
        batch_op.drop_column('series_run')
