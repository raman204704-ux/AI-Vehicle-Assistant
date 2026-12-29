import json
import logging
import smtplib
from datetime import date
from email.message import EmailMessage
from email.utils import parseaddr

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document import Document
from app.models.maintenance_reminder import MaintenanceReminder
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services.document_service import build_document_overview
from app.services.notification_service import create_notification, evaluate_reminder

logger = logging.getLogger(__name__)


def _format_whatsapp_number(phone: str) -> str:
    cleaned = phone.strip().replace(" ", "").replace("-", "")
    if cleaned.startswith("whatsapp:"):
        number = cleaned[len("whatsapp:") :]
        if number and not number.startswith("+"):
            number = f"+{number}"
        return f"whatsapp:{number}"
    if not cleaned.startswith("+"):
        cleaned = f"+{cleaned}"
    return f"whatsapp:{cleaned}"


def send_email_alert(to_email: str, subject: str, body: str) -> bool:
    """Send an email alert via Brevo, Resend API, or SMTP. Returns True if sent."""
    brevo_key = (
        settings.brevo_api_key.get_secret_value().strip()
        if settings.brevo_api_key is not None
        else ""
    )
    resend_key = (
        settings.resend_api_key.get_secret_value().strip()
        if settings.resend_api_key is not None
        else ""
    )
    from_email = (settings.alert_from_email or settings.smtp_user or "").strip()

    if brevo_key:
        parsed_name, parsed_email = parseaddr(from_email)
        sender_email = (parsed_email or from_email).strip()
        if not sender_email:
            logger.error("Brevo email alert requires ALERT_FROM_EMAIL or SMTP_USER")
            return False
        try:
            response = httpx.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "api-key": brevo_key,
                    "accept": "application/json",
                },
                json={
                    "sender": {
                        "name": parsed_name or "Motorly Alerts",
                        "email": sender_email,
                    },
                    "to": [{"email": to_email}],
                    "subject": subject,
                    "textContent": body,
                },
                timeout=15.0,
            )
            response.raise_for_status()
            return True
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Brevo email alert failed (%s): %s",
                exc.response.status_code,
                exc.response.text,
            )
            return False
        except httpx.HTTPError:
            logger.exception("Brevo email alert failed")
            return False

    if resend_key:
        sender = from_email or "Motorly Alerts <onboarding@resend.dev>"
        try:
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {resend_key}"},
                json={
                    "from": sender,
                    "to": [to_email],
                    "subject": subject,
                    "text": body,
                },
                timeout=15.0,
            )
            response.raise_for_status()
            return True
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Resend email alert failed (%s): %s",
                exc.response.status_code,
                exc.response.text,
            )
            return False
        except httpx.HTTPError:
            logger.exception("Resend email alert failed")
            return False

    smtp_password = (
        settings.smtp_password.get_secret_value().strip()
        if settings.smtp_password is not None
        else ""
    )
    if settings.smtp_host and settings.smtp_user and smtp_password:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_email or settings.smtp_user
        msg["To"] = to_email
        msg.set_content(body)
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                smtp.starttls()
                smtp.login(settings.smtp_user, smtp_password)
                smtp.send_message(msg)
            return True
        except (OSError, smtplib.SMTPException):
            logger.exception("SMTP email alert failed")
            return False

    return False


def send_whatsapp_alert(to_phone: str, message: str) -> bool:
    """Send a WhatsApp alert via Twilio REST API. Returns True if sent."""
    sid = (settings.twilio_account_sid or "").strip()
    token = (
        settings.twilio_auth_token.get_secret_value().strip()
        if settings.twilio_auth_token is not None
        else ""
    )
    from_num = (settings.twilio_whatsapp_from or "").strip()
    if not (sid and token and from_num and to_phone and to_phone.strip()):
        return False

    payload: dict[str, str] = {
        "From": _format_whatsapp_number(from_num),
        "To": _format_whatsapp_number(to_phone),
    }
    content_sid = (settings.twilio_whatsapp_content_sid or "").strip()
    if content_sid:
        payload["ContentSid"] = content_sid
        payload["ContentVariables"] = json.dumps({"1": message, "2": "Motorly"})
    else:
        payload["Body"] = message

    try:
        response = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
            auth=(sid, token),
            data=payload,
            timeout=15.0,
        )
        response.raise_for_status()
        return True
    except httpx.HTTPStatusError as exc:
        logger.error(
            "Twilio WhatsApp alert failed (%s): %s",
            exc.response.status_code,
            exc.response.text,
        )
        return False
    except httpx.HTTPError:
        logger.exception("Twilio WhatsApp alert failed")
        return False


def send_user_alert(user: User, subject: str, body: str) -> dict[str, bool]:
    email_allowed = bool(getattr(user, "email_alerts_enabled", True))
    email_sent = (
        send_email_alert(user.email, subject, body)
        if user.email and email_allowed
        else False
    )
    whatsapp_sent = (
        send_whatsapp_alert(user.phone_number, f"{subject}\n\n{body}")
        if user.phone_number
        else False
    )
    return {"email_sent": email_sent, "whatsapp_sent": whatsapp_sent}


def dispatch_all_due_alerts(db: Session, today: date | None = None) -> dict[str, int]:
    """Evaluate due maintenance reminders and expiring/expired documents and send alerts."""
    current_date = today or date.today()
    notifications_created = 0
    emails_sent = 0
    whatsapps_sent = 0
    document_alerts = 0

    reminders = (
        db.query(MaintenanceReminder, Vehicle, User)
        .join(Vehicle, MaintenanceReminder.vehicle_id == Vehicle.id)
        .join(User, MaintenanceReminder.user_id == User.id)
        .filter(
            MaintenanceReminder.status == "active",
            MaintenanceReminder.is_enabled.is_(True),
        )
        .all()
    )

    for reminder, vehicle, user in reminders:
        notification_type, reasons = evaluate_reminder(reminder, vehicle, current_date)
        if notification_type is None:
            continue
        notification = create_notification(db, reminder, notification_type, reasons)
        if notification is None:
            continue
        notifications_created += 1
        subject = f"[{notification_type.upper()}] {vehicle.vehicle_name}: {reminder.title}"
        body = (
            f"Vehicle: {vehicle.manufacturer} {vehicle.model} ({vehicle.registration_number})\n"
            f"Current odometer: {vehicle.current_odometer} km\n"
            f"Details: {notification.message}"
        )
        sent = send_user_alert(user, subject, body)
        if sent["email_sent"]:
            emails_sent += 1
        if sent["whatsapp_sent"]:
            whatsapps_sent += 1

    vehicles_with_users = (
        db.query(Vehicle, User)
        .join(User, Vehicle.user_id == User.id)
        .all()
    )
    for vehicle, user in vehicles_with_users:
        docs = (
            db.query(Document)
            .filter(Document.vehicle_id == vehicle.id)
            .order_by(Document.uploaded_at.desc(), Document.id.desc())
            .all()
        )
        if not docs:
            continue
        overview = build_document_overview(vehicle, docs)
        docs_by_id = {d.id: d for d in docs}
        for key in ("registration", "pollution", "insurance", "warranty"):
            item = overview[key]
            status = item.get("status")
            doc_id = item.get("document_id")
            if status not in {"expiring_soon", "expired"} or not doc_id:
                continue
            doc = docs_by_id.get(doc_id)
            if doc is None:
                continue
            data = dict(doc.extracted_data) if isinstance(doc.extracted_data, dict) else {}
            alert_marker = f"{status}:{item.get('expiry_date')}"
            if data.get("last_expiry_alert_marker") == alert_marker:
                continue

            subject = f"[{status.upper()}] {vehicle.vehicle_name}: {item['label']}"
            body = (
                f"Vehicle: {vehicle.manufacturer} {vehicle.model} ({vehicle.registration_number})\n"
                f"Document: {item['label']} ({item.get('document_number') or doc.file_name})\n"
                f"Status: {status.replace('_', ' ')}\n"
                f"Expiry Date: {item.get('expiry_date')}"
            )
            sent = send_user_alert(user, subject, body)
            if sent["email_sent"]:
                emails_sent += 1
            if sent["whatsapp_sent"]:
                whatsapps_sent += 1
            if sent["email_sent"] or sent["whatsapp_sent"]:
                data["last_expiry_alert_marker"] = alert_marker
                doc.extracted_data = data
                db.commit()
                document_alerts += 1
            else:
                logger.warning(
                    "Skipped marking document %s expiry alert %s as sent because no channel succeeded",
                    doc.id,
                    alert_marker,
                )

    return {
        "notifications_created": notifications_created,
        "document_alerts": document_alerts,
        "emails_sent": emails_sent,
        "whatsapps_sent": whatsapps_sent,
    }
