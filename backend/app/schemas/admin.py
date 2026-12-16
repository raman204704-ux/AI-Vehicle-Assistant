from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


class IntegrationStatus(BaseModel):
    brevo_email: bool
    resend_email: bool
    twilio_whatsapp: bool
    gemini_ocr: bool
    ocr_space: bool
    groq_ai: bool
    tavily_search: bool
    supabase_storage: bool


class AdminStatsResponse(BaseModel):
    total_users: int
    active_users: int
    admin_users: int
    online_now: int
    active_today: int
    total_vehicles: int
    total_service_records: int
    total_expenses: int
    total_documents: int
    failed_documents: int
    active_reminders: int
    unread_notifications: int
    total_maintenance_rules: int
    diagnostic_sessions: int
    integrations: IntegrationStatus


class AdminUserSummary(BaseModel):
    id: int
    email: EmailStr
    phone_number: str | None = None
    is_active: bool
    is_admin: bool
    vehicle_count: int
    document_count: int
    last_active_at: datetime | None = None
    created_at: datetime | None = None


class AdminUserUpdate(BaseModel):
    is_active: bool | None = None
    is_admin: bool | None = None


class MaintenanceRuleInput(BaseModel):
    maintenance_type: str = Field(min_length=2, max_length=100)
    service_type: str = Field(min_length=2, max_length=100)
    manufacturer: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    fuel_type: str | None = Field(default=None, max_length=30)
    model_year_min: int | None = Field(default=None, ge=1900, le=2100)
    model_year_max: int | None = Field(default=None, ge=1900, le=2100)
    interval_km: int | None = Field(default=None, gt=0)
    interval_months: int | None = Field(default=None, gt=0)
    source_title: str = Field(min_length=2, max_length=255)
    source_url: str = Field(min_length=4)
    effective_date: date | None = None
    verified_at: date
    is_active: bool = True

    @model_validator(mode="after")
    def validate_intervals_and_years(self) -> "MaintenanceRuleInput":
        if self.interval_km is None and self.interval_months is None:
            raise ValueError("Provide at least interval_km or interval_months")
        if (
            self.model_year_min is not None
            and self.model_year_max is not None
            and self.model_year_min > self.model_year_max
        ):
            raise ValueError("model_year_min cannot exceed model_year_max")
        return self


class MaintenanceRuleResponse(BaseModel):
    id: int
    maintenance_type: str
    service_type: str
    manufacturer: str | None = None
    model: str | None = None
    fuel_type: str | None = None
    model_year_min: int | None = None
    model_year_max: int | None = None
    interval_km: int | None = None
    interval_months: int | None = None
    source_title: str
    source_url: str
    effective_date: date | None = None
    verified_at: date
    is_active: bool
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class AdminDocumentIssue(BaseModel):
    id: int
    vehicle_id: int
    vehicle_name: str
    user_email: str
    file_name: str
    document_type: str | None = None
    processing_status: str
    uploaded_at: datetime | None = None


class AdminActivityItem(BaseModel):
    id: str
    event_type: str
    user_email: str
    summary: str
    timestamp: datetime
