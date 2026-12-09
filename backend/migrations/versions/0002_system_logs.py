"""persistent admin system logs

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "system_logs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("level", sa.String, nullable=False),
        sa.Column("source", sa.String, nullable=False),
        sa.Column("message", sa.String, nullable=False),
    )
    op.create_index("ix_system_logs_ts", "system_logs", ["ts"])


def downgrade() -> None:
    op.drop_index("ix_system_logs_ts", table_name="system_logs")
    op.drop_table("system_logs")
