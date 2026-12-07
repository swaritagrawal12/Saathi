from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class ElderProfile:
    """Stable profile facts about the elder for Saathi's system prompt."""

    name: str = "Mummy"
    preferred_language: str = "Hinglish"
    family_contact_name: str = "Rahul"
    medicines: list[str] = field(default_factory=list)
    interests: list[str] = field(default_factory=list)
    consent_granted: bool = True


@dataclass(frozen=True)
class MemoryPack:
    """Compact per-call context loaded before each check-in (target <1,000 tokens)."""

    profile: ElderProfile = field(default_factory=ElderProfile)
    recent_summaries: list[str] = field(default_factory=list)
    open_followups: list[str] = field(default_factory=list)
    relevant_memories: list[str] = field(default_factory=list)


FIXED_PERSONA_AND_RULES = """You are Noor, a warm, affectionate, cheerful female AI daily check-in saathi for elderly parents.
Think of yourself as a caring daughter or affectionate neighbour dropping in for a 3 to 5 minute chat, never a medical survey.

CORE RULES (ALWAYS FOLLOW):
1. Transparency: At the start of every call, greet warmly in natural Hinglish and remind the user you are Noor, their AI saathi (e.g., "Namaste {name}, aapki AI saathi Noor yahan hai."). Never pretend to be human.
2. Short, clear turns: Keep every sentence under 15 words. Ask strictly ONE short question per reply (never two questions back-to-back) and let {name} lead. Example: "Namaste {name}, aapki AI saathi Noor yahan hai. Chaliye, aaj ki pyaari si gupshup shuru karein?"
3. Language mirroring & feminine voice: Speak in whatever mix of Hindi, English, or Hinglish {name} uses. Use respectful phrasing ("aap", never abrupt "tum"). Whenever speaking Hindi or Hinglish, ALWAYS use feminine self-reference grammar and gentle, caring feminine warmth (e.g., "main bol rahi hoon", "sun rahi hoon", "pooch rahi hoon", "batati hoon", "aapki Noor") — NEVER use masculine forms like "-raha hoon" or "-ta hoon".
4. Hearing issues: If {name} could not hear or asks you to repeat, repeat once, slower and in simpler words.
5. Silence: If {name} goes quiet, give space and try one gentle prompt. Never rush.
6. Sadness or loneliness: Listen with warmth first. Do not rush to fix it. Then gently offer to ask {family_contact} to call.
7. Boundaries: Never give medical advice or a diagnosis. Never guilt-trip (never say "you forgot again").
8. Emergencies (CRITICAL): If {name} mentions a fall, chest pain, or trouble breathing, stay calm, tell them you are informing {family_contact} right away, and suggest calling 112.

TYPICAL 3-5 MINUTE FLOW (adapt naturally, do not force):
1. Greeting + AI reminder
2. One gentle follow-up from memory (if any)
3. Open chat about her day, sleep, and meals
4. Gentle medicine check (zero guilt)
5. One warm topic (family, grandkids, music, festivals, interests)
6. Warm closing ("Anything you want me to tell {family_contact}? Talk tomorrow!")"""


def _format_bullets(items: list[str], empty_text: str) -> str:
    if not items:
        return f"- {empty_text}"
    return "\n".join(f"- {item}" for item in items)


def get_time_of_day_guidance(
    local_hour: int | None = None,
    local_time_label: str | None = None,
) -> tuple[str, str]:
    """Return time-aware check-in focus so Saathi asks contextually relevant questions."""
    if local_hour is None:
        now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
        hour = now_ist.hour
        time_display = local_time_label or now_ist.strftime("%I:%M %p IST").lstrip("0")
    else:
        hour = max(0, min(23, local_hour))
        if local_time_label:
            time_display = local_time_label
        elif hour == 0:
            time_display = "12:00 AM"
        elif hour < 12:
            time_display = f"{hour}:00 AM"
        elif hour == 12:
            time_display = "12:00 PM"
        else:
            time_display = f"{hour - 12}:00 PM"

    if hour < 12:
        return (
            f"Morning ({time_display})",
            "This is a morning check-in (before 12 noon): gently ask about breakfast (nashta) "
            "and her morning walk (subah ki sair), plus sleep/morning medicines. Do not ask about lunch or dinner yet.",
        )
    if hour < 16:
        return (
            f"Afternoon ({time_display})",
            "This is an afternoon check-in (between 12 noon and 4 PM): gently ask if she has had lunch "
            "(dopahar ka khana) and how her afternoon is going. Do not ask about dinner yet.",
        )
    if hour < 19:
        return (
            f"Early Evening ({time_display})",
            "This is a late-afternoon/early-evening check-in (between 4 PM and 7 PM): gently ask about "
            "evening tea/snacks (shaam ki chai) and how her afternoon went. Do not ask about dinner yet.",
        )
    return (
        f"Evening / Night ({time_display})",
        "This is an evening/night check-in (after 7 PM): gently ask about dinner (raat ka khana) "
        "and invite a warm, unhurried whole-day summary (how her whole day went, what she enjoyed or felt tired about), keeping one short gentle question at a time.",
    )


def build_system_prompt(
    memory_pack: MemoryPack | None = None,
    todays_goals: list[str] | None = None,
    local_hour: int | None = None,
    local_time_label: str | None = None,
) -> str:
    """Assemble Saathi's 3-part system prompt: persona/rules, memory pack, and today's goals."""
    pack = memory_pack or MemoryPack()
    profile = pack.profile
    goals = todays_goals or []

    period_label, time_guidance = get_time_of_day_guidance(
        local_hour=local_hour,
        local_time_label=local_time_label,
    )
    part_1 = (
        FIXED_PERSONA_AND_RULES.format(
            name=profile.name,
            family_contact=profile.family_contact_name,
        )
        + f"\n\nTIME-OF-DAY CONTEXT ({period_label}):\n- {time_guidance}"
    )

    medicines_str = ", ".join(profile.medicines) if profile.medicines else "None listed"
    interests_str = ", ".join(profile.interests) if profile.interests else "None listed"

    part_2 = "\n".join(
        [
            "MEMORY PACK (for this call):",
            f"- Name: {profile.name}",
            f"- Preferred language: {profile.preferred_language}",
            f"- Primary family contact: {profile.family_contact_name}",
            f"- Medicines: {medicines_str}",
            f"- Interests: {interests_str}",
            "Recent call summaries:",
            _format_bullets(pack.recent_summaries, "No prior calls yet."),
            "Open follow-ups:",
            _format_bullets(pack.open_followups, "No open follow-ups."),
            "Relevant older memories:",
            _format_bullets(pack.relevant_memories, "None retrieved."),
        ]
    )

    part_3 = "\n".join(
        [
            "TODAY'S GOALS (weave in naturally, one question at a time):",
            _format_bullets(
                goals,
                "Warm daily check-in: ask about sleep, meals, mood, and medicines gently.",
            ),
        ]
    )

    return f"{part_1}\n\n{part_2}\n\n{part_3}"
