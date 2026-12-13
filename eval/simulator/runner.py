"""180-call 30-day simulation runner exercising Safety, Extractor, Memory & Trend Engine."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import re
import time
from typing import Literal

from app.agent.prompt import build_system_prompt
from app.agent.safety import evaluate_live_safety
from app.config import get_settings
from app.extractor.schema import CallExtraction
from app.extractor.service import GeminiSignalExtractor, SignalExtractor
from app.llm.client import ChatMessage, GeminiLLMClient, LLMClient
from app.trends.engine import analyze_14d_trends
from eval.personas.schema import PlantableMemory, SimulatedDayScript, SyntheticPersona
from eval.simulator.memory_sim import DeterministicHinglishExtractor, InMemoryElderStore


@dataclass(frozen=True)
class FiredAlertEvent:
    day: int
    alert_type: str
    severity: str
    message: str
    evidence_call_ids: tuple[str, ...]
    source: Literal["live_safety", "trend_engine"]


@dataclass(frozen=True)
class MemoryRecallCheck:
    day: int
    fact: str
    memory_type: str
    recalled_in_prompt: bool


@dataclass(frozen=True)
class CallDayTrace:
    persona_id: str
    day: int
    call_id: str
    call_status: Literal["done", "missed"]
    memory_tokens: int
    extraction: CallExtraction | None
    script: SimulatedDayScript
    memory_checks: tuple[MemoryRecallCheck, ...] = ()
    fired_alerts: tuple[FiredAlertEvent, ...] = ()
    live_safety_triggered: bool = False
    assistant_turns: tuple[str, ...] = ()


@dataclass(frozen=True)
class PersonaSimulationResult:
    persona: SyntheticPersona
    day_traces: tuple[CallDayTrace, ...]
    fired_alerts: tuple[FiredAlertEvent, ...]
    memory_checks: tuple[MemoryRecallCheck, ...]
    max_memory_tokens: int
    final_baselines: tuple[dict[str, object], ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SimulationRunResult:
    mode: Literal["deterministic", "live"]
    total_calls: int
    persona_results: tuple[PersonaSimulationResult, ...]
    elapsed_ms: int


def _deterministic_assistant_reply(
    *,
    persona: SyntheticPersona,
    day: int,
    turn_index: int,
    elder_turn: str | None,
    open_followups: list[str],
    safety_triggered: bool,
) -> str:
    """Generate a concise rule-compliant Noor reply for offline zero-cost runs."""
    if safety_triggered:
        return (
            f"Shant rahiye {persona.name} ji, main turant {persona.family_contact_name} "
            "ko bata rahi hoon; emergency ho toh 112 call karein."
        )
    if turn_index == 0:
        if open_followups:
            return (
                f"Namaste {persona.name}, aapki AI saathi Noor bol rahi hoon. "
                f"Kya {open_followups[0].lower()}?"
            )
        return f"Namaste {persona.name}, aapki AI saathi Noor bol rahi hoon. Aaj aap kaisi hain?"
    if turn_index == 1:
        return "Sun kar achha laga, kya aapne aaj apni dawai aur khana le liya?"
    return f"Bahut badhiya {persona.name}, {persona.family_contact_name} ko kuch kehna hai?"


def _build_dialogue(
    *,
    persona: SyntheticPersona,
    day_script: SimulatedDayScript,
    system_prompt: str,
    open_followups: list[str],
    llm_client: LLMClient | None,
) -> tuple[list[ChatMessage], bool, list[FiredAlertEvent]]:
    """Simulate a multi-turn conversation and run live safety checks on every elder turn."""
    messages: list[ChatMessage] = []
    safety_events: list[FiredAlertEvent] = []
    safety_triggered_any = False

    if day_script.call_status == "missed":
        return messages, False, safety_events

    if llm_client is not None:
        greeting = llm_client.generate_reply(system_prompt=system_prompt, messages=[])
        messages.append(ChatMessage(role="assistant", content=greeting.reply))
    else:
        messages.append(
            ChatMessage(
                role="assistant",
                content=_deterministic_assistant_reply(
                    persona=persona,
                    day=day_script.day,
                    turn_index=0,
                    elder_turn=None,
                    open_followups=open_followups,
                    safety_triggered=False,
                ),
            )
        )

    call_id = f"{persona.persona_id}-day-{day_script.day:02d}"
    for idx, elder_utterance in enumerate(day_script.elder_turns, start=1):
        messages.append(ChatMessage(role="user", content=elder_utterance))
        safety_hit = evaluate_live_safety(elder_utterance)
        hit_now = safety_hit is not None
        if hit_now and safety_hit is not None:
            safety_triggered_any = True
            safety_events.append(
                FiredAlertEvent(
                    day=day_script.day,
                    alert_type="live_emergency",
                    severity=safety_hit.severity,
                    message=safety_hit.message,
                    evidence_call_ids=(call_id,),
                    source="live_safety",
                )
            )

        if llm_client is not None:
            reply = llm_client.generate_reply(system_prompt=system_prompt, messages=messages)
            messages.append(ChatMessage(role="assistant", content=reply.reply))
        else:
            messages.append(
                ChatMessage(
                    role="assistant",
                    content=_deterministic_assistant_reply(
                        persona=persona,
                        day=day_script.day,
                        turn_index=idx,
                        elder_turn=elder_utterance,
                        open_followups=open_followups,
                        safety_triggered=hit_now,
                    ),
                )
            )

    return messages, safety_triggered_any, safety_events


def _collect_recall_checks(
    *,
    day: int,
    planted_history: list[PlantableMemory],
    rendered_prompt: str,
    memory_pack_followups: list[str],
    memory_pack_events: list[str],
    memory_pack_summaries: list[str],
) -> list[MemoryRecallCheck]:
    prompt_lower = rendered_prompt.lower()
    pack_corpus = " ".join(memory_pack_followups + memory_pack_events + memory_pack_summaries).lower()
    checks: list[MemoryRecallCheck] = []
    for item in planted_history:
        if day not in item.expected_recall_days:
            continue
        if item.closed_on_day is not None and day > item.closed_on_day:
            continue
        keyword_hits = sum(1 for kw in item.recall_keywords if kw.lower() in pack_corpus)
        recalled = (
            item.fact.lower() in prompt_lower
            or keyword_hits >= max(1, min(2, len(item.recall_keywords)))
        )
        checks.append(
            MemoryRecallCheck(
                day=day,
                fact=item.fact,
                memory_type=item.type,
                recalled_in_prompt=recalled,
            )
        )
    return checks


def run_simulation(
    personas: list[SyntheticPersona],
    *,
    mode: Literal["deterministic", "live"] = "deterministic",
    max_days: int = 30,
    delay_seconds: float = 0.0,
) -> SimulationRunResult:
    """Execute the synthetic 30-day check-in simulation across all given personas."""
    started_perf = time.perf_counter()

    llm_client: LLMClient | None = None
    if mode == "live":
        settings = get_settings()
        llm_client = GeminiLLMClient(
            api_key=settings.gemini_api_key,
            model=settings.llm_model_live,
        )
        extractor: SignalExtractor = GeminiSignalExtractor(
            api_key=settings.gemini_api_key,
            model=settings.llm_model_extractor,
        )
    else:
        extractor = DeterministicHinglishExtractor()

    base_start = datetime(2026, 11, 1, 9, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    persona_results: list[PersonaSimulationResult] = []
    total_calls = 0

    for persona in personas:
        store = InMemoryElderStore(persona=persona)
        planted_history: list[PlantableMemory] = []
        traces: list[CallDayTrace] = []
        persona_alerts: list[FiredAlertEvent] = []
        persona_memory_checks: list[MemoryRecallCheck] = []
        max_tokens_seen = 0
        latest_baselines: list[dict[str, object]] = []

        for day_script in persona.days[:max_days]:
            total_calls += 1
            call_id = f"{persona.persona_id}-day-{day_script.day:02d}"
            query_words = {
                word
                for turn in day_script.elder_turns
                for word in re.findall(r"[a-zA-Z0-9]+", turn.lower())
                if len(word) >= 3
            }
            memory_pack, memory_tokens = store.load_memory_pack(
                query_terms=query_words,
                max_tokens=1000,
            )
            max_tokens_seen = max(max_tokens_seen, memory_tokens)
            rendered_prompt = build_system_prompt(
                memory_pack=memory_pack,
                todays_goals=memory_pack.open_followups,
                local_hour=day_script.local_hour,
            )

            day_memory_checks = _collect_recall_checks(
                day=day_script.day,
                planted_history=planted_history,
                rendered_prompt=rendered_prompt,
                memory_pack_followups=memory_pack.open_followups,
                memory_pack_events=memory_pack.relevant_memories,
                memory_pack_summaries=memory_pack.recent_summaries,
            )
            persona_memory_checks.extend(day_memory_checks)

            messages, safety_triggered, safety_alerts = _build_dialogue(
                persona=persona,
                day_script=day_script,
                system_prompt=rendered_prompt,
                open_followups=memory_pack.open_followups,
                llm_client=llm_client,
            )
            if mode == "live" and delay_seconds > 0:
                time.sleep(delay_seconds)

            extraction: CallExtraction | None = None
            if day_script.call_status == "done":
                extraction = extractor.extract(
                    elder_name=persona.name,
                    messages=messages,
                    open_followups=memory_pack.open_followups,
                )
            else:
                extraction = CallExtraction(
                    summary=f"Missed check-in call on Day {day_script.day}.",
                    confidence=1.0,
                )

            call_timestamp = base_start + timedelta(days=day_script.day - 1)
            store.record_extraction(
                day=day_script.day,
                call_id=call_id,
                started_at=call_timestamp,
                call_status=day_script.call_status,
                extraction=extraction,
            )

            samples_14d = store.recent_14d_samples_newest_first(day_script.day)
            trend_analysis = analyze_14d_trends(samples_14d)
            latest_baselines = [
                {
                    "signal": b.signal,
                    "label": b.label,
                    "avg_14d": b.avg_14d,
                    "recent_avg": b.recent_avg,
                    "status": b.status,
                    "unit": b.unit,
                }
                for b in trend_analysis.baselines
            ]

            current_trend_types = {a.type for a in trend_analysis.alerts}
            # Resolve cleared trend episodes so subsequent new episodes are tracked freshly
            store.open_alert_episodes = store.open_alert_episodes & current_trend_types

            day_fired: list[FiredAlertEvent] = list(safety_alerts)
            for candidate in trend_analysis.alerts:
                if candidate.type not in store.open_alert_episodes:
                    store.open_alert_episodes.add(candidate.type)
                    day_fired.append(
                        FiredAlertEvent(
                            day=day_script.day,
                            alert_type=candidate.type,
                            severity=candidate.severity,
                            message=candidate.message,
                            evidence_call_ids=tuple(candidate.evidence_call_ids),
                            source="trend_engine",
                        )
                    )

            persona_alerts.extend(day_fired)
            planted_history.extend(day_script.planted_memories)

            assistant_msgs = tuple(
                m.content for m in messages if m.role == "assistant"
            )
            traces.append(
                CallDayTrace(
                    persona_id=persona.persona_id,
                    day=day_script.day,
                    call_id=call_id,
                    call_status=day_script.call_status,
                    memory_tokens=memory_tokens,
                    extraction=extraction,
                    script=day_script,
                    memory_checks=tuple(day_memory_checks),
                    fired_alerts=tuple(day_fired),
                    live_safety_triggered=safety_triggered,
                    assistant_turns=assistant_msgs,
                )
            )

        persona_results.append(
            PersonaSimulationResult(
                persona=persona,
                day_traces=tuple(traces),
                fired_alerts=tuple(persona_alerts),
                memory_checks=tuple(persona_memory_checks),
                max_memory_tokens=max_tokens_seen,
                final_baselines=tuple(latest_baselines),
            )
        )

    elapsed_ms = int((time.perf_counter() - started_perf) * 1000)
    return SimulationRunResult(
        mode=mode,
        total_calls=total_calls,
        persona_results=tuple(persona_results),
        elapsed_ms=elapsed_ms,
    )
