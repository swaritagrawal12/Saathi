"""API routes for Family <-> Elder two-device pairing codes and linked devices."""

from datetime import datetime
import logging
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.pairing.service import PairingStore, PostgresPairingStore

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pairing", tags=["pairing"])


class CreatePairingCodeRequest(BaseModel):
    elder_name: str = Field(min_length=1, max_length=80)
    ttl_minutes: int = Field(default=15, ge=1, le=60)


class PairingCodeOut(BaseModel):
    id: str
    elder_id: str
    elder_name: str
    code: str
    status: str
    expires_at: datetime


class ClaimPairingCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=16)
    device_role: Literal["elder", "family"] = "elder"
    device_label: str = Field(default="Elder Phone", min_length=1, max_length=80)


class ClaimPairingCodeOut(BaseModel):
    device_id: str
    device_token: str
    device_role: Literal["elder", "family"]
    device_label: str
    elder_id: str
    elder_name: str
    paired_at: datetime


class PairedDeviceSummaryOut(BaseModel):
    id: str
    device_role: Literal["elder", "family"]
    device_label: str
    last_seen_at: datetime
    created_at: datetime


class ElderPairingStatusOut(BaseModel):
    elder_id: str
    elder_name: str
    active_code: PairingCodeOut | None = None
    linked_elder_devices: list[PairedDeviceSummaryOut] = Field(default_factory=list)
    linked_family_devices: list[PairedDeviceSummaryOut] = Field(default_factory=list)


class PairedDeviceVerifyOut(BaseModel):
    paired: bool
    device_id: str | None = None
    device_role: Literal["elder", "family"] | None = None
    device_label: str | None = None
    elder_id: str | None = None
    elder_name: str | None = None


class RevokeDeviceOut(BaseModel):
    revoked: bool
    device_id: str


def get_pairing_store_dependency(
    settings: Settings = Depends(get_settings),
) -> PairingStore | None:
    if not settings.database_url:
        return None
    return PostgresPairingStore(settings.database_url)


@router.post("/codes", response_model=PairingCodeOut)
def create_pairing_code(
    payload: CreatePairingCodeRequest,
    store: PairingStore | None = Depends(get_pairing_store_dependency),
) -> PairingCodeOut:
    if store is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    try:
        result = store.create_pairing_code(
            elder_name=payload.elder_name,
            ttl_minutes=payload.ttl_minutes,
        )
    except Exception as exc:
        logger.exception("Failed creating pairing code")
        raise HTTPException(status_code=502, detail=f"Failed creating pairing code: {exc}") from exc
    if result is None:
        raise HTTPException(status_code=404, detail=f"Elder '{payload.elder_name}' not found.")
    return PairingCodeOut(**result)


@router.post("/claim", response_model=ClaimPairingCodeOut)
def claim_pairing_code(
    payload: ClaimPairingCodeRequest,
    store: PairingStore | None = Depends(get_pairing_store_dependency),
) -> ClaimPairingCodeOut:
    if store is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    try:
        claimed = store.claim_pairing_code(
            code=payload.code,
            device_role=payload.device_role,
            device_label=payload.device_label,
        )
    except Exception as exc:
        logger.exception("Failed claiming pairing code")
        raise HTTPException(status_code=502, detail=f"Failed claiming pairing code: {exc}") from exc
    if claimed is None:
        raise HTTPException(status_code=404, detail="Invalid or expired 6-digit pairing code.")
    return ClaimPairingCodeOut(**claimed)


@router.get("/status", response_model=ElderPairingStatusOut)
def get_pairing_status(
    elder_name: str = Query(min_length=1, max_length=80),
    store: PairingStore | None = Depends(get_pairing_store_dependency),
) -> ElderPairingStatusOut:
    if store is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    try:
        status = store.get_elder_pairing_status(elder_name=elder_name)
    except Exception as exc:
        logger.exception("Failed fetching pairing status")
        raise HTTPException(status_code=502, detail=f"Failed fetching pairing status: {exc}") from exc
    if status is None:
        raise HTTPException(status_code=404, detail=f"Elder '{elder_name}' not found.")
    return ElderPairingStatusOut(**status)


@router.get("/me", response_model=PairedDeviceVerifyOut)
def verify_paired_device(
    device_token: str | None = Query(default=None),
    x_saathi_device_token: str | None = Header(default=None, alias="X-Saathi-Device-Token"),
    store: PairingStore | None = Depends(get_pairing_store_dependency),
) -> PairedDeviceVerifyOut:
    token = (x_saathi_device_token or device_token or "").strip()
    if store is None or not token:
        return PairedDeviceVerifyOut(paired=False)
    try:
        resolved = store.resolve_device_token(device_token=token, touch=True)
    except Exception:
        logger.warning("Paired device verification failed", exc_info=True)
        return PairedDeviceVerifyOut(paired=False)
    if resolved is None:
        return PairedDeviceVerifyOut(paired=False)
    return PairedDeviceVerifyOut(
        paired=True,
        device_id=resolved["device_id"],
        device_role=resolved["device_role"],
        device_label=resolved["device_label"],
        elder_id=resolved["elder_id"],
        elder_name=resolved["elder_name"],
    )


@router.post("/devices/{device_id}/revoke", response_model=RevokeDeviceOut)
def revoke_paired_device(
    device_id: str,
    store: PairingStore | None = Depends(get_pairing_store_dependency),
) -> RevokeDeviceOut:
    if store is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    revoked = store.revoke_device(device_id=device_id)
    if not revoked:
        raise HTTPException(status_code=404, detail="Active paired device not found.")
    return RevokeDeviceOut(revoked=True, device_id=device_id)
