from dataclasses import dataclass, replace
import json
from typing import Any, Protocol

import psycopg
from psycopg.rows import dict_row

from app.agent.prompt import ElderProfile, MemoryPack, build_system_prompt
from app.extractor.schema import CallExtraction
from app.memory.embeddings import EmbeddingClient, format_vector


def estimate_tokens(text: str) -> int:
    """Approximate token count (~4 characters per token for English/Hinglish)."""
    return max(1, (len(text) + 3) // 4)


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
                select id, name, preferred_language, medicines, interests, family_contacts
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
            open_followups = [row["fact"] for row in followup_rows]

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
    ) -> str | None:
        with self._connect() as conn:
            elder = conn.execute(
                "select id from public.elders where lower(name) = lower(%s) limit 1",
                (elder_name,),
            ).fetchone()
            if not elder:
                elder = conn.execute(
                    """
                    insert into public.elders (name, family_contacts, consent_date)
                    values (%s, %s::jsonb, now())
                    returning id
                    """,
                    (
                        elder_name,
                        json.dumps([{"name": family_contact_name, "relation": "family"}]),
                    ),
                ).fetchone()

            elder_id = elder["id"]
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
                  call_id, elder_id, mood, sleep, meals, meds_taken,
                  pain_sites, confusion_markers, red_flags, evidence_quotes, confidence
                )
                values (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s)
                """,
                (
                    call_id,
                    elder_id,
                    extraction.mood,
                    extraction.sleep,
                    extraction.meals,
                    extraction.meds_taken,
                    json.dumps(extraction.pain_sites),
                    json.dumps(extraction.confusion_markers),
                    json.dumps(extraction.red_flags),
                    json.dumps(extraction.evidence_quotes.model_dump(exclude_none=True)),
                    extraction.confidence,
                ),
            )

            for fact in extraction.closed_followups:
                conn.execute(
                    """
                    update public.memories
                    set status = 'closed', last_confirmed = now()
                    where elder_id = %s
                      and type = 'follow_up'
                      and status = 'open'
                      and lower(fact) = lower(%s)
                    """,
                    (elder_id, fact.strip()),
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
            return call_id

    def get_dashboard_snapshot(self, *, elder_name: str, limit: int = 14) -> dict[str, Any]:
        with self._connect() as conn:
            elder = conn.execute(
                """
                select id::text as id, name, preferred_language, call_time, medicines, interests, family_contacts
                from public.elders
                where lower(name) = lower(%s)
                limit 1
                """,
                (elder_name,),
            ).fetchone()
            if not elder:
                return {"elder": None, "calls": [], "memories": [], "alerts": []}

            calls = conn.execute(
                """
                select
                  c.id::text as id,
                  c.started_at,
                  c.duration_seconds,
                  c.summary,
                  c.status,
                  s.mood,
                  s.sleep,
                  s.meals,
                  s.meds_taken,
                  s.pain_sites,
                  s.confusion_markers,
                  s.red_flags,
                  s.evidence_quotes,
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
                select id::text as id, type, severity, message, status, created_at
                from public.alerts
                where elder_id = %s
                order by created_at desc
                limit 10
                """,
                (elder["id"],),
            ).fetchall()

            return {
                "elder": elder,
                "calls": calls,
                "memories": memories,
                "alerts": alerts,
            }
