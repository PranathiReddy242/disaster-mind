from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, Field

DISASTER_CATEGORIES = (
    "flood",
    "earthquake",
    "cyclone",
    "landslide",
    "fire",
    "drought",
    "industrial_accident",
    "other",
)


class IncidentCreateRequest(BaseModel):
    category: str = Field(
        ...,
        pattern="^(flood|earthquake|cyclone|landslide|fire|drought|industrial_accident|other)$",
    )
    title: str = Field(..., min_length=4, max_length=200)
    description: str = Field(..., min_length=10, max_length=4000)
    location_name: str = Field(..., min_length=2, max_length=200)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    affected_population: int = Field(default=0, ge=0, le=5_000_000)
    injuries_count: int | None = Field(default=None, ge=0, le=1_000_000)
    missing_count: int | None = Field(default=None, ge=0, le=1_000_000)
    vulnerable_groups: list[str] = Field(default_factory=list)
    needs_medical: bool = False
    needs_food_water: bool = False
    needs_shelter: bool = False
    road_condition: str = Field(
        default="unknown", pattern="^(open|partially_blocked|blocked|unknown)$"
    )
    data_origin: str = Field(default="live", pattern="^(live|demo)$")


class IncidentVerifyRequest(BaseModel):
    verification_status: str = Field(..., pattern="^(verified|rejected)$")
    verified_emergency_level: str | None = Field(
        default=None, pattern="^(low|moderate|high|critical)$"
    )
    verification_notes: str | None = Field(default=None, max_length=2000)
    assigned_responder_id: UUID | None = None


class IncidentStatusUpdateRequest(BaseModel):
    response_status: str = Field(
        ..., pattern="^(reported|assigned|en_route|in_progress|resolved|closed)$"
    )
    message: str = Field(..., min_length=3, max_length=2000)
    road_condition: str | None = Field(
        default=None, pattern="^(open|partially_blocked|blocked|unknown)$"
    )


class IncidentFollowupCreate(BaseModel):
    message: str = Field(..., min_length=3, max_length=2000)


class ExtractionSummary(BaseModel):
    id: UUID
    extracted_entities: dict[str, Any]
    ambiguities: list[Any]
    clarification_questions: list[str]
    confidence: float
    extraction_method: str
    extracted_at: datetime

    model_config = {"from_attributes": True}


class PredictionSummary(BaseModel):
    id: UUID
    predicted_level: str
    confidence: float
    uncertainty_note: str
    probabilities: dict[str, float]
    contributing_factors: list[dict[str, Any]]
    prediction_method: str
    is_synthetic_model: bool
    predicted_at: datetime

    model_config = {"from_attributes": True}


class IncidentReportOut(BaseModel):
    id: UUID
    report_type: str
    status_snapshot: str | None
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}


class IncidentAttachmentOut(BaseModel):
    id: UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    created_at: datetime

    model_config = {"from_attributes": True}


class IncidentResponse(BaseModel):
    id: UUID
    incident_code: str
    reported_by: UUID | None
    verified_by: UUID | None
    assigned_responder_id: UUID | None
    category: str
    title: str
    description: str
    location_name: str
    latitude: float
    longitude: float
    affected_population: int
    injuries_count: int | None
    missing_count: int | None
    vulnerable_groups: list[str]
    needs_medical: bool
    needs_food_water: bool
    needs_shelter: bool
    road_condition: str
    verification_status: str
    verification_notes: str | None
    verified_at: datetime | None
    verified_emergency_level: str | None
    response_status: str
    data_origin: str
    is_simulated: bool
    external_ref: str | None
    submitted_at: datetime
    updated_at: datetime
    latest_extraction: ExtractionSummary | None = None
    latest_prediction: PredictionSummary | None = None
    reports: list[IncidentReportOut] = Field(default_factory=list)
    attachments: list[IncidentAttachmentOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class IncidentListResponse(BaseModel):
    items: list[IncidentResponse]
    total: int
    page: int
    page_size: int
