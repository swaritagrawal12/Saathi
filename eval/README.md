# Evaluation Suite

Week 6 30-day synthetic benchmark & Week 2 Hindi/Hinglish STT evaluation suite:

- `personas/` — 6 synthetic elder profiles & 30-day hidden event scripts (180 calls total):
  1. `kamla_devi` — Medicine adherence slip (`meds_streak`) + refill/tap follow-ups
  2. `harbhajan_singh` — Recurring knee pain (`pain_recurring`) + poor sleep (`sleep_decline`)
  3. `savitri_sharma` — Post-visit social isolation (`mood_drop`) + family event recall
  4. `mohan_lal` — Missed calls (`missed_calls`) + cognitive cues (`confusion_pattern`)
  5. `lakshmi_iyer` — Acute chest pain & bathroom fall (`live_emergency`, 0-day lag target)
  6. `ramesh_joshi` — "The Joker" playful Hinglish humor & negations (false-positive stress test)
- `simulator/` — 180-call text-mode runner (`InMemoryElderStore`, budgeted `MemoryPack`, `evaluate_live_safety`, post-call extractor, `analyze_14d_trends`)
- `scoring/` — Computes Alert Recall, Time to Detect, False Alerts / Month, Extraction Accuracy, Memory Recall (<1,000 tokens), and standalone SVG chart export
- `run_30day_eval.py` — CLI runner producing `results/sim_30day_report.json` and `results/sim_30day_charts.svg`
- `stt_benchmark.py` & `stt_clips/` — Week 2 20-clip Hindi/Hinglish STT comparison (`results/stt_benchmark.json`)

## Run 30-Day Simulation (Offline, Zero-Cost)

```bash
backend/.venv/bin/python eval/run_30day_eval.py
```

## Optional Live Gemini Subset Verification

```bash
backend/.venv/bin/python eval/run_30day_eval.py --mode live --personas lakshmi_iyer --days 5
```
