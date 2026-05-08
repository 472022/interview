# Interview Backend

Modern Python backend that replaces both the legacy `dora-main` LiveKit agent and
the heavy API surface in the Next.js app. One codebase, three processes:

- `app.api`     — FastAPI HTTP service (interview CRUD, LiveKit tokens, artifacts)
- `app.agent`   — LiveKit agent worker (Google Realtime; persists transcript live)
- `app.workers` — Arq job queue (NVIDIA Kimi analysis, post-processing)

Postgres for persistence, Redis for cache + job queue, OpenTelemetry + Prometheus
for observability, structlog for JSON logging.

## Quick start

```bash
cp .env.example .env          # fill in secrets
docker compose up -d postgres redis
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.api.main:app --reload    # HTTP API on :8000
python -m app.agent.worker dev       # LiveKit agent
arq app.workers.main.WorkerSettings  # background jobs
```

Or full stack: `docker compose up`.

## Frontend contracts

- All HTTP routes mirror those previously served by Next.js under `/api/*`.
  Frontend points `NEXT_PUBLIC_BACKEND_URL` at this service.
- DataPacket topics (`interview.config`, `interview.control`) are unchanged.
- NextAuth JWTs are verified server-side via the shared `NEXTAUTH_SECRET`.

See [the plan](../../../C:/Users/Prathamesh/.claude/plans/analyze-and-understand-the-memoized-axolotl.md)
for full architecture and rollout phases.
