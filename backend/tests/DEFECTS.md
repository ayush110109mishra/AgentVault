# AgentVault FastAPI Backend — Prioritised Defect & Gap List (Day 15)

## Fixed

- **#1 (High) Intermittent `sqlite3.InterfaceError` in `test_integration_e2e.py` under `StaticPool`** — Replaced background-thread polling with deterministic in-thread `execute_run_task` execution after `POST /execute`.
- **#3 (Medium) Unpaginated & unscoped `GET /api/v1/audit-logs`** — Added `limit` (default 50, max 200) and `offset` (default 0) pagination, `get_current_user` authentication, and `AuditLog.user_id == current_user.id` scoping.
- **#4 (Medium) Single-resource `GET` endpoints missing for workspaces and agents** — Added `GET /api/v1/workspaces/{workspace_id}` (member-checked, 404 otherwise) and `GET /api/v1/agents/{agent_id}` (404 if missing).
- **#5 (Medium) `RunOut` schema omits `cancel_requested`** — Added `cancel_requested: bool = False` to `RunOut` in `backend/app/schemas/run.py`.
- **#6 (Medium) `runs.py` audit logs record `user_id=None` despite authenticated `current_user`** — Updated `cancel_run`, `pause_run`, and `resume_run` to pass `user_id=current_user.id`.
- **#7 (Low) `registeredAgentsCount` hardcoded to `0` in `/api/health`** — Updated `get_health` and `post_health` to query `db.query(Agent).count()`.
- **#8 (Low) Global `SlowAPIMiddleware` `60/minute` default limit did not throttle `/api/health` in `TestClient`** — Added `request: Request` and explicit `@limiter.limit("60/minute")` on `get_health` and `post_health`.

## Medium

2. **Long-idle Upstash Redis TLS stability only partially verified**
   - **Affected:** `backend/app/workers/worker_settings.py`
   - **Details:** `conn_timeout=10`, `retry_on_timeout=True`, and `health_check_interval=300` were added after observing `redis.exceptions.TimeoutError` on idle Upstash connections, and short ~60s runs succeeded, but multi-minute/multi-hour idle stability has not been stress-tested.
   - **Recommendation:** Fix later / verify in staging with a long-lived worker soak test.

## Low

9. **`/api/health` mounted outside `/api/v1`**
   - **Affected:** `backend/main.py`
   - **Details:** Health endpoints live at `/api/health` rather than `/api/v1/health` (intentionally matching `server.ts`).
   - **Recommendation:** Accept as known limitation.

10. **Uvicorn access/error loggers remain plain text**
    - **Affected:** `backend/main.py`
    - **Details:** Application and middleware logs emit structured JSON with `request_id`, while `uvicorn.access` and `uvicorn.error` retain Uvicorn's default plain-text format.
    - **Recommendation:** Accept as known limitation.
