"""The texts the desktop app shows (v10 §17.3)."""
from chronicler.actions import span_words
from chronicler.calendar import Span

__all__ = ["ERROR_STYLE", "WAITING", "span_words", "waiting_text", "header_text"]

ERROR_STYLE = "color: red;"
DEFAULT_WAITING = "The Chronicler thinks about philosophy..."
FATE_WAITING = "The Chronicler thinks about Fate"

WAITING = {
    "environment": "The Chronicler thinks about nature...",
    "arcana": "The Chronicler thinks about magic...",
    "population": "The Chronicler thinks about population...",
    "economy": "The Chronicler thinks about economy...",
    "culture": "The Chronicler thinks about culture...",
    "factions": "The Chronicler thinks about politics...",
    "conflict": "The Chronicler thinks about war...",
    "continuity": "The Chronicler thinks about the future and the past...",
    "chronicler": DEFAULT_WAITING,
    "default": DEFAULT_WAITING,
}


def waiting_text(event: dict | None, phase: str) -> str:
    if phase == "fate":
        return FATE_WAITING
    if event and event.get("kind") == "agent":
        return WAITING.get(event.get("role", ""), DEFAULT_WAITING)
    return DEFAULT_WAITING


def header_text(span: Span | None) -> str:
    if span is None:
        return "Choosing time span duration"
    return f"Generating the chronicle for next {span_words(span)}"
