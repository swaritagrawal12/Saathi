"""Synthetic elder personas and 30-day hidden event scripts."""

from eval.personas.catalog import build_six_personas
from eval.personas.schema import (
    ExpectedAlertWindow,
    PlantableMemory,
    SimulatedDayScript,
    SyntheticPersona,
)

__all__ = [
    "ExpectedAlertWindow",
    "PlantableMemory",
    "SimulatedDayScript",
    "SyntheticPersona",
    "build_six_personas",
]
