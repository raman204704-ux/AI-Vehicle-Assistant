import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from pydantic import SecretStr

from app.core.config import settings
from app.services import document_service
from app.services.rag.rag_service import RAGService


class LowMemoryRAGTests(unittest.TestCase):
    def test_low_memory_mode_skips_embeddings_vector_store_and_reranker(self) -> None:
        service = RAGService()
        service.web_search = MagicMock()
        service.web_search.search_many.return_value = [
            {
                "title": "Toyota Corolla Owner Maintenance",
                "url": "https://www.toyota.com/corolla-maintenance",
                "content": (
                    "Toyota Corolla 2020 engine oil change interval is 10000 miles "
                    "or 12 months with synthetic 0W-20 oil. " * 6
                ),
                "score": 0.95,
            }
        ]
        service.embedding_service = MagicMock()
        service.embedding_service.generate_embeddings.side_effect = AssertionError(
            "Embedding model must not be called in low_memory_mode"
        )
        service.vector_store = MagicMock()
        service.reranker = MagicMock()
        service.reranker.rerank.side_effect = AssertionError(
            "CrossEncoder reranker must not be called in low_memory_mode"
        )
        service.answer_generator = MagicMock()
        service.answer_generator.generate_answer.return_value = (
            "Change engine oil every 10,000 miles or 12 months [S1]."
        )

        vehicle = {
            "id": 1,
            "manufacturer": "Toyota",
            "model": "Corolla",
            "year": 2020,
            "fuel_type": "petrol",
        }

        with patch.object(settings, "low_memory_mode", True):
            result = service.ask("What is the oil change interval?", vehicle)

        self.assertEqual(result["documents_indexed"], 0)
        self.assertGreater(result["documents_retrieved"], 0)
        self.assertIn("[S1]", result["answer"])
        self.assertEqual(len(result["sources"]), 1)


class SupabaseStorageTests(unittest.TestCase):
    def test_save_read_open_and_delete_supabase_document(self) -> None:
        fake_post_resp = SimpleNamespace(raise_for_status=lambda: None)
        fake_get_resp = SimpleNamespace(
            status_code=200,
            content=b"%PDF-1.4 sample",
            raise_for_status=lambda: None,
        )
        fake_del_resp = SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
        )

        with (
            patch.object(settings, "supabase_url", "https://proj.supabase.co"),
            patch.object(
                settings,
                "supabase_service_role_key",
                SecretStr("service-role-key"),
            ),
            patch.object(settings, "supabase_storage_bucket", "documents"),
            patch("app.services.document_service.httpx.post", return_value=fake_post_resp) as post_mock,
            patch("app.services.document_service.httpx.get", return_value=fake_get_resp) as get_mock,
            patch("app.services.document_service.httpx.delete", return_value=fake_del_resp) as del_mock,
        ):
            saved = document_service.save_document(b"%PDF-1.4 sample", "application/pdf")
            self.assertTrue(saved["file_path"].startswith("supabase://documents/"))
            self.assertTrue(saved["file_name"].endswith(".pdf"))
            post_mock.assert_called_once()

            data = document_service.read_document_bytes(saved["file_path"])
            self.assertEqual(data, b"%PDF-1.4 sample")
            get_mock.assert_called_once()

            with document_service.open_local_document_path(saved["file_path"]) as local_path:
                self.assertTrue(local_path.exists())
                self.assertEqual(local_path.read_bytes(), b"%PDF-1.4 sample")
            self.assertFalse(local_path.exists())

            document_service.delete_document_file(saved["file_path"])
            del_mock.assert_called_once()

    def test_rejects_supabase_path_traversal(self) -> None:
        with self.assertRaises(ValueError):
            document_service._parse_supabase_path("supabase://documents/../secret.pdf")
