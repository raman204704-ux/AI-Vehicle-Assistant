import hashlib
import json
import logging
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ai_query_cache import AIQueryCache

logger = logging.getLogger(__name__)

_MAX_MEMORY_ENTRIES = 256
_memory_lock = threading.Lock()
_memory_cache: dict[str, tuple[datetime, dict[str, Any]]] = {}

_PERSONAL_QUERY_PATTERNS = (
    r"\bmy\b",
    r"\bmine\b",
    r"\bodometer\b",
    r"\bkm done\b",
    r"\bdriven\b",
    r"\blast service\b",
    r"\bnext service\b",
    r"\bservice history\b",
    r"\bservice record\b",
    r"\breminder\b",
    r"\breminders\b",
    r"\bdocument\b",
    r"\bdocuments\b",
    r"\binsurance\b",
    r"\bpuc\b",
    r"\bwarranty\b",
    r"\bexpir",
    r"\bdue\b",
    r"\boverdue\b",
)
_PERSONAL_RE = re.compile("|".join(_PERSONAL_QUERY_PATTERNS), re.IGNORECASE)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def normalize_question(question: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", question.casefold())
    return " ".join(cleaned.split())


def is_personal_question(question: str) -> bool:
    return bool(_PERSONAL_RE.search(question))


def build_shared_cache_key(
    question: str,
    vehicle: dict[str, Any],
) -> str:
    payload = {
        "scope": "shared_v1",
        "manufacturer": (vehicle.get("manufacturer") or "").strip().casefold(),
        "model": (vehicle.get("model") or "").strip().casefold(),
        "year": vehicle.get("year"),
        "fuel_type": (vehicle.get("fuel_type") or "").strip().casefold(),
        "engine": (vehicle.get("engine") or "").strip().casefold(),
        "market": (vehicle.get("market") or "").strip().casefold(),
        "question": normalize_question(question),
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def can_use_shared_cache(
    question: str,
    assistant_instructions: str | None = None,
) -> bool:
    # Only cache general vehicle-knowledge questions in the shared cross-user cache.
    if assistant_instructions:
        return False
    return not is_personal_question(question)


def clear_memory_cache() -> None:
    with _memory_lock:
        _memory_cache.clear()


def get_cached_answer(
    db: Session,
    cache_key: str,
) -> dict[str, Any] | None:
    now = datetime.now(timezone.utc)
    with _memory_lock:
        mem_entry = _memory_cache.get(cache_key)
        if mem_entry is not None:
            expires_at, payload = mem_entry
            if expires_at > now:
                return {**payload, "cached": True, "generated_at": now}
            _memory_cache.pop(cache_key, None)

    try:
        row = (
            db.query(AIQueryCache)
            .filter(AIQueryCache.cache_key == cache_key)
            .first()
        )
        if row is None:
            return None
        expires_at = _as_utc(row.expires_at)
        if expires_at is None or expires_at <= now:
            db.delete(row)
            db.commit()
            return None
        row.hit_count = int(row.hit_count or 0) + 1
        db.commit()
        payload = {
            "question": row.question,
            "answer": row.answer,
            "sources": list(row.sources or []),
            "documents_retrieved": int(row.documents_retrieved or 0),
            "documents_indexed": int(row.documents_indexed or 0),
        }
        with _memory_lock:
            if len(_memory_cache) >= _MAX_MEMORY_ENTRIES:
                _memory_cache.pop(next(iter(_memory_cache)), None)
            _memory_cache[cache_key] = (expires_at, payload)
        return {**payload, "cached": True, "generated_at": now}
    except SQLAlchemyError:
        db.rollback()
        logger.warning("AI query cache lookup failed; falling back to live RAG")
        return None


def store_cached_answer(
    db: Session,
    cache_key: str,
    question: str,
    answer: str,
    sources: list[dict[str, Any]],
    documents_retrieved: int,
    documents_indexed: int,
) -> None:
    if not answer.strip() or not sources:
        return
    # Do not cache fallback / insufficient-evidence responses.
    lower_answer = answer.casefold()
    if (
        "couldn't verify the generated citations" in lower_answer
        or "couldn't find sufficient reliable" in lower_answer
    ):
        return

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=settings.ai_query_cache_ttl_hours)
    safe_sources = [
        {
            "source_id": str(src.get("source_id", "")),
            "title": str(src.get("title", "")),
            "url": str(src.get("url", "")),
            "source_type": str(src.get("source_type", "web")),
            "retrieved_at": (
                src["retrieved_at"].isoformat()
                if isinstance(src.get("retrieved_at"), datetime)
                else str(src.get("retrieved_at", now.isoformat()))
            ),
        }
        for src in sources
    ]
    payload = {
        "question": question,
        "answer": answer,
        "sources": safe_sources,
        "documents_retrieved": int(documents_retrieved),
        "documents_indexed": int(documents_indexed),
    }

    with _memory_lock:
        if len(_memory_cache) >= _MAX_MEMORY_ENTRIES:
            _memory_cache.pop(next(iter(_memory_cache)), None)
        _memory_cache[cache_key] = (expires_at, payload)

    try:
        existing = (
            db.query(AIQueryCache)
            .filter(AIQueryCache.cache_key == cache_key)
            .first()
        )
        if existing is not None:
            existing.question = question
            existing.answer = answer
            existing.sources = safe_sources
            existing.documents_retrieved = int(documents_retrieved)
            existing.documents_indexed = int(documents_indexed)
            existing.expires_at = expires_at
        else:
            db.add(
                AIQueryCache(
                    cache_key=cache_key,
                    question=question,
                    answer=answer,
                    sources=safe_sources,
                    documents_retrieved=int(documents_retrieved),
                    documents_indexed=int(documents_indexed),
                    expires_at=expires_at,
                )
            )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.warning("AI query cache store failed; continuing without persistence")
