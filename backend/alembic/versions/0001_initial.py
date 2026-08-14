"""Create the local market-data cache tables."""

from alembic import op
import sqlalchemy as sa


revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "instruments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("code", sa.String(length=32), nullable=False, unique=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
    )
    op.create_index("ix_instruments_code", "instruments", ["code"])
    op.create_table(
        "source_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("instrument_id", sa.String(length=36), sa.ForeignKey("instruments.id"), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("checksum", sa.String(length=128), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_source_snapshots_instrument_id", "source_snapshots", ["instrument_id"])
    op.create_index("ix_source_snapshots_source", "source_snapshots", ["source"])
    op.create_index("ix_source_snapshots_fetched_at", "source_snapshots", ["fetched_at"])
    op.create_table(
        "series_observations",
        sa.Column("instrument_id", sa.String(length=36), sa.ForeignKey("instruments.id"), primary_key=True),
        sa.Column("metric", sa.String(length=32), primary_key=True),
        sa.Column("observed_on", sa.Date(), primary_key=True),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=64), primary_key=True),
        sa.Column("frequency", sa.String(length=16), nullable=False),
        sa.UniqueConstraint(
            "instrument_id", "metric", "observed_on", "source", name="uq_observation_identity"
        ),
    )
    op.create_index(
        "ix_series_observations_metric_observed_on",
        "series_observations",
        ["metric", "observed_on"],
    )
    op.create_table(
        "refresh_states",
        sa.Column("instrument_id", sa.String(length=36), sa.ForeignKey("instruments.id"), primary_key=True),
        sa.Column("source", sa.String(length=64), primary_key=True),
        sa.Column("last_successful_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_code", sa.String(length=32), nullable=True),
    )
    op.create_index("ix_refresh_states_source", "refresh_states", ["source"])
    op.create_table(
        "preferences",
        sa.Column("key", sa.String(length=128), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("preferences")
    op.drop_index("ix_refresh_states_source", table_name="refresh_states")
    op.drop_table("refresh_states")
    op.drop_index("ix_series_observations_metric_observed_on", table_name="series_observations")
    op.drop_table("series_observations")
    op.drop_index("ix_source_snapshots_fetched_at", table_name="source_snapshots")
    op.drop_index("ix_source_snapshots_source", table_name="source_snapshots")
    op.drop_index("ix_source_snapshots_instrument_id", table_name="source_snapshots")
    op.drop_table("source_snapshots")
    op.drop_index("ix_instruments_code", table_name="instruments")
    op.drop_table("instruments")
