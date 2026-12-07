from datetime import datetime, timedelta, timezone

from app.trends.engine import CallSignalSample, analyze_14d_trends


def _ts(days_ago: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days_ago)


def test_analyze_14d_trends_detects_mood_drop_meds_sleep_and_pain() -> None:
    samples = [
        # Newest 3 calls show declining mood, missed meds, poor sleep, recurring knee pain
        CallSignalSample(
            call_id="c-6",
            started_at=_ts(0),
            mood=2,
            sleep="poor, woke up thrice",
            meals="light",
            meds_taken="no",
            pain_sites=["Right Knee"],
        ),
        CallSignalSample(
            call_id="c-5",
            started_at=_ts(1),
            mood=2,
            sleep="neend nahi aayi",
            meals="ate well",
            meds_taken="no",
            pain_sites=["right knee"],
        ),
        CallSignalSample(
            call_id="c-4",
            started_at=_ts(2),
            mood=3,
            sleep="restless night",
            meals="ate well",
            meds_taken="yes",
            pain_sites=[],
        ),
        # Older baseline calls were joyful and steady
        CallSignalSample(
            call_id="c-3",
            started_at=_ts(5),
            mood=5,
            sleep="achhi neend",
            meals="ate well",
            meds_taken="yes",
        ),
        CallSignalSample(
            call_id="c-2",
            started_at=_ts(7),
            mood=5,
            sleep="good sleep",
            meals="ate well",
            meds_taken="yes",
        ),
        CallSignalSample(
            call_id="c-1",
            started_at=_ts(10),
            mood=4,
            sleep="good",
            meals="ate well",
            meds_taken="yes",
        ),
    ]

    result = analyze_14d_trends(samples)
    by_signal = {b.signal: b for b in result.baselines}

    assert by_signal["mood"].status == "watch"
    assert by_signal["mood"].sample_count == 6
    assert by_signal["meds_adherence"].status == "watch"
    assert by_signal["sleep_quality"].status == "watch"
    assert by_signal["meals_quality"].status == "steady"

    alert_types = {a.type: a for a in result.alerts}
    assert "mood_drop" in alert_types
    assert alert_types["mood_drop"].evidence_call_ids == ["c-6", "c-5", "c-4"]

    assert "meds_streak" in alert_types
    assert alert_types["meds_streak"].severity == "warning"
    assert alert_types["meds_streak"].evidence_call_ids == ["c-6", "c-5"]

    assert "sleep_decline" in alert_types
    assert len(alert_types["sleep_decline"].evidence_call_ids) == 3

    assert "pain_recurring" in alert_types
    assert "right knee" in alert_types["pain_recurring"].message.lower()


def test_analyze_14d_trends_marks_insufficient_data_under_3_calls() -> None:
    samples = [
        CallSignalSample(call_id="c-1", started_at=_ts(1), mood=4, meds_taken="yes"),
        CallSignalSample(call_id="c-2", started_at=_ts(0), mood=4, meds_taken="yes"),
    ]
    result = analyze_14d_trends(samples)
    assert all(b.status == "insufficient_data" for b in result.baselines)
    assert result.alerts == []


def test_analyze_14d_trends_escalates_3_missed_meds_and_missed_calls() -> None:
    samples = [
        CallSignalSample(call_id="c-5", started_at=_ts(0), status="missed"),
        CallSignalSample(call_id="c-4", started_at=_ts(1), status="missed"),
        CallSignalSample(
            call_id="c-3", started_at=_ts(2), status="done", meds_taken="no", confusion_markers=["repeated date question"]
        ),
        CallSignalSample(
            call_id="c-2", started_at=_ts(3), status="done", meds_taken="no", confusion_markers=["forgot breakfast"]
        ),
        CallSignalSample(call_id="c-1", started_at=_ts(4), status="done", meds_taken="no"),
    ]
    result = analyze_14d_trends(samples)
    by_type = {a.type: a for a in result.alerts}

    assert by_type["missed_calls"].evidence_call_ids == ["c-5", "c-4"]
    assert by_type["meds_streak"].severity == "critical"
    assert by_type["meds_streak"].evidence_call_ids == ["c-3", "c-2", "c-1"]
    assert "confusion_pattern" in by_type
