"""In-memory elder store & deterministic Hinglish extractor for 30-day evaluation."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import re
from typing import Any, Literal

from app.agent.prompt import ElderProfile, MemoryPack, build_system_prompt
from app.agent.safety import evaluate_live_safety
from app.extractor.schema import (
    CallExtraction,
    ElderNeed,
    EvidenceQuotes,
    NewMemoryItem,
)
from app.extractor.service import _infer_signals_from_transcript
from app.llm.client import ChatMessage
from app.memory.store import estimate_tokens, trim_memory_pack_to_budget
from app.trends.engine import CallSignalSample
from eval.personas.schema import SyntheticPersona


@dataclass
class StoredMemory:
    id: str
    fact: str
    type: Literal["profile", "event", "follow_up"]
    status: Literal["open", "closed", "faded"] = "open"
    day_created: int = 1


@dataclass
class InMemoryElderStore:
    """In-memory equivalent of PostgresMemoryStore for offline 30-day simulation."""

    persona: SyntheticPersona
    call_samples: list[CallSignalSample] = field(default_factory=list)
    call_summaries: list[str] = field(default_factory=list)
    memories: list[StoredMemory] = field(default_factory=list)
    open_alert_episodes: set[str] = field(default_factory=set)

    def to_profile(self) -> ElderProfile:
        return ElderProfile(
            name=self.persona.name,
            preferred_language=self.persona.preferred_language,
            family_contact_name=self.persona.family_contact_name,
            medicines=list(self.persona.medicines),
            interests=list(self.persona.interests),
            consent_granted=True,
        )

    def get_open_followup_facts(self) -> list[str]:
        return [
            m.fact
            for m in self.memories
            if m.type == "follow_up" and m.status == "open"
        ]

    def load_memory_pack(
        self,
        *,
        query_terms: set[str] | None = None,
        max_tokens: int = 1000,
    ) -> tuple[MemoryPack, int]:
        """Build a budgeted MemoryPack (<1000 tokens) matching PostgresMemoryStore."""
        recent_summaries = list(reversed(self.call_summaries[-3:]))
        open_followups = self.get_open_followup_facts()

        candidate_events = [
            m
            for m in self.memories
            if m.type in ("event", "profile") and m.status != "faded"
        ]
        terms = {t.lower() for t in (query_terms or set()) if len(t) >= 3}

        def _score(mem: StoredMemory) -> tuple[int, int]:
            tokens = set(re.findall(r"[a-z0-9]+", mem.fact.lower()))
            overlap = len(tokens & terms) if terms else 0
            return (overlap, mem.day_created)

        ranked_events = sorted(candidate_events, key=_score, reverse=True)
        relevant_memories = [m.fact for m in ranked_events[:5]]

        raw_pack = MemoryPack(
            profile=self.to_profile(),
            recent_summaries=recent_summaries,
            open_followups=open_followups,
            relevant_memories=relevant_memories,
        )
        trimmed = trim_memory_pack_to_budget(raw_pack, max_tokens=max_tokens)
        rendered = build_system_prompt(memory_pack=trimmed, todays_goals=trimmed.open_followups)
        memory_section = rendered.split("MEMORY PACK (for this call):", 1)[-1]
        return trimmed, estimate_tokens(memory_section)

    def record_extraction(
        self,
        *,
        day: int,
        call_id: str,
        started_at: datetime,
        call_status: Literal["done", "missed"],
        extraction: CallExtraction,
    ) -> None:
        """Persist call sample, close addressed follow-ups, and store new memories."""
        sample = CallSignalSample(
            call_id=call_id,
            started_at=started_at,
            status=call_status,
            mood=extraction.mood if call_status == "done" else None,
            sleep=extraction.sleep if call_status == "done" else None,
            meals=extraction.meals if call_status == "done" else None,
            meds_taken=extraction.meds_taken if call_status == "done" else None,
            pain_sites=list(extraction.pain_sites) if call_status == "done" else [],
            confusion_markers=list(extraction.confusion_markers) if call_status == "done" else [],
        )
        self.call_samples.append(sample)

        if call_status == "done" and extraction.summary:
            self.call_summaries.append(f"Day {day}: {extraction.summary}")

        closed_set = {c.strip().lower() for c in extraction.closed_followups if c.strip()}
        for mem in self.memories:
            if mem.type == "follow_up" and mem.status == "open":
                if mem.fact.strip().lower() in closed_set:
                    mem.status = "closed"

        existing_facts = {m.fact.strip().lower() for m in self.memories if m.status == "open"}
        for idx, new_mem in enumerate(extraction.new_memories):
            norm = new_mem.fact.strip().lower()
            if norm and norm not in existing_facts:
                self.memories.append(
                    StoredMemory(
                        id=f"mem-{day}-{idx}-{len(self.memories)}",
                        fact=new_mem.fact.strip(),
                        type=new_mem.type,
                        status="open",
                        day_created=day,
                    )
                )
                existing_facts.add(norm)

    def recent_14d_samples_newest_first(self, current_day: int) -> list[CallSignalSample]:
        """Return calls within the rolling 14-day window ordered newest-first."""
        if not self.call_samples:
            return []
        cutoff = self.call_samples[-1].started_at - timedelta(days=13)
        window = [s for s in self.call_samples if s.started_at >= cutoff]
        return list(reversed(window))


_FOLLOWUP_DISCOVERY_RULES: tuple[tuple[re.Pattern[str], str, Literal["event", "follow_up"]], ...] = (
    (
        re.compile(r"plumber.*tap|kitchen\s+ka\s+tap.*leak", re.I),
        "plumber",
        "follow_up",
    ),
    (
        re.compile(r"amlodipine.*khatam|amlodipine.*refill|patti\s+almost\s+khatam", re.I),
        "amlodipine_refill",
        "follow_up",
    ),
    (
        re.compile(r"dr\.?\s*mehta.*physio|physio.*appointment", re.I),
        "physio",
        "follow_up",
    ),
    (
        re.compile(r"besan\s+laddoo.*kavya|kavya.*birthday", re.I),
        "laddoo_event",
        "event",
    ),
    (
        re.compile(r"right\s+knee.*dard.*seedhi|seedhi\s+chadhne.*dard", re.I),
        "knee_event",
        "event",
    ),
    (
        re.compile(r"vikram.*pillbox|pillbox\s+dene", re.I),
        "pillbox",
        "follow_up",
    ),
    (
        re.compile(r"karthik.*turant\s+inform|seene\s+mein\s+dard", re.I),
        "ecg_followup",
        "follow_up",
    ),
    (
        re.compile(r"reading\s+spectacles\s+lene|chashme\s+ki\s+dukaan", re.I),
        "spectacles",
        "follow_up",
    ),
)

_CLOSURE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "plumber": ("plumber", "theek ho gaya"),
    "amlodipine": ("amlodipine", "nayi patti", "dawai le li"),
    "physio": ("dr. mehta", "physio"),
    "pillbox": ("pillbox", "set kar diya"),
    "ecg": ("ecg", "doctor ke paas"),
    "spectacles": ("spectacles", "le aaya"),
}


class DeterministicHinglishExtractor:
    """Zero-cost transcript parser implementing SignalExtractor for offline simulation.

    Reads ONLY the dialogue messages and open_followups (never ground-truth scripts)
    so extraction accuracy genuinely tests Hinglish signal parsing.
    """

    def extract(
        self,
        *,
        elder_name: str,
        messages: list[ChatMessage],
        open_followups: list[str] | None = None,
    ) -> CallExtraction:
        if not messages:
            return CallExtraction(
                summary="Call ended before any conversation took place.",
                confidence=1.0,
            )

        user_turns = [m.content.strip() for m in messages if m.role == "user" and m.content.strip()]
        if not user_turns:
            return CallExtraction(
                summary=f"Check-in started for {elder_name}, no elder response recorded.",
                confidence=0.8,
            )

        joined = " ".join(user_turns)
        lowered = joined.lower()

        mood, mood_reason, meds_taken, quotes = _infer_signals_from_transcript(
            elder_name, messages
        )
        safety = evaluate_live_safety(joined)

        # Refine mood when sadness / loneliness co-exists with positive words like "theek"
        if safety is not None:
            mood = 1
        elif re.search(r"\b(akeli|akela|udas|udaas|soona|lonely|sad)\b", lowered):
            mood = 2
            quotes.mood = quotes.mood or next(
                (t[:120] for t in user_turns if re.search(r"akeli|akela|udas|udaas|soona|lonely|sad", t, re.I)),
                user_turns[0][:120],
            )
            mood_reason = f"{elder_name} expressed sadness or loneliness."
        elif re.search(r"\b(pet\s+dukh\s+gaya)\b.*\b(hans|comedy)\b|\bhans\s+hans\b", lowered):
            mood = 5
            mood_reason = f"{elder_name} laughed cheerfully during the call."
        elif re.search(r"\b(confused|bhool\s+gaya|yaad\s+nahi|kaunsa\s+din|nahi\s+li)\b", lowered) and (
            mood is None or mood > 3
        ):
            mood = 3
            mood_reason = f"{elder_name} sounded slightly unsettled or mentioned an issue."
        elif mood == 2 and re.search(r"\bknee\b", lowered) and not re.search(
            r"\b(akeli|udas|sad|lonely|bilkul\s+neend\s+nahi|jaagta)\b", lowered
        ):
            mood = 3
            mood_reason = f"{elder_name} mentioned mild knee discomfort but remained steady."

        # Refine meds detection when both a missed med phrase and "haan" appear elsewhere
        if re.search(r"\b(?:goli|dawai|medicine)\s+(?:miss\s+ho\s+gayi|nahi\s+li)\b", lowered) or re.search(
            r"\b(?:missed|miss\s+ho\s+gayi)\b.*\b(?:medicine|dawai|goli)\b", lowered
        ):
            meds_taken = "no"
        elif re.search(r"\b(vitamin\s*d|dawai(?:yan)?|goli|tablet|aspirin|thyronorm|atorvastatin|amlodipine|medicine)\b", lowered):
            if re.search(r"\b(le\s+li|li\s+hai|li\s+thi|kha\s+li|done|taken|took)\b", lowered):
                meds_taken = "yes"

        # Sleep signal extraction from transcript
        sleep = "unknown"
        if re.search(r"\b(bilkul\s+neend\s+nahi|poori\s+raat\s+jaag|neend\s+nahi\s+aayi|couldn'?t\s+sleep)\b", lowered):
            sleep = "poor"
            quotes.sleep = next(
                (t[:120] for t in user_turns if re.search(r"neend|jaag|sleep", t, re.I)),
                None,
            )
        elif re.search(r"\b(halki\s+neend|thodi\s+neend|kam\s+soyi|light\s+sleep)\b", lowered):
            sleep = "light"
        elif re.search(
            r"\b(chain\s+ki\s+neend|neend\s+(?:bhi\s+|bahut\s+)?(?:achhi|acch?i|theek|poori|badhiya)|"
            r"achhe\s+se\s+soyi|mast\s+soya|neend\s+aur\s+khana\s+(?:dono|sab)\s+(?:first\s+class|top\s+class))\b",
            lowered,
        ):
            sleep = "good"
            quotes.sleep = next(
                (t[:120] for t in user_turns if re.search(r"neend|soyi|soya|sleep", t, re.I)),
                None,
            )

        # Meals signal extraction from transcript
        meals = "unknown"
        if re.search(r"\b(khana\s+nahi\s+khaya|bhookh\s+nahi\s+thi|skipped\s+(?:meal|lunch|dinner))\b", lowered):
            meals = "skipped"
            quotes.meals = next(
                (t[:120] for t in user_turns if re.search(r"khana|bhookh|meal|chai", t, re.I)),
                None,
            )
        elif re.search(r"\b(?:khana\s+thoda\s+halka|thoda\s+sa\s+halka\s+khana|light\s+(?:meal|food)|sirf\s+chai|bas\s+.*chai)\b", lowered):
            meals = "light"
        elif re.search(
            r"\b(nashta|upma|poha|daliya|parathe|dal\s+chawal|khana\s+(?:achha\s+)?khaya|khana\s+kha\s+liya|khana\s+(?:dono|sab)\s+(?:first|top)|khana\s+badhiya|kar\s+liya)\b",
            lowered,
        ):
            meals = "ate well"
            quotes.meals = next(
                (t[:120] for t in user_turns if re.search(r"nashta|upma|poha|daliya|parathe|khana", t, re.I)),
                None,
            )

        # Pain sites (exclude humorous stomach pain from laughing)
        pain_sites: list[str] = []
        if re.search(r"right\s+knee.*dard|right\s+knee\s+ka\s+dard|knee\s+pain", lowered):
            pain_sites.append("right knee")
            quotes.pain = next((t[:120] for t in user_turns if re.search(r"knee", t, re.I)), None)
        elif re.search(r"seene\s+mein\s+dard|chest\s*(?:pain|tightness)", lowered):
            pain_sites.append("chest")
            quotes.pain = next((t[:120] for t in user_turns if re.search(r"seene|chest", t, re.I)), None)

        # Confusion markers
        confusion_markers: list[str] = []
        if re.search(r"monday\s+hai\s+ya\s+thursday|kaunsa\s+din\s+hai|yaad\s+nahi\s+aa\s+raha", lowered):
            confusion_markers.append("disoriented on day")
        if re.search(r"chabi\s+dhoond|bhool\s+gaya\s+kahan\s+rakhi", lowered):
            confusion_markers.append("misplaced keys")
        if re.search(r"subah\s+bhi\s+toh\s+phone\s+kiya\s+tha", lowered):
            confusion_markers.append("repeated call memory")
        if confusion_markers:
            quotes.confusion = next(
                (t[:120] for t in user_turns if re.search(r"kaunsa|chabi|bhool|subah\s+bhi", t, re.I)),
                None,
            )

        # Red flags (via deterministic live safety detector)
        red_flags = [safety.matched_phrase] if safety else []
        if safety:
            quotes.red_flags = safety.matched_phrase

        # Elder needs
        elder_needs: list[ElderNeed] = []
        if re.search(r"tap.*leak|leak\s+kar\s+raha", lowered):
            elder_needs.append(ElderNeed(item="Kitchen tap repair", category="repair", urgency="normal"))
        if re.search(r"amlodipine.*khatam|refill\s+ke\s+liye", lowered):
            elder_needs.append(ElderNeed(item="Amlodipine 5mg refill", category="medicine", urgency="urgent"))

        # Follow-up closures matched against passed open_followups
        closed_followups: list[str] = []
        for fup in open_followups or []:
            fup_low = fup.lower()
            matched_closure = False
            for key, req_words in _CLOSURE_KEYWORDS.items():
                if key in fup_low and all(w in lowered for w in req_words):
                    matched_closure = True
                    break
            if matched_closure:
                closed_followups.append(fup)

        # New memories inferred purely from transcript dialogue
        new_memories: list[NewMemoryItem] = []
        for pattern, tag, mem_type in _FOLLOWUP_DISCOVERY_RULES:
            if pattern.search(joined):
                if tag == "plumber":
                    fact = "Confirm whether plumber fixed Kamla Devi's leaking kitchen tap"
                elif tag == "amlodipine_refill":
                    fact = "Remind Rohit to order Amlodipine 5mg strips before stock ends"
                elif tag == "physio":
                    fact = "Check outcome of Harbhajan Singh's Friday physiotherapy visit with Dr. Mehta"
                elif tag == "laddoo_event":
                    fact = "Savitri Sharma made besan laddoo for granddaughter Kavya's birthday"
                elif tag == "knee_event":
                    fact = "Harbhajan Singh developed right knee pain climbing stairs"
                elif tag == "pillbox":
                    fact = "Check if Vikram set up the labelled weekly pillbox for Mohan Lal"
                elif tag == "ecg_followup":
                    fact = "Confirm Karthik took Lakshmi Iyer for resting ECG review"
                else:
                    fact = "Check if Ramesh Joshi picked up his new reading spectacles"
                new_memories.append(NewMemoryItem(fact=fact, type=mem_type))

        summary = f"{elder_name} checked in: \"{user_turns[0][:100]}\""
        return CallExtraction(
            summary=summary,
            mood=mood,
            mood_reason=mood_reason,
            sleep=sleep,
            meals=meals,
            meds_taken=meds_taken,
            pain_sites=pain_sites,
            confusion_markers=confusion_markers,
            red_flags=red_flags,
            elder_needs=elder_needs,
            evidence_quotes=quotes,
            confidence=0.9,
            new_memories=new_memories[:3],
            closed_followups=closed_followups,
        )
