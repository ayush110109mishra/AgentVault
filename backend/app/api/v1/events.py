from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.models import Event, Run
from app.database.session import get_db
from app.schemas.event import EventOut

router = APIRouter()


@router.get("/runs/{run_id}/events", response_model=list[EventOut])
def list_run_events(run_id: int, db: Session = Depends(get_db)) -> list[Event]:
    """List all persisted events for a run ordered oldest first."""
    run = db.query(Run).filter(Run.id == run_id).first()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )

    return (
        db.query(Event)
        .filter(Event.run_id == run_id)
        .order_by(Event.created_at.asc(), Event.id.asc())
        .all()
    )
