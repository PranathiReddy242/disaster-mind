from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.models.incident import Incident, IncidentRelationship, IncidentReport, ModelVersion
from app.models.resource import ResourceAllocation
from app.models.user import Profile
from app.schemas.intelligence import (
    DuplicateRelationshipOut,
    DuplicateReviewRequest,
    OptimizationComparisonResponse,
    OptimizationRunRequest,
)
from app.services.audit import record_audit_log
from app.services.ml_severity import load_model_and_eval
from app.services.optimization import run_optimization_comparison

router = APIRouter(prefix="/intelligence", tags=["AI, ML, Duplicates & Optimization"])


@router.get("/duplicates", response_model=list[DuplicateRelationshipOut])
def list_duplicate_candidates(
    review_status: str | None = None,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    q = db.query(IncidentRelationship)
    if review_status:
        q = q.filter(IncidentRelationship.review_status == review_status)
    rels = q.order_by(IncidentRelationship.overall_score.desc()).all()

    out = []
    for rel in rels:
        src = db.query(Incident).filter(Incident.id == rel.source_incident_id).first()
        tgt = db.query(Incident).filter(Incident.id == rel.target_incident_id).first()
        item = DuplicateRelationshipOut.model_validate(rel)
        item.source_code = src.incident_code if src else None
        item.target_code = tgt.incident_code if tgt else None
        item.source_title = src.title if src else None
        item.target_title = tgt.title if tgt else None
        out.append(item)
    return out


@router.post("/duplicates/{rel_id}/review", response_model=DuplicateRelationshipOut)
def review_duplicate_pair(
    rel_id: UUID,
    payload: DuplicateReviewRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    rel = db.query(IncidentRelationship).filter(IncidentRelationship.id == rel_id).first()
    if not rel:
        raise HTTPException(status_code=404, detail="Duplicate candidate not found.")
    prev = {"review_status": rel.review_status}
    rel.review_status = payload.review_status
    rel.reviewed_by = current_user.id
    rel.reviewed_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        actor=current_user,
        action="duplicate_reviewed",
        entity_type="incident_relationship",
        entity_id=str(rel.id),
        previous_state=prev,
        new_state={"review_status": rel.review_status},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(rel)
    return DuplicateRelationshipOut.model_validate(rel)


@router.post("/duplicates/{rel_id}/merge")
def merge_duplicate_incident(
    rel_id: UUID,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Merge target incident into source incident without deleting any records."""
    rel = db.query(IncidentRelationship).filter(IncidentRelationship.id == rel_id).first()
    if not rel:
        raise HTTPException(status_code=404, detail="Duplicate candidate not found.")
    src = db.query(Incident).filter(Incident.id == rel.source_incident_id).first()
    tgt = db.query(Incident).filter(Incident.id == rel.target_incident_id).first()
    if not src or not tgt:
        raise HTTPException(status_code=404, detail="Related incident record missing.")
    if tgt.verification_status == "merged":
        raise HTTPException(status_code=400, detail="Target incident is already merged.")

    tgt.verification_status = "merged"
    tgt.merged_into_id = src.id
    rel.review_status = "merged"
    rel.reviewed_by = current_user.id
    rel.reviewed_at = datetime.now(timezone.utc)

    db.add(
        IncidentReport(
            incident_id=src.id,
            author_id=current_user.id,
            report_type="system_event",
            status_snapshot=src.response_status,
            message=f"Merged duplicate report {tgt.incident_code} into this record (admin approved).",
        )
    )
    record_audit_log(
        db,
        actor=current_user,
        action="incident_merged",
        entity_type="incident",
        entity_id=str(tgt.id),
        previous_state={"verification_status": "pending"},
        new_state={"verification_status": "merged", "merged_into_id": str(src.id)},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"status": "merged", "primary_incident_id": src.id, "merged_incident_id": tgt.id}


@router.post("/optimize", response_model=OptimizationComparisonResponse)
def optimize_resource_allocation(
    payload: OptimizationRunRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    result = run_optimization_comparison(
        db, data_origin=payload.data_origin, incident_ids=payload.incident_ids
    )
    saved_ids: list[UUID] = []

    if payload.save_proposals:
        strat_d = result["strategies"][-1]
        rec_by_inc = {r["incident_id"]: r for r in result["recommendations"]}
        for alloc_item in strat_d["allocations"]:
            inc_id = UUID(alloc_item["incident_id"])
            res_id = UUID(alloc_item["resource_id"])
            # Avoid duplicate identical pending proposals
            existing = (
                db.query(ResourceAllocation)
                .filter(
                    ResourceAllocation.incident_id == inc_id,
                    ResourceAllocation.resource_id == res_id,
                    ResourceAllocation.status == "proposed",
                )
                .first()
            )
            if existing:
                saved_ids.append(existing.id)
                continue
            rec_info = rec_by_inc.get(alloc_item["incident_id"], {})
            alloc = ResourceAllocation(
                incident_id=inc_id,
                resource_id=res_id,
                strategy="multi_factor_optimization",
                requested_quantity=alloc_item["requested_quantity"],
                allocated_quantity=alloc_item["allocated_quantity"],
                priority_score=alloc_item["priority_score"],
                priority_rank=alloc_item["priority_rank"],
                status="proposed",
                explanation={
                    "recommended_action": f"Allocate {alloc_item['allocated_quantity']} {alloc_item['unit']} of {alloc_item['category'].replace('_', ' ')} to {alloc_item['location_name']}.",
                    "why_prioritized": rec_info.get("why_prioritized", []),
                    "solver": strat_d["solver_used"],
                    "constraints": result["constraints"],
                },
                created_by=current_user.id,
            )
            db.add(alloc)
            db.flush()
            saved_ids.append(alloc.id)

        record_audit_log(
            db,
            actor=current_user,
            action="optimization_proposals_saved",
            entity_type="resource_allocation",
            entity_id="batch",
            new_state={"count": len(saved_ids), "data_origin": payload.data_origin},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()

    result["saved_allocation_ids"] = saved_ids
    return OptimizationComparisonResponse(**result)


@router.get("/evaluation")
def get_project_evaluation_report(
    current_user: Profile = Depends(require_roles("admin", "responder")),
    db: Session = Depends(get_db),
):
    _, eval_meta = load_model_and_eval()
    model_rows = db.query(ModelVersion).order_by(ModelVersion.trained_at.desc()).all()

    return {
        "ml_evaluation": eval_meta,
        "registered_models": [
            {
                "id": m.id,
                "model_name": m.model_name,
                "version": m.version,
                "algorithm": m.algorithm,
                "is_synthetic": m.is_synthetic,
                "training_samples": m.training_samples,
                "metrics": m.metrics,
                "limitations": m.limitations,
                "trained_at": m.trained_at,
            }
            for m in model_rows
        ],
        "nlp_methodology": {
            "method": "Hybrid lexical & syntactic entity parser with context-window numeric extraction",
            "extracted_fields": [
                "disaster_category",
                "estimated_affected_population",
                "injuries_count",
                "missing_count",
                "vulnerable_groups",
                "needs_medical",
                "needs_food_water",
                "needs_shelter",
                "road_condition",
                "severity_indicators",
            ],
            "uncertainty_handling": "Flags ambiguous or absent fields and generates plain-English clarification prompts instead of fabricating missing data.",
        },
        "duplicate_detection_methodology": {
            "text_features": "TF-IDF (1-2 n-grams) + Cosine Similarity",
            "spatial_metric": "Haversine geodesic distance (km) with 25 km decay window",
            "temporal_metric": "Time difference decay over 72-hour window + category matching",
            "governance": "Human administrator review & approval required before merging; records are never auto-deleted.",
        },
        "optimization_methodology": {
            "solver": "Mixed-Integer Linear Programming (SciPy HiGHS MILP)",
            "strategies_compared": [
                "A. First-Come-First-Served (FIFO)",
                "B. Population-Based Proportional Allocation",
                "C. Severity-Only Greedy Allocation",
                "D. Proposed Multi-Factor Optimization (Severity + Population + Vulnerability + Medical + Distance + Road Accessibility)",
            ],
            "evaluation_metrics": [
                "Critical-area coverage (%)",
                "Resource utilization (%)",
                "Unmet demand total",
                "Allocation feasibility",
                "Priority consistency score",
            ],
        },
    }
