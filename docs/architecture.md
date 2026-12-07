# Architecture

*(Expanded as each phase is built.)*

Saathi runs two connected loops around a single Postgres + pgvector memory store:
1. **During the call (real time):** Voice layer (STT/TTS) ↔ Conversation agent + Live safety check (`backend/app/agent/safety.py` in `POST /chat`, persisting deduplicated `live_emergency` alerts immediately).
2. **After the call (within minutes):** Post-call extractor (`backend/app/extractor/`) → 14-day Trend engine (`backend/app/trends/engine.py` computing rolling `baselines` and multi-call `alerts`) → Family summaries, needs triage & alerts (`/dashboard`).
