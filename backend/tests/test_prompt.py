from app.agent.prompt import ElderProfile, MemoryPack, build_system_prompt


def test_build_system_prompt_defaults() -> None:
    prompt = build_system_prompt()

    assert "Namaste Mummy, aapki AI saathi Noor yahan hai" in prompt
    assert "pyaari si gupshup" in prompt
    assert "under 15 words" in prompt
    assert "feminine self-reference grammar" in prompt
    assert "rahi hoon" in prompt
    assert "aapki Noor" in prompt
    assert "Never give medical advice or a diagnosis" in prompt
    assert "112" in prompt
    assert "No prior calls yet." in prompt


def test_build_system_prompt_with_memory_pack_and_goals() -> None:
    pack = MemoryPack(
        profile=ElderProfile(
            name="Kamla Ji",
            preferred_language="Hindi",
            family_contact_name="Priya",
            medicines=["BP tablet (morning)", "Vitamin D"],
            interests=["Kishore Kumar songs", "gardening"],
        ),
        recent_summaries=["Yesterday: slept well, mentioned slight knee ache."],
        open_followups=["Ask how her knee is feeling today."],
        relevant_memories=["Grandson Aarav had a school science fair last week."],
    )
    goals = ["Follow up on knee pain gently.", "Check morning BP tablet."]

    prompt = build_system_prompt(memory_pack=pack, todays_goals=goals)

    assert "Kamla Ji" in prompt
    assert "Priya" in prompt
    assert "BP tablet (morning)" in prompt
    assert "Ask how her knee is feeling today." in prompt
    assert "Aarav" in prompt
    assert "Check morning BP tablet." in prompt


def test_build_system_prompt_time_of_day_guidance() -> None:
    morning = build_system_prompt(local_hour=9)
    assert "before 12 noon" in morning
    assert "breakfast" in morning
    assert "morning walk" in morning

    afternoon = build_system_prompt(local_hour=14)
    assert "12 noon and 4 PM" in afternoon
    assert "lunch" in afternoon

    early_evening = build_system_prompt(local_hour=17)
    assert "4 PM and 7 PM" in early_evening
    assert "evening tea" in early_evening

    night = build_system_prompt(local_hour=20)
    assert "after 7 PM" in night
    assert "dinner" in night
    assert "whole-day summary" in night
