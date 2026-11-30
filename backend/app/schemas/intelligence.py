from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, Field


class NLPParseRequest(BaseModel):
    text: str = Field(..., min_length=5, max_length=4000)


class NLPParseResponse(BaseModel):
    extracted_entities: dict[str, Any]
    ambiguities: list[str]
    clarification_questions: list[str]
    confidence: float
    extraction_method: str


class DuplicateReviewRequest(BaseModel):
    review_status: str = Field(
        ..., pattern="^(confirmed_duplicate|related_not_duplicate|dismissed)$"
    )


class DuplicateMergeRequest(BaseModel):
    relationship_id: UUID


class DuplicateRelationshipOut(BaseModel):
    id: UUID
    source_incident_id: UUID
    target_incident_id: UUID
    source_code: str | None = None
    target_code: str | None = None
    source_title: str | None = None
    target_title: str | None = None
    text_similarity: float
    distance_km: float
    time_diff_minutes: float
    category_match: bool
    overall_score: float
    matching_signals: dict[str, Any]
    review_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class OptimizationRunRequest(BaseModel):
    data_origin: str = Field(default="demo", pattern="^(live|demo)$")
    incident_ids: list[UUID] | None = None
    save_proposals: bool = False


class StrategyMetrics(BaseModel):
    strategy: str
    label: str
    critical_area_coverage_pct: float
    resource_utilization_pct: float
    unmet_demand_total: int
    total_demand: int
    total_allocated: int
    allocation_feasible: bool
    priority_consistency_score: float
    solver_used: str
    allocations: list[dict[str, Any]]


class OptimizationComparisonResponse(BaseModel):
    generated_at: datetime
    data_origin: str
    incident_count: int
    supply_summary: dict[str, int]
    demand_summary: dict[str, int]
    constraints: list[str]
    objective_description: str
    strategies: list[StrategyMetrics]
    recommendations: list[dict[str, Any]]
    saved_allocation_ids: list[UUID] = Field(default_factory=list)
