from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
import math
from typing import Literal


BaselineStatus = Literal["steady", "improving", "watch", "insufficient_data"]


@dataclass(frozen=True)
class CallSignalSample:
    call_id: str
    started_at: datetime
    status: str = "done"
    mood: int | None = None
    sleep: str | None = None
    meals: str | None = None
    meds_taken: str | None = None
    pain_sites: list[str] = field(default_factory=list)
    confusion_markers: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ComputedBaseline:
    signal: str
    label: str
    avg_14d: float | None
    spread: float | None
    recent_avg: float | None
    sample_count: int
    status: BaselineStatus
    unit: str
    note: str


@dataclass(frozen=True)
class TrendAlertCandidate:
    type: str
    severity: Literal["info", "warning", "critical"]
    message: str
    evidence_call_ids: list[str]


@dataclass(frozen=True)
class TrendAnalysisResult:
    baselines: list[ComputedBaseline]
    alerts: list[TrendAlertCandidate]


_POOR_TERMS = (
    "poor",
    "bad",
    "broken",
    "restless",
    "insomnia",
    "awake",
    "hardly",
    "skipped",
    "nothing",
    "none",
    "nahi",
    "nahin",
    "bhookh nahi",
    "neend nahi",
    "kam neend",
    "jaagi",
    "didn't",
    "did not",
    "not good",
    "not well",
)
_OKAY_TERMS = (
    "okay",
    "light",
    "average",
    "little",
    "less",
    "kam",
    "thodi",
    "thoda",
    "theek thak",
    "so-so",
    "snack",
)
_GOOD_TERMS = (
    "good",
    "well",
    "great",
    "sound",
    "deep",
    "normal",
    "proper",
    "full",
    "achhi",
    "achha",
    "achhe",
    "theek",
    "badiya",
    "khaya",
    "ate",
)


def _score_qualitative_text(text: str | None) -> float | None:
    """Convert qualitative sleep/meals summary into 0..100 score (or None if unknown)."""
    if not text:
        return None
    normalized = text.strip().lower()
    if not normalized or normalized in {"unknown", "n/a", "na", "-"}:
        return None

    # Check negative/poor cues first so "not good" / "achhi nahi" aren't misclassified.
    if any(term in normalized for term in _POOR_TERMS):
        return 0.0
    if any(term in normalized for term in _OKAY_TERMS):
        return 50.0
    if any(term in normalized for term in _GOOD_TERMS):
        return 100.0
    return None


def _mean_and_spread(values: list[float]) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    avg = sum(values) / len(values)
    variance = sum((v - avg) ** 2 for v in values) / len(values)
    return round(avg, 3), round(math.sqrt(variance), 3)


def _higher_better_status(
    *,
    avg_14d: float | None,
    spread: float | None,
    recent_avg: float | None,
    count: int,
    drop_floor: float,
    min_healthy: float,
    improve_delta: float,
) -> BaselineStatus:
    if count < 3 or avg_14d is None or recent_avg is None:
        return "insufficient_data"
    threshold = max(drop_floor, 0.9 * (spread or 0.0))
    if recent_avg <= avg_14d - threshold or recent_avg < min_healthy:
        return "watch"
    if recent_avg >= avg_14d + improve_delta:
        return "improving"
    return "steady"


def _lower_better_status(
    *,
    avg_14d: float | None,
    spread: float | None,
    recent_avg: float | None,
    count: int,
    watch_floor: float,
) -> BaselineStatus:
    if count < 3 or avg_14d is None or recent_avg is None:
        return "insufficient_data"
    if recent_avg >= max(watch_floor, avg_14d + max(0.4, 0.8 * (spread or 0.0))):
        return "watch"
    if avg_14d > 0.3 and recent_avg <= avg_14d - 0.3:
        return "improving"
    return "steady"


def analyze_14d_trends(samples_newest_first: list[CallSignalSample]) -> TrendAnalysisResult:
    """Compute 14-day baselines and detect multi-call anomaly alerts with evidence IDs."""
    samples = sorted(samples_newest_first, key=lambda s: s.started_at, reverse=True)
    completed = [s for s in samples if s.status != "missed"]

    # 1. Mood (1..5)
    mood_vals = [float(s.mood) for s in completed if s.mood is not None]
    mood_avg, mood_spread = _mean_and_spread(mood_vals)
    mood_recent = (
        round(sum(mood_vals[:3]) / len(mood_vals[:3]), 3) if mood_vals else None
    )
    mood_status = _higher_better_status(
        avg_14d=mood_avg,
        spread=mood_spread,
        recent_avg=mood_recent,
        count=len(mood_vals),
        drop_floor=0.6,
        min_healthy=2.6,
        improve_delta=0.5,
    )

    # 2. Medicine adherence (0..100%)
    meds_vals = [
        100.0 if s.meds_taken == "yes" else 0.0
        for s in completed
        if s.meds_taken in ("yes", "no")
    ]
    meds_avg, meds_spread = _mean_and_spread(meds_vals)
    meds_recent = (
        round(sum(meds_vals[:3]) / len(meds_vals[:3]), 3) if meds_vals else None
    )
    meds_status = _higher_better_status(
        avg_14d=meds_avg,
        spread=meds_spread,
        recent_avg=meds_recent,
        count=len(meds_vals),
        drop_floor=20.0,
        min_healthy=60.0,
        improve_delta=15.0,
    )

    # 3. Sleep quality (0..100%)
    sleep_pairs = [
        (s.call_id, score)
        for s in completed
        if (score := _score_qualitative_text(s.sleep)) is not None
    ]
    sleep_vals = [score for _, score in sleep_pairs]
    sleep_avg, sleep_spread = _mean_and_spread(sleep_vals)
    sleep_recent = (
        round(sum(sleep_vals[:3]) / len(sleep_vals[:3]), 3) if sleep_vals else None
    )
    sleep_status = _higher_better_status(
        avg_14d=sleep_avg,
        spread=sleep_spread,
        recent_avg=sleep_recent,
        count=len(sleep_vals),
        drop_floor=20.0,
        min_healthy=50.0,
        improve_delta=15.0,
    )

    # 4. Meals quality (0..100%)
    meals_vals = [
        score
        for s in completed
        if (score := _score_qualitative_text(s.meals)) is not None
    ]
    meals_avg, meals_spread = _mean_and_spread(meals_vals)
    meals_recent = (
        round(sum(meals_vals[:3]) / len(meals_vals[:3]), 3) if meals_vals else None
    )
    meals_status = _higher_better_status(
        avg_14d=meals_avg,
        spread=meals_spread,
        recent_avg=meals_recent,
        count=len(meals_vals),
        drop_floor=20.0,
        min_healthy=50.0,
        improve_delta=15.0,
    )

    # 5. Pain frequency (count per call)
    pain_vals = [float(len(s.pain_sites)) for s in completed]
    pain_avg, pain_spread = _mean_and_spread(pain_vals)
    pain_recent = (
        round(sum(pain_vals[:3]) / len(pain_vals[:3]), 3) if pain_vals else None
    )
    pain_status = _lower_better_status(
        avg_14d=pain_avg,
        spread=pain_spread,
        recent_avg=pain_recent,
        count=len(pain_vals),
        watch_floor=1.0,
    )

    # 6. Confusion frequency (count per call)
    confusion_vals = [float(len(s.confusion_markers)) for s in completed]
    confusion_avg, confusion_spread = _mean_and_spread(confusion_vals)
    confusion_recent = (
        round(sum(confusion_vals[:3]) / len(confusion_vals[:3]), 3)
        if confusion_vals
        else None
    )
    confusion_status = _lower_better_status(
        avg_14d=confusion_avg,
        spread=confusion_spread,
        recent_avg=confusion_recent,
        count=len(confusion_vals),
        watch_floor=0.67,
    )

    def _note_for(status: BaselineStatus, metric_label: str, count: int) -> str:
        if status == "insufficient_data":
            needed = max(0, 3 - count)
            return f"Building 14d baseline ({count}/3 calls logged; {needed} more needed)"
        if status == "watch":
            return f"Recent {metric_label.lower()} shifted from 14d personal average"
        if status == "improving":
            return f"Recent {metric_label.lower()} trending better than 14d average"
        return f"Holding steady near 14d baseline ({count} calls)"

    baselines = [
        ComputedBaseline(
            signal="mood",
            label="Mood",
            avg_14d=mood_avg,
            spread=mood_spread,
            recent_avg=mood_recent,
            sample_count=len(mood_vals),
            status=mood_status,
            unit="/5",
            note=_note_for(mood_status, "Mood", len(mood_vals)),
        ),
        ComputedBaseline(
            signal="meds_adherence",
            label="Medicine Adherence",
            avg_14d=meds_avg,
            spread=meds_spread,
            recent_avg=meds_recent,
            sample_count=len(meds_vals),
            status=meds_status,
            unit="%",
            note=_note_for(meds_status, "Medicine adherence", len(meds_vals)),
        ),
        ComputedBaseline(
            signal="sleep_quality",
            label="Sleep Quality",
            avg_14d=sleep_avg,
            spread=sleep_spread,
            recent_avg=sleep_recent,
            sample_count=len(sleep_vals),
            status=sleep_status,
            unit="%",
            note=_note_for(sleep_status, "Sleep quality", len(sleep_vals)),
        ),
        ComputedBaseline(
            signal="meals_quality",
            label="Meals & Appetite",
            avg_14d=meals_avg,
            spread=meals_spread,
            recent_avg=meals_recent,
            sample_count=len(meals_vals),
            status=meals_status,
            unit="%",
            note=_note_for(meals_status, "Appetite", len(meals_vals)),
        ),
        ComputedBaseline(
            signal="pain_reports",
            label="Pain Mentions",
            avg_14d=pain_avg,
            spread=pain_spread,
            recent_avg=pain_recent,
            sample_count=len(pain_vals),
            status=pain_status,
            unit="/call",
            note=_note_for(pain_status, "Pain reports", len(pain_vals)),
        ),
        ComputedBaseline(
            signal="confusion_markers",
            label="Memory / Confusion",
            avg_14d=confusion_avg,
            spread=confusion_spread,
            recent_avg=confusion_recent,
            sample_count=len(confusion_vals),
            status=confusion_status,
            unit="/call",
            note=_note_for(confusion_status, "Confusion cues", len(confusion_vals)),
        ),
    ]

    alerts: list[TrendAlertCandidate] = []

    # Rule 1: Mood drop over last 3 rated calls vs prior 14-day baseline
    mood_samples = [s for s in completed if s.mood is not None]
    if len(mood_samples) >= 3 and mood_avg is not None:
        recent_three = mood_samples[:3]
        recent_mood_avg = sum(s.mood or 0 for s in recent_three) / 3.0
        prior_samples = mood_samples[3:]
        if prior_samples:
            prior_vals = [float(s.mood or 0) for s in prior_samples]
            baseline_avg, baseline_spread = _mean_and_spread(prior_vals)
            ref_avg = baseline_avg if baseline_avg is not None else mood_avg
            ref_spread = baseline_spread if baseline_spread is not None else 0.0
        else:
            ref_avg = mood_avg
            ref_spread = mood_spread or 0.0
        drop_margin = max(0.8, 1.0 * ref_spread)
        low_mood_calls = sum(1 for s in recent_three if (s.mood or 0) <= 3)
        if (
            recent_mood_avg <= ref_avg - drop_margin
            and recent_mood_avg <= 2.8
            and low_mood_calls >= 2
        ) or all((s.mood or 0) <= 2 for s in recent_three):
            alerts.append(
                TrendAlertCandidate(
                    type="mood_drop",
                    severity="warning",
                    message=(
                        f"3-call mood average dipped to {recent_mood_avg:.1f}/5 "
                        f"(prior 14-day baseline {ref_avg:.1f}/5)."
                    ),
                    evidence_call_ids=[s.call_id for s in recent_three],
                )
            )

    # Rule 2: Consecutive missed medicines
    known_meds = [s for s in completed if s.meds_taken in ("yes", "no")]
    missed_meds_calls: list[str] = []
    for s in known_meds:
        if s.meds_taken == "no":
            missed_meds_calls.append(s.call_id)
        else:
            break
    if len(missed_meds_calls) >= 2:
        severity: Literal["warning", "critical"] = (
            "critical" if len(missed_meds_calls) >= 3 else "warning"
        )
        alerts.append(
            TrendAlertCandidate(
                type="meds_streak",
                severity=severity,
                message=(
                    f"Medicines reported missed in {len(missed_meds_calls)} consecutive check-ins."
                ),
                evidence_call_ids=missed_meds_calls,
            )
        )

    # Rule 3: Poor sleep trend (>=3 poor sleep reports in recent 5 rated calls)
    recent_sleep = sleep_pairs[:5]
    poor_sleep_ids = [cid for cid, score in recent_sleep if score == 0.0]
    if len(poor_sleep_ids) >= 3:
        alerts.append(
            TrendAlertCandidate(
                type="sleep_decline",
                severity="warning",
                message=(
                    f"Poor sleep reported in {len(poor_sleep_ids)} of the last {len(recent_sleep)} check-ins."
                ),
                evidence_call_ids=poor_sleep_ids,
            )
        )

    # Rule 4: Recurring pain site across >=2 of the last 4 calls
    site_to_calls: dict[str, list[str]] = {}
    for s in completed[:4]:
        seen_in_call: set[str] = set()
        for raw_site in s.pain_sites:
            clean = raw_site.strip().lower()
            if clean and clean not in seen_in_call:
                seen_in_call.add(clean)
                site_to_calls.setdefault(clean, []).append(s.call_id)
    recurring_sites = [
        (site, cids) for site, cids in site_to_calls.items() if len(cids) >= 2
    ]
    if recurring_sites:
        recurring_sites.sort(key=lambda item: len(item[1]), reverse=True)
        top_site, top_cids = recurring_sites[0]
        alerts.append(
            TrendAlertCandidate(
                type="pain_recurring",
                severity="warning",
                message=(
                    f"Recurring '{top_site}' pain mentioned across {len(top_cids)} recent calls."
                ),
                evidence_call_ids=top_cids,
            )
        )

    # Rule 5: Confusion cues in >=2 of the last 5 calls
    confusion_calls = [s.call_id for s in completed[:5] if len(s.confusion_markers) > 0]
    if len(confusion_calls) >= 2:
        marker_counts = Counter(
            m.strip() for s in completed[:5] for m in s.confusion_markers if m.strip()
        )
        top_cue = marker_counts.most_common(1)[0][0] if marker_counts else "disorientation"
        alerts.append(
            TrendAlertCandidate(
                type="confusion_pattern",
                severity="warning",
                message=(
                    f"Memory/confusion cues ({top_cue}) noted in {len(confusion_calls)} recent calls."
                ),
                evidence_call_ids=confusion_calls,
            )
        )

    # Rule 6: Consecutive missed check-in calls
    missed_streak_ids: list[str] = []
    for s in samples:
        if s.status == "missed":
            missed_streak_ids.append(s.call_id)
        else:
            break
    if len(missed_streak_ids) >= 2:
        alerts.append(
            TrendAlertCandidate(
                type="missed_calls",
                severity="warning",
                message=f"{len(missed_streak_ids)} consecutive daily check-in calls were missed.",
                evidence_call_ids=missed_streak_ids,
            )
        )

    return TrendAnalysisResult(baselines=baselines, alerts=alerts)
