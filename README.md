# Saathi — AI Daily Check-in Caller

A voice AI companion that runs a 3–5 minute daily check-in with an elderly parent in Hindi or English, remembers past calls, extracts structured wellness signals with evidence quotes, and alerts family members when patterns change.

> **Status:** Week 1 — Setting up repo skeleton, FastAPI backend, Next.js frontend, and CI.

## Repo Layout

- `backend/` — FastAPI app, LLM wrapper, memory loader, signal extractor, alert engine, scheduler
- `frontend/` — Next.js + Tailwind call UI and family dashboard
- `eval/` — 6 synthetic personas, 30-day simulator, scoring scripts, evaluation results
- `docs/` — Architecture notes, decisions log, and prompts

## Quickstart (Local)

1. Copy `.env.example` to `.env` and add your API keys.
2. Backend:
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload
   ```
3. Run tests:
   ```bash
   cd backend
   pytest
   ```
