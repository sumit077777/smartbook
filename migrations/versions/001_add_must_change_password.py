"""add must_change_password to users

Revision ID: 001_add_must_change_password
Revises:
Create Date: 2026-04-10
"""
from alembic import op
import sqlalchemy as sa

revision = '001_add_must_change_password'
down_revision = '000_initial_baseline'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'users',
        sa.Column('must_change_password', sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column('users', 'must_change_password')
