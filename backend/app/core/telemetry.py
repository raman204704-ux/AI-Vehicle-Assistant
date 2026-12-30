import json
import logging
import math
import threading
import time
from collections import deque
from typing import Any

logger = logging.getLogger(__name__)

_MAX_LATENCY_SAMPLES = 500
_lock = threading.Lock()
_started_at_monotonic = time.monotonic()

_http_requests_total = 0
_http_status_classes: dict[str, int] = {"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0, "other": 0}
_http_durations_ms: deque[float] = deque(maxlen=_MAX_LATENCY_SAMPLES)
_unhandled_errors_total = 0

_rag_requests_total = 0
_rag_cache_hits = 0
_rag_cache_misses = 0
_rag_citation_fallbacks = 0
_rag_errors_total = 0
_rag_durations_ms: deque[float] = deque(maxlen=_MAX_LATENCY_SAMPLES)

_llm_calls_total = 0
_llm_errors_total = 0
_llm_prompt_tokens = 0
_llm_completion_tokens = 0
_llm_total_tokens = 0
_llm_durations_ms: deque[float] = deque(maxlen=_MAX_LATENCY_SAMPLES)
_llm_by_model: dict[str, dict[str, int]] = {}


def log_event(level: int, event: str, **fields: object) -> None:
    logger.log(
        level,
        json.dumps(
            {"event": event, **fields},
            ensure_ascii=True,
            separators=(",", ":"),
        ),
    )


def _latency_summary(samples: deque[float]) -> dict[str, float]:
    if not samples:
        return {"avg_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0}
    ordered = sorted(samples)
    count = len(ordered)
    avg_ms = sum(ordered) / count
    p50_idx = min(count - 1, max(0, math.ceil(0.50 * count) - 1))
    p95_idx = min(count - 1, max(0, math.ceil(0.95 * count) - 1))
    return {
        "avg_ms": round(avg_ms, 2),
        "p50_ms": round(ordered[p50_idx], 2),
        "p95_ms": round(ordered[p95_idx], 2),
    }


def record_http_request(status_code: int, duration_ms: float) -> None:
    global _http_requests_total
    if 200 <= status_code < 300:
        bucket = "2xx"
    elif 300 <= status_code < 400:
        bucket = "3xx"
    elif 400 <= status_code < 500:
        bucket = "4xx"
    elif 500 <= status_code < 600:
        bucket = "5xx"
    else:
        bucket = "other"
    with _lock:
        _http_requests_total += 1
        _http_status_classes[bucket] += 1
        _http_durations_ms.append(max(0.0, float(duration_ms)))


def record_unhandled_error() -> None:
    global _unhandled_errors_total
    with _lock:
        _unhandled_errors_total += 1


def record_rag_request(
    *,
    duration_ms: float,
    cached: bool,
    fallback: bool = False,
    error: bool = False,
) -> None:
    global _rag_requests_total, _rag_cache_hits, _rag_cache_misses
    global _rag_citation_fallbacks, _rag_errors_total
    safe_duration = round(max(0.0, float(duration_ms)), 2)
    with _lock:
        _rag_requests_total += 1
        if cached:
            _rag_cache_hits += 1
        else:
            _rag_cache_misses += 1
        if fallback:
            _rag_citation_fallbacks += 1
        if error:
            _rag_errors_total += 1
        _rag_durations_ms.append(safe_duration)
    log_event(
        logging.INFO,
        "rag_request_completed",
        duration_ms=safe_duration,
        cached=cached,
        fallback=fallback,
        error=error,
    )


def record_llm_usage(
    *,
    model: str,
    duration_ms: float,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    stream: bool = False,
    error: bool = False,
) -> None:
    global _llm_calls_total, _llm_errors_total
    global _llm_prompt_tokens, _llm_completion_tokens, _llm_total_tokens
    safe_duration = round(max(0.0, float(duration_ms)), 2)
    safe_prompt = max(0, int(prompt_tokens or 0))
    safe_completion = max(0, int(completion_tokens or 0))
    safe_total = max(0, int(total_tokens or (safe_prompt + safe_completion)))
    model_key = (model or "unknown").strip() or "unknown"

    with _lock:
        _llm_calls_total += 1
        if error:
            _llm_errors_total += 1
        _llm_prompt_tokens += safe_prompt
        _llm_completion_tokens += safe_completion
        _llm_total_tokens += safe_total
        _llm_durations_ms.append(safe_duration)
        entry = _llm_by_model.setdefault(
            model_key,
            {
                "calls": 0,
                "errors": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            },
        )
        entry["calls"] += 1
        if error:
            entry["errors"] += 1
        entry["prompt_tokens"] += safe_prompt
        entry["completion_tokens"] += safe_completion
        entry["total_tokens"] += safe_total

    log_event(
        logging.WARNING if error else logging.INFO,
        "llm_call_completed",
        model=model_key,
        duration_ms=safe_duration,
        prompt_tokens=safe_prompt,
        completion_tokens=safe_completion,
        total_tokens=safe_total,
        stream=stream,
        error=error,
    )


def get_observability_snapshot() -> dict[str, Any]:
    with _lock:
        cache_total = _rag_cache_hits + _rag_cache_misses
        cache_hit_rate = (
            round(_rag_cache_hits / cache_total, 4) if cache_total > 0 else 0.0
        )
        return {
            "uptime_seconds": round(max(0.0, time.monotonic() - _started_at_monotonic), 1),
            "http": {
                "requests_total": _http_requests_total,
                "status_classes": dict(_http_status_classes),
                "unhandled_errors": _unhandled_errors_total,
                "latency": _latency_summary(_http_durations_ms),
            },
            "rag": {
                "requests_total": _rag_requests_total,
                "cache_hits": _rag_cache_hits,
                "cache_misses": _rag_cache_misses,
                "cache_hit_rate": cache_hit_rate,
                "citation_fallbacks": _rag_citation_fallbacks,
                "errors": _rag_errors_total,
                "latency": _latency_summary(_rag_durations_ms),
            },
            "llm": {
                "calls_total": _llm_calls_total,
                "errors": _llm_errors_total,
                "prompt_tokens": _llm_prompt_tokens,
                "completion_tokens": _llm_completion_tokens,
                "total_tokens": _llm_total_tokens,
                "latency": _latency_summary(_llm_durations_ms),
                "by_model": {k: dict(v) for k, v in _llm_by_model.items()},
            },
        }


def reset_telemetry() -> None:
    global _http_requests_total, _unhandled_errors_total
    global _rag_requests_total, _rag_cache_hits, _rag_cache_misses
    global _rag_citation_fallbacks, _rag_errors_total
    global _llm_calls_total, _llm_errors_total
    global _llm_prompt_tokens, _llm_completion_tokens, _llm_total_tokens
    with _lock:
        _http_requests_total = 0
        for key in _http_status_classes:
            _http_status_classes[key] = 0
        _http_durations_ms.clear()
        _unhandled_errors_total = 0
        _rag_requests_total = 0
        _rag_cache_hits = 0
        _rag_cache_misses = 0
        _rag_citation_fallbacks = 0
        _rag_errors_total = 0
        _rag_durations_ms.clear()
        _llm_calls_total = 0
        _llm_errors_total = 0
        _llm_prompt_tokens = 0
        _llm_completion_tokens = 0
        _llm_total_tokens = 0
        _llm_durations_ms.clear()
        _llm_by_model.clear()
