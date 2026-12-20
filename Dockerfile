FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN VITE_FULL=1 npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home dispatch
COPY backend/ backend/
COPY alembic.ini .
COPY migrations/ migrations/
COPY --from=ui /ui/dist web/dist/
USER dispatch
EXPOSE 8000
CMD ["sh","-ec","alembic upgrade head && exec uvicorn backend.main:app --host 0.0.0.0 --port 8000"]
