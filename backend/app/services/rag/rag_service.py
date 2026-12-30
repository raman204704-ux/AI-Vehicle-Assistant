import json
import logging
import re
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from app.core.config import settings
from app.core.telemetry import record_rag_request
from app.services.rag.answer_generator import AnswerGenerator
from app.services.rag.chunking import TextChunker
from app.services.rag.citation_validator import (
    CITATION_VALIDATION_FALLBACK,
    normalize_citation_text,
    validate_answer_citations,
)
from app.services.rag.content_extractor import ContentExtractor
from app.services.rag.embeddings import EmbeddingService
from app.services.rag.errors import RAGProviderError
from app.services.rag.reranker import Reranker
from app.services.rag.retrieval import RetrievalService
from app.services.rag.source_filtering import (
    build_search_queries,
    build_search_query,
    host_matches_domain,
    is_excluded_non_auto_host,
    is_mismatched_era_document,
    is_public_source_url,
    official_manufacturer_domains,
    source_quality,
    vehicle_match_score,
)
from app.services.rag.vector_store import VectorStore
from app.services.rag.web_search import WebSearchService

logger = logging.getLogger(__name__)

__all__ = ["CITATION_VALIDATION_FALLBACK", "RAGService"]


class RAGService:
    def __init__(self) -> None:
        self.web_search = WebSearchService()
        self.extractor = ContentExtractor()
        self.chunker = TextChunker()
        self.embedding_service = EmbeddingService()
        self.vector_store = VectorStore()
        self.retrieval = RetrievalService(
            embedding_service=self.embedding_service,
            vector_store=self.vector_store,
        )
        self.reranker = Reranker()
        self.answer_generator = AnswerGenerator()

    _is_public_source_url = staticmethod(is_public_source_url)
    _is_excluded_non_auto_host = staticmethod(is_excluded_non_auto_host)
    _is_mismatched_era_document = staticmethod(is_mismatched_era_document)
    _normalize_citation_text = staticmethod(normalize_citation_text)
    _vehicle_match_score = staticmethod(vehicle_match_score)
    _source_quality = staticmethod(source_quality)
    _host_matches_domain = staticmethod(host_matches_domain)
    _official_manufacturer_domains = staticmethod(official_manufacturer_domains)
    _build_search_queries = staticmethod(build_search_queries)
    _build_search_query = staticmethod(build_search_query)
    _validate_answer_citations = staticmethod(validate_answer_citations)

    @staticmethod
    def _format_vehicle_description(vehicle: dict[str, Any]) -> str:
        description = ", ".join(
            part
            for part in (
                vehicle["manufacturer"],
                vehicle["model"],
                str(vehicle["year"]),
                vehicle["fuel_type"],
                (
                    f"Current odometer: {vehicle['current_odometer']} km"
                    if vehicle.get("current_odometer") is not None
                    else ""
                ),
                vehicle.get("engine") or "",
                vehicle.get("market") or "",
            )
            if part
        )
        if vehicle.get("user_records_summary"):
            return f"{description}\n\n{vehicle['user_records_summary']}"
        return description

    @staticmethod
    def _build_retrieval_query(
        retrieval_question: str,
        vehicle: dict[str, Any],
    ) -> str:
        return " ".join(
            part
            for part in (
                retrieval_question,
                vehicle["manufacturer"],
                vehicle["model"],
                str(vehicle["year"]),
                vehicle["fuel_type"],
                vehicle.get("engine") or "",
                vehicle.get("market") or "",
            )
            if part
        )

    def _score_extracted_result(
        self,
        extracted: dict[str, Any],
        manufacturer: str,
        vehicle: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        priority, source_type = source_quality(
            extracted["host"],
            manufacturer,
            extracted["title"],
            extracted["url"],
        )
        if priority == 0:
            return None
        extracted["source_priority"] = priority
        extracted["source_type"] = source_type
        extracted["vehicle_match_score"] = vehicle_match_score(
            extracted["title"],
            extracted["url"],
            extracted["content"],
            vehicle,
        )
        return extracted

    def _extract_documents(
        self,
        search_results: list[dict[str, Any]],
        manufacturer: str,
        vehicle: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        unique_results: dict[str, dict[str, Any]] = {}
        for result in search_results:
            url = result.get("url")
            if not isinstance(url, str) or not is_public_source_url(url):
                continue
            host = urlsplit(url).hostname or ""
            if is_excluded_non_auto_host(host):
                continue
            unique_results.setdefault(url, result)

        extracted_documents: list[dict[str, Any]] = []
        needs_extraction: dict[str, dict[str, Any]] = {}
        for url, result in unique_results.items():
            extracted = self.extractor.extract(result)
            if extracted is None:
                needs_extraction[url] = result
                continue
            scored = self._score_extracted_result(extracted, manufacturer, vehicle)
            if scored is not None:
                extracted_documents.append(scored)

        if needs_extraction:
            try:
                expanded = self.web_search.extract(list(needs_extraction))
            except RAGProviderError as error:
                if not extracted_documents:
                    raise
                logger.warning(
                    "Supplementary web extraction failed; continuing with %d already-extracted documents: %s",
                    len(extracted_documents),
                    error,
                )
                expanded = {}
            for url, result in needs_extraction.items():
                extracted_result = expanded.get(url)
                if extracted_result is None:
                    continue
                merged = dict(result)
                merged.update(extracted_result)
                extracted = self.extractor.extract(merged)
                if extracted is None:
                    continue
                scored = self._score_extracted_result(extracted, manufacturer, vehicle)
                if scored is not None:
                    extracted_documents.append(scored)

        era_matched = [
            doc
            for doc in extracted_documents
            if not is_mismatched_era_document(doc["title"], doc["url"], vehicle)
        ]
        if era_matched:
            extracted_documents = era_matched

        extracted_documents.sort(
            key=lambda document: (
                document.get("vehicle_match_score", 0.0),
                document["source_priority"],
                document["score"],
            ),
            reverse=True,
        )
        return extracted_documents

    def _index_documents(
        self,
        documents: list[dict[str, Any]],
        vehicle: dict[str, Any],
    ) -> int:
        indexed_count = 0
        for document in documents:
            if self.vector_store.refresh_cached_source(document, vehicle):
                continue
            chunks = self.chunker.split_text(document["content"])
            if not chunks:
                continue
            embeddings = self.embedding_service.generate_embeddings(chunks)
            indexed_count += self.vector_store.store_documents(
                chunks=chunks,
                embeddings=embeddings,
                source=document,
                vehicle=vehicle,
            )
        return indexed_count

    def _rerank_with_vehicle_score(
        self,
        reranked: list[dict[str, Any]],
        vehicle: dict[str, Any],
    ) -> list[dict[str, Any]]:
        return sorted(
            reranked,
            key=lambda item: (
                item.get("combined_score", 0.0)
                + 0.08
                * vehicle_match_score(
                    str(item.get("metadata", {}).get("source_title", "")),
                    str(item.get("metadata", {}).get("source_url", "")),
                    str(item.get("content", "")),
                    vehicle,
                )
            ),
            reverse=True,
        )

    def _build_answer_context(
        self,
        documents: list[dict[str, Any]],
    ) -> tuple[str, list[dict[str, str]]]:
        context_parts: list[str] = []
        sources: list[dict[str, str]] = []
        source_ids: dict[str, str] = {}
        source_chunk_counts: dict[str, int] = {}
        context_length = 0

        for document in documents:
            metadata = document["metadata"]
            url = metadata.get("source_url", "")
            if not url or source_chunk_counts.get(url, 0) >= 2:
                continue

            source_id = source_ids.get(url)
            is_new_source = source_id is None
            if source_id is None:
                source_id = f"S{len(source_ids) + 1}"

            excerpt = json.dumps(
                {
                    "source_id": source_id,
                    "source_type": metadata.get("source_type", "web"),
                    "title": metadata.get("source_title", "Untitled source"),
                    "url": url,
                    "untrusted_content": document["content"],
                },
                ensure_ascii=False,
            )
            if context_length + len(excerpt) > settings.rag_max_context_characters:
                if not context_parts:
                    excerpt = excerpt[: settings.rag_max_context_characters]
                else:
                    break
            if is_new_source:
                source_ids[url] = source_id
                sources.append(
                    {
                        "source_id": source_id,
                        "title": metadata.get("source_title", "Untitled source"),
                        "url": url,
                        "source_type": metadata.get("source_type", "web"),
                        "retrieved_at": metadata.get("retrieved_at", ""),
                    }
                )
            context_parts.append(excerpt)
            context_length += len(excerpt)
            source_chunk_counts[url] = source_chunk_counts.get(url, 0) + 1

        return "\n\n".join(context_parts), sources

    @staticmethod
    def _lightweight_rank(
        query: str,
        documents: list[dict[str, Any]],
        chunker: TextChunker,
        top_k: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """Rank chunked web-search documents using token overlap and source reliability without PyTorch models."""
        query_tokens = {
            token
            for token in re.findall(r"[a-z0-9]+", query.casefold())
            if len(token) > 1
        }
        retrieved_at = datetime.now(timezone.utc).isoformat()
        candidates: list[dict[str, Any]] = []

        for document in documents:
            for chunk in chunker.split_text(document["content"]):
                chunk_tokens = re.findall(r"[a-z0-9]+", chunk.casefold())
                if query_tokens and chunk_tokens:
                    overlap = sum(1 for token in query_tokens if token in chunk_tokens)
                    relevance = overlap / len(query_tokens)
                else:
                    relevance = 0.0
                priority = document.get("source_priority", 1)
                reliability = (min(max(float(priority), 1.0), 5.0) - 1.0) / 4.0
                candidates.append(
                    {
                        "content": chunk,
                        "metadata": {
                            "source_url": document["url"],
                            "source_title": document["title"],
                            "source_type": document["source_type"],
                            "source_priority": priority,
                            "retrieved_at": retrieved_at,
                        },
                        "combined_score": 0.8 * relevance + 0.2 * reliability,
                    }
                )

        candidates.sort(key=lambda item: item["combined_score"], reverse=True)
        return candidates[:top_k], len(candidates)

    def ask(
        self,
        question: str,
        vehicle: dict[str, Any],
        assistant_instructions: str | None = None,
        search_query: str | None = None,
    ) -> dict[str, Any]:
        started_at = time.perf_counter()
        try:
            retrieval_question = search_query or question
            search_queries = build_search_queries(retrieval_question, vehicle)
            search_results = self.web_search.search_many(search_queries)
            documents = self._extract_documents(
                search_results,
                vehicle["manufacturer"],
                vehicle=vehicle,
            )
            retrieval_query = self._build_retrieval_query(retrieval_question, vehicle)

            if settings.low_memory_mode:
                indexed_count = 0
                reranked, retrieved_count = self._lightweight_rank(
                    retrieval_query,
                    documents,
                    self.chunker,
                    top_k=settings.rag_result_limit,
                )
            else:
                indexed_count = self._index_documents(documents, vehicle)
                retrieved = self.retrieval.retrieve(
                    query=retrieval_query,
                    vehicle=vehicle,
                    limit=settings.rag_retrieval_limit,
                )
                retrieved_count = len(retrieved)
                reranked = self.reranker.rerank(
                    retrieval_query,
                    retrieved,
                    top_k=settings.rag_result_limit,
                )

            reranked = self._rerank_with_vehicle_score(reranked, vehicle)
            context, sources = self._build_answer_context(reranked)
            vehicle_description = self._format_vehicle_description(vehicle)
            if assistant_instructions:
                answer = self.answer_generator.generate_answer(
                    question=question,
                    context=context,
                    vehicle_context=vehicle_description,
                    assistant_instructions=assistant_instructions,
                )
            else:
                answer = self.answer_generator.generate_answer(
                    question=question,
                    context=context,
                    vehicle_context=vehicle_description,
                )
            require_citations = not bool(
                assistant_instructions or vehicle.get("user_records_summary")
            )
            answer = validate_answer_citations(
                answer,
                sources,
                require_citations=require_citations,
            )
        except Exception:
            record_rag_request(
                duration_ms=(time.perf_counter() - started_at) * 1000,
                cached=False,
                error=True,
            )
            raise

        record_rag_request(
            duration_ms=(time.perf_counter() - started_at) * 1000,
            cached=False,
            fallback=(answer == CITATION_VALIDATION_FALLBACK),
        )
        return {
            "question": question,
            "answer": answer,
            "sources": sources,
            "documents_retrieved": retrieved_count,
            "documents_indexed": indexed_count,
            "generated_at": datetime.now(timezone.utc),
        }

    def ask_stream(
        self,
        question: str,
        vehicle: dict[str, Any],
        assistant_instructions: str | None = None,
        search_query: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        started_at = time.perf_counter()
        try:
            retrieval_question = search_query or question
            yield {
                "event": "status",
                "data": {
                    "stage": "searching",
                    "message": "Searching official manuals and trusted sources...",
                },
            }
            search_queries = build_search_queries(retrieval_question, vehicle)
            search_results = self.web_search.search_many(search_queries)
            documents = self._extract_documents(
                search_results,
                vehicle["manufacturer"],
                vehicle=vehicle,
            )
            retrieval_query = self._build_retrieval_query(retrieval_question, vehicle)

            if settings.low_memory_mode:
                indexed_count = 0
                reranked, retrieved_count = self._lightweight_rank(
                    retrieval_query,
                    documents,
                    self.chunker,
                    top_k=settings.rag_result_limit,
                )
            else:
                yield {
                    "event": "status",
                    "data": {
                        "stage": "indexing",
                        "message": "Indexing and ranking matching vehicle passages...",
                    },
                }
                indexed_count = self._index_documents(documents, vehicle)
                retrieved = self.retrieval.retrieve(
                    query=retrieval_query,
                    vehicle=vehicle,
                    limit=settings.rag_retrieval_limit,
                )
                retrieved_count = len(retrieved)
                reranked = self.reranker.rerank(
                    retrieval_query,
                    retrieved,
                    top_k=settings.rag_result_limit,
                )

            reranked = self._rerank_with_vehicle_score(reranked, vehicle)
            context, sources = self._build_answer_context(reranked)
            yield {
                "event": "sources",
                "data": {
                    "sources": sources,
                    "documents_retrieved": retrieved_count,
                    "documents_indexed": indexed_count,
                    "cached": False,
                },
            }
            yield {
                "event": "status",
                "data": {
                    "stage": "generating",
                    "message": "Writing a cited answer...",
                },
            }

            vehicle_description = self._format_vehicle_description(vehicle)
            parts: list[str] = []
            for chunk in self.answer_generator.stream_answer(
                question=question,
                context=context,
                vehicle_context=vehicle_description,
                assistant_instructions=assistant_instructions,
            ):
                parts.append(chunk)
                yield {"event": "delta", "data": {"text": chunk}}

            raw_answer = "".join(parts).strip()
            require_citations = not bool(
                assistant_instructions or vehicle.get("user_records_summary")
            )
            validated_answer = validate_answer_citations(
                raw_answer,
                sources,
                require_citations=require_citations,
            )
        except Exception:
            record_rag_request(
                duration_ms=(time.perf_counter() - started_at) * 1000,
                cached=False,
                error=True,
            )
            raise

        record_rag_request(
            duration_ms=(time.perf_counter() - started_at) * 1000,
            cached=False,
            fallback=(validated_answer == CITATION_VALIDATION_FALLBACK),
        )
        yield {
            "event": "done",
            "data": {
                "question": question,
                "answer": validated_answer,
                "sources": sources,
                "documents_retrieved": retrieved_count,
                "documents_indexed": indexed_count,
                "cached": False,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            },
        }
