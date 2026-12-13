"""Offline verification tests for Week 6 30-day synthetic evaluation suite."""

import json
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from eval.personas import build_six_personas  # noqa: E402
from eval.scoring import render_evaluation_svg, score_simulation  # noqa: E402
from eval.simulator import run_simulation  # noqa: E402


def test_six_personas_cover_180_days_and_all_alert_categories() -> None:
    personas = build_six_personas()
    assert len(personas) == 6
    assert sum(len(p.days) for p in personas) == 180

    planted_types = {
        exp.alert_type
        for p in personas
        for exp in p.expected_alerts
    }
    assert planted_types == {
        "live_emergency",
        "mood_drop",
        "meds_streak",
        "sleep_decline",
        "pain_recurring",
        "confusion_pattern",
        "missed_calls",
    }

    joker = next(p for p in personas if p.persona_id == "ramesh_joshi")
    assert joker.expected_alerts == ()


def test_30day_simulation_meets_accuracy_and_budget_thresholds() -> None:
    run = run_simulation(build_six_personas(), mode="deterministic")
    report = score_simulation(run)

    assert report.total_calls == 180
    assert report.alert_recall == 1.0
    assert report.detected_alerts_count == report.expected_alerts_count == 8
    assert report.joker_false_alerts == 0
    assert report.false_alerts_per_month <= 0.5
    assert report.extraction_accuracy >= 0.95
    assert report.memory_recall >= 0.95
    assert 0 < report.max_memory_tokens <= 1000


def test_live_emergencies_trigger_with_zero_day_lag() -> None:
    run = run_simulation(build_six_personas(), mode="deterministic")
    report = score_simulation(run)

    emergencies = [e for e in report.event_scores if e.alert_type == "live_emergency"]
    assert len(emergencies) == 2
    assert all(e.detected and e.time_to_detect_days == 0 for e in emergencies)
    assert all(e.severity_detected == "critical" for e in emergencies)


def test_svg_chart_and_report_serialization() -> None:
    personas = build_six_personas()
    run = run_simulation(personas, mode="deterministic")
    report = score_simulation(run)

    payload = json.loads(json.dumps(report.to_dict()))
    assert payload["total_calls"] == 180
    assert len(payload["persona_summaries"]) == 6

    svg = render_evaluation_svg(report, run)
    assert svg.startswith("<svg ")
    assert svg.endswith("</svg>")
    for p in personas:
        assert p.name in svg
