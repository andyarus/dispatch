"""The shipment is the transactional unit. Every accepted change has an audit row."""

from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone
from os import getenv
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.dialects.postgresql import JSONB

from . import domain

metadata = sa.MetaData()
document = sa.JSON().with_variant(JSONB(), "postgresql")
shipments = sa.Table(
    "shipments", metadata,
    sa.Column("id", sa.String(9), primary_key=True),
    sa.Column("seq", sa.Integer, unique=True, nullable=False),
    sa.Column("data", document, nullable=False),
)
journal = sa.Table(
    "journal", metadata,
    sa.Column("seq", sa.Integer, primary_key=True),
    sa.Column("shipment", sa.ForeignKey("shipments.id"), nullable=False),
    sa.Column("operation", sa.String(16), nullable=False),
    sa.Column("event_id", sa.String(80)),
    sa.Column("state", sa.String(16)),
    sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("shipment", "event_id", name="one_event_per_shipment"),
)


def make_engine(url: str):
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    options = {"timeout": 15} if url.startswith("sqlite") else {}
    return sa.create_engine(url, pool_pre_ping=True, connect_args=options)


engine = make_engine(getenv("DATABASE_URL", "sqlite:///./dispatch.sqlite3"))


class Missing(LookupError):
    pass


class Conflict(ValueError):
    pass


@contextmanager
def write():
    with engine.begin() as conn:
        if engine.dialect.name == "sqlite":
            # SQLite ignores SELECT ... FOR UPDATE. Acquire the writer lock up front.
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        yield conn


def seed():
    if engine.dialect.name == "sqlite":
        # Local runs use the same schema revision as Compose and CI.
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        command.upgrade(config, "head")
    with write() as conn:
        if engine.dialect.name == "postgresql":
            # Parallel application processes must not both bootstrap the fixture.
            conn.exec_driver_sql("LOCK TABLE shipments IN SHARE ROW EXCLUSIVE MODE")
        if conn.scalar(sa.select(shipments.c.id).limit(1)) is None:
            rows = domain.generate()
            conn.execute(shipments.insert(), [
                {"id": row["id"], "seq": i, "data": row}
                for i, row in enumerate(rows)
            ])


def count():
    with engine.connect() as conn:
        return conn.scalar(sa.select(sa.func.count()).select_from(shipments))


def snapshot():
    data = shipments.c.data
    if engine.dialect.name == "postgresql":
        data = data.op("-")(sa.literal("history", type_=sa.Text()))
    with engine.connect() as conn:
        rows = conn.scalars(sa.select(data).order_by(shipments.c.seq)).all()
    for row in rows:
        row.pop("history", None)
    return rows


def get(shipment_id: str):
    with engine.connect() as conn:
        row = conn.scalar(sa.select(shipments.c.data).where(shipments.c.id == shipment_id))
        if row is None:
            raise Missing
        return row


def change(shipment_id: str, operation: str, transform: Callable[[dict], dict],
           event_id: str | None = None) -> tuple[dict, bool]:
    condition = shipments.c.id == shipment_id
    with write() as conn:
        current = conn.scalar(sa.select(shipments.c.data).where(condition).with_for_update())
        if current is None:
            raise Missing
        changed = transform(current)
        if changed == current:
            return current, False
        # A historical scan also changes the evidence available to the operator.
        changed["revision"] = current.get("revision", 0) + 1
        conn.execute(shipments.update().where(condition).values(data=changed))
        conn.execute(journal.insert().values(
            shipment=shipment_id, operation=operation, event_id=event_id,
            state=changed["state"], received_at=datetime.now(timezone.utc),
        ))
    return changed, True


def act(shipment_id: str, state: str, note: str, expected_revision: int):
    def transition(row):
        # Compare only after acquiring the row lock. A scan can replace one
        # open incident with another while retaining the same state.
        if expected_revision != row.get("revision", 0):
            raise Conflict("Карточка изменилась. Обновите её и проверьте новые данные.")
        if row["state"] not in ("open", "working") or row["state"] == state:
            raise Conflict("Состояние уже изменилось. Обновите карточку.")
        return {**row, "state": state, "note": note}

    return change(shipment_id, "action", transition)[0]


def receive(shipment_id: str, event: dict):
    def transition(row):
        try:
            return domain.feed(row, event)
        except ValueError as exc:
            raise Conflict("Событие противоречит истории отправления.") from exc

    return change(shipment_id, "event", transition, event["id"])
