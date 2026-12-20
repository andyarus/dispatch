from backend.worker import inspect_rows


def test_inconsistencies_are_counted_once_per_shipment():
    row = dict(kind="stuck", priority="high", state="working", status="sorting", note="")
    counts, bad = inspect_rows([
        row, dict(row, state="open", priority="low"),
        dict(row, kind=None, state=None, priority=None),
        dict(row, state="closed", note="Решено"),
        dict(row, state="closed"),
        dict(row, kind=None, status="delivered"),
    ])
    assert counts == {"high": 2, "low": 1, "medium": 0}
    assert bad == 2
