from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentResponse(BaseModel):
    id: int
    vehicle_id: int
    file_name: str
    file_type: str
    file_size: int | None
    document_type: str | None
    processing_status: str
    extracted_data: dict[str, Any] | None = None
    uploaded_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentMetadataUpdate(BaseModel):
    document_type: str | None = Field(default=None, max_length=50)
    start_date: date | None = None
    expiry_date: date | None = None
    document_number: str | None = Field(default=None, max_length=100)
    issuer: str | None = Field(default=None, max_length=150)
    cost: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)


class DocumentOverviewItem(BaseModel):
    category: str
    label: str
    status: str
    document_id: int | None = None
    file_name: str | None = None
    start_date: str | None = None
    expiry_date: str | None = None
    document_number: str | None = None
    issuer: str | None = None
    cost: float | None = None
    notes: str | None = None
    sensitive_details: dict[str, Any] = Field(default_factory=dict)


class VehicleIdentitySummary(BaseModel):
    id: int
    vehicle_name: str
    manufacturer: str
    model: str
    year: int
    fuel_type: str
    registration_number: str
    current_odometer: float


class DocumentOverviewResponse(BaseModel):
    vehicle: VehicleIdentitySummary
    registration: DocumentOverviewItem
    pollution: DocumentOverviewItem
    insurance: DocumentOverviewItem
    warranty: DocumentOverviewItem
    total_documents: int
    total_document_cost: float
