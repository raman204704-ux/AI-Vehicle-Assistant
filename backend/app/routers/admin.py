from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_admin_user
from app.core.telemetry import get_observability_snapshot
from app.database.connection import get_db
from app.models.diagnostic_session import DiagnosticSession
from app.models.document import Document
from app.models.expense import Expense
from app.models.maintenance_reminder import MaintenanceReminder
from app.models.maintenance_rule import MaintenanceRule
from app.models.notification import Notification
from app.models.service_record import ServiceRecord
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.admin import (
    AdminActivityItem,
    AdminDocumentIssue,
    AdminStatsResponse,
    AdminUserSummary,
    AdminUserUpdate,
    IntegrationStatus,
    MaintenanceRuleInput,
    MaintenanceRuleResponse,
)
from app.services.alert_service import dispatch_all_due_alerts
from app.services.document_service import is_supabase_storage_enabled

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(get_admin_user)],
)


def _has_secret(value) -> bool:
    return bool(value is not None and value.get_secret_value().strip())


@router.get("/stats", response_model=AdminStatsResponse)
def get_admin_stats(db: Session = Depends(get_db)) -> AdminStatsResponse:
    integrations = IntegrationStatus(
        brevo_email=_has_secret(settings.brevo_api_key),
        resend_email=_has_secret(settings.resend_api_key),
        twilio_whatsapp=bool(
            (settings.twilio_account_sid or "").strip()
            and _has_secret(settings.twilio_auth_token)
            and (settings.twilio_whatsapp_from or "").strip()
        ),
        gemini_ocr=_has_secret(settings.gemini_api_key),
        ocr_space=_has_secret(settings.ocr_space_api_key),
        groq_ai=_has_secret(settings.groq_api_key),
        tavily_search=_has_secret(settings.tavily_api_key),
        supabase_storage=is_supabase_storage_enabled(),
    )
    now = datetime.now(timezone.utc)
    online_cutoff = now - timedelta(minutes=5)
    today_cutoff = now - timedelta(hours=24)

    return AdminStatsResponse(
        total_users=db.query(User).count(),
        active_users=db.query(User).filter(User.is_active.is_(True)).count(),
        admin_users=db.query(User).filter(User.is_admin.is_(True)).count(),
        online_now=db.query(User)
        .filter(User.last_active_at.isnot(None), User.last_active_at >= online_cutoff)
        .count(),
        active_today=db.query(User)
        .filter(User.last_active_at.isnot(None), User.last_active_at >= today_cutoff)
        .count(),
        total_vehicles=db.query(Vehicle).count(),
        total_service_records=db.query(ServiceRecord).count(),
        total_expenses=db.query(Expense).count(),
        total_documents=db.query(Document).count(),
        failed_documents=db.query(Document)
        .filter(Document.processing_status.in_(["failed", "manual_review"]))
        .count(),
        active_reminders=db.query(MaintenanceReminder)
        .filter(MaintenanceReminder.status == "active")
        .count(),
        unread_notifications=db.query(Notification)
        .filter(Notification.is_read.is_(False))
        .count(),
        total_maintenance_rules=db.query(MaintenanceRule).count(),
        diagnostic_sessions=db.query(DiagnosticSession).count(),
        integrations=integrations,
    )


@router.get("/users", response_model=list[AdminUserSummary])
def list_users(db: Session = Depends(get_db)) -> list[AdminUserSummary]:
    vehicle_counts = dict(
        db.query(Vehicle.user_id, func.count(Vehicle.id))
        .group_by(Vehicle.user_id)
        .all()
    )
    doc_counts = dict(
        db.query(Vehicle.user_id, func.count(Document.id))
        .join(Document, Document.vehicle_id == Vehicle.id)
        .group_by(Vehicle.user_id)
        .all()
    )
    users = db.query(User).order_by(User.id.desc()).all()
    return [
        AdminUserSummary(
            id=u.id,
            email=u.email,
            phone_number=u.phone_number,
            is_active=u.is_active,
            is_admin=u.is_admin,
            vehicle_count=vehicle_counts.get(u.id, 0),
            document_count=doc_counts.get(u.id, 0),
            last_active_at=_as_utc(u.last_active_at),
            created_at=_as_utc(u.created_at),
        )
        for u in users
    ]


@router.patch("/users/{user_id}", response_model=AdminUserSummary)
def update_user(
    user_id: int,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_admin_user),
) -> AdminUserSummary:
    target = db.query(User).filter(User.id == user_id).first()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    if target.id == current_admin.id:
        if payload.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot deactivate your own admin account",
            )
        if payload.is_admin is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot remove your own admin role",
            )

    if payload.is_active is not None:
        target.is_active = payload.is_active
    if payload.is_admin is not None:
        target.is_admin = payload.is_admin
    db.commit()
    db.refresh(target)

    vehicle_count = db.query(Vehicle).filter(Vehicle.user_id == target.id).count()
    document_count = (
        db.query(Document)
        .join(Vehicle, Document.vehicle_id == Vehicle.id)
        .filter(Vehicle.user_id == target.id)
        .count()
    )
    return AdminUserSummary(
        id=target.id,
        email=target.email,
        phone_number=target.phone_number,
        is_active=target.is_active,
        is_admin=target.is_admin,
        vehicle_count=vehicle_count,
        document_count=document_count,
        last_active_at=_as_utc(target.last_active_at),
        created_at=_as_utc(target.created_at),
    )


@router.get("/maintenance-rules", response_model=list[MaintenanceRuleResponse])
def list_maintenance_rules(db: Session = Depends(get_db)) -> list[MaintenanceRule]:
    return (
        db.query(MaintenanceRule)
        .order_by(MaintenanceRule.is_active.desc(), MaintenanceRule.id.desc())
        .all()
    )


@router.post(
    "/maintenance-rules",
    response_model=MaintenanceRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_maintenance_rule(
    payload: MaintenanceRuleInput,
    db: Session = Depends(get_db),
) -> MaintenanceRule:
    rule = MaintenanceRule(**payload.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.put("/maintenance-rules/{rule_id}", response_model=MaintenanceRuleResponse)
def update_maintenance_rule(
    rule_id: int,
    payload: MaintenanceRuleInput,
    db: Session = Depends(get_db),
) -> MaintenanceRule:
    rule = db.query(MaintenanceRule).filter(MaintenanceRule.id == rule_id).first()
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Maintenance rule not found",
        )
    for field, value in payload.model_dump().items():
        setattr(rule, field, value)
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/maintenance-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_maintenance_rule(rule_id: int, db: Session = Depends(get_db)) -> None:
    rule = db.query(MaintenanceRule).filter(MaintenanceRule.id == rule_id).first()
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Maintenance rule not found",
        )
    db.delete(rule)
    db.commit()


@router.get("/documents/issues", response_model=list[AdminDocumentIssue])
def list_document_issues(db: Session = Depends(get_db)) -> list[AdminDocumentIssue]:
    rows = (
        db.query(Document, Vehicle, User)
        .join(Vehicle, Document.vehicle_id == Vehicle.id)
        .join(User, Vehicle.user_id == User.id)
        .filter(Document.processing_status.in_(["failed", "manual_review"]))
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
        .limit(100)
        .all()
    )
    return [
        AdminDocumentIssue(
            id=doc.id,
            vehicle_id=vehicle.id,
            vehicle_name=vehicle.vehicle_name,
            user_email=user.email,
            file_name=doc.file_name,
            document_type=doc.document_type,
            processing_status=doc.processing_status,
            uploaded_at=doc.uploaded_at,
        )
        for doc, vehicle, user in rows
    ]


@router.post("/alerts/dispatch")
def trigger_alerts_dispatch(db: Session = Depends(get_db)) -> dict[str, int]:
    return dispatch_all_due_alerts(db)


@router.get("/observability")
def get_observability() -> dict:
    return get_observability_snapshot()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@router.get("/activity", response_model=list[AdminActivityItem])
def get_live_activity(
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[AdminActivityItem]:
    items: list[AdminActivityItem] = []

    for u in (
        db.query(User)
        .filter(User.last_active_at.isnot(None))
        .order_by(User.last_active_at.desc())
        .limit(limit)
        .all()
    ):
        ts = _as_utc(u.last_active_at)
        if ts:
            items.append(
                AdminActivityItem(
                    id=f"user-active-{u.id}",
                    event_type="active",
                    user_email=u.email,
                    summary="Active in Motorly workspace",
                    timestamp=ts,
                )
            )

    for session, vehicle, user in (
        db.query(DiagnosticSession, Vehicle, User)
        .join(Vehicle, DiagnosticSession.vehicle_id == Vehicle.id)
        .join(User, DiagnosticSession.user_id == User.id)
        .order_by(DiagnosticSession.created_at.desc(), DiagnosticSession.id.desc())
        .limit(limit)
        .all()
    ):
        ts = _as_utc(session.created_at)
        if ts:
            items.append(
                AdminActivityItem(
                    id=f"mechanic-{session.id}",
                    event_type="ai_mechanic",
                    user_email=user.email,
                    summary=f"AI Mechanic on {vehicle.vehicle_name}: {session.title}",
                    timestamp=ts,
                )
            )

    for doc, vehicle, user in (
        db.query(Document, Vehicle, User)
        .join(Vehicle, Document.vehicle_id == Vehicle.id)
        .join(User, Vehicle.user_id == User.id)
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
        .limit(limit)
        .all()
    ):
        ts = _as_utc(doc.uploaded_at)
        if ts:
            items.append(
                AdminActivityItem(
                    id=f"doc-{doc.id}",
                    event_type="document",
                    user_email=user.email,
                    summary=f"Uploaded {doc.file_name} ({vehicle.vehicle_name})",
                    timestamp=ts,
                )
            )

    for service, vehicle, user in (
        db.query(ServiceRecord, Vehicle, User)
        .join(Vehicle, ServiceRecord.vehicle_id == Vehicle.id)
        .join(User, Vehicle.user_id == User.id)
        .order_by(ServiceRecord.created_at.desc(), ServiceRecord.id.desc())
        .limit(limit)
        .all()
    ):
        ts = _as_utc(service.created_at)
        if ts:
            items.append(
                AdminActivityItem(
                    id=f"service-{service.id}",
                    event_type="service",
                    user_email=user.email,
                    summary=f"Logged {service.service_type} for {vehicle.vehicle_name}",
                    timestamp=ts,
                )
            )

    for expense, vehicle, user in (
        db.query(Expense, Vehicle, User)
        .join(Vehicle, Expense.vehicle_id == Vehicle.id)
        .join(User, Vehicle.user_id == User.id)
        .order_by(Expense.created_at.desc(), Expense.id.desc())
        .limit(limit)
        .all()
    ):
        ts = _as_utc(expense.created_at)
        if ts:
            items.append(
                AdminActivityItem(
                    id=f"expense-{expense.id}",
                    event_type="expense",
                    user_email=user.email,
                    summary=f"Recorded {expense.category} expense ({expense.amount:g}) for {vehicle.vehicle_name}",
                    timestamp=ts,
                )
            )

    items.sort(key=lambda item: item.timestamp, reverse=True)
    return items[:limit]
