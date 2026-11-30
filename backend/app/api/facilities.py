from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.facility import EmergencyRoute, Hospital, Shelter
from app.models.incident import Incident
from app.models.user import Profile
from app.schemas.facility import (
    HospitalCreateRequest,
    HospitalResponse,
    HospitalUpdateRequest,
    RouteCalculationResponse,
    ShelterCreateRequest,
    ShelterResponse,
    ShelterUpdateRequest,
)
from app.services.audit import record_audit_log
from app.services.geospatial import calculate_and_store_route, find_nearby_facilities

router = APIRouter(prefix="/facilities", tags=["Hospitals, Shelters & Routes"])


@router.get("/hospitals", response_model=list[HospitalResponse])
def list_hospitals(
    data_origin: str | None = Query(default=None, pattern="^(live|demo|external_verified)$"),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Hospital)
    if data_origin:
        q = q.filter(Hospital.data_origin == data_origin)
    return [HospitalResponse.model_validate(h) for h in q.order_by(Hospital.name.asc()).all()]


@router.post("/hospitals", response_model=HospitalResponse, status_code=status.HTTP_201_CREATED)
def create_hospital(
    payload: HospitalCreateRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if (
        payload.total_beds is not None
        and payload.available_beds is not None
        and payload.available_beds > payload.total_beds
    ):
        raise HTTPException(status_code=400, detail="Available beds cannot exceed total beds.")
    hosp = Hospital(
        **payload.model_dump(),
        last_verified_at=datetime.now(timezone.utc),
        is_simulated=(payload.data_origin == "demo"),
    )
    db.add(hosp)
    db.flush()
    record_audit_log(
        db,
        actor=current_user,
        action="hospital_created",
        entity_type="hospital",
        entity_id=str(hosp.id),
        new_state={"name": hosp.name, "available_beds": hosp.available_beds},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(hosp)
    return HospitalResponse.model_validate(hosp)


@router.patch("/hospitals/{hospital_id}", response_model=HospitalResponse)
def update_hospital(
    hospital_id: UUID,
    payload: HospitalUpdateRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    hosp = db.query(Hospital).filter(Hospital.id == hospital_id).first()
    if not hosp:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    prev = {"available_beds": hosp.available_beds, "total_beds": hosp.total_beds}
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(hosp, k, v)
    if hosp.total_beds is not None and hosp.available_beds is not None and hosp.available_beds > hosp.total_beds:
        raise HTTPException(status_code=400, detail="Available beds cannot exceed total beds.")
    hosp.last_verified_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        actor=current_user,
        action="hospital_updated",
        entity_type="hospital",
        entity_id=str(hosp.id),
        previous_state=prev,
        new_state={"available_beds": hosp.available_beds, "total_beds": hosp.total_beds},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(hosp)
    return HospitalResponse.model_validate(hosp)


@router.get("/shelters", response_model=list[ShelterResponse])
def list_shelters(
    data_origin: str | None = Query(default=None, pattern="^(live|demo|external_verified)$"),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Shelter)
    if data_origin:
        q = q.filter(Shelter.data_origin == data_origin)
    return [ShelterResponse.model_validate(s) for s in q.order_by(Shelter.name.asc()).all()]


@router.post("/shelters", response_model=ShelterResponse, status_code=status.HTTP_201_CREATED)
def create_shelter(
    payload: ShelterCreateRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if payload.capacity is not None and payload.occupancy is not None and payload.occupancy > payload.capacity:
        raise HTTPException(status_code=400, detail="Occupancy cannot exceed shelter capacity.")
    shelter = Shelter(
        **payload.model_dump(),
        last_verified_at=datetime.now(timezone.utc) if payload.verification_status == "verified" else None,
        is_simulated=(payload.data_origin == "demo"),
    )
    db.add(shelter)
    db.flush()
    record_audit_log(
        db,
        actor=current_user,
        action="shelter_created",
        entity_type="shelter",
        entity_id=str(shelter.id),
        new_state={"name": shelter.name, "capacity": shelter.capacity},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(shelter)
    return ShelterResponse.model_validate(shelter)


@router.patch("/shelters/{shelter_id}", response_model=ShelterResponse)
def update_shelter(
    shelter_id: UUID,
    payload: ShelterUpdateRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    shelter = db.query(Shelter).filter(Shelter.id == shelter_id).first()
    if not shelter:
        raise HTTPException(status_code=404, detail="Shelter not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(shelter, k, v)
    if shelter.capacity is not None and shelter.occupancy is not None and shelter.occupancy > shelter.capacity:
        raise HTTPException(status_code=400, detail="Occupancy cannot exceed shelter capacity.")
    shelter.last_verified_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(shelter)
    return ShelterResponse.model_validate(shelter)


@router.get("/nearby")
def get_nearby_facilities(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    radius_km: float = Query(default=50.0, gt=0, le=500.0),
    data_origin: str | None = Query(default=None, pattern="^(live|demo|external_verified)$"),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return find_nearby_facilities(db, latitude=lat, longitude=lon, radius_km=radius_km, data_origin=data_origin)


@router.post("/routes/{incident_id}", response_model=RouteCalculationResponse)
def compute_route_for_incident(
    incident_id: UUID,
    origin_type: str = Query(default="resource_center", pattern="^(resource_center|hospital)$"),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    route = calculate_and_store_route(db, incident=inc, origin_type=origin_type)
    db.commit()
    db.refresh(route)
    return RouteCalculationResponse.model_validate(route, from_attributes=True)


@router.get("/routes/{incident_id}", response_model=list[RouteCalculationResponse])
def list_routes_for_incident(
    incident_id: UUID,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    routes = (
        db.query(EmergencyRoute)
        .filter(EmergencyRoute.incident_id == incident_id)
        .order_by(EmergencyRoute.computed_at.desc())
        .all()
    )
    return [RouteCalculationResponse.model_validate(r, from_attributes=True) for r in routes]
