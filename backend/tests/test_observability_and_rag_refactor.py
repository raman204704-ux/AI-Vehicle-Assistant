import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import settings
from app.core.dependencies import get_admin_user
from app.core.telemetry import (
    get_observability_snapshot,
    record_http_request,
    record_llm_usage,
    record_rag_request,
    record_unhandled_error,
    reset_telemetry,
)
from app.main import app
from app.services.rag.answer_generator import AnswerGenerator
from app.services.rag.citation_validator import (
    CITATION_VALIDATION_FALLBACK,
    normalize_citation_text,
    validate_answer_citations,
)
from app.services.rag.source_filtering import (
    build_search_queries,
    is_excluded_non_auto_host,
    is_mismatched_era_document,
    is_public_source_url,
    source_quality,
    vehicle_match_score,
)


class ObservabilityAndRAGRefactorTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_telemetry()

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        reset_telemetry()

    def test_telemetry_snapshot_calculates_latency_cache_rate_and_tokens(self) -> None:
        record_http_request(200, 10.0)
        record_http_request(404, 30.0)
        record_http_request(500, 100.0)
        record_unhandled_error()

        record_rag_request(duration_ms=1500.0, cached=True)
        record_rag_request(duration_ms=6000.0, cached=False, fallback=False)
        record_rag_request(duration_ms=7000.0, cached=False, fallback=True, error=True)

        record_llm_usage(
            model="openai/gpt-oss-120b",
            duration_ms=1200.0,
            prompt_tokens=100,
            completion_tokens=50,
            stream=True,
        )
        record_llm_usage(
            model="openai/gpt-oss-120b",
            duration_ms=2400.0,
            prompt_tokens=200,
            completion_tokens=80,
            total_tokens=280,
            stream=False,
            error=True,
        )

        snap = get_observability_snapshot()
        self.assertEqual(snap["http"]["requests_total"], 3)
        self.assertEqual(snap["http"]["status_classes"]["2xx"], 1)
        self.assertEqual(snap["http"]["status_classes"]["4xx"], 1)
        self.assertEqual(snap["http"]["status_classes"]["5xx"], 1)
        self.assertEqual(snap["http"]["unhandled_errors"], 1)
        self.assertEqual(snap["http"]["latency"]["p50_ms"], 30.0)

        self.assertEqual(snap["rag"]["requests_total"], 3)
        self.assertEqual(snap["rag"]["cache_hits"], 1)
        self.assertEqual(snap["rag"]["cache_misses"], 2)
        self.assertAlmostEqual(snap["rag"]["cache_hit_rate"], 0.3333, places=4)
        self.assertEqual(snap["rag"]["citation_fallbacks"], 1)
        self.assertEqual(snap["rag"]["errors"], 1)

        self.assertEqual(snap["llm"]["calls_total"], 2)
        self.assertEqual(snap["llm"]["errors"], 1)
        self.assertEqual(snap["llm"]["prompt_tokens"], 300)
        self.assertEqual(snap["llm"]["completion_tokens"], 130)
        self.assertEqual(snap["llm"]["total_tokens"], 430)
        self.assertEqual(snap["llm"]["by_model"]["openai/gpt-oss-120b"]["calls"], 2)

    def test_admin_observability_endpoint_returns_snapshot(self) -> None:
        app.dependency_overrides[get_admin_user] = lambda: SimpleNamespace(
            id=1, email="admin@example.com", is_admin=True, is_active=True
        )
        with TestClient(app) as client:
            response = client.get("/admin/observability")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("uptime_seconds", payload)
        self.assertIn("http", payload)
        self.assertIn("rag", payload)
        self.assertIn("llm", payload)

    def test_stream_answer_records_usage_chunk(self) -> None:
        chunks = [
            SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="Use 0W-20 "))],
                usage=None,
            ),
            SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="[S1]."))],
                usage=None,
            ),
            SimpleNamespace(
                choices=[],
                usage=SimpleNamespace(prompt_tokens=120, completion_tokens=20, total_tokens=140),
            ),
        ]

        class FakeGroq:
            def __init__(self, **_kwargs):
                self.chat = SimpleNamespace(
                    completions=SimpleNamespace(create=lambda **_req: iter(chunks))
                )

        with (
            patch.object(settings, "groq_api_key", SecretStr("gsk-test-key")),
            patch("app.services.rag.answer_generator.Groq", FakeGroq),
        ):
            out = "".join(
                AnswerGenerator().stream_answer(
                    question="What oil?",
                    context='{"source_id":"S1","untrusted_content":"0W-20"}',
                    vehicle_context="Honda City 2022 Petrol",
                )
            )

        self.assertEqual(out, "Use 0W-20 [S1].")
        snap = get_observability_snapshot()
        self.assertEqual(snap["llm"]["calls_total"], 1)
        self.assertEqual(snap["llm"]["prompt_tokens"], 120)
        self.assertEqual(snap["llm"]["completion_tokens"], 20)
        self.assertEqual(snap["llm"]["total_tokens"], 140)

    def test_extracted_source_filtering_and_citation_validator_modules(self) -> None:
        vehicle = {"manufacturer": "Honda", "model": "City", "year": 2022, "fuel_type": "Petrol"}
        self.assertTrue(is_public_source_url("https://www.hondacarindia.com/ownersmanual"))
        self.assertFalse(is_public_source_url("http://localhost:8000/secret"))
        self.assertTrue(is_excluded_non_auto_host("cdn.powersports.honda.com"))
        self.assertTrue(is_excluded_non_auto_host("stage.hondacarindia.com"))
        self.assertTrue(
            is_mismatched_era_document(
                "2003 Acura MDX",
                "https://techinfo.honda.com/rjanisis/pubs/om/MD0303/MD0303O00318A.pdf",
                vehicle,
            )
        )
        priority, source_type = source_quality(
            "www.hondacarindia.com",
            "Honda",
            "2022 Honda City Owner Manual",
            "https://www.hondacarindia.com/ownersmanual/city-2022.pdf",
        )
        self.assertEqual((priority, source_type), (5, "manufacturer_documentation"))
        self.assertGreater(
            vehicle_match_score("2022 Honda City Manual", "https://hondacarindia.com/city-2022", "", vehicle),
            0.0,
        )
        self.assertGreaterEqual(len(build_search_queries("oil grade", vehicle)), 2)

        sources = [{"source_id": "S1", "title": "Manual", "url": "https://www.hondacarindia.com", "source_type": "web", "retrieved_at": ""}]
        self.assertEqual(normalize_citation_text("[\u200bS1\u200b]【S1】"), "[S1][S1]")
        self.assertEqual(validate_answer_citations("Use 0W-20【S1】.", sources), "Use 0W-20[S1].")
        self.assertEqual(
            validate_answer_citations("Made up [S9].", sources),
            CITATION_VALIDATION_FALLBACK,
        )


if __name__ == "__main__":
    unittest.main()
