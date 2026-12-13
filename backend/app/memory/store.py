from dataclasses import dataclass, replace
import hashlib
import hmac
import json
import logging
import secrets
from typing import Any, Protocol
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from app.agent.prompt import ElderProfile, MemoryPack, build_system_prompt
from app.alerts.email import (
    AlertNotifier,
    EmailAlertPayload,
    extract_recipient_email,
)
from app.extractor.schema import CallExtraction
from app.memory.embeddings import EmbeddingClient, format_vector
from app.trends.engine import (
    CallSignalSample,
    TrendAnalysisResult,
    analyze_14d_trends,
)


def estimate_tokens(text: str) -> int:
    """Approximate token count (~4 characters per token for English/Hinglish)."""
    return max(1, (len(text) + 3) // 4)


def _is_valid_uuid(value: str) -> bool:
    try:
        UUID(value)
        return True
    except (ValueError, TypeError):
        return False


def hash_family_pin(pin: str) -> str:
    """Hash a 4-6 digit Family Access PIN using salted PBKDF2-HMAC-SHA256."""
    cleaned = (pin or "").strip()
    if not cleaned.isdigit() or not (4 <= len(cleaned) <= 6):
        raise ValueError("Family PIN must be 4 to 6 digits.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", cleaned.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def verify_family_pin(pin: str, stored_hash: str | None) -> bool:
    """Verify a candidate PIN against a stored PBKDF2 hash in constant time."""
    cleaned = (pin or "").strip()
    if not cleaned or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", cleaned.encode("utf-8"), salt, 120_000)
    return hmac.compare_digest(candidate, expected)


def trim_memory_pack_to_budget(
    pack: MemoryPack,
    max_tokens: int = 1000,
) -> MemoryPack:
    """Keep the rendered memory pack + prompt overhead bounded under max_tokens.

    Priority order (highest kept last):
    1. Elder profile + open follow-ups (always preserved as core call goals)
    2. Last 3 call summaries
    3. Older semantic memories (trimmed first when approaching budget)
    """
    relevant = list(pack.relevant_memories)
    summaries = list(pack.recent_summaries)
    followups = list(pack.open_followups)

    def _pack_tokens(rel: list[str], sums: list[str], fups: list[str]) -> int:
        candidate = replace(
            pack,
            relevant_memories=rel,
            recent_summaries=sums,
            open_followups=fups,
        )
        # Measure only the dynamic memory section + goals overhead
        rendered = build_system_prompt(memory_pack=candidate, todays_goals=fups)
        memory_section = rendered.split("MEMORY PACK (for this call):", 1)[-1]
        return estimate_tokens(memory_section)

    while relevant and _pack_tokens(relevant, summaries, followups) > max_tokens:
        relevant.pop()
    while summaries and _pack_tokens(relevant, summaries, followups) > max_tokens:
        summaries.pop()
    while len(followups) > 1 and _pack_tokens(relevant, summaries, followups) > max_tokens:
        followups.pop()

    return replace(
        pack,
        relevant_memories=relevant,
        recent_summaries=summaries,
        open_followups=followups,
    )


@dataclass(frozen=True)
class MemoryRow:
    id: str
    elder_id: str
    fact: str
    type: str
    status: str


class MemoryStore(Protocol):
    """Persistence contract for loading and updating elder memory."""

    def load_memory_pack(
        self,
        *,
        elder_name: str,
        family_contact_name: str = "Swarit",
        query_embedding: list[float] | None = None,
        max_tokens: int = 1000,
    ) -> MemoryPack:
        """Load profile, last 3 summaries, open follow-ups, and top-5 relevant memories."""
        ...

    def save_call(
        self,
        *,
        elder_name: str,
        transcript: list[dict[str, str]],
        summary: str | None = None,
        status: str = "done",
    ) -> str | None:
        """Persist a completed or in-progress call transcript."""
        ...

    def close_followup(self, memory_id: str) -> None:
        """Mark an open follow-up memory as closed once addressed."""
        ...

    def save_call_extraction(
        self,
        *,
        elder_name: str,
        family_contact_name: str,
        transcript: list[dict[str, str]],
        duration_seconds: int | None,
        extraction: CallExtraction,
        embedder: EmbeddingClient | None = None,
    ) -> str | None:
        """Persist call, extracted signals, closed follow-ups, and new memories."""
        ...


class PostgresMemoryStore:
    """Supabase Postgres + pgvector implementation of MemoryStore."""

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL is missing.")
        self._database_url = database_url

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._database_url, row_factory=dict_row, connect_timeout=5)

    def load_memory_pack(
        self,
        *,
        elder_name: str,
        family_contact_name: str = "Swarit",
        query_embedding: list[float] | None = None,
        max_tokens: int = 1000,
    ) -> MemoryPack:
        with self._connect() as conn:
            elder = conn.execute(
                """
                select id, name, preferred_language, medicines, interests, family_contacts, consent_date
                from public.elders
                where lower(name) = lower(%s)
                order by created_at asc
                limit 1
                """,
                (elder_name,),
            ).fetchone()

            if not elder:
                return MemoryPack(
                    profile=ElderProfile(
                        name=elder_name,
                        family_contact_name=family_contact_name,
                    )
                )

            elder_id = elder["id"]
            contacts = elder["family_contacts"] or []
            primary_contact = (
                contacts[0].get("name", family_contact_name)
                if contacts and isinstance(contacts[0], dict)
                else family_contact_name
            )

            profile = ElderProfile(
                name=elder["name"],
                preferred_language=elder["preferred_language"] or "Hinglish",
                family_contact_name=primary_contact,
                medicines=list(elder["medicines"] or []),
                interests=list(elder["interests"] or []),
                consent_granted=elder.get("consent_date") is not None,
            )

            summary_rows = conn.execute(
                """
                select summary
                from public.calls
                where elder_id = %s
                  and summary is not null
                  and summary <> ''
                order by started_at desc
                limit 3
                """,
                (elder_id,),
            ).fetchall()
            recent_summaries = [row["summary"] for row in summary_rows]

            reminder_rows = conn.execute(
                """
                select instruction, category
                from public.elder_reminders
                where elder_id = %s
                  and status = 'scheduled'
                order by remind_at asc nulls last, created_at desc
                limit 5
                """,
                (elder_id,),
            ).fetchall()

            followup_rows = conn.execute(
                """
                select fact
                from public.memories
                where elder_id = %s
                  and type = 'follow_up'
                  and status = 'open'
                order by last_confirmed desc
                limit 5
                """,
                (elder_id,),
            ).fetchall()
            open_followups = [
                f"Family reminder ({row['category']}): {row['instruction']}"
                for row in reminder_rows
            ] + [row["fact"] for row in followup_rows]

            if query_embedding is not None:
                vec_literal = format_vector(query_embedding)
                memory_rows = conn.execute(
                    """
                    select fact
                    from public.memories
                    where elder_id = %s
                      and type in ('profile', 'event')
                      and status = 'open'
                      and embedding is not null
                    order by embedding <=> %s::extensions.vector
                    limit 5
                    """,
                    (elder_id, vec_literal),
                ).fetchall()
            else:
                memory_rows = []

            if not memory_rows:
                memory_rows = conn.execute(
                    """
                    select fact
                    from public.memories
                    where elder_id = %s
                      and type in ('profile', 'event')
                      and status = 'open'
                    order by last_confirmed desc
                    limit 5
                    """,
                    (elder_id,),
                ).fetchall()

            relevant_memories = [row["fact"] for row in memory_rows]

        pack = MemoryPack(
            profile=profile,
            recent_summaries=recent_summaries,
            open_followups=open_followups,
            relevant_memories=relevant_memories,
        )
        return trim_memory_pack_to_budget(pack, max_tokens=max_tokens)

    def save_call(
        self,
        *,
        elder_name: str,
        transcript: list[dict[str, str]],
        summary: str | None = None,
        status: str = "done",
    ) -> str | None:
        with self._connect() as conn:
            elder = conn.execute(
                "select id from public.elders where lower(name) = lower(%s) limit 1",
                (elder_name,),
            ).fetchone()
            if not elder:
                return None
            row = conn.execute(
                """
                insert into public.calls (elder_id, transcript, summary, status)
                values (%s, %s::jsonb, %s, %s)
                returning id::text as id
                """,
                (elder["id"], json.dumps(transcript), summary, status),
            ).fetchone()
            conn.commit()
            return row["id"] if row else None

    def close_followup(self, memory_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "update public.memories set status = 'closed', last_confirmed = now() where id = %s",
                (memory_id,),
            )
            conn.commit()

    def fade_stale_memories(self, elder_id: str, days: int = 30) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                update public.memories
                set status = 'faded'
                where elder_id = %s
                  and type = 'event'
                  and status = 'open'
                  and last_confirmed < now() - make_interval(days => %s)
                """,
                (elder_id, days),
            )
            conn.commit()
            return cur.rowcount or 0

    def list_memories_without_embedding(self) -> list[MemoryRow]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                select id::text as id, elder_id::text as elder_id, fact, type, status
                from public.memories
                where embedding is null
                """
            ).fetchall()
            return [MemoryRow(**row) for row in rows]

    def set_memory_embedding(self, memory_id: str, embedding: list[float]) -> None:
        with self._connect() as conn:
            conn.execute(
                "update public.memories set embedding = %s::extensions.vector where id = %s",
                (format_vector(embedding), memory_id),
            )
            conn.commit()

    def save_call_extraction(
        self,
        *,
        elder_name: str,
        family_contact_name: str = "Swarit",
        transcript: list[dict[str, str]],
        duration_seconds: int | None,
        extraction: CallExtraction,
        embedder: EmbeddingClient | None = None,
        notifier: AlertNotifier | None = None,
        fallback_email: str = "",
    ) -> str | None:
        with self._connect() as conn:
            elder = conn.execute(
                "select id, name, family_contacts from public.elders where lower(name) = lower(%s) limit 1",
                (elder_name,),
            ).fetchone()
            if not elder:
                elder = conn.execute(
                    """
                    insert into public.elders (name, family_contacts, consent_date)
                    values (%s, %s::jsonb, now())
                    returning id, name, family_contacts
                    """,
                    (
                        elder_name,
                        json.dumps([{"name": family_contact_name, "relation": "family"}]),
                    ),
                ).fetchone()

            elder_id = elder["id"]
            resolved_elder_name = elder.get("name") or elder_name
            elder_contacts = list(elder.get("family_contacts") or [])
            call_row = conn.execute(
                """
                insert into public.calls (elder_id, duration_seconds, transcript, summary, status)
                values (%s, %s, %s::jsonb, %s, 'done')
                returning id::text as id
                """,
                (elder_id, duration_seconds, json.dumps(transcript), extraction.summary),
            ).fetchone()
            call_id = call_row["id"]

            conn.execute(
                """
                insert into public.call_signals (
                  call_id, elder_id, mood, mood_reason, sleep, meals, meds_taken,
                  pain_sites, confusion_markers, red_flags, daily_activities, elder_needs,
                  evidence_quotes, confidence
                )
                values (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s)
                """,
                (
                    call_id,
                    elder_id,
                    extraction.mood,
                    extraction.mood_reason,
                    extraction.sleep,
                    extraction.meals,
                    extraction.meds_taken,
                    json.dumps(extraction.pain_sites),
                    json.dumps(extraction.confusion_markers),
                    json.dumps(extraction.red_flags),
                    json.dumps([a.model_dump() for a in extraction.daily_activities]),
                    json.dumps([n.model_dump() for n in extraction.elder_needs]),
                    json.dumps(extraction.evidence_quotes.model_dump(exclude_none=True)),
                    extraction.confidence,
                ),
            )

            if extraction.red_flags:
                alert_message = "; ".join(extraction.red_flags)
                conn.execute(
                    """
                    insert into public.alerts (
                      elder_id, type, severity, message, evidence_call_ids, status
                    )
                    values (%s, 'red_flag', 'critical', %s, array[%s::uuid], 'open')
                    """,
                    (elder_id, alert_message, call_id),
                )

            for need in extraction.elder_needs:
                existing_need = conn.execute(
                    """
                    select id
                    from public.elder_needs
                    where elder_id = %s
                      and status = 'open'
                      and lower(item) = lower(%s)
                    limit 1
                    """,
                    (elder_id, need.item.strip()),
                ).fetchone()
                if existing_need:
                    conn.execute(
                        """
                        update public.elder_needs
                        set call_id = %s,
                            category = %s,
                            urgency = %s,
                            quote = coalesce(%s, quote),
                            updated_at = now()
                        where id = %s
                        """,
                        (call_id, need.category, need.urgency, need.quote, existing_need["id"]),
                    )
                else:
                    conn.execute(
                        """
                        insert into public.elder_needs (
                          elder_id, call_id, item, category, urgency, quote, status
                        )
                        values (%s, %s, %s, %s, %s, %s, 'open')
                        """,
                        (
                            elder_id,
                            call_id,
                            need.item.strip(),
                            need.category,
                            need.urgency,
                            need.quote,
                        ),
                    )

            for fact in extraction.closed_followups:
                cleaned = fact.strip()
                conn.execute(
                    """
                    update public.memories
                    set status = 'closed', last_confirmed = now()
                    where elder_id = %s
                      and type = 'follow_up'
                      and status = 'open'
                      and lower(fact) = lower(%s)
                    """,
                    (elder_id, cleaned),
                )
                # Strip 'Family reminder (cat): ' prefix when matching one-time scheduled reminders
                reminder_text = cleaned.split(": ", 1)[1] if cleaned.lower().startswith("family reminder (") and ": " in cleaned else cleaned
                conn.execute(
                    """
                    update public.elder_reminders
                    set status = 'completed', updated_at = now()
                    where elder_id = %s
                      and status = 'scheduled'
                      and recurrence = 'once'
                      and lower(instruction) = lower(%s)
                    """,
                    (elder_id, reminder_text),
                )

            for mem in extraction.new_memories:
                vec_str = None
                if embedder is not None:
                    try:
                        vec_str = format_vector(embedder.embed(mem.fact))
                    except Exception:
                        vec_str = None
                conn.execute(
                    """
                    insert into public.memories (elder_id, fact, type, status, embedding)
                    values (%s, %s, %s, 'open', %s::extensions.vector)
                    """,
                    (elder_id, mem.fact, mem.type, vec_str),
                )

            conn.commit()
            if extraction.red_flags and notifier is not None:
                recipient = extract_recipient_email(elder_contacts, fallback_email)
                if recipient:
                    contact_name = (
                        str(elder_contacts[0].get("name") or family_contact_name)
                        if elder_contacts and isinstance(elder_contacts[0], dict)
                        else family_contact_name
                    )
                    notifier.send_alert_email(
                        EmailAlertPayload(
                            elder_name=resolved_elder_name,
                            recipient_email=recipient,
                            family_contact_name=contact_name,
                            alert_type="red_flag",
                            severity="critical",
                            message="; ".join(extraction.red_flags),
                            call_id=call_id,
                        )
                    )
            try:
                self._persist_trends_for_elder_id(
                    elder_id=elder_id,
                    notifier=notifier,
                    fallback_email=fallback_email,
                )
            except Exception:
                logging.getLogger(__name__).warning(
                    "Failed to recompute 14-day trends for elder %s", elder_id, exc_info=True
                )
            return call_id

    def _fetch_14d_samples(
        self, conn: psycopg.Connection[dict[str, Any]], elder_id: Any
    ) -> list[CallSignalSample]:
        rows = conn.execute(
            """
            select
              c.id::text as call_id,
              c.started_at,
              c.status,
              s.mood,
              s.sleep,
              s.meals,
              s.meds_taken,
              coalesce(s.pain_sites, '[]'::jsonb) as pain_sites,
              coalesce(s.confusion_markers, '[]'::jsonb) as confusion_markers
            from public.calls c
            left join public.call_signals s on s.call_id = c.id
            where c.elder_id = %s
              and c.started_at >= now() - interval '14 days'
            order by c.started_at desc
            """,
            (elder_id,),
        ).fetchall()
        return [
            CallSignalSample(
                call_id=row["call_id"],
                started_at=row["started_at"],
                status=row["status"] or "done",
                mood=row["mood"],
                sleep=row["sleep"],
                meals=row["meals"],
                meds_taken=row["meds_taken"],
                pain_sites=list(row["pain_sites"] or []),
                confusion_markers=list(row["confusion_markers"] or []),
            )
            for row in rows
        ]

    @staticmethod
    def _serialize_baselines(
        analysis: TrendAnalysisResult, updated_at_map: dict[str, Any]
    ) -> list[dict[str, Any]]:
        return [
            {
                "signal": b.signal,
                "label": b.label,
                "avg_14d": b.avg_14d,
                "spread": b.spread,
                "recent_avg": b.recent_avg,
                "sample_count": b.sample_count,
                "status": b.status,
                "unit": b.unit,
                "note": b.note,
                "updated_at": updated_at_map.get(b.signal),
            }
            for b in analysis.baselines
        ]

    def _persist_trends_for_elder_id(
        self,
        *,
        elder_id: Any,
        notifier: AlertNotifier | None = None,
        fallback_email: str = "",
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            elder_row = conn.execute(
                "select name, family_contacts from public.elders where id = %s",
                (elder_id,),
            ).fetchone()
            samples = self._fetch_14d_samples(conn, elder_id)
            analysis = analyze_14d_trends(samples)
            updated_at_map: dict[str, Any] = {}
            alerts_to_email: list[tuple[str, str, str]] = []

            for b in analysis.baselines:
                row = conn.execute(
                    """
                    insert into public.baselines (elder_id, signal, avg_14d, spread, updated_at)
                    values (%s, %s, %s, %s, now())
                    on conflict (elder_id, signal) do update
                      set avg_14d = excluded.avg_14d,
                          spread = excluded.spread,
                          updated_at = excluded.updated_at
                    returning updated_at
                    """,
                    (elder_id, b.signal, b.avg_14d, b.spread),
                ).fetchone()
                if row:
                    updated_at_map[b.signal] = row["updated_at"]

            for alert in analysis.alerts:
                valid_call_uuids = [cid for cid in alert.evidence_call_ids if _is_valid_uuid(cid)]
                existing = conn.execute(
                    """
                    select id, severity
                    from public.alerts
                    where elder_id = %s
                      and type = %s
                      and status = 'open'
                    order by created_at desc
                    limit 1
                    """,
                    (elder_id, alert.type),
                ).fetchone()
                if existing:
                    escalated = (
                        existing["severity"] != "critical" and alert.severity == "critical"
                    )
                    conn.execute(
                        """
                        update public.alerts
                        set severity = %s,
                            message = %s,
                            evidence_call_ids = %s::uuid[]
                        where id = %s
                        """,
                        (alert.severity, alert.message, valid_call_uuids, existing["id"]),
                    )
                    if escalated:
                        alerts_to_email.append((alert.type, alert.severity, alert.message))
                else:
                    conn.execute(
                        """
                        insert into public.alerts (
                          elder_id, type, severity, message, evidence_call_ids, status
                        )
                        values (%s, %s, %s, %s, %s::uuid[], 'open')
                        """,
                        (
                            elder_id,
                            alert.type,
                            alert.severity,
                            alert.message,
                            valid_call_uuids,
                        ),
                    )
                    if alert.severity in ("warning", "critical"):
                        alerts_to_email.append((alert.type, alert.severity, alert.message))

            conn.commit()
            if alerts_to_email and notifier is not None and elder_row is not None:
                contacts = list(elder_row.get("family_contacts") or [])
                recipient = extract_recipient_email(contacts, fallback_email)
                if recipient:
                    contact_name = (
                        str(contacts[0].get("name") or "Family")
                        if contacts and isinstance(contacts[0], dict)
                        else "Family"
                    )
                    for a_type, a_sev, a_msg in alerts_to_email:
                        notifier.send_alert_email(
                            EmailAlertPayload(
                                elder_name=elder_row["name"],
                                recipient_email=recipient,
                                family_contact_name=contact_name,
                                alert_type=a_type,
                                severity=a_sev,
                                message=a_msg,
                            )
                        )
            return self._serialize_baselines(analysis, updated_at_map)

    def recompute_trends_for_elder(self, *, elder_name: str) -> list[dict[str, Any]] | None:
        with self._connect() as conn:
            elder = conn.execute(
                "select id from public.elders where lower(name) = lower(%s) order by created_at asc limit 1",
                (elder_name.strip(),),
            ).fetchone()
        if not elder:
            return None
        return self._persist_trends_for_elder_id(elder_id=elder["id"])

    def get_dashboard_snapshot(self, *, elder_name: str, limit: int = 14) -> dict[str, Any]:
        with self._connect() as conn:
            elder = conn.execute(
                """
                select
                  id::text as id,
                  name,
                  preferred_language,
                  call_time,
                  medicines,
                  interests,
                  family_contacts,
                  avatar_url,
                  phone,
                  consent_date,
                  (family_pin_hash is not null and family_pin_hash <> '') as has_family_pin
                from public.elders
                where lower(name) = lower(%s)
                order by created_at asc
                limit 1
                """,
                (elder_name,),
            ).fetchone()
            if not elder:
                return {
                    "elder": None,
                    "calls": [],
                    "memories": [],
                    "alerts": [],
                    "needs": [],
                    "reminders": [],
                    "baselines": [],
                }

            calls = conn.execute(
                """
                select
                  c.id::text as id,
                  c.started_at,
                  c.duration_seconds,
                  c.summary,
                  c.status,
                  s.mood,
                  s.mood_reason,
                  s.sleep,
                  s.meals,
                  s.meds_taken,
                  coalesce(s.pain_sites, '[]'::jsonb) as pain_sites,
                  coalesce(s.confusion_markers, '[]'::jsonb) as confusion_markers,
                  coalesce(s.red_flags, '[]'::jsonb) as red_flags,
                  coalesce(s.daily_activities, '[]'::jsonb) as daily_activities,
                  coalesce(s.elder_needs, '[]'::jsonb) as elder_needs,
                  coalesce(s.evidence_quotes, '{}'::jsonb) as evidence_quotes,
                  s.confidence
                from public.calls c
                left join public.call_signals s on s.call_id = c.id
                where c.elder_id = %s
                order by c.started_at desc
                limit %s
                """,
                (elder["id"], limit),
            ).fetchall()

            memories = conn.execute(
                """
                select id::text as id, fact, type, status, first_seen, last_confirmed
                from public.memories
                where elder_id = %s and status = 'open'
                order by last_confirmed desc
                limit 15
                """,
                (elder["id"],),
            ).fetchall()

            alerts = conn.execute(
                """
                select
                  id::text as id,
                  type,
                  severity,
                  message,
                  coalesce(evidence_call_ids, '{}')::text[] as evidence_call_ids,
                  status,
                  created_at
                from public.alerts
                where elder_id = %s
                order by case when status = 'open' then 0 else 1 end, created_at desc
                limit 15
                """,
                (elder["id"],),
            ).fetchall()

            baseline_rows = conn.execute(
                """
                select signal, updated_at
                from public.baselines
                where elder_id = %s
                """,
                (elder["id"],),
            ).fetchall()
            updated_at_map = {r["signal"]: r["updated_at"] for r in baseline_rows}
            samples_14d = self._fetch_14d_samples(conn, elder["id"])
            baselines = self._serialize_baselines(
                analyze_14d_trends(samples_14d), updated_at_map
            )

            needs = conn.execute(
                """
                select
                  id::text as id,
                  call_id::text as call_id,
                  item,
                  category,
                  urgency,
                  quote,
                  status,
                  created_at,
                  updated_at
                from public.elder_needs
                where elder_id = %s
                order by case when status = 'open' then 0 else 1 end,
                         case when urgency = 'urgent' then 0 else 1 end,
                         created_at desc
                limit 30
                """,
                (elder["id"],),
            ).fetchall()

            reminders = conn.execute(
                """
                select
                  id::text as id,
                  instruction,
                  category,
                  remind_at,
                  recurrence,
                  status,
                  created_at,
                  updated_at
                from public.elder_reminders
                where elder_id = %s
                order by case when status = 'scheduled' then 0 else 1 end,
                         remind_at asc nulls last,
                         created_at desc
                limit 25
                """,
                (elder["id"],),
            ).fetchall()

            return {
                "elder": elder,
                "calls": calls,
                "memories": memories,
                "alerts": alerts,
                "needs": needs,
                "reminders": reminders,
                "baselines": baselines,
            }

    def list_elders(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            return conn.execute(
                """
                select
                  id::text as id,
                  name,
                  preferred_language,
                  call_time,
                  medicines,
                  interests,
                  family_contacts,
                  avatar_url,
                  phone,
                  consent_date,
                  (family_pin_hash is not null and family_pin_hash <> '') as has_family_pin
                from public.elders
                order by created_at asc
                """
            ).fetchall()

    def create_elder(
        self,
        *,
        name: str,
        preferred_language: str = "Hinglish",
        call_time: str = "10:00",
        medicines: list[str] | None = None,
        interests: list[str] | None = None,
        family_contacts: list[dict[str, Any]] | None = None,
        avatar_url: str | None = None,
        phone: str | None = None,
        consent_granted: bool = True,
        family_pin: str | None = None,
    ) -> dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Elder profile name cannot be blank.")
        clean_phone = phone.strip() if phone and phone.strip() else None
        pin_hash = hash_family_pin(family_pin) if family_pin and family_pin.strip() else None
        with self._connect() as conn:
            existing = conn.execute(
                "select id from public.elders where lower(name) = lower(%s) limit 1",
                (clean_name,),
            ).fetchone()
            if existing:
                raise ValueError(f"Profile '{clean_name}' already exists.")

            row = conn.execute(
                """
                insert into public.elders (
                  name, preferred_language, call_time, medicines, interests,
                  family_contacts, avatar_url, phone, consent_date, family_pin_hash
                )
                values (%s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, case when %s then now() else null end, %s)
                returning
                  id::text as id,
                  name,
                  preferred_language,
                  call_time,
                  medicines,
                  interests,
                  family_contacts,
                  avatar_url,
                  phone,
                  consent_date,
                  (family_pin_hash is not null and family_pin_hash <> '') as has_family_pin
                """,
                (
                    clean_name,
                    preferred_language,
                    call_time,
                    json.dumps(medicines or []),
                    json.dumps(interests or []),
                    json.dumps(family_contacts or []),
                    avatar_url,
                    clean_phone,
                    consent_granted,
                    pin_hash,
                ),
            ).fetchone()
            conn.commit()
            return row

    def update_elder_profile(
        self,
        *,
        elder_id: str,
        avatar_url: str | None = None,
        preferred_language: str | None = None,
        call_time: str | None = None,
        medicines: list[str] | None = None,
        interests: list[str] | None = None,
        phone: str | None = None,
        consent_granted: bool | None = None,
        family_alert_email: str | None = None,
        family_pin: str | None = None,
    ) -> dict[str, Any] | None:
        if not _is_valid_uuid(elder_id):
            return None
        pin_hash = hash_family_pin(family_pin) if family_pin is not None and family_pin.strip() else None
        with self._connect() as conn:
            set_clauses: list[str] = []
            params: list[Any] = []

            if avatar_url is not None:
                set_clauses.append("avatar_url = %s")
                params.append(avatar_url)
            if preferred_language is not None:
                set_clauses.append("preferred_language = %s")
                params.append(preferred_language)
            if call_time is not None:
                set_clauses.append("call_time = %s")
                params.append(call_time)
            if medicines is not None:
                set_clauses.append("medicines = %s::jsonb")
                params.append(json.dumps(medicines))
            if interests is not None:
                set_clauses.append("interests = %s::jsonb")
                params.append(json.dumps(interests))
            if phone is not None:
                clean_phone = phone.strip() or None
                set_clauses.append("phone = %s")
                params.append(clean_phone)
            if family_alert_email is not None:
                existing_row = conn.execute(
                    "select family_contacts from public.elders where id = %s::uuid",
                    (elder_id,),
                ).fetchone()
                if not existing_row:
                    return None
                contacts = list(existing_row.get("family_contacts") or [])
                clean_email = family_alert_email.strip()
                if contacts and isinstance(contacts[0], dict):
                    updated_first = dict(contacts[0])
                    if clean_email:
                        updated_first["email"] = clean_email
                    else:
                        updated_first.pop("email", None)
                    contacts[0] = updated_first
                elif clean_email:
                    contacts = [{"name": "Family", "relation": "family", "email": clean_email}]
                set_clauses.append("family_contacts = %s::jsonb")
                params.append(json.dumps(contacts))
            if pin_hash is not None:
                set_clauses.append("family_pin_hash = %s")
                params.append(pin_hash)
            if consent_granted is True:
                set_clauses.append("consent_date = coalesce(consent_date, now())")
            elif consent_granted is False:
                set_clauses.append("consent_date = null")

            if not set_clauses:
                row = conn.execute(
                    """
                    select
                      id::text as id,
                      name,
                      preferred_language,
                      call_time,
                      medicines,
                      interests,
                      family_contacts,
                      avatar_url,
                      phone,
                      consent_date,
                      (family_pin_hash is not null and family_pin_hash <> '') as has_family_pin
                    from public.elders
                    where id = %s::uuid
                    """,
                    (elder_id,),
                ).fetchone()
                return row

            params.append(elder_id)
            row = conn.execute(
                f"""
                update public.elders
                set {", ".join(set_clauses)}
                where id = %s::uuid
                returning
                  id::text as id,
                  name,
                  preferred_language,
                  call_time,
                  medicines,
                  interests,
                  family_contacts,
                  avatar_url,
                  phone,
                  consent_date,
                  (family_pin_hash is not null and family_pin_hash <> '') as has_family_pin
                """,
                tuple(params),
            ).fetchone()
            conn.commit()
            return row

    def verify_elder_family_pin(self, *, elder_name: str, pin: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                select id::text as id, name, family_pin_hash
                from public.elders
                where lower(name) = lower(%s)
                order by created_at asc
                limit 1
                """,
                (elder_name.strip(),),
            ).fetchone()
            if not row:
                return None
            stored_hash = row.get("family_pin_hash")
            has_pin = bool(stored_hash and str(stored_hash).strip())
            return {
                "elder_id": row["id"],
                "elder_name": row["name"],
                "has_pin": has_pin,
                "verified": verify_family_pin(pin, stored_hash) if has_pin else False,
            }

    def get_elder_alert_target(
        self, *, elder_name: str, fallback_email: str = ""
    ) -> tuple[str | None, str]:
        with self._connect() as conn:
            elder = conn.execute(
                "select family_contacts from public.elders where lower(name) = lower(%s) order by created_at asc limit 1",
                (elder_name.strip(),),
            ).fetchone()
        contacts = list(elder.get("family_contacts") or []) if elder else []
        recipient = extract_recipient_email(contacts, fallback_email)
        contact_name = (
            str(contacts[0].get("name") or "Family")
            if contacts and isinstance(contacts[0], dict)
            else "Family"
        )
        return recipient, contact_name

    def create_reminder(
        self,
        *,
        elder_name: str,
        instruction: str,
        category: str = "routine",
        remind_at: Any | None = None,
        recurrence: str = "once",
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            elder = conn.execute(
                "select id from public.elders where lower(name) = lower(%s) order by created_at asc limit 1",
                (elder_name.strip(),),
            ).fetchone()
            if not elder:
                return None

            row = conn.execute(
                """
                insert into public.elder_reminders (
                  elder_id, instruction, category, remind_at, recurrence, status
                )
                values (%s, %s, %s, %s, %s, 'scheduled')
                returning
                  id::text as id,
                  instruction,
                  category,
                  remind_at,
                  recurrence,
                  status,
                  created_at,
                  updated_at
                """,
                (elder["id"], instruction.strip(), category, remind_at, recurrence),
            ).fetchone()
            conn.commit()
            return row

    def update_reminder_status(self, *, reminder_id: str, status: str) -> bool:
        if not _is_valid_uuid(reminder_id):
            return False
        with self._connect() as conn:
            row = conn.execute(
                """
                update public.elder_reminders
                set status = %s, updated_at = now()
                where id = %s::uuid
                returning id
                """,
                (status, reminder_id),
            ).fetchone()
            conn.commit()
            return row is not None

    def update_need_status(self, *, need_id: str, status: str) -> bool:
        if not _is_valid_uuid(need_id):
            return False
        with self._connect() as conn:
            row = conn.execute(
                """
                update public.elder_needs
                set status = %s, updated_at = now()
                where id = %s::uuid
                returning id
                """,
                (status, need_id),
            ).fetchone()
            conn.commit()
            return row is not None

    def update_alert_status(self, *, alert_id: str, status: str) -> bool:
        if not _is_valid_uuid(alert_id):
            return False
        with self._connect() as conn:
            row = conn.execute(
                """
                update public.alerts
                set status = %s
                where id = %s::uuid
                returning id
                """,
                (status, alert_id),
            ).fetchone()
            conn.commit()
            return row is not None

    def record_live_safety_alert(
        self,
        *,
        elder_name: str,
        severity: str,
        message: str,
    ) -> bool:
        """Persist an urgent mid-call alert immediately, deduplicating recent duplicates."""
        with self._connect() as conn:
            elder = conn.execute(
                "select id from public.elders where lower(name) = lower(%s) order by created_at asc limit 1",
                (elder_name.strip(),),
            ).fetchone()
            if not elder:
                return False

            existing = conn.execute(
                """
                select id
                from public.alerts
                where elder_id = %s
                  and type = 'live_emergency'
                  and status = 'open'
                  and created_at >= now() - interval '30 minutes'
                order by created_at desc
                limit 1
                """,
                (elder["id"],),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    update public.alerts
                    set severity = %s, message = %s
                    where id = %s
                    """,
                    (severity, message, existing["id"]),
                )
            else:
                conn.execute(
                    """
                    insert into public.alerts (
                      elder_id, type, severity, message, evidence_call_ids, status
                    )
                    values (%s, 'live_emergency', %s, %s, '{}', 'open')
                    """,
                    (elder["id"], severity, message),
                )
            conn.commit()
            return True
