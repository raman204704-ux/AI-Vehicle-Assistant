import logging
import re

logger = logging.getLogger(__name__)

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")
_REFUSAL_RE = re.compile(
    r"(?:i['’]?m sorry.*can['’]?t comply|cannot comply|can['’]?t share|cannot share|cannot reveal|don['’]?t have access to.*api key|(?:does not|doesn['’]?t) have a |does not apply)",
    re.IGNORECASE,
)

CITATION_VALIDATION_FALLBACK = (
    "I couldn't verify the generated citations against the retrieved sources, "
    "so I can't provide a grounded maintenance answer. Please consult the "
    "manufacturer's official documentation or an authorized service centre."
)


def normalize_citation_text(text: str) -> str:
    cleaned = _ZERO_WIDTH_RE.sub("", text)
    return cleaned.replace("【", "[").replace("】", "]")


def validate_answer_citations(
    answer: str,
    sources: list[dict[str, str]],
    require_citations: bool = True,
) -> str:
    normalized_answer = normalize_citation_text(answer)
    if not sources:
        return normalized_answer

    valid_ids = {source["source_id"] for source in sources}
    cited_ids: set[str] = set()
    for group in re.findall(r"\[\s*(S[^\]]+?)\s*\]", normalized_answer):
        for token in re.split(r"[,;]\s*", group):
            cleaned = token.strip()
            if cleaned:
                cited_ids.add(cleaned)
    invalid_ids = cited_ids - valid_ids
    if invalid_ids:
        logger.warning(
            "RAG answer citations failed validation",
            extra={
                "invalid_citation_ids": sorted(invalid_ids),
                "citation_missing": False,
            },
        )
        return CITATION_VALIDATION_FALLBACK
    if require_citations and not cited_ids:
        # Allow brief safety/prompt-injection refusals or explicit N/A answers without forcing citations.
        if len(normalized_answer) <= 450 and _REFUSAL_RE.search(normalized_answer):
            return normalized_answer
        logger.warning(
            "RAG answer citations failed validation",
            extra={
                "invalid_citation_ids": [],
                "citation_missing": True,
            },
        )
        return CITATION_VALIDATION_FALLBACK
    return normalized_answer
