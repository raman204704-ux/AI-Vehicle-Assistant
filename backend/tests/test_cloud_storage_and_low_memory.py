import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pymupdf
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.connection import Base
from app.models import Document, Expense, MaintenanceReminder, User, Vehicle
from app.schemas.service_history import ServiceRecordCreate, ServiceRecordUpdate
from app.services import document_service
from app.services.alert_service import (
    dispatch_all_due_alerts,
    send_email_alert,
    send_whatsapp_alert,
)
from app.services.invoice_ocr_service import InvoiceOCRError, extract_image_ocr
from app.services.invoice_text_extractor import (
    InvoiceExtractionError,
    extract_pdf_text,
)
from app.services.rag.rag_service import RAGService
from app.services.rag.vehicle_context import build_vehicle_context
from app.services.service_history_service import (
    create_service_record,
    update_service_record,
)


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

    def test_extract_pdf_text_allows_external_temp_file_only_when_enabled(self) -> None:
        pdf_doc = pymupdf.open()
        page = pdf_doc.new_page()
        page.insert_text((50, 50), "Vehicle Maintenance Invoice 2026 Toyota Corolla Oil Change 2400.00")
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(pdf_doc.tobytes())
            tmp_path = Path(tmp.name)
        try:
            with self.assertRaises(InvoiceExtractionError):
                extract_pdf_text(tmp_path)
            result = extract_pdf_text(tmp_path, allow_external_path=True)
            self.assertEqual(result["total_pages"], 1)
            self.assertIn("Toyota Corolla", result["full_text"])
        finally:
            tmp_path.unlink(missing_ok=True)


class ServiceAndDocumentExpenseOverviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        user = User(email="test@example.com", hashed_password="hash")
        self.db.add(user)
        self.db.flush()
        self.vehicle = Vehicle(
            user_id=user.id,
            vehicle_name="Corolla",
            manufacturer="Toyota",
            model="Corolla",
            year=2021,
            fuel_type="petrol",
            registration_number="DL01AB1234",
            current_odometer=30000,
        )
        self.db.add(self.vehicle)
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_manual_service_record_syncs_expense(self) -> None:
        res = create_service_record(
            self.db,
            self.vehicle.id,
            ServiceRecordCreate(
                service_date=date(2026, 11, 1),
                odometer_reading=30000,
                service_type="1st Service",
                description="First periodic service",
                total_cost=3500.0,
            ),
        )
        record = res["record"]
        expenses = self.db.query(Expense).filter(Expense.service_record_id == record.id).all()
        self.assertEqual(len(expenses), 1)
        self.assertEqual(expenses[0].amount, 3500.0)
        self.assertEqual(expenses[0].category, "1st Service")

        update_service_record(
            self.db,
            record,
            ServiceRecordUpdate(total_cost=4200.0),
        )
        self.db.refresh(expenses[0])
        self.assertEqual(expenses[0].amount, 4200.0)

    def test_document_overview_and_cost_sync(self) -> None:
        today = date.today()
        ins_doc = Document(
            vehicle_id=self.vehicle.id,
            file_name="insurance.pdf",
            file_path="private/insurance.pdf",
            file_type="application/pdf",
            document_type="insurance",
            extracted_data={
                "start_date": (today - timedelta(days=30)).isoformat(),
                "expiry_date": (today + timedelta(days=200)).isoformat(),
                "document_number": "POL-9988",
                "issuer": "HDFC ERGO",
                "cost": 12500.0,
            },
        )
        puc_doc = Document(
            vehicle_id=self.vehicle.id,
            file_name="puc.pdf",
            file_path="private/puc.pdf",
            file_type="application/pdf",
            document_type="emission_certificate",
            extracted_data={
                "start_date": (today - timedelta(days=200)).isoformat(),
                "expiry_date": (today - timedelta(days=5)).isoformat(),
                "document_number": "PUC-4411",
                "cost": 150.0,
            },
        )
        self.db.add_all([ins_doc, puc_doc])
        self.db.flush()
        document_service.sync_document_expense(self.db, ins_doc)
        document_service.sync_document_expense(self.db, puc_doc)
        self.db.commit()

        overview = document_service.build_document_overview(
            self.vehicle, [ins_doc, puc_doc]
        )
        self.assertEqual(overview["insurance"]["status"], "active")
        self.assertEqual(overview["insurance"]["document_number"], "POL-9988")
        self.assertEqual(overview["pollution"]["status"], "expired")
        self.assertEqual(overview["registration"]["status"], "missing")
        self.assertEqual(overview["total_document_cost"], 12650.0)
        self.assertEqual(self.db.query(Expense).count(), 2)

    def test_build_vehicle_context_includes_odometer_services_reminders_and_docs(self) -> None:
        create_service_record(
            self.db,
            self.vehicle.id,
            ServiceRecordCreate(
                service_date=date(2026, 11, 1),
                odometer_reading=29500,
                service_type="1st Service",
                description="Oil and filter",
                total_cost=2500.0,
            ),
        )
        self.db.add(
            MaintenanceReminder(
                user_id=self.vehicle.user_id,
                vehicle_id=self.vehicle.id,
                title="40,000 km Major Service",
                category="general_service",
                due_odometer=40000,
                status="active",
            )
        )
        self.db.add(
            Document(
                vehicle_id=self.vehicle.id,
                file_name="puc.pdf",
                file_path="",
                file_type="application/x-metadata",
                document_type="emission_certificate",
                processing_status="metadata_only",
                extracted_data={"expiry_date": (date.today() + timedelta(days=90)).isoformat()},
            )
        )
        self.db.commit()

        ctx = build_vehicle_context(self.db, self.vehicle)
        self.assertEqual(ctx["current_odometer"], 30000)
        self.assertIn("1st Service at 29,500 km [500 km ago", ctx["user_records_summary"])
        self.assertIn("40,000 km Major Service", ctx["user_records_summary"])
        self.assertIn("Pollution / PUC", ctx["user_records_summary"])


class LowMemoryCloudOCRTests(unittest.TestCase):
    def test_low_memory_ocr_uses_gemini_or_ocr_space_without_paddleocr(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp.write(b"\x89PNG\r\n\x1a\nfake")
            tmp_path = Path(tmp.name)

        try:
            with (
                patch.object(settings, "low_memory_mode", True),
                patch.object(settings, "gemini_api_key", None),
                patch.object(settings, "ocr_space_api_key", None),
            ):
                with self.assertRaises(InvoiceOCRError):
                    extract_image_ocr(tmp_path)

            gemini_resp = SimpleNamespace(
                raise_for_status=lambda: None,
                json=lambda: {
                    "candidates": [
                        {"content": {"parts": [{"text": "INVOICE TOTAL 2500"}]}}
                    ]
                },
            )
            with (
                patch.object(settings, "low_memory_mode", True),
                patch.object(settings, "gemini_api_key", SecretStr("gem-key")),
                patch("app.services.invoice_ocr_service.httpx.post", return_value=gemini_resp),
            ):
                res = extract_image_ocr(tmp_path)
                self.assertEqual(res["text"], "INVOICE TOTAL 2500")

            ocr_space_resp = SimpleNamespace(
                raise_for_status=lambda: None,
                json=lambda: {
                    "IsErroredOnProcessing": False,
                    "ParsedResults": [{"ParsedText": "OIL CHANGE 1800"}],
                },
            )
            with (
                patch.object(settings, "low_memory_mode", True),
                patch.object(settings, "gemini_api_key", None),
                patch.object(settings, "ocr_space_api_key", SecretStr("ocr-key")),
                patch("app.services.invoice_ocr_service.httpx.post", return_value=ocr_space_resp),
            ):
                res = extract_image_ocr(tmp_path)
                self.assertEqual(res["text"], "OIL CHANGE 1800")
        finally:
            tmp_path.unlink(missing_ok=True)


class EmailAndWhatsAppAlertTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.user = User(
            email="alerts@example.com",
            phone_number="+919876543210",
            hashed_password="hash",
        )
        self.db.add(self.user)
        self.db.flush()
        self.vehicle = Vehicle(
            user_id=self.user.id,
            vehicle_name="Alert Bike",
            manufacturer="Royal Enfield",
            model="Classic 350",
            year=2024,
            fuel_type="petrol",
            registration_number="DL04AL9999",
            current_odometer=6000,
        )
        self.db.add(self.vehicle)
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_send_email_and_whatsapp_alerts(self) -> None:
        fake_resp = SimpleNamespace(raise_for_status=lambda: None)
        with (
            patch.object(settings, "resend_api_key", SecretStr("re_test")),
            patch.object(settings, "twilio_account_sid", "AC123"),
            patch.object(settings, "twilio_auth_token", SecretStr("tok")),
            patch.object(settings, "twilio_whatsapp_from", "whatsapp:+14155238886"),
            patch("app.services.alert_service.httpx.post", return_value=fake_resp) as post_mock,
        ):
            self.assertTrue(send_email_alert("alerts@example.com", "Test", "Body"))
            self.assertTrue(send_whatsapp_alert("+919876543210", "Hello"))
            self.assertEqual(post_mock.call_count, 2)

    def test_dispatch_all_due_alerts_sends_reminder_and_doc_expiry_deduplicated(self) -> None:
        today = date.today()
        self.db.add(
            MaintenanceReminder(
                user_id=self.user.id,
                vehicle_id=self.vehicle.id,
                title="Chain Clean",
                category="chain",
                due_odometer=6100,
                status="active",
                is_enabled=True,
            )
        )
        self.db.add(
            Document(
                vehicle_id=self.vehicle.id,
                file_name="ins.pdf",
                file_path="",
                file_type="application/x-metadata",
                document_type="insurance",
                processing_status="metadata_only",
                extracted_data={
                    "expiry_date": (today + timedelta(days=10)).isoformat(),
                    "document_number": "POL-EXP-1",
                },
            )
        )
        self.db.commit()

        fake_resp = SimpleNamespace(raise_for_status=lambda: None)
        with (
            patch.object(settings, "resend_api_key", SecretStr("re_test")),
            patch.object(settings, "twilio_account_sid", "AC123"),
            patch.object(settings, "twilio_auth_token", SecretStr("tok")),
            patch.object(settings, "twilio_whatsapp_from", "whatsapp:+14155238886"),
            patch("app.services.alert_service.httpx.post", return_value=fake_resp),
        ):
            first = dispatch_all_due_alerts(self.db, today=today)
            self.assertEqual(first["notifications_created"], 1)
            self.assertEqual(first["document_alerts"], 1)
            self.assertEqual(first["emails_sent"], 2)
            self.assertEqual(first["whatsapps_sent"], 2)

            second = dispatch_all_due_alerts(self.db, today=today)
            self.assertEqual(second["notifications_created"], 0)
            self.assertEqual(second["document_alerts"], 0)
