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
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

JSON_VARIANT = JSON().with_variant(JSONB, "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Hospital(Base):
    __tablename__ = "hospitals"
    __table_args__ = (
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_hospitals_lat"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_hospitals_lon"),
        CheckConstraint("total_beds IS NULL OR total_beds >= 0", name="ck_hospitals_total_beds"),
        CheckConstraint(
            "available_beds IS NULL OR (available_beds >= 0 AND (total_beds IS NULL OR available_beds <= total_beds))",
            name="ck_hospitals_avail_beds",
        ),
        CheckConstraint("data_origin IN ('live', 'demo', 'external_verified')", name="ck_hospitals_origin"),
        Index("ix_hospitals_origin", "data_origin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str] = mapped_column(String(300), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    emergency_services: Mapped[list[str]] = mapped_column(JSON_VARIANT, nullable=False, default=list)
    total_beds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    available_beds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data_origin: Mapped[str] = mapped_column(String(24), nullable=False, default="live")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class Shelter(Base):
    __tablename__ = "shelters"
    __table_args__ = (
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_shelters_lat"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_shelters_lon"),
        CheckConstraint("capacity IS NULL OR capacity >= 0", name="ck_shelters_capacity"),
        CheckConstraint(
            "occupancy IS NULL OR (occupancy >= 0 AND (capacity IS NULL OR occupancy <= capacity))",
            name="ck_shelters_occupancy",
        ),
        CheckConstraint(
            "verification_status IN ('verified', 'unverified', 'closed')",
            name="ck_shelters_verification",
        ),
        CheckConstraint("data_origin IN ('live', 'demo', 'external_verified')", name="ck_shelters_origin"),
        Index("ix_shelters_origin", "data_origin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    location_name: Mapped[str] = mapped_column(String(300), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    occupancy: Mapped[int | None] = mapped_column(Integer, nullable=True)
    facilities: Mapped[list[str]] = mapped_column(JSON_VARIANT, nullable=False, default=list)
    accessibility_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unverified")
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data_origin: Mapped[str] = mapped_column(String(24), nullable=False, default="live")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    @property
    def remaining_capacity(self) -> int | None:
        if self.capacity is None or self.occupancy is None:
            return None
        return max(0, self.capacity - self.occupancy)


class EmergencyRoute(Base):
    __tablename__ = "emergency_routes"
    __table_args__ = (
        CheckConstraint(
            "accessibility_status IN ('accessible', 'restricted', 'blocked', 'unknown')",
            name="ck_routes_accessibility",
        ),
        CheckConstraint(
            "route_source IN ('osrm', 'haversine_fallback', 'manual')",
            name="ck_routes_source",
        ),
        Index("ix_emergency_routes_incident", "incident_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    origin_type: Mapped[str] = mapped_column(String(32), nullable=False)
    origin_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    origin_name: Mapped[str] = mapped_column(String(200), nullable=False)
    origin_lat: Mapped[float] = mapped_column(Float, nullable=False)
    origin_lon: Mapped[float] = mapped_column(Float, nullable=False)
    dest_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dest_lon: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    duration_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    accessibility_status: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown")
    route_source: Mapped[str] = mapped_column(String(32), nullable=False)
    geometry_geojson: Mapped[dict] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
