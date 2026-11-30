import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

JSON_VARIANT = JSON().with_variant(JSONB, "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(
            "category IN ('flood', 'earthquake', 'cyclone', 'landslide', 'fire', 'drought', 'industrial_accident', 'other')",
            name="ck_incidents_category",
        ),
        CheckConstraint(
            "road_condition IN ('open', 'partially_blocked', 'blocked', 'unknown')",
            name="ck_incidents_road_condition",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'rejected', 'merged')",
            name="ck_incidents_verification_status",
        ),
        CheckConstraint(
            "verified_emergency_level IS NULL OR verified_emergency_level IN ('low', 'moderate', 'high', 'critical')",
            name="ck_incidents_verified_level",
        ),
        CheckConstraint(
            "response_status IN ('reported', 'assigned', 'en_route', 'in_progress', 'resolved', 'closed')",
            name="ck_incidents_response_status",
        ),
        CheckConstraint(
            "data_origin IN ('live', 'demo', 'external_verified')",
            name="ck_incidents_data_origin",
        ),
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_incidents_lat"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_incidents_lon"),
        CheckConstraint("affected_population >= 0", name="ck_incidents_affected_pop"),
        CheckConstraint("injuries_count IS NULL OR injuries_count >= 0", name="ck_incidents_injuries"),
        CheckConstraint("missing_count IS NULL OR missing_count >= 0", name="ck_incidents_missing"),
        Index("ix_incidents_status_origin", "verification_status", "data_origin"),
        Index("ix_incidents_category_created", "category", "created_at"),
        Index("ix_incidents_reporter", "reported_by"),
        Index("ix_incidents_responder", "assigned_responder_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    reported_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    assigned_responder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )

    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location_name: Mapped[str] = mapped_column(String(200), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)

    affected_population: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    injuries_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    missing_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vulnerable_groups: Mapped[list[str]] = mapped_column(JSON_VARIANT, nullable=False, default=list)

    needs_medical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    needs_food_water: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    needs_shelter: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    road_condition: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown")

    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_emergency_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    response_status: Mapped[str] = mapped_column(String(20), nullable=False, default="reported")

    data_origin: Mapped[str] = mapped_column(String(24), nullable=False, default="live")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    external_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)

    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    reports = relationship("IncidentReport", back_populates="incident", cascade="all, delete-orphan")
    attachments = relationship(
        "IncidentAttachment", back_populates="incident", cascade="all, delete-orphan"
    )
    extractions = relationship(
        "IncidentExtraction", back_populates="incident", cascade="all, delete-orphan"
    )
    predictions = relationship(
        "IncidentPrediction", back_populates="incident", cascade="all, delete-orphan"
    )


class IncidentReport(Base):
    __tablename__ = "incident_reports"
    __table_args__ = (
        CheckConstraint(
            "report_type IN ('citizen_submission', 'citizen_followup', 'responder_update', 'admin_verification', 'system_event')",
            name="ck_incident_reports_type",
        ),
        Index("ix_incident_reports_incident", "incident_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    report_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    incident = relationship("Incident", back_populates="reports")


class IncidentAttachment(Base):
    __tablename__ = "incident_attachments"
    __table_args__ = (
        CheckConstraint("file_size_bytes > 0", name="ck_attachments_size"),
        Index("ix_incident_attachments_incident", "incident_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    incident = relationship("Incident", back_populates="attachments")


class IncidentExtraction(Base):
    __tablename__ = "incident_extractions"
    __table_args__ = (
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_extractions_confidence"),
        Index("ix_incident_extractions_incident", "incident_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_entities: Mapped[dict] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    ambiguities: Mapped[list] = mapped_column(JSON_VARIANT, nullable=False, default=list)
    clarification_questions: Mapped[list] = mapped_column(JSON_VARIANT, nullable=False, default=list)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    extraction_method: Mapped[str] = mapped_column(String(80), nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    incident = relationship("Incident", back_populates="extractions")


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("model_name", "version", name="uq_model_name_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(100), nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    training_samples: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metrics: Mapped[dict] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    confusion_matrix: Mapped[list] = mapped_column(JSON_VARIANT, nullable=False, default=list)
    class_labels: Mapped[list] = mapped_column(JSON_VARIANT, nullable=False, default=list)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    artifact_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class IncidentPrediction(Base):
    __tablename__ = "incident_predictions"
    __table_args__ = (
        CheckConstraint(
            "predicted_level IN ('low', 'moderate', 'high', 'critical')",
            name="ck_predictions_level",
        ),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_predictions_confidence"),
        Index("ix_incident_predictions_incident", "incident_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    model_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("model_versions.id", ondelete="SET NULL"), nullable=True
    )
    predicted_level: Mapped[str] = mapped_column(String(20), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    uncertainty_note: Mapped[str] = mapped_column(Text, nullable=False)
    probabilities: Mapped[dict] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    contributing_factors: Mapped[list] = mapped_column(JSON_VARIANT, nullable=False, default=list)
    prediction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    is_synthetic_model: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    predicted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    incident = relationship("Incident", back_populates="predictions")


class IncidentRelationship(Base):
    __tablename__ = "incident_relationships"
    __table_args__ = (
        CheckConstraint("source_incident_id <> target_incident_id", name="ck_rel_not_self"),
        CheckConstraint(
            "review_status IN ('pending_review', 'confirmed_duplicate', 'related_not_duplicate', 'dismissed', 'merged')",
            name="ck_rel_review_status",
        ),
        CheckConstraint("text_similarity >= 0 AND text_similarity <= 1", name="ck_rel_text_sim"),
        CheckConstraint("overall_score >= 0 AND overall_score <= 1", name="ck_rel_overall"),
        UniqueConstraint("source_incident_id", "target_incident_id", name="uq_incident_pair"),
        Index("ix_incident_relationships_status", "review_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    target_incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    text_similarity: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    time_diff_minutes: Mapped[float] = mapped_column(Float, nullable=False)
    category_match: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    matching_signals: Mapped[dict] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
