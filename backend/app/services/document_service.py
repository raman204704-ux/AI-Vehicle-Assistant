from collections.abc import Iterator
from contextlib import contextmanager
import logging
import os
import tempfile
import uuid
from pathlib import Path

import httpx
from fastapi import UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.file_validation import validate_upload_file
from app.models.document import Document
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


def upload_document(
    db: Session,
    vehicle: Vehicle,
    upload: UploadFile,
    document_type: str | None,
) -> Document:
    validated_upload = validate_upload_file(upload)
    stored_file = save_document(
        validated_upload.content,
        validated_upload.file_type,
    )
    document = Document(
        vehicle_id=vehicle.id,
        file_name=validated_upload.file_name,
        file_path=stored_file["file_path"],
        file_type=validated_upload.file_type,
        file_size=validated_upload.file_size,
        document_type=document_type,
        processing_status="uploaded",
    )
    try:
        db.add(document)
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
