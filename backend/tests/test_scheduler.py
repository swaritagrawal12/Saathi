"""Unit and API tests for Saathi's automated outbound call scheduler."""

from datetime import date, datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.scheduler import (
    get_dispatcher_dependency,
    get_scheduler_store_dependency,
)
from app.main import app
from app.scheduler.dispatchers import (
    CompositeOutboundDispatcher,
    InAppDispatcher,
    OutboundCallTarget,
    TwilioVoiceDispatcher,
)
from app.scheduler.service import (
    IST,
    SchedulerService,
    parse_call_time_to_ist_datetime,
)


class FakeSchedulerStore:
    def __init__(self) -> None:
        self.plan_calls = 0
        self.dispatch_calls = 0
        self.expire_calls = 0
        self.jobs: list[dict] = [
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "elder_id": "22222222-2222-2222-2222-222222222222",
                "elder_name": "Mummy",
                "schedule_date_ist": "2026-12-13",
                "scheduled_for": datetime(2026, 12, 13, 4, 30, tzinfo=timezone.utc),
                "kind": "daily_checkin",
                "channel": "in_app",
                "status": "ringing",
                "attempt_count": 1,
                "reminder_instruction": "Take BP pill",
                "external_call_sid": None,
                "dispatched_at": datetime(2026, 12, 13, 4, 30, tzinfo=timezone.utc),
                "completed_at": None,
                "error_message": None,
            }
        ]

    def plan_due_calls(self, *, now_utc: datetime) -> tuple[int, int]:
        self.plan_calls += 1
        return 2, 0

    def dispatch_due_jobs(self, *, dispatcher, now_utc: datetime) -> tuple[int, list[str]]:
        self.dispatch_calls += 1
        return 1, []

    def expire_unanswered_jobs(self, *, now_utc: datetime, grace_minutes: int, notifier=None, fallback_email: str = "") -> int:
        self.expire_calls += 1
        return 0

    def list_jobs(self, *, elder_name: str | None = None, limit: int = 15) -> list[dict]:
        if elder_name:
            return [j for j in self.jobs if j["elder_name"].lower() == elder_name.lower()][:limit]
        return self.jobs[:limit]

    def get_ringing_job(self, *, elder_name: str) -> dict | None:
        return next(
            (
                j
                for j in self.jobs
                if j["elder_name"].lower() == elder_name.lower() and j["status"] == "ringing"
            ),
            None,
        )

    def trigger_manual_ring(self, *, elder_name: str, dispatcher, instruction: str | None = None, now_utc=None) -> dict | None:
        if elder_name.lower() != "mummy":
            return None
        job = {
            **self.jobs[0],
            "id": "33333333-3333-3333-3333-333333333333",
            "kind": "manual_ring",
            "status": "ringing",
            "reminder_instruction": instruction,
        }
        self.jobs.insert(0, job)
        return job

    def answer_job(self, *, job_id: str, call_id: str | None = None) -> dict | None:
        for job in self.jobs:
            if job["id"] == job_id:
                job["status"] = "answered"
                return job
        return None

    def dismiss_job(self, *, job_id: str) -> dict | None:
        for job in self.jobs:
            if job["id"] == job_id:
                job["status"] = "cancelled"
                return job
        return None


def test_parse_call_time_to_ist_datetime() -> None:
    day = date(2026, 12, 13)
    dt1 = parse_call_time_to_ist_datetime("10:15", day)
    assert dt1.hour == 10 and dt1.minute == 15 and dt1.tzinfo == IST

    dt2 = parse_call_time_to_ist_datetime("7:30 PM", day)
    assert dt2.hour == 19 and dt2.minute == 30

    dt3 = parse_call_time_to_ist_datetime("12:05 am", day)
    assert dt3.hour == 0 and dt3.minute == 5

    fallback = parse_call_time_to_ist_datetime("bad-time", day)
    assert fallback.hour == 10 and fallback.minute == 0


def test_composite_dispatcher_routes_in_app_and_twilio(monkeypatch) -> None:
    target_no_phone = OutboundCallTarget(
        job_id="job-1",
        elder_id="elder-1",
        elder_name="Mummy",
        preferred_language="Hinglish",
        family_contact_name="Swarit",
        phone=None,
        kind="daily_checkin",
    )
    auto_no_twilio = CompositeOutboundDispatcher(
        mode="auto",
        in_app=InAppDispatcher(),
        twilio=TwilioVoiceDispatcher(
            account_sid="", auth_token="", from_number="", public_backend_url="http://localhost:8000"
        ),
    )
    res1 = auto_no_twilio.dispatch(target_no_phone)
    assert res1.accepted is True
    assert res1.channel == "in_app"

    class FakeHttpClient:
        def __init__(self, timeout: float = 10.0) -> None:
            _ = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url: str, *, auth, data: dict):
            assert "/Accounts/AC123/Calls.json" in url
            assert data["To"] == "+919876543210"
            return SimpleNamespace(
                status_code=201,
                text="",
                json=lambda: {"sid": "CA999", "status": "queued"},
            )

    monkeypatch.setattr("app.scheduler.dispatchers.httpx.Client", FakeHttpClient)
    target_with_phone = OutboundCallTarget(
        job_id="job-2",
        elder_id="elder-1",
        elder_name="Mummy",
        preferred_language="Hinglish",
        family_contact_name="Swarit",
        phone="+919876543210",
        kind="daily_checkin",
    )
    auto_with_twilio = CompositeOutboundDispatcher(
        mode="auto",
        in_app=InAppDispatcher(),
        twilio=TwilioVoiceDispatcher(
            account_sid="AC123",
            auth_token="tok",
            from_number="+15550001111",
            public_backend_url="https://api.saathi.test",
        ),
    )
    res2 = auto_with_twilio.dispatch(target_with_phone)
    assert res2.accepted is True
    assert res2.channel == "twilio"
    assert res2.external_call_sid == "CA999"


def test_scheduler_service_tick_runs_plan_dispatch_expire() -> None:
    store = FakeSchedulerStore()
    service = SchedulerService(
        store=store,
        dispatcher=InAppDispatcher(),
        grace_minutes=20,
    )
    summary = service.tick(now_utc=datetime(2026, 12, 13, 5, 0, tzinfo=timezone.utc))
    assert summary.planned_count == 2
    assert summary.dispatched_count == 1
    assert summary.missed_count == 0
    assert store.plan_calls == 1
    assert store.dispatch_calls == 1
    assert store.expire_calls == 1


def test_scheduler_endpoints_jobs_tick_trigger_ringing_answer_dismiss_and_twiml() -> None:
    store = FakeSchedulerStore()
    app.dependency_overrides[get_scheduler_store_dependency] = lambda: store
    app.dependency_overrides[get_dispatcher_dependency] = lambda: InAppDispatcher()
    try:
        client = TestClient(app)

        jobs_res = client.get("/scheduler/jobs?elder_name=Mummy")
        assert jobs_res.status_code == 200
        assert len(jobs_res.json()["jobs"]) == 1

        tick_res = client.post("/scheduler/tick")
        assert tick_res.status_code == 200
        assert tick_res.json()["planned_count"] == 2
        assert tick_res.json()["dispatched_count"] == 1

        ring_res = client.get("/scheduler/ringing?elder_name=Mummy")
        assert ring_res.status_code == 200
        assert ring_res.json()["ringing"] is True
        job_id = ring_res.json()["job"]["id"]

        trig_res = client.post(
            "/scheduler/trigger-now",
            json={"elder_name": "Mummy", "instruction": "Afternoon water check"},
        )
        assert trig_res.status_code == 200
        assert trig_res.json()["kind"] == "manual_ring"

        ans_res = client.post(f"/scheduler/jobs/{job_id}/answer", json={})
        assert ans_res.status_code == 200
        assert ans_res.json()["status"] == "answered"

        trig_id = trig_res.json()["id"]
        dis_res = client.post(f"/scheduler/jobs/{trig_id}/dismiss")
        assert dis_res.status_code == 200
        assert dis_res.json()["status"] == "cancelled"

        twiml_res = client.post(f"/scheduler/twiml/{job_id}")
        assert twiml_res.status_code == 200
        assert "application/xml" in twiml_res.headers["content-type"]
        assert "<Say language=\"hi-IN\">" in twiml_res.text
    finally:
        app.dependency_overrides.clear()
