import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

JSON_VARIANT = JSON().with_variant(JSONB, "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ResourceCenter(Base):
    __tablename__ = "resource_centers"
    __table_args__ = (
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_rc_lat"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_rc_lon"),
        CheckConstraint("data_origin IN ('live', 'demo', 'external_verified')", name="ck_rc_origin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str] = mapped_column(String(300), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    contact_phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_origin: Mapped[str] = mapped_column(String(24), nullable=False, default="live")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    resources = relationship("Resource", back_populates="center", cascade="all, delete-orphan")


class Resource(Base):
    __tablename__ = "resources"
    __table_args__ = (
        CheckConstraint(
            "category IN ('food_packets', 'drinking_water', 'medical_kits', 'ambulances', 'rescue_boats', 'rescue_personnel', 'temporary_shelters', 'emergency_vehicles')",
            name="ck_resources_category",
        ),
        CheckConstraint("total_quantity >= 0", name="ck_resources_total_nonneg"),
        CheckConstraint("allocated_quantity >= 0", name="ck_resources_alloc_nonneg"),
        CheckConstraint("allocated_quantity <= total_quantity", name="ck_resources_no_overalloc"),
        CheckConstraint(
            "status IN ('available', 'low_stock', 'depleted', 'maintenance')",
            name="ck_resources_status",
        ),
        CheckConstraint("data_origin IN ('live', 'demo', 'external_verified')", name="ck_resources_origin"),
        Index("ix_resources_category_origin", "category", "data_origin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    resource_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    center_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resource_centers.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    allocated_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_quantity: Mapped[int] = mapped_column(
        Integer, Computed("total_quantity - allocated_quantity", persisted=True), nullable=False
    )
    storage_location: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="available")
    data_origin: Mapped[str] = mapped_column(String(24), nullable=False, default="live")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    center = relationship("ResourceCenter", back_populates="resources")
    allocations = relationship("ResourceAllocation", back_populates="resource")


class ResourceAllocation(Base):
    __tablename__ = "resource_allocations"
    __table_args__ = (
        CheckConstraint("requested_quantity >= 0", name="ck_alloc_req_nonneg"),
        CheckConstraint("allocated_quantity >= 0", name="ck_alloc_qty_nonneg"),
        CheckConstraint(
            "strategy IN ('manual', 'fcfs', 'population_based', 'severity_only', 'multi_factor_optimization')",
            name="ck_alloc_strategy",
        ),
        CheckConstraint(
            "status IN ('proposed', 'approved', 'rejected', 'dispatched', 'released', 'completed')",
            name="ck_alloc_status",
        ),
        Index("ix_resource_allocations_incident", "incident_id", "status"),
        Index("ix_resource_allocations_resource", "resource_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    resource_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resources.id", ondelete="RESTRICT"), nullable=False
    )
    strategy: Mapped[str] = mapped_column(String(40), nullable=False, default="multi_factor_optimization")
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    allocated_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    priority_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    priority_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="proposed")
    explanation: Mapped[dict] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    approval_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    resource = relationship("Resource", back_populates="allocations")
