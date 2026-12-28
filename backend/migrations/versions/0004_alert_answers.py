"""events: resident answers and the added service's acceptance

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_COLUMNS = ("answer_hurt", "answer_situation", "also_responder_name", "also_responded_at")


def upgrade() -> None:
    for name in _COLUMNS:
        op.add_column("events", sa.Column(name, sa.String, nullable=True))


def downgrade() -> None:
    for name in reversed(_COLUMNS):
        op.drop_column("events", name)
