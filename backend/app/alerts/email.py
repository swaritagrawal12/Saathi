from dataclasses import dataclass
from html import escape
import logging
from typing import Any, Protocol

import httpx

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailAlertPayload:
    elder_name: str
    recipient_email: str
    family_contact_name: str
    alert_type: str
    severity: str
    message: str
    call_id: str | None = None


@dataclass(frozen=True)
class EmailDeliveryResult:
    sent: bool
    provider: str
    reason: str
    message_id: str | None = None


class AlertNotifier(Protocol):
    def send_alert_email(self, payload: EmailAlertPayload) -> EmailDeliveryResult:
        """Send an email alert for a safety or trend trigger."""
        ...


def extract_recipient_email(
    family_contacts: list[dict[str, Any]] | None,
    fallback_email: str = "",
) -> str | None:
    """Return the first valid contact email from elder.family_contacts, else fallback."""
    for contact in family_contacts or []:
        if isinstance(contact, dict):
            email = str(contact.get("email") or "").strip()
            if "@" in email:
                return email
    cleaned_fallback = fallback_email.strip()
    if "@" in cleaned_fallback:
        return cleaned_fallback
    return None


class ResendEmailNotifier:
    """Delivers Saathi family safety and wellness alerts via Resend HTTP API."""

    RESEND_ENDPOINT = "https://api.resend.com/emails"

    def __init__(self, *, api_key: str, from_email: str) -> None:
        self._api_key = api_key.strip()
        self._from_email = from_email.strip() or "Saathi Care <onboarding@resend.dev>"

    def send_alert_email(self, payload: EmailAlertPayload) -> EmailDeliveryResult:
        if not self._api_key:
            return EmailDeliveryResult(
                sent=False,
                provider="resend",
                reason="resend_api_key_missing",
            )
        recipient = payload.recipient_email.strip()
        if "@" not in recipient:
            return EmailDeliveryResult(
                sent=False,
                provider="resend",
                reason="recipient_email_missing",
            )

        severity_label = payload.severity.upper()
        subject = f"[Saathi {severity_label}] Care alert for {payload.elder_name}"
        text_body = (
            f"Namaste {payload.family_contact_name},\n\n"
            f"Saathi detected a {payload.severity} care update during {payload.elder_name}'s check-in:\n\n"
            f"Type: {payload.alert_type}\n"
            f"Details: {payload.message}\n\n"
            + (
                "If this is a medical emergency, please call {elder} or emergency services (112) immediately.\n\n"
                .format(elder=payload.elder_name)
                if payload.severity == "critical"
                else "Please check in gently or open the Saathi Family Dashboard for full call context.\n\n"
            )
            + "— Noor, Saathi Daily Care"
        )

        badge_bg = "#FEE2E2" if payload.severity == "critical" else "#FEF3C7"
        badge_fg = "#991B1B" if payload.severity == "critical" else "#92400E"
        html_body = (
            "<div style=\"font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
            "max-width: 560px; margin: 0 auto; padding: 24px; color: #0F172A; background: #FAF8F4; border-radius: 16px;\">"
            f"<span style=\"display:inline-block;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:700;"
            f"background:{badge_bg};color:{badge_fg};\">{escape(severity_label)} ALERT</span>"
            f"<h2 style=\"margin:12px 0 6px;font-size:20px;\">Care update for {escape(payload.elder_name)}</h2>"
            f"<p style=\"margin:0 0 14px;font-size:14px;color:#334155;\">Namaste {escape(payload.family_contact_name)},</p>"
            "<div style=\"background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;padding:14px 16px;\">"
            f"<p style=\"margin:0 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:0.04em;color:#64748B;\">{escape(payload.alert_type.replace('_', ' '))}</p>"
            f"<p style=\"margin:0;font-size:15px;font-weight:600;color:#0F172A;\">{escape(payload.message)}</p>"
            "</div>"
            "<p style=\"margin:16px 0 0;font-size:13px;color:#475569;\">"
            + (
                "If this may be an emergency, please contact them directly or call <strong>112</strong> right away."
                if payload.severity == "critical"
                else "Open your Saathi Family Dashboard to view call quotes, 14-day baselines, and mark this alert resolved."
            )
            + "</p>"
            "</div>"
        )

        try:
            res = httpx.post(
                self.RESEND_ENDPOINT,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": self._from_email,
                    "to": [recipient],
                    "subject": subject,
                    "text": text_body,
                    "html": html_body,
                },
                timeout=5.0,
            )
            res.raise_for_status()
            data = res.json()
            return EmailDeliveryResult(
                sent=True,
                provider="resend",
                reason="sent",
                message_id=data.get("id"),
            )
        except Exception as exc:
            logger.warning("Resend email delivery failed for %s: %s", payload.elder_name, exc)
            return EmailDeliveryResult(
                sent=False,
                provider="resend",
                reason=f"delivery_error: {exc}",
            )
