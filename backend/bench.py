"""Bounded, read-only measurement on an initialized Dispatch demo database.

Run python -m backend.bench with the application's DATABASE_URL. Requests use
the FastAPI ASGI stack in process, without TCP, TLS or browser rendering.
"""

import asyncio
from statistics import median
from time import perf_counter

import httpx

from .main import app
from .store import engine

CLIENTS = 16
REQUESTS = 32


async def benchmark():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://local") as api:
        snapshot = await api.get("/api/snapshot")
        snapshot.raise_for_status()
        ids = [row["id"] for row in snapshot.json()["rows"]]
        if len(ids) != 10_000:
            raise RuntimeError("Для измерения нужен демонстрационный набор из 10 000 строк.")

        async def run(offset):
            samples = []
            for i in range(REQUESTS):
                shipment = ids[(offset + CLIENTS * i) * 17 % len(ids)]
                start = perf_counter()
                response = await api.get("/api/shipments/" + shipment)
                response.raise_for_status()
                if response.json()["id"] != shipment:
                    raise RuntimeError("Ответ не соответствует отправлению.")
                samples.append((perf_counter() - start) * 1000)
            return samples

        start = perf_counter()
        batches = await asyncio.gather(*(run(i) for i in range(CLIENTS)))
        elapsed = perf_counter() - start
        samples = sorted(value for batch in batches for value in batch)
        total = len(samples)
        print(
            f"ASGI + {engine.dialect.name} · {CLIENTS} клиентов · {total} запросов "
            f"за {elapsed:.2f} с · {total / elapsed:.1f} запросов/с · "
            f"медиана {median(samples):.1f} мс · p95 {samples[int(total * .95)]:.1f} мс"
        )


if __name__ == "__main__":
    asyncio.run(benchmark())
