"""baseline: schema as of the first Alembic release

Idempotent on purpose. Databases created before Alembic (by create_all() plus
hand-written ALTERs) already have these tables, with some newer columns missing,
so this revision creates only what is absent and then gets stamped. Every later
change should be a normal, explicit migration.

Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _tz():
    return sa.DateTime(timezone=True)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not insp.has_table("users"):
        op.create_table(
            "users",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("username", sa.String, nullable=False),
            sa.Column("password_hash", sa.String, nullable=False),
            sa.Column("role", sa.String, nullable=False),
            sa.Column("is_active", sa.Integer, nullable=False),
            sa.Column("created_at", _tz(), nullable=False),
        )
        op.create_index("ix_users_id", "users", ["id"])
        op.create_index("ix_users_username", "users", ["username"], unique=True)

    if not insp.has_table("households"):
        op.create_table(
            "households",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("owner_name", sa.String, nullable=False),
            sa.Column("address", sa.String, nullable=False),
            sa.Column("lat", sa.Float, nullable=False),
            sa.Column("lng", sa.Float, nullable=False),
            sa.Column("phone", sa.String, nullable=False),
            sa.Column("device_token", sa.String, nullable=False),
            sa.Column("created_at", _tz(), nullable=False),
            sa.Column("last_seen", _tz(), nullable=True),
        )
        op.create_index("ix_households_id", "households", ["id"])
        op.create_index("ix_households_device_token", "households", ["device_token"], unique=True)
    elif "last_seen" not in {c["name"] for c in insp.get_columns("households")}:
        op.add_column("households", sa.Column("last_seen", _tz(), nullable=True))

    if not insp.has_table("events"):
        op.create_table(
            "events",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("timestamp", sa.String, nullable=False),
            sa.Column("keyword", sa.String, nullable=False),
            sa.Column("clap_count", sa.Integer, nullable=False),
            sa.Column("category", sa.String),
            sa.Column("modifier_phrase", sa.String),
            sa.Column("outcome", sa.String, nullable=False),
            sa.Column("household_id", sa.Integer, sa.ForeignKey("households.id"), nullable=True),
            sa.Column("device_id", sa.String, nullable=False),
            sa.Column("dispatch_text", sa.String),
            sa.Column("responder_name", sa.String),
            sa.Column("responded_at", sa.String),
            sa.Column("responder_notes", sa.String),
            sa.Column("created_at", _tz(), nullable=False),
        )
        op.create_index("ix_events_id", "events", ["id"])
        op.create_index("ix_events_timestamp", "events", ["timestamp"])
        op.create_index("ix_events_household_id", "events", ["household_id"])
    else:
        have = {c["name"] for c in insp.get_columns("events")}
        for col in ("modifier_phrase", "responder_notes"):
            if col not in have:
                op.add_column("events", sa.Column(col, sa.String))


def downgrade() -> None:
    raise NotImplementedError("The baseline cannot be downgraded; restore from a backup instead.")
