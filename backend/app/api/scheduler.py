"""API routes for Saathi's automated outbound call scheduler."""

from datetime import datetime
from html import escape
import logging
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.alerts.email import AlertNotifier
from app.api.chat import get_alert_notifier_dependency
from app.api.pairing import get_pairing_store_dependency
from app.config import Settings, get_settings
from app.pairing.service import PairingStore
from app.scheduler.dispatchers import OutboundDispatcher, get_outbound_dispatcher
from app.scheduler.service import PostgresSchedulerStore, SchedulerService, SchedulerStore

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/scheduler", tags=["scheduler"])


class ScheduledJobOut(BaseModel):
    id: str
    elder_id: str
    elder_name: str
    schedule_date_ist: str
    scheduled_for: datetime
    kind: str
    channel: str
    status: str
    attempt_count: int = 0
    reminder_instruction: str | None = None
    external_call_sid: str | None = None
    dispatched_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None


class SchedulerJobsResponse(BaseModel):
    scheduler_enabled: bool
    channel_mode: str
    poll_seconds: int
    grace_minutes: int
    jobs: list[ScheduledJobOut] = Field(default_factory=list)


class SchedulerTickResponse(BaseModel):
    ran_at: datetime
    planned_count: int
    dispatched_count: int
    missed_count: int
    skipped_no_consent_count: int
    errors: list[str] = Field(default_factory=list)


class TriggerNowRequest(BaseModel):
    elder_name: str = Field(min_length=1, max_length=80)
    instruction: str | None = Field(default=None, max_length=240)


class RingingStatusResponse(BaseModel):
    ringing: bool
    job: ScheduledJobOut | None = None


class AnswerJobRequest(BaseModel):
    call_id: str | None = Field(default=None, max_length=80)


def get_scheduler_store_dependency(
    settings: Settings = Depends(get_settings),
) -> SchedulerStore | None:
    if not settings.database_url:
        return None
    return PostgresSchedulerStore(settings.database_url)


def get_dispatcher_dependency(
    settings: Settings = Depends(get_settings),
) -> OutboundDispatcher:
    return get_outbound_dispatcher(settings)


@router.get("/jobs", response_model=SchedulerJobsResponse)
def list_scheduler_jobs(
    elder_name: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    store: SchedulerStore | None = Depends(get_scheduler_store_dependency),
    settings: Settings = Depends(get_settings),
) -> SchedulerJobsResponse:
    if store is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    try:
        rows = store.list_jobs(elder_name=elder_name, limit=limit)
    except Exception as exc:
        logger.exception("Failed to list scheduled call jobs")
        raise HTTPException(status_code=502, detail=f"Scheduler query failed: {exc}") from exc
    return SchedulerJobsResponse(
        scheduler_enabled=settings.scheduler_enabled,
        channel_mode=settings.scheduler_channel,
        poll_seconds=settings.scheduler_poll_seconds,
        grace_minutes=settings.scheduler_grace_minutes,
        jobs=[ScheduledJobOut(**r) for r in rows],
    )


@router.post("/tick", response_model=SchedulerTickResponse)
def run_scheduler_tick(
    grace_minutes: int | None = Query(default=None, ge=1, le=180),
    store: SchedulerStore | None = Depends(get_scheduler_store_dependency),
    dispatcher: OutboundDispatcher = Depends(get_dispatcher_dependency),
    notifier: AlertNotifier = Depends(get_alert_notifier_dependency),
    settings: Settings = Depends(get_settings),
) -> SchedulerTickResponse:
    if store is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    service = SchedulerService(
        store=store,
        dispatcher=dispatcher,
        grace_minutes=grace_minutes or settings.scheduler_grace_minutes,
        notifier=notifier,
        fallback_email=settings.alert_fallback_email,
    )
    try:
        summary = service.tick()
    except Exception as exc:
        logger.exception("Scheduler tick failed")
        raise HTTPException(status_code=502, detail=f"Scheduler tick failed: {exc}") from exc
    return SchedulerTickResponse(
        ran_at=summary.ran_at,
        planned_count=summary.planned_count,
        dispatched_count=summary.dispatched_count,
        missed_count=summary.missed_count,
        skipped_no_consent_count=summary.skipped_no_consent_count,
        errors=summary.errors,
    )


@router.post("/trigger-now", response_model=ScheduledJobOut)
def trigger_manual_ring(
    payload: TriggerNowRequest,
    store: SchedulerStore | None = Depends(get_scheduler_store_dependency),
    dispatcher: OutboundDispatcher = Depends(get_dispatcher_dependency),
) -> ScheduledJobOut:
    if store is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    try:
        job = store.trigger_manual_ring(
            elder_name=payload.elder_name,
            dispatcher=dispatcher,
            instruction=payload.instruction,
        )
    except Exception as exc:
        logger.exception("Failed triggering outbound ring")
        raise HTTPException(status_code=502, detail=f"Failed triggering outbound ring: {exc}") from exc
    if job is None:
        raise HTTPException(status_code=404, detail=f"Elder '{payload.elder_name}' not found.")
    return ScheduledJobOut(**job)


@router.get("/ringing", response_model=RingingStatusResponse)
def get_ringing_status(
    elder_name: str | None = Query(default=None, max_length=80),
    device_token: str | None = Query(default=None),
    x_saathi_device_token: str | None = Header(default=None, alias="X-Saathi-Device-Token"),
    store: SchedulerStore | None = Depends(get_scheduler_store_dependency),
    pairing_store: PairingStore | None = Depends(get_pairing_store_dependency),
) -> RingingStatusResponse:
    if store is None:
        return RingingStatusResponse(ringing=False, job=None)

    target_elder_name = (elder_name or "").strip()
    token = (x_saathi_device_token or device_token or "").strip()
    if token and pairing_store is not None:
        try:
            resolved = pairing_store.resolve_device_token(device_token=token, touch=True)
        except Exception:
            logger.warning("Device token resolution failed on /scheduler/ringing", exc_info=True)
            resolved = None
        if resolved is None:
            return RingingStatusResponse(ringing=False, job=None)
        if resolved.get("device_role") != "elder":
            # Family devices never ring when an outbound call is assigned to an elder.
            return RingingStatusResponse(ringing=False, job=None)
        target_elder_name = resolved.get("elder_name") or target_elder_name

    if not target_elder_name:
        return RingingStatusResponse(ringing=False, job=None)
    try:
        job = store.get_ringing_job(elder_name=target_elder_name)
    except Exception:
        logger.warning("Ringing check fell back quietly for %s", target_elder_name, exc_info=True)
        return RingingStatusResponse(ringing=False, job=None)
    if job is None:
        return RingingStatusResponse(ringing=False, job=None)
    return RingingStatusResponse(ringing=True, job=ScheduledJobOut(**job))


@router.post("/jobs/{job_id}/answer", response_model=ScheduledJobOut)
def answer_scheduled_job(
    job_id: str,
    payload: AnswerJobRequest | None = None,
    store: SchedulerStore | None = Depends(get_scheduler_store_dependency),
) -> ScheduledJobOut:
    if store is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    job = store.answer_job(job_id=job_id, call_id=payload.call_id if payload else None)
    if job is None:
        raise HTTPException(status_code=404, detail="Scheduled call job not found.")
    return ScheduledJobOut(**job)


@router.post("/jobs/{job_id}/dismiss", response_model=ScheduledJobOut)
def dismiss_scheduled_job(
    job_id: str,
    store: SchedulerStore | None = Depends(get_scheduler_store_dependency),
) -> ScheduledJobOut:
    if store is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    job = store.dismiss_job(job_id=job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Scheduled call job not found.")
    return ScheduledJobOut(**job)


@router.post("/twiml/{job_id}")
def render_twiml(job_id: str) -> Response:
    """Return Hinglish TwiML greeting script for optional Twilio outbound phone calls."""
    _ = job_id
    prompt_line = escape(
        "Namaste! Aapki AI saathi Noor bol rahi hoon. "
        "Kripya apna Saathi app khol kar aaj ki gupshup shuru karein. Dhanyavaad."
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<Response><Say language="hi-IN">{prompt_line}</Say></Response>'
    )
    return Response(content=xml, media_type="application/xml")
