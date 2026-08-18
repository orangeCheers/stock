"""Persist valuation scope and source identifier."""
from alembic import op
import sqlalchemy as sa
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None
def upgrade() -> None:
    op.add_column("source_snapshots", sa.Column("source_identifier", sa.String(length=128), nullable=True))
    op.add_column("series_observations", sa.Column("scope", sa.String(length=32), nullable=True))
def downgrade() -> None:
    op.drop_column("series_observations", "scope")
    op.drop_column("source_snapshots", "source_identifier")
