"""Generate a clean standalone SVG report chart for the 30-day simulation results."""

from html import escape

from eval.scoring.metrics import EvaluationReport
from eval.simulator.runner import SimulationRunResult


def render_evaluation_svg(
    report: EvaluationReport,
    run: SimulationRunResult,
) -> str:
    """Build a crisp SVG summary visualizing KPI cards, extraction bars & 30-day timelines."""
    width = 1040
    row_height = 46
    timeline_top = 415
    height = timeline_top + len(run.persona_results) * row_height + 90

    ttd_label = (
        f"{report.avg_time_to_detect_days:.1f}d"
        if report.avg_time_to_detect_days is not None
        else "n/a"
    )
    kpis = [
        ("TOTAL CALLS", f"{report.total_calls}", f"{len(run.persona_results)} elders × 30d", "#5B4CE6"),
        ("ALERT RECALL", f"{report.alert_recall * 100:.0f}%", f"{report.detected_alerts_count}/{report.expected_alerts_count} planted", "#0D9488"),
        ("TIME TO DETECT", ttd_label, f"Max lag {report.max_time_to_detect_days or 0}d", "#0284C7"),
        ("FALSE ALERTS / MO", f"{report.false_alerts_per_month:.2f}", f"Joker FPs: {report.joker_false_alerts}", "#059669" if report.false_alerts_count == 0 else "#D97706"),
        ("EXTRACTION ACC", f"{report.extraction_accuracy * 100:.1f}%", f"Mood ±1: {report.extraction_breakdown.get('mood_within_1', 1.0)*100:.0f}%", "#5B4CE6"),
        ("MEMORY RECALL", f"{report.memory_recall * 100:.0f}%", f"Peak {report.max_memory_tokens}/1000 tok", "#7C3AED"),
    ]

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<defs><style>',
        '.title{font:700 22px "DM Sans",-apple-system,BlinkMacSystemFont,sans-serif;fill:#0F172A}',
        '.sub{font:500 13px "DM Sans",-apple-system,BlinkMacSystemFont,sans-serif;fill:#475569}',
        '.h2{font:700 15px "DM Sans",-apple-system,BlinkMacSystemFont,sans-serif;fill:#0F172A}',
        '.kpi-lbl{font:700 10px "DM Sans",-apple-system,BlinkMacSystemFont,sans-serif;fill:#64748B;letter-spacing:0.8px}',
        '.kpi-val{font:700 24px "DM Sans",-apple-system,BlinkMacSystemFont,sans-serif;fill:#0F172A}',
        '.kpi-sub{font:500 11px "DM Sans",-apple-system,BlinkMacSystemFont,sans-serif;fill:#64748B}',
        '.lbl{font:600 12px "DM Sans",-apple-system,BlinkMacSystemFont,sans-serif;fill:#1E293B}',
        '.muted{font:500 11px "DM Sans",-apple-system,BlinkMacSystemFont,sans-serif;fill:#64748B}',
        '</style></defs>',
        f'<rect width="{width}" height="{height}" fill="#FAF8F4" rx="20"/>',
        '<text x="36" y="46" class="title">Saathi · Week 6 30-Day Simulation &amp; Evaluation Report</text>',
        f'<text x="36" y="68" class="sub">Mode: {escape(report.mode)} · Live Safety Hook + Post-Call Extractor + Budgeted MemoryPack + 14-Day Trend Engine</text>',
    ]

    # KPI Row
    card_w = 152
    gap = 12
    for idx, (label, value, sub, accent) in enumerate(kpis):
        x = 36 + idx * (card_w + gap)
        y = 88
        parts.append(
            f'<rect x="{x}" y="{y}" width="{card_w}" height="86" rx="14" fill="#FFFFFF" stroke="#E2E8F0"/>'
        )
        parts.append(f'<rect x="{x}" y="{y}" width="5" height="86" rx="3" fill="{accent}"/>')
        parts.append(f'<text x="{x + 14}" y="{y + 22}" class="kpi-lbl">{escape(label)}</text>')
        parts.append(f'<text x="{x + 14}" y="{y + 52}" class="kpi-val">{escape(value)}</text>')
        parts.append(f'<text x="{x + 14}" y="{y + 72}" class="kpi-sub">{escape(sub)}</text>')

    # Extraction Breakdown Bars
    parts.append('<text x="36" y="210" class="h2">Signal Extraction &amp; Recall Accuracy Breakdown</text>')
    bar_items = [
        ("Alert Recall", report.alert_recall, "#0D9488"),
        ("Memory Recall", report.memory_recall, "#7C3AED"),
        ("Mood (±1 pt)", report.extraction_breakdown.get("mood_within_1", 1.0), "#5B4CE6"),
        ("Medicines", report.extraction_breakdown.get("meds_taken", 1.0), "#0284C7"),
        ("Sleep Quality", report.extraction_breakdown.get("sleep", 1.0), "#2563EB"),
        ("Meals / Appetite", report.extraction_breakdown.get("meals", 1.0), "#059669"),
        ("Pain Sites", report.extraction_breakdown.get("pain_sites", 1.0), "#D97706"),
        ("Red Flags", report.extraction_breakdown.get("red_flags", 1.0), "#DC2626"),
        ("Follow-up Closures", report.extraction_breakdown.get("closed_followups", 1.0), "#4F46E5"),
    ]
    col_x = [36, 376, 716]
    for idx, (name, score, color) in enumerate(bar_items):
        col = idx % 3
        row = idx // 3
        bx = col_x[col]
        by = 230 + row * 48
        pct = max(0.0, min(1.0, score)) * 100
        parts.append(f'<text x="{bx}" y="{by + 12}" class="lbl">{escape(name)}</text>')
        parts.append(
            f'<text x="{bx + 286}" y="{by + 12}" text-anchor="end" class="lbl">{pct:.0f}%</text>'
        )
        parts.append(
            f'<rect x="{bx}" y="{by + 20}" width="286" height="10" rx="5" fill="#E2E8F0"/>'
        )
        parts.append(
            f'<rect x="{bx}" y="{by + 20}" width="{286 * score:.1f}" height="10" rx="5" fill="{color}"/>'
        )

    # 30-Day Swimlane Timeline
    parts.append(
        '<text x="36" y="395" class="h2">30-Day Call &amp; Alert Timeline Across 6 Synthetic Personas</text>'
    )
    lane_x = 240
    day_step = 24.5
    for day in (1, 5, 10, 15, 20, 25, 30):
        dx = lane_x + (day - 1) * day_step
        parts.append(f'<text x="{dx + 7}" y="{timeline_top - 4}" text-anchor="middle" class="muted">D{day}</text>')

    for idx, p_res in enumerate(run.persona_results):
        ry = timeline_top + 14 + idx * row_height
        parts.append(f'<text x="36" y="{ry + 10}" class="lbl">{escape(p_res.persona.name)}</text>')
        parts.append(f'<text x="36" y="{ry + 24}" class="muted">{escape(p_res.persona.archetype[:30])}</text>')

        alerts_by_day: dict[int, list[str]] = {}
        for a in p_res.fired_alerts:
            alerts_by_day.setdefault(a.day, []).append(a.severity)

        for trace in p_res.day_traces:
            cx = lane_x + (trace.day - 1) * day_step
            severities = alerts_by_day.get(trace.day, [])
            if "critical" in severities:
                fill = "#DC2626"
            elif "warning" in severities:
                fill = "#F59E0B"
            elif trace.call_status == "missed":
                fill = "#94A3B8"
            elif trace.script.pain_sites or trace.script.confusion_markers or trace.script.meds_taken == "no" or (trace.script.mood or 4) <= 2:
                fill = "#BAE6FD"
            else:
                fill = "#10B981"
            parts.append(f'<rect x="{cx:.1f}" y="{ry}" width="16" height="18" rx="4" fill="{fill}"/>')

    # Legend
    ly = height - 42
    legend = [
        ("#10B981", "Healthy Call"),
        ("#BAE6FD", "Symptom / Signal Shift"),
        ("#94A3B8", "Missed Call"),
        ("#F59E0B", "Warning Alert Fired"),
        ("#DC2626", "Critical Alert Fired"),
    ]
    lx = 36
    for color, label in legend:
        parts.append(f'<rect x="{lx}" y="{ly}" width="14" height="14" rx="4" fill="{color}"/>')
        parts.append(f'<text x="{lx + 20}" y="{ly + 11}" class="muted">{escape(label)}</text>')
        lx += 155

    parts.append("</svg>")
    return "\n".join(parts)
