import httpx

from app.alerts.email import (
    EmailAlertPayload,
    ResendEmailNotifier,
    extract_recipient_email,
)


def test_extract_recipient_email_prefers_contact_over_fallback() -> None:
    contacts = [{"name": "Swarit", "email": "swarit@example.com"}]
    assert extract_recipient_email(contacts, "fallback@example.com") == "swarit@example.com"
    assert extract_recipient_email([{"name": "Swarit"}], "fallback@example.com") == "fallback@example.com"
    assert extract_recipient_email([], "") is None


def test_resend_notifier_skips_cleanly_when_unconfigured() -> None:
    notifier = ResendEmailNotifier(api_key="", from_email="Saathi <alerts@saathi.app>")
    res = notifier.send_alert_email(
        EmailAlertPayload(
            elder_name="Mummy",
            recipient_email="swarit@example.com",
            family_contact_name="Swarit",
            alert_type="live_emergency",
            severity="critical",
            message="Chest pain reported",
        )
    )
    assert res.sent is False
    assert res.reason == "resend_api_key_missing"


def test_resend_notifier_posts_payload_when_configured(monkeypatch) -> None:
    captured: dict = {}

    class FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"id": "email_123"}

    def fake_post(url: str, *, headers: dict, json: dict, timeout: float):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        captured["timeout"] = timeout
        return FakeResp()

    monkeypatch.setattr(httpx, "post", fake_post)

    notifier = ResendEmailNotifier(
        api_key="re_test_key",
        from_email="Saathi <alerts@saathi.app>",
    )
    res = notifier.send_alert_email(
        EmailAlertPayload(
            elder_name="Mummy",
            recipient_email="swarit@example.com",
            family_contact_name="Swarit",
            alert_type="live_emergency",
            severity="critical",
            message="Slipped near stairs",
        )
    )

    assert res.sent is True
    assert res.message_id == "email_123"
    assert captured["url"] == "https://api.resend.com/emails"
    assert captured["headers"]["Authorization"] == "Bearer re_test_key"
    assert captured["json"]["to"] == ["swarit@example.com"]
    assert "[Saathi CRITICAL]" in captured["json"]["subject"]
    assert "Slipped near stairs" in captured["json"]["text"]
