from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.models import AuditLog
from app.database.session import get_db
from app.schemas.audit import AuditLogOut

router = APIRouter()


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    user_id: Optional[int] = None,
    action: Optional[str] = None,
    resource_id: Optional[str] = None,
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    """List audit log entries, optionally filtered by user_id, action, or resource_id."""
    query = db.query(AuditLog)
    if user_id is not None:
        query = query.filter(AuditLog.user_id == user_id)
    if action is not None:
        query = query.filter(AuditLog.action == action)
    if resource_id is not None:
        query = query.filter(AuditLog.resource_id == resource_id)

    return query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).all()
