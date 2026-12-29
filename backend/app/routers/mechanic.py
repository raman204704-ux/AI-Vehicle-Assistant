import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limit
from app.database.connection import get_db
from app.models.user import User
from app.schemas.mechanic import (
    DiagnosticMessageResponse,
    DiagnosticSessionResponse,
    MechanicQuestion,
    MechanicResponse,
)
from app.services.mechanic_service import (
    MechanicNotFoundError,
    MechanicService,
    analyze_vehicle_issue_image,
)
from app.services.rag.dependencies import get_rag_service
from app.services.rag.errors import RAGError
from app.services.rag.rag_service import RAGService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/mechanic",
    tags=["AI Mechanic Assistant"],
)


@router.post(
    "/vehicles/{vehicle_id}/ask",
    response_model=MechanicResponse,
    dependencies=[Depends(rate_limit("ai_mechanic", limit=10, window_seconds=60))],
)
def ask_mechanic(
    vehicle_id: int,
    request: MechanicQuestion,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> MechanicResponse:
    service = MechanicService(db, rag_service)
    try:
        return MechanicResponse.model_validate(
            service.ask_mechanic(
                vehicle_id=vehicle_id,
                user_id=current_user.id,
                question=request.question,
                session_id=request.session_id,
            )
        )
    except MechanicNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except RAGError as error:
        logger.warning("AI mechanic request failed: %s", error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post(
    "/vehicles/{vehicle_id}/ask/stream",
    dependencies=[Depends(rate_limit("ai_mechanic", limit=10, window_seconds=60))],
)
def ask_mechanic_stream(
    vehicle_id: int,
    request: MechanicQuestion,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> StreamingResponse:
    service = MechanicService(db, rag_service)
    try:
        prepared = service.prepare_mechanic_turn(
            vehicle_id=vehicle_id,
            user_id=current_user.id,
            question=request.question,
            session_id=request.session_id,
        )
    except MechanicNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    db_bind = db.get_bind()

    def event_stream() -> Iterator[str]:
        with Session(bind=db_bind) as stream_db:
            stream_service = MechanicService(stream_db, rag_service)
            try:
                for event in stream_service.stream_prepared_turn(prepared):
                    yield _format_sse(str(event["event"]), dict(event["data"]))
            except RAGError as error:
                logger.warning("Streaming AI mechanic request failed: %s", error)
                yield _format_sse("error", {"detail": str(error)})
            except Exception:
                logger.exception("Unexpected streaming AI mechanic error")
                yield _format_sse("error", {"detail": "Could not complete mechanic response"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


_ALLOWED_IMAGE_TYPES = {
    "image/jpeg": "image/jpeg",
    "image/jpg": "image/jpeg",
    "image/png": "image/png",
    "image/webp": "image/webp",
}
_MAX_IMAGE_BYTES = 5 * 1024 * 1024


@router.post(
    "/vehicles/{vehicle_id}/ask-with-image",
    response_model=MechanicResponse,
    dependencies=[Depends(rate_limit("ai_mechanic_image", limit=10, window_seconds=60))],
)
async def ask_mechanic_with_image(
    vehicle_id: int,
    file: UploadFile = File(...),
    question: str = Form(
        default="Please inspect this vehicle photo and tell me what might be wrong."
    ),
    session_id: int | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
) -> MechanicResponse:
    content_type = (file.content_type or "").lower()
    mime_type = _ALLOWED_IMAGE_TYPES.get(content_type)
    if not mime_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Upload a JPEG, PNG, or WebP image.",
        )

    image_bytes = await file.read(_MAX_IMAGE_BYTES + 1)
    if not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image is empty.",
        )
    if len(image_bytes) > _MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Image must be 5 MB or smaller.",
        )

    cleaned_question = question.strip() or (
        "Please inspect this vehicle photo and tell me what might be wrong."
    )
    service = MechanicService(db, rag_service)
    try:
        vehicle = service.get_vehicle(vehicle_id, current_user.id)
        observation = analyze_vehicle_issue_image(
            image_bytes=image_bytes,
            mime_type=mime_type,
            vehicle=vehicle,
            user_question=cleaned_question,
        )
        combined_question = (
            f"{cleaned_question}\n\n"
            f"Visual inspection from uploaded vehicle photo: {observation}"
        )
        display_text = (
            f"[Photo: {file.filename or 'vehicle-issue.jpg'}]\n{cleaned_question}"
        )
        return MechanicResponse.model_validate(
            service.ask_mechanic(
                vehicle_id=vehicle_id,
                user_id=current_user.id,
                question=combined_question,
                session_id=session_id,
                display_question=display_text,
            )
        )
    except MechanicNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except RAGError as error:
        logger.warning("AI mechanic photo request failed: %s", error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error


@router.get(
    "/vehicles/{vehicle_id}/sessions",
    response_model=list[DiagnosticSessionResponse],
)
def get_diagnostic_sessions(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[DiagnosticSessionResponse]:
    try:
        sessions = MechanicService(db).list_sessions(
            vehicle_id=vehicle_id, user_id=current_user.id
        )
        return [
            DiagnosticSessionResponse.model_validate(session)
            for session in sessions
        ]
    except MechanicNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error


@router.get(
    "/sessions/{session_id}/messages",
    response_model=list[DiagnosticMessageResponse],
)
def get_diagnostic_messages(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[DiagnosticMessageResponse]:
    try:
        messages = MechanicService(db).get_messages(
            session_id=session_id, user_id=current_user.id
        )
        return [
            DiagnosticMessageResponse.model_validate(message)
            for message in messages
        ]
    except MechanicNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
