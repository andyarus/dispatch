"""Check an isolated, freshly provisioned Compose stack. No writes needed."""
from http.client import HTTPException
import json
import time
from urllib.error import URLError
from urllib.request import urlopen


def read(url):
    with urlopen(url, timeout=8) as response:
        return response.read().decode()


def ready():
    query = "http://127.0.0.1:9090/api/v1/query?query="
    result = json.loads(read(query + "dispatch_audit_timestamp_seconds"))["data"]["result"]
    return (
        result and float(result[0]["value"][1]) > 0
        and json.loads(read("http://127.0.0.1:3000/api/health"))["database"] == "ok"
    )


if __name__ == "__main__":
    base = "http://127.0.0.1:8000"
    assert "<html" in read(base + "/").lower()
    assert json.loads(read(base + "/api/health")) == {
        "status": "ok", "shipments": 10_000, "database": "postgresql"
    }
    assert len(json.loads(read(base + "/api/snapshot"))["rows"]) == 10_000
    assert "dispatch_http_requests_total" in read(base + "/metrics")
    for _ in range(40):
        try:
            if ready():
                print("API, PostgreSQL, Redis, Celery, Prometheus and Grafana ready")
                break
        except (URLError, OSError, HTTPException, json.JSONDecodeError):
            pass
        time.sleep(2)
    else:
        raise SystemExit("Missing audit timestamp in Prometheus or Grafana offline")
