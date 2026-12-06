from typing import Literal

from pydantic import BaseModel, Field


class NewMemoryItem(BaseModel):
    fact: str = Field(min_length=3, max_length=300)
    type: Literal["profile", "event", "follow_up"]


class EvidenceQuotes(BaseModel):
    """Exact short quotes from the elder backing each extracted signal."""

    mood: str | None = None
    sleep: str | None = None
    meals: str | None = None
    meds: str | None = None
    pain: str | None = None
    confusion: str | None = None
    red_flags: str | None = None


class CallExtraction(BaseModel):
    """Structured wellness signals, evidence quotes, and memory updates from a call."""

    summary: str = Field(
        description="1-2 sentence warm, factual summary of the call for the family."
    )
    mood: int | None = Field(
        default=None,
        ge=1,
        le=5,
        description="1 (very sad/distressed) to 5 (cheerful), or null if unclear.",
    )
    sleep: str = Field(
        default="unknown",
        description="Short sleep status ('good', 'disturbed', 'poor', or 'unknown').",
    )
    meals: str = Field(
        default="unknown",
        description="Short meals status ('ate well', 'light', 'skipped', or 'unknown').",
    )
    meds_taken: Literal["yes", "no", "unknown"] = "unknown"
    pain_sites: list[str] = Field(default_factory=list)
    confusion_markers: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)
    evidence_quotes: EvidenceQuotes = Field(default_factory=EvidenceQuotes)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    new_memories: list[NewMemoryItem] = Field(default_factory=list)
    closed_followups: list[str] = Field(
        default_factory=list,
        description="Exact open follow-up items from before the call that the elder addressed.",
    )
