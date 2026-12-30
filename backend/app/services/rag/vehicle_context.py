from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.maintenance_reminder import MaintenanceReminder
from app.models.service_record import ServiceRecord
from app.models.vehicle import Vehicle
from app.services.document_service import build_document_overview


def build_vehicle_context(
    db: Session,
    vehicle: Vehicle,
    engine: str | None = None,
    market: str | None = None,
) -> dict[str, Any]:
    """Build complete vehicle context including odometer, recent services, reminders, and document overview."""
    recent_services = (
        db.query(ServiceRecord)
        .filter(ServiceRecord.vehicle_id == vehicle.id)
        .order_by(ServiceRecord.service_date.desc(), ServiceRecord.id.desc())
        .limit(5)
        .all()
    )
    active_reminders = (
        db.query(MaintenanceReminder)
        .filter(
            MaintenanceReminder.vehicle_id == vehicle.id,
            MaintenanceReminder.status == "active",
        )
        .order_by(MaintenanceReminder.due_date.asc(), MaintenanceReminder.due_odometer.asc())
        .limit(5)
        .all()
    )
    documents = (
        db.query(Document)
        .filter(Document.vehicle_id == vehicle.id)
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
        .limit(20)
        .all()
    )

    sections: list[str] = []

    if recent_services:
        today = date.today()
        service_lines = []
        for rec in recent_services:
            delta_parts = []
            if (
                vehicle.current_odometer is not None
                and rec.odometer_reading is not None
                and vehicle.current_odometer >= rec.odometer_reading
            ):
                km_since = vehicle.current_odometer - rec.odometer_reading
                delta_parts.append(f"{km_since:,.0f} km ago")
            if rec.service_date:
                days_since = (today - rec.service_date).days
                if days_since >= 0:
                    delta_parts.append(f"{days_since} days ago")
            delta_text = f" [{', '.join(delta_parts)}]" if delta_parts else ""
            service_lines.append(
                f"- {rec.service_date}: {rec.service_type} at {rec.odometer_reading:,.0f} km{delta_text}"
                + (f" ({rec.description})" if rec.description else "")
            )
        sections.append("Recent service history:\n" + "\n".join(service_lines))

    if active_reminders:
        reminder_lines = []
        for rem in active_reminders:
            due_parts = []
            if rem.due_date:
                due_parts.append(f"due date {rem.due_date}")
            if rem.due_odometer is not None:
                due_parts.append(f"due at {rem.due_odometer} km")
            due_text = ", ".join(due_parts) if due_parts else "active"
            reminder_lines.append(f"- {rem.title} ({due_text})")
        sections.append("Active reminders:\n" + "\n".join(reminder_lines))

    if documents:
        overview = build_document_overview(vehicle, documents)
        doc_lines = []
        for key in ("registration", "pollution", "insurance", "warranty"):
            item = overview[key]
            if item["status"] != "missing":
                details = [f"status: {item['status']}"]
                if item.get("start_date"):
                    details.append(f"start: {item['start_date']}")
                if item.get("expiry_date"):
                    details.append(f"expiry: {item['expiry_date']}")
                doc_lines.append(f"- {item['label']} ({', '.join(details)})")
        if doc_lines:
            sections.append("Uploaded document status:\n" + "\n".join(doc_lines))

    return {
        "id": vehicle.id,
        "manufacturer": vehicle.manufacturer,
        "model": vehicle.model,
        "year": vehicle.year,
        "fuel_type": vehicle.fuel_type,
        "current_odometer": vehicle.current_odometer,
        "engine": engine,
        "market": market,
        "user_records_summary": "\n\n".join(sections),
    }
