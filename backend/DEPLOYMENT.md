# AgentVault Backend — Deployment & Backup Guide

---

## 1. Hosting Architecture Requirements

This backend requires **two persistent, long-running Python processes**:
1. **Web API (`uvicorn main:app`):** Handles HTTP requests, SSE streams (`GET /api/v1/runs/{run_id}/stream`), and enqueues jobs into Redis.
2. **Background Worker (`python -m arq app.workers.worker_settings.WorkerSettings`):** Continuously polls Redis for `execute_run_task` jobs and updates run/event rows in PostgreSQL.

**Important:** Because of the long-running ARQ worker process (and long-lived SSE connections), this backend is **not** suited for standard serverless/FaaS platforms (such as AWS Lambda or Vercel Functions). Deploy it on a container or VM host that supports persistent processes (e.g., Railway, Render, Fly.io, ECS/Fargate, or a VPS with `systemd`/Docker), running the web service and worker service as separate processes/containers sharing the same `DATABASE_URL`, `REDIS_URL`, and `SECRET_KEY`.

---

## 2. Environment Variable Configuration

- **Never commit `.env`** to Git (use `.env.example` as a reference only).
- Set `DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`, and `ENVIRONMENT` directly in your hosting platform's secret/environment variable manager (e.g., Render Environment Groups, Railway Variables, Fly.io `fly secrets set`, or Docker/ECS secret injection).
- For **Supabase** on IPv4-only hosts, use the **Session Pooler** URI (`...pooler.supabase.com:5432/postgres`).
- For **Upstash Redis**, use the TLS `rediss://` URI (`rediss://default:<password>@<host>.upstash.io:6379`).
- Run `python -m alembic upgrade head` as a release/pre-deploy command before starting the new app version.

---

## 3. PostgreSQL Backup & Restore (Supabase)

Per Supabase's official backup documentation:
- **Paid plans (Pro, Team, Enterprise):** Include **automated daily backups** (7-day retention on Pro, 14 days on Team, up to 30 days on Enterprise). Paid plans also support the **Point-in-Time Recovery (PITR)** add-on (continuous WAL archiving allowing restore down to a specific second).
- **Free tier:** **Does not include automatic daily backups or PITR.** If running on the Free tier, you must perform manual backups using the Supabase CLI (`supabase db dump` / `pg_dump`) and store dumps off-site. Note also that Free tier projects may be paused after 1 week of inactivity, and deleting a project permanently deletes all data with no recovery path.
- **Restore caveat:** Restoring from a daily backup does not preserve custom database role passwords; reset custom role passwords after a restore if applicable.

---

## 4. Redis / Upstash Role & Data Loss Impact

In this backend, Redis (Upstash) is used **only as the ARQ job queue** (`app.state.arq_pool` and `WorkerSettings.redis_settings`), **not** as persistent application storage. All durable records (`users`, `workspaces`, `workflows`, `runs`, `approvals`, `events`, `audit_logs`) are persisted in PostgreSQL.

- **Impact of Redis data loss or restart:** Only **in-flight or queued ARQ jobs** in `arq:queue` are affected. Core application data in PostgreSQL remains intact, and any run whose worker job is lost while `status="running"` can be identified via `GET /api/v1/runs/stale`.
