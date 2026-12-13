from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.alerts.email import AlertNotifier, EmailAlertPayload
from app.api.chat import get_alert_notifier_dependency, get_memory_store_dependency
from app.config import Settings, get_settings
from app.extractor.schema import DailyActivity, ElderNeed
from app.memory.store import MemoryStore

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class ElderInfo(BaseModel):
    id: str
    name: str
    preferred_language: str
    call_time: str
    medicines: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    family_contacts: list[dict[str, Any]] = Field(default_factory=list)
    avatar_url: str | None = None
    phone: str | None = None
    consent_date: datetime | None = None
    has_family_pin: bool = False


class CreateElderRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    preferred_language: str = Field(default="Hinglish", min_length=2, max_length=40)
    call_time: str = Field(default="10:00", min_length=3, max_length=20)
    medicines: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    family_contact_name: str = Field(default="Swarit", min_length=1, max_length=80)
    family_relation: str = Field(default="family", min_length=1, max_length=40)
    family_contact_phone: str | None = Field(default=None, max_length=30)
    family_contact_address: str | None = Field(default=None, max_length=240)
    family_contact_email: str | None = Field(default=None, max_length=160)
    avatar_url: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    consent_granted: bool = True
    family_pin: str | None = Field(default=None, max_length=6)

    @field_validator("name")
    @classmethod
    def validate_non_blank_name(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Elder profile name cannot be blank.")
        return stripped

    @field_validator("family_pin")
    @classmethod
    def validate_family_pin(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if not cleaned.isdigit() or not (4 <= len(cleaned) <= 6):
            raise ValueError("Family PIN must be 4 to 6 digits.")
        return cleaned


class UpdateElderProfileRequest(BaseModel):
    avatar_url: str | None = None
    preferred_language: str | None = None
    call_time: str | None = None
    medicines: list[str] | None = None
    interests: list[str] | None = None
    phone: str | None = Field(default=None, max_length=30)
    consent_granted: bool | None = None
    family_alert_email: str | None = Field(default=None, max_length=160)
    family_pin: str | None = Field(default=None, max_length=6)

    @field_validator("family_pin")
    @classmethod
    def validate_update_family_pin(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if not cleaned.isdigit() or not (4 <= len(cleaned) <= 6):
            raise ValueError("Family PIN must be 4 to 6 digits.")
        return cleaned


class VerifyPinRequest(BaseModel):
    elder_name: str = Field(min_length=1, max_length=80)
    pin: str = Field(min_length=1, max_length=12)


class VerifyPinResponse(BaseModel):
    elder_id: str | None = None
    elder_name: str
    has_pin: bool
    verified: bool


class DashboardCall(BaseModel):
    id: str
    started_at: datetime
    duration_seconds: int | None = None
    summary: str | None = None
    status: str
    mood: int | None = None
    mood_reason: str | None = None
    sleep: str | None = None
    meals: str | None = None
    meds_taken: str | None = None
    pain_sites: list[str] = Field(default_factory=list)
    confusion_markers: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)
    daily_activities: list[DailyActivity] = Field(default_factory=list)
    elder_needs: list[ElderNeed] = Field(default_factory=list)
    evidence_quotes: dict[str, str] = Field(default_factory=dict)
    confidence: float | None = None


class DashboardMemory(BaseModel):
    id: str
    fact: str
    type: str
    status: str
    first_seen: datetime
    last_confirmed: datetime


class DashboardAlert(BaseModel):
    id: str
    type: str
    severity: str
    message: str
    evidence_call_ids: list[str] = Field(default_factory=list)
    status: str
    created_at: datetime


class DashboardBaseline(BaseModel):
    signal: str
    label: str
    avg_14d: float | None = None
    spread: float | None = None
    recent_avg: float | None = None
    sample_count: int = 0
    status: Literal["steady", "improving", "watch", "insufficient_data"] = "insufficient_data"
    unit: str = ""
    note: str = ""
    updated_at: datetime | None = None


class DashboardNeed(BaseModel):
    id: str
    call_id: str | None = None
    item: str
    category: Literal["medicine", "repair", "food_stock", "other"] = "other"
    urgency: Literal["normal", "urgent"] = "normal"
    quote: str | None = None
    status: Literal["open", "fulfilled"] = "open"
    created_at: datetime
    updated_at: datetime


class DashboardReminder(BaseModel):
    id: str
    instruction: str
    category: Literal["medicine", "walk", "meal", "appointment", "routine"] = "routine"
    remind_at: datetime | None = None
    recurrence: Literal["once", "daily"] = "once"
    status: Literal["scheduled", "completed", "cancelled"] = "scheduled"
    created_at: datetime
    updated_at: datetime


class CreateReminderRequest(BaseModel):
    elder_name: str = Field(min_length=1, max_length=80)
    instruction: str = Field(min_length=3, max_length=300)
    category: Literal["medicine", "walk", "meal", "appointment", "routine"] = "routine"
    remind_at: datetime | None = None
    recurrence: Literal["once", "daily"] = "once"

    @field_validator("elder_name", "instruction")
    @classmethod
    def validate_non_blank_text(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field cannot be blank.")
        return stripped


class UpdateReminderStatusRequest(BaseModel):
    status: Literal["scheduled", "completed", "cancelled"]


class UpdateNeedStatusRequest(BaseModel):
    status: Literal["open", "fulfilled"]


class UpdateAlertStatusRequest(BaseModel):
    status: Literal["open", "seen", "resolved"]


class DashboardResponse(BaseModel):
    elder: ElderInfo | None = None
    calls: list[DashboardCall] = Field(default_factory=list)
    memories: list[DashboardMemory] = Field(default_factory=list)
    alerts: list[DashboardAlert] = Field(default_factory=list)
    needs: list[DashboardNeed] = Field(default_factory=list)
    reminders: list[DashboardReminder] = Field(default_factory=list)
    baselines: list[DashboardBaseline] = Field(default_factory=list)


@router.get("", response_model=DashboardResponse)
def get_dashboard(
    elder_name: str = Query(default="Mummy", min_length=1, max_length=80),
    limit: int = Query(default=14, ge=1, le=30),
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> DashboardResponse:
    """Return the family dashboard snapshot (calls, signals, memories, alerts, needs, reminders)."""
    if memory_store is None:
        raise HTTPException(
            status_code=503,
            detail="Database is not configured. Set DATABASE_URL in .env to load dashboard data.",
        )

    snapshot = memory_store.get_dashboard_snapshot(elder_name=elder_name, limit=limit)
    return DashboardResponse.model_validate(snapshot)


@router.get("/elders", response_model=list[ElderInfo])
def list_elders(
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> list[ElderInfo]:
    """List all elder profiles managed by the family."""
    if memory_store is None:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    rows = memory_store.list_elders()
    return [ElderInfo.model_validate(r) for r in rows]


@router.post("/elders", response_model=ElderInfo, status_code=201)
def create_elder(
    payload: CreateElderRequest,
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> ElderInfo:
    """Create a new elder profile for the family."""
    if memory_store is None:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    try:
        contact: dict[str, Any] = {
            "name": payload.family_contact_name.strip() or "Family",
            "relation": payload.family_relation.strip() or "family",
        }
        if payload.family_contact_phone and payload.family_contact_phone.strip():
            contact["phone"] = payload.family_contact_phone.strip()
        if payload.family_contact_address and payload.family_contact_address.strip():
            contact["address"] = payload.family_contact_address.strip()
        if payload.family_contact_email and payload.family_contact_email.strip():
            contact["email"] = payload.family_contact_email.strip()
        row = memory_store.create_elder(
            name=payload.name,
            preferred_language=payload.preferred_language,
            call_time=payload.call_time,
            medicines=payload.medicines,
            interests=payload.interests,
            family_contacts=[contact],
            avatar_url=payload.avatar_url,
            phone=payload.phone,
            consent_granted=payload.consent_granted,
            family_pin=payload.family_pin,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ElderInfo.model_validate(row)


@router.patch("/elders/{elder_id}", response_model=ElderInfo)
def update_elder_profile(
    elder_id: str,
    payload: UpdateElderProfileRequest,
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> ElderInfo:
    """Update an elder's photo, consent, alert email, family PIN, or profile details."""
    if memory_store is None:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    try:
        row = memory_store.update_elder_profile(
            elder_id=elder_id,
            avatar_url=payload.avatar_url,
            preferred_language=payload.preferred_language,
            call_time=payload.call_time,
            medicines=payload.medicines,
            interests=payload.interests,
            phone=payload.phone,
            consent_granted=payload.consent_granted,
            family_alert_email=payload.family_alert_email,
            family_pin=payload.family_pin,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not update elder profile: {exc}") from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Elder profile not found")
    return ElderInfo.model_validate(row)


@router.post("/verify-pin", response_model=VerifyPinResponse)
def verify_elder_pin(
    payload: VerifyPinRequest,
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> VerifyPinResponse:
    """Verify the Family Access PIN before allowing a switch from Elder Mode to Family Dashboard."""
    if memory_store is None:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    result = memory_store.verify_elder_family_pin(
        elder_name=payload.elder_name,
        pin=payload.pin,
    )
    if result is None:
        raise HTTPException(status_code=404, detail=f"Elder '{payload.elder_name}' not found.")
    return VerifyPinResponse(**result)


@router.post("/reminders", response_model=DashboardReminder, status_code=201)
def create_reminder(
    payload: CreateReminderRequest,
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> DashboardReminder:
    """Schedule a reminder call or family instruction for Saathi to cover with the elder."""
    if memory_store is None:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    row = memory_store.create_reminder(
        elder_name=payload.elder_name,
        instruction=payload.instruction,
        category=payload.category,
        remind_at=payload.remind_at,
        recurrence=payload.recurrence,
    )
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"Elder profile '{payload.elder_name}' not found.",
        )
    return DashboardReminder.model_validate(row)


@router.patch("/reminders/{reminder_id}")
def update_reminder_status(
    reminder_id: str,
    payload: UpdateReminderStatusRequest,
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> dict[str, str]:
    """Update a reminder's status (scheduled, completed, cancelled)."""
    if memory_store is None:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    updated = memory_store.update_reminder_status(
        reminder_id=reminder_id, status=payload.status
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return {"id": reminder_id, "status": payload.status}


@router.patch("/needs/{need_id}")
def update_need_status(
    need_id: str,
    payload: UpdateNeedStatusRequest,
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> dict[str, str]:
    """Mark an elder need (medicine, repair, food stock) as fulfilled or reopen it."""
    if memory_store is None:
        raise HTTPException(
            status_code=503,
            detail="Database is not configured.",
        )
    updated = memory_store.update_need_status(need_id=need_id, status=payload.status)
    if not updated:
        raise HTTPException(status_code=404, detail="Need not found")
    return {"id": need_id, "status": payload.status}


@router.patch("/alerts/{alert_id}")
def update_alert_status(
    alert_id: str,
    payload: UpdateAlertStatusRequest,
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> dict[str, str]:
    """Acknowledge or resolve a family safety alert."""
    if memory_store is None:
        raise HTTPException(
            status_code=503,
            detail="Database is not configured.",
        )
    updated = memory_store.update_alert_status(alert_id=alert_id, status=payload.status)
    if not updated:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"id": alert_id, "status": payload.status}


@router.post("/trends/recompute", response_model=list[DashboardBaseline])
def recompute_trends(
    elder_name: str = Query(default="Mummy", min_length=1, max_length=80),
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
) -> list[DashboardBaseline]:
    """Recompute 14-day personal baselines and pattern alerts for an elder."""
    if memory_store is None:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    rows = memory_store.recompute_trends_for_elder(elder_name=elder_name)
    if rows is None:
        raise HTTPException(status_code=404, detail=f"Elder profile '{elder_name}' not found.")
    return [DashboardBaseline.model_validate(r) for r in rows]


@router.post("/alerts/test-email")
def send_test_alert_email(
    elder_name: str = Query(default="Mummy", min_length=1, max_length=80),
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
    notifier: AlertNotifier = Depends(get_alert_notifier_dependency),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Send a test family alert email via Resend for the selected elder profile."""
    if memory_store is None:
        raise HTTPException(status_code=503, detail="Database is not configured.")
    recipient, contact_name = memory_store.get_elder_alert_target(
        elder_name=elder_name,
        fallback_email=settings.alert_fallback_email,
    )
    if not recipient:
        return {
            "sent": False,
            "recipient": None,
            "reason": "Save a family alert email on this elder profile first.",
        }
    result = notifier.send_alert_email(
        EmailAlertPayload(
            elder_name=elder_name,
            recipient_email=recipient,
            family_contact_name=contact_name,
            alert_type="test_alert",
            severity="warning",
            message=f"Test email alert configured cleanly for {elder_name}.",
        )
    )
    return {
        "sent": result.sent,
        "recipient": recipient,
        "reason": result.reason,
        "message_id": result.message_id,
    }
