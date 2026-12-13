"""Unit and API tests for Family <-> Elder device pairing and role-gated ringing."""

from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

from fastapi.testclient import TestClient

from app.api.pairing import get_pairing_store_dependency
from app.api.scheduler import get_scheduler_store_dependency
from app.main import app
from app.pairing.service import hash_device_token, normalize_pairing_code


class FakePairingStore:
    def __init__(self) -> None:
        self.elders = {"mummy": ("22222222-2222-2222-2222-222222222222", "Mummy")}
        self.codes: list[dict[str, Any]] = []
        self.devices: dict[str, dict[str, Any]] = {}

    def create_pairing_code(
        self,
        *,
        elder_name: str,
        ttl_minutes: int = 15,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        match = self.elders.get(elder_name.strip().lower())
        if not match:
            return None
        elder_id, canonical = match
        for existing in self.codes:
            if existing["elder_id"] == elder_id and existing["status"] == "active":
                existing["status"] = "revoked"
        now = now_utc or datetime.now(timezone.utc)
        entry = {
            "id": str(uuid.uuid4()),
            "elder_id": elder_id,
            "elder_name": canonical,
            "code": "482910",
            "status": "active",
            "expires_at": now + timedelta(minutes=ttl_minutes),
        }
        self.codes.append(entry)
        return dict(entry)

    def claim_pairing_code(
        self,
        *,
        code: str,
        device_role: str = "elder",
        device_label: str = "Elder Phone",
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        digits = normalize_pairing_code(code)
        if len(digits) != 6:
            return None
        now = now_utc or datetime.now(timezone.utc)
        for entry in self.codes:
            if entry["code"] == digits and entry["status"] == "active":
                if entry["expires_at"] <= now:
                    entry["status"] = "expired"
                    return None
                device_id = str(uuid.uuid4())
                raw_token = f"tok-{device_role}-{device_id[:8]}"
                token_hash = hash_device_token(raw_token)
                self.devices[token_hash] = {
                    "device_id": device_id,
                    "elder_id": entry["elder_id"],
                    "elder_name": entry["elder_name"],
                    "device_role": device_role,
                    "device_label": device_label,
                    "active": True,
                    "last_seen_at": now,
                    "created_at": now,
                }
                entry["status"] = "claimed"
                return {
                    "device_id": device_id,
                    "device_token": raw_token,
                    "device_role": device_role,
                    "device_label": device_label,
                    "elder_id": entry["elder_id"],
                    "elder_name": entry["elder_name"],
                    "paired_at": now,
                }
        return None

    def resolve_device_token(
        self,
        *,
        device_token: str,
        touch: bool = True,
    ) -> dict[str, Any] | None:
        token_hash = hash_device_token(device_token.strip())
        dev = self.devices.get(token_hash)
        if not dev or not dev["active"]:
            return None
        if touch:
            dev["last_seen_at"] = datetime.now(timezone.utc)
        return dict(dev)

    def get_elder_pairing_status(
        self,
        *,
        elder_name: str,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        match = self.elders.get(elder_name.strip().lower())
        if not match:
            return None
        elder_id, canonical = match
        active_code = next(
            (c for c in reversed(self.codes) if c["elder_id"] == elder_id and c["status"] == "active"),
            None,
        )
        active_devs = [d for d in self.devices.values() if d["elder_id"] == elder_id and d["active"]]
        return {
            "elder_id": elder_id,
            "elder_name": canonical,
            "active_code": active_code,
            "linked_elder_devices": [
                {
                    "id": d["device_id"],
                    "device_role": d["device_role"],
                    "device_label": d["device_label"],
                    "last_seen_at": d["last_seen_at"],
                    "created_at": d["created_at"],
                }
                for d in active_devs
                if d["device_role"] == "elder"
            ],
            "linked_family_devices": [
                {
                    "id": d["device_id"],
                    "device_role": d["device_role"],
                    "device_label": d["device_label"],
                    "last_seen_at": d["last_seen_at"],
                    "created_at": d["created_at"],
                }
                for d in active_devs
                if d["device_role"] == "family"
            ],
        }

    def revoke_device(self, *, device_id: str) -> bool:
        for d in self.devices.values():
            if d["device_id"] == device_id and d["active"]:
                d["active"] = False
                return True
        return False


class FakeRingingSchedulerStore:
    def get_ringing_job(self, *, elder_name: str) -> dict[str, Any] | None:
        if elder_name.lower() != "mummy":
            return None
        return {
            "id": "11111111-1111-1111-1111-111111111111",
            "elder_id": "22222222-2222-2222-2222-222222222222",
            "elder_name": "Mummy",
            "schedule_date_ist": "2026-12-13",
            "scheduled_for": datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc),
            "kind": "manual_ring",
            "channel": "in_app",
            "status": "ringing",
            "attempt_count": 1,
            "reminder_instruction": "Drink warm water",
            "external_call_sid": None,
            "dispatched_at": datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc),
            "completed_at": None,
            "error_message": None,
        }


def test_normalize_pairing_code_strips_punctuation():
    assert normalize_pairing_code("482-910") == "482910"
    assert normalize_pairing_code(" 482 910 ") == "482910"


def test_pairing_lifecycle_and_role_gated_ringing():
    pairing_store = FakePairingStore()
    sched_store = FakeRingingSchedulerStore()
    app.dependency_overrides[get_pairing_store_dependency] = lambda: pairing_store
    app.dependency_overrides[get_scheduler_store_dependency] = lambda: sched_store

    try:
        client = TestClient(app)

        # 1. Family generates a 6-digit pairing code for Mummy
        code_res = client.post("/pairing/codes", json={"elder_name": "Mummy", "ttl_minutes": 15})
        assert code_res.status_code == 200
        code_body = code_res.json()
        assert code_body["code"] == "482910"
        assert code_body["elder_name"] == "Mummy"

        # 2. Elder phone claims the code (accepts spaces/dashes)
        claim_res = client.post(
            "/pairing/claim",
            json={"code": "482-910", "device_role": "elder", "device_label": "Mummy Realme"},
        )
        assert claim_res.status_code == 200
        elder_claimed = claim_res.json()
        elder_token = elder_claimed["device_token"]
        assert elder_claimed["device_role"] == "elder"

        # 3. Verify paired device lookup
        me_res = client.get("/pairing/me", headers={"X-Saathi-Device-Token": elder_token})
        assert me_res.status_code == 200
        assert me_res.json()["paired"] is True
        assert me_res.json()["elder_name"] == "Mummy"

        # 4. Ring check succeeds for paired Elder phone
        ring_elder = client.get(
            "/scheduler/ringing",
            headers={"X-Saathi-Device-Token": elder_token},
        )
        assert ring_elder.status_code == 200
        assert ring_elder.json()["ringing"] is True
        assert ring_elder.json()["job"]["reminder_instruction"] == "Drink warm water"

        # 5. Family device token NEVER receives an incoming ring
        code_res2 = client.post("/pairing/codes", json={"elder_name": "Mummy"})
        family_claim = client.post(
            "/pairing/claim",
            json={
                "code": code_res2.json()["code"],
                "device_role": "family",
                "device_label": "Swarit Phone",
            },
        )
        assert family_claim.status_code == 200
        family_token = family_claim.json()["device_token"]

        ring_family = client.get(
            "/scheduler/ringing?elder_name=Mummy",
            headers={"X-Saathi-Device-Token": family_token},
        )
        assert ring_family.status_code == 200
        assert ring_family.json()["ringing"] is False

        # 6. Status endpoint reflects 1 elder + 1 family device
        status_res = client.get("/pairing/status?elder_name=Mummy")
        assert status_res.status_code == 200
        assert len(status_res.json()["linked_elder_devices"]) == 1
        assert len(status_res.json()["linked_family_devices"]) == 1

        # 7. Revoke elder device -> immediately stops verification & ringing
        rev_res = client.post(f"/pairing/devices/{elder_claimed['device_id']}/revoke")
        assert rev_res.status_code == 200
        assert rev_res.json()["revoked"] is True

        me_after = client.get("/pairing/me", headers={"X-Saathi-Device-Token": elder_token})
        assert me_after.json()["paired"] is False

        ring_after = client.get(
            "/scheduler/ringing",
            headers={"X-Saathi-Device-Token": elder_token},
        )
        assert ring_after.json()["ringing"] is False

        # 8. Invalid pairing code returns 404
        bad_claim = client.post("/pairing/claim", json={"code": "000000"})
        assert bad_claim.status_code == 404
    finally:
        app.dependency_overrides.clear()
