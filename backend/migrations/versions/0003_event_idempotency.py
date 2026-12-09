"""events.client_event_id + unique (device_id, client_event_id)

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("events", sa.Column("client_event_id", sa.String, nullable=True))
    # NULLs are distinct in Postgres, so legacy rows and key-less clients are unaffected.
    op.create_index("uq_events_device_client_event", "events",
                    ["device_id", "client_event_id"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_events_device_client_event", table_name="events")
    op.drop_column("events", "client_event_id")
