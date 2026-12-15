# AgentVault FastAPI Backend

FastAPI + SQLAlchemy + Alembic + ARQ backend for AgentVault (workspaces, agents, workflows, approvals, runs, execution events, SSE streaming, audit logs, and rate limiting).

---

## 1. Prerequisites

- **Python:** 3.11+ (verified on Python 3.13.11)
- **PostgreSQL:** Supabase PostgreSQL (or local PostgreSQL 14+)
- **Redis:** Upstash Redis (or local Redis) for the ARQ background job queue
- **Install Python dependencies:**
  ```bash
  cd backend
  pip install -r requirements.txt
  ```

---

## 2. Environment Variables

Copy `backend/.env.example` to `backend/.env` and fill in your values. Never commit `.env` to version control.

| Variable | Required | Default (`config.py`) | Description |
| --- | --- | --- | --- |
| `DATABASE_URL` | Yes | `postgresql://user:password@localhost:5432/agentvault` | SQLAlchemy PostgreSQL connection string. **Supabase note:** Use the **Session Pooler** connection string (`...pooler.supabase.com:5432/postgres`), *not* the direct connection string (`db.<project>.supabase.co`), for compatibility with networks that do not support IPv6. |
| `REDIS_URL` | Yes | `redis://localhost:6379` | Redis DSN used by FastAPI (`app.state.arq_pool`) and the ARQ worker (`WorkerSettings`). **Upstash note:** Upstash requires the TLS `rediss://` URL format (e.g. `rediss://default:<password>@<host>.upstash.io:6379`). |
| `SECRET_KEY` | Yes | `dev-secret-key-change-in-production` | HS256 signing key for JWT access tokens (`/api/v1/auth/register`, `/api/v1/auth/login`). Use a strong random secret in non-local environments. |
| `ENVIRONMENT` | No | `development` | Environment label returned by `GET /` (e.g. `development`, `staging`, `production`). |

---

## 3. Database Migrations & Seed Data

Run all Alembic migrations from scratch inside `backend/`:

```bash
cd backend
python -m alembic upgrade head
```

This creates the following PostgreSQL tables (across migrations `c5d82d546d99` through `f5372355cb51`):
- `users`
- `workspaces`
- `workspace_members`
- `agents`
- `workflows`
- `runs` (including `cancel_requested`)
- `approvals`
- `events`
- `audit_logs`

**Seeded data:** On the first call to `GET /api/v1/agents` (or `GET /api/v1/agents/{agent_id}`), 6 default agents (`research-agent`, `data-analyst`, `verification-agent`, `writer-agent`, `code-review-agent`, `security-auditor`) are automatically seeded into the `agents` table if missing.

---

## 4. Starting the Application (API + Worker)

Both processes **must run simultaneously** for workflow run execution (`POST /api/v1/runs/{run_id}/execute`) to process queued jobs:

1. **Start the FastAPI server** (Terminal 1):
   ```bash
   cd backend
   python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
   ```
2. **Start the ARQ background worker** (Terminal 2):
   ```bash
   cd backend
   python -m arq app.workers.worker_settings.WorkerSettings
   ```

---

## 5. Running the Test Suite

Tests run against an isolated in-memory SQLite database (`tests/conftest.py`) and do not require network access or modify Supabase data:

```bash
cd backend
python -m pytest tests/ -v
```

---

## 6. Interactive API Documentation

FastAPI automatically generates OpenAPI documentation when the server is running:

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **OpenAPI JSON:** `http://127.0.0.1:8000/openapi.json`
