"""One document per shipment and a separate append-only change journal."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None


def upgrade():
    op.create_table(
        "shipments",
        sa.Column("id", sa.String(9), primary_key=True),
        sa.Column("seq", sa.Integer, unique=True, nullable=False),
        sa.Column("data", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    )
    op.create_table(
        "journal",
        sa.Column("seq", sa.Integer, primary_key=True),
        sa.Column("shipment", sa.String(9), sa.ForeignKey("shipments.id"), nullable=False),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column("event_id", sa.String(80)),
        sa.Column("state", sa.String(16)),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("shipment", "event_id", name="one_event_per_shipment"),
    )


def downgrade():
    op.drop_table("journal")
    op.drop_table("shipments")
