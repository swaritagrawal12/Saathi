import re
from typing import Literal, Protocol

from google import genai
from google.genai import types

from app.agent.safety import evaluate_live_safety
from app.config import Settings
from app.extractor.schema import CallExtraction, EvidenceQuotes
from app.llm.client import ChatMessage, generate_content_with_retry

EXTRACTOR_SYSTEM_PROMPT = """You are a careful post-call clinical-note extractor for Saathi, an elder check-in companion.
Read the transcript (Hindi, English, or Hinglish) and extract structured signals for the family.

STRICT RULES:
1. Never guess or hallucinate. If a field was not mentioned or is unclear, use "unknown" (for sleep/meals/meds_taken) or null (for mood).
2. Ground every non-empty signal with a short verbatim quote from the elder in evidence_quotes.
3. For mood_reason, write 1-2 short sentences explaining HOW you interpreted the elder's mood (words, energy, concerns, or positive topics mentioned).
4. For daily_activities, list specific daily tasks or routines mentioned (e.g. "Morning walk", "Puja", "Breakfast", "Took BP medicine", "Afternoon rest", "Evening walk") with status ('completed', 'partial', or 'skipped'), optional time_hint, and a verbatim quote.
5. Never name a medical diagnosis. Record only what the elder actually reported (e.g. "right knee pain", never "arthritis").
6. For red_flags, include any medical emergency (chest pain, breathlessness, dizziness, fainting) AND any injury or accident where the elder got hurt (e.g. "slipped in bathroom", "burn while cooking", "fell near stairs", "cut hand"). Do NOT treat obvious jokes or hyperbole (e.g. "boredom se mar rahi hoon") as red_flags.
7. For elder_needs, extract anything the elder says they need or are running out of:
   - category='medicine' for medicines/tablets/syrups running low or needed
   - category='repair' for broken/leaking/malfunctioning items (tap, fan, AC, geyser, phone, glasses)
   - category='food_stock' for kitchen/grocery items out of stock or low (milk, atta, vegetables, tea, sugar, fruit)
   - category='other' for anything else needed
8. Check the provided OPEN FOLLOW-UPS list: if the elder clearly answered or updated one during this call, include that exact follow-up string in closed_followups.
9. Extract up to 3 useful new facts, next-call follow-ups, or things the elder asked Saathi or their family to remember into new_memories (use type='follow_up' for reminders/requests for the family)."""


class SignalExtractor(Protocol):
    """Interface for post-call structured signal extraction."""

    def extract(
        self,
        *,
        elder_name: str,
        messages: list[ChatMessage],
        open_followups: list[str] | None = None,
    ) -> CallExtraction:
        """Extract structured wellness signals and memory updates from a transcript."""
        ...


def format_transcript_for_extraction(
    *,
    elder_name: str,
    messages: list[ChatMessage],
    open_followups: list[str] | None = None,
) -> str:
    """Format call dialogue and open follow-ups into a clean prompt for extraction."""
    followups_block = (
        "\n".join(f"- {item}" for item in open_followups)
        if open_followups
        else "- None"
    )
    dialogue_lines = [
        f"{elder_name if m.role == 'user' else 'Saathi'}: {m.content}"
        for m in messages
    ]
    dialogue_block = "\n".join(dialogue_lines) if dialogue_lines else "(empty call)"
    return (
        f"OPEN FOLLOW-UPS BEFORE THIS CALL:\n{followups_block}\n\n"
        f"CALL TRANSCRIPT:\n{dialogue_block}"
    )


def _infer_signals_from_transcript(
    elder_name: str,
    messages: list[ChatMessage],
) -> tuple[int | None, str | None, Literal["yes", "no", "unknown"], EvidenceQuotes]:
    """Deterministically infer clear mood & medication cues when LLM leaves gaps or is unavailable."""
    user_turns = [m.content.strip() for m in messages if m.role == "user" and m.content.strip()]
    if not user_turns:
        return None, None, "unknown", EvidenceQuotes()

    joined = " ".join(user_turns)
    lowered = joined.lower()
    quotes = EvidenceQuotes()

    meds_taken: Literal["yes", "no", "unknown"] = "unknown"
    meds_pattern = r"(?:dawai(?:yan|yaan)?|dawa(?:i|iyan|iyaan)?|tablets?|goli(?:yan)?|bp|medicines?|meds)"
    if re.search(rf"\b{meds_pattern}\b", lowered) or re.search(
        r"दवाई|दवाइयां|दवा|गोली|गोलियां", joined
    ):
        meds_quote = next(
            (
                t
                for t in user_turns
                if re.search(rf"\b{meds_pattern}\b|दवाई|दवाइयां|दवा|गोली|गोलियां", t, re.I)
            ),
            user_turns[0],
        )
        if re.search(r"\b(nahi|na|not|forgot|bhool|skip|missed)\b|नहीं|भूल", lowered):
            meds_taken = "no"
        elif re.search(r"\b(le li|li hai|liya|taken|took|done|yes|haan|ha)\b|ले ली|ली", lowered):
            meds_taken = "yes"
        quotes.meds = meds_quote[:120]

    safety = evaluate_live_safety(joined)
    if safety is not None:
        return 1, f"{elder_name} reported an urgent health concern during the check-in.", meds_taken, quotes

    if re.search(r"\b(dard|pain|akele|akeli|lonely|sad|thakan|tired|neend nahi|weak)\b|दर्द|अकेल|थक", lowered):
        pain_quote = next(
            (
                t
                for t in user_turns
                if re.search(r"dard|pain|akele|akeli|lonely|sad|thakan|tired|weak|दर्द|अकेल|थक", t, re.I)
            ),
            user_turns[0],
        )
        quotes.mood = pain_quote[:120]
        return 2, f"{elder_name} mentioned discomfort or fatigue.", meds_taken, quotes

    if re.search(
        r"\b(bahut accha|bahut achha|bahut badiya|khush(?:i)?|happy|shandar|wonderful|suhana|first class|top class|maza)\b|खुश|बहुत अच्छा|बढ़िया",
        lowered,
    ):
        pos_quote = next(
            (t for t in user_turns if re.search(r"accha|achha|khush|happy|badiya|suhana|maza|अच्छा|खुश", t, re.I)),
            user_turns[0],
        )
        quotes.mood = pos_quote[:120]
        return 5, f"{elder_name} sounded cheerful and upbeat.", meds_taken, quotes

    if re.search(r"\b(theek|thik|accha|achha|fine|good|okay|ok|sab theek|badhiya|chai|walk)\b|ठीक|अच्छा", lowered):
        steady_quote = next(
            (t for t in user_turns if re.search(r"theek|thik|accha|achha|fine|good|ok|ठीक|अच्छा", t, re.I)),
            user_turns[0],
        )
        quotes.mood = steady_quote[:120]
        return 4, f"{elder_name} shared calmly that things are going fine.", meds_taken, quotes

    return 3, f"{elder_name} completed the check-in calmly.", meds_taken, quotes


def build_fallback_extraction(
    *,
    elder_name: str,
    messages: list[ChatMessage],
) -> CallExtraction:
    """Build a reliable non-LLM CallExtraction when Gemini is temporarily unavailable."""
    if not messages:
        return CallExtraction(
            summary="Call ended before any conversation took place.",
            confidence=1.0,
        )

    user_turns = [m.content.strip() for m in messages if m.role == "user" and m.content.strip()]
    mood, mood_reason, meds_taken, quotes = _infer_signals_from_transcript(elder_name, messages)
    safety = evaluate_live_safety(" ".join(user_turns)) if user_turns else None

    if not user_turns:
        summary = f"Check-in started for {elder_name}, ended before {elder_name} spoke."
    elif meds_taken == "yes":
        summary = f"{elder_name} checked in and shared that medicines were taken ({user_turns[-1][:90]})."
    else:
        summary = f"{elder_name} checked in with Saathi: \"{user_turns[-1][:110]}\"."

    return CallExtraction(
        summary=summary,
        mood=mood,
        mood_reason=mood_reason,
        meds_taken=meds_taken,
        red_flags=[safety.matched_phrase] if safety else [],
        evidence_quotes=quotes,
        confidence=0.65,
    )


class GeminiSignalExtractor:
    """Post-call structured JSON extractor backed by Gemini response_schema."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing. Add it to your .env file.")
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def extract(
        self,
        *,
        elder_name: str,
        messages: list[ChatMessage],
        open_followups: list[str] | None = None,
    ) -> CallExtraction:
        """Extract validated CallExtraction signals from a call transcript."""
        if not messages:
            return CallExtraction(summary="Call ended before any conversation took place.", confidence=1.0)

        prompt_text = format_transcript_for_extraction(
            elder_name=elder_name,
            messages=messages,
            open_followups=open_followups,
        )

        response, _ = generate_content_with_retry(
            self._client,
            model=self._model,
            contents=prompt_text,
            config=types.GenerateContentConfig(
                system_instruction=EXTRACTOR_SYSTEM_PROMPT,
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=CallExtraction,
            ),
        )
        extraction = CallExtraction.model_validate_json(response.text or "{}")
        fallback_mood, fallback_reason, fallback_meds, fallback_quotes = _infer_signals_from_transcript(
            elder_name, messages
        )
        if extraction.mood is None and fallback_mood is not None:
            extraction.mood = fallback_mood
            if not extraction.mood_reason and fallback_reason:
                extraction.mood_reason = fallback_reason
            if not extraction.evidence_quotes.mood and fallback_quotes.mood:
                extraction.evidence_quotes.mood = fallback_quotes.mood
        if extraction.meds_taken == "unknown" and fallback_meds != "unknown":
            extraction.meds_taken = fallback_meds
            if not extraction.evidence_quotes.meds and fallback_quotes.meds:
                extraction.evidence_quotes.meds = fallback_quotes.meds
        return extraction


def get_signal_extractor(settings: Settings) -> SignalExtractor:
    """Build the configured post-call SignalExtractor."""
    provider = settings.llm_provider.lower().strip()
    if provider == "gemini":
        return GeminiSignalExtractor(
            api_key=settings.gemini_api_key,
            model=settings.llm_model_extractor,
        )
    raise ValueError(f"Unsupported LLM_PROVIDER for extractor: {settings.llm_provider}")
