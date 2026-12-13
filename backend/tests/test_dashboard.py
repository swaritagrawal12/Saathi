from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.chat import get_memory_store_dependency
from app.main import app
from app.memory.store import hash_family_pin, verify_family_pin


class FakeDashboardStore:
    def __init__(self) -> None:
        self.need_updates: list[tuple[str, str]] = []
        self.alert_updates: list[tuple[str, str]] = []
        self.reminder_updates: list[tuple[str, str]] = []
        self.pin_hashes: dict[str, str] = {}

    def get_dashboard_snapshot(self, *, elder_name: str, limit: int = 14) -> dict:
        if elder_name.lower() == "unknown":
            return {
                "elder": None,
                "calls": [],
                "memories": [],
                "alerts": [],
                "needs": [],
                "reminders": [],
            }

        now = datetime.now(timezone.utc)
        return {
            "elder": {
                "id": "elder-1",
                "name": elder_name,
                "preferred_language": "Hinglish",
                "call_time": "10:00",
                "medicines": ["BP tablet (morning)"],
                "interests": ["Kishore Kumar songs"],
                "family_contacts": [{"name": "Swarit"}],
                "avatar_url": "https://example.com/mummy.jpg",
                "phone": "+919876543210",
            },
            "calls": [
                {
                    "id": "call-1",
                    "started_at": now,
                    "duration_seconds": 210,
                    "summary": "Mummy took her BP tablet and was cheerful.",
                    "status": "done",
                    "mood": 4,
                    "mood_reason": "Spoke energetically about morning walk and grandson's call.",
                    "sleep": "good",
                    "meals": "ate well",
                    "meds_taken": "yes",
                    "pain_sites": [],
                    "confusion_markers": [],
                    "red_flags": [],
                    "daily_activities": [
                        {
                            "activity": "Morning walk",
                            "status": "completed",
                            "time_hint": "morning",
                            "quote": "Subah park mein walk ki.",
                        }
                    ],
                    "elder_needs": [
                        {
                            "item": "Atta (wheat flour)",
                            "category": "food_stock",
                            "urgency": "normal",
                            "quote": "Aata khatam hone wala hai.",
                        }
                    ],
                    "evidence_quotes": {"meds": "BP goli le li", "mood": "Aaj bahut achha lag raha hai"},
                    "confidence": 0.92,
                }
            ],
            "memories": [
                {
                    "id": "mem-1",
                    "fact": "Enjoys Kishore Kumar songs.",
                    "type": "profile",
                    "status": "open",
                    "first_seen": now,
                    "last_confirmed": now,
                }
            ],
            "alerts": [
                {
                    "id": "alert-1",
                    "type": "red_flag",
                    "severity": "critical",
                    "message": "Slipped near kitchen sink yesterday",
                    "status": "open",
                    "created_at": now,
                }
            ],
            "needs": [
                {
                    "id": "need-1",
                    "call_id": "call-1",
                    "item": "Atta (wheat flour)",
                    "category": "food_stock",
                    "urgency": "normal",
                    "quote": "Aata khatam hone wala hai.",
                    "status": "open",
                    "created_at": now,
                    "updated_at": now,
                }
            ],
            "reminders": [
                {
                    "id": "rem-1",
                    "instruction": "Remind her to take evening Vitamin D",
                    "category": "medicine",
                    "remind_at": now,
                    "recurrence": "daily",
                    "status": "scheduled",
                    "created_at": now,
                    "updated_at": now,
                }
            ],
            "baselines": [
                {
                    "signal": "mood",
                    "label": "Mood",
                    "avg_14d": 4.2,
                    "spread": 0.4,
                    "recent_avg": 4.0,
                    "sample_count": 5,
                    "status": "steady",
                    "unit": "/5",
                    "note": "Holding steady near 14d baseline (5 calls)",
                    "updated_at": now,
                }
            ],
        }

    def list_elders(self) -> list[dict]:
        return [
            {
                "id": "elder-1",
                "name": "Mummy",
                "preferred_language": "Hinglish",
                "call_time": "10:00",
                "medicines": ["BP tablet (morning)"],
                "interests": ["Kishore Kumar songs"],
                "family_contacts": [{"name": "Swarit"}],
                "avatar_url": "https://example.com/mummy.jpg",
                "phone": "+919876543210",
            }
        ]

    def create_elder(self, **kwargs) -> dict:
        if kwargs["name"].lower() == "mummy":
            raise ValueError("Profile 'Mummy' already exists.")
        pin = kwargs.get("family_pin")
        if pin:
            self.pin_hashes[kwargs["name"].lower()] = hash_family_pin(pin)
        return {
            "id": "elder-2",
            "name": kwargs["name"],
            "preferred_language": kwargs["preferred_language"],
            "call_time": kwargs["call_time"],
            "medicines": kwargs["medicines"],
            "interests": kwargs["interests"],
            "family_contacts": kwargs["family_contacts"],
            "avatar_url": kwargs["avatar_url"],
            "phone": kwargs.get("phone"),
            "has_family_pin": bool(pin),
        }

    def update_elder_profile(self, *, elder_id: str, **kwargs) -> dict | None:
        if elder_id != "elder-1":
            return None
        pin = kwargs.get("family_pin")
        if pin:
            self.pin_hashes["mummy"] = hash_family_pin(pin)
        return {
            "id": "elder-1",
            "name": "Mummy",
            "preferred_language": "Hinglish",
            "call_time": "10:00",
            "medicines": ["BP tablet (morning)"],
            "interests": ["Kishore Kumar songs"],
            "family_contacts": [{"name": "Swarit"}],
            "avatar_url": kwargs.get("avatar_url"),
            "phone": kwargs.get("phone"),
            "has_family_pin": "mummy" in self.pin_hashes,
        }

    def verify_elder_family_pin(self, *, elder_name: str, pin: str) -> dict | None:
        if elder_name.lower() not in {"mummy", "papa"}:
            return None
        stored = self.pin_hashes.get(elder_name.lower())
        has_pin = bool(stored)
        return {
            "elder_id": "elder-1" if elder_name.lower() == "mummy" else "elder-2",
            "elder_name": elder_name,
            "has_pin": has_pin,
            "verified": verify_family_pin(pin, stored) if has_pin else False,
        }

    def create_reminder(self, **kwargs) -> dict | None:
        if kwargs["elder_name"].lower() != "mummy":
            return None
        now = datetime.now(timezone.utc)
        return {
            "id": "rem-2",
            "instruction": kwargs["instruction"],
            "category": kwargs["category"],
            "remind_at": kwargs["remind_at"],
            "recurrence": kwargs["recurrence"],
            "status": "scheduled",
            "created_at": now,
            "updated_at": now,
        }

    def update_reminder_status(self, *, reminder_id: str, status: str) -> bool:
        self.reminder_updates.append((reminder_id, status))
        return reminder_id == "rem-1"

    def update_need_status(self, *, need_id: str, status: str) -> bool:
        self.need_updates.append((need_id, status))
        return need_id == "need-1"

    def update_alert_status(self, *, alert_id: str, status: str) -> bool:
        self.alert_updates.append((alert_id, status))
        return alert_id == "alert-1"

    def recompute_trends_for_elder(self, *, elder_name: str) -> list[dict] | None:
        if elder_name.lower() != "mummy":
            return None
        now = datetime.now(timezone.utc)
        return [
            {
                "signal": "mood",
                "label": "Mood",
                "avg_14d": 4.2,
                "spread": 0.4,
                "recent_avg": 4.0,
                "sample_count": 5,
                "status": "steady",
                "unit": "/5",
                "note": "Holding steady near 14d baseline (5 calls)",
                "updated_at": now,
            }
        ]

    def get_elder_alert_target(self, *, elder_name: str, fallback_email: str = "") -> tuple[str | None, str]:
        if elder_name.lower() == "mummy":
            return ("swarit@example.com", "Swarit")
        return (None, "Family")


def test_dashboard_returns_snapshot() -> None:
    app.dependency_overrides[get_memory_store_dependency] = lambda: FakeDashboardStore()
    try:
        client = TestClient(app)
        res = client.get("/dashboard?elder_name=Mummy")
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    body = res.json()
    assert body["elder"]["name"] == "Mummy"
    assert len(body["calls"]) == 1
    assert body["calls"][0]["mood"] == 4
    assert "Spoke energetically" in body["calls"][0]["mood_reason"]
    assert body["calls"][0]["daily_activities"][0]["activity"] == "Morning walk"
    assert body["needs"][0]["category"] == "food_stock"
    assert body["alerts"][0]["status"] == "open"
    assert body["calls"][0]["evidence_quotes"]["meds"] == "BP goli le li"
    assert body["memories"][0]["fact"] == "Enjoys Kishore Kumar songs."
    assert body["baselines"][0]["signal"] == "mood"
    assert body["baselines"][0]["status"] == "steady"


def test_dashboard_updates_need_and_alert_status() -> None:
    fake = FakeDashboardStore()
    app.dependency_overrides[get_memory_store_dependency] = lambda: fake
    try:
        client = TestClient(app)
        need_res = client.patch("/dashboard/needs/need-1", json={"status": "fulfilled"})
        alert_res = client.patch("/dashboard/alerts/alert-1", json={"status": "resolved"})
        missing_res = client.patch("/dashboard/needs/missing", json={"status": "fulfilled"})
    finally:
        app.dependency_overrides.clear()

    assert need_res.status_code == 200
    assert need_res.json() == {"id": "need-1", "status": "fulfilled"}
    assert alert_res.status_code == 200
    assert alert_res.json() == {"id": "alert-1", "status": "resolved"}
    assert missing_res.status_code == 404
    assert fake.need_updates == [("need-1", "fulfilled"), ("missing", "fulfilled")]
    assert fake.alert_updates == [("alert-1", "resolved")]


def test_dashboard_elders_and_reminders() -> None:
    fake = FakeDashboardStore()
    app.dependency_overrides[get_memory_store_dependency] = lambda: fake
    try:
        client = TestClient(app)
        list_res = client.get("/dashboard/elders")
        create_res = client.post(
            "/dashboard/elders",
            json={
                "name": "Papa",
                "preferred_language": "Hindi",
                "call_time": "09:30",
                "medicines": ["Thyroid pill"],
                "interests": ["Morning news"],
                "avatar_url": "data:image/png;base64,abc",
            },
        )
        dup_res = client.post("/dashboard/elders", json={"name": "Mummy"})
        blank_res = client.post("/dashboard/elders", json={"name": "   "})
        photo_res = client.patch(
            "/dashboard/elders/elder-1",
            json={
                "avatar_url": "https://example.com/updated.jpg",
                "phone": "+919988776655",
            },
        )
        rem_res = client.post(
            "/dashboard/reminders",
            json={
                "elder_name": "Mummy",
                "instruction": "Remind her to take a 15-min walk",
                "category": "walk",
                "recurrence": "daily",
            },
        )
        rem_patch = client.patch("/dashboard/reminders/rem-1", json={"status": "completed"})
    finally:
        app.dependency_overrides.clear()

    assert list_res.status_code == 200
    assert list_res.json()[0]["name"] == "Mummy"
    assert create_res.status_code == 201
    assert create_res.json()["name"] == "Papa"
    assert dup_res.status_code == 409
    assert blank_res.status_code == 422
    assert photo_res.status_code == 200
    assert photo_res.json()["avatar_url"] == "https://example.com/updated.jpg"
    assert photo_res.json()["phone"] == "+919988776655"
    assert rem_res.status_code == 201
    assert rem_res.json()["category"] == "walk"
    assert rem_patch.status_code == 200
    assert fake.reminder_updates == [("rem-1", "completed")]


def test_dashboard_returns_503_when_db_unconfigured() -> None:
    app.dependency_overrides[get_memory_store_dependency] = lambda: None
    try:
        client = TestClient(app)
        res = client.get("/dashboard?elder_name=Mummy")
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 503


def test_dashboard_recompute_trends_endpoint() -> None:
    fake = FakeDashboardStore()
    app.dependency_overrides[get_memory_store_dependency] = lambda: fake
    try:
        client = TestClient(app)
        ok_res = client.post("/dashboard/trends/recompute?elder_name=Mummy")
        missing_res = client.post("/dashboard/trends/recompute?elder_name=Unknown")
    finally:
        app.dependency_overrides.clear()

    assert ok_res.status_code == 200
    assert ok_res.json()[0]["signal"] == "mood"
    assert ok_res.json()[0]["status"] == "steady"
    assert missing_res.status_code == 404


def test_dashboard_test_email_endpoint() -> None:
    from app.alerts.email import EmailDeliveryResult
    from app.api.chat import get_alert_notifier_dependency

    class FakeNotifier:
        def send_alert_email(self, payload):
            return EmailDeliveryResult(
                sent=True,
                provider="resend",
                reason="sent",
                message_id="email_abc",
            )

    fake = FakeDashboardStore()
    app.dependency_overrides[get_memory_store_dependency] = lambda: fake
    app.dependency_overrides[get_alert_notifier_dependency] = lambda: FakeNotifier()
    try:
        client = TestClient(app)
        res = client.post("/dashboard/alerts/test-email?elder_name=Mummy")
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    assert res.json()["sent"] is True
    assert res.json()["recipient"] == "swarit@example.com"
    assert res.json()["message_id"] == "email_abc"


def test_family_pin_setup_and_verification() -> None:
    fake = FakeDashboardStore()
    app.dependency_overrides[get_memory_store_dependency] = lambda: fake
    try:
        client = TestClient(app)

        # Before PIN is set on Mummy, Option A blocks verification with has_pin=False
        unset_res = client.post(
            "/dashboard/verify-pin",
            json={"elder_name": "Mummy", "pin": "1234"},
        )
        assert unset_res.status_code == 200
        assert unset_res.json()["has_pin"] is False
        assert unset_res.json()["verified"] is False

        # Setting PIN via PATCH enables strict verification
        patch_res = client.patch(
            "/dashboard/elders/elder-1",
            json={"family_pin": "2468"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["has_family_pin"] is True

        wrong_res = client.post(
            "/dashboard/verify-pin",
            json={"elder_name": "Mummy", "pin": "0000"},
        )
        assert wrong_res.status_code == 200
        assert wrong_res.json()["has_pin"] is True
        assert wrong_res.json()["verified"] is False

        ok_res = client.post(
            "/dashboard/verify-pin",
            json={"elder_name": "Mummy", "pin": "2468"},
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["has_pin"] is True
        assert ok_res.json()["verified"] is True

        # Creating a new elder profile with a PIN hashes & verifies cleanly
        create_res = client.post(
            "/dashboard/elders",
            json={"name": "Papa", "family_pin": "5588"},
        )
        assert create_res.status_code == 201
        assert create_res.json()["has_family_pin"] is True

        papa_ok = client.post(
            "/dashboard/verify-pin",
            json={"elder_name": "Papa", "pin": "5588"},
        )
        assert papa_ok.status_code == 200
        assert papa_ok.json()["verified"] is True

        # Reject non-numeric or too-short PINs
        bad_pin = client.post(
            "/dashboard/elders",
            json={"name": "Nani", "family_pin": "12"},
        )
        assert bad_pin.status_code == 422
    finally:
        app.dependency_overrides.clear()
