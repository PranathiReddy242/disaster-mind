from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.facility import Hospital, Shelter
from app.models.incident import Incident
from app.models.resource import Resource, ResourceAllocation
from app.models.system import AuditLog, ExternalDataSource, Notification
from app.models.user import Profile
from app.services.external_feeds import sync_gdacs_alerts, sync_usgs_earthquakes

router = APIRouter(tags=["System, Analytics, Notifications & External Feeds"])


@router.get("/notifications")
def list_notifications(
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notes = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": n.id,
            "incident_id": n.incident_id,
            "event_type": n.event_type,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in notes
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: UUID,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == current_user.id)
        .first()
    )
    if not note:
        raise HTTPException(status_code=404, detail="Notification not found.")
    note.is_read = True
    db.commit()
    return {"status": "read"}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)
    ).update({"is_read": True})
    db.commit()
    return {"status": "all_read"}


@router.get("/audit-logs")
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    total = q.count()
    items = (
        q.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": a.id,
                "actor_email": a.actor_email,
                "actor_role": a.actor_role,
                "action": a.action,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "previous_state": a.previous_state,
                "new_state": a.new_state,
                "ip_address": a.ip_address,
                "created_at": a.created_at,
            }
            for a in items
        ],
    }


@router.get("/external-feeds")
def get_external_feeds(
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sources = db.query(ExternalDataSource).order_by(ExternalDataSource.source_key.asc()).all()
    return [
        {
            "source_key": s.source_key,
            "name": s.name,
            "endpoint_url": s.endpoint_url,
            "license_attribution": s.license_attribution,
            "status": s.status,
            "last_fetched_at": s.last_fetched_at,
            "last_error": s.last_error,
            "record_count": s.record_count,
            "events": (s.cached_payload or {}).get("events", []),
        }
        for s in sources
    ]


@router.post("/external-feeds/sync")
def trigger_external_feed_sync(
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    usgs = sync_usgs_earthquakes(db)
    gdacs = sync_gdacs_alerts(db)
    db.commit()
    return {
        "synced": [
            {"source_key": usgs.source_key, "status": usgs.status, "record_count": usgs.record_count, "last_error": usgs.last_error},
            {"source_key": gdacs.source_key, "status": gdacs.status, "record_count": gdacs.record_count, "last_error": gdacs.last_error},
        ]
    }


@router.get("/analytics/summary")
def get_analytics_summary(
    data_origin: str = Query(default="live", pattern="^(live|demo)$"),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Strictly separate live vs simulated demo statistics so demo data never pollutes live metrics."""
    inc_q = db.query(Incident).filter(Incident.data_origin == data_origin)
    total_incidents = inc_q.count()
    verified_incidents = inc_q.filter(Incident.verification_status == "verified").count()
    pending_incidents = inc_q.filter(Incident.verification_status == "pending").count()
    resolved_incidents = inc_q.filter(Incident.response_status.in_(["resolved", "closed"])).count()
    people_affected = (
        db.query(func.coalesce(func.sum(Incident.affected_population), 0))
        .filter(Incident.data_origin == data_origin, Incident.verification_status != "merged")
        .scalar()
    )

    by_category = (
        db.query(Incident.category, func.count(Incident.id))
        .filter(Incident.data_origin == data_origin)
        .group_by(Incident.category)
        .all()
    )

    resources = db.query(Resource).filter(Resource.data_origin == data_origin).all()
    total_units = sum(r.total_quantity for r in resources)
    allocated_units = sum(r.allocated_quantity for r in resources)
    available_units = sum(r.total_quantity - r.allocated_quantity for r in resources)

    hospitals_count = db.query(Hospital).filter(Hospital.data_origin == data_origin).count()
    shelters_count = db.query(Shelter).filter(Shelter.data_origin == data_origin).count()
    pending_allocations = (
        db.query(ResourceAllocation)
        .join(Incident, ResourceAllocation.incident_id == Incident.id)
        .filter(Incident.data_origin == data_origin, ResourceAllocation.status == "proposed")
        .count()
    )

    return {
        "data_origin": data_origin,
        "is_simulated": data_origin == "demo",
        "incidents": {
            "total": total_incidents,
            "verified": verified_incidents,
            "pending": pending_incidents,
            "resolved": resolved_incidents,
            "people_affected": int(people_affected or 0),
            "by_category": {cat: cnt for cat, cnt in by_category},
        },
        "resources": {
            "total_units": total_units,
            "allocated_units": allocated_units,
            "available_units": available_units,
            "pending_proposals": pending_allocations,
        },
        "facilities": {
            "hospitals": hospitals_count,
            "shelters": shelters_count,
        },
    }


@router.get("/public/verified-alerts")
def get_public_verified_alerts(db: Session = Depends(get_db)):
    """Public read-only verified emergency bulletins and external USGS/GDACS feeds."""
    verified = (
        db.query(Incident)
        .filter(Incident.verification_status == "verified")
        .order_by(Incident.submitted_at.desc())
        .limit(20)
        .all()
    )
    feeds = db.query(ExternalDataSource).all()
    return {
        "verified_incidents": [
            {
                "id": i.id,
                "incident_code": i.incident_code,
                "category": i.category,
                "title": i.title,
                "location_name": i.location_name,
                "latitude": i.latitude,
                "longitude": i.longitude,
                "emergency_level": i.verified_emergency_level or "moderate",
                "road_condition": i.road_condition,
                "response_status": i.response_status,
                "data_origin": i.data_origin,
                "is_simulated": i.is_simulated,
                "submitted_at": i.submitted_at,
            }
            for i in verified
        ],
        "external_feeds": [
            {
                "source_key": f.source_key,
                "name": f.name,
                "status": f.status,
                "last_fetched_at": f.last_fetched_at,
                "license_attribution": f.license_attribution,
                "events": (f.cached_payload or {}).get("events", [])[:10],
            }
            for f in feeds
        ],
    }
