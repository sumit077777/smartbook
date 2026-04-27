"""Initial baseline — stamps existing schema so flask db migrate diffs correctly.

This migration is intentionally empty. It represents the schema created by
db.create_all() before Alembic was introduced. Run once on existing databases:

    flask db stamp 000_initial_baseline

Revision ID: 000_initial_baseline
Revises:
Create Date: 2026-04-10
"""
from alembic import op
import sqlalchemy as sa

revision = '000_initial_baseline'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    pass  # baseline — schema already exists


def downgrade():
    pass
