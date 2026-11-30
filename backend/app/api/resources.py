import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import commit_with_rls, get_db
from app.core.deps import get_current_user, require_roles
from app.models.incident import Incident
from app.models.resource import Resource, ResourceAllocation, ResourceCenter
from app.models.user import Profile
from app.schemas.resource import (
    AllocationApproveRequest,
    AllocationCreateRequest,
    AllocationOut,
    ResourceCenterCreate,
    ResourceCenterOut,
    ResourceCreateRequest,
    ResourceOut,
    ResourceUpdateRequest,
)
from app.services.audit import create_notification, notify_admins, record_audit_log
from app.services.optimization import compute_incident_demand

router = APIRouter(prefix="/resources", tags=["Resources & Allocations"])


def _refresh_resource_status(res: Resource) -> None:
    avail = res.total_quantity - res.allocated_quantity
    if avail <= 0:
        res.status = "depleted"
    elif res.total_quantity > 0 and (avail / res.total_quantity) <= 0.2:
        res.status = "low_stock"
    else:
        res.status = "available"


@router.get("/centers", response_model=list[ResourceCenterOut])
def list_centers(
    data_origin: str | None = Query(default=None, pattern="^(live|demo|external_verified)$"),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ResourceCenter)
    if data_origin:
        q = q.filter(ResourceCenter.data_origin == data_origin)
    return [ResourceCenterOut.model_validate(c) for c in q.order_by(ResourceCenter.name.asc()).all()]


@router.post("/centers", response_model=ResourceCenterOut, status_code=status.HTTP_201_CREATED)
def create_center(
    payload: ResourceCenterCreate,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    center = ResourceCenter(**payload.model_dump(), is_simulated=(payload.data_origin == "demo"))
    db.add(center)
    db.commit()
    db.refresh(center)
    return ResourceCenterOut.model_validate(center)


@router.get("", response_model=list[ResourceOut])
def list_resources(
    data_origin: str | None = Query(default=None, pattern="^(live|demo|external_verified)$"),
    category: str | None = None,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Resource)
    if data_origin:
        q = q.filter(Resource.data_origin == data_origin)
    if category:
        q = q.filter(Resource.category == category)
    return [ResourceOut.model_validate(r) for r in q.order_by(Resource.category.asc()).all()]


@router.post("", response_model=ResourceOut, status_code=status.HTTP_201_CREATED)
def create_resource(
    payload: ResourceCreateRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    center = db.query(ResourceCenter).filter(ResourceCenter.id == payload.center_id).first()
    if not center:
        raise HTTPException(status_code=404, detail="Resource center not found.")
    res = Resource(
        resource_code=f"RES-{uuid.uuid4().hex[:6].upper()}",
        center_id=payload.center_id,
        category=payload.category,
        unit=payload.unit,
        total_quantity=payload.total_quantity,
        allocated_quantity=0,
        storage_location=payload.storage_location,
        status="available" if payload.total_quantity > 0 else "depleted",
        data_origin=payload.data_origin,
        is_simulated=(payload.data_origin == "demo"),
    )
    db.add(res)
    db.flush()
    record_audit_log(
        db,
        actor=current_user,
        action="resource_created",
        entity_type="resource",
        entity_id=str(res.id),
        new_state={"category": res.category, "total_quantity": res.total_quantity},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(res)
    return ResourceOut.model_validate(res)


@router.patch("/{resource_id}", response_model=ResourceOut)
def update_resource(
    resource_id: UUID,
    payload: ResourceUpdateRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin", "responder")),
    db: Session = Depends(get_db),
):
    res = db.query(Resource).filter(Resource.id == resource_id).with_for_update().first()
    if not res:
        raise HTTPException(status_code=404, detail="Resource not found.")
    prev = {"total_quantity": res.total_quantity, "status": res.status}

    if payload.total_quantity is not None:
        if payload.total_quantity < res.allocated_quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Total quantity ({payload.total_quantity}) cannot be less than allocated ({res.allocated_quantity}).",
            )
        res.total_quantity = payload.total_quantity
    if payload.storage_location:
        res.storage_location = payload.storage_location
    if payload.status:
        res.status = payload.status
    else:
        _refresh_resource_status(res)

    record_audit_log(
        db,
        actor=current_user,
        action="resource_updated",
        entity_type="resource",
        entity_id=str(res.id),
        previous_state=prev,
        new_state={"total_quantity": res.total_quantity, "status": res.status},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(res)
    return ResourceOut.model_validate(res)


@router.get("/shortages")
def get_resource_shortages(
    data_origin: str = Query(default="demo", pattern="^(live|demo)$"),
    current_user: Profile = Depends(require_roles("admin", "responder")),
    db: Session = Depends(get_db),
):
    incidents = (
        db.query(Incident)
        .filter(
            Incident.data_origin == data_origin,
            Incident.verification_status.in_(["verified", "pending"]),
            Incident.response_status.notin_(["resolved", "closed"]),
        )
        .all()
    )
    total_demand: dict[str, int] = {}
    for inc in incidents:
        for cat, qty in compute_incident_demand(inc).items():
            total_demand[cat] = total_demand.get(cat, 0) + qty

    resources = db.query(Resource).filter(Resource.data_origin == data_origin).all()
    total_available: dict[str, int] = {}
    for r in resources:
        total_available[r.category] = total_available.get(r.category, 0) + (r.total_quantity - r.allocated_quantity)

    categories = sorted(set(total_demand.keys()) | set(total_available.keys()))
    shortages = []
    for cat in categories:
        dem = total_demand.get(cat, 0)
        avail = total_available.get(cat, 0)
        deficit = max(0, dem - avail)
        shortages.append(
            {
                "category": cat,
                "total_demand": dem,
                "available_quantity": avail,
                "shortage_quantity": deficit,
                "is_shortage": deficit > 0,
            }
        )
    return {"data_origin": data_origin, "items": shortages}


@router.get("/allocations", response_model=list[AllocationOut])
def list_allocations(
    incident_id: UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: Profile = Depends(require_roles("admin", "responder")),
    db: Session = Depends(get_db),
):
    q = db.query(ResourceAllocation)
    if incident_id:
        q = q.filter(ResourceAllocation.incident_id == incident_id)
    if status_filter:
        q = q.filter(ResourceAllocation.status == status_filter)
    return [AllocationOut.model_validate(a) for a in q.order_by(ResourceAllocation.created_at.desc()).all()]


@router.post("/allocations", response_model=AllocationOut, status_code=status.HTTP_201_CREATED)
def propose_allocation(
    payload: AllocationCreateRequest,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(Incident.id == payload.incident_id).first()
    res = db.query(Resource).filter(Resource.id == payload.resource_id).first()
    if not inc or not res:
        raise HTTPException(status_code=404, detail="Incident or Resource not found.")

    alloc = ResourceAllocation(
        incident_id=inc.id,
        resource_id=res.id,
        strategy=payload.strategy,
        requested_quantity=payload.requested_quantity,
        allocated_quantity=payload.allocated_quantity,
        priority_score=payload.priority_score,
        status="proposed",
        explanation=payload.explanation,
        created_by=current_user.id,
    )
    db.add(alloc)
    commit_with_rls(db, str(current_user.id), current_user.role)
    db.refresh(alloc)
    return AllocationOut.model_validate(alloc)


@router.post("/allocations/{allocation_id}/decision", response_model=AllocationOut)
def approve_or_reject_allocation(
    allocation_id: UUID,
    payload: AllocationApproveRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    alloc = (
        db.query(ResourceAllocation)
        .filter(ResourceAllocation.id == allocation_id)
        .with_for_update()
        .first()
    )
    if not alloc:
        raise HTTPException(status_code=404, detail="Allocation recommendation not found.")
    if alloc.status != "proposed":
        raise HTTPException(status_code=400, detail=f"Allocation already in '{alloc.status}' state.")

    inc = db.query(Incident).filter(Incident.id == alloc.incident_id).first()
    prev = {"status": alloc.status}

    if not payload.approve:
        alloc.status = "rejected"
        alloc.approved_by = current_user.id
        alloc.approval_notes = payload.notes
        alloc.approved_at = datetime.now(timezone.utc)
        record_audit_log(
            db,
            actor=current_user,
            action="allocation_rejected",
            entity_type="resource_allocation",
            entity_id=str(alloc.id),
            previous_state=prev,
            new_state={"status": "rejected", "notes": payload.notes},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        db.refresh(alloc)
        return AllocationOut.model_validate(alloc)

    # Atomic row lock on resource prevents concurrent over-allocation & negative stock
    res = db.query(Resource).filter(Resource.id == alloc.resource_id).with_for_update().first()
    if not res:
        raise HTTPException(status_code=404, detail="Resource record missing.")
    available = res.total_quantity - res.allocated_quantity
    if alloc.allocated_quantity > available:
        raise HTTPException(
            status_code=409,
            detail=f"Insufficient stock for {res.category}: available={available}, requested={alloc.allocated_quantity}.",
        )

    res.allocated_quantity += alloc.allocated_quantity
    _refresh_resource_status(res)

    alloc.status = "approved"
    alloc.approved_by = current_user.id
    alloc.approval_notes = payload.notes
    alloc.approved_at = datetime.now(timezone.utc)

    if res.status in ("low_stock", "depleted"):
        notify_admins(
            db,
            event_type="resource_shortage",
            title=f"Low Stock Alert: {res.category.replace('_', ' ').title()}",
            message=f"{res.storage_location} has {res.total_quantity - res.allocated_quantity} {res.unit} remaining.",
            incident_id=alloc.incident_id,
        )

    if inc and inc.assigned_responder_id:
        create_notification(
            db,
            user_id=inc.assigned_responder_id,
            event_type="allocation_approved",
            title=f"Supplies Approved for {inc.incident_code}",
            message=f"{alloc.allocated_quantity} {res.unit} of {res.category.replace('_', ' ')} approved for dispatch.",
            incident_id=inc.id,
        )

    record_audit_log(
        db,
        actor=current_user,
        action="allocation_approved",
        entity_type="resource_allocation",
        entity_id=str(alloc.id),
        previous_state=prev,
        new_state={
            "status": "approved",
            "allocated_quantity": alloc.allocated_quantity,
            "resource_id": str(res.id),
            "new_available_quantity": res.total_quantity - res.allocated_quantity,
        },
        ip_address=request.client.host if request.client else None,
    )
    commit_with_rls(db, str(current_user.id), current_user.role)
    db.refresh(alloc)
    return AllocationOut.model_validate(alloc)


@router.post("/allocations/{allocation_id}/release", response_model=AllocationOut)
def release_allocation(
    allocation_id: UUID,
    request: Request,
    current_user: Profile = Depends(require_roles("admin", "responder")),
    db: Session = Depends(get_db),
):
    alloc = (
        db.query(ResourceAllocation)
        .filter(ResourceAllocation.id == allocation_id)
        .with_for_update()
        .first()
    )
    if not alloc:
        raise HTTPException(status_code=404, detail="Allocation not found.")
    if alloc.status not in ("approved", "dispatched"):
        raise HTTPException(status_code=400, detail="Only approved or dispatched allocations can be released.")

    res = db.query(Resource).filter(Resource.id == alloc.resource_id).with_for_update().first()
    if not res:
        raise HTTPException(status_code=404, detail="Resource not found.")

    res.allocated_quantity = max(0, res.allocated_quantity - alloc.allocated_quantity)
    _refresh_resource_status(res)

    prev = {"status": alloc.status}
    alloc.status = "released"
    alloc.released_at = datetime.now(timezone.utc)

    record_audit_log(
        db,
        actor=current_user,
        action="allocation_released",
        entity_type="resource_allocation",
        entity_id=str(alloc.id),
        previous_state=prev,
        new_state={"status": "released", "new_available_quantity": res.total_quantity - res.allocated_quantity},
        ip_address=request.client.host if request.client else None,
    )
    commit_with_rls(db, str(current_user.id), current_user.role)
    db.refresh(alloc)
    return AllocationOut.model_validate(alloc)
