import hashlib
import io
import uuid
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import commit_with_rls, get_db
from app.core.deps import get_current_user, require_roles
from app.core.rate_limit import rate_limit
from app.models.incident import (
    Incident,
    IncidentAttachment,
    IncidentExtraction,
    IncidentPrediction,
    IncidentReport,
    ModelVersion,
)
from app.models.user import Profile
from app.schemas.incident import (
    IncidentCreateRequest,
    IncidentFollowupCreate,
    IncidentListResponse,
    IncidentResponse,
    IncidentStatusUpdateRequest,
    IncidentVerifyRequest,
)
from app.schemas.intelligence import NLPParseRequest, NLPParseResponse
from app.services.audit import create_notification, notify_admins, record_audit_log
from app.services.duplicate_detection import detect_duplicates_for_incident
from app.services.ml_severity import predict_incident_severity
from app.services.nlp_engine import parse_emergency_text

router = APIRouter(prefix="/incidents", tags=["Incidents"])

ALLOWED_IMAGE_MIME = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


def _serialize_incident(db: Session, inc: Incident) -> IncidentResponse:
    latest_ext = (
        db.query(IncidentExtraction)
        .filter(IncidentExtraction.incident_id == inc.id)
        .order_by(IncidentExtraction.extracted_at.desc())
        .first()
    )
    latest_pred = (
        db.query(IncidentPrediction)
        .filter(IncidentPrediction.incident_id == inc.id)
        .order_by(IncidentPrediction.predicted_at.desc())
        .first()
    )
    reports = (
        db.query(IncidentReport)
        .filter(IncidentReport.incident_id == inc.id)
        .order_by(IncidentReport.created_at.asc())
        .all()
    )
    attachments = (
        db.query(IncidentAttachment)
        .filter(IncidentAttachment.incident_id == inc.id)
        .order_by(IncidentAttachment.created_at.asc())
        .all()
    )
    resp = IncidentResponse.model_validate(inc)
    resp.latest_extraction = latest_ext
    resp.latest_prediction = latest_pred
    resp.reports = reports
    resp.attachments = attachments
    return resp


def _ensure_can_view_incident(user: Profile, inc: Incident) -> None:
    if user.role in ("admin", "responder"):
        return
    if inc.reported_by == user.id or inc.verification_status == "verified":
        return
    raise HTTPException(status_code=403, detail="You do not have access to this incident report.")


@router.post("/parse-nlp", response_model=NLPParseResponse, dependencies=[Depends(rate_limit(30, 60))])
def preview_nlp_extraction(
    payload: NLPParseRequest,
    current_user: Profile = Depends(get_current_user),
):
    parsed = parse_emergency_text(payload.text)
    return NLPParseResponse(**parsed)


@router.post("", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit(20, 60))])
def create_incident(
    payload: IncidentCreateRequest,
    request: Request,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Only admins or demo accounts can submit demo-flagged records; citizens submitting in demo mode get demo if is_demo
    origin = payload.data_origin
    if origin == "demo" and not (current_user.is_demo or current_user.role == "admin"):
        origin = "live"

    # Run NLP extraction on description
    nlp_res = parse_emergency_text(payload.description)
    entities = nlp_res["extracted_entities"]

    # Fill only missing optional boolean/vulnerable hints if user did not specify them, without fabricating numbers
    vulnerable = payload.vulnerable_groups or entities.get("vulnerable_groups", [])
    needs_med = payload.needs_medical or bool(entities.get("needs_medical"))
    needs_food = payload.needs_food_water or bool(entities.get("needs_food_water"))
    needs_shelter = payload.needs_shelter or bool(entities.get("needs_shelter"))
    road_cond = payload.road_condition
    if road_cond == "unknown" and entities.get("road_condition") != "unknown":
        road_cond = entities["road_condition"]

    inc_code = f"DM-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:6].upper()}"
    inc = Incident(
        incident_code=inc_code,
        reported_by=current_user.id,
        category=payload.category,
        title=payload.title.strip(),
        description=payload.description.strip(),
        location_name=payload.location_name.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        affected_population=payload.affected_population,
        injuries_count=payload.injuries_count,
        missing_count=payload.missing_count,
        vulnerable_groups=vulnerable,
        needs_medical=needs_med,
        needs_food_water=needs_food,
        needs_shelter=needs_shelter,
        road_condition=road_cond,
        verification_status="pending",
        response_status="reported",
        data_origin=origin,
        is_simulated=(origin == "demo"),
    )
    db.add(inc)
    db.flush()

    ext = IncidentExtraction(
        incident_id=inc.id,
        raw_text=payload.description.strip(),
        extracted_entities=entities,
        ambiguities=nlp_res["ambiguities"],
        clarification_questions=nlp_res["clarification_questions"],
        confidence=nlp_res["confidence"],
        extraction_method=nlp_res["extraction_method"],
    )
    db.add(ext)
    db.flush()

    ml_res = predict_incident_severity(inc, ext)
    active_model = (
        db.query(ModelVersion)
        .filter(ModelVersion.model_name == "disaster_severity_classifier", ModelVersion.is_active.is_(True))
        .first()
    )
    pred = IncidentPrediction(
        incident_id=inc.id,
        model_version_id=active_model.id if active_model else None,
        predicted_level=ml_res["predicted_level"],
        confidence=ml_res["confidence"],
        uncertainty_note=ml_res["uncertainty_note"],
        probabilities=ml_res["probabilities"],
        contributing_factors=ml_res["contributing_factors"],
        prediction_method=ml_res["prediction_method"],
        is_synthetic_model=ml_res["is_synthetic_model"],
    )
    db.add(pred)

    db.add(
        IncidentReport(
            incident_id=inc.id,
            author_id=current_user.id,
            report_type="citizen_submission",
            status_snapshot="reported",
            message=f"Emergency report submitted by {current_user.full_name} at {inc.location_name}.",
        )
    )

    # Duplicate / related report check
    dups = detect_duplicates_for_incident(db, inc)

    notify_admins(
        db,
        event_type="critical_alert" if pred.predicted_level == "critical" else "emergency_submitted",
        title=f"New {inc.category.replace('_', ' ').title()} Report ({inc.incident_code})",
        message=(
            f"{inc.title} at {inc.location_name}. ML estimated level: {pred.predicted_level.upper()}."
            + (f" {len(dups)} possible related report(s) flagged." if dups else "")
        ),
        incident_id=inc.id,
    )
    create_notification(
        db,
        user_id=current_user.id,
        event_type="emergency_submitted",
        title=f"Report Received ({inc.incident_code})",
        message="Your emergency report has been saved and queued for verification.",
        incident_id=inc.id,
    )
    record_audit_log(
        db,
        actor=current_user,
        action="incident_created",
        entity_type="incident",
        entity_id=str(inc.id),
        new_state={
            "incident_code": inc.incident_code,
            "category": inc.category,
            "predicted_level": pred.predicted_level,
            "data_origin": inc.data_origin,
        },
        ip_address=request.client.host if request.client else None,
    )
    commit_with_rls(db, str(current_user.id), current_user.role)
    db.refresh(inc)
    return _serialize_incident(db, inc)


@router.get("", response_model=IncidentListResponse)
def list_incidents(
    data_origin: str | None = Query(default=None, pattern="^(live|demo|external_verified)$"),
    category: str | None = None,
    verification_status: str | None = None,
    response_status: str | None = None,
    mine_only: bool = False,
    assigned_only: bool = False,
    search: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Incident)
    if current_user.role == "citizen":
        if mine_only:
            q = q.filter(Incident.reported_by == current_user.id)
        else:
            q = q.filter(
                or_(Incident.reported_by == current_user.id, Incident.verification_status == "verified")
            )
    elif current_user.role == "responder" and assigned_only:
        q = q.filter(Incident.assigned_responder_id == current_user.id)

    if data_origin:
        q = q.filter(Incident.data_origin == data_origin)
    if category:
        q = q.filter(Incident.category == category)
    if verification_status:
        q = q.filter(Incident.verification_status == verification_status)
    if response_status:
        q = q.filter(Incident.response_status == response_status)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Incident.title.ilike(pattern),
                Incident.description.ilike(pattern),
                Incident.location_name.ilike(pattern),
                Incident.incident_code.ilike(pattern),
            )
        )

    total = q.count()
    items = (
        q.order_by(Incident.submitted_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return IncidentListResponse(
        items=[_serialize_incident(db, i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{incident_id}", response_model=IncidentResponse)
def get_incident(
    incident_id: UUID,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    _ensure_can_view_incident(current_user, inc)
    return _serialize_incident(db, inc)


@router.post("/{incident_id}/attachments")
async def upload_incident_photo(
    incident_id: UUID,
    file: UploadFile = File(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    if current_user.role == "citizen" and inc.reported_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only the reporter or staff can attach photos.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds 5 MB limit.")

    # Verify image magic bytes and format via Pillow
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = img.format
            img.verify()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid image file.")

    if fmt not in ALLOWED_IMAGE_MIME:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, and WEBP images are permitted.")

    ext = fmt.lower() if fmt != "JPEG" else "jpg"
    stored_name = f"{uuid.uuid4().hex}.{ext}"
    dest = settings.upload_path / stored_name
    dest.write_bytes(raw_bytes)

    att = IncidentAttachment(
        incident_id=inc.id,
        uploaded_by=current_user.id,
        original_filename=Path(file.filename or f"upload.{ext}").name[:255],
        stored_filename=stored_name,
        mime_type=ALLOWED_IMAGE_MIME[fmt],
        file_size_bytes=len(raw_bytes),
        sha256_checksum=hashlib.sha256(raw_bytes).hexdigest(),
    )
    db.add(att)
    db.commit()
    db.refresh(att)
    return {"id": att.id, "original_filename": att.original_filename, "mime_type": att.mime_type}


@router.get("/{incident_id}/attachments/{attachment_id}")
def get_incident_photo(
    incident_id: UUID,
    attachment_id: UUID,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    _ensure_can_view_incident(current_user, inc)

    att = (
        db.query(IncidentAttachment)
        .filter(IncidentAttachment.id == attachment_id, IncidentAttachment.incident_id == incident_id)
        .first()
    )
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found.")

    file_path = settings.upload_path / att.stored_filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Attachment binary unavailable on this container.")
    return FileResponse(path=str(file_path), media_type=att.mime_type, filename=att.original_filename)


@router.post("/{incident_id}/verify", response_model=IncidentResponse)
def verify_incident(
    incident_id: UUID,
    payload: IncidentVerifyRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")

    prev = {
        "verification_status": inc.verification_status,
        "verified_emergency_level": inc.verified_emergency_level,
        "assigned_responder_id": str(inc.assigned_responder_id) if inc.assigned_responder_id else None,
    }
    inc.verification_status = payload.verification_status
    inc.verified_by = current_user.id
    inc.verified_at = datetime.now(timezone.utc)
    inc.verification_notes = payload.verification_notes
    if payload.verified_emergency_level:
        inc.verified_emergency_level = payload.verified_emergency_level
    if payload.assigned_responder_id:
        responder = (
            db.query(Profile)
            .filter(Profile.id == payload.assigned_responder_id, Profile.role == "responder")
            .first()
        )
        if not responder:
            raise HTTPException(status_code=404, detail="Assigned responder not found.")
        inc.assigned_responder_id = responder.id
        if inc.response_status == "reported":
            inc.response_status = "assigned"
        create_notification(
            db,
            user_id=responder.id,
            event_type="responder_assigned",
            title=f"Assigned to {inc.incident_code}",
            message=f"You have been assigned to {inc.title} at {inc.location_name}.",
            incident_id=inc.id,
        )

    db.add(
        IncidentReport(
            incident_id=inc.id,
            author_id=current_user.id,
            report_type="admin_verification",
            status_snapshot=inc.response_status,
            message=f"Incident marked '{payload.verification_status}'. " + (payload.verification_notes or ""),
        )
    )
    if inc.reported_by:
        create_notification(
            db,
            user_id=inc.reported_by,
            event_type="report_verified",
            title=f"Update on {inc.incident_code}",
            message=f"Your report status is now '{inc.verification_status}'.",
            incident_id=inc.id,
        )
    record_audit_log(
        db,
        actor=current_user,
        action="incident_verified",
        entity_type="incident",
        entity_id=str(inc.id),
        previous_state=prev,
        new_state={
            "verification_status": inc.verification_status,
            "verified_emergency_level": inc.verified_emergency_level,
            "assigned_responder_id": str(inc.assigned_responder_id) if inc.assigned_responder_id else None,
        },
        ip_address=request.client.host if request.client else None,
    )
    commit_with_rls(db, str(current_user.id), current_user.role)
    db.refresh(inc)
    return _serialize_incident(db, inc)


@router.post("/{incident_id}/status", response_model=IncidentResponse)
def update_response_status(
    incident_id: UUID,
    payload: IncidentStatusUpdateRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("responder", "admin")),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    if current_user.role == "responder" and inc.assigned_responder_id not in (None, current_user.id):
        raise HTTPException(status_code=403, detail="Incident is assigned to another responder.")

    prev = {"response_status": inc.response_status, "road_condition": inc.road_condition}
    if current_user.role == "responder" and inc.assigned_responder_id is None:
        inc.assigned_responder_id = current_user.id
    inc.response_status = payload.response_status
    if payload.road_condition:
        inc.road_condition = payload.road_condition

    db.add(
        IncidentReport(
            incident_id=inc.id,
            author_id=current_user.id,
            report_type="responder_update",
            status_snapshot=inc.response_status,
            message=payload.message.strip(),
        )
    )
    if inc.reported_by:
        create_notification(
            db,
            user_id=inc.reported_by,
            event_type="status_updated",
            title=f"Response Update ({inc.incident_code})",
            message=f"Status changed to '{inc.response_status.replace('_', ' ')}': {payload.message[:120]}",
            incident_id=inc.id,
        )
    notify_admins(
        db,
        event_type="status_updated",
        title=f"Responder Update ({inc.incident_code})",
        message=f"{current_user.full_name} updated status to {inc.response_status}.",
        incident_id=inc.id,
    )
    record_audit_log(
        db,
        actor=current_user,
        action="incident_status_updated",
        entity_type="incident",
        entity_id=str(inc.id),
        previous_state=prev,
        new_state={"response_status": inc.response_status, "road_condition": inc.road_condition},
        ip_address=request.client.host if request.client else None,
    )
    commit_with_rls(db, str(current_user.id), current_user.role)
    db.refresh(inc)
    return _serialize_incident(db, inc)


@router.post("/{incident_id}/followups", response_model=IncidentResponse)
def add_followup(
    incident_id: UUID,
    payload: IncidentFollowupCreate,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    _ensure_can_view_incident(current_user, inc)
    if current_user.role == "citizen" and inc.reported_by != current_user.id:
        raise HTTPException(status_code=403, detail="Citizens may only post follow-ups on their own reports.")

    db.add(
        IncidentReport(
            incident_id=inc.id,
            author_id=current_user.id,
            report_type="citizen_followup" if current_user.role == "citizen" else "responder_update",
            status_snapshot=inc.response_status,
            message=payload.message.strip(),
        )
    )
    commit_with_rls(db, str(current_user.id), current_user.role)
    db.refresh(inc)
    return _serialize_incident(db, inc)
