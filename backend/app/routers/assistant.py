import json
import logging
from collections.abc import Iterator
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limit
from app.core.telemetry import record_rag_request
from app.database.connection import get_db
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.assistant import AssistantResponse, VehicleQuestion
from app.services.rag.dependencies import get_rag_service
from app.services.rag.errors import RAGError
from app.services.rag.query_cache import (
    build_shared_cache_key,
    can_use_shared_cache,
    get_cached_answer,
    store_cached_answer,
)
from app.services.rag.rag_service import RAGService
from app.services.rag.vehicle_context import build_vehicle_context

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/assistant",
    tags=["AI Vehicle Assistant"],
)


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _strip_private_vehicle_fields(vehicle_context: dict) -> dict:
    # Remove user-specific odometer/records before generating a shared cacheable answer.
    return {
        **vehicle_context,
        "current_odometer": None,
        "user_records_summary": "",
    }


def _stream_headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-cache, no-transform",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }


@router.post(
    "/vehicles/{vehicle_id}/ask",
    response_model=AssistantResponse,
    dependencies=[Depends(rate_limit("ai_assistant", limit=10, window_seconds=60))],
)
def ask_vehicle_question(
    vehicle_id: int,
    request: VehicleQuestion,
    service: RAGService = Depends(get_rag_service),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssistantResponse:
    vehicle = (
        db.query(Vehicle)
        .filter(
            Vehicle.id == vehicle_id,
            Vehicle.user_id == current_user.id,
        )
        .first()
    )
    if vehicle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vehicle not found",
        )

    vehicle_context = build_vehicle_context(
        db,
        vehicle,
        engine=request.engine,
        market=request.market,
    )
    use_cache = can_use_shared_cache(request.question)
    cache_key = (
        build_shared_cache_key(request.question, vehicle_context)
        if use_cache
        else None
    )
    if cache_key is not None:
        cached = get_cached_answer(db, cache_key)
        if cached is not None:
            record_rag_request(duration_ms=0.0, cached=True)
            return AssistantResponse.model_validate(
                {**cached, "question": request.question, "cached": True}
            )

    prompt_context = (
        _strip_private_vehicle_fields(vehicle_context)
        if use_cache
        else vehicle_context
    )

    try:
        result = service.ask(request.question, prompt_context)
    except RAGError as error:
        logger.warning("Vehicle maintenance assistant request failed: %s", error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error

    if cache_key is not None and isinstance(result, dict):
        store_cached_answer(
            db,
            cache_key=cache_key,
            question=request.question,
            answer=str(result.get("answer", "")),
            sources=list(result.get("sources") or []),
            documents_retrieved=int(result.get("documents_retrieved") or 0),
            documents_indexed=int(result.get("documents_indexed") or 0),
        )

    return AssistantResponse.model_validate(result)


@router.post(
    "/vehicles/{vehicle_id}/ask/stream",
    dependencies=[Depends(rate_limit("ai_assistant", limit=10, window_seconds=60))],
)
def ask_vehicle_question_stream(
    vehicle_id: int,
    request: VehicleQuestion,
    service: RAGService = Depends(get_rag_service),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    vehicle = (
        db.query(Vehicle)
        .filter(
            Vehicle.id == vehicle_id,
            Vehicle.user_id == current_user.id,
        )
        .first()
    )
    if vehicle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vehicle not found",
        )

    vehicle_context = build_vehicle_context(
        db,
        vehicle,
        engine=request.engine,
        market=request.market,
    )
    use_cache = can_use_shared_cache(request.question)
    cache_key = (
        build_shared_cache_key(request.question, vehicle_context)
        if use_cache
        else None
    )
    prompt_context = (
        _strip_private_vehicle_fields(vehicle_context)
        if use_cache
        else vehicle_context
    )
    db_bind = db.get_bind()

    def event_stream() -> Iterator[str]:
        with Session(bind=db_bind) as stream_db:
            try:
                if cache_key is not None:
                    yield _format_sse(
                        "status",
                        {"stage": "cache_check", "message": "Checking instant answer cache..."},
                    )
                    cached = get_cached_answer(stream_db, cache_key)
                    if cached is not None:
                        record_rag_request(duration_ms=0.0, cached=True)
                        generated_at = cached.get("generated_at") or datetime.now(timezone.utc)
                        yield _format_sse(
                            "sources",
                            {
                                "sources": cached["sources"],
                                "documents_retrieved": cached["documents_retrieved"],
                                "documents_indexed": cached["documents_indexed"],
                                "cached": True,
                            },
                        )
                        yield _format_sse(
                            "done",
                            {
                                "question": request.question,
                                "answer": cached["answer"],
                                "sources": cached["sources"],
                                "documents_retrieved": cached["documents_retrieved"],
                                "documents_indexed": cached["documents_indexed"],
                                "cached": True,
                                "generated_at": (
                                    generated_at.isoformat()
                                    if isinstance(generated_at, datetime)
                                    else str(generated_at)
                                ),
                            },
                        )
                        return

                final_payload: dict | None = None
                for event in service.ask_stream(request.question, prompt_context):
                    event_name = str(event["event"])
                    event_data = dict(event["data"])
                    if event_name == "done":
                        final_payload = event_data
                    yield _format_sse(event_name, event_data)

                if cache_key is not None and final_payload is not None:
                    store_cached_answer(
                        stream_db,
                        cache_key=cache_key,
                        question=request.question,
                        answer=str(final_payload.get("answer", "")),
                        sources=list(final_payload.get("sources") or []),
                        documents_retrieved=int(final_payload.get("documents_retrieved") or 0),
                        documents_indexed=int(final_payload.get("documents_indexed") or 0),
                    )
            except RAGError as error:
                logger.warning("Streaming assistant request failed: %s", error)
                yield _format_sse("error", {"detail": str(error)})
            except Exception:
                logger.exception("Unexpected error in streaming assistant request")
                yield _format_sse("error", {"detail": "Could not complete streaming answer"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers=_stream_headers(),
    )
