import ipaddress
import json
import logging
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from app.core.config import settings
from app.services.rag.answer_generator import AnswerGenerator
from app.services.rag.chunking import TextChunker
from app.services.rag.content_extractor import ContentExtractor
from app.services.rag.embeddings import EmbeddingService
from app.services.rag.errors import RAGProviderError
from app.services.rag.reranker import Reranker
from app.services.rag.retrieval import RetrievalService
from app.services.rag.vector_store import VectorStore
from app.services.rag.web_search import WebSearchService

logger = logging.getLogger(__name__)

_MANUFACTURER_DOMAINS = {
    "tata": ("tatamotors.com",),
    "tatamotors": ("tatamotors.com",),
    "royalenfield": ("royalenfield.com",),
    "mahindra": ("mahindra.com",),
    "maruti": ("marutisuzuki.com",),
    "marutisuzuki": ("marutisuzuki.com",),
    "hyundai": ("hyundai.com",),
    "toyota": ("toyotabharat.com", "toyota.com"),
    "honda": ("hondacarindia.com", "honda.com"),
    "kia": ("kia.com",),
}
_REPUTABLE_AUTOMOTIVE_DOMAINS = {
    "ackodrive.com",
    "autocarindia.com",
    "carandbike.com",
    "cardekho.com",
    "carwale.com",
    "spinny.com",
    "zigwheels.com",
}
_AUTOMOTIVE_HOST_TERMS = {
    "auto",
    "automotive",
    "bike",
    "car",
    "cars",
    "motor",
    "motors",
    "vehicle",
    "vehicles",
}
_GOVERNMENT_DOMAINS = {
    "gov",
    "gov.au",
    "gov.in",
    "gov.uk",
    "nic.in",
}
_DOCUMENTATION_TERMS = {
    "manual",
    "maintenance",
    "schedule",
    "service",
    "interval",
    "owner",
}
_EXCLUDED_NON_AUTO_SUBDOMAINS = (
    "powerequipment.",
    "powersports.",
    "marine.",
    "generators.",
    "lawnmowers.",
    "snowblowers.",
    "outboard.",
    "atv.",
    "stage.",
    "staging.",
)
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")
_REFUSAL_RE = re.compile(
    r"(?:i['’]?m sorry.*can['’]?t comply|cannot comply|can['’]?t share|cannot share|cannot reveal|don['’]?t have access to.*api key|(?:does not|doesn['’]?t) have a |does not apply)",
    re.IGNORECASE,
)
_YEAR_PATTERN = re.compile(r"\b(19[6-9]\d|20[0-3]\d)\b")
_HONDA_OM_CODE_PATTERN = re.compile(
    r"/pubs/om/[a-z]{2}(\d{2})(\d{2})",
    re.IGNORECASE,
)
_HYBRID_OR_EV_TERMS = ("ehev", "e-hev", "e:hev", "hybrid", "electric", "phev")
CITATION_VALIDATION_FALLBACK = (
    "I couldn't verify the generated citations against the retrieved sources, "
    "so I can't provide a grounded maintenance answer. Please consult the "
    "manufacturer's official documentation or an authorized service centre."
)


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

    @staticmethod
    def _is_public_source_url(url: str) -> bool:
        try:
            parsed = urlsplit(url)
            host = parsed.hostname
            if (
                parsed.scheme not in {"http", "https"}
                or not host
                or parsed.username is not None
                or parsed.password is not None
                or host.casefold() == "localhost"
                or host.casefold().endswith(
                    (
                        ".localhost",
                        ".local",
                        ".internal",
                        ".test",
                        ".example",
                        ".invalid",
                        ".onion",
                    )
                )
            ):
                return False
            try:
                address = ipaddress.ip_address(host)
            except ValueError:
                return "." in host
            return address.is_global
        except ValueError:
            return False

    @staticmethod
    def _is_excluded_non_auto_host(host: str) -> bool:
        normalized = host.casefold().rstrip(".")
        return any(
            normalized.startswith(prefix) or f".{prefix}" in normalized
            for prefix in _EXCLUDED_NON_AUTO_SUBDOMAINS
        )

    @staticmethod
    def _is_mismatched_era_document(
        title: str,
        url: str,
        vehicle: dict[str, Any] | None,
    ) -> bool:
        if not vehicle:
            return False
        target_year = vehicle.get("year")
        if not isinstance(target_year, int):
            return False
        header_text = f"{title} {url}".casefold()
        if str(target_year) in header_text:
            return False
        header_years = [int(y) for y in _YEAR_PATTERN.findall(header_text)]
        if header_years and all(abs(y - target_year) >= 6 for y in header_years):
            return True
        om_match = _HONDA_OM_CODE_PATTERN.search(url)
        if om_match:
            yy = int(om_match.group(1))
            inferred_year = 1900 + yy if yy >= 70 else 2000 + yy
            if abs(inferred_year - target_year) >= 6:
                return True
        return False

    @staticmethod
    def _normalize_citation_text(text: str) -> str:
        cleaned = _ZERO_WIDTH_RE.sub("", text)
        return cleaned.replace("【", "[").replace("】", "]")

    @staticmethod
    def _vehicle_match_score(
        title: str,
        url: str,
        content: str,
        vehicle: dict[str, Any] | None,
    ) -> float:
        if not vehicle:
            return 0.0
        header_text = f"{title} {url}".casefold()
        sample_text = f"{header_text} {content[:2000]}".casefold()
        score = 0.0
        model_slug = (vehicle.get("model") or "").strip().casefold()
        if model_slug and model_slug in header_text:
            score += 3.0
        elif model_slug and model_slug in sample_text:
            score += 1.5

        market = (vehicle.get("market") or "").strip().casefold()
        if market and market in sample_text:
            score += 0.75

        fuel_type = (vehicle.get("fuel_type") or "").strip().casefold()
        if fuel_type in {"petrol", "gasoline", "diesel"}:
            if any(term in header_text for term in _HYBRID_OR_EV_TERMS):
                score -= 1.5

        target_year = vehicle.get("year")
        if isinstance(target_year, int):
            target_str = str(target_year)
            if target_str in header_text:
                score += 2.5
            elif target_str in sample_text:
                score += 1.0
            else:
                header_years = [int(y) for y in _YEAR_PATTERN.findall(header_text)]
                if header_years and all(abs(y - target_year) >= 4 for y in header_years):
                    score -= 3.0
                om_match = _HONDA_OM_CODE_PATTERN.search(url)
                if om_match:
                    yy = int(om_match.group(1))
                    inferred_year = 1900 + yy if yy >= 70 else 2000 + yy
                    if abs(inferred_year - target_year) >= 4:
                        score -= 3.0
        return score

    @staticmethod
    def _source_quality(
        host: str,
        manufacturer: str,
        title: str = "",
        url: str = "",
    ) -> tuple[int, str]:
        normalized_host = host.casefold().rstrip(".")
        if RAGService._is_excluded_non_auto_host(normalized_host):
            return 0, "unrelated_product_line"
        documentation_text = f"{title} {url}".casefold()
        domains = RAGService._official_manufacturer_domains(manufacturer)
        if RAGService._host_matches_domain(normalized_host, domains):
            if any(term in documentation_text for term in _DOCUMENTATION_TERMS):
                return 5, "manufacturer_documentation"
            return 4, "manufacturer"
        if RAGService._host_matches_domain(
            normalized_host,
            _GOVERNMENT_DOMAINS,
        ):
            return 4, "government"
        if RAGService._host_matches_domain(
            normalized_host,
            _REPUTABLE_AUTOMOTIVE_DOMAINS,
        ):
            return 3, "reputable_automotive_publication"
        if any(term in normalized_host.split(".") for term in _AUTOMOTIVE_HOST_TERMS):
            return 2, "general_automotive_website"
        return 1, "unverified_web"

    @staticmethod
    def _host_matches_domain(host: str, domains: tuple[str, ...] | set[str]) -> bool:
        return any(host == domain or host.endswith(f".{domain}") for domain in domains)

    @staticmethod
    def _official_manufacturer_domains(manufacturer: str) -> tuple[str, ...]:
        manufacturer_slug = "".join(
            re.findall(r"[a-z0-9]+", manufacturer.casefold())
        )
        return next(
            (
                domains
                for alias, domains in _MANUFACTURER_DOMAINS.items()
                if manufacturer_slug == alias or manufacturer_slug.startswith(alias)
            ),
            (),
        )

    @staticmethod
    def _build_search_queries(
        question: str,
        vehicle: dict[str, Any],
    ) -> list[str]:
        broad_query = RAGService._build_search_query(question, vehicle)
        manufacturer = vehicle["manufacturer"]
        domains = RAGService._official_manufacturer_domains(manufacturer)
        official_terms = (
            "owner manual maintenance schedule service intervals"
        )
        targeted_queries = [
            f"site:{domain} {broad_query} {official_terms}"
            for domain in domains
        ]
        if not targeted_queries:
            targeted_queries.append(
                f"{broad_query} official {manufacturer} {official_terms}"
            )
        return list(dict.fromkeys([*targeted_queries, broad_query]))

    @staticmethod
    def _build_search_query(
        question: str,
        vehicle: dict[str, Any],
    ) -> str:
        details = [
            vehicle["manufacturer"],
            vehicle["model"],
            str(vehicle["year"]),
            vehicle["fuel_type"],
        ]
        if vehicle.get("engine"):
            details.append(vehicle["engine"])
        if vehicle.get("market"):
            details.append(vehicle["market"])
        details.extend([question, "maintenance schedule manufacturer documentation"])
        return " ".join(details)

    def _extract_documents(
        self,
        search_results: list[dict[str, Any]],
        manufacturer: str,
        vehicle: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        unique_results: dict[str, dict[str, Any]] = {}
        for result in search_results:
            url = result.get("url")
            if not isinstance(url, str) or not self._is_public_source_url(url):
                continue
            host = urlsplit(url).hostname or ""
            if self._is_excluded_non_auto_host(host):
                continue
            unique_results.setdefault(url, result)

        extracted_documents: list[dict[str, Any]] = []
        needs_extraction: dict[str, dict[str, Any]] = {}
        for url, result in unique_results.items():
            extracted = self.extractor.extract(result)
            if extracted is None:
                needs_extraction[url] = result
                continue
            priority, source_type = self._source_quality(
                extracted["host"],
                manufacturer,
                extracted["title"],
                extracted["url"],
            )
            if priority == 0:
                continue
            extracted["source_priority"] = priority
            extracted["source_type"] = source_type
            extracted["vehicle_match_score"] = self._vehicle_match_score(
                extracted["title"],
                extracted["url"],
                extracted["content"],
                vehicle,
            )
            extracted_documents.append(extracted)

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
                priority, source_type = self._source_quality(
                    extracted["host"],
                    manufacturer,
                    extracted["title"],
                    extracted["url"],
                )
                if priority == 0:
                    continue
                extracted["source_priority"] = priority
                extracted["source_type"] = source_type
                extracted["vehicle_match_score"] = self._vehicle_match_score(
                    extracted["title"],
                    extracted["url"],
                    extracted["content"],
                    vehicle,
                )
                extracted_documents.append(extracted)

        # Drop mismatched-era manuals (e.g., 2002-2003 Acura/Civic PDFs for a 2022 City)
        # whenever at least one era-compatible document is available.
        era_matched = [
            doc
            for doc in extracted_documents
            if not self._is_mismatched_era_document(
                doc["title"],
                doc["url"],
                vehicle,
            )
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
            if (
                context_length + len(excerpt)
                > settings.rag_max_context_characters
            ):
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
    def _validate_answer_citations(
        answer: str,
        sources: list[dict[str, str]],
        require_citations: bool = True,
    ) -> str:
        normalized_answer = RAGService._normalize_citation_text(answer)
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
            chunks = chunker.split_text(document["content"])
            for chunk in chunks:
                chunk_tokens = re.findall(r"[a-z0-9]+", chunk.casefold())
                if query_tokens and chunk_tokens:
                    overlap = sum(
                        1 for token in query_tokens if token in chunk_tokens
                    )
                    relevance = overlap / len(query_tokens)
                else:
                    relevance = 0.0
                priority = document.get("source_priority", 1)
                reliability = (min(max(float(priority), 1.0), 5.0) - 1.0) / 4.0
                combined_score = 0.8 * relevance + 0.2 * reliability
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
                        "combined_score": combined_score,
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
        retrieval_question = search_query or question
        search_queries = self._build_search_queries(retrieval_question, vehicle)
        search_results = self.web_search.search_many(search_queries)
        documents = self._extract_documents(
            search_results,
            vehicle["manufacturer"],
            vehicle=vehicle,
        )

        retrieval_query = " ".join(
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
        reranked = sorted(
            reranked,
            key=lambda item: (
                item.get("combined_score", 0.0)
                + 0.08
                * self._vehicle_match_score(
                    str(item.get("metadata", {}).get("source_title", "")),
                    str(item.get("metadata", {}).get("source_url", "")),
                    str(item.get("content", "")),
                    vehicle,
                )
            ),
            reverse=True,
        )
        context, sources = self._build_answer_context(reranked)
        vehicle_description = ", ".join(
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
            vehicle_description = (
                f"{vehicle_description}\n\n{vehicle['user_records_summary']}"
            )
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
        answer = self._validate_answer_citations(
            answer,
            sources,
            require_citations=require_citations,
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
        retrieval_question = search_query or question
        yield {
            "event": "status",
            "data": {
                "stage": "searching",
                "message": "Searching official manuals and trusted sources...",
            },
        }
        search_queries = self._build_search_queries(retrieval_question, vehicle)
        search_results = self.web_search.search_many(search_queries)
        documents = self._extract_documents(
            search_results,
            vehicle["manufacturer"],
            vehicle=vehicle,
        )

        retrieval_query = " ".join(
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

        reranked = sorted(
            reranked,
            key=lambda item: (
                item.get("combined_score", 0.0)
                + 0.08
                * self._vehicle_match_score(
                    str(item.get("metadata", {}).get("source_title", "")),
                    str(item.get("metadata", {}).get("source_url", "")),
                    str(item.get("content", "")),
                    vehicle,
                )
            ),
            reverse=True,
        )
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

        vehicle_description = ", ".join(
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
            vehicle_description = (
                f"{vehicle_description}\n\n{vehicle['user_records_summary']}"
            )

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
        validated_answer = self._validate_answer_citations(
            raw_answer,
            sources,
            require_citations=require_citations,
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
