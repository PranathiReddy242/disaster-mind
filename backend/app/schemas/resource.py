from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, Field


class ResourceCenterCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    address: str = Field(..., min_length=4, max_length=300)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    contact_phone: str | None = Field(default=None, max_length=64)
    data_origin: str = Field(default="live", pattern="^(live|demo|external_verified)$")


class ResourceCenterOut(BaseModel):
    id: UUID
    name: str
    address: str
    latitude: float
    longitude: float
    contact_phone: str | None
    data_origin: str
    is_simulated: bool

    model_config = {"from_attributes": True}


class ResourceCreateRequest(BaseModel):
    center_id: UUID
    category: str = Field(
        ...,
        pattern="^(food_packets|drinking_water|medical_kits|ambulances|rescue_boats|rescue_personnel|temporary_shelters|emergency_vehicles)$",
    )
    unit: str = Field(..., min_length=1, max_length=40)
    total_quantity: int = Field(..., ge=0)
    storage_location: str = Field(..., min_length=2, max_length=200)
    data_origin: str = Field(default="live", pattern="^(live|demo|external_verified)$")


class ResourceUpdateRequest(BaseModel):
    total_quantity: int | None = Field(default=None, ge=0)
    status: str | None = Field(default=None, pattern="^(available|low_stock|depleted|maintenance)$")
    storage_location: str | None = Field(default=None, max_length=200)


class ResourceOut(BaseModel):
    id: UUID
    resource_code: str
    center_id: UUID
    category: str
    unit: str
    total_quantity: int
    allocated_quantity: int
    available_quantity: int
    storage_location: str
    status: str
    data_origin: str
    is_simulated: bool
    last_updated_at: datetime

    model_config = {"from_attributes": True}


class AllocationCreateRequest(BaseModel):
    incident_id: UUID
    resource_id: UUID
    requested_quantity: int = Field(..., gt=0)
    allocated_quantity: int = Field(..., gt=0)
    strategy: str = Field(
        default="multi_factor_optimization",
        pattern="^(manual|fcfs|population_based|severity_only|multi_factor_optimization)$",
    )
    priority_score: float = Field(default=0.0, ge=0.0)
    explanation: dict[str, Any] = Field(default_factory=dict)


class AllocationApproveRequest(BaseModel):
    approve: bool
    notes: str | None = Field(default=None, max_length=1000)


class AllocationOut(BaseModel):
    id: UUID
    incident_id: UUID
    resource_id: UUID
    strategy: str
    requested_quantity: int
    allocated_quantity: int
    priority_score: float
    priority_rank: int | None
    status: str
    explanation: dict[str, Any]
    created_by: UUID | None
    approved_by: UUID | None
    approval_notes: str | None
    approved_at: datetime | None
    released_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
