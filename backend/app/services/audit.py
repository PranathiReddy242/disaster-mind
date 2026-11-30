from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.system import AuditLog, Notification
from app.models.user import Profile


def record_audit_log(
    db: Session,
    *,
    actor: Profile | None,
    action: str,
    entity_type: str,
    entity_id: str,
    previous_state: dict[str, Any] | None = None,
    new_state: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else None,
        actor_role=actor.role if actor else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        previous_state=previous_state,
        new_state=new_state,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry


def create_notification(
    db: Session,
    *,
    user_id: UUID,
    event_type: str,
    title: str,
    message: str,
    incident_id: UUID | None = None,
) -> Notification:
    note = Notification(
        user_id=user_id,
        incident_id=incident_id,
        event_type=event_type,
        title=title,
        message=message,
    )
    db.add(note)
    return note


def notify_admins(
    db: Session,
    *,
    event_type: str,
    title: str,
    message: str,
    incident_id: UUID | None = None,
) -> None:
    admins = db.query(Profile).filter(Profile.role == "admin", Profile.is_active.is_(True)).all()
    for admin in admins:
        create_notification(
            db,
            user_id=admin.id,
            event_type=event_type,
            title=title,
            message=message,
            incident_id=incident_id,
        )
