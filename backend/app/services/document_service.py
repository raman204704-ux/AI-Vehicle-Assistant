from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

import httpx
from fastapi import UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.file_validation import validate_upload_file
from app.models.document import Document
from app.models.expense import Expense
from app.models.vehicle import Vehicle

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]
UPLOAD_DIR = settings.upload_dir
if not UPLOAD_DIR.is_absolute():
    UPLOAD_DIR = BASE_DIR / UPLOAD_DIR
UPLOAD_DIR = UPLOAD_DIR.resolve()
_SUPABASE_PREFIX = "supabase://"


def is_supabase_storage_enabled() -> bool:
    return bool(settings.supabase_url and settings.supabase_service_role_key)


def is_supabase_path(file_path: str) -> bool:
    return file_path.startswith(_SUPABASE_PREFIX)


def _supabase_base_url() -> str:
    if not settings.supabase_url:
        raise ValueError("SUPABASE_URL is not configured")
    return settings.supabase_url.rstrip("/")


def _supabase_headers() -> dict[str, str]:
    if not settings.supabase_service_role_key:
        raise ValueError("SUPABASE_SERVICE_ROLE_KEY is not configured")
    key = settings.supabase_service_role_key.get_secret_value()
    return {
        "Authorization": f"Bearer {key}",
        "apikey": key,
    }


def _parse_supabase_path(file_path: str) -> tuple[str, str]:
    if not is_supabase_path(file_path):
        raise ValueError("Not a Supabase storage path")
    remainder = file_path[len(_SUPABASE_PREFIX) :]
    if "/" not in remainder:
        raise ValueError("Invalid Supabase storage path")
    bucket, object_key = remainder.split("/", 1)
    if (
        not bucket
        or not object_key
        or ".." in object_key.split("/")
        or object_key.startswith("/")
    ):
        raise ValueError("Invalid Supabase storage path")
    return bucket, object_key


def create_upload_directory() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def save_document(content: bytes, file_type: str) -> dict[str, str]:
    extension_map = {
        "application/pdf": ".pdf",
        "image/jpeg": ".jpg",
        "image/png": ".png",
    }
    extension = extension_map.get(file_type)
    if extension is None:
        raise ValueError("Unsupported file type")

    if is_supabase_storage_enabled():
        unique_filename = f"{uuid.uuid4()}{extension}"
        bucket = settings.supabase_storage_bucket
        url = f"{_supabase_base_url()}/storage/v1/object/{bucket}/{unique_filename}"
        try:
            response = httpx.post(
                url,
                headers={**_supabase_headers(), "Content-Type": file_type},
                content=content,
                timeout=30.0,
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise OSError(f"Supabase upload failed: {error}") from error
        return {
            "file_name": unique_filename,
            "file_path": f"{_SUPABASE_PREFIX}{bucket}/{unique_filename}",
        }

    create_upload_directory()
    for _ in range(3):
        unique_filename = f"{uuid.uuid4()}{extension}"
        file_path = UPLOAD_DIR / unique_filename
        try:
            with file_path.open("xb") as document:
                document.write(content)
        except FileExistsError:
            continue
        except OSError:
            file_path.unlink(missing_ok=True)
            raise

        return {
            "file_name": unique_filename,
            "file_path": str(file_path.resolve()),
        }

    raise FileExistsError("Could not allocate a unique document filename.")


def read_document_bytes(file_path: str) -> bytes:
    if is_supabase_path(file_path):
        bucket, object_key = _parse_supabase_path(file_path)
        url = f"{_supabase_base_url()}/storage/v1/object/{bucket}/{object_key}"
        try:
            response = httpx.get(
                url,
                headers=_supabase_headers(),
                timeout=30.0,
            )
            if response.status_code == 404:
                raise FileNotFoundError("Document file not found in Supabase Storage")
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise OSError(f"Supabase download failed: {error}") from error
        return response.content

    storage_directory = UPLOAD_DIR.resolve(strict=True)
    path = Path(file_path).resolve(strict=True)
    if path.parent != storage_directory or not path.is_file():
        raise FileNotFoundError("Document file not found")
    return path.read_bytes()


@contextmanager
def open_local_document_path(file_path: str) -> Iterator[Path]:
    if is_supabase_path(file_path):
        _, object_key = _parse_supabase_path(file_path)
        content = read_document_bytes(file_path)
        suffix = Path(object_key).suffix
        tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        tmp_path = Path(tmp.name)
        try:
            tmp.write(content)
            tmp.close()
            yield tmp_path
        finally:
            tmp_path.unlink(missing_ok=True)
        return

    storage_directory = UPLOAD_DIR.resolve(strict=True)
    path = Path(file_path).resolve(strict=True)
    if path.parent != storage_directory or not path.is_file():
        raise FileNotFoundError("Document file not found")
    yield path


def delete_document_file(file_path: str) -> None:
    if is_supabase_path(file_path):
        bucket, object_key = _parse_supabase_path(file_path)
        url = f"{_supabase_base_url()}/storage/v1/object/{bucket}/{object_key}"
        try:
            response = httpx.delete(
                url,
                headers=_supabase_headers(),
                timeout=30.0,
            )
            if response.status_code != 404:
                response.raise_for_status()
        except httpx.HTTPError as error:
            raise OSError(f"Supabase delete failed: {error}") from error
        return

    path = Path(file_path).resolve()
    if path.parent != UPLOAD_DIR.resolve():
        raise ValueError("Invalid document storage path")
    if path.exists() and path.is_file():
        path.unlink()


def move_document_to_trash(file_path: str) -> str | None:
    if is_supabase_path(file_path):
        return file_path

    storage_directory = UPLOAD_DIR.resolve()
    original_path = Path(file_path).resolve()
    if original_path.parent != storage_directory:
        raise ValueError("Invalid document storage path")

    if not original_path.exists():
        return None
    if not original_path.is_file():
        raise ValueError("Invalid document file")

    trash_path = storage_directory / (
        f".deleting-{uuid.uuid4().hex}{original_path.suffix}"
    )
    os.replace(original_path, trash_path)
    return str(trash_path)


def restore_document_from_trash(trash_path: str, original_path: str) -> None:
    if is_supabase_path(trash_path):
        return

    storage_directory = UPLOAD_DIR.resolve()
    trash = Path(trash_path).resolve()
    original = Path(original_path).resolve()

    if trash.parent != storage_directory or original.parent != storage_directory:
        raise ValueError("Invalid document storage path")

    if trash.exists():
        os.replace(trash, original)


def _parse_iso_date(value: object) -> date | None:
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def sync_document_expense(db: Session, document: Document) -> None:
    """Create or update an Expense row when a non-invoice document defines a cost > 0."""
    data = dict(document.extracted_data) if isinstance(document.extracted_data, dict) else {}
    raw_cost = data.get("cost")
    try:
        cost = float(raw_cost) if raw_cost is not None else 0.0
    except (TypeError, ValueError):
        cost = 0.0

    expense_id = data.get("expense_id")
    existing_expense = (
        db.query(Expense)
        .filter(
            Expense.document_id == document.id,
            Expense.vehicle_id == document.vehicle_id,
        )
        .first()
    )
    if existing_expense is None and isinstance(expense_id, int):
        existing_expense = (
            db.query(Expense)
            .filter(
                Expense.id == expense_id,
                Expense.vehicle_id == document.vehicle_id,
            )
            .first()
        )

    if cost > 0:
        category = (document.document_type or "Document").replace("_", " ").strip().title()
        expense_date = (
            _parse_iso_date(data.get("start_date"))
            or (document.uploaded_at.date() if document.uploaded_at else date.today())
        )
        doc_num = data.get("document_number")
        description = (
            f"{document.file_name} ({doc_num})"
            if isinstance(doc_num, str) and doc_num.strip()
            else document.file_name
        )
        if existing_expense is not None:
            existing_expense.document_id = document.id
            existing_expense.category = category
            existing_expense.amount = cost
            existing_expense.expense_date = expense_date
            existing_expense.description = description
            data["expense_id"] = existing_expense.id
            document.extracted_data = data
        else:
            expense = Expense(
                vehicle_id=document.vehicle_id,
                service_record_id=None,
                document_id=document.id,
                category=category,
                amount=cost,
                expense_date=expense_date,
                description=description,
            )
            db.add(expense)
            db.flush()
            data["expense_id"] = expense.id
            document.extracted_data = data
    elif existing_expense is not None:
        db.delete(existing_expense)
        data.pop("expense_id", None)
        document.extracted_data = data or None


def create_metadata_only_document(
    db: Session,
    vehicle: Vehicle,
    document_type: str | None,
    metadata: dict[str, Any] | None = None,
) -> Document:
    cleaned_metadata = {
        k: v for k, v in (metadata or {}).items() if v is not None and v != ""
    }
    if not document_type and not cleaned_metadata:
        raise ValueError("Provide a file or at least one document detail")

    label = (document_type or "document").replace("_", " ").strip().title()
    doc_number = cleaned_metadata.get("document_number")
    display_name = (
        f"{label} ({doc_number})"
        if isinstance(doc_number, str) and doc_number.strip()
        else f"{label} Record"
    )
    document = Document(
        vehicle_id=vehicle.id,
        file_name=display_name[:255],
        file_path="",
        file_type="application/x-metadata",
        file_size=0,
        document_type=document_type,
        processing_status="metadata_only",
        extracted_data=cleaned_metadata or None,
    )
    db.add(document)
    db.flush()
    sync_document_expense(db, document)
    db.commit()
    db.refresh(document)
    return document


def upload_document(
    db: Session,
    vehicle: Vehicle,
    upload: UploadFile,
    document_type: str | None,
    metadata: dict[str, Any] | None = None,
) -> Document:
    validated_upload = validate_upload_file(upload)
    stored_file = save_document(
        validated_upload.content,
        validated_upload.file_type,
    )
    cleaned_metadata = {
        k: v for k, v in (metadata or {}).items() if v is not None and v != ""
    }
    document = Document(
        vehicle_id=vehicle.id,
        file_name=validated_upload.file_name,
        file_path=stored_file["file_path"],
        file_type=validated_upload.file_type,
        file_size=validated_upload.file_size,
        document_type=document_type,
        processing_status="uploaded",
        extracted_data=cleaned_metadata or None,
    )
    try:
        db.add(document)
        db.flush()
        sync_document_expense(db, document)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        try:
            delete_document_file(stored_file["file_path"])
        except (OSError, ValueError):
            logger.exception("Failed to clean up document after database failure")
        raise

    db.refresh(document)
    return document


def update_document_metadata(
    db: Session,
    document: Document,
    updates: dict[str, Any],
) -> Document:
    if "document_type" in updates:
        raw_type = updates.pop("document_type")
        document.document_type = raw_type.strip() if isinstance(raw_type, str) and raw_type.strip() else None

    data = dict(document.extracted_data) if isinstance(document.extracted_data, dict) else {}
    for key, value in updates.items():
        if isinstance(value, date):
            data[key] = value.isoformat()
        elif isinstance(value, str):
            trimmed = value.strip()
            if trimmed:
                data[key] = trimmed
            else:
                data.pop(key, None)
        elif value is None:
            data.pop(key, None)
        else:
            data[key] = value

    document.extracted_data = data or None
    if document.file_type == "application/x-metadata":
        label = (document.document_type or "document").replace("_", " ").strip().title()
        doc_number = data.get("document_number")
        document.file_name = (
            f"{label} ({doc_number})"
            if isinstance(doc_number, str) and doc_number.strip()
            else f"{label} Record"
        )[:255]
    sync_document_expense(db, document)
    db.commit()
    db.refresh(document)
    return document


_OVERVIEW_CATEGORY_ALIASES: dict[str, tuple[str, str]] = {
    "registration": ("registration", "Registration / RC"),
    "rc": ("registration", "Registration / RC"),
    "emission_certificate": ("pollution", "Pollution / PUC"),
    "emission": ("pollution", "Pollution / PUC"),
    "pollution": ("pollution", "Pollution / PUC"),
    "puc": ("pollution", "Pollution / PUC"),
    "insurance": ("insurance", "Insurance Policy"),
    "warranty": ("warranty", "Warranty"),
}


def _compute_expiry_status(has_doc: bool, expiry_raw: object) -> str:
    if not has_doc:
        return "missing"
    expiry = _parse_iso_date(expiry_raw)
    if expiry is None:
        return "uploaded"
    days_left = (expiry - date.today()).days
    if days_left < 0:
        return "expired"
    if days_left <= 30:
        return "expiring_soon"
    return "active"


def build_document_overview(vehicle: Vehicle, documents: list[Document]) -> dict[str, Any]:
    buckets: dict[str, dict[str, Any]] = {
        "registration": {"category": "registration", "label": "Registration / RC", "status": "missing", "sensitive_details": {}},
        "pollution": {"category": "pollution", "label": "Pollution / PUC", "status": "missing", "sensitive_details": {}},
        "insurance": {"category": "insurance", "label": "Insurance Policy", "status": "missing", "sensitive_details": {}},
        "warranty": {"category": "warranty", "label": "Warranty", "status": "missing", "sensitive_details": {}},
    }

    total_cost = 0.0
    for doc in documents:
        data = doc.extracted_data if isinstance(doc.extracted_data, dict) else {}
        raw_cost = data.get("cost") or data.get("total_amount")
        try:
            doc_cost = float(raw_cost) if raw_cost is not None else None
        except (TypeError, ValueError):
            doc_cost = None
        if doc_cost and doc_cost > 0:
            total_cost += doc_cost

        doc_type_key = (doc.document_type or "").strip().casefold()
        mapped = _OVERVIEW_CATEGORY_ALIASES.get(doc_type_key)
        if not mapped:
            continue
        bucket_key, label = mapped
        if buckets[bucket_key].get("document_id") is not None:
            continue  # documents are ordered newest-first; keep latest per category

        start_date = data.get("start_date") or data.get("registration_date") or data.get("invoice_date")
        expiry_date = data.get("expiry_date")
        doc_number = data.get("document_number") or data.get("invoice_number")
        issuer = data.get("issuer") or data.get("workshop_name")
        notes = data.get("notes")

        sensitive = {
            k: v
            for k, v in data.items()
            if k not in {"expense_id", "start_date", "expiry_date", "document_number", "issuer", "cost", "notes"}
            and v not in (None, "", [], {})
        }

        buckets[bucket_key] = {
            "category": bucket_key,
            "label": label,
            "status": _compute_expiry_status(True, expiry_date),
            "document_id": doc.id,
            "file_name": doc.file_name,
            "start_date": str(start_date) if start_date else None,
            "expiry_date": str(expiry_date) if expiry_date else None,
            "document_number": str(doc_number) if doc_number else None,
            "issuer": str(issuer) if issuer else None,
            "cost": doc_cost,
            "notes": str(notes) if notes else None,
            "sensitive_details": sensitive,
        }

    return {
        "vehicle": {
            "id": vehicle.id,
            "vehicle_name": vehicle.vehicle_name,
            "manufacturer": vehicle.manufacturer,
            "model": vehicle.model,
            "year": vehicle.year,
            "fuel_type": vehicle.fuel_type,
            "registration_number": vehicle.registration_number,
            "current_odometer": vehicle.current_odometer,
        },
        "registration": buckets["registration"],
        "pollution": buckets["pollution"],
        "insurance": buckets["insurance"],
        "warranty": buckets["warranty"],
        "total_documents": len(documents),
        "total_document_cost": round(total_cost, 2),
    }
