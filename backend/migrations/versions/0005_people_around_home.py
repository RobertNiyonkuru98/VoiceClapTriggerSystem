"""people around the home: sector, trusted people, community first responders, alert links

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_TZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("households", sa.Column("sector", sa.String, nullable=True))
    op.add_column("households", sa.Column("share_address_with_volunteers", sa.Boolean,
                                          nullable=False, server_default=sa.false()))
    op.create_table(
        "trusted_people",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("household_id", sa.Integer, sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("phone", sa.String, nullable=False),
        sa.Column("relation", sa.String, nullable=False),
        sa.Column("share_address", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", _TZ, nullable=False),
    )
    op.create_index("ix_trusted_people_household_id", "trusted_people", ["household_id"])
    op.create_table(
        "community_responders",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("phone", sa.String, nullable=False, unique=True),
        sa.Column("sector", sa.String, nullable=False),
        sa.Column("status", sa.String, nullable=False, server_default="pending"),
        sa.Column("created_at", _TZ, nullable=False),
    )
    op.create_table(
        "alert_links",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("event_id", sa.Integer, sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("trusted_id", sa.Integer, sa.ForeignKey("trusted_people.id", ondelete="CASCADE")),
        sa.Column("volunteer_id", sa.Integer, sa.ForeignKey("community_responders.id", ondelete="CASCADE")),
        sa.Column("token_hash", sa.String, nullable=False, unique=True),
        sa.Column("created_at", _TZ, nullable=False),
        sa.Column("expires_at", _TZ, nullable=False),
        sa.Column("response", sa.String),
        sa.Column("responded_at", _TZ),
    )
    op.create_index("ix_alert_links_event_id", "alert_links", ["event_id"])
    op.create_index("uq_alert_links_trusted", "alert_links", ["event_id", "trusted_id"], unique=True)
    op.create_index("uq_alert_links_volunteer", "alert_links", ["event_id", "volunteer_id"], unique=True)


def downgrade() -> None:
    op.drop_table("alert_links")
    op.drop_table("community_responders")
    op.drop_table("trusted_people")
    op.drop_column("households", "share_address_with_volunteers")
    op.drop_column("households", "sector")
