"""Rules are pure functions. The fixtures and tests don't open a database."""
import json
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from itertools import permutations

import pytest

from backend.domain import ADVICE, NOW, PRIORITY, advice, detect, feed, generate
from backend.export import export


@pytest.fixture(scope="module")
def rows():
    return generate()


def scan(name="next", stage="transit", hours=0, city="Екатеринбург"):
    return {"id": name, "status": stage, "at": (NOW - timedelta(hours=hours)).isoformat(), "city": city}


def test_simulator_repeatable_and_complete(rows):
    assert rows == generate()
    assert rows[0]["id"] == "DP-104281"
    assert rows[0]["kind"] == "stuck"
    assert len(rows) == len({r["id"] for r in rows}) == 10_000
    assert Counter(r["state"] for r in rows) == {
        None: 9440, "working": 114, "open": 286, "closed": 160,
    }
    assert {r["kind"] for r in rows if r["state"] == "open"} == set(ADVICE)
    for r in rows:
        history = r["history"]
        assert r["origin"] != r["dest"]
        assert history[0]["at"] == r["created"]
        assert history[-1]["at"] == r["at"]
        assert history[-1]["status"] == r["status"]
        assert all(e["at"].endswith("+03:00") for e in history)
        assert [e["at"] for e in history] == sorted(e["at"] for e in history)
        assert len({e["id"] for e in history}) == len(history)
        assert r["priority"] == PRIORITY.get(r["kind"])
        rule = detect(history[-1], r["dest"], datetime.fromisoformat(r["due"]))
        if r["state"] == "closed":
            assert r["note"] and r["status"] == "delivered" and rule is None
            assert detect(history[-2], r["dest"], datetime.fromisoformat(r["due"])) == r["kind"]
        else:
            assert rule == r["kind"]


def test_export_rejoins_exactly(rows, tmp_path):
    export(tmp_path)
    data = json.loads((tmp_path / "demo.json").read_text(encoding="utf-8"))
    events = json.loads((tmp_path / "history.json").read_text(encoding="utf-8"))
    assert data["advice"] == ADVICE
    assert all("history" not in r for r in data["rows"])
    assert [{**r, "history": events[r["id"]]} for r in data["rows"]] == rows


@pytest.mark.parametrize(("stage", "age", "due", "result"), [
    ("sorting", 24, 6, "stuck"), ("sorting", 23.99, 6, None),
    ("transit", 48, 0, "missing"), ("transit", 47.99, 0, None),
    ("transit", 48, -1, "overdue"), ("pickup", 12, 24, "storage"),
    ("pickup", 12, 24.01, None), ("pickup", 12, 0, "storage"),
    ("failed", 6, -2, "failed"), ("delivered", 6, -2, None),
])
def test_limits(stage, age, due, result):
    assert detect(scan(stage=stage, hours=age), "Екатеринбург", NOW + timedelta(hours=due)) == result


def test_history_replay_uses_instants_and_immutable_inputs(rows):
    r = rows[0]
    before = deepcopy(r)
    e = scan("replay", "courier", 1)
    sent = feed(r, e)
    same = dict(e, at=(NOW - timedelta(hours=1)).astimezone(timezone.utc).isoformat(), issue=None)
    assert feed(sent, same) == sent
    with pytest.raises(ValueError, match="занят"):
        feed(sent, dict(e, city="Казань"))
    assert r == before
    assert sent["state"] == "closed"
    e["city"] = "Тверь"
    assert sent["history"][-1]["city"] != "Тверь"


def test_any_order_of_delivery_and_late_updates(rows):
    r = rows[0]
    events = [scan("a", "sorting", 2), scan("b", "transit", 1), scan("c", "delivered")]
    for order in permutations(events):
        current = r
        for e in order:
            current = feed(current, e)
        assert current["status"] == "delivered"
        assert current["state"] == "closed"
        assert len(current["history"]) == len(r["history"]) + 3
        assert current["kind"] == "stuck"
        assert current["priority"] == "high"
        later = feed(current, scan("z", "failed", -1))
        assert later["status"] == "delivered" and later["at"] == events[-1]["at"]
        assert [e["id"] for e in later["history"]][-4:] == ["a", "b", "c", "z"]


def test_new_issue_and_delivery(rows):
    r = next(row for row in rows if row["status"] == "created")
    changed = feed(r, dict(scan("problem", "sorting"), issue="damage"))
    assert changed["kind"] == "damage" and changed["state"] == "open"
    assert changed["priority"] == "high"
    delivered = feed({**changed, "state": "working"}, scan("receipt", "delivered", -1))
    assert delivered["state"] == "closed" and delivered["note"]
    assert feed(delivered, scan("receipt", "delivered", -1)) == delivered
    assert advice(delivered) != ADVICE["damage"]
    assert feed(r, scan("ok", "delivered"))["state"] is None
    assert feed(r, scan("wrong", "pickup", city="Казань"))["kind"] == "mismatch"


def test_preserves_active_processing_and_late_event(rows):
    working = dict(rows[0], state="working")
    delayed = feed(working, scan("old", "transit", 49.5))
    assert delayed["state"] == "working" and delayed["at"] == working["at"]
    assert feed(working, scan("again", "sorting", 35))["state"] == "working"


@pytest.mark.parametrize("bad", [
    {"id": ""}, {"status": "unknown"}, {"issue": "other"}, {"city": " "},
    {"at": "2026-12-19T05:17:00"}, {"extra": 5}, {"at": "invalid"},
    {"status": "delivered", "at": "2026-01-01T00:00:00Z"},
])
def test_rejects_invalid_event(rows, bad):
    with pytest.raises(ValueError):
        feed(rows[0], {**scan(), **bad})


def test_advice_never_echoes_note_or_personal_data():
    for kind in [None, *ADVICE]:
        result = advice({"kind": kind, "note": "личное сообщение", "id": "DP-104281"})
        assert result.keys() == {"reason", "draft", "action"}
        assert all(v and "личное" not in v and "DP-" not in v for v in result.values())
        if kind:
            assert result == ADVICE[kind] and result is not ADVICE[kind]
