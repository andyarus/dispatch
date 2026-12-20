"""Single-origin HTTP application for the operator workspace."""

from contextlib import asynccontextmanager
from os import getenv
from pathlib import Path
from secrets import compare_digest
from time import perf_counter
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Path as URLPath, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.exc import SQLAlchemyError

from . import assistant, domain, store

HTTP = Counter("dispatch_http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram("dispatch_http_seconds", "Time to response headers", ["method", "route"])
OPERATIONS = Counter("dispatch_operation_total", "Business operations", ["operation", "result"])
ShipmentID = Annotated[str, URLPath(pattern=r"^DP-[0-9]{6}$")]


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    state: Literal["working", "closed"]
    expected_revision: int = Field(strict=True, ge=0)
    note: str = Field(default="", max_length=500, pattern=r"^[^\x00]*$")

    @model_validator(mode="after")
    def closed_with_note(self):
        if self.state == "closed" and not self.note:
            raise ValueError("Укажите результат решения.")
        return self


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,80}$")
    at: AwareDatetime
    status: Literal["created", "sorting", "transit", "pickup", "courier", "failed", "delivered"]
    city: str = Field(min_length=1, max_length=100, pattern=r"^[\p{L}][\p{L} .'-]*$")
    issue: Literal["address", "damage"] | None = None

    @field_validator("at", mode="before")
    @classmethod
    def iso_datetime(cls, value):
        if not isinstance(value, str) or "T" not in value:
            raise ValueError("Требуется дата ISO 8601 с часовым поясом.")
        return value

    @field_validator("at")
    @classmethod
    def moscow_time(cls, value):
        if not 2000 <= value.year <= 2100:
            raise ValueError("Дата вне диапазона.")
        return value.astimezone(domain.MSK)


@asynccontextmanager
async def lifespan(_app):
    store.seed()
    try:
        yield
    finally:
        store.engine.dispose()


app = FastAPI(title="Dispatch · Операции доставки", version="1.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1500, compresslevel=3)
bearer = HTTPBearer(auto_error=False)


def require(role: Literal["operator", "carrier"]):
    def verify(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        expected = getenv("OPERATOR_TOKEN")
        if role == "carrier":
            expected = getenv("EVENT_TOKEN") or expected
        if not expected:
            raise HTTPException(503, "Ключ для этой операции не настроен.")
        if not credentials or not compare_digest(credentials.credentials.encode(), expected.encode()):
            raise HTTPException(401, "Проверьте ключ доступа.", headers={"WWW-Authenticate": "Bearer"})

    return Depends(verify)


operator = require("operator")
carrier = require("carrier")


@app.middleware("http")
async def observe(request: Request, call_next):
    start = perf_counter()
    status = "500"
    try:
        response = await call_next(request)
        status = str(response.status_code)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    finally:
        # Route templates, never arbitrary paths or shipment numbers.
        route = getattr(request.scope.get("route"), "path", None) or "other"
        method = request.method if request.method in {"GET", "POST", "HEAD"} else "OTHER"
        HTTP.labels(method, route, status).inc()
        LATENCY.labels(method, route).observe(perf_counter() - start)


@app.exception_handler(RequestValidationError)
async def invalid(_request, error):
    # Do not reflect submitted bodies or credentials in error details.
    return JSONResponse({"detail": "Проверьте номер, формат полей и обязательные данные."}, 422)


@app.exception_handler(store.Missing)
async def missing(_request, error):
    return JSONResponse({"detail": "Отправление не найдено."}, 404)


@app.exception_handler(store.Conflict)
async def conflict(request, error):
    operation = "event" if request.url.path.endswith("/events") else "action"
    OPERATIONS.labels(operation, "conflict").inc()
    return JSONResponse({"detail": str(error)}, 409)


@app.exception_handler(SQLAlchemyError)
async def db_error(_request, error):
    return JSONResponse({"detail": "Хранилище временно недоступно."}, 503)


@app.get("/api/health")
def health():
    return {"status": "ok", "shipments": store.count(), "database": store.engine.dialect.name}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.get("/api/snapshot")
def snapshot():
    return JSONResponse({"rows": store.snapshot(), "advice": domain.ADVICE})


@app.get("/api/shipments/{id}")
def shipment(id: ShipmentID):
    return store.get(id)


@app.post("/api/shipments/{id}/action", dependencies=[operator])
def act(id: ShipmentID, action: Action):
    row = store.act(id, action.state, action.note, action.expected_revision)
    OPERATIONS.labels("action", action.state).inc()
    return row


@app.post("/api/shipments/{id}/events", dependencies=[carrier])
def receive(id: ShipmentID, event: Event):
    row, applied = store.receive(id, event.model_dump(mode="json", exclude_none=True))
    OPERATIONS.labels("event", "accepted" if applied else "duplicate").inc()
    return row


@app.post("/api/shipments/{id}/advice", dependencies=[operator])
def advice(id: ShipmentID):
    result = assistant.suggest(store.get(id))
    OPERATIONS.labels("advice", result["mode"]).inc()
    return result


dist = Path(__file__).resolve().parents[1] / "web" / "dist"
if (dist / "index.html").is_file():
    app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
