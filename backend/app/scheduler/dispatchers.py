"""Pluggable outbound call dispatchers (in-app live ring & optional Twilio voice)."""

from dataclasses import dataclass
import logging
from typing import Protocol

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OutboundCallTarget:
    """Target elder and check-in metadata for an outbound ring/call."""

    job_id: str
    elder_id: str
    elder_name: str
    preferred_language: str
    family_contact_name: str
    phone: str | None
    kind: str
    reminder_instruction: str | None = None


@dataclass(frozen=True)
class DispatchOutcome:
    """Result returned by a channel dispatcher when initiating an outbound call."""

    accepted: bool
    channel: str
    external_call_sid: str | None = None
    detail: str = ""


class OutboundDispatcher(Protocol):
    """Contract for delivering an automated check-in call/ring."""

    def dispatch(self, target: OutboundCallTarget) -> DispatchOutcome:
        """Initiate an outbound ring or phone call for the target elder."""
        ...


class InAppDispatcher:
    """Zero-cost built-in dispatcher that rings the Elder web/Android app."""

    def dispatch(self, target: OutboundCallTarget) -> DispatchOutcome:
        return DispatchOutcome(
            accepted=True,
            channel="in_app",
            detail=f"In-app incoming ring queued for {target.elder_name}.",
        )


class TwilioVoiceDispatcher:
    """Places real PSTN phone calls via Twilio Programmable Voice REST API."""

    def __init__(
        self,
        *,
        account_sid: str,
        auth_token: str,
        from_number: str,
        public_backend_url: str,
    ) -> None:
        self._account_sid = account_sid.strip()
        self._auth_token = auth_token.strip()
        self._from_number = from_number.strip()
        self._public_backend_url = public_backend_url.rstrip("/")

    def is_configured(self) -> bool:
        return bool(self._account_sid and self._auth_token and self._from_number)

    def dispatch(self, target: OutboundCallTarget) -> DispatchOutcome:
        if not self.is_configured():
            return DispatchOutcome(
                accepted=False,
                channel="twilio",
                detail="Twilio credentials are missing.",
            )
        to_number = (target.phone or "").strip()
        if not to_number:
            return DispatchOutcome(
                accepted=False,
                channel="twilio",
                detail=f"Phone number missing for {target.elder_name}.",
            )

        url = f"https://api.twilio.com/2010-04-01/Accounts/{self._account_sid}/Calls.json"
        twiml_url = f"{self._public_backend_url}/scheduler/twiml/{target.job_id}"
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.post(
                    url,
                    auth=(self._account_sid, self._auth_token),
                    data={
                        "To": to_number,
                        "From": self._from_number,
                        "Url": twiml_url,
                        "Method": "POST",
                    },
                )
            if response.status_code >= 400:
                return DispatchOutcome(
                    accepted=False,
                    channel="twilio",
                    detail=f"Twilio HTTP {response.status_code}: {response.text[:160]}",
                )
            payload = response.json()
            return DispatchOutcome(
                accepted=True,
                channel="twilio",
                external_call_sid=payload.get("sid"),
                detail=f"Twilio outbound call initiated ({payload.get('status', 'queued')}).",
            )
        except Exception as exc:
            logger.warning("Twilio outbound call failed for %s: %s", target.elder_name, exc)
            return DispatchOutcome(
                accepted=False,
                channel="twilio",
                detail=f"Twilio request error: {exc}",
            )


class CompositeOutboundDispatcher:
    """Routes calls to Twilio when configured + phone present, else falls back to InApp."""

    def __init__(
        self,
        *,
        mode: str = "auto",
        in_app: InAppDispatcher | None = None,
        twilio: TwilioVoiceDispatcher | None = None,
    ) -> None:
        self._mode = mode.lower().strip() or "auto"
        self._in_app = in_app or InAppDispatcher()
        self._twilio = twilio

    def dispatch(self, target: OutboundCallTarget) -> DispatchOutcome:
        if self._mode == "twilio":
            if self._twilio is None:
                return DispatchOutcome(
                    accepted=False,
                    channel="twilio",
                    detail="Twilio dispatcher not configured.",
                )
            return self._twilio.dispatch(target)

        if (
            self._mode == "auto"
            and self._twilio is not None
            and self._twilio.is_configured()
            and (target.phone or "").strip()
        ):
            twilio_outcome = self._twilio.dispatch(target)
            if twilio_outcome.accepted:
                return twilio_outcome
            # Fallback to in-app ring so elder still gets checked on if telephony fails
            fallback = self._in_app.dispatch(target)
            return DispatchOutcome(
                accepted=fallback.accepted,
                channel=fallback.channel,
                detail=f"{twilio_outcome.detail} -> fell back to in-app ring.",
            )

        return self._in_app.dispatch(target)


def get_outbound_dispatcher(settings: Settings) -> CompositeOutboundDispatcher:
    """Build configured outbound dispatcher from application settings."""
    twilio = TwilioVoiceDispatcher(
        account_sid=settings.twilio_account_sid,
        auth_token=settings.twilio_auth_token,
        from_number=settings.twilio_from_number,
        public_backend_url=settings.public_backend_url,
    )
    return CompositeOutboundDispatcher(
        mode=settings.scheduler_channel,
        in_app=InAppDispatcher(),
        twilio=twilio,
    )
