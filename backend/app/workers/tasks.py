import asyncio
from datetime import datetime, timezone
from typing import Any

from app.database.models import Event, Run
from app.database.session import SessionLocal


def _mark_cancelled(db, run: Run) -> None:
    """Persist cancelled state and log a 'cancelled' event."""
    run.status = "cancelled"
    run.completed_at = datetime.now(timezone.utc)
    run.result_summary = "Run cancelled before completion"
    db.add(
        Event(
            run_id=run.id,
            event_type="cancelled",
            detail="Execution stopped due to cancel request",
        )
    )
    db.commit()


async def execute_run_task(
    ctx: dict[str, Any], run_id: int, delay_seconds: float = 4.0
) -> None:
    """ARQ worker task that checks cancel_requested and cooperative pause between steps."""
    db = SessionLocal()
    try:
        run = db.query(Run).filter(Run.id == run_id).first()
        if run is None:
            return
        if run.cancel_requested:
            _mark_cancelled(db, run)
            return
        if run.status != "running":
            run.status = "running"
            if run.started_at is None:
                run.started_at = datetime.now(timezone.utc)
        db.add(
            Event(
                run_id=run.id,
                event_type="started",
                detail="Worker picked up run for execution",
            )
        )
        db.commit()
    finally:
        db.close()

    steps = 8
    step_delay = delay_seconds / steps
    for _ in range(steps):
        await asyncio.sleep(step_delay)

        db = SessionLocal()
        try:
            run = db.query(Run).filter(Run.id == run_id).first()
            if run is None:
                return
            if run.cancel_requested:
                _mark_cancelled(db, run)
                return
            # Cooperative pause: wait while status is 'paused' so the run cannot
            # be marked 'completed' until resumed (or cancelled).
            is_paused = run.status == "paused"
        finally:
            db.close()

        while is_paused:
            await asyncio.sleep(0.5)
            db = SessionLocal()
            try:
                run = db.query(Run).filter(Run.id == run_id).first()
                if run is None:
                    return
                if run.cancel_requested:
                    _mark_cancelled(db, run)
                    return
                is_paused = run.status == "paused"
            finally:
                db.close()

    db = SessionLocal()
    try:
        run = db.query(Run).filter(Run.id == run_id).first()
        if run is None:
            return
        if run.cancel_requested:
            _mark_cancelled(db, run)
            return
        summary = "Stub execution completed — real agent execution pending (Day 9+)"
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        run.result_summary = summary
        db.add(Event(run_id=run.id, event_type="completed", detail=summary))
        db.commit()
    finally:
        db.close()
