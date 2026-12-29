from datetime import date
import logging
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.file_validation import FileValidationError
from app.core.rate_limit import rate_limit
from app.database.connection import get_db
from app.models.document import Document
from app.models.expense import Expense
from app.models.service_record import ServiceRecord
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.document import (
    DocumentMetadataUpdate,
    DocumentOverviewResponse,
    DocumentResponse,
)
from app.services.document_service import (
    UPLOAD_DIR,
    build_document_overview,
    create_metadata_only_document,
    delete_document_file,
    is_supabase_path,
    move_document_to_trash,
    read_document_bytes,
    restore_document_from_trash,
    update_document_metadata,
    upload_document,
)
from app.services.invoice_processing_service import (
    process_document_in_background,
    should_process_invoice,
)

logger = logging.getLogger(__name__)

download_router = APIRouter(
    prefix="/documents",
    tags=["Document Management"],
)

router = APIRouter(
    prefix="/vehicles/{vehicle_id}/documents",
    tags=["Document Management"],
)


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("document_upload", limit=20, window_seconds=3600))],
)
def upload_vehicle_document(
    vehicle_id: int,
    background_tasks: BackgroundTasks,
    file: UploadFile | None = File(default=None),
    document_type: str | None = Form(default=None, max_length=50),
    start_date: date | None = Form(default=None),
    expiry_date: date | None = Form(default=None),
    document_number: str | None = Form(default=None, max_length=100),
    issuer: str | None = Form(default=None, max_length=150),
    cost: float | None = Form(default=None, ge=0),
    notes: str | None = Form(default=None, max_length=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Document:
    vehicle = (
        db.query(Vehicle)
        .filter(
            Vehicle.id == vehicle_id,
            Vehicle.user_id == current_user.id,
        )
        .first()
    )
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    if document_type is not None:
        document_type = document_type.strip() or None

    metadata = {
        "start_date": start_date.isoformat() if isinstance(start_date, date) else None,
        "expiry_date": expiry_date.isoformat() if isinstance(expiry_date, date) else None,
        "document_number": (
            document_number.strip()
            if isinstance(document_number, str) and document_number.strip()
            else None
        ),
        "issuer": (
            issuer.strip() if isinstance(issuer, str) and issuer.strip() else None
        ),
        "cost": cost if isinstance(cost, (int, float)) else None,
        "notes": notes.strip() if isinstance(notes, str) and notes.strip() else None,
    }

    is_default_file_param = type(file).__name__ == "File"
    has_file = (
        file is not None
        and not is_default_file_param
        and (
            not hasattr(file, "filename")
            or bool(file.filename and str(file.filename).strip())
        )
    )

    try:
        if has_file and file is not None:
            document = upload_document(db, vehicle, file, document_type, metadata=metadata)
            if should_process_invoice(document.document_type):
                background_tasks.add_task(
                    process_document_in_background,
                    document.id,
                )
            return document

        return create_metadata_only_document(
            db,
            vehicle,
            document_type,
            metadata=metadata,
        )
    except FileValidationError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=error.detail,
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except OSError as error:
        logger.exception("Document file storage failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not store the uploaded document",
        ) from error
    except SQLAlchemyError as error:
        logger.exception("Document metadata insertion failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save document information",
        ) from error


@router.get("", response_model=list[DocumentResponse])
def get_vehicle_documents(
    vehicle_id: int,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Document]:
    vehicle = (
        db.query(Vehicle)
        .filter(
            Vehicle.id == vehicle_id,
            Vehicle.user_id == current_user.id,
        )
        .first()
    )
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    return (
        db.query(Document)
        .filter(Document.vehicle_id == vehicle_id)
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/overview", response_model=DocumentOverviewResponse)
def get_vehicle_documents_overview(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    vehicle = (
        db.query(Vehicle)
        .filter(
            Vehicle.id == vehicle_id,
            Vehicle.user_id == current_user.id,
        )
        .first()
    )
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    documents = (
        db.query(Document)
        .filter(Document.vehicle_id == vehicle_id)
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
        .all()
    )
    return build_document_overview(vehicle, documents)


@download_router.patch("/{document_id}/metadata", response_model=DocumentResponse)
def patch_document_metadata(
    document_id: int,
    payload: DocumentMetadataUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Document:
    document = (
        db.query(Document)
        .join(Vehicle, Document.vehicle_id == Vehicle.id)
        .filter(
            Document.id == document_id,
            Vehicle.user_id == current_user.id,
        )
        .first()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")

    return update_document_metadata(
        db,
        document,
        payload.model_dump(exclude_unset=True),
    )


@download_router.get(
    "/{document_id}/download",
    response_class=FileResponse,
)
def download_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    document = (
        db.query(Document)
        .join(Vehicle, Document.vehicle_id == Vehicle.id)
        .filter(
            Document.id == document_id,
            Vehicle.user_id == current_user.id,
        )
        .first()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if not document.file_path or document.file_type == "application/x-metadata":
        raise HTTPException(
            status_code=404,
            detail="No file is attached to this document record",
        )

    download_name = Path(document.file_name.replace("\\", "/")).name
    download_name = "".join(
        character
        for character in download_name
        if character >= " " and character != "\x7f"
    ).strip()
    if not download_name:
        download_name = f"document-{document.id}"

    response_headers = {
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }

    if is_supabase_path(document.file_path):
        try:
            content = read_document_bytes(document.file_path)
        except (FileNotFoundError, ValueError) as error:
            raise HTTPException(
                status_code=404,
                detail="Document file not found",
            ) from error
        except OSError as error:
            logger.exception("Supabase document download failed")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not retrieve document from storage",
            ) from error
        return Response(
            content=content,
            media_type=document.file_type,
            headers={
                **response_headers,
                "Content-Disposition": f'attachment; filename="{download_name}"',
            },
        )

    try:
        storage_directory = UPLOAD_DIR.resolve(strict=True)
        file_path = Path(document.file_path).resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as error:
        raise HTTPException(
            status_code=404,
            detail="Document file not found",
        ) from error

    if file_path.parent != storage_directory or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found")

    return FileResponse(
        path=file_path,
        media_type=document.file_type,
        filename=download_name,
        headers=response_headers,
    )


@download_router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    document = (
        db.query(Document)
        .join(Vehicle, Document.vehicle_id == Vehicle.id)
        .filter(
            Document.id == document_id,
            Vehicle.user_id == current_user.id,
        )
        .first()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")

    is_metadata_only = (
        not document.file_path or document.file_type == "application/x-metadata"
    )
    original_path = "" if is_metadata_only else document.file_path
    trash_path: str | None = None
    if original_path:
        try:
            trash_path = move_document_to_trash(original_path)
        except (OSError, ValueError) as error:
            logger.exception("Could not prepare document for deletion")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not prepare document for deletion",
            ) from error

    try:
        # Remove any synced document expense (both FK-linked and legacy JSON-linked)
        linked_expenses = (
            db.query(Expense)
            .filter(
                Expense.document_id == document.id,
                Expense.vehicle_id == document.vehicle_id,
            )
            .all()
        )
        for expense in linked_expenses:
            db.delete(expense)

        data = document.extracted_data if isinstance(document.extracted_data, dict) else {}
        legacy_expense_id = data.get("expense_id")
        if isinstance(legacy_expense_id, int):
            legacy_expense = (
                db.query(Expense)
                .filter(
                    Expense.id == legacy_expense_id,
                    Expense.vehicle_id == document.vehicle_id,
                )
                .first()
            )
            if legacy_expense is not None and legacy_expense not in linked_expenses:
                db.delete(legacy_expense)

        # Detach any service record linked to this source document
        (
            db.query(ServiceRecord)
            .filter(ServiceRecord.source_document_id == document.id)
            .update({"source_document_id": None}, synchronize_session=False)
        )

        db.delete(document)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        if trash_path is not None:
            try:
                restore_document_from_trash(trash_path, original_path)
            except (OSError, ValueError):
                logger.exception(
                    "Could not restore document after database failure"
                )
        logger.exception("Document database deletion failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete document",
        ) from error

    if trash_path is not None:
        try:
            delete_document_file(trash_path)
        except (OSError, ValueError):
            logger.exception(
                "Document record deleted, but temporary file cleanup failed"
            )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
