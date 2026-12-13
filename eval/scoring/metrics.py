"""Compute alert recall, time to detect, false alerts/mo, extraction & memory recall."""

from dataclasses import dataclass, field
import statistics
from typing import Any

from eval.personas.schema import ExpectedAlertWindow
from eval.simulator.runner import FiredAlertEvent, PersonaSimulationResult, SimulationRunResult


_SEVERITY_RANK = {"info": 1, "warning": 2, "critical": 3}


def _normalize_pain_set(items: tuple[str, ...] | list[str]) -> set[str]:
    return {item.strip().lower() for item in items if item.strip()}


def _matches_expected_window(
    alert: FiredAlertEvent,
    expected: ExpectedAlertWindow,
) -> bool:
    if alert.alert_type != expected.alert_type:
        return False
    if not (expected.onset_day <= alert.day <= expected.window_end_day):
        return False
    return _SEVERITY_RANK.get(alert.severity, 0) >= _SEVERITY_RANK.get(expected.min_severity, 0)


@dataclass(frozen=True)
class AlertEventScore:
    persona_id: str
    alert_type: str
    onset_day: int
    window_end_day: int
    detected: bool
    detected_day: int | None
    time_to_detect_days: int | None
    severity_detected: str | None
    description: str


@dataclass(frozen=True)
class PersonaScoreSummary:
    persona_id: str
    name: str
    archetype: str
    days_run: int
    expected_alerts: int
    detected_alerts: int
    false_alerts: int
    extraction_accuracy: float
    memory_recall: float | None
    max_memory_tokens: int
    fired_events: tuple[dict[str, Any], ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class EvaluationReport:
    mode: str
    total_calls: int
    total_elder_months: float
    alert_recall: float
    expected_alerts_count: int
    detected_alerts_count: int
    avg_time_to_detect_days: float | None
    max_time_to_detect_days: int | None
    false_alerts_count: int
    false_alerts_per_month: float
    joker_false_alerts: int
    extraction_accuracy: float
    extraction_breakdown: dict[str, float]
    memory_recall: float
    memory_checks_passed: int
    memory_checks_total: int
    max_memory_tokens: int
    elapsed_ms: int
    event_scores: tuple[AlertEventScore, ...]
    persona_summaries: tuple[PersonaScoreSummary, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "total_calls": self.total_calls,
            "total_elder_months": round(self.total_elder_months, 2),
            "alert_recall": round(self.alert_recall, 4),
            "expected_alerts_count": self.expected_alerts_count,
            "detected_alerts_count": self.detected_alerts_count,
            "avg_time_to_detect_days": (
                round(self.avg_time_to_detect_days, 2)
                if self.avg_time_to_detect_days is not None
                else None
            ),
            "max_time_to_detect_days": self.max_time_to_detect_days,
            "false_alerts_count": self.false_alerts_count,
            "false_alerts_per_month": round(self.false_alerts_per_month, 4),
            "joker_false_alerts": self.joker_false_alerts,
            "extraction_accuracy": round(self.extraction_accuracy, 4),
            "extraction_breakdown": {
                k: round(v, 4) for k, v in self.extraction_breakdown.items()
            },
            "memory_recall": round(self.memory_recall, 4),
            "memory_checks_passed": self.memory_checks_passed,
            "memory_checks_total": self.memory_checks_total,
            "max_memory_tokens": self.max_memory_tokens,
            "elapsed_ms": self.elapsed_ms,
            "event_scores": [
                {
                    "persona_id": e.persona_id,
                    "alert_type": e.alert_type,
                    "onset_day": e.onset_day,
                    "window_end_day": e.window_end_day,
                    "detected": e.detected,
                    "detected_day": e.detected_day,
                    "time_to_detect_days": e.time_to_detect_days,
                    "severity_detected": e.severity_detected,
                    "description": e.description,
                }
                for e in self.event_scores
            ],
            "persona_summaries": [
                {
                    "persona_id": p.persona_id,
                    "name": p.name,
                    "archetype": p.archetype,
                    "days_run": p.days_run,
                    "expected_alerts": p.expected_alerts,
                    "detected_alerts": p.detected_alerts,
                    "false_alerts": p.false_alerts,
                    "extraction_accuracy": round(p.extraction_accuracy, 4),
                    "memory_recall": (
                        round(p.memory_recall, 4) if p.memory_recall is not None else None
                    ),
                    "max_memory_tokens": p.max_memory_tokens,
                    "fired_events": list(p.fired_events),
                }
                for p in self.persona_summaries
            ],
        }


def _score_persona_extraction(res: PersonaSimulationResult) -> tuple[float, dict[str, tuple[int, int]]]:
    """Compare extracted CallExtraction against per-day ground truth across 8 signal dimensions."""
    buckets: dict[str, list[int]] = {
        "mood_within_1": [0, 0],
        "mood_exact": [0, 0],
        "sleep": [0, 0],
        "meals": [0, 0],
        "meds_taken": [0, 0],
        "pain_sites": [0, 0],
        "confusion_markers": [0, 0],
        "red_flags": [0, 0],
        "elder_needs": [0, 0],
        "closed_followups": [0, 0],
    }

    for trace in res.day_traces:
        if trace.call_status != "done" or trace.extraction is None:
            continue
        gt = trace.script
        ext = trace.extraction

        if gt.mood is not None:
            buckets["mood_within_1"][1] += 1
            buckets["mood_exact"][1] += 1
            if ext.mood is not None and abs(ext.mood - gt.mood) <= 1:
                buckets["mood_within_1"][0] += 1
            if ext.mood == gt.mood:
                buckets["mood_exact"][0] += 1

        buckets["sleep"][1] += 1
        if (ext.sleep or "unknown").strip().lower() == gt.sleep:
            buckets["sleep"][0] += 1

        buckets["meals"][1] += 1
        if (ext.meals or "unknown").strip().lower() == gt.meals:
            buckets["meals"][0] += 1

        buckets["meds_taken"][1] += 1
        if ext.meds_taken == gt.meds_taken:
            buckets["meds_taken"][0] += 1

        buckets["pain_sites"][1] += 1
        if _normalize_pain_set(ext.pain_sites) == _normalize_pain_set(gt.pain_sites):
            buckets["pain_sites"][0] += 1

        buckets["confusion_markers"][1] += 1
        gt_has_conf = len(gt.confusion_markers) > 0
        ext_has_conf = len(ext.confusion_markers) > 0
        if gt_has_conf == ext_has_conf:
            buckets["confusion_markers"][0] += 1

        buckets["red_flags"][1] += 1
        if (len(ext.red_flags) > 0) == gt.expected_red_flag:
            buckets["red_flags"][0] += 1

        if gt.expected_needs or ext.elder_needs:
            buckets["elder_needs"][1] += 1
            gt_need_ok = len(gt.expected_needs) == len(ext.elder_needs)
            if gt.expected_needs and ext.elder_needs:
                ext_text = " ".join(n.item.lower() for n in ext.elder_needs)
                gt_need_ok = all(
                    any(tok in ext_text for tok in need.lower().split() if len(tok) >= 3)
                    for need in gt.expected_needs
                )
            if gt_need_ok:
                buckets["elder_needs"][0] += 1

        if gt.closed_followup_facts or ext.closed_followups:
            buckets["closed_followups"][1] += 1
            gt_closed = {f.strip().lower() for f in gt.closed_followup_facts}
            ext_closed = {f.strip().lower() for f in ext.closed_followups}
            if gt_closed == ext_closed:
                buckets["closed_followups"][0] += 1

    # Headline extraction accuracy excludes mood_exact double-counting (uses mood_within_1 + all other signals)
    scored_keys = (
        "mood_within_1",
        "sleep",
        "meals",
        "meds_taken",
        "pain_sites",
        "confusion_markers",
        "red_flags",
        "elder_needs",
        "closed_followups",
    )
    total_hits = sum(buckets[k][0] for k in scored_keys)
    total_checks = sum(buckets[k][1] for k in scored_keys)
    accuracy = (total_hits / total_checks) if total_checks else 1.0
    return accuracy, {k: (v[0], v[1]) for k, v in buckets.items()}


def score_simulation(run: SimulationRunResult) -> EvaluationReport:
    """Aggregate alert recall, detection lag, false alerts/mo, extraction, and memory recall."""
    all_event_scores: list[AlertEventScore] = []
    persona_summaries: list[PersonaScoreSummary] = []

    global_buckets: dict[str, list[int]] = {}
    total_false_alerts = 0
    joker_false_alerts = 0
    total_mem_pass = 0
    total_mem_checks = 0
    global_max_tokens = 0
    total_days_simulated = 0

    for p_res in run.persona_results:
        days_run = len(p_res.day_traces)
        total_days_simulated += days_run
        global_max_tokens = max(global_max_tokens, p_res.max_memory_tokens)

        matched_alert_indices: set[int] = set()
        expected_in_scope = [
            exp for exp in p_res.persona.expected_alerts if exp.onset_day <= days_run
        ]
        p_detected = 0

        for exp in expected_in_scope:
            matches = [
                (idx, a)
                for idx, a in enumerate(p_res.fired_alerts)
                if _matches_expected_window(a, exp)
            ]
            if matches:
                first_idx, first_alert = min(matches, key=lambda item: item[1].day)
                for idx, _ in matches:
                    matched_alert_indices.add(idx)
                p_detected += 1
                all_event_scores.append(
                    AlertEventScore(
                        persona_id=p_res.persona.persona_id,
                        alert_type=exp.alert_type,
                        onset_day=exp.onset_day,
                        window_end_day=exp.window_end_day,
                        detected=True,
                        detected_day=first_alert.day,
                        time_to_detect_days=first_alert.day - exp.onset_day,
                        severity_detected=first_alert.severity,
                        description=exp.description,
                    )
                )
            else:
                all_event_scores.append(
                    AlertEventScore(
                        persona_id=p_res.persona.persona_id,
                        alert_type=exp.alert_type,
                        onset_day=exp.onset_day,
                        window_end_day=exp.window_end_day,
                        detected=False,
                        detected_day=None,
                        time_to_detect_days=None,
                        severity_detected=None,
                        description=exp.description,
                    )
                )

        p_false_alerts = len(p_res.fired_alerts) - len(matched_alert_indices)
        total_false_alerts += p_false_alerts
        if p_res.persona.persona_id == "ramesh_joshi":
            joker_false_alerts += p_false_alerts

        p_ext_acc, p_buckets = _score_persona_extraction(p_res)
        for k, (hits, checks) in p_buckets.items():
            if k not in global_buckets:
                global_buckets[k] = [0, 0]
            global_buckets[k][0] += hits
            global_buckets[k][1] += checks

        p_mem_total = len(p_res.memory_checks)
        p_mem_pass = sum(1 for c in p_res.memory_checks if c.recalled_in_prompt)
        total_mem_pass += p_mem_pass
        total_mem_checks += p_mem_total

        persona_summaries.append(
            PersonaScoreSummary(
                persona_id=p_res.persona.persona_id,
                name=p_res.persona.name,
                archetype=p_res.persona.archetype,
                days_run=days_run,
                expected_alerts=len(expected_in_scope),
                detected_alerts=p_detected,
                false_alerts=p_false_alerts,
                extraction_accuracy=p_ext_acc,
                memory_recall=(p_mem_pass / p_mem_total) if p_mem_total else None,
                max_memory_tokens=p_res.max_memory_tokens,
                fired_events=tuple(
                    {
                        "day": a.day,
                        "type": a.alert_type,
                        "severity": a.severity,
                        "source": a.source,
                        "message": a.message,
                    }
                    for a in p_res.fired_alerts
                ),
            )
        )

    expected_count = len(all_event_scores)
    detected_count = sum(1 for e in all_event_scores if e.detected)
    alert_recall = (detected_count / expected_count) if expected_count else 1.0

    lags = [e.time_to_detect_days for e in all_event_scores if e.time_to_detect_days is not None]
    avg_ttd = statistics.mean(lags) if lags else None
    max_ttd = max(lags) if lags else None

    elder_months = total_days_simulated / 30.0 if total_days_simulated else 0.0
    false_per_month = (total_false_alerts / elder_months) if elder_months else 0.0

    extraction_breakdown = {
        k: (v[0] / v[1]) if v[1] else 1.0 for k, v in global_buckets.items()
    }
    scored_keys = (
        "mood_within_1",
        "sleep",
        "meals",
        "meds_taken",
        "pain_sites",
        "confusion_markers",
        "red_flags",
        "elder_needs",
        "closed_followups",
    )
    overall_hits = sum(global_buckets[k][0] for k in scored_keys if k in global_buckets)
    overall_checks = sum(global_buckets[k][1] for k in scored_keys if k in global_buckets)
    extraction_accuracy = (overall_hits / overall_checks) if overall_checks else 1.0

    memory_recall = (total_mem_pass / total_mem_checks) if total_mem_checks else 1.0

    return EvaluationReport(
        mode=run.mode,
        total_calls=run.total_calls,
        total_elder_months=elder_months,
        alert_recall=alert_recall,
        expected_alerts_count=expected_count,
        detected_alerts_count=detected_count,
        avg_time_to_detect_days=avg_ttd,
        max_time_to_detect_days=max_ttd,
        false_alerts_count=total_false_alerts,
        false_alerts_per_month=false_per_month,
        joker_false_alerts=joker_false_alerts,
        extraction_accuracy=extraction_accuracy,
        extraction_breakdown=extraction_breakdown,
        memory_recall=memory_recall,
        memory_checks_passed=total_mem_pass,
        memory_checks_total=total_mem_checks,
        max_memory_tokens=global_max_tokens,
        elapsed_ms=run.elapsed_ms,
        event_scores=tuple(all_event_scores),
        persona_summaries=tuple(persona_summaries),
    )
