"""Automated outbound call scheduler planning, dispatching, and missed-call tracking."""

from dataclasses import dataclass, field
from datetime import date, datetime, time as dt_time, timedelta, timezone
import logging
import re
from typing import Any, Protocol
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row

from app.alerts.email import AlertNotifier
from app.memory.store import PostgresMemoryStore, _is_valid_uuid
from app.scheduler.dispatchers import OutboundCallTarget, OutboundDispatcher

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
_CALL_TIME_RE = re.compile(r"^\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*$", re.IGNORECASE)


def parse_call_time_to_ist_datetime(call_time: str | None, target_date: date) -> datetime:
    """Parse an elder's call_time string (e.g. '10:00', '7:30 PM') into IST datetime."""
    hour = 10
    minute = 0
    if call_time:
        match = _CALL_TIME_RE.match(call_time)
        if match:
            parsed_hour = int(match.group(1))
            parsed_min = int(match.group(2) or "0")
            meridiem = (match.group(3) or "").lower()
            if meridiem == "pm" and parsed_hour < 12:
                parsed_hour += 12
            elif meridiem == "am" and parsed_hour == 12:
                parsed_hour = 0
            if 0 <= parsed_hour <= 23 and 0 <= parsed_min <= 59:
                hour = parsed_hour
                minute = parsed_min
    return datetime.combine(target_date, dt_time(hour, minute), tzinfo=IST)


@dataclass(frozen=True)
class SchedulerTickSummary:
    """Result summary for one automated scheduler pass."""

    ran_at: datetime
    planned_count: int = 0
    dispatched_count: int = 0
    missed_count: int = 0
    skipped_no_consent_count: int = 0
    errors: list[str] = field(default_factory=list)


class SchedulerStore(Protocol):
    """Persistence contract for outbound scheduled calls."""

    def plan_due_calls(self, *, now_utc: datetime) -> tuple[int, int]:
        """Plan due daily check-ins & scheduled reminders; return (planned, skipped_no_consent)."""
        ...

    def dispatch_due_jobs(
        self,
        *,
        dispatcher: OutboundDispatcher,
        now_utc: datetime,
    ) -> tuple[int, list[str]]:
        """Dispatch due pending jobs; return (dispatched_count, errors)."""
        ...

    def expire_unanswered_jobs(
        self,
        *,
        now_utc: datetime,
        grace_minutes: int,
        notifier: AlertNotifier | None = None,
        fallback_email: str = "",
    ) -> int:
        """Mark stale ringing jobs missed, insert missed call logs, and recompute trends."""
        ...

    def list_jobs(self, *, elder_name: str | None = None, limit: int = 15) -> list[dict[str, Any]]:
        """List recent and upcoming scheduled call jobs."""
        ...

    def get_ringing_job(self, *, elder_name: str) -> dict[str, Any] | None:
        """Return the currently ringing outbound job for the elder screen, if any."""
        ...

    def trigger_manual_ring(
        self,
        *,
        elder_name: str,
        dispatcher: OutboundDispatcher,
        instruction: str | None = None,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Queue and immediately ring an elder's Saathi app/phone on family demand."""
        ...

    def answer_job(self, *, job_id: str, call_id: str | None = None) -> dict[str, Any] | None:
        """Mark an active ringing/pending job as answered."""
        ...

    def dismiss_job(self, *, job_id: str) -> dict[str, Any] | None:
        """Dismiss/cancel a ringing or pending job without logging an automated call."""
        ...


class PostgresSchedulerStore:
    """Supabase Postgres backing store for automated call scheduling."""

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL is missing.")
        self._database_url = database_url

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._database_url, row_factory=dict_row, connect_timeout=5)

    def _contact_name(self, contacts: Any) -> str:
        if isinstance(contacts, list) and contacts and isinstance(contacts[0], dict):
            return str(contacts[0].get("name") or "Family")
        return "Family"

    def plan_due_calls(self, *, now_utc: datetime) -> tuple[int, int]:
        now_ist = now_utc.astimezone(IST)
        today_ist = now_ist.date()
        day_start_utc = datetime.combine(today_ist, dt_time(0, 0), tzinfo=IST).astimezone(timezone.utc)
        day_end_utc = day_start_utc + timedelta(days=1)
        planned = 0
        skipped_no_consent = 0

        with self._connect() as conn:
            elders = conn.execute(
                """
                select id, name, preferred_language, call_time, family_contacts, phone, consent_date
                from public.elders
                order by created_at asc
                """
            ).fetchall()

            for elder in elders:
                elder_id = elder["id"]
                scheduled_ist = parse_call_time_to_ist_datetime(elder.get("call_time"), today_ist)
                scheduled_utc = scheduled_ist.astimezone(timezone.utc)

                # If an answered call already completed today (IST), record daily slot as already satisfied.
                done_today = conn.execute(
                    """
                    select id
                    from public.calls
                    where elder_id = %s
                      and status = 'done'
                      and started_at >= %s
                      and started_at < %s
                    order by started_at desc
                    limit 1
                    """,
                    (elder_id, day_start_utc, day_end_utc),
                ).fetchone()

                if elder.get("consent_date") is None:
                    inserted = conn.execute(
                        """
                        insert into public.scheduled_calls (
                          elder_id, schedule_date_ist, scheduled_for, kind, channel, status
                        )
                        values (%s, %s, %s, 'daily_checkin', 'in_app', 'skipped_no_consent')
                        on conflict do nothing
                        returning id
                        """,
                        (elder_id, today_ist, scheduled_utc),
                    ).fetchone()
                    if inserted:
                        skipped_no_consent += 1
                    continue

                if done_today:
                    conn.execute(
                        """
                        insert into public.scheduled_calls (
                          elder_id, schedule_date_ist, scheduled_for, kind, channel, status,
                          completed_at, call_id
                        )
                        values (%s, %s, %s, 'daily_checkin', 'in_app', 'answered', now(), %s)
                        on conflict do nothing
                        """,
                        (elder_id, today_ist, scheduled_utc, done_today["id"]),
                    )
                    continue

                row = conn.execute(
                    """
                    insert into public.scheduled_calls (
                      elder_id, schedule_date_ist, scheduled_for, kind, channel, status
                    )
                    values (%s, %s, %s, 'daily_checkin', 'in_app', 'pending')
                    on conflict do nothing
                    returning id
                    """,
                    (elder_id, today_ist, scheduled_utc),
                ).fetchone()
                if row:
                    planned += 1

            # Plan any due elder_reminders (one-time or daily recurrence)
            reminders = conn.execute(
                """
                select r.id, r.elder_id, r.instruction, r.remind_at, r.recurrence, e.consent_date
                from public.elder_reminders r
                join public.elders e on e.id = r.elder_id
                where r.status = 'scheduled'
                  and r.remind_at is not null
                  and e.consent_date is not null
                """
            ).fetchall()

            for rem in reminders:
                raw_remind_at: datetime = rem["remind_at"]
                if raw_remind_at.tzinfo is None:
                    raw_remind_at = raw_remind_at.replace(tzinfo=timezone.utc)
                remind_ist = raw_remind_at.astimezone(IST)
                if rem.get("recurrence") == "daily":
                    target_ist = datetime.combine(today_ist, remind_ist.time(), tzinfo=IST)
                    target_utc = target_ist.astimezone(timezone.utc)
                    sched_date = today_ist
                else:
                    target_utc = raw_remind_at.astimezone(timezone.utc)
                    sched_date = remind_ist.date()

                if target_utc <= now_utc + timedelta(minutes=5):
                    rem_row = conn.execute(
                        """
                        insert into public.scheduled_calls (
                          elder_id, reminder_id, schedule_date_ist, scheduled_for,
                          kind, channel, status, reminder_instruction
                        )
                        values (%s, %s, %s, %s, 'reminder_call', 'in_app', 'pending', %s)
                        on conflict do nothing
                        returning id
                        """,
                        (
                            rem["elder_id"],
                            rem["id"],
                            sched_date,
                            target_utc,
                            rem["instruction"],
                        ),
                    ).fetchone()
                    if rem_row:
                        planned += 1

            conn.commit()
        return planned, skipped_no_consent

    def dispatch_due_jobs(
        self,
        *,
        dispatcher: OutboundDispatcher,
        now_utc: datetime,
    ) -> tuple[int, list[str]]:
        dispatched = 0
        errors: list[str] = []

        with self._connect() as conn:
            due_rows = conn.execute(
                """
                select
                  sc.id::text as job_id,
                  sc.elder_id::text as elder_id,
                  sc.kind,
                  sc.reminder_instruction,
                  e.name as elder_name,
                  e.preferred_language,
                  e.family_contacts,
                  e.phone
                from public.scheduled_calls sc
                join public.elders e on e.id = sc.elder_id
                where sc.status = 'pending'
                  and sc.scheduled_for <= %s
                order by sc.scheduled_for asc
                limit 25
                for update of sc skip locked
                """,
                (now_utc,),
            ).fetchall()

            for row in due_rows:
                target = OutboundCallTarget(
                    job_id=row["job_id"],
                    elder_id=row["elder_id"],
                    elder_name=row["elder_name"],
                    preferred_language=row.get("preferred_language") or "Hinglish",
                    family_contact_name=self._contact_name(row.get("family_contacts")),
                    phone=row.get("phone"),
                    kind=row["kind"],
                    reminder_instruction=row.get("reminder_instruction"),
                )
                outcome = dispatcher.dispatch(target)
                if outcome.accepted:
                    conn.execute(
                        """
                        update public.scheduled_calls
                        set status = 'ringing',
                            channel = %s,
                            attempt_count = attempt_count + 1,
                            external_call_sid = %s,
                            error_message = null,
                            dispatched_at = %s,
                            updated_at = now()
                        where id = %s::uuid
                        """,
                        (outcome.channel, outcome.external_call_sid, now_utc, row["job_id"]),
                    )
                    dispatched += 1
                else:
                    errors.append(f"{row['elder_name']}: {outcome.detail}")
                    conn.execute(
                        """
                        update public.scheduled_calls
                        set error_message = %s,
                            updated_at = now()
                        where id = %s::uuid
                        """,
                        (outcome.detail[:240], row["job_id"]),
                    )
            conn.commit()
        return dispatched, errors

    def expire_unanswered_jobs(
        self,
        *,
        now_utc: datetime,
        grace_minutes: int,
        notifier: AlertNotifier | None = None,
        fallback_email: str = "",
    ) -> int:
        cutoff = now_utc - timedelta(minutes=max(1, grace_minutes))
        missed_elder_ids: list[Any] = []
        missed_count = 0

        with self._connect() as conn:
            stale_rows = conn.execute(
                """
                select id::text as job_id, elder_id, kind, scheduled_for
                from public.scheduled_calls
                where status = 'ringing'
                  and dispatched_at is not null
                  and dispatched_at <= %s
                for update skip locked
                """,
                (cutoff,),
            ).fetchall()

            for row in stale_rows:
                linked_call_id = None
                if row["kind"] == "daily_checkin":
                    call_row = conn.execute(
                        """
                        insert into public.calls (elder_id, started_at, transcript, summary, status)
                        values (%s, %s, '[]'::jsonb, 'Automated daily check-in went unanswered.', 'missed')
                        returning id
                        """,
                        (row["elder_id"], row["scheduled_for"]),
                    ).fetchone()
                    if call_row:
                        linked_call_id = call_row["id"]
                    missed_elder_ids.append(row["elder_id"])

                conn.execute(
                    """
                    update public.scheduled_calls
                    set status = 'missed',
                        completed_at = %s,
                        call_id = coalesce(%s, call_id),
                        updated_at = now()
                    where id = %s::uuid
                    """,
                    (now_utc, linked_call_id, row["job_id"]),
                )
                missed_count += 1
            conn.commit()

        if missed_elder_ids:
            mem_store = PostgresMemoryStore(self._database_url)
            for elder_id in dict.fromkeys(missed_elder_ids):
                try:
                    mem_store._persist_trends_for_elder_id(
                        elder_id=elder_id,
                        notifier=notifier,
                        fallback_email=fallback_email,
                    )
                except Exception:
                    logger.warning("Failed recomputing trends after missed call", exc_info=True)
        return missed_count

    def _serialize_job_row(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "elder_id": str(row["elder_id"]),
            "elder_name": row["elder_name"],
            "schedule_date_ist": str(row["schedule_date_ist"]),
            "scheduled_for": row["scheduled_for"],
            "kind": row["kind"],
            "channel": row["channel"],
            "status": row["status"],
            "attempt_count": int(row.get("attempt_count") or 0),
            "reminder_instruction": row.get("reminder_instruction"),
            "external_call_sid": row.get("external_call_sid"),
            "dispatched_at": row.get("dispatched_at"),
            "completed_at": row.get("completed_at"),
            "error_message": row.get("error_message"),
        }

    def list_jobs(self, *, elder_name: str | None = None, limit: int = 15) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if elder_name and elder_name.strip():
                rows = conn.execute(
                    """
                    select sc.*, e.name as elder_name
                    from public.scheduled_calls sc
                    join public.elders e on e.id = sc.elder_id
                    where lower(e.name) = lower(%s)
                    order by sc.scheduled_for desc, sc.created_at desc
                    limit %s
                    """,
                    (elder_name.strip(), limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    select sc.*, e.name as elder_name
                    from public.scheduled_calls sc
                    join public.elders e on e.id = sc.elder_id
                    order by sc.scheduled_for desc, sc.created_at desc
                    limit %s
                    """,
                    (limit,),
                ).fetchall()
        return [self._serialize_job_row(r) for r in rows]

    def get_ringing_job(self, *, elder_name: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                select sc.*, e.name as elder_name
                from public.scheduled_calls sc
                join public.elders e on e.id = sc.elder_id
                where lower(e.name) = lower(%s)
                  and sc.status = 'ringing'
                order by sc.dispatched_at desc nulls last, sc.created_at desc
                limit 1
                """,
                (elder_name.strip(),),
            ).fetchone()
        return self._serialize_job_row(row) if row else None

    def trigger_manual_ring(
        self,
        *,
        elder_name: str,
        dispatcher: OutboundDispatcher,
        instruction: str | None = None,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        now = now_utc or datetime.now(timezone.utc)
        today_ist = now.astimezone(IST).date()

        with self._connect() as conn:
            elder = conn.execute(
                """
                select id, name, preferred_language, family_contacts, phone, consent_date
                from public.elders
                where lower(name) = lower(%s)
                order by created_at asc
                limit 1
                """,
                (elder_name.strip(),),
            ).fetchone()
            if not elder:
                return None

            row = conn.execute(
                """
                insert into public.scheduled_calls (
                  elder_id, schedule_date_ist, scheduled_for, kind, channel, status, reminder_instruction
                )
                values (%s, %s, %s, 'manual_ring', 'in_app', 'pending', %s)
                returning *, %s::text as elder_name
                """,
                (
                    elder["id"],
                    today_ist,
                    now,
                    instruction.strip() if instruction and instruction.strip() else None,
                    elder["name"],
                ),
            ).fetchone()
            assert row is not None
            job_id = str(row["id"])
            target = OutboundCallTarget(
                job_id=job_id,
                elder_id=str(elder["id"]),
                elder_name=elder["name"],
                preferred_language=elder.get("preferred_language") or "Hinglish",
                family_contact_name=self._contact_name(elder.get("family_contacts")),
                phone=elder.get("phone"),
                kind="manual_ring",
                reminder_instruction=row.get("reminder_instruction"),
            )
            outcome = dispatcher.dispatch(target)
            updated = conn.execute(
                """
                update public.scheduled_calls
                set status = %s,
                    channel = %s,
                    attempt_count = attempt_count + 1,
                    external_call_sid = %s,
                    dispatched_at = %s,
                    error_message = %s,
                    updated_at = now()
                where id = %s::uuid
                returning *, %s::text as elder_name
                """,
                (
                    "ringing" if outcome.accepted else "pending",
                    outcome.channel,
                    outcome.external_call_sid,
                    now if outcome.accepted else None,
                    None if outcome.accepted else outcome.detail[:240],
                    row["id"],
                    elder["name"],
                ),
            ).fetchone()
            conn.commit()
        return self._serialize_job_row(updated) if updated else None

    def answer_job(self, *, job_id: str, call_id: str | None = None) -> dict[str, Any] | None:
        if not _is_valid_uuid(job_id):
            return None
        valid_call_id = call_id if call_id and _is_valid_uuid(call_id) else None
        with self._connect() as conn:
            row = conn.execute(
                """
                update public.scheduled_calls sc
                set status = 'answered',
                    completed_at = now(),
                    call_id = coalesce(%s::uuid, sc.call_id),
                    updated_at = now()
                from public.elders e
                where sc.id = %s::uuid
                  and e.id = sc.elder_id
                returning sc.*, e.name as elder_name
                """,
                (valid_call_id, job_id),
            ).fetchone()
            if row and row.get("reminder_id"):
                conn.execute(
                    """
                    update public.elder_reminders
                    set status = case when recurrence = 'once' then 'completed' else status end,
                        updated_at = now()
                    where id = %s
                    """,
                    (row["reminder_id"],),
                )
            conn.commit()
        return self._serialize_job_row(row) if row else None

    def dismiss_job(self, *, job_id: str) -> dict[str, Any] | None:
        if not _is_valid_uuid(job_id):
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                update public.scheduled_calls sc
                set status = 'cancelled',
                    completed_at = now(),
                    updated_at = now()
                from public.elders e
                where sc.id = %s::uuid
                  and e.id = sc.elder_id
                returning sc.*, e.name as elder_name
                """,
                (job_id,),
            ).fetchone()
            conn.commit()
        return self._serialize_job_row(row) if row else None


class SchedulerService:
    """High-level coordinator running plan -> dispatch -> missed-call expiration."""

    def __init__(
        self,
        *,
        store: SchedulerStore,
        dispatcher: OutboundDispatcher,
        grace_minutes: int = 20,
        notifier: AlertNotifier | None = None,
        fallback_email: str = "",
    ) -> None:
        self._store = store
        self._dispatcher = dispatcher
        self._grace_minutes = grace_minutes
        self._notifier = notifier
        self._fallback_email = fallback_email

    def tick(self, *, now_utc: datetime | None = None) -> SchedulerTickSummary:
        now = now_utc or datetime.now(timezone.utc)
        planned, skipped_no_consent = self._store.plan_due_calls(now_utc=now)
        dispatched, errors = self._store.dispatch_due_jobs(
            dispatcher=self._dispatcher,
            now_utc=now,
        )
        missed = self._store.expire_unanswered_jobs(
            now_utc=now,
            grace_minutes=self._grace_minutes,
            notifier=self._notifier,
            fallback_email=self._fallback_email,
        )
        return SchedulerTickSummary(
            ran_at=now,
            planned_count=planned,
            dispatched_count=dispatched,
            missed_count=missed,
            skipped_no_consent_count=skipped_no_consent,
            errors=errors,
        )
