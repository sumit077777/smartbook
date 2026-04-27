"""Convert Slot.start_time and end_time from TIMESTAMPTZ to TIMESTAMP (naive UTC)

All other datetime columns in the project use naive UTC datetimes via _utcnow().
Keeping start_time/end_time as TIMESTAMPTZ caused mixed-aware/naive comparisons
that would raise TypeError at runtime. This migration aligns the columns.

Revision ID: 002_slot_datetime_naive
Revises: 001_add_must_change_password
Create Date: 2026-04-11
"""
from alembic import op
import sqlalchemy as sa

revision = '002_slot_datetime_naive'
down_revision = '001_add_must_change_password'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('slots') as batch_op:
        batch_op.alter_column(
            'start_time',
            existing_type=sa.DateTime(timezone=True),
            type_=sa.DateTime(),
            existing_nullable=False,
            postgresql_using='start_time AT TIME ZONE \'UTC\'',
        )
        batch_op.alter_column(
            'end_time',
            existing_type=sa.DateTime(timezone=True),
            type_=sa.DateTime(),
            existing_nullable=False,
            postgresql_using='end_time AT TIME ZONE \'UTC\'',
        )


def downgrade():
    with op.batch_alter_table('slots') as batch_op:
        batch_op.alter_column(
            'start_time',
            existing_type=sa.DateTime(),
            type_=sa.DateTime(timezone=True),
            existing_nullable=False,
            postgresql_using='start_time AT TIME ZONE \'UTC\'',
        )
        batch_op.alter_column(
            'end_time',
            existing_type=sa.DateTime(),
            type_=sa.DateTime(timezone=True),
            existing_nullable=False,
            postgresql_using='end_time AT TIME ZONE \'UTC\'',
        )
