from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, Field


class HospitalCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    address: str = Field(..., min_length=4, max_length=300)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    emergency_services: list[str] = Field(default_factory=list)
    total_beds: int | None = Field(default=None, ge=0)
    available_beds: int | None = Field(default=None, ge=0)
    contact_phone: str | None = Field(default=None, max_length=64)
    source: str = Field(..., min_length=2, max_length=120)
    data_origin: str = Field(default="live", pattern="^(live|demo|external_verified)$")


class HospitalUpdateRequest(BaseModel):
    available_beds: int | None = Field(default=None, ge=0)
    total_beds: int | None = Field(default=None, ge=0)
    emergency_services: list[str] | None = None
    contact_phone: str | None = Field(default=None, max_length=64)
    source: str | None = Field(default=None, max_length=120)


class HospitalResponse(BaseModel):
    id: UUID
    name: str
    address: str
    latitude: float
    longitude: float
    emergency_services: list[str]
    total_beds: int | None
    available_beds: int | None
    contact_phone: str | None
    source: str
    last_verified_at: datetime | None
    data_origin: str
    is_simulated: bool
    distance_km: float | None = None

    model_config = {"from_attributes": True}


class ShelterCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    location_name: str = Field(..., min_length=2, max_length=300)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    capacity: int | None = Field(default=None, ge=0)
    occupancy: int | None = Field(default=None, ge=0)
    facilities: list[str] = Field(default_factory=list)
    accessibility_notes: str | None = Field(default=None, max_length=1000)
    verification_status: str = Field(default="verified", pattern="^(verified|unverified|closed)$")
    source: str = Field(..., min_length=2, max_length=120)
    data_origin: str = Field(default="live", pattern="^(live|demo|external_verified)$")


class ShelterUpdateRequest(BaseModel):
    capacity: int | None = Field(default=None, ge=0)
    occupancy: int | None = Field(default=None, ge=0)
    verification_status: str | None = Field(default=None, pattern="^(verified|unverified|closed)$")
    accessibility_notes: str | None = Field(default=None, max_length=1000)


class ShelterResponse(BaseModel):
    id: UUID
    name: str
    location_name: str
    latitude: float
    longitude: float
    capacity: int | None
    occupancy: int | None
    remaining_capacity: int | None
    facilities: list[str]
    accessibility_notes: str | None
    verification_status: str
    source: str
    last_verified_at: datetime | None
    data_origin: str
    is_simulated: bool
    distance_km: float | None = None

    model_config = {"from_attributes": True}


class RouteCalculationResponse(BaseModel):
    incident_id: UUID
    origin_name: str
    origin_type: str
    origin_lat: float
    origin_lon: float
    dest_lat: float
    dest_lon: float
    distance_km: float
    duration_minutes: float | None
    accessibility_status: str
    route_source: str
    geometry_geojson: dict[str, Any]
    notes: str | None
    computed_at: datetime
