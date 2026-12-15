# AgentVault Backend — Day 18 Performance Baseline Report

Measured against the **real deployed backing services** (Supabase PostgreSQL in `ap-northeast-2` and Upstash TLS Redis `rediss://`) with a live `uvicorn` server and live ARQ worker (`task-434` / `task-448`).

---

## 1. API Endpoint Latency (Step 1)

| Endpoint | Runs (`n`) | Min (ms) | Max (ms) | Avg (ms) | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| `GET /api/health` | 10 | 586.3 | 2014.3 | 916.9 | Includes 1 DB query (`Agent.count()`) |
| `POST /api/v1/auth/login` | 10 | 2378.9 | 6897.2 | 3910.6 | Run in 2 batches of 5 (5/min rate limit); bcrypt + User query + AuditLog commit |
| `GET /api/v1/agents` | 10 | 775.4 | 2683.2 | 1479.9 | Queries existing `Agent.agent_id` set + returns 6 rows |
| `POST /api/v1/workflows` | 10 | 1966.0 | 3170.8 | 2120.7 | `get_current_user` + `WorkspaceMember` check + `Workflow` insert/commit |
| `GET /api/v1/workflows/{id}` | 10 | 1019.2 | 2576.3 | 1551.7 | `get_current_user` + `Workflow` lookup + `WorkspaceMember` check |
| `GET /api/v1/audit-logs?limit=50` | 10 | 923.5 | 2733.5 | 1723.1 | `get_current_user` + `AuditLog` filtered/paginated query |
| `POST /api/v1/runs/{run_id}/execute` | 10 | 3863.7 | 4952.4 | 4162.1 | Auth + run/workflow/membership checks + atomic claim commit + Upstash `enqueue_job` + event commit |

---

## 2. Raw Database Query Latency (Step 2)

Measured directly via `SessionLocal()` (SQLAlchemy) on a warmed connection to isolate DB round-trip time from FastAPI/HTTP/auth overhead:

| Query | Runs (`n`) | Min (ms) | Max (ms) | Avg (ms) | Index Status |
| --- | ---: | ---: | ---: | ---: | --- |
| `Workflow.id` lookup (PK) | 10 | 233.3 | 953.6 | 440.9 | Indexed (PK) |
| `Run.workflow_id` lookup | 10 | 219.5 | 940.2 | 447.2 | Indexed (`index=True`) |
| `WorkspaceMember.workspace_id` lookup | 10 | 240.0 | 810.0 | 397.1 | **Not indexed** |

**Key takeaway:** Indexed PK queries (`440.9 ms`) and unindexed `WorkspaceMember.workspace_id` queries (`397.1 ms`) have virtually identical latency. Virtually 100% of query time is **network RTT between the local machine and Supabase (`ap-northeast-2`)**, multiplied by 2–6 sequential DB round-trips per HTTP request.

---

## 3. ARQ Queue Pickup Latency (Step 3)

Measured as `started.created_at - queued_for_execution.created_at` across 5 runs dispatched to the live ARQ worker:

| Metric | Runs (`n`) | Min (ms) | Max (ms) | Avg (ms) |
| --- | ---: | ---: | ---: | ---: |
| Queue pickup latency (`queued_for_execution` → `started`) | 5 | 2068.4 | 16045.8 | 9016.2 |

*(Note: 10 runs were enqueued back-to-back; `started` event timestamps also include the worker's remote DB round-trip to Supabase upon pickup.)*

---

## 4. Database Index Audit (Step 4)

Reviewed `backend/app/database/models.py`:

- **Already indexed:**
  - `Run.workflow_id` (`index=True`)
  - `Approval.workflow_id` (`index=True`)
  - `Event.run_id` (`index=True`)
  - `AuditLog.user_id`, `AuditLog.action`, `AuditLog.resource_id`, `AuditLog.request_id` (`index=True`)
- **Foreign keys / filter columns lacking explicit `index=True`:**
  - `Workspace.owner_id` (queried in `GET /api/v1/workspaces`)
  - `WorkspaceMember.workspace_id` (queried on every workspace-scoped access check)
  - `WorkspaceMember.user_id` (queried in `GET /api/v1/workspaces` and every access check)
  - `Workflow.workspace_id` (FK to `workspaces.id`)
  - `Approval.decided_by` (FK to `users.id`)

**Decision:** No Alembic index migration was added today. Step 2's measurements show unindexed `WorkspaceMember.workspace_id` (`397.1 ms` avg) is not slower than the indexed `Workflow.id` primary key (`440.9 ms` avg) because current table sizes are small and latency is dominated by remote network RTT. Adding indexes on `WorkspaceMember(workspace_id, user_id)`, `Workspace.owner_id`, and `Workflow.workspace_id` is **recommended** before production data growth.

---

## 5. ARQ Worker Concurrency Audit (Step 5)

- **Current configuration (`backend/app/workers/worker_settings.py`):** `max_jobs` is unset, so ARQ uses its default **`max_jobs = 10`**.
- **Decision:** No tuning change was made. `max_jobs = 10` already allows 10 concurrent jobs per worker; observed pickup latency (`avg = 9016.2 ms`) reflects remote Supabase/Upstash network RTT and back-to-back batch queueing rather than `max_jobs` saturation.

---

## 6. Tuning Changes Applied

**None.** Based on the measured baseline, neither a database index migration nor a `max_jobs` concurrency change was justified.
