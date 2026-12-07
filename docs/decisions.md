# Decisions Log

A running log of key technical, product, and ethical choices—and why we made them.

## ADR-001: Monorepo layout (`backend/`, `frontend/`, `eval/`, `docs/`)
- **Date:** 2026-12-05
- **Decision:** Keep the FastAPI backend, Next.js frontend, evaluation simulator, and docs in one repository.
- **Why:** Makes local development, CI testing, and portfolio review simple while keeping Python AI/eval tooling cleanly separated from the React UI.

## ADR-002: Config-driven LLM wrapper starting with Gemini
- **Date:** 2026-12-05
- **Decision:** Route all LLM calls through a single backend wrapper controlled by environment variables (`LLM_PROVIDER`, `LLM_MODEL_LIVE`, `LLM_MODEL_EXTRACTOR`), starting with `gemini` (`gemini-3.5-flash-lite` for live calls, `gemini-3.5-flash` for post-call extraction).
- **Why:** Voice chat needs low latency and low cost per turn, while post-call extraction needs high accuracy. A thin wrapper lets us swap providers and benchmark models without rewriting business logic.

## ADR-003: Upgrade from browser speechSynthesis to Gemini TTS (`gemini-3.8-flash-lite-tts`)
- **Date:** 2026-12-05
- **Decision:** Keep browser `speechSynthesis` only as a fallback and use `gemini-3.8-flash-lite-tts` (`language_code="hi-IN"`, `voice_name="Kore"`) behind `TTSClient` (`POST /tts`) as the primary voice, passing only the exact reply text (no style instruction prefix).
- **Why:** Built-in browser voices sound robotic and pronounce Hinglish poorly, whereas Gemini TTS delivers warm, natural Indian Hinglish prosody using the existing API key. Passing only reply text avoids having the TTS model read style instructions aloud.

## ADR-004: Use `ThinkingLevel.MINIMAL` for live voice turns
- **Date:** 2026-12-05
- **Decision:** Set `ThinkingConfig(thinking_level=ThinkingLevel.MINIMAL)` on `gemini-3.5-flash-lite` for live check-in turns.
- **Why:** Default thinking caused ~4.8 s LLM latency per turn. Switching to `MINIMAL` cut LLM response time to ~1.0 s, bringing total voice round-trip time down sharply while keeping warm conversational quality.

## ADR-005: Default TTS to `edge-tts` Indian neural voices
- **Date:** 2026-12-05
- **Decision:** Switch default `TTS_PROVIDER` from `gemini` to `edge` (`en-IN-NeerjaExpressiveNeural` for Romanized Hinglish, auto-switching to `hi-IN-SwaraNeural` for Devanagari).
- **Why:** Gemini TTS free tier has a strict 10 requests/day limit (`429 RESOURCE_EXHAUSTED`), which silently triggered robotic browser fallback. `edge-tts` has no daily cap, produces natural Indian Hinglish MP3 audio (~33 KB), and stays swappable behind `TTSClient`.

## ADR-006: Standardize Gemini calls on `gemini-3.5-flash-lite`
- **Date:** 2026-12-06
- **Decision:** Use `gemini-3.5-flash-lite` as the default for both chat (`LLM_MODEL_LIVE`) and audio transcription (`STT_MODEL`), with `ThinkingLevel.MINIMAL` and `temperature=0.0` for STT.
- **Why:** `gemini-3.5-transcribe` hit free-tier `429 RESOURCE_EXHAUSTED` quota limits quickly, whereas `gemini-3.5-flash-lite` supports multimodal audio transcription in ~920 ms with higher free-tier availability.

## ADR-007: Add local `faster-whisper` (`whisper_local`, `small`) + Hinglish transliteration
- **Date:** 2026-12-06
- **Decision:** Add `LocalWhisperSTTClient` (`faster-whisper` `small`, `compute_type="int8"`, `vad_filter=True`) guided by a Devanagari `initial_prompt`, then convert Devanagari output to readable Roman Hinglish via an offline transliterator (`devanagari_to_hinglish`).
- **Why:** `whisper-base` (74M) with a Romanized prompt garbled Hindi into broken English or Urdu script. Using `small` (244M) with a Devanagari prompt preserves Hindi accuracy, and offline transliteration keeps chat transcripts easy to read in Hinglish with zero API quota usage.

## ADR-008: Week 2 20-Clip Hindi/Hinglish STT Benchmark Results
- **Date:** 2026-12-06
- **Benchmark (20 recorded Hinglish clips across all 3 models):**
  - `whisper-base`: **95.1% avg WER**, **7.9% keyword recall**, **720 ms** median latency
  - `whisper-small` (+ Devanagari prompt + transliterator): **62.5% avg WER**, **45.0% keyword recall**, **2183 ms** median latency
  - `gemini-3.5-flash-lite` (multimodal audio): **21.9% avg WER**, **80.4% keyword recall**, **1330 ms** median latency
- **Decision:** Keep `gemini-3.5-flash-lite` as the highest-accuracy primary STT for production/demos, and keep `whisper_local` (`small`) as the zero-quota offline local fallback during heavy development.

## ADR-009: Supabase Postgres + `pgvector` (768-dim) Memory Store with 1,000-Token Budget
- **Date:** 2026-12-06
- **Decision:** Store `elders`, `calls`, `call_signals`, `memories`, `baselines`, and `alerts` in Supabase Postgres (`ap-south-1`), using `extensions.vector(768)` (`gemini-embedding-001`) with an HNSW cosine index and RLS enabled on all tables. Bound pre-call context via `trim_memory_pack_to_budget(max_tokens=1000)` prioritizing profile + open follow-ups over older semantic memories.
- **Why:** 768 dimensions stays well below `pgvector`'s 2,000-dim HNSW limit while cutting storage 4×. Token-budgeting keeps prompts fast (~556–753 ms live) and predictable as call history grows.

## ADR-010: Deterministic Live Safety Hook + 14-Day Personal Trend Engine (Week 5)
- **Date:** 2026-12-07
- **Decision:** Add a zero-latency bilingual safety rule engine (`evaluate_live_safety`) inside `POST /chat` that persists deduplicated `live_emergency` alerts immediately, and compute rolling 14-day personal baselines (`mood`, `meds_adherence`, `sleep_quality`, `meals_quality`, `pain_reports`, `confusion_markers`) plus multi-call anomaly alerts (`mood_drop`, `meds_streak`, `sleep_decline`, `pain_recurring`, `confusion_pattern`, `missed_calls`) into `public.baselines` and `public.alerts` after every completed call and via `POST /dashboard/trends/recompute`.
- **Why:** Single-call keyword flags catch acute emergencies, while comparing the latest 3 calls against an elder's own prior 14-day baseline catches gradual shifts (missed medicine streaks, declining mood/sleep, recurring pain) without requiring extra LLM calls or hallucination risk.

## ADR-011: Resend Email Alerts, Explicit Consent Gate, Time-Aware Noor Persona & Auto-Save
- **Date:** 2026-12-07
- **Decision:** Add `ResendEmailNotifier` (dispatched on live safety triggers, red flags, and newly opened/escalated trend alerts when `RESEND_API_KEY` + contact/fallback email are configured), expose explicit elder consent gating (`consent_date` toggle + HTTP 403 block in `/chat` when paused + visible AI-companion disclosure card on `/`), inject time-of-day check-in rules (`before 12 PM` breakfast/walk, `12–4 PM` lunch, `4–7 PM` evening tea, `after 7 PM` dinner + whole-day summary), shift persona greeting to Option 5 Noor Hinglish, and auto-save transcripts on farewell cues or tab leave.
- **Why:** Completes Week 5 safety, consent transparency, external family alerting, and effortless end-of-call persistence without adding required database migrations or breaking unconfigured local dev environments.
