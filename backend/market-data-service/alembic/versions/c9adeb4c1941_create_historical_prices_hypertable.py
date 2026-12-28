"""create historical_prices hypertable

Revision ID: c9adeb4c1941
Revises: 12f8fff360cd
Create Date: 2026-12-13 18:10:48.756115

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c9adeb4c1941'
down_revision: Union[str, Sequence[str], None] = '12f8fff360cd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "historical_prices",
        sa.Column("instrument_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("interval", sa.String(length=10), nullable=False),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("open", sa.Numeric(18, 4), nullable=False),
        sa.Column("high", sa.Numeric(18, 4), nullable=False),
        sa.Column("low", sa.Numeric(18, 4), nullable=False),
        sa.Column("close", sa.Numeric(18, 4), nullable=False),
        sa.Column("volume", sa.BigInteger(), nullable=False),
        sa.Column("turnover", sa.Numeric(20, 4), nullable=True),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            name="fk_historical_prices_instrument_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "instrument_id",
            "timestamp",
            "interval",
            "source",
            name="pk_historical_prices",
        ),
        sa.CheckConstraint(
            "interval IN ('1d', '1w', '1mo')",
            name="ck_historical_prices_interval",
        ),
        sa.CheckConstraint("open > 0", name="ck_historical_prices_open_positive"),
        sa.CheckConstraint("close > 0", name="ck_historical_prices_close_positive"),
        sa.CheckConstraint(
            "high >= GREATEST(open, close)",
            name="ck_historical_prices_high_valid",
        ),
        sa.CheckConstraint(
            "low <= LEAST(open, close)",
            name="ck_historical_prices_low_valid",
        ),
        sa.CheckConstraint("volume >= 0", name="ck_historical_prices_volume_non_negative"),
        sa.CheckConstraint(
            "turnover IS NULL OR turnover >= 0",
            name="ck_historical_prices_turnover_non_negative",
        ),
    )

    op.execute(
        "SELECT create_hypertable('historical_prices', 'timestamp', if_not_exists => TRUE);"
    )

    op.create_index(
        "ix_historical_prices_instrument_timestamp_desc",
        "historical_prices",
        ["instrument_id", sa.text("timestamp DESC")],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_historical_prices_instrument_timestamp_desc",
        table_name="historical_prices",
    )
    op.drop_table("historical_prices")