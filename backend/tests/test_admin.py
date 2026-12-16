from datetime import date
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.database.connection import Base, get_db
from app.main import app
from app.models.user import User


class AdminRouterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.SessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=self.engine
        )
        Base.metadata.create_all(bind=self.engine)

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

        db = self.SessionLocal()
        self.regular_user = User(
            email="user@example.com",
            hashed_password=hash_password("Password123!"),
            is_active=True,
            is_admin=False,
        )
        self.admin_user = User(
            email="admin@example.com",
            hashed_password=hash_password("Password123!"),
            is_active=True,
            is_admin=True,
        )
        db.add_all([self.regular_user, self.admin_user])
        db.commit()
        db.refresh(self.regular_user)
        db.refresh(self.admin_user)
        db.close()

        self.user_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': str(self.regular_user.id)})}"
        }
        self.admin_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': str(self.admin_user.id)})}"
        }

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_non_admin_is_forbidden(self) -> None:
        res = self.client.get("/admin/stats", headers=self.user_headers)
        self.assertEqual(res.status_code, 403)

    def test_admin_stats_users_and_rules_crud(self) -> None:
        stats = self.client.get("/admin/stats", headers=self.admin_headers)
        self.assertEqual(stats.status_code, 200)
        self.assertEqual(stats.json()["total_users"], 2)
        self.assertEqual(stats.json()["admin_users"], 1)
        self.assertGreaterEqual(stats.json()["online_now"], 1)
        self.assertGreaterEqual(stats.json()["active_today"], 1)

        activity = self.client.get("/admin/activity", headers=self.admin_headers)
        self.assertEqual(activity.status_code, 200)
        self.assertGreaterEqual(len(activity.json()), 1)

        users = self.client.get("/admin/users", headers=self.admin_headers)
        self.assertEqual(users.status_code, 200)
        self.assertEqual(len(users.json()), 2)
        admin_row = next(u for u in users.json() if u["id"] == self.admin_user.id)
        self.assertIsNotNone(admin_row["last_active_at"])

        # Cannot deactivate self
        self_block = self.client.patch(
            f"/admin/users/{self.admin_user.id}",
            headers=self.admin_headers,
            json={"is_active": False},
        )
        self.assertEqual(self_block.status_code, 400)

        # Toggle regular user active status
        toggled = self.client.patch(
            f"/admin/users/{self.regular_user.id}",
            headers=self.admin_headers,
            json={"is_active": False},
        )
        self.assertEqual(toggled.status_code, 200)
        self.assertFalse(toggled.json()["is_active"])

        # Create, update, delete maintenance rule
        rule_payload = {
            "maintenance_type": "Engine Oil",
            "service_type": "Periodic Service",
            "manufacturer": "Honda",
            "model": "City",
            "interval_km": 10000,
            "interval_months": 12,
            "source_title": "Honda Manual",
            "source_url": "https://honda.example.com/manual",
            "verified_at": date.today().isoformat(),
            "is_active": True,
        }
        created = self.client.post(
            "/admin/maintenance-rules",
            headers=self.admin_headers,
            json=rule_payload,
        )
        self.assertEqual(created.status_code, 201)
        rule_id = created.json()["id"]

        updated = self.client.put(
            f"/admin/maintenance-rules/{rule_id}",
            headers=self.admin_headers,
            json={**rule_payload, "interval_km": 12000},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["interval_km"], 12000)

        deleted = self.client.delete(
            f"/admin/maintenance-rules/{rule_id}",
            headers=self.admin_headers,
        )
        self.assertEqual(deleted.status_code, 204)
