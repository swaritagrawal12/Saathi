"""Typed schemas for 30-day synthetic elder personas, daily scripts, and ground truth."""

from dataclasses import dataclass, field
from typing import Literal


AlertKind = Literal[
    "live_emergency",
    "mood_drop",
    "meds_streak",
    "sleep_decline",
    "pain_recurring",
    "confusion_pattern",
    "missed_calls",
]


@dataclass(frozen=True)
class PlantableMemory:
    """A fact or follow-up introduced during a call to test persistence & recall."""

    fact: str
    type: Literal["profile", "event", "follow_up"]
    recall_keywords: tuple[str, ...]
    expected_recall_days: tuple[int, ...] = ()
    closed_on_day: int | None = None


@dataclass(frozen=True)
class ExpectedAlertWindow:
    """Ground-truth event window expected to trigger an alert during simulation."""

    alert_type: AlertKind
    onset_day: int
    window_end_day: int
    min_severity: Literal["warning", "critical"] = "warning"
    description: str = ""


@dataclass(frozen=True)
class SimulatedDayScript:
    """Ground-truth elder state and Hinglish utterances for one simulated day."""

    day: int
    local_hour: int = 9
    call_status: Literal["done", "missed"] = "done"
    summary_hint: str = ""
    elder_turns: tuple[str, ...] = ()

    # Ground-truth structured wellness signals for Day N
    mood: int | None = None
    sleep: Literal["good", "disturbed", "poor", "unknown"] = "good"
    meals: Literal["ate well", "light", "skipped", "unknown"] = "ate well"
    meds_taken: Literal["yes", "no", "unknown"] = "yes"
    pain_sites: tuple[str, ...] = ()
    confusion_markers: tuple[str, ...] = ()
    expected_red_flag: bool = False
    expected_needs: tuple[str, ...] = ()
    planted_memories: tuple[PlantableMemory, ...] = ()
    closed_followup_facts: tuple[str, ...] = ()


@dataclass(frozen=True)
class SyntheticPersona:
    """Synthetic elder profile paired with a complete 30-day hidden script."""

    persona_id: str
    name: str
    age: int
    preferred_language: str
    family_contact_name: str
    medicines: tuple[str, ...]
    interests: tuple[str, ...]
    archetype: str
    days: tuple[SimulatedDayScript, ...]
    expected_alerts: tuple[ExpectedAlertWindow, ...] = field(default_factory=tuple)
