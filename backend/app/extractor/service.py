from typing import Protocol

from google import genai
from google.genai import types

from app.config import Settings
from app.extractor.schema import CallExtraction
from app.llm.client import ChatMessage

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

        response = self._client.models.generate_content(
            model=self._model,
            contents=prompt_text,
            config=types.GenerateContentConfig(
                system_instruction=EXTRACTOR_SYSTEM_PROMPT,
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=CallExtraction,
            ),
        )
        return CallExtraction.model_validate_json(response.text or "{}")


def get_signal_extractor(settings: Settings) -> SignalExtractor:
    """Build the configured post-call SignalExtractor."""
    provider = settings.llm_provider.lower().strip()
    if provider == "gemini":
        return GeminiSignalExtractor(
            api_key=settings.gemini_api_key,
            model=settings.llm_model_extractor,
        )
    raise ValueError(f"Unsupported LLM_PROVIDER for extractor: {settings.llm_provider}")
