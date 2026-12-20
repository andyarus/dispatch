"""Use an isolated SQLite file or a disposable schema on TEST_DATABASE_URL."""
from concurrent.futures import ThreadPoolExecutor
from os import getenv
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend import domain, store
from backend.main import app

ID = "DP-104281"
PATH = f"/api/shipments/{ID}"
OP = {"Authorization": "Bearer test-operator"}
SCAN = {"Authorization": "Bearer test-scanner"}
DELIVERY = {
    "id": "scan-30", "at": "2026-12-20T08:00:00Z", "city": "Екатеринбург",
    "status": "delivered",
}


@pytest.fixture(scope="module")
def data():
    return domain.generate()


@pytest.fixture
def database(tmp_path, monkeypatch):
    test_url = getenv("TEST_DATABASE_URL")
    if test_url:
        schema = f"test_{uuid4().hex}"
        admin = store.make_engine(test_url)
        with admin.begin() as conn:
            conn.execute(sa.schema.CreateSchema(schema))
        url = admin.url.update_query_dict({"options": f"-csearch_path={schema}"})
        db = sa.create_engine(url)
    else:
        db = store.make_engine(f"sqlite:///{tmp_path}/api.sqlite")
    monkeypatch.setattr(store, "engine", db)
    try:
        config = Config("alembic.ini")
        command.upgrade(config, "head")
        yield db
    finally:
        db.dispose()
        if test_url:
            with admin.begin() as conn:
                conn.execute(sa.schema.DropSchema(schema, cascade=True))
            admin.dispose()


@pytest.fixture
def client(database, data, monkeypatch, request):
    monkeypatch.setenv("OPERATOR_TOKEN", "test-operator")
    monkeypatch.setenv("EVENT_TOKEN", "test-scanner")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DISPATCH_AI_MODEL", raising=False)
    if request.node.name != "test_full_snapshot":
        monkeypatch.setattr(domain, "generate", lambda: data[:3])
    with TestClient(app) as client:
        yield client


def test_full_snapshot(client, data, database):
    health = client.get("/api/health").json()
    assert health == {"status": "ok", "shipments": 10000, "database": database.dialect.name}
    response = client.get("/api/snapshot")
    assert response.headers["cache-control"] == "no-store"
    snapshot = response.json()
    assert snapshot["advice"] == domain.ADVICE
    expected = [{k: v for k, v in row.items() if k != "history"} for row in data]
    assert snapshot["rows"] == expected
    assert client.get(PATH).json() == data[0]
    assert client.get("/api/shipments/DP-999999").status_code == 404
    assert client.get("/api/shipments/DP-test").status_code == 422
    assert client.get("/metrics").status_code == 200
    command.check(Config("alembic.ini"))


def test_access_and_advice(client, monkeypatch):
    for headers in ({}, SCAN):
        assert client.post(PATH + "/advice", headers=headers).status_code == 401
        assert client.post(PATH + "/action", headers=headers, json={"state": "working", "expected_revision": 0}).status_code == 401
    assert client.post(PATH + "/events", headers=OP, json=DELIVERY).status_code == 401
    assert client.post(PATH + "/advice", headers=OP).json() == {
        "mode": "local", **domain.ADVICE["stuck"],
    }
    monkeypatch.delenv("EVENT_TOKEN")
    assert client.post(PATH + "/events", headers=OP, json=DELIVERY).status_code == 200
    monkeypatch.delenv("OPERATOR_TOKEN")
    assert client.post(PATH + "/advice", headers=OP).status_code == 503


def test_resolve_survives_restart(client):
    def act(**data):
        return client.post(PATH + "/action", headers=OP, json={"expected_revision": 0, **data})

    for invalid in ({"state": "open"}, {"state": "closed", "note": "   "},
                    {"state": "working", "id": "other"}, {"state": "closed", "note": "x" * 501}):
        assert act(**invalid).status_code == 422

    assert client.post(PATH + "/action", headers=OP, json={"state": "working"}).status_code == 422
    for invalid_revision in (None, -1, "0", False, 0.1):
        assert act(state="working", expected_revision=invalid_revision).status_code == 422
    claimed = act(state="working").json()
    assert claimed["state"] == "working" and claimed["revision"] == 1
    assert act(state="working", expected_revision=1).status_code == 409
    result = act(state="closed", note="  Скан проверен. ", expected_revision=1).json()
    assert result["state"] == "closed" and result["note"] == "Скан проверен."
    assert result["revision"] == 2
    assert act(state="working", expected_revision=2).status_code == 409
    store.seed()
    assert client.get(PATH).json() == result
    with store.engine.connect() as conn:
        assert conn.scalars(sa.select(store.journal.c.state).order_by(store.journal.c.seq)).all() == [
            "working", "closed",
        ]


def test_concurrent_replay(client):
    def submit(event):
        return client.post(PATH + "/events", headers=SCAN, json=event)

    previous = client.get(PATH).json()
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(submit, [DELIVERY] * 12))
    assert all(r.status_code == 200 and r.json()["state"] == "closed" for r in responses)
    assert all(r.json()["revision"] == 1 for r in responses)
    assert submit({**DELIVERY, "at": "2026-12-20T11:00:00+03:00"}).status_code == 200
    assert submit({**DELIVERY, "status": "failed"}).status_code == 409
    assert submit(previous["history"][0]).status_code == 200
    late = submit({**DELIVERY, "id": "scan-29", "status": "transit", "at": "2026-12-20T06:00:00Z"})
    assert late.json()["status"] == "delivered" and late.json()["revision"] == 2
    assert len(late.json()["history"]) == len(previous["history"]) + 2
    with store.engine.connect() as conn:
        assert conn.scalar(sa.select(sa.func.count()).select_from(store.journal)) == 2
    metrics = client.get("/metrics").text
    assert "dispatch_http_requests_total" in metrics and "dispatch_operation_total" in metrics
    assert ID not in metrics and "test-scanner" not in metrics


def test_invalid_events(client):
    for fields in (
        {"at": "2026-12-20T11:00:00"}, {"at": 123}, {"at": "2200-01-01T00:00:00Z"},
        {"status": "unknown"}, {"issue": "other"}, {"city": ""}, {"secret": "sensitive"},
    ):
        r = client.post(PATH + "/events", headers=SCAN, json={**DELIVERY, **fields})
        assert r.status_code == 422
        assert "sensitive" not in r.text
    assert client.get(PATH).json()["state"] == "open"


def test_database_unavailable(client, monkeypatch):
    def broken():
        raise sa.exc.SQLAlchemyError("private details")

    monkeypatch.setattr(store, "count", broken)
    r = client.get("/api/health")
    assert r.status_code == 503 and "private" not in r.text


def test_atomic_rollback_on_audit_failure(client, database):
    """Failure after UPDATE must not acknowledge delivery or erase the incident."""
    def fail_audit(_conn, _cursor, statement, *_args):
        if "INSERT INTO journal" in statement:
            raise sa.exc.SQLAlchemyError("audit unavailable")

    before = client.get(PATH).json()
    sa.event.listen(database, "before_cursor_execute", fail_audit)
    try:
        assert client.post(PATH + "/events", headers=SCAN, json=DELIVERY).status_code == 503
    finally:
        sa.event.remove(database, "before_cursor_execute", fail_audit)
    assert client.get(PATH).json() == before
    retry = client.post(PATH + "/events", headers=SCAN, json=DELIVERY)
    assert retry.json()["state"] == "closed"
    assert len(retry.json()["history"]) == len(before["history"]) + 1


def test_race_delivery_and_claim(client):
    with ThreadPoolExecutor(max_workers=2) as pool:
        claim = pool.submit(client.post, PATH + "/action", headers=OP, json={"state": "working", "expected_revision": 0})
        delivery = pool.submit(client.post, PATH + "/events", headers=SCAN, json=DELIVERY)
        assert claim.result().status_code in {200, 409}
        assert delivery.result().status_code == 200
    final = client.get(PATH).json()
    assert final["state"] == "closed" and final["status"] == "delivered"
    assert client.post(PATH + "/advice", headers=OP).json()["draft"] != domain.ADVICE["stuck"]["draft"]


def test_new_scan_prevents_stale_resolution(client):
    """The case can change between display and closure while still being open."""
    original = client.get(PATH).json()
    assert original["kind"] == "stuck" and original["state"] == "open"
    action = {
        "state": "closed", "note": "Скан выхода найден.",
        "expected_revision": original.get("revision", 0),
    }
    damage = {**DELIVERY, "status": "sorting", "issue": "damage", "city": "Москва"}
    updated = client.post(PATH + "/events", headers=SCAN, json=damage).json()
    assert updated["kind"] == "damage" and updated["state"] == "open"
    stale = client.post(PATH + "/action", headers=OP, json=action)
    assert stale.status_code == 409
    assert client.get(PATH).json() == updated
    assert client.get("/api/snapshot").json()["rows"][0]["revision"] == updated["revision"] == 1

    # Even a historical scan changes what the operator should review.
    late = {**damage, "id": "scan-26", "at": "2026-12-20T07:00:00Z"}
    assert client.post(PATH + "/events", headers=SCAN, json=late).json()["revision"] == 2
    assert client.post(PATH + "/events", headers=SCAN, json=late).json()["revision"] == 2
    action.update(expected_revision=1, note="Акт осмотра получен.")
    assert client.post(PATH + "/action", headers=OP, json=action).status_code == 409
    action.update(expected_revision=2)
    final = client.post(PATH + "/action", headers=OP, json=action).json()
    assert final["revision"] == 3 and final["state"] == "closed"
    with store.engine.connect() as conn:
        assert conn.scalar(sa.select(sa.func.count()).select_from(store.journal)) == 3
