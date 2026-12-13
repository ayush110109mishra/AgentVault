import asyncio
from datetime import datetime, timezone
from typing import Any

from app.database.models import Run
from app.database.session import SessionLocal


async def execute_run_task(
    ctx: dict[str, Any], run_id: int, delay_seconds: float = 3.0
) -> None:
    """ARQ worker task that simulates background run execution."""
    db = SessionLocal()
    try:
        run = db.query(Run).filter(Run.id == run_id).first()
        if run is None:
            return
        if run.status != "running":
            run.status = "running"
            if run.started_at is None:
                run.started_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()

    await asyncio.sleep(delay_seconds)

    db = SessionLocal()
    try:
        run = db.query(Run).filter(Run.id == run_id).first()
        if run is None:
            return
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        run.result_summary = (
            "Stub execution completed — real agent execution pending (Day 9+)"
        )
        db.commit()
    finally:
        db.close()
