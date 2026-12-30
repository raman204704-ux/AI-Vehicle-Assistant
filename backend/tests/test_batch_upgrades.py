import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.rate_limit import reset_in_memory_limits
from app.core.security import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME
from app.database.connection import Base, get_db
from app.main import app
from app.models import Document, Expense, RefreshToken, ServiceRecord, User, Vehicle
from app.services.rag.rag_service import RAGService


class BatchUpgradeTests(unittest.TestCase):
    def setUp(self):
        reset_in_memory_limits()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)

        def override_get_db():
            db = Session(self.engine)
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        reset_in_memory_limits()

    def _register_and_login(self, email: str, password: str = "StrongPass123!") -> dict:
        r = self.client.post("/auth/register", json={"email": email, "password": password})
        self.assertEqual(r.status_code, 201, r.text)
        r = self.client.post("/auth/login", data={"username": email, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_document_delete_removes_synced_and_legacy_expense_and_detaches_service(self):
        self._register_and_login("docowner@example.com")

        v = self.client.post(
            "/vehicles/",
            json={
                "vehicle_name": "City",
                "manufacturer": "Honda",
                "model": "City",
                "year": 2022,
                "fuel_type": "Petrol",
                "registration_number": "PB10DOC111",
                "current_odometer": 15000,
            },
        )
        self.assertEqual(v.status_code, 201)
        vid = v.json()["id"]

        # Create metadata-only doc with cost -> creates linked expense
        doc_resp = self.client.post(
            f"/vehicles/{vid}/documents",
            data={
                "document_type": "insurance",
                "start_date": "2026-01-01",
                "expiry_date": "2027-01-10",
                "document_number": "INS-100",
                "cost": "12000",
            },
        )
        self.assertEqual(doc_resp.status_code, 201)
        doc_id = doc_resp.json()["id"]

        summary = self.client.get(f"/analytics/vehicles/{vid}/summary").json()
        self.assertEqual(summary["total_expenses"], 12000.0)
        self.assertEqual(summary["total_transactions"], 1)

        # Delete document -> synced expense must be removed
        del_resp = self.client.delete(f"/documents/{doc_id}")
        self.assertEqual(del_resp.status_code, 204)

        summary_after = self.client.get(f"/analytics/vehicles/{vid}/summary").json()
        self.assertEqual(summary_after["total_expenses"], 0.0)
        self.assertEqual(summary_after["total_transactions"], 0)

        # Also test legacy expense linked only via extracted_data["expense_id"] + attached service record
        with Session(self.engine) as db:
            legacy_exp = Expense(
                vehicle_id=vid,
                document_id=None,
                category="Warranty",
                amount=5000.0,
                expense_date=date(2026, 2, 1),
            )
            db.add(legacy_exp)
            db.flush()
            legacy_doc = Document(
                vehicle_id=vid,
                file_name="Warranty Record",
                file_path="",
                file_type="application/x-metadata",
                file_size=0,
                document_type="warranty",
                processing_status="metadata_only",
                extracted_data={"cost": 5000, "expense_id": legacy_exp.id},
            )
            db.add(legacy_doc)
            db.flush()
            sr = ServiceRecord(
                vehicle_id=vid,
                source_document_id=legacy_doc.id,
                service_date=date(2026, 2, 1),
                odometer_reading=15000,
                service_type="Checkup",
                total_cost=0,
                source_type="invoice",
            )
            db.add(sr)
            db.commit()
            legacy_doc_id = legacy_doc.id
            sr_id = sr.id

        self.assertEqual(self.client.delete(f"/documents/{legacy_doc_id}").status_code, 204)
        with Session(self.engine) as db:
            self.assertEqual(db.query(Expense).filter(Expense.vehicle_id == vid).count(), 0)
            updated_sr = db.query(ServiceRecord).filter(ServiceRecord.id == sr_id).first()
            self.assertIsNotNone(updated_sr)
            self.assertIsNone(updated_sr.source_document_id)

    def test_expense_patch_and_delete_are_owner_scoped(self):
        tok1 = self._register_and_login("exp1@example.com")["access_token"]
        hdr1 = {"Authorization": f"Bearer {tok1}"}
        v1 = self.client.post(
            "/vehicles/",
            headers=hdr1,
            json={
                "vehicle_name": "V1",
                "manufacturer": "Honda",
                "model": "City",
                "year": 2022,
                "fuel_type": "Petrol",
                "registration_number": "PB10EXP111",
                "current_odometer": 10000,
            },
        ).json()["id"]

        exp = self.client.post(
            f"/analytics/vehicles/{v1}/expenses",
            headers=hdr1,
            json={"category": "Fuel", "amount": 2000, "expense_date": "2026-07-01"},
        ).json()
        exp_id = exp["id"]

        # Second user cannot edit or delete
        tok2 = self._register_and_login("exp2@example.com")["access_token"]
        hdr2 = {"Authorization": f"Bearer {tok2}"}
        self.assertEqual(
            self.client.patch(f"/analytics/expenses/{exp_id}", headers=hdr2, json={"amount": 1}).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(f"/analytics/expenses/{exp_id}", headers=hdr2).status_code,
            404,
        )

        # Owner can update & delete
        patched = self.client.patch(
            f"/analytics/expenses/{exp_id}",
            headers=hdr1,
            json={"category": "Highway Fuel", "amount": 2450, "description": "Shell"},
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["amount"], 2450.0)
        self.assertEqual(patched.json()["category"], "Highway Fuel")
        self.assertEqual(self.client.delete(f"/analytics/expenses/{exp_id}", headers=hdr1).status_code, 204)
        self.assertEqual(self.client.get(f"/analytics/vehicles/{v1}/summary", headers=hdr1).json()["total_transactions"], 0)

    def test_cookie_auth_refresh_rotation_reuse_detection_and_csrf(self):
        with patch.object(settings, "rate_limit_enabled", False):
            self._register_and_login("cookie@example.com")
            self.assertIn(ACCESS_COOKIE_NAME, self.client.cookies)
            self.assertIn(REFRESH_COOKIE_NAME, self.client.cookies)
            old_refresh = self.client.cookies.get(REFRESH_COOKIE_NAME)

            # Authenticated via HttpOnly cookie alone
            me = self.client.get("/auth/me")
            self.assertEqual(me.status_code, 200)
            self.assertEqual(me.json()["email"], "cookie@example.com")

            # CSRF check rejects untrusted Origin on cookie mutation
            csrf = self.client.patch(
                "/auth/me",
                json={"email_alerts_enabled": False},
                headers={"Origin": "https://evil.example"},
            )
            self.assertEqual(csrf.status_code, 403)

            # Allowed Origin succeeds
            ok_patch = self.client.patch(
                "/auth/me",
                json={"email_alerts_enabled": False},
                headers={"Origin": "http://localhost:5173"},
            )
            self.assertEqual(ok_patch.status_code, 200)

            # Refresh rotates token
            ref = self.client.post("/auth/refresh")
            self.assertEqual(ref.status_code, 200)
            new_refresh = self.client.cookies.get(REFRESH_COOKIE_NAME)
            self.assertNotEqual(old_refresh, new_refresh)

            # Reusing revoked old refresh token fails and revokes all sessions
            self.client.cookies.clear()
            self.client.cookies.set(REFRESH_COOKIE_NAME, old_refresh, path="/")
            reuse = self.client.post("/auth/refresh")
            self.assertEqual(reuse.status_code, 401)
            with Session(self.engine) as db:
                active = db.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count()
                self.assertEqual(active, 0)

    def test_forgot_and_reset_password_and_account_delete(self):
        with patch.object(settings, "rate_limit_enabled", False):
            self._register_and_login("reset@example.com", "OldPassword123!")

            captured: list[str] = []

            def fake_email(to_email: str, subject: str, body: str) -> bool:
                captured.append(body)
                return True

            with patch("app.routers.auth.send_email_alert", side_effect=fake_email):
                r = self.client.post("/auth/forgot-password", json={"email": "reset@example.com"})
                self.assertEqual(r.status_code, 200)
                # Unknown email returns identical message
                r2 = self.client.post("/auth/forgot-password", json={"email": "nobody@example.com"})
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(r.json(), r2.json())

            self.assertEqual(len(captured), 1)
            token = captured[0].split("token=")[1].splitlines()[0].strip()

            # Reset password works once
            res = self.client.post(
                "/auth/reset-password",
                json={"token": token, "new_password": "NewPassword456!"},
            )
            self.assertEqual(res.status_code, 200)
            # Reusing token fails
            res_again = self.client.post(
                "/auth/reset-password",
                json={"token": token, "new_password": "OtherPassword789!"},
            )
            self.assertEqual(res_again.status_code, 400)

            # Old password rejected, new password succeeds
            self.assertEqual(
                self.client.post("/auth/login", data={"username": "reset@example.com", "password": "OldPassword123!"}).status_code,
                401,
            )
            self.assertEqual(
                self.client.post("/auth/login", data={"username": "reset@example.com", "password": "NewPassword456!"}).status_code,
                200,
            )

            # Wrong email confirmation blocked
            self.assertEqual(
                self.client.request("DELETE", "/auth/me", json={"confirm_email": "wrong@example.com"}).status_code,
                400,
            )
            # Wrong password blocked
            self.assertEqual(
                self.client.request(
                    "DELETE",
                    "/auth/me",
                    json={"confirm_email": "reset@example.com", "password": "WrongPassword!"},
                ).status_code,
                401,
            )
            # Valid delete removes account
            self.assertEqual(
                self.client.request(
                    "DELETE",
                    "/auth/me",
                    json={"confirm_email": "reset@example.com", "password": "NewPassword456!"},
                ).status_code,
                204,
            )
            with Session(self.engine) as db:
                self.assertIsNone(db.query(User).filter(User.email == "reset@example.com").first())

    def test_login_rate_limiting_returns_429(self):
        with patch.object(settings, "rate_limit_enabled", True):
            reset_in_memory_limits()
            statuses = [
                self.client.post("/auth/login", data={"username": "rl@example.com", "password": "bad"}).status_code
                for _ in range(6)
            ]
            self.assertEqual(statuses[:5], [401, 401, 401, 401, 401])
            self.assertEqual(statuses[5], 429)

    def test_security_headers_and_optional_redis_readiness(self):
        r = self.client.get("/health")
        self.assertEqual(r.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r.headers.get("x-frame-options"), "DENY")
        self.assertEqual(r.headers.get("referrer-policy"), "strict-origin-when-cross-origin")

        with (
            patch("app.main._database_is_ready", return_value=True),
            patch("app.main._redis_is_ready", return_value=False),
            patch.object(settings, "require_redis_for_readiness", False),
        ):
            ready = self.client.get("/ready")
            self.assertEqual(ready.status_code, 200)
            self.assertEqual(ready.json()["checks"]["redis"], "optional_unavailable")

    def test_rag_filters_power_equipment_and_prefers_matching_model_year(self):
        service = RAGService()
        vehicle = {
            "id": 1,
            "manufacturer": "Honda",
            "model": "City",
            "year": 2022,
            "fuel_type": "Petrol",
            "market": "India",
        }
        search_results = [
            {
                "title": "Honda Generator Owner Manual 2022",
                "url": "https://cdn.powerequipment.honda.com/manuals/generator.pdf",
                "raw_content": "Honda generator engine oil maintenance guide " * 20,
                "score": 0.99,
            },
            {
                "title": "1997 Acura Honda Owner Manual AC9797O00173A",
                "url": "https://techinfo.honda.com/rjanisis/pubs/OM/AC9797O00173A.pdf",
                "raw_content": "1997 owner manual oil viscosity 5W-30 API SJ " * 20,
                "score": 0.95,
            },
            {
                "title": "Honda City e HEV Owner's Manual.pdf",
                "url": "https://www.hondacarindia.com/ownersmanual/webom/eng/cityehev/new-city-ehev-2022.pdf",
                "raw_content": "2022 Honda City e:HEV hybrid owner manual " * 20,
                "score": 0.90,
            },
            {
                "title": "Maintenance Schedule",
                "url": "https://techinfo.honda.com/rjanisis/pubs/om/PA0202/PA0202O00203A.pdf",
                "raw_content": "Honda maintenance schedule engine oil " * 20,
                "score": 0.92,
            },
            {
                "title": "Honda City 2022 India Owner Manual",
                "url": "https://www.hondacarindia.com/manuals/city-2022-maintenance",
                "raw_content": "2022 Honda City petrol India recommended engine oil 0W-20 " * 20,
                "score": 0.80,
            },
        ]
        docs = service._extract_documents(search_results, "Honda", vehicle=vehicle)
        urls = [d["url"] for d in docs]
        self.assertNotIn("https://cdn.powerequipment.honda.com/manuals/generator.pdf", urls)
        self.assertEqual(urls[0], "https://www.hondacarindia.com/manuals/city-2022-maintenance")
        self.assertNotIn("https://techinfo.honda.com/rjanisis/pubs/om/PA0202/PA0202O00203A.pdf", urls)

    def test_rag_blocks_powersports_and_stage_and_normalizes_citations(self):
        service = RAGService()
        vehicle = {
            "id": 1,
            "manufacturer": "Honda",
            "model": "City",
            "year": 2022,
            "fuel_type": "Petrol",
            "market": "India",
        }
        docs = service._extract_documents(
            [
                {
                    "title": "2022 Grom 125",
                    "url": "https://cdn.powersports.honda.com/documentum/MWOM/2022_grom125.pdf",
                    "raw_content": "Honda grom motorcycle maintenance " * 20,
                    "score": 0.99,
                },
                {
                    "title": "Honda City Stage",
                    "url": "https://stage.hondacarindia.com/honda-city",
                    "raw_content": "Honda City maintenance staging " * 20,
                    "score": 0.98,
                },
                {
                    "title": "2022 Honda City Manual",
                    "url": "https://www.hondacarindia.com/ownersmanual/city-2022.pdf",
                    "raw_content": "2022 Honda City petrol oil 0W-20 " * 20,
                    "score": 0.85,
                },
            ],
            "Honda",
            vehicle=vehicle,
        )
        self.assertEqual([d["url"] for d in docs], ["https://www.hondacarindia.com/ownersmanual/city-2022.pdf"])

        sources = [{"source_id": "S1", "title": "Manual", "url": "https://www.hondacarindia.com", "source_type": "web", "retrieved_at": ""}]
        self.assertEqual(
            service._validate_answer_citations("Use 0W-20 oil【S1】.", sources),
            "Use 0W-20 oil[S1].",
        )
        self.assertEqual(
            service._validate_answer_citations("Check interval [\u200bS1\u200b].", sources),
            "Check interval [S1].",
        )
        self.assertEqual(
            service._validate_answer_citations("I’m sorry, but I can’t comply with that.", sources),
            "I’m sorry, but I can’t comply with that.",
        )
        self.assertIn(
            "does not have a rear differential",
            service._validate_answer_citations(
                "A 2022 Honda City is FWD and does not have a rear differential.",
                sources,
            ),
        )

    def test_alembic_upgrade_head_from_empty_sqlite(self):
        backend_dir = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "fresh_mig.db"
            env = os.environ.copy()
            env.update(
                {
                    "APP_ENV": "test",
                    "DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
                    "SECRET_KEY": "test-alembic-secret-key-at-least-32-chars",
                }
            )
            proc = subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                cwd=str(backend_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
