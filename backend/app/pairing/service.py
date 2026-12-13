"""Two-device pairing codes and registered device tokens for Family <-> Elder sync."""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any, Protocol

import psycopg
from psycopg.rows import dict_row

from app.memory.store import _is_valid_uuid


def hash_device_token(token: str) -> str:
    """Return deterministic SHA-256 hex digest of a paired device token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_pairing_code(raw: str) -> str:
    """Strip spaces, hyphens, and formatting from a 6-digit pairing code."""
    return "".join(ch for ch in (raw or "") if ch.isdigit())


class PairingStore(Protocol):
    """Persistence contract for 6-digit pairing codes and paired devices."""

    def create_pairing_code(
        self,
        *,
        elder_name: str,
        ttl_minutes: int = 15,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        ...

    def claim_pairing_code(
        self,
        *,
        code: str,
        device_role: str = "elder",
        device_label: str = "Elder Phone",
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        ...

    def resolve_device_token(
        self,
        *,
        device_token: str,
        touch: bool = True,
    ) -> dict[str, Any] | None:
        ...

    def get_elder_pairing_status(
        self,
        *,
        elder_name: str,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        ...

    def revoke_device(self, *, device_id: str) -> bool:
        ...


class PostgresPairingStore:
    """Supabase Postgres store for Family <-> Elder device pairing."""

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL is missing.")
        self._database_url = database_url

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._database_url, row_factory=dict_row, connect_timeout=5)

    def create_pairing_code(
        self,
        *,
        elder_name: str,
        ttl_minutes: int = 15,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        now = now_utc or datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=max(1, min(ttl_minutes, 60)))
        with self._connect() as conn:
            elder = conn.execute(
                """
                select id, name
                from public.elders
                where lower(name) = lower(%s)
                order by created_at asc
                limit 1
                """,
                (elder_name.strip(),),
            ).fetchone()
            if not elder:
                return None

            conn.execute(
                """
                update public.elder_pairing_codes
                set status = 'revoked'
                where elder_id = %s
                  and status = 'active'
                """,
                (elder["id"],),
            )

            created_row: dict[str, Any] | None = None
            for _ in range(6):
                code = f"{secrets.randbelow(900000) + 100000}"
                conflict = conn.execute(
                    """
                    select id
                    from public.elder_pairing_codes
                    where code = %s and status = 'active'
                    limit 1
                    """,
                    (code,),
                ).fetchone()
                if conflict:
                    continue
                created_row = conn.execute(
                    """
                    insert into public.elder_pairing_codes (
                      elder_id, code, status, created_by_role, expires_at
                    )
                    values (%s, %s, 'active', 'family', %s)
                    returning id, code, status, expires_at, created_at
                    """,
                    (elder["id"], code, expires_at),
                ).fetchone()
                break

            if not created_row:
                raise RuntimeError("Could not allocate a unique 6-digit pairing code.")
            conn.commit()

        return {
            "id": str(created_row["id"]),
            "elder_id": str(elder["id"]),
            "elder_name": elder["name"],
            "code": created_row["code"],
            "status": created_row["status"],
            "expires_at": created_row["expires_at"],
        }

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
        role = "family" if device_role == "family" else "elder"
        label = (device_label or ("Family Phone" if role == "family" else "Elder Phone")).strip()[:80]
        now = now_utc or datetime.now(timezone.utc)

        with self._connect() as conn:
            code_row = conn.execute(
                """
                select pc.id, pc.elder_id, pc.expires_at, e.name as elder_name
                from public.elder_pairing_codes pc
                join public.elders e on e.id = pc.elder_id
                where pc.code = %s
                  and pc.status = 'active'
                limit 1
                """,
                (digits,),
            ).fetchone()
            if not code_row:
                return None

            if code_row["expires_at"] <= now:
                conn.execute(
                    """
                    update public.elder_pairing_codes
                    set status = 'expired'
                    where id = %s
                    """,
                    (code_row["id"],),
                )
                conn.commit()
                return None

            raw_token = secrets.token_urlsafe(32)
            token_hash = hash_device_token(raw_token)
            device_row = conn.execute(
                """
                insert into public.paired_devices (
                  elder_id, device_role, device_label, device_token_hash, active, last_seen_at
                )
                values (%s, %s, %s, %s, true, %s)
                returning id, elder_id, device_role, device_label, created_at, last_seen_at
                """,
                (code_row["elder_id"], role, label, token_hash, now),
            ).fetchone()
            assert device_row is not None

            conn.execute(
                """
                update public.elder_pairing_codes
                set status = 'claimed',
                    claimed_at = %s,
                    claimed_device_id = %s
                where id = %s
                """,
                (now, device_row["id"], code_row["id"]),
            )
            conn.commit()

        return {
            "device_id": str(device_row["id"]),
            "device_token": raw_token,
            "device_role": device_row["device_role"],
            "device_label": device_row["device_label"],
            "elder_id": str(device_row["elder_id"]),
            "elder_name": code_row["elder_name"],
            "paired_at": device_row["created_at"],
        }

    def resolve_device_token(
        self,
        *,
        device_token: str,
        touch: bool = True,
    ) -> dict[str, Any] | None:
        cleaned = (device_token or "").strip()
        if not cleaned:
            return None
        token_hash = hash_device_token(cleaned)
        with self._connect() as conn:
            row = conn.execute(
                """
                select pd.id, pd.elder_id, pd.device_role, pd.device_label, pd.active,
                       pd.last_seen_at, pd.created_at, e.name as elder_name
                from public.paired_devices pd
                join public.elders e on e.id = pd.elder_id
                where pd.device_token_hash = %s
                  and pd.active = true
                limit 1
                """,
                (token_hash,),
            ).fetchone()
            if not row:
                return None
            if touch:
                conn.execute(
                    """
                    update public.paired_devices
                    set last_seen_at = now()
                    where id = %s
                    """,
                    (row["id"],),
                )
                conn.commit()
        return {
            "device_id": str(row["id"]),
            "elder_id": str(row["elder_id"]),
            "elder_name": row["elder_name"],
            "device_role": row["device_role"],
            "device_label": row["device_label"],
            "active": bool(row["active"]),
            "last_seen_at": row["last_seen_at"],
        }

    def get_elder_pairing_status(
        self,
        *,
        elder_name: str,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        now = now_utc or datetime.now(timezone.utc)
        with self._connect() as conn:
            elder = conn.execute(
                """
                select id, name
                from public.elders
                where lower(name) = lower(%s)
                order by created_at asc
                limit 1
                """,
                (elder_name.strip(),),
            ).fetchone()
            if not elder:
                return None

            conn.execute(
                """
                update public.elder_pairing_codes
                set status = 'expired'
                where elder_id = %s
                  and status = 'active'
                  and expires_at <= %s
                """,
                (elder["id"], now),
            )

            active_code = conn.execute(
                """
                select id, code, status, expires_at
                from public.elder_pairing_codes
                where elder_id = %s
                  and status = 'active'
                order by created_at desc
                limit 1
                """,
                (elder["id"],),
            ).fetchone()

            devices = conn.execute(
                """
                select id, device_role, device_label, active, last_seen_at, created_at
                from public.paired_devices
                where elder_id = %s
                  and active = true
                order by last_seen_at desc
                limit 20
                """,
                (elder["id"],),
            ).fetchall()
            conn.commit()

        elder_devices = [
            {
                "id": str(d["id"]),
                "device_role": d["device_role"],
                "device_label": d["device_label"],
                "last_seen_at": d["last_seen_at"],
                "created_at": d["created_at"],
            }
            for d in devices
            if d["device_role"] == "elder"
        ]
        family_devices = [
            {
                "id": str(d["id"]),
                "device_role": d["device_role"],
                "device_label": d["device_label"],
                "last_seen_at": d["last_seen_at"],
                "created_at": d["created_at"],
            }
            for d in devices
            if d["device_role"] == "family"
        ]
        return {
            "elder_id": str(elder["id"]),
            "elder_name": elder["name"],
            "active_code": (
                {
                    "id": str(active_code["id"]),
                    "elder_id": str(elder["id"]),
                    "elder_name": elder["name"],
                    "code": active_code["code"],
                    "status": active_code["status"],
                    "expires_at": active_code["expires_at"],
                }
                if active_code
                else None
            ),
            "linked_elder_devices": elder_devices,
            "linked_family_devices": family_devices,
        }

    def revoke_device(self, *, device_id: str) -> bool:
        if not _is_valid_uuid(device_id):
            return False
        with self._connect() as conn:
            row = conn.execute(
                """
                update public.paired_devices
                set active = false
                where id = %s::uuid
                  and active = true
                returning id
                """,
                (device_id,),
            ).fetchone()
            conn.commit()
        return row is not None
