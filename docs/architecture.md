# Architecture

*(To be expanded as each phase is built.)*

Saathi runs two connected loops around a single Postgres + pgvector memory store:
1. **During the call (real time):** Voice layer (STT/TTS) ↔ Conversation agent + Live safety check.
2. **After the call (within minutes):** Post-call extractor → Trend engine (14-day baseline) → Family summaries & alerts.
