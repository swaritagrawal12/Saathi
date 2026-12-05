# Decisions Log

A running log of key technical, product, and ethical choices—and why we made them.

## ADR-001: Monorepo layout (`backend/`, `frontend/`, `eval/`, `docs/`)
- **Date:** 2026-12-05
- **Decision:** Keep the FastAPI backend, Next.js frontend, evaluation simulator, and docs in one repository.
- **Why:** Makes local development, CI testing, and portfolio review simple while keeping Python AI/eval tooling cleanly separated from the React UI.

## ADR-002: Config-driven LLM wrapper (planned in Week 1)
- **Date:** 2026-12-05
- **Decision:** Route all LLM calls through a single backend wrapper controlled by environment variables (`LLM_PROVIDER`, `LLM_MODEL_LIVE`, `LLM_MODEL_EXTRACTOR`).
- **Why:** Voice chat needs low latency (small fast model), while post-call extraction needs high accuracy (stronger model). A thin wrapper lets us swap providers and benchmark models without rewriting business logic.
