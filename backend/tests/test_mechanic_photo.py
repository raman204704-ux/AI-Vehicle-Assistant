import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.database.connection import Base, get_db
from app.main import app
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services.rag.dependencies import get_rag_service


class MechanicPhotoDiagnosisTests(unittest.TestCase):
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

        self.mock_rag = MagicMock()
        self.mock_rag.ask.return_value = {
            "answer": "This looks like a worn brake pad [S1]. Have a workshop inspect it soon.",
            "sources": [
                {
                    "source_id": "S1",
                    "title": "Brake Pad Wear Guide",
                    "url": "https://example.com/brakes",
                    "source_type": "manufacturer_documentation",
                    "retrieved_at": "2026-12-18T12:00:00Z",
                }
            ],
        }

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_rag_service] = lambda: self.mock_rag
        self.client = TestClient(app)

        db = self.SessionLocal()
        user = User(
            email="photo@example.com",
            hashed_password=hash_password("Password123!"),
            is_active=True,
        )
        db.add(user)
        db.flush()
        vehicle = Vehicle(
            user_id=user.id,
            vehicle_name="City Cruiser",
            manufacturer="Honda",
            model="City",
            year=2021,
            fuel_type="Petrol",
            registration_number="DL01AB1234",
            current_odometer=24500,
        )
        db.add(vehicle)
        db.commit()
        db.refresh(user)
        db.refresh(vehicle)
        self.vehicle_id = vehicle.id
        self.headers = {
            "Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"
        }
        db.close()

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_rejects_non_image_upload(self) -> None:
        res = self.client.post(
            f"/mechanic/vehicles/{self.vehicle_id}/ask-with-image",
            headers=self.headers,
            files={"file": ("notes.txt", b"hello", "text/plain")},
            data={"question": "What is this?"},
        )
        self.assertEqual(res.status_code, 400)

    def test_ask_with_image_analyzes_photo_and_runs_rag(self) -> None:
        mock_gemini = MagicMock()
        mock_gemini.raise_for_status.return_value = None
        mock_gemini.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": "The brake pad friction material appears very thin near the rotor."
                            }
                        ]
                    }
                }
            ]
        }
        with (
            patch.object(settings, "gemini_api_key", settings.secret_key),
            patch(
                "app.services.mechanic_service.httpx.post",
                return_value=mock_gemini,
            ),
        ):
            res = self.client.post(
                f"/mechanic/vehicles/{self.vehicle_id}/ask-with-image",
                headers=self.headers,
                files={"file": ("brake.jpg", b"\xff\xd8\xff\xe0test", "image/jpeg")},
                data={"question": "Are my brake pads worn?"},
            )
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertIn("brake pad", body["answer"].lower())
            self.assertEqual(len(body["sources"]), 1)
            self.mock_rag.ask.assert_called_once()
            rag_kwargs = self.mock_rag.ask.call_args.kwargs
            self.assertIn("very thin near the rotor", rag_kwargs["question"])
