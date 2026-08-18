"""Add local catalog pinyin search key."""

from alembic import op
import sqlalchemy as sa


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("instruments", sa.Column("pinyin_key", sa.String(length=255), nullable=True))
    op.create_index("ix_instruments_pinyin_key", "instruments", ["pinyin_key"])


def downgrade() -> None:
    op.drop_index("ix_instruments_pinyin_key", table_name="instruments")
    op.drop_column("instruments", "pinyin_key")
