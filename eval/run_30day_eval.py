"""Run Saathi's 6-persona, 30-day (180-call) simulation and generate scored reports.

Usage:
    backend/.venv/bin/python eval/run_30day_eval.py
    backend/.venv/bin/python eval/run_30day_eval.py --mode live --personas lakshmi_iyer --days 5
"""

import argparse
import json
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from eval.personas import build_six_personas  # noqa: E402
from eval.scoring import render_evaluation_svg, score_simulation  # noqa: E402
from eval.simulator import run_simulation  # noqa: E402

RESULTS_JSON = ROOT_DIR / "eval" / "results" / "sim_30day_report.json"
RESULTS_SVG = ROOT_DIR / "eval" / "results" / "sim_30day_charts.svg"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Saathi 30-day synthetic evaluation.")
    parser.add_argument(
        "--mode",
        choices=("deterministic", "live"),
        default="deterministic",
        help="Simulation backend mode: 'deterministic' (offline, $0) or 'live' (Gemini API).",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="Days per persona (1-30, default 30 -> 180 total calls).",
    )
    parser.add_argument(
        "--personas",
        default="",
        help="Optional comma-separated persona IDs to filter (default: all 6).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.4,
        help="Optional delay seconds between live Gemini calls.",
    )
    args = parser.parse_args()

    personas = build_six_personas()
    if args.personas.strip():
        wanted = {p.strip() for p in args.personas.split(",") if p.strip()}
        personas = [p for p in personas if p.persona_id in wanted]
        if not personas:
            print(f"No matching personas found for: {args.personas}")
            sys.exit(1)

    max_days = max(1, min(30, args.days))
    run = run_simulation(
        personas,
        mode=args.mode,
        max_days=max_days,
        delay_seconds=args.delay,
    )
    report = score_simulation(run)

    RESULTS_JSON.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_JSON.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    RESULTS_SVG.write_text(render_evaluation_svg(report, run), encoding="utf-8")

    print(
        f"Saathi 30-Day Simulation ({report.mode}) | "
        f"{report.total_calls} calls across {len(report.persona_summaries)} personas "
        f"in {report.elapsed_ms} ms\n"
    )
    print(f"{'Metric':<28} {'Value':>14} {'Notes'}")
    print("-" * 70)
    ttd = f"{report.avg_time_to_detect_days:.2f} days" if report.avg_time_to_detect_days is not None else "n/a"
    print(f"{'Alert Recall':<28} {report.alert_recall * 100:>13.1f}% {report.detected_alerts_count}/{report.expected_alerts_count} planted alerts caught")
    print(f"{'Avg Time to Detect':<28} {ttd:>14} Max lag: {report.max_time_to_detect_days} day(s)")
    print(f"{'False Alerts / Month':<28} {report.false_alerts_per_month:>14.2f} Joker FPs: {report.joker_false_alerts}")
    print(f"{'Extraction Accuracy':<28} {report.extraction_accuracy * 100:>13.1f}% Mood ±1: {report.extraction_breakdown['mood_within_1']*100:.1f}%")
    print(f"{'Memory Recall (<1000 tok)':<28} {report.memory_recall * 100:>13.1f}% {report.memory_checks_passed}/{report.memory_checks_total} (peak {report.max_memory_tokens} tok)")

    print("\nPer-Persona Breakdown:")
    print(f"{'Persona':<18} {'Calls':>5} {'Alerts':>8} {'False':>6} {'Extract':>9} {'MemRec':>8} {'MaxTok':>7}")
    print("-" * 70)
    for p in report.persona_summaries:
        mem_str = f"{p.memory_recall * 100:.0f}%" if p.memory_recall is not None else "n/a"
        print(
            f"{p.name:<18} {p.days_run:>5} {p.detected_alerts}/{p.expected_alerts:>6} "
            f"{p.false_alerts:>6} {p.extraction_accuracy * 100:>8.1f}% {mem_str:>8} {p.max_memory_tokens:>7}"
        )

    print(f"\nSaved JSON report -> {RESULTS_JSON}")
    print(f"Saved SVG charts  -> {RESULTS_SVG}")


if __name__ == "__main__":
    main()
