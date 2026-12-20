"""Read-only consistency check. Use one Celery solo process per metrics endpoint."""
import os
from collections import Counter
from time import time

from celery import Celery
from celery.signals import worker_ready
from prometheus_client import Counter as PromCounter, Gauge, start_http_server

from .store import snapshot

app = Celery("dispatch", broker=os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"))
app.conf.update(
    task_ignore_result=True,
    accept_content=["json"],
    beat_schedule={
        "check-queue": {
            "task": "dispatch.audit",
            "schedule": 60.0,
            "options": {"expires": 55},
        }
    },
)
last = Gauge("dispatch_audit_timestamp_seconds", "Last completed queue inspection")
pending = Gauge("dispatch_pending", "Active incidents", ["priority"])
invalid = Gauge("dispatch_inconsistent", "Shipments with inconsistent incident state")
errors = PromCounter("dispatch_audit_failures", "Failed queue inspections")


def inspect_rows(rows):
    """Inspect an immutable database snapshot. Never modify operator state."""
    counts = Counter()
    bad = 0
    for row in rows:
        active = row["state"] in {"open", "working"}
        if active:
            counts[row["priority"]] += 1
        has_incident = row["kind"] is not None
        if (
            has_incident != (row["state"] is not None)
            or has_incident != (row["priority"] is not None)
            or (active and row["status"] == "delivered")
            or (row["state"] == "closed" and not row["note"].strip())
        ):
            bad += 1
    return {p: counts[p] for p in ("high", "medium", "low")}, bad


@app.task(name="dispatch.audit")
def audit():
    with errors.count_exceptions():
        counts, bad = inspect_rows(snapshot())
        for priority, value in counts.items():
            pending.labels(priority=priority).set(value)
        invalid.set(bad)
        last.set(time())
        return {"queue": counts, "inconsistent": bad}


@worker_ready.connect
def start_metrics(sender, **kwargs):
    start_http_server(
        int(os.getenv("WORKER_METRICS_PORT", "9101")),
        addr=os.getenv("WORKER_METRICS_HOST", "127.0.0.1"),
    )
    audit.apply_async(expires=55)
